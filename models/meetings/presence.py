# -*- coding: utf-8 -*-

import secrets
from collections import Counter
from datetime import timedelta

import psycopg2
from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.tools import remove_accents
from odoo.tools.image import image_data_uri

# How long a meeting attendance stays open for tags when nobody says otherwise: a staff meeting.
DEFAULT_DURATION = 2.0
# How early the convener can open the kiosk before the official start (issue #1058), in minutes,
# and what the meetings page offers them by default.
MAX_LEAD_MINUTES = 60
DEFAULT_LEAD_MINUTES = 15

# What the kiosk's lists do to a name to make it shorter: drop the last surname. A name is one
# string here, with nothing saying which words are given names and which surnames, so it is only
# done when it is safe, and in any doubt the whole name stays: a longer name is never a wrong one.
# Words that belong to the surname that follows them ("de la Torre", "Vila i Serra").
_SURNAME_PARTICLES = frozenset((
    'de', 'del', 'della', 'la', 'las', 'los', 'el', 'i', 'y', 'da', 'das', 'do', 'dos', 'di', 'dels',
    'van', 'von', 'der', 'des', 'du', 'le',
))
# The second word of a three-word name that makes it a two-given-names name with a single surname
# ("Josep Manel Cos", "Gerardo Jesús Nicolau"), where dropping the last word would drop the only
# surname. Only names that are not also surnames: "Martín" or "Alonso" are not here, and a name
# that is missing here just stays whole.
_SECOND_GIVEN_NAMES = frozenset((
    'maria', 'mari', 'mar', 'carmen', 'pilar', 'isabel', 'teresa', 'rosa', 'ana', 'anna', 'belen',
    'angeles', 'angels', 'merce', 'montserrat', 'dolors', 'dolores', 'paloma', 'cristina', 'eva',
    'jose', 'josep', 'juan', 'joan', 'jesus', 'manuel', 'manel', 'luis', 'lluis', 'carlos', 'carles',
    'antonio', 'antoni', 'angel', 'francisco', 'francesc', 'javier', 'xavier', 'miguel', 'miquel',
    'pedro', 'pere', 'pablo', 'pau', 'jordi', 'ramon', 'jaume', 'joaquim', 'ricard', 'enric',
    'ignasi', 'vicent', 'vicente', 'rafael', 'lluc', 'marc',
))


def kiosk_short_name(name):
    """`name` without its last surname, for the kiosk's lists, when that can be told apart from a
    name that has just one: 'Ada Alsina Pla' -> 'Ada Alsina', 'Fernando del Olmo Fernández' ->
    'Fernando del Olmo', but 'Olga de la Morena' and 'Gerardo Jesús Nicolau' stay as they are."""
    words = (name or '').split()
    if len(words) < 3:
        return ' '.join(words)
    # The last surname, with the particles that go with it.
    start = len(words) - 1
    while start > 1 and words[start - 1].casefold() in _SURNAME_PARTICLES:
        start -= 1
    kept = words[:start]
    two_given_names = len(words) == 3 and remove_accents(words[1]).casefold() in _SECOND_GIVEN_NAMES
    if len(kept) < 2 or two_given_names:
        return ' '.join(words)
    return ' '.join(kept)


class EmsMeetingPresence(models.Model):
    _name = "ems.meeting.presence"
    _description = "Meeting attendance"
    _inherit = ['ems.base']
    _order = "date desc, id desc"
    _sql_constraints = [
        ('unique_access_token', 'unique (access_token)', "Another meeting attendance already uses this token."),
        ('kiosk_lead_minutes_range', f'CHECK (kiosk_lead_minutes BETWEEN 0 AND {MAX_LEAD_MINUTES})',
         "The kiosk can open at most an hour before the meeting starts."),
    ]

    name = fields.Char(string="Meeting", required=True, tracking=True)
    date = fields.Datetime(string="Starts", required=True, default=fields.Datetime.now, tracking=True)
    duration = fields.Float(
        string="Duration",
        required=True,
        default=DEFAULT_DURATION,
        tracking=True,
        help="In hours. The kiosk only takes tags between the start and the end.",
    )
    # Issue #1058: people arrive before the official start. Whoever runs the meeting decides, from
    # the meetings page, to open the kiosk right away or some minutes before the start. The minutes
    # are kept relative to the start, so moving the meeting moves the opening with it.
    kiosk_lead_minutes = fields.Integer(
        string="Kiosk opens minutes before",
        default=0,
        copy=False,
        tracking=True,
        help="How many minutes before the start the kiosk takes tags. Whoever runs the meeting can also "
             "choose it from the meetings page when passing their tag.",
    )
    kiosk_opened_at = fields.Datetime(
        string="Kiosk opened early at",
        copy=False,
        readonly=True,
        tracking=True,
        help="When whoever runs the meeting opened the kiosk ahead of time from the meetings page.",
    )
    kiosk_opens_at = fields.Datetime(
        string="Kiosk opens at",
        compute="_compute_kiosk_opens_at",
        help="When the kiosk starts taking tags: the start, minus the minutes chosen, or earlier if "
             "it was opened ahead of time.",
    )
    date_end = fields.Datetime(
        string="Ends",
        required=True,
        compute="_compute_date_end",
        inverse="_inverse_date_end",
        store=True,
        precompute=True,  # required and stored: it has to exist when the row is inserted
        tracking=True,
        help="Set the end or the duration, whichever is easier: each one follows the other.",
    )
    space_id = fields.Many2one(string="Room", comodel_name="ems.space")
    course_id = fields.Many2one(
        string="Course",
        comodel_name="ems.course",
        default=lambda self: self.env['ems.course'].search([('is_current', '=', True)], limit=1),
    )
    company_id = fields.Many2one(string="Company", comodel_name="res.company", required=True, default=lambda self: self.env.company)
    scope = fields.Selection(
        string="Who is convened",
        selection=[
            ('all_teachers', "All teachers"),
            ('all_staff', "All staff"),
            ('department', "A department"),
            ('workgroup', "A workgroup"),
            ('group', "A group's teaching team"),
            ('manual', "Chosen by hand"),
        ],
        required=True,
        default='all_teachers',
        help="Who is convened. It only decides who is loaded into the list: people can always be added or removed by hand.",
    )
    convener_id = fields.Many2one(
        string="Convener",
        comodel_name="hr.employee.public",
        default=lambda self: self._default_convener(),
        tracking=True,
        help="Who convenes the meeting. They, everyone above them in the chain of command and the "
             "managers can open its kiosk by passing their tag on the meetings page.",
    )
    manager_ids = fields.Many2many(
        string="Managers",
        comodel_name="hr.employee.public",
        relation="ems_meeting_presence_manager_rel",
        column1="presence_id",
        column2="employee_id",
        help="Other people who can also open this meeting's kiosk by passing their tag on the meetings page.",
    )
    department_id = fields.Many2one(string="Department", comodel_name="hr.department")
    workgroup_id = fields.Many2one(string="Workgroup", comodel_name="ems.workgroup")
    group_id = fields.Many2one(string="Group", comodel_name="ems.group")
    state = fields.Selection(
        string="State",
        selection=[('draft', "Draft"), ('open', "Open"), ('closed', "Closed")],
        required=True,
        default='draft',
        copy=False,
        tracking=True,
    )
    access_token = fields.Char(
        string="Kiosk token",
        default=lambda self: secrets.token_urlsafe(24),
        copy=False,
        readonly=True,
        index=True,
        help="The only credential of the kiosk page: whoever has the link can register a scan while the meeting is open.",
    )
    kiosk_url = fields.Char(string="Kiosk link", compute="_compute_kiosk_url")
    kiosk_lang = fields.Selection(
        string="Kiosk language",
        selection="_get_installed_langs",
        required=True,
        default=lambda self: self.env.user.lang or 'en_US',
        help="The language of the kiosk page. Whoever passes the tag is anonymous, so the page cannot follow their own language.",
    )
    line_ids = fields.One2many(string="People", comodel_name="ems.meeting.presence.line", inverse_name="presence_id")
    # The minute that asked for this session, if any: whoever may write it may correct its
    # attendance by hand (security/rules/quality.xml), and a correction updates its lists.
    minute_ids = fields.One2many(string="Minutes", comodel_name="ems.minute", inverse_name="presence_id")
    waits_for_meeting = fields.Boolean(
        string="Waits for the meeting", compute="_compute_waits_for_meeting", compute_sudo=True,
        help="The session of a minute still being prepared: it opens when its meeting starts.")

    convened_count = fields.Integer(string="Convened", compute="_compute_counts")
    present_count = fields.Integer(string="Present", compute="_compute_counts")
    pending_count = fields.Integer(string="Pending", compute="_compute_counts")
    justified_count = fields.Integer(string="Justified", compute="_compute_counts")
    absent_count = fields.Integer(string="Absent", compute="_compute_counts")

    @api.model
    def _default_convener(self):
        # Read through hr.employee.public, as every employee field here: the secretariat does not
        # imply hr.group_hr_user.
        return self.env['hr.employee.public'].browse(self.env.user.employee_id.id)

    @api.model
    def _get_installed_langs(self):
        return self.env['res.lang'].get_installed()

    @api.depends('access_token')
    def _compute_kiosk_url(self):
        # The host the request came in through, not web.base.url: a database restored from
        # production keeps production's, and the kiosk must open on the server the manager is on.
        base_url = request.httprequest.url_root.rstrip('/') if request else self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        for presence in self:
            presence.kiosk_url = f"{base_url}/ems/presence/{presence.access_token}" if presence.access_token else False

    @api.depends('date', 'kiosk_lead_minutes', 'kiosk_opened_at')
    def _compute_kiosk_opens_at(self):
        for presence in self:
            opens_at = presence.date and presence.date - timedelta(minutes=presence.kiosk_lead_minutes)
            if opens_at and presence.kiosk_opened_at:
                opens_at = min(opens_at, presence.kiosk_opened_at)
            presence.kiosk_opens_at = opens_at

    @api.depends('date', 'duration')
    def _compute_date_end(self):
        for presence in self:
            presence.date_end = presence.date and presence.date + timedelta(hours=presence.duration)

    def _inverse_date_end(self):
        """The end set by hand becomes the duration. The duration is the stored source of truth, so
        that moving the start moves the whole window instead of stretching the meeting."""
        for presence in self:
            if presence.date and presence.date_end:
                presence.duration = (presence.date_end - presence.date).total_seconds() / 3600

    @api.onchange('date_end')
    def _onchange_date_end(self):
        self._inverse_date_end()

    @api.depends('line_ids.state', 'line_ids.is_convened')
    def _compute_counts(self):
        for presence in self:
            states = presence.line_ids.mapped('state')
            presence.convened_count = len(presence.line_ids.filtered('is_convened'))
            presence.present_count = states.count('present')
            presence.pending_count = states.count('pending')
            presence.justified_count = states.count('justified')
            presence.absent_count = states.count('absent')

    @api.depends('minute_ids.state')
    def _compute_waits_for_meeting(self):
        for presence in self:
            presence.waits_for_meeting = any(minute.state == 'draft' for minute in presence.minute_ids)

    @api.constrains('date', 'date_end', 'duration')
    def _check_ends_after_start(self):
        if any(presence.duration <= 0 for presence in self):
            raise ValidationError(_("The meeting must end after it starts."))

    @api.constrains('scope', 'department_id', 'workgroup_id', 'group_id')
    def _check_scope_target(self):
        for presence in self:
            if presence.scope == 'department' and not presence.department_id:
                raise ValidationError(_("Choose the department to convene."))
            if presence.scope == 'workgroup' and not presence.workgroup_id:
                raise ValidationError(_("Choose the workgroup to convene."))
            if presence.scope == 'group' and not presence.group_id:
                raise ValidationError(_("Choose the group whose teaching team is convened."))

    @api.model_create_multi
    def create(self, vals_list):
        presences = super().create(vals_list)
        # Whoever creates a meeting expects to see the convened people right away.
        to_load = presences.filtered(lambda item: item.scope != 'manual' and not item.line_ids)
        to_load.action_load_convened()
        (presences - to_load)._ems_sync_leaves()
        return presences

    def write(self, vals):
        if 'kiosk_opened_at' in vals and not self.env.su:
            # Read-only on the form: only the meetings page sets it (as superuser, from the tag of
            # whoever runs the meeting), so a plain write cannot either.
            raise UserError(_("The kiosk is opened ahead of time from the meetings page."))
        if 'date' in vals:
            # Opening the kiosk right away was decided for the meeting's old time: at another time
            # it opens as that one says. The minutes before the start move with it.
            new_date = fields.Datetime.to_datetime(vals['date'])
            moved = self.filtered(lambda presence: presence.kiosk_opened_at and presence.date != new_date)
            moved.sudo().kiosk_opened_at = False
        result = super().write(vals)
        if {'date', 'duration', 'date_end'} & set(vals):
            # Another day or another time: other absences may overlap it.
            self._ems_sync_leaves()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(presence.state != 'draft' for presence in self):
            raise UserError(_("Only a draft meeting attendance can be deleted: archive the others."))

    @api.model
    def _ems_convened_employees(self, scope, company, department=None, workgroup=None, group=None):
        """The people a scope convenes: the one rule behind both a session's list and a minute's
        attendees. Read through hr.employee.public on purpose: the secretariat does not imply
        hr.group_hr_user, so hr.employee itself is out of its reach. Either list can still take
        anybody else by hand afterwards."""
        employees = self.env['hr.employee.public']
        domain = [('company_id', '=', company.id)]
        if scope == 'all_teachers':
            return employees.search(domain + [('employee_type', '=', 'teacher')])
        if scope == 'all_staff':
            return employees.search(domain)
        if scope == 'department' and department:
            # child_of: an area's meeting (VET, ESO/BTX) convenes every department under it.
            return employees.search(domain + [('department_id', 'child_of', department.id)])
        if scope == 'workgroup' and workgroup:
            return employees.browse(workgroup.employee_ids.ids)
        if scope == 'group' and group:
            # Whoever teaches the group, plus its tutor even without a subject of their own in it.
            teacher_ids = self.env['ems.teaching'].search([('group_id', '=', group.id)]).teacher_id.ids
            return employees.search(domain + [('id', 'in', teacher_ids + group.tutor_id.ids)])
        return employees

    def _ems_scope_employees(self):
        self.ensure_one()
        return self._ems_convened_employees(self.scope, self.company_id, self.department_id, self.workgroup_id, self.group_id)

    def _check_not_closed(self):
        if any(presence.state == 'closed' for presence in self):
            raise UserError(_("This meeting attendance is closed: reopen it to change it."))

    def action_load_convened(self):
        """Add whoever the scope convenes and has no line yet. Only ever adds: a scan already
        made must not be lost because the scope changed afterwards."""
        self._check_not_closed()
        for presence in self:
            missing = presence._ems_scope_employees() - presence.line_ids.employee_id
            if missing:
                presence.line_ids = [(0, 0, {'employee_id': employee.id}) for employee in missing]
        self._ems_sync_leaves()
        return True

    @api.model
    def _ems_on_leave(self, employees, start, end):
        """The ids of `employees` (hr.employee.public) with an absence overlapping the meeting from
        `start` to `end` (naive UTC, as the ORM stores them): the same absences the guard duty board
        shows, approved or still requested (ems.course._get_guard_duty_absence_intervals). The
        meeting is read on the day it starts, in the company's time. Shared with the minutes
        written by hand (ems.minute._ems_sync_leaves)."""
        if not employees or not start or not end:
            return set()
        utils = self.env['ems.datetime_utils']
        local_start, local_end = (self._ems_local(moment) for moment in (start, end))
        day = local_start.date()
        hour_to = utils.time_to_float(local_end) if local_end.date() == day else 24.0
        board = self.env['ems.course']
        intervals = board._get_guard_duty_absence_intervals(day, employees)
        return set(board._guard_duty_absence_state(intervals, employees, utils.time_to_float(local_start), hour_to))

    @api.model
    def _ems_leave_note(self):
        """The note for somebody on leave, in the centre's language: it ends up in the minute."""
        return self.env['res.company']._ems_centre_env()._("Has an absence")

    def _ems_sync_leaves(self):
        """Justify the pending people who have an absence during the meeting, with a note that says
        so and never why (the guard duty board shows no more than that either). Run whenever the
        list or the meeting's time changes, and again when the attendance opens and closes, so an
        absence filed in between still counts: a line EMS justified goes back to pending once its
        absence is no longer there (cancelled, refused, moved). A line somebody else decided (a
        scan, a manager) is never touched."""
        for presence in self.filtered(lambda item: item.state != 'closed'):
            lines = presence.line_ids.filtered(lambda line: line.state == 'pending' or line.on_leave)
            on_leave = self._ems_on_leave(lines.employee_id, presence.date, presence.date_end)
            to_justify = lines.filtered(lambda line: not line.on_leave and line.employee_id.id in on_leave)
            to_release = lines.filtered(lambda line: line.on_leave and line.employee_id.id not in on_leave)
            to_justify.with_context(ems_leave_sync=True).write({'state': 'justified', 'notes': self._ems_leave_note(), 'on_leave': True})
            to_release.with_context(ems_leave_sync=True).write({'state': 'pending', 'notes': False, 'on_leave': False})

    def action_open(self):
        for presence in self:
            if presence.state != 'draft':
                raise UserError(_("Only a draft meeting attendance can be opened."))
            if presence.waits_for_meeting:
                raise UserError(_("This attendance belongs to a minute: it opens when its meeting starts."))
        self._ems_sync_leaves()
        self.state = 'open'
        return True

    def action_close(self):
        """Whoever did not pass the tag by now was absent. Done before the state changes: a closed
        session locks its lines."""
        for presence in self:
            if presence.state != 'open':
                raise UserError(_("Only an open meeting attendance can be closed."))
            presence._ems_sync_leaves()
            presence.line_ids.filtered(lambda line: line.state == 'pending').write({'state': 'absent'})
            presence.state = 'closed'
        # A session taken for a minute hands its result over to it.
        self.sudo().minute_ids._ems_sync_attendance()
        return True

    def action_reopen(self):
        for presence in self:
            if presence.state != 'closed':
                raise UserError(_("Only a closed meeting attendance can be reopened."))
            presence.state = 'open'
        return True

    def _ems_nobody_registered(self):
        """Open, and nobody marked present yet: the session can still go back to draft with the
        minute it belongs to (issue #1058), nothing taken at the kiosk is lost."""
        self.ensure_one()
        return self.state == 'open' and not self.line_ids.filtered(lambda line: line.state == 'present')

    def action_open_kiosk(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.kiosk_url, 'target': 'new'}

    def _ems_run_by(self, employee):
        """Whether `employee` (an hr.employee) can open this meeting's kiosk from the meetings page:
        its convener, one of its managers, the Director, or a chief above the convener in the chain
        of command. The chain is the tutor scope's (hr.employee.tutor_scope_user_ids, issue #483):
        whoever is above the convener through parent_id and holds a chief's role, so a Department
        Chief runs what their department's staff convene and a Deputy Head of Studies what their
        whole branch convenes, but not what another branch does."""
        self.ensure_one()
        if employee.id in (self.convener_id | self.manager_ids).ids or employee == self.company_id.director_id:
            return True
        convener = self.env['hr.employee'].sudo().browse(self.convener_id.id)
        return bool(employee.user_id) and employee.user_id in convener.tutor_scope_user_ids

    @api.model
    def _ems_meetings_run_by(self, employee):
        """The meetings of `employee`'s company that `employee` can open from the meetings page
        today: the ones whose kiosk is published (open) and still ahead or going on today, in local
        time, the earliest first (see _ems_run_by). A draft, a closed one or one that already ended
        is left out: its kiosk takes no tags."""
        presences = self.with_company(employee.company_id)
        now = fields.Datetime.now()
        local_now = presences.env['ems.datetime_utils'].utc_datetime_to_local(now.replace(tzinfo=UTC))
        tomorrow = local_now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return presences.search([
            ('company_id', '=', employee.company_id.id),
            ('state', '=', 'open'),
            ('date', '<', tomorrow.astimezone(UTC).replace(tzinfo=None)),
            ('date_end', '>=', now),
        ], order='date, id').filtered(lambda presence: presence._ems_run_by(employee))

    @api.model
    def _ems_hub_employee(self, barcode):
        """The employee whose tag `barcode` was read from, or an empty recordset."""
        barcode = (barcode or '').strip()
        return self.env['hr.employee'].search([('barcode', '=', barcode)], limit=1) if barcode else self.env['hr.employee']

    @api.model
    def _ems_hub_scan(self, barcode):
        """What the meetings page shows for the tag `barcode` was read from. Meant to be called with
        sudo() from its anonymous route. Returns a status ('ok', 'none' when the person has no
        meeting to open today, 'unknown'), who it was and the meetings, each with the link to its
        kiosk (which then offers the way back to the meetings page) and what the page needs to ask
        when its kiosk should open (issue #1058): the start's local time and minute of the day, the
        minutes left until it and the minutes before it chosen so far (or the default)."""
        employee = self._ems_hub_employee(barcode)
        if not employee:
            return {'status': 'unknown'}
        meetings = self._ems_meetings_run_by(employee)
        now = fields.Datetime.now()
        result = []
        for presence in meetings:
            start = presence._ems_local(presence.date)
            result.append({
                'id': presence.id,
                'name': presence.name,
                'url': presence._ems_hub_kiosk_url(),
                'window': presence._ems_window_label(),
                'room': presence.space_id.name or '',
                'status': presence._ems_kiosk_status(),
                'start': start.strftime('%H:%M'),
                'start_minute': start.hour * 60 + start.minute,
                'minutes_to_start': int((presence.date - now).total_seconds() // 60),
                'lead_minutes': presence.kiosk_lead_minutes or DEFAULT_LEAD_MINUTES,
                'max_lead_minutes': MAX_LEAD_MINUTES,
            })
        return {
            'status': 'ok' if meetings else 'none',
            'employee_name': employee.name,
            'meetings': result,
        }

    def _ems_hub_kiosk_url(self):
        self.ensure_one()
        return f'/ems/presence/{self.access_token}?back=1'

    @api.model
    def _ems_hub_start(self, barcode, presence_id, mode=None, minutes=None):
        """Whoever runs a meeting chose it on the meetings page (issue #1058). Meant to be called with
        sudo() from its anonymous route: the tag is the only credential, so it is checked again here,
        never trusted from the page. While the kiosk is not open yet, `mode` 'now' opens it right
        away and 'lead' opens it `minutes` before the start; once open, nothing changes. Either way,
        the person is marked present if they are convened, even if the kiosk opens later. Returns a
        status ('ok', 'unknown', 'forbidden', 'invalid_minutes') and the kiosk's link."""
        employee = self._ems_hub_employee(barcode)
        if not employee:
            return {'status': 'unknown'}
        presence = self._ems_meetings_run_by(employee).filtered(lambda item: item.id == presence_id)
        if not presence:
            return {'status': 'forbidden'}
        if presence._ems_kiosk_status() == 'not_open':
            if mode == 'now':
                presence.kiosk_opened_at = fields.Datetime.now()
                presence._ems_post_opening(employee)
            elif mode == 'lead':
                if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= MAX_LEAD_MINUTES:
                    return {'status': 'invalid_minutes'}
                presence.kiosk_lead_minutes = minutes
                presence._ems_post_opening(employee)
        line = presence.line_ids.filtered(lambda item: item.employee_id.id == employee.id and item.state != 'present')
        if line:
            presence._ems_mark_scanned(line)
        return {'status': 'ok', 'url': presence._ems_hub_kiosk_url()}

    def _ems_post_opening(self, employee):
        """Say in the chatter who decided when the kiosk opens: the meetings page acts as superuser,
        so the tracked change alone would not tell."""
        self.ensure_one()
        centre = self.env['res.company']._ems_centre_env()
        time = self._ems_local(self.kiosk_opens_at).strftime('%H:%M')
        self.message_post(body=centre._("%(name)s set the kiosk to open at %(time)s.", name=employee.name, time=time))

    @api.model
    def _ems_hub_labels(self):
        """Every word the meetings page shows, translated in the caller's context: the page is
        anonymous, as the kiosk (see _ems_kiosk_labels)."""
        return {
            'title': _("Meetings"),
            'prompt': _("Pass your tag to see the meetings you can open"),
            'type_hint': _("or type its code and press Enter"),
            'choose': _("Choose the meeting"),
            'none': _("You have no meeting to open today"),
            'unknown': _("Unknown tag"),
            'error': _("The tag could not be read, try again"),
            'open': _("In progress"),
            'not_open': _("Not started yet"),
            # Issue #1058: when the kiosk of a meeting not open yet should start taking tags.
            # %(time)s and %(max)s are filled in by the page.
            'ask': _("Do you want to start registering attendance right now, or some minutes before "
                     "the official start of the meeting (at %(time)s)?"),
            'now': _("Right now"),
            'minutes_before': _("minutes before the start"),
            'opens_at': _("Attendance will open at %(time)s."),
            'opens_now': _("Attendance will open right away."),
            'confirm': _("OK"),
            'cancel': _("Cancel"),
            'invalid_minutes': _("Choose between 1 and %(max)s minutes."),
            'forbidden': _("You cannot open this meeting"),
        }

    def _ems_show_code_box(self):
        """Whether the kiosk shows a box for typing a code. It is a testing aid for where there is
        no reader, and only shown outside production: the real kiosk has no box and takes nothing
        that is not typed at a reader's speed, like the clock-in kiosk. Undeclared counts as not
        production (a clean database, CI); deploy.sh always declares it."""
        return self.env['ir.config_parameter'].sudo().get_param('ems.environment_type') != 'production'

    def _ems_kiosk_status(self):
        """What the kiosk page is told about the session itself: 'open', or why it takes no tags.
        Open takes them only between its opening (the start, or earlier if whoever runs it chose so,
        see kiosk_opens_at) and the end, both included: before it the meeting has not started, after
        it the attendance is closed, whatever the session's own state."""
        self.ensure_one()
        status = {'draft': 'not_open', 'open': 'open', 'closed': 'closed'}[self.state]
        if status == 'open':
            now = fields.Datetime.now()
            if now < self.kiosk_opens_at:
                status = 'not_open'
            elif now > self.date_end:
                status = 'closed'
        return status

    def _ems_local(self, moment):
        """`moment`, a naive UTC datetime as the ORM stores it, in the company's local time."""
        return self.env['ems.datetime_utils'].utc_datetime_to_local(moment.replace(tzinfo=UTC))

    def _ems_window_label(self):
        """'17:00 - 19:00' in local time (with the dates too when it spans more than a day), for the
        kiosk to say when it takes tags."""
        self.ensure_one()
        start, end = (self._ems_local(moment) for moment in (self.date, self.date_end))
        pattern = '%H:%M' if start.date() == end.date() else '%d/%m %H:%M'
        return f"{start.strftime(pattern)} - {end.strftime(pattern)}"

    def _ems_opens_label(self):
        """'16:45': when the kiosk starts taking tags, in local time, for the kiosk to say it while
        it waits. Empty once that moment has passed, and for a session nobody has started yet (a
        draft opens when someone starts it, not at a time)."""
        self.ensure_one()
        if self.state != 'open' or fields.Datetime.now() >= self.kiosk_opens_at:
            return ''
        return self._ems_local(self.kiosk_opens_at).strftime('%H:%M')

    def _ems_kiosk_names(self, employees):
        """{employee id: the name the kiosk's lists show} for `employees`: the short one, unless
        somebody else on the company's staff would look exactly the same. Compared with the whole
        staff and not with the people of this meeting, so a name does not change on screen when
        somebody else comes in."""
        self.ensure_one()
        staff = (self.env['hr.employee.public'].search([('company_id', '=', self.company_id.id)]) | employees)
        short = {employee.id: kiosk_short_name(employee.name) for employee in staff}
        seen = Counter(remove_accents(name).casefold() for name in short.values())
        return {
            employee.id: short[employee.id] if seen[remove_accents(short[employee.id]).casefold()] == 1 else employee.name
            for employee in employees
        }

    def _ems_kiosk_progress(self):
        """Who is in and who is still to come, as the kiosk shows it: the two counters and the two
        lists, names only. The lists are what a public page hands to anyone holding the link: it
        gets a name (the short one, see kiosk_short_name), never a photo, an address or anything
        else of the person.

        'convened' are the pending lines, alphabetical (people look for their own name); 'attendees'
        the present ones, the latest arrival first. Someone justified is in neither."""
        self.ensure_one()

        names = self._ems_kiosk_names(self.line_ids.employee_id)

        def name_key(line):
            return remove_accents(names[line.employee_id.id]).casefold()

        pending = self.line_ids.filtered(lambda line: line.state == 'pending').sorted(name_key)
        present = self.line_ids.filtered(lambda line: line.state == 'present').sorted(
            lambda line: (line.checkin_time or fields.Datetime.to_datetime('1970-01-01'), line.id), reverse=True)
        return {
            'present_count': len(present),
            'pending_count': len(pending),
            'convened': [{'id': line.id, 'name': names[line.employee_id.id]} for line in pending],
            'attendees': [{
                'id': line.id,
                'name': names[line.employee_id.id],
                'time': self._ems_local(line.checkin_time).strftime('%H:%M') if line.checkin_time else '',
                'not_convened': not line.is_convened,
            } for line in present],
        }

    def _ems_kiosk_labels(self):
        """Every word the kiosk page shows, translated here (in kiosk_lang, by the caller's context)
        and handed over as a prop: the page is anonymous, so the web client's own translation loading
        does not apply to it."""
        self.ensure_one()
        return {
            'ok': _("Attendance registered"),
            'already': _("Already registered"),
            'not_convened': _("Registered, but not on the convened list"),
            'unknown': _("Unknown tag"),
            'not_open': _("Attendance has not started yet"),
            # Issue #1058: %(time)s is filled in by the page with when the kiosk opens.
            'opens_at': _("Attendance opens at %(time)s"),
            'closed': _("Attendance is closed"),
            'error': _("The tag could not be registered, try again"),
            'prompt': _("Pass your tag"),
            'type_hint': _("or type its code and press Enter"),
            'convened_people': _("Convened people"),
            'attendees': _("Attendees"),
            'all_in': _("Everyone has registered"),
            'not_convened_note': _("(not convened)"),
            'back': _("Meetings"),
        }

    def _ems_register_scan(self, barcode):
        """Register the tag `barcode` was read from. Meant to be called with sudo() from the kiosk
        route, which is anonymous. Returns what the kiosk page shows: a status ('ok', 'already',
        'unknown', 'not_convened', 'not_open' or 'closed'), who it was (when somebody matched) and
        the two counters."""
        self.ensure_one()
        status = self._ems_kiosk_status()
        if status != 'open':
            return {'status': status, 'opens_at': self._ems_opens_label(), **self._ems_kiosk_progress()}
        barcode = (barcode or '').strip()
        employee = self.env['hr.employee'].sudo().search([
            ('barcode', '=', barcode), ('company_id', '=', self.company_id.id),
        ], limit=1) if barcode else self.env['hr.employee']
        if not employee:
            return {'status': 'unknown', **self._ems_kiosk_progress()}

        line = self.line_ids.filtered(lambda item: item.employee_id.id == employee.id)
        status = 'ok'
        if line.state == 'present':
            status = 'already'
        elif line:
            self._ems_mark_scanned(line)
        else:
            status = self._ems_add_unconvened_scan(employee)
        return {
            'status': status,
            'employee_name': employee.name,
            'employee_avatar': employee.avatar_256 and image_data_uri(employee.avatar_256),
            **self._ems_kiosk_progress(),
        }

    def _ems_mark_scanned(self, line):
        line.with_context(ems_presence_scan=True).write({
            'state': 'present', 'checkin_time': fields.Datetime.now(), 'method': 'nfc',
        })
        # Every tag passed reaches the minute's lists at once, so whoever writes it sees the room
        # fill up during the meeting (issue #1059), not only when the attendance is closed.
        line._ems_sync_minutes()

    def _ems_add_unconvened_scan(self, employee):
        """Someone who was not convened passed the tag: they are there, so they are added, flagged.
        Two scans arriving together (a double tap) must not both try to create the line."""
        try:
            with self.env.cr.savepoint():
                line = self.env['ems.meeting.presence.line'].with_context(ems_presence_scan=True).create({
                    'presence_id': self.id,
                    'employee_id': employee.id,
                    'state': 'present',
                    'checkin_time': fields.Datetime.now(),
                    'method': 'nfc',
                    'is_convened': False,
                })
        except psycopg2.IntegrityError:
            return 'already'
        line._ems_sync_minutes()
        return 'not_convened'
