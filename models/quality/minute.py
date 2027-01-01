# -*- coding: utf-8 -*-

from datetime import timedelta
from email.utils import formataddr
from urllib.parse import urlencode

from lxml import html
from markupsafe import Markup
from pytz import UTC

from odoo import _, api, fields, models
from odoo.addons.resource.models.utils import Intervals
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_date, format_datetime, is_html_empty

from .common import scope_code
from .minute_type import SCOPE_FIELDS

# The task of whoever is to approve a minute sent for approval (issue #753).
APPROVAL_TASK_XMLID = 'ems.mail_activity_minute_approval'
# Every email about a meeting, sent by hand or from the minute's thread (issue #822).
MAIL_LAYOUT = 'ems.mail_layout_minutes'

# What the old free-text 'type' column held, kept in step with the new type's scope so the column
# stays meaningful for anything reading the database directly. It is no longer used by the
# application and can be dropped by a version that ships a migration for it.
_LEGACY_TYPE_BY_SCOPE = {
    'department': 'department',
    'workgroup': 'workgroup',
    'teaching_team': 'evaluation',
    'centre': 'department',
    'generic': 'department',
}


def _without_quoted_text(body):
    """What an answer says of its own: its body without the text it quotes, which Odoo marks with
    data-o-mail-quote when it files the email (odoo.tools.mail.tag_quote). False when nothing is
    left: an answer that only quotes says nothing."""
    if is_html_empty(body):
        return False
    tree = html.fromstring(f"<div>{body}</div>")
    for node in tree.xpath('//*[@data-o-mail-quote="1"]'):
        node.drop_tree()
    if not tree.text_content().strip():
        return False
    return Markup(html.tostring(tree, encoding='unicode'))


class EmsMinute(models.Model):
    _name = "ems.minute"
    _description = "Minute: a meeting minute or an evidence record, written, approved and filed."
    _inherit = ['ems.signed.record', 'ems.quality.can.edit', 'mail.thread', 'mail.activity.mixin']
    _order = "date desc, id desc"
    _sql_constraints = [
        ('unique_code', 'unique (code)', "Another minute already uses this code."),
    ]

    # A meeting goes through one more stage than any other signed record: once it has been
    # prepared and called, it is held - and that is when its minute gets written.
    state = fields.Selection(selection_add=[('meeting', "Meeting"), ('to_approve',)], ondelete={'meeting': 'set default'})
    name = fields.Char(string="Title", compute="_compute_name", store=True, readonly=False, tracking=True)
    type_id = fields.Many2one(string="Type", comodel_name="ems.minute.type", required=True, ondelete='restrict', tracking=True)
    type_kind = fields.Selection(string="Kind", related="type_id.kind", store=True)
    scope_kind = fields.Selection(string="Scope kind", related="type_id.scope_kind")
    start_datetime = fields.Datetime(
        string="Date and time",
        default=lambda self: self._default_start_datetime(),
        tracking=True,
        help="When the meeting starts. The minute's date, its time and its course follow from it.",
    )
    time = fields.Char(string="Time", help="As the minute states it, for example 12:00.")
    duration = fields.Float(string="Duration", default=1.0, help="In hours. It gives the meeting its end in the calendar and, with the NFC tag, attendance is only taken between the start and the end.")
    nature = fields.Selection(
        string="Nature",
        selection=[("ordinary", "Ordinary"), ("extraordinary", "Extraordinary")],
        required=True,
        default="ordinary",
    )
    modality = fields.Selection(
        string="Modality",
        selection=[("in-person", "In-person"), ("online", "Online"), ("hybrid", "Hybrid"), ("email", "By email")],
        required=True,
        default="in-person",
    )
    space_id = fields.Many2one(string="Room", comodel_name="ems.space")
    place_text = fields.Char(string="Place", help="For a meeting held somewhere that is not a room of the centre: a video call, a mailing list.")
    place_name = fields.Char(string="Where", compute="_compute_place_name")
    # The room is held through a reservation of its own (issue #475), so a meeting and a teacher
    # asking for the same room go through the same check. See '_ems_sync_space_reservation'.
    space_reservation_ids = fields.One2many(
        string="Room reservation", comodel_name="ems.space_reservation", inverse_name="minute_id", copy=False)
    # Issue #911: the creator's own reservations of the room overlapping the meeting, which the
    # meeting may take over instead of refusing the save. The checkbox is the confirmation (Odoo's
    # form has no "confirm on save" without custom JS); its inverse does the taking over.
    absorbable_reservation_ids = fields.Many2many(
        string="Own reservations of the room", comodel_name="ems.space_reservation",
        compute="_compute_absorbable_reservation_ids")
    absorb_reservation_message = fields.Text(
        string="Own reservation of the room", compute="_compute_absorbable_reservation_ids")
    absorb_own_reservation = fields.Boolean(
        string="Use my reservation", compute="_compute_absorb_own_reservation",
        inverse="_inverse_absorb_own_reservation",
        help="The meeting takes over your own reservation of this room for the time it lasts; the rest of it stays reserved for you.")

    # Scope. Exactly one of these is meaningful, decided by the type's own scope_kind.
    department_id = fields.Many2one(string="Department", comodel_name="hr.department", tracking=True)
    workgroup_id = fields.Many2one(string="Workgroup", comodel_name="ems.workgroup", tracking=True)
    group_id = fields.Many2one(string="Group", comodel_name="ems.group", tracking=True)
    is_centre = fields.Boolean(string="Centre-wide")
    # What the scope dropdowns offer: only the user's own departments, groups or workgroups when
    # that is all they can start this kind of minute for (ems.minute.type.starter_scope).
    start_scope_restricted = fields.Boolean(string="Scope limited to the user's own", compute="_compute_start_scope")
    start_department_ids = fields.Many2many(string="Departments it can be started for", comodel_name="hr.department", compute="_compute_start_scope")
    start_group_ids = fields.Many2many(string="Groups it can be started for", comodel_name="ems.group", compute="_compute_start_scope")
    start_workgroup_ids = fields.Many2many(string="Workgroups it can be started for", comodel_name="ems.workgroup", compute="_compute_start_scope")
    # Only for a type whose scope is 'generic': which of the scopes above this particular minute has.
    # No default: whoever writes the minute chooses the one that fits the meeting (issue #821).
    scope_choice = fields.Selection(
        string="Scope of the meeting",
        selection=[
            ('none', "No particular scope"),
            ('department', "A department"),
            ('workgroup', "A workgroup"),
            ('group', "A group's teaching team"),
            ('centre', "The whole centre"),
        ],
    )
    code_preview = fields.Char(
        string="Code of the minute",
        compute="_compute_code_preview",
        help="The code the minute gets when it is saved, built up as its type, scope and date are filled in.",
    )
    scope_name = fields.Char(string="Scope", compute="_compute_scope_name", store=True)
    course_id = fields.Many2one(
        string="Course",
        comodel_name="ems.course",
        required=True,
        default=lambda self: self.env['ems.course'].search([('is_current', '=', True)], limit=1),
    )

    attendee_ids = fields.Many2many(
        string="Attendees",
        comodel_name="hr.employee.public",
        relation="ems_minute_attendee_rel",
        column1="minute_id",
        column2="employee_id",
    )
    absentee_ids = fields.Many2many(
        string="Absentees",
        comodel_name="hr.employee.public",
        relation="ems_minute_absentee_rel",
        column1="minute_id",
        column2="employee_id",
    )
    absence_notes = fields.Char(string="About the absences", help="For example, which of them were justified.")
    # Who EMS itself moved to the absentees for having an absence during the meeting (attendance
    # written by hand): the only ones it brings back if that absence goes away, and never moved
    # again once the writer puts them back among the attendees.
    on_leave_ids = fields.Many2many(
        string="On leave",
        comodel_name="hr.employee.public",
        relation="ems_minute_on_leave_rel",
        column1="minute_id",
        column2="employee_id",
        copy=False,
    )
    # People from outside EMS (a student's family, a teacher from another school): no tag and no
    # employee record, so they are written down by hand whatever the attendance mode.
    guest_ids = fields.One2many(string="People from outside", comodel_name="ems.minute.guest", inverse_name="minute_id")
    # The guests' table only takes room when it is used: ticked by hand to start adding people, and
    # on by itself for a minute that already has some. Never stored.
    show_guests = fields.Boolean(string="Add people from outside EMS", compute="_compute_show_guests", readonly=False)
    attendee_count = fields.Integer(string="Number of attendees", compute="_compute_attendee_count")
    attendance_mode = fields.Selection(
        string="Attendance",
        selection=[('manual', "Written by hand"), ('nfc', "With the NFC tag")],
        required=True,
        default='manual',
        tracking=True,
        help="By hand, whoever writes the minute ticks who attended. With the NFC tag, each person "
             "passes theirs at the meeting's kiosk and the lists fill in by themselves.",
    )
    call_sent_datetime = fields.Datetime(string="Call sent on", readonly=True, copy=False, tracking=True)
    call_recipient_count = fields.Integer(string="People the call was sent to", readonly=True, copy=False)
    presence_id = fields.Many2one(string="Attendance session", comodel_name="ems.meeting.presence", ondelete='set null', readonly=True, copy=False, index='btree_not_null')
    # Read with sudo: whoever writes a minute runs its attendance, but the sessions themselves are
    # managed by the head of studies and the secretariat only.
    presence_state = fields.Selection(string="Attendance session state", related="presence_id.state", compute_sudo=True)

    previous_minute_id = fields.Many2one(string="Previous minute", comodel_name="ems.minute", ondelete='set null')
    can_open_previous = fields.Boolean(string="Can open the previous minute", compute="_compute_can_open_previous")
    previous_approved = fields.Selection(
        string="Previous minute approved",
        selection=[('yes', "Approved"), ('with_changes', "Approved with changes"), ('no', "Not approved"), ('na', "Not applicable")],
        default='na',
    )
    previous_approval_notes = fields.Text(string="Notes on the previous minute")

    agenda_ids = fields.One2many(string="Items to discuss", comodel_name="ems.minute.agenda", inverse_name="minute_id")
    agenda_html = fields.Html(
        string="Agenda",
        compute="_compute_agenda_html",
        sanitize=False,
        help="The meeting's agenda as it is sent with the call, put together from the sections of the "
             "minute type and the items to discuss.",
    )
    section_value_ids = fields.One2many(string="Sections", comodel_name="ems.minute.section.value", inverse_name="minute_id")
    agreement_ids = fields.One2many(string="Agreements", comodel_name="ems.quality.action", inverse_name="minute_id")
    followed_agreement_ids = fields.Many2many(
        string="Agreements followed up",
        comodel_name="ems.quality.action",
        relation="ems_minute_followed_agreement_rel",
        column1="minute_id",
        column2="action_id",
        help="Agreements of earlier minutes of the same scope that were still open and got reviewed here.",
    )
    agreement_review_ids = fields.One2many(string="Agreements reviewed", comodel_name="ems.minute.agreement.review", inverse_name="minute_id")
    pending_topic_ids = fields.One2many(string="Pending topics", comodel_name="ems.minute.pending.topic", inverse_name="minute_id")
    # A meeting held by email (issue #822): until when the participants answer the thread.
    reply_deadline = fields.Date(
        string="Answers until",
        tracking=True,
        help="The last day to take part, stated in the email that opens the thread. Whoever writes the minute closes it by sending it for approval.",
    )
    can_intervene = fields.Boolean(string="Can take part", compute="_compute_can_intervene")
    # Issue #803: the files that go with the minute (a budget, a report...), uploaded from the
    # writer's computer.
    annex_attachment_ids = fields.Many2many(
        string="Attached files",
        comodel_name="ir.attachment",
        relation="ems_minute_annex_attachment_rel",
        column1="minute_id",
        column2="attachment_id",
    )

    redactor_employee_id = fields.Many2one(
        string="Written by",
        comodel_name="hr.employee.public",
        default=lambda self: self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1),
        tracking=True,
    )
    approver_role_id = fields.Many2one(string="Approved by (post)", comodel_name="ems.role", tracking=True)
    # The person, not the post: proposed from whoever answers for the scope that meets, and free to
    # be anybody else. Once approved it says who actually did.
    approver_employee_id = fields.Many2one(string="Approved by", comodel_name="hr.employee.public", copy=False, tracking=True)
    approver_candidate_ids = fields.Many2many(
        string="Who usually approves it",
        comodel_name="hr.employee.public",
        compute="_compute_approver_candidate_ids",
        help="The people who answer for the scope that meets: they come first when choosing who approves the minute.",
    )
    approval_date = fields.Date(string="Approved on", readonly=True, copy=False)
    # Who sent it for approval and when, for the stamp under the writer's name in the PDF: the
    # writer's side of the signature, as approval_date and approver_employee_id are the approver's.
    submission_date = fields.Date(string="Sent for approval on", readonly=True, copy=False)
    submitted_by_id = fields.Many2one(string="Sent for approval by", comodel_name="res.users", readonly=True, copy=False)
    can_approve = fields.Boolean(string="Can approve", compute="_compute_can_approve", help="Whether the current user is the one who approves this minute.")
    can_reopen = fields.Boolean(string="Can reopen", compute="_compute_can_reopen",
                                help="Whether the current user may take back the approval of this minute to change it.")
    # Whoever may stand in for the person named to approve it: that person and their chain of
    # command (hr.employee.tutor_scope_user_ids: every chief above them, the Director). Searchable
    # for the record rules; not stored, so it always follows the current hierarchy.
    approver_scope_user_ids = fields.Many2many(
        string="Who can approve it", comodel_name="res.users",
        compute="_compute_approver_scope_user_ids", search="_search_approver_scope_user_ids", compute_sudo=True)
    # Whoever writes the minute and everybody above them in the chain of command (their Seminar or
    # Department Chief, Head or Deputy Head of Studies, the Director): they may write it too.
    # compute_sudo, as above: Odoo checks record rules in memory, which computes these fields.
    redactor_scope_user_ids = fields.Many2many(
        string="Chain of command of whoever writes it", comodel_name="res.users",
        compute="_compute_redactor_scope_user_ids", search="_search_redactor_scope_user_ids", compute_sudo=True)

    # Sections that carry a table of their own.
    member_line_ids = fields.One2many(string="Team members", comodel_name="ems.minute.member.line", inverse_name="minute_id")
    objective_line_ids = fields.One2many(string="Objectives", comodel_name="ems.minute.objective.line", inverse_name="minute_id")
    team_date_from = fields.Date(string="Team starts")
    team_date_to = fields.Date(string="Team ends")
    section_kinds = fields.Char(compute="_compute_section_kinds",
                                help="The kinds of section the minute's type has, comma-separated: which blocks the form shows.")

    abstract = fields.Char(string="Abstract or main topic", size=255)
    # Superseded by type_id; kept only so the existing NOT NULL column stays populated, and
    # computed so it still says something sensible to anyone reading the table directly.
    type = fields.Selection(
        string="Type (legacy)",
        selection=[("department", "Department meeting"), ("workgroup", "Workgroup meeting"), ("evaluation", "Evaluation meeting")],
        compute="_compute_legacy_type",
        store=True,
        readonly=True,
    )

    @api.model
    def _default_start_datetime(self):
        """The next full hour, which is when meetings start more often than not."""
        return fields.Datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

    # Not on the date: moving the meeting (opening a thread does) must not undo a title of one's own.
    @api.depends('type_id', 'scope_name')
    def _compute_name(self):
        # Stored, so written in the centre's language whoever triggers it: a minute's title must not
        # depend on the language of the teacher who happened to create it.
        for minute in self:
            if not minute.type_id:
                minute.name = minute.name or ""
                continue
            type_name = minute.type_id.with_env(minute.env['res.company']._ems_centre_env()).name
            scope = minute.scope_name
            minute.name = f"{type_name} - {scope}" if scope else type_name

    def _ems_agenda_entries(self):
        """The points of the agenda, in order, as (title, [sub-items]).

        Nobody writes the agenda: it follows from the minute. The sections its type marks as part
        of the agenda give the points - approving the previous minute only when there is one,
        following up the agreements only when some are still open - and the section of kind
        'agenda' unfolds into the items to discuss, the only part that is typed in.

        Open agreements are followed up in every meeting that has them (the minute shows their
        block whatever its type), so the agenda announces it even when the type leaves that section
        out, e.g. the staff meeting: right after approving the previous minute."""
        self.ensure_one()
        sections = self.type_id.section_ids.sorted('sequence').mapped('section_id').filtered('in_agenda')
        if self.followed_agreement_ids and 'agreement_followup' not in sections.mapped('kind'):
            followup = self.env['ems.minute.section'].search([('kind', '=', 'agreement_followup')], limit=1)
            position = next((index + 1 for index, section in enumerate(sections) if section.kind == 'previous_approval'), 0)
            sections = sections[:position] + followup + sections[position:]
        entries = []
        for section in sections:
            if section.kind == 'previous_approval' and not self.previous_minute_id:
                continue
            if section.kind == 'agreement_followup' and not self.followed_agreement_ids:
                continue
            items = self.agenda_ids.sorted('sequence').mapped('name') if section.kind == 'agenda' else []
            entries.append((section.name, [item for item in items if item]))
        return entries

    @api.depends('type_id', 'previous_minute_id', 'followed_agreement_ids', 'agenda_ids.name', 'agenda_ids.sequence')
    def _compute_agenda_html(self):
        for minute in self:
            points = Markup()
            for title, items in minute._ems_agenda_entries():
                sub_list = Markup("<ol>%s</ol>") % Markup().join(Markup("<li>%s</li>") % item for item in items) if items else Markup()
                points += Markup("<li>%s%s</li>") % (title, sub_list)
            minute.agenda_html = Markup("<ol>%s</ol>") % points if points else False

    @api.depends_context('uid')
    @api.depends('previous_minute_id')
    def _compute_can_open_previous(self):
        readable = self.previous_minute_id._filtered_access('read')
        for minute in self:
            minute.can_open_previous = bool(minute.previous_minute_id & readable)

    @api.depends('type_id.section_ids.kind')
    def _compute_section_kinds(self):
        for minute in self:
            minute.section_kinds = ",".join(minute.type_id.section_ids.mapped('kind'))

    @api.depends('code', 'type_id', 'department_id', 'workgroup_id', 'group_id', 'is_centre', 'scope_choice', 'course_id')
    def _compute_code_preview(self):
        for minute in self:
            minute.code_preview = minute.code or minute._ems_code_preview()

    @api.depends('department_id', 'workgroup_id', 'group_id', 'is_centre')
    def _compute_scope_name(self):
        # Stored: in the centre's language, like the title built from it.
        for minute in self:
            minute.scope_name = minute.with_env(minute.env['res.company']._ems_centre_env())._scope_label()

    @api.depends('space_id', 'place_text', 'modality')
    def _compute_place_name(self):
        for minute in self:
            if minute.modality == 'email':
                minute.place_name = minute.env._("By email")
                continue
            # The room as the centre names it everywhere else, with its code: "Stallman (0.01)".
            # A hybrid meeting has both a room and somewhere to connect to.
            minute.place_name = " - ".join(filter(None, [minute.space_id.display_name, minute.place_text]))

    @api.depends('space_id', 'start_datetime', 'duration', 'modality')
    @api.depends_context('uid')
    def _compute_absorbable_reservation_ids(self):
        Reservation = self.env['ems.space_reservation']
        utils = self.env['ems.datetime_utils']
        for minute in self:
            minute.absorbable_reservation_ids = Reservation
            minute.absorb_reservation_message = False
            if not minute._ems_wants_room():
                continue
            start, end = minute._ems_room_span()
            # Who the meeting's reservation is made for: its creator, or whoever is creating it.
            owners = minute._origin.create_uid or self.env.user
            # An evaluation board is also dated by the Head of Studies, over their own reservation.
            if minute.grade_round:
                owners |= self.env.user
            holders = {holder['reservation_id']: holder for holder in minute.space_id._get_space_busy(
                start, end, exclude_reservations=minute._origin.space_reservation_ids) if holder['reservation_id']}
            own = Reservation.browse(holders).sudo().filtered(
                lambda reservation: reservation.user_id in owners and not reservation.minute_id)
            if not own:
                continue
            minute.absorbable_reservation_ids = own.sudo(False)
            lines = []
            for reservation in own:
                holder = holders[reservation.id]
                kept = [_("from %(start)s to %(end)s",
                          start=utils.utc_datetime_to_local(UTC.localize(part_start)).strftime('%H:%M'),
                          end=utils.utc_datetime_to_local(UTC.localize(part_end)).strftime('%H:%M'))
                        for part_start, part_end in self._ems_parts_outside(reservation, start, end)]
                args = {'space': reservation.space_id.display_name, 'day': holder['start'].strftime('%d/%m/%Y'),
                        'start': holder['start'].strftime('%H:%M'), 'end': holder['end'].strftime('%H:%M')}
                lines.append(_("You have %(space)s reserved on %(day)s from %(start)s to %(end)s.", **args) + " " + (
                    _("The meeting will take over the time it lasts; %(kept)s will stay reserved for you.",
                      kept=_("%(first)s and %(second)s", first=kept[0], second=kept[1]) if len(kept) == 2 else kept[0])
                    if kept
                    else _("The meeting will take that reservation over.")))
            minute.absorb_reservation_message = "\n".join(lines)

    def _compute_absorb_own_reservation(self):
        # Never remembered: it is asked again whenever the meeting lands on an own reservation.
        self.absorb_own_reservation = False

    def _inverse_absorb_own_reservation(self):
        """Takes the creator's own reservations over: each keeps only what lies outside the
        meeting (deleted when covered entirely, shortened, or split in two when the meeting is in
        the middle). Runs inside create/write, before '_ems_sync_space_reservation' makes the
        meeting's own reservation. Under sudo(): a secretary may be saving the creator's minute."""
        for minute in self.filtered('absorb_own_reservation'):
            start, end = minute._ems_room_span()
            for reservation in minute.absorbable_reservation_ids.sudo():
                parts = self._ems_parts_outside(reservation, start, end)
                if not parts:
                    reservation.unlink()
                    continue
                # Shortened first, so the second part's copy does not clash with the original.
                spans = [{'start_datetime': part_start, 'duration': (part_end - part_start).total_seconds() / 3600}
                         for part_start, part_end in parts]
                reservation.write(spans[0])
                for span in spans[1:]:
                    reservation.copy(span)
        # What was absorbable changed without any of the computes' dependencies changing: the form
        # re-reads them right after saving.
        self.invalidate_recordset(['absorbable_reservation_ids', 'absorb_reservation_message', 'absorb_own_reservation'])

    @api.model
    def _ems_parts_outside(self, reservation, start, end):
        """What of `reservation` lies outside [start, end): zero, one or two (start, end) spans."""
        return [(part_start, part_end) for part_start, part_end, _records in
                Intervals([(reservation.start_datetime, reservation.end_datetime, reservation)])
                - Intervals([(start, end, reservation)])]

    def _ems_wants_room(self):
        """Whether the meeting holds its room: in person or hybrid, with a start and a duration."""
        self.ensure_one()
        return bool(self.space_id and self.modality in ('in-person', 'hybrid')
                    and self.start_datetime and self.duration > 0)

    def _ems_room_span(self):
        self.ensure_one()
        return self.start_datetime, self.start_datetime + timedelta(hours=self.duration)

    @api.depends('guest_ids')
    def _compute_show_guests(self):
        for minute in self:
            minute.show_guests = bool(minute.guest_ids)

    @api.depends('attendee_ids', 'guest_ids.attended')
    def _compute_attendee_count(self):
        for minute in self:
            minute.attendee_count = len(minute.attendee_ids) + len(minute.guest_ids.filtered('attended'))

    @api.depends('type_id')
    def _compute_legacy_type(self):
        for minute in self:
            minute.type = _LEGACY_TYPE_BY_SCOPE.get(minute.type_id.scope_kind, 'department')

    @api.depends_context('uid')
    @api.depends('type_id')
    def _compute_start_scope(self):
        for minute in self:
            minute_type = minute.type_id
            restricted = bool(minute_type) and not minute_type._ems_starts_anywhere()
            records = restricted and minute_type._ems_scope_records()
            minute.start_scope_restricted = restricted
            for kind, field_name in SCOPE_FIELDS.items():
                minute[f"start_{field_name}s"] = records if records and minute_type.scope_kind == kind else False

    @api.constrains('type_id', 'department_id', 'workgroup_id', 'group_id')
    def _check_can_start(self):
        """Only whoever can start a kind of minute creates one or moves it to another scope (see
        ems.minute.type.starter_role_ids and starter_scope), checked as the user making the change."""
        for minute in self:
            field_name = SCOPE_FIELDS.get(minute.type_id.scope_kind)
            scope_record = minute[field_name] if field_name else False
            if not minute.type_id._ems_can_start(scope_record):
                if scope_record:
                    raise ValidationError(_("You cannot start a minute of type \"%(type)s\" for %(scope)s.",
                                            type=minute.type_id.name, scope=scope_record.display_name))
                raise ValidationError(_("You cannot start a minute of type \"%s\".", minute.type_id.name))

    @api.constrains('modality', 'type_id')
    def _check_email_modality(self):
        for minute in self:
            if minute.modality == 'email' and (minute.type_kind != 'meeting' or not minute.type_id._has_section('requests')):
                raise ValidationError(_("A meeting can only be held by email when its type of minute has a section for any other business: "
                                        "that is where the answers are written."))

    @api.constrains('type_id', 'scope_choice', 'department_id', 'workgroup_id', 'group_id')
    def _check_scope_is_set(self):
        """The form asks for the scope; this keeps a minute created by code from going without it."""
        messages = {
            'scope_choice': _("Choose the scope of the meeting."),
            'department_id': _("Choose the department the meeting belongs to."),
            'workgroup_id': _("Choose the workgroup the meeting belongs to."),
            'group_id': _("Choose the group whose teaching team meets."),
        }
        for minute in self:
            missing = minute._ems_missing_scope_field()
            if missing:
                raise ValidationError(messages[missing])

    @api.constrains('attendee_ids', 'absentee_ids')
    def _check_attendee_not_absent(self):
        for minute in self:
            both = minute.attendee_ids & minute.absentee_ids
            if both:
                raise ValidationError(_("%s cannot be both among the attendees and the absentees.", ", ".join(both.mapped('name'))))

    @api.onchange('type_id')
    def _onchange_type_id(self):
        """Lay out the minute as its type declares it, and preload what EMS already knows."""
        if not self.type_id:
            return
        self.template_document_id = self.type_id.template_document_id
        self.approver_role_id = self.type_id.approver_role_id
        scope_kind = self.type_id.scope_kind
        # A scope left over from the type chosen before would number the minute under it.
        if scope_kind != 'generic':
            self.scope_choice = False
            if scope_kind != 'department':
                self.department_id = False
            if scope_kind != 'workgroup':
                self.workgroup_id = False
            if scope_kind != 'teaching_team':
                self.group_id = False
        self.is_centre = scope_kind == 'centre'
        self._ems_build_sections()

    @api.onchange('modality')
    def _onchange_modality(self):
        # A meeting held by email has no kiosk: whoever answers counts as present.
        if self.modality == 'email':
            self.attendance_mode = 'manual'

    @api.onchange('scope_choice')
    def _onchange_scope_choice(self):
        if self.scope_kind != 'generic':
            return
        if self.scope_choice != 'department':
            self.department_id = False
        if self.scope_choice != 'workgroup':
            self.workgroup_id = False
        if self.scope_choice != 'group':
            self.group_id = False
        self.is_centre = self.scope_choice == 'centre'

    @api.onchange('start_datetime')
    def _onchange_start_datetime(self):
        if self.start_datetime:
            self.update(self._ems_vals_from_start(self.start_datetime))

    @api.onchange('department_id', 'workgroup_id', 'group_id', 'is_centre')
    def _onchange_scope(self):
        if self.type_id:
            self._ems_preload_attendees()
            self._ems_preload_previous()
            self._ems_preload_team()
            self.approver_employee_id = self._ems_approver_candidates()[:1]

    @api.model
    def _ems_vals_from_start(self, start):
        """What follows from when the meeting starts: its date and time as the centre reads them
        (the company's timezone, never UTC), and the course that day belongs to."""
        local = self.env['ems.datetime_utils'].utc_datetime_to_local(fields.Datetime.to_datetime(start))
        vals = {'date': local.date(), 'time': local.strftime('%H:%M')}
        # A course runs from 1 September to 31 August.
        course = self.env['ems.course'].search([('start', '=', local.year if local.month >= 9 else local.year - 1)], limit=1)
        if course:
            vals['course_id'] = course.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('date') and 'start_datetime' not in vals:
                # A minute dated by code (an import, a migration of older minutes) keeps that
                # date: the default start would move it to today.
                vals['start_datetime'] = False
            elif 'start_datetime' not in vals:
                vals['start_datetime'] = self._default_start_datetime()
            if vals.get('start_datetime'):
                derived = self._ems_vals_from_start(vals['start_datetime'])
                vals.update({key: value for key, value in derived.items() if key != 'course_id' or not vals.get('course_id')})
        minutes = super().create(vals_list)
        minutes._ems_link_annex_files()
        for minute in minutes:
            # The onchange only fires in the form: a minute created by code, by an import or by a
            # future wizard must end up laid out the same way, or its PDF would quote no template.
            if not minute.template_document_id:
                minute.template_document_id = minute.type_id.template_document_id
            if not minute.approver_role_id:
                minute.approver_role_id = minute.type_id.approver_role_id
            if minute.modality == 'email' and minute.attendance_mode != 'manual':
                minute.attendance_mode = 'manual'
            if minute.type_id.scope_kind == 'centre' and not minute.is_centre:
                minute.is_centre = True
            if not minute.approver_employee_id:
                minute.approver_employee_id = minute._ems_approver_candidates()[:1]
            if not minute.section_value_ids:
                minute._ems_build_sections()
            if not minute.attendee_ids:
                minute._ems_preload_attendees()
            minute._ems_sync_leaves()
            if not minute.previous_minute_id:
                minute._ems_preload_previous()
            if not minute.member_line_ids:
                minute._ems_preload_team()
            if not minute.code:
                minute.code = minute._ems_next_code()
        minutes._ems_sync_presence()
        minutes._ems_sync_space_reservation()
        return minutes

    def write(self, vals):
        if vals.get('start_datetime'):
            derived = self._ems_vals_from_start(vals['start_datetime'])
            vals = {**derived, **vals, 'date': derived['date'], 'time': derived['time']}
        threads = self.filtered(lambda minute: minute.modality == 'email' and minute.state in ('meeting', 'to_approve')) \
            if {'attendee_ids', 'absentee_ids'} & set(vals) else self.browse()
        convened_before = {minute.id: minute.attendee_ids | minute.absentee_ids for minute in threads}
        result = super().write(vals)
        for minute in threads:
            minute._ems_thread_unsubscribe(convened_before[minute.id] - minute.attendee_ids - minute.absentee_ids)
        if 'annex_attachment_ids' in vals:
            self._ems_link_annex_files()
        if {'attendance_mode', 'start_datetime', 'duration', 'attendee_ids', 'state'} & set(vals) \
                and not self.env.context.get('ems_leave_sync'):
            self._ems_sync_leaves()
        if {'attendance_mode', 'start_datetime', 'duration', 'space_id'} & set(vals):
            self._ems_sync_presence()
        elif 'state' in vals:
            self._ems_sync_presence_state()
        if {'start_datetime', 'duration', 'space_id', 'modality'} & set(vals):
            self._ems_sync_space_reservation()
        if {'state', 'approver_employee_id', 'approver_role_id'} & set(vals):
            self._ems_sync_approval_task()
        if vals.get('state') == 'approved':
            self._ems_announce_agreements()
        return result

    def _ems_sync_space_reservation(self):
        """Keeps the room's reservation in line with the meeting: one while it is held in a room
        (in person or hybrid, with a start and a duration), none otherwise. Written under sudo()
        for the person who created the minute: whoever edits it later (a secretary, an approver)
        did not ask for the room. A room that is taken makes the save fail, with the reservation's
        own message."""
        Reservation = self.env['ems.space_reservation'].sudo()
        for minute in self:
            reservation = minute.space_reservation_ids
            if not minute._ems_wants_room():
                reservation.sudo().unlink()
                continue
            vals = {'space_id': minute.space_id.id, 'start_datetime': minute.start_datetime,
                    'duration': minute.duration, 'reason': minute.display_name}
            if reservation:
                reservation.sudo().write(vals)
            else:
                Reservation.create({**vals, 'minute_id': minute.id, 'user_id': minute.create_uid.id})

    def _ems_link_annex_files(self):
        """A file uploaded while the minute was still unsaved belongs to no record, so only whoever
        uploaded it could open it: it becomes the minute's, readable by whoever reads the minute.
        Only the files the person saving uploaded, never somebody else's."""
        for minute in self:
            minute.annex_attachment_ids.filtered(
                lambda attachment: not attachment.res_id and (self.env.su or attachment.create_uid == self.env.user)
            ).write({'res_model': self._name, 'res_id': minute.id})

    # --- Telling the people concerned (issue #753) -----------------------------------------------

    def _ems_approver_users(self):
        """Who gets the approval task: the person named to approve it, or else the holders of the
        post that approves it."""
        self.ensure_one()
        minute = self.sudo()
        users = minute.approver_employee_id.user_id or minute.approver_role_id.employee_ids.user_id
        return users.filtered(lambda user: user.active and not user.share)

    def _ems_sync_approval_task(self):
        """An "Approve the minute" task, due the day it is sent, for whoever is to approve it while
        it waits for approval: done once approved, gone if it goes back to the meeting or to draft
        or somebody else is named (mail.thread._ems_sync_user_tasks)."""
        activity_type = self.env.ref(APPROVAL_TASK_XMLID)
        today = self.env['ems.datetime_utils'].get_local_today()
        for minute in self.sudo():
            users = minute._ems_approver_users() if minute.state == 'to_approve' else self.env['res.users']
            minute._ems_sync_user_tasks(activity_type, users, today, done=minute.state == 'approved')

    def _ems_announce_agreements(self):
        """Once the minute is approved, its agreements reach their responsible people: a task for
        each open one (and a notice when it is due later), a notice for each one agreed and done in
        the meeting, and the follow-up written for each agreement it reviewed. Never the people
        involved: the minute itself tells them. Approved again after being reopened, only what
        changed is told again: the tasks follow the agreements as they now stand, and a notice
        already given in the same words is not repeated."""
        for minute in self.sudo():
            agreements = minute.agreement_ids
            agreements._ems_sync_tasks()
            for action in agreements.filtered('minute_followup_id'):
                action._ems_queue_notice(action._ems_responsible_users() - self.env.user, 'done_in_meeting', once=True)
            for review in minute.agreement_review_ids.filtered('followup_id'):
                action = review.action_id
                action._ems_queue_notice(action._ems_responsible_users() - self.env.user, 'followup', review.followup_id, once=True)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        """Only a minute still in draft can be deleted (one created by mistake): from the meeting on,
        it is a record of what happened. Its attendance session goes with it while nobody has
        passed a tag yet."""
        if any(minute.state != 'draft' for minute in self):
            raise UserError(_("Only a minute still in draft can be deleted."))
        self.mapped('presence_id').sudo().filtered(lambda presence: presence.state == 'draft').unlink()

    def _scope_label(self):
        self.ensure_one()
        if self.department_id:
            return self.department_id.name
        if self.workgroup_id:
            return self.workgroup_id.name
        if self.group_id:
            return self.group_id.name
        return _("Centre") if self.is_centre else ""

    def _ems_scope_code(self):
        self.ensure_one()
        if self.group_id:
            return self.group_id.name.upper().replace(' ', '')
        record = self.department_id or self.workgroup_id
        if record and scope_code(record):
            return scope_code(record)
        # Centre-wide minutes hang off no department, so the type itself is the numbering scope:
        # that keeps a staff meeting from sharing a counter with the management review.
        return (self.type_id.code or "CEN").upper()

    def _ems_missing_scope_field(self):
        """The field still to fill in for the minute to have the scope its type asks for, or None:
        a generic minute first needs its scope chosen, then the record that scope names."""
        self.ensure_one()
        scope_kind = self.type_id.scope_kind
        if scope_kind == 'generic':
            if not self.scope_choice:
                return 'scope_choice'
            scope_kind = {'group': 'teaching_team'}.get(self.scope_choice, self.scope_choice)
        field_name = SCOPE_FIELDS.get(scope_kind)
        return field_name if field_name and not self[field_name] else None

    def _ems_scope_is_set(self):
        """Whether the minute already has the scope its type asks for, which is what its code is
        numbered under."""
        self.ensure_one()
        return bool(self.type_id) and not self._ems_missing_scope_field()

    def _ems_course_short_code(self):
        self.ensure_one()
        return self.course_id.short_code or (self.course_id.name or '').replace(' ', '')

    def _ems_sequence_code(self):
        self.ensure_one()
        return f"ems.minute.{self._ems_scope_code()}.{self._ems_course_short_code()}"

    def _ems_code_preview(self):
        """The code as far as it can be told before saving: each part appears once the field it
        comes from is filled in, and the number is the one the next minute of that scope and
        course would get. Nothing is reserved: the real code is issued on saving."""
        self.ensure_one()
        if not self.type_id or not self._ems_scope_is_set():
            return "ACTA"
        parts = ["ACTA", self._ems_scope_code()]
        if self.course_id:
            sequence = self.env['ir.sequence'].sudo().search([('code', '=', self._ems_sequence_code())], limit=1)
            parts += [self._ems_course_short_code(), f"{sequence.number_next_actual if sequence else 1:03d}"]
        return "-".join(parts)

    def _ems_next_code(self):
        self.ensure_one()
        scope_code = self._ems_scope_code()
        short_code = self._ems_course_short_code()
        sequence_code = self._ems_sequence_code()
        sequence = self.env['ir.sequence'].sudo().search([('code', '=', sequence_code)], limit=1)
        if not sequence:
            sequence = self.env['ir.sequence'].sudo().create({
                'name': f"Minutes {scope_code} {short_code}",
                'code': sequence_code,
                'prefix': f"ACTA-{scope_code}-{short_code}-",
                'padding': 3,
                'implementation': 'no_gap',
            })
        return sequence.next_by_id()

    def _ems_build_sections(self):
        """Give the minute the sections its type declares, in order, keeping whatever was already
        written in sections the type still has."""
        self.ensure_one()
        written = {value.section_id.id: value for value in self.section_value_ids if value.content}
        commands = [(5, 0, 0)]
        for line in self.type_id.section_ids.sorted('sequence'):
            existing = written.get(line.section_id.id)
            commands.append((0, 0, {
                'section_id': line.section_id.id,
                'sequence': line.sequence,
                'content': existing.content if existing else False,
            }))
        self.section_value_ids = commands

    def _ems_preload_attendees(self):
        """Fill the attendee list from the scope, which is the single biggest saving of this whole
        feature: a staff meeting has around a hundred attendees. Same rule as an attendance
        session's convened list (ems.meeting.presence._ems_convened_employees)."""
        self.ensure_one()
        employees = self.env['ems.meeting.presence']._ems_convened_employees(
            self._ems_presence_scope(), self.env.company, self.department_id, self.workgroup_id, self.group_id)
        if employees:
            # A new list: whoever EMS had moved for an absence is looked at again afterwards (by
            # create(), or on saving the form). update() assigns field by field, hence the order
            # (nobody on both lists at any point) and the context (no look at the absences halfway).
            self.with_context(ems_leave_sync=True).update({
                'absentee_ids': [(6, 0, (self.absentee_ids - employees).ids)],
                'attendee_ids': [(6, 0, employees.ids)],
                'on_leave_ids': [(5, 0, 0)],
            })

    def _ems_sync_leaves(self):
        """Attendance written by hand: move to the absentees whoever has an absence during the
        meeting, noting it without saying why, as the NFC attendance does
        (ems.meeting.presence._ems_sync_leaves). Run when the minute is created, when its time or
        its attendees change and when it moves to the meeting, so an absence filed in between still
        counts. Somebody EMS moved goes back to the attendees once their absence is gone, unless the
        writer already decided otherwise; somebody the writer put back among the attendees stays."""
        note = self.env['ems.meeting.presence']._ems_leave_note()
        for minute in self.filtered(lambda item: item.attendance_mode == 'manual' and item.type_kind == 'meeting'
                                    and item.state in ('draft', 'meeting') and item.start_datetime):
            end = minute.start_datetime + timedelta(hours=max(minute.duration, 0.0))
            on_leave = self.env['ems.meeting.presence']._ems_on_leave(
                minute.attendee_ids | minute.on_leave_ids, minute.start_datetime, end)
            moved = minute.attendee_ids.filtered(lambda employee: employee.id in on_leave) - minute.on_leave_ids
            released = minute.on_leave_ids.filtered(lambda employee: employee.id not in on_leave)
            back = released & minute.absentee_ids
            if not (moved or released):
                continue
            stale = {f"{employee.name}: {note}" for employee in released}
            notes = [part for part in (minute.absence_notes or '').split("; ") if part and part not in stale]
            notes += [part for part in (f"{employee.name}: {note}" for employee in moved) if part not in notes]
            minute.with_context(ems_leave_sync=True).write({
                'attendee_ids': [(3, employee.id) for employee in moved] + [(4, employee.id) for employee in back],
                'absentee_ids': [(4, employee.id) for employee in moved] + [(3, employee.id) for employee in back],
                'on_leave_ids': [(4, employee.id) for employee in moved] + [(3, employee.id) for employee in released],
                'absence_notes': "; ".join(notes) or False,
            })

    def _ems_preload_team(self):
        """Fill the members of an improvement team (issue #907): those of the team's latest minute
        this course that has them (the closing minute takes them from the constitution), or else
        the workgroup's members, so that only marking the facilitator is left."""
        self.ensure_one()
        if 'team_constitution' not in (self.section_kinds or '').split(',') or not self.workgroup_id:
            return
        domain = [('workgroup_id', '=', self.workgroup_id.id), ('member_line_ids', '!=', False), ('id', '!=', self._origin.id or 0)]
        if self.course_id:
            domain.append(('course_id', '=', self.course_id.id))
        source = self.search(domain, order="date desc, id desc", limit=1)
        if source:
            lines = [{'sequence': line.sequence, 'employee_id': line.employee_id.id, 'team_role': line.team_role,
                      'speciality': line.speciality} for line in source.member_line_ids]
        else:
            lines = [{'employee_id': employee.id} for employee in self.workgroup_id.employee_ids]
        self.member_line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in lines]

    def _ems_check_team(self):
        """A minute with a team block names its facilitator (issue #907): it is how the team is
        registered in AGAI at the end of the course."""
        for minute in self:
            if 'team_constitution' in (minute.section_kinds or '').split(',') \
                    and 'facilitator' not in minute.member_line_ids.mapped('team_role'):
                raise UserError(_("Mark who facilitates the team among its members before sending the minute for approval."))

    def _ems_preload_previous(self):
        """Point at the previous minute of the same type and scope, and pull its still-open
        agreements and pending topics in - the carry-over nobody does by hand. A minute with no
        particular scope follows on from none (issue #912): the latest one of its type may be
        anybody's meeting."""
        self.ensure_one()
        if not self.type_id:
            return
        scope = [(field_name, '=', self[field_name].id)
                 for field_name in ('department_id', 'workgroup_id', 'group_id') if self[field_name]]
        if self.is_centre:
            scope.append(('is_centre', '=', True))
        previous = self.browse()
        if scope:
            previous = self.search([('type_id', '=', self.type_id.id), ('id', '!=', self.id or 0)] + scope,
                                   order="date desc, id desc", limit=1)
        self.previous_minute_id = previous
        self.previous_approved = 'na'
        # Its own agreements and the older ones it was still following: an agreement stays on the
        # table, meeting after meeting, until somebody closes it.
        open_agreements = (previous.agreement_ids | previous.followed_agreement_ids).filtered(lambda action: action.state != 'closed')
        self.followed_agreement_ids = [(6, 0, open_agreements.ids)]
        # One line per agreement to review, keeping what was already written about the ones still there.
        self.agreement_review_ids -= self.agreement_review_ids.filtered(lambda review: review.action_id not in open_agreements)
        self.agreement_review_ids = [(0, 0, {'action_id': action.id}) for action in open_agreements - self.agreement_review_ids.action_id]
        pending = previous.pending_topic_ids.filtered(lambda topic: not topic.is_done)
        # Whatever an earlier choice of scope had carried over goes first: changing the department
        # in the form must not leave the other department's topics behind.
        self.pending_topic_ids -= self.pending_topic_ids.filtered('carried_from_minute_id')
        # Each topic once: not one this minute already has (written by hand, or carried by an
        # earlier run of this method), nor the repetitions an older minute may hold (issue #755).
        present = set(self.pending_topic_ids.mapped('name'))
        names = [name for name in dict.fromkeys(pending.mapped('name')) if name not in present]
        self.pending_topic_ids = [(0, 0, {'name': name, 'carried_from_minute_id': previous.id}) for name in names]

    # --- Call to the meeting ---------------------------------------------------------------------

    def _ems_call_values(self):
        """What the call says: when and where, the agenda, and where to read the previous minute."""
        self.ensure_one()
        previous = self.previous_minute_id
        return {
            'minute': self,
            'is_update': bool(self.call_sent_datetime),
            'date_label': format_date(self.env, self.date),
            'modality_label': dict(self._fields['modality']._description_selection(self.env)).get(self.modality),
            'nature_label': dict(self._fields['nature']._description_selection(self.env)).get(self.nature),
            # Its name and no more for a sender who cannot read it (issue #912).
            'previous_name': previous.sudo().display_name,
            'previous_url': self.can_open_previous and f"{self.get_base_url()}/odoo/action-ems.action_minute/{previous.id}",
            'calendar_url': self._ems_google_calendar_url(),
            'convener_name': self._ems_convener().name,
        }

    def _ems_meeting_mail_vals(self, template, subject, values, staff=True, linked=True):
        """A message about the meeting from whoever sends it (the call, the draft), rendered from
        `template` inside the meetings card layout, with a button to the minute for the `staff`
        (a guest from outside EMS cannot open it). Not `linked` for a minute about to be deleted: no
        button, and the message outlives it. Everything but who it goes to."""
        qweb = self.env['ir.qweb']
        body = qweb._render(template, values, minimal_qcontext=True)
        return {
            'subject': subject,
            'body_html': qweb._render(MAIL_LAYOUT, {
                'body': body,
                'record': self,
                'company': self.env.company,
                'minute_url': staff and linked and f"{self.get_base_url()}/odoo/action-ems.action_minute/{self.id}",
            }, minimal_qcontext=True),
            'email_from': self.env.user.email_formatted or self.env.company.email_formatted,
            'reply_to': self.env.user.email_formatted or self.env.company.email_formatted,
            'model': linked and self._name,
            'res_id': linked and self.id,
            'auto_delete': False,
        }

    def _ems_mail_people(self, template, subject, values, staff, guests, guest_values=None, guest_pdf=None, linked=True):
        """Email a message about the meeting (the call, the draft, the approved minute), one to each
        person, as EMS's other mass emails do (strikes, notices): one message to many was refused by
        the outgoing server past 50 recipients (issue #1009). The `staff` get it with a button to the
        minute; the `guests` from outside EMS with `guest_values` over `values` (leaving out what
        they cannot open) and the PDF that `guest_pdf` gives attached, rendered only if there is a
        guest. Each body is rendered once for all. They are queued and Odoo's mail queue sends them in
        the background straight away, so nobody waits on the screen for a hundred emails to leave;
        one that fails stays in Settings > Technical > Emails. Not `linked`, they outlive the minute.
        Returns how many people."""
        vals_list = []
        if staff:
            staff_vals = self._ems_meeting_mail_vals(template, subject, values, linked=linked)
            vals_list += [{**staff_vals, 'email_to': email} for email in staff.mapped('work_email')]
        if guests:
            guest_vals = self._ems_meeting_mail_vals(template, subject, {**values, **(guest_values or {})},
                                                     staff=False, linked=linked)
            pdf = guest_pdf() if guest_pdf else None
            for guest in guests:
                vals = {**guest_vals, 'email_to': formataddr((f"{guest.name} {guest.surname}", guest.email))}
                if pdf:
                    vals['attachment_ids'] = [(0, 0, {
                        'name': f"{self.code or self.name}.pdf", 'raw': pdf, 'mimetype': 'application/pdf',
                        'res_model': self._name, 'res_id': self.id,
                    })]
                vals_list.append(vals)
        mails = self.env['mail.mail'].sudo().create(vals_list)
        # The queue's own cron runs hourly: wake it up now.
        self.env.ref('mail.ir_cron_mail_scheduler_action').sudo()._trigger()
        return len(mails)

    def _ems_convener(self):
        """Who calls the meeting: whoever is to approve its minute, which by default is the person
        answering for the scope that meets (the department's chief for a department minute), not
        whoever happens to be writing it. The writer when nobody is named."""
        self.ensure_one()
        return (self.approver_employee_id or self.redactor_employee_id
                or self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1))

    def _ems_approver_candidates(self):
        """The people who answer for the scope that meets, most likely first: a department's chief
        and its seminar chief, a group's tutor, the director for the whole centre; and, for a scope
        with nobody of its own (a workgroup), the few holders of the post the type names."""
        self.ensure_one()
        people = self.env['hr.employee']
        department = self.department_id.sudo()
        if department:
            people = department.manager_id | department.seminar_chief_id
        elif self.group_id:
            people = self.group_id.sudo().tutor_id
        elif self.is_centre:
            people = self.env.company.sudo().director_id
        candidates = self.env['hr.employee.public'].browse(people.ids)
        if not candidates and self.approver_role_id:
            holders = self.env['hr.employee.public'].search([('role_ids', 'in', self.approver_role_id.ids)], limit=6)
            candidates = holders if len(holders) <= 5 else candidates
        return candidates

    @api.depends('type_id', 'department_id', 'workgroup_id', 'group_id', 'is_centre', 'approver_role_id', 'scope_choice', 'redactor_employee_id')
    def _compute_approver_candidate_ids(self):
        for minute in self:
            minute.approver_candidate_ids = minute._ems_approver_candidates()

    @api.depends('approver_employee_id')
    def _compute_approver_scope_user_ids(self):
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        for minute in self:
            minute.approver_scope_user_ids = Employee.browse(minute.approver_employee_id.id).tutor_scope_user_ids

    def _search_approver_scope_user_ids(self, operator, value):
        if operator not in ('=', 'in'):
            raise NotImplementedError(_("Unsupported search on approver_scope_user_ids"))
        approvers = self.env['hr.employee'].sudo().with_context(active_test=False).search([('tutor_scope_user_ids', operator, value)])
        return [('approver_employee_id', 'in', approvers.ids)]

    @api.depends('redactor_employee_id')
    def _compute_redactor_scope_user_ids(self):
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        for minute in self:
            minute.redactor_scope_user_ids = Employee.browse(minute.redactor_employee_id.id).tutor_scope_user_ids

    def _search_redactor_scope_user_ids(self, operator, value):
        if operator not in ('=', 'in'):
            raise NotImplementedError(_("Unsupported search on redactor_scope_user_ids"))
        redactors = self.env['hr.employee'].sudo().with_context(active_test=False).search([('tutor_scope_user_ids', operator, value)])
        return [('redactor_employee_id', 'in', redactors.ids)]

    @api.depends('approver_employee_id', 'approver_role_id')
    @api.depends_context('uid')
    def _compute_can_approve(self):
        for minute in self:
            minute.can_approve = minute._ems_user_may_approve()

    def _ems_user_may_approve(self):
        """Who gives the approval: the person named to give it or anybody above them in the chain
        of command (when they are away, their Department Chief, Head or Deputy Head of Studies or
        the Director stands in), or, while nobody is named, whoever holds the post the minute
        names; above them all, the administrator. Never whoever wrote the minute just for having
        written it, nor anybody who can merely edit it."""
        self.ensure_one()
        user = self.env.user
        if self.env.su or user.has_group('ems.group_academic_admin'):
            return True
        if self.approver_employee_id:
            return user in self.approver_scope_user_ids
        return user in self.approver_role_id.sudo().employee_ids.user_id

    @api.depends('state', 'approver_employee_id', 'approver_role_id', 'redactor_employee_id')
    @api.depends_context('uid')
    def _compute_can_reopen(self):
        for minute in self:
            minute.can_reopen = minute.state == 'approved' and minute._ems_user_may_reopen()

    def _ems_user_may_reopen(self):
        """Who may take back the approval to change the minute (issue #756): whoever gives it
        (_ems_user_may_approve), whoever answers for the scope that met (a department's chiefs, a
        group's tutor, the director) and whoever wrote it, with the chain of command above them."""
        self.ensure_one()
        user = self.env.user
        return (self._ems_user_may_approve()
                or user in self.redactor_scope_user_ids
                or user in self._ems_approver_candidates().user_id)

    def _ems_google_calendar_url(self):
        """A link that opens Google Calendar with this meeting filled in, for each person to add
        it to their own calendar: its start and end (in UTC, which is what the link takes), the
        room and the agenda."""
        self.ensure_one()
        if not self.start_datetime:
            return False
        stamp = lambda moment: moment.strftime('%Y%m%dT%H%M%SZ')
        end = self.start_datetime + timedelta(hours=self.duration if self.duration > 0 else 1.0)
        lines = []
        for position, (title, items) in enumerate(self._ems_agenda_entries(), start=1):
            lines.append(f"{position}. {title}")
            lines += [f"   {position}.{sub_position}. {item}" for sub_position, item in enumerate(items, start=1)]
        return "https://calendar.google.com/calendar/render?" + urlencode({
            'action': 'TEMPLATE',
            'text': self.name or self.display_name,
            'dates': f"{stamp(self.start_datetime)}/{stamp(end)}",
            'location': self.place_name or '',
            'details': "\n".join(lines),
        })

    @api.model
    def _ems_sent_notice(self, message):
        """What the screen says once a call or a draft has gone: a notice, and the dialog closed."""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'type': 'success', 'message': message, 'next': {'type': 'ir.actions.act_window_close'}},
        }

    def _ems_call_recipients(self):
        """Who is called: the staff convened with an email address and the guests to call."""
        self.ensure_one()
        return (self.attendee_ids.filtered('work_email'),
                self.guest_ids.filtered(lambda guest: guest.send_call and guest.email))

    def _ems_send_call_cancelled(self):
        """Tell those called that the meeting is not held, for a minute about to be deleted."""
        self = self.with_env(self.env['res.company']._ems_centre_env())
        staff, guests = self._ems_call_recipients()
        values = self._ems_call_values()
        subject = f"{_('Cancelled: %s', self.name)} ({values['date_label']}, {self.time})"
        self._ems_mail_people('ems.minute_call_cancelled_email', subject, values, staff, guests, linked=False)

    def action_send_call(self):
        """Email the call to everybody convened: the meeting's date, time and place, its agenda and
        a link to the previous minute, so it can be read before it is approved. It can be sent
        again whenever something changes; a second call says it replaces the first."""
        self.ensure_one()
        self.check_access('write')
        self = self.with_env(self.env['res.company']._ems_centre_env())
        if self.state in ('to_approve', 'approved') or self.type_kind != 'meeting' or self.modality == 'email':
            raise UserError(_("A call can only be sent for a meeting whose minute has not been sent for approval yet."))
        if not self.start_datetime:
            raise UserError(_("Set the date and time of the meeting before sending its call."))
        recipients, guests = self._ems_call_recipients()
        if not recipients and not guests:
            raise UserError(_("There is nobody to send the call to: none of the people convened has an email address."))
        values = self._ems_call_values()
        subject = (_("Updated call: %s", self.name) if values['is_update'] else _("Call: %s", self.name))
        subject = f"{subject} ({values['date_label']}, {self.time})"
        # The guests' message leaves out the previous minute, which they cannot open.
        count = self._ems_mail_people('ems.minute_call_email', subject, values, recipients, guests, {'previous_name': False})
        self.write({'call_sent_datetime': fields.Datetime.now(), 'call_recipient_count': count})
        self.message_post(body=_("Call sent to %s people.", count))
        return self._ems_sent_notice(_("The call has been sent to %s people.", count))

    # --- Draft for the participants (issue #755) -------------------------------------------------

    def _ems_draft_recipients(self):
        """Who reviews the draft: everybody convened, whether they came or not - the staff with an
        email address (attendees and absentees) and the guests from outside EMS who have one."""
        self.ensure_one()
        return ((self.attendee_ids | self.absentee_ids).filtered('work_email'),
                self.guest_ids.filtered('email'))

    def action_open_submit_dialog(self):
        """Send for approval from a dialog that also offers to send the draft to the participants,
        so they review it while the meeting is fresh. An evidence record has no meeting: it is sent
        straight away (action_submit)."""
        self.ensure_one()
        self.check_access('write')
        self._ems_check_team()
        staff, guests = self._ems_draft_recipients()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Send for approval"),
            'res_model': 'ems.minute.submit.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_minute_id': self.id, 'default_send_draft': bool(staff or guests)},
        }

    def action_send_draft(self):
        """Email the draft to everybody convened, so they can review it before it is approved: the
        staff get a link to its PDF, always as the minute stands (they open it with their EMS
        account); the guests, who have none, get the PDF attached in a message of their own. It
        can be sent again whenever the draft changes."""
        self.ensure_one()
        self.check_access('write')
        if self.state not in ('meeting', 'to_approve') or self.type_kind == 'record':
            raise UserError(_("The draft can only be sent while the meeting is held or its minute waits for approval."))
        staff, guests = self._ems_draft_recipients()
        if not staff and not guests:
            raise UserError(_("There is nobody to send the draft to: none of the people convened has an email address."))
        minute = self.with_env(self.env['res.company']._ems_centre_env())
        subject = minute.env._("Draft minute: %(name)s (%(date)s)", name=minute.name, date=format_date(minute.env, minute.date))
        values = {
            'minute': minute,
            'date_label': format_date(minute.env, minute.date),
            'approver_name': minute.approver_employee_id.name or minute.approver_role_id.name,
        }
        if self.modality == 'email':
            return self._ems_send_draft_by_thread(subject, values)
        count = minute._ems_mail_people(
            'ems.minute_draft_email', subject,
            {**values, 'pdf_url': f"{minute.get_base_url()}/report/pdf/ems.report_minute/{minute.id}"}, staff, guests,
            {'pdf_url': False}, lambda: self.env['ir.actions.report'].sudo()._render_qweb_pdf('ems.report_minute', minute.ids)[0])
        self.message_post(body=_("Draft sent to %s people.", count))
        return self._ems_sent_notice(_("The draft has been sent to %s people.", count))

    # --- Meetings held by email (issue #822) ---------------------------------------------------

    def _ems_thread_post(self, template, subject, values):
        """Write on the minute's thread: an email to every participant (its followers) whose
        answers, sent to the catchall address, come back to the minute. Not an intervention."""
        self.ensure_one()
        body = self.env['ir.qweb']._render(template, values, minimal_qcontext=True)
        # As whoever sends it, though they may no longer write the minute (the approver, once approved).
        return self.sudo().with_context(ems_thread_own_post=True).message_post(
            body=body, subject=subject, message_type='comment', subtype_xmlid='mail.mt_comment',
            author_id=self.env.user.partner_id.id)

    def _ems_thread_subscribe(self):
        """Make everybody convened with an email follow the thread, for its discussions only (not its
        tracking): somebody added to the lists after it was opened gets the draft too. Returns them."""
        self.ensure_one()
        partners = (self.attendee_ids | self.absentee_ids).sudo().work_contact_id.filtered('email')
        if partners:
            self.sudo().message_subscribe(partner_ids=partners.ids, subtype_ids=[self.env.ref('mail.mt_comment').id])
        return partners

    def _ems_thread_unsubscribe(self, employees):
        """Whoever is taken off the lists of an open thread stops getting it, unless they write or
        approve the minute."""
        self.ensure_one()
        employees -= self.redactor_employee_id | self.approver_employee_id
        partners = employees.sudo().work_contact_id | employees.sudo().user_id.partner_id
        if partners:
            self.sudo().message_unsubscribe(partner_ids=partners.ids)

    def _ems_open_thread(self):
        """Open a meeting held by email: everybody convened follows the minute and gets the opening
        email (its agenda and until when to answer). Nobody has said anything yet, so they all
        start among the absentees and move to the attendees as they answer."""
        self.ensure_one()
        if not self.reply_deadline:
            raise UserError(_("Set until when the participants can answer before opening the thread."))
        convened = self.attendee_ids | self.absentee_ids
        if not self._ems_thread_subscribe():
            raise UserError(_("There is nobody to open the thread to: none of the people convened has an email address."))
        self._ems_state_flow().with_context(ems_leave_sync=True).write({
            'state': 'meeting',
            'start_datetime': fields.Datetime.now(),
            'attendee_ids': [(5, 0, 0)],
            'absentee_ids': [(6, 0, convened.ids)],
        })
        minute = self.with_env(self.env['res.company']._ems_centre_env())
        deadline_label = format_date(minute.env, minute.reply_deadline)
        minute._ems_thread_post('ems.minute_thread_open_email', minute.env._(
            "%(name)s (answers until %(date)s)", name=minute.name, date=deadline_label), {
            'minute': minute,
            'deadline_label': deadline_label,
            'url': f"{minute.get_base_url()}/odoo/action-ems.action_minute/{minute.id}",
        })

    def _ems_send_draft_by_thread(self, subject, values):
        """The draft of a meeting held by email goes by its own thread: whatever the participants
        answer to it stays in the minute's history, for whoever writes it to apply."""
        self.ensure_one()
        minute = values['minute']
        self._ems_thread_subscribe()
        minute._ems_thread_post('ems.minute_thread_draft_email', subject, {
            **values, 'pdf_url': f"{minute.get_base_url()}/report/pdf/ems.report_minute/{minute.id}"})
        count = len(self.message_partner_ids - self.env.user.partner_id)
        self.message_post(body=_("Draft sent to %s people.", count))
        return self._ems_sent_notice(_("The draft has been sent to %s people.", count))

    def message_post(self, **kwargs):
        """Every email sent from a minute's thread looks like the rest of the meeting's emails (the
        opening and draft of a meeting held by email, and the answers it relays)."""
        kwargs.setdefault('email_layout_xmlid', MAIL_LAYOUT)
        return super().message_post(**kwargs)

    def _notify_get_recipients(self, message, msg_vals=False, **kwargs):
        """A meeting held by email is a mailing list: every message of its thread reaches each
        participant by email, also those who read their notifications inside Odoo, who would
        otherwise miss the thread in their mailbox."""
        recipients = super()._notify_get_recipients(message, msg_vals, **kwargs)
        if len(self) == 1 and self.modality == 'email':
            message_type = msg_vals.get('message_type') if msg_vals else message.sudo().message_type
            subtype_id = msg_vals.get('subtype_id') if msg_vals else message.sudo().subtype_id.id
            if message_type in ('comment', 'email') and subtype_id == self.env.ref('mail.mt_comment').id:
                for recipient in recipients:
                    if recipient['notif'] == 'inbox':
                        recipient['notif'] = 'email'
        return recipients

    def _message_post_after_hook(self, message, msg_vals):
        result = super()._message_post_after_hook(message, msg_vals)
        if not self.env.context.get('ems_thread_own_post'):
            self._ems_file_intervention(message)
        return result

    def _ems_file_intervention(self, message):
        """File what a participant writes on the thread of a meeting held by email - an answer by
        email, or a message from the minute's history - under "Any other business" while the
        meeting is held. Answers to the draft stay in the history only."""
        if len(self) != 1 or self.modality != 'email' or self.state != 'meeting':
            return
        message = message.sudo()
        if message.message_type not in ('comment', 'email') or message.subtype_id != self.env.ref('mail.mt_comment'):
            return
        body = _without_quoted_text(message.body)
        if not body:
            return
        partner = message.author_id
        employee = partner and self.env['hr.employee.public'].sudo().search(
            ['|', ('work_contact_id', '=', partner.id), ('user_id.partner_id', '=', partner.id)], limit=1)
        self._ems_add_intervention((employee or partner).name or message.email_from or _("Unknown sender"),
                                   message.date, body, employee=employee)

    def _ems_add_intervention(self, author_name, date, body, item=None, employee=None):
        """Write an intervention into the minute, with who said it and when: under the agenda `item`
        it is about, or else under "Any other business". Whoever speaks counts as an attendee."""
        self.ensure_one()
        minute = self.sudo()
        # In the centre's language, whoever triggers it (an email is processed with no language).
        centre_env = self.env['res.company']._ems_centre_env()
        when = format_datetime(centre_env, date, tz=self.env['ems.datetime_utils'].company_tz_name(), dt_format='short')
        block = Markup('<p><strong>%s</strong> <span style="color:#888;">(%s)</span></p>%s') % (author_name, when, body)
        target = item.sudo() if item else minute.section_value_ids.filtered(lambda value: value.kind == 'requests')[:1]
        field = 'notes' if item else 'content'
        if target:
            current = target[field]
            target[field] = (current + block) if not is_html_empty(current) else block
        if employee and employee not in minute.attendee_ids:
            minute.with_context(ems_leave_sync=True).write({
                'absentee_ids': [(3, employee.id)], 'attendee_ids': [(4, employee.id)]})

    @api.depends_context('uid')
    @api.depends('modality', 'state', 'attendee_ids', 'absentee_ids')
    def _compute_can_intervene(self):
        employee = self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1)
        for minute in self:
            minute.can_intervene = (minute.modality == 'email' and minute.state == 'meeting'
                                    and bool(employee) and employee in (minute.attendee_ids | minute.absentee_ids))

    def action_open_intervention_wizard(self):
        """A participant's intervention written in EMS, on an item of the agenda or in general."""
        self.ensure_one()
        if not self.can_intervene:
            raise UserError(_("Only the people convened can take part, while the meeting held by email is open."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Add interventions"),
            'res_model': 'ems.minute.intervention.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_minute_id': self.id},
        }

    # --- Attendance with the NFC tag -----------------------------------------------------------

    def _ems_presence_scope(self):
        self.ensure_one()
        if self.department_id:
            return 'department'
        if self.workgroup_id:
            return 'workgroup'
        if self.group_id:
            return 'group'
        return 'all_teachers' if self.is_centre else 'manual'

    def _ems_presence_vals(self):
        self.ensure_one()
        return {
            'name': self.display_name,
            'date': self.start_datetime,
            'duration': self.duration,
            'space_id': self.space_id.id,
            'course_id': self.course_id.id,
        }

    def _ems_sync_presence(self):
        """Keep the attendance session in step with the minute that asked for it: created when
        the minute chooses the NFC tag, moved with the minute until it is closed, opened and taken
        back to draft with the meeting (_ems_sync_presence_state), and dropped if the minute goes
        back to a list written by hand before anybody registered.

        With sudo throughout: sessions are managed by the head of studies and the secretariat,
        but any teacher writes minutes, and the session of a minute is that teacher's to run (they
        are its convener, so the meetings page opens its kiosk with their own tag)."""
        for minute in self:
            presence = minute.presence_id.sudo()
            if minute.attendance_mode != 'nfc' or minute.type_kind != 'meeting':
                if presence and (presence.state == 'draft' or presence._ems_nobody_registered()):
                    presence.state = 'draft'
                    presence.unlink()
                continue
            if not minute.start_datetime:
                raise UserError(_("Taking attendance with the NFC tag needs the date and time the meeting starts."))
            if minute.duration <= 0:
                raise UserError(_("Taking attendance with the NFC tag needs how long the meeting lasts."))
            if not presence:
                # The people convened are the ones the minute already preloaded from its scope:
                # one list, the minute's, not a second one worked out again by the session.
                minute.presence_id = self.env['ems.meeting.presence'].sudo().create({
                    **minute._ems_presence_vals(),
                    'scope': minute._ems_presence_scope(),
                    'department_id': minute.department_id.id,
                    'workgroup_id': minute.workgroup_id.id,
                    'group_id': minute.group_id.id,
                    'convener_id': minute.redactor_employee_id.id,
                    # Together with whoever the list written by hand had moved away for an absence:
                    # the session justifies them again by itself (_ems_sync_leaves).
                    'line_ids': [(0, 0, {'employee_id': employee.id}) for employee in minute.attendee_ids | minute.on_leave_ids],
                })
            elif presence.state != 'closed':
                presence.write(minute._ems_presence_vals())
        self._ems_sync_presence_state()

    def _ems_sync_presence_state(self):
        """The attendance session opens with the meeting (issue #1058): starting the meeting is
        what makes it show on the meetings page, with no second click on the kiosk button. It goes
        back to draft with the minute while nobody has registered yet."""
        for minute in self.filtered('presence_id'):
            presence = minute.presence_id.sudo()
            if minute.state == 'meeting' and presence.state == 'draft':
                presence.action_open()
            elif minute.state == 'draft' and presence._ems_nobody_registered():
                presence.state = 'draft'

    def _ems_sync_attendance(self):
        """Fill the minute's lists from what the session recorded: who passed the tag attended,
        everybody else convened did not, and a justified absence says so with its reason. Run on
        every tag passed at the kiosk too (issue #1059), from its anonymous route: the note is
        stored text, so it is written in the centre language, whoever triggers it (issue #746)."""
        centre = self.env['res.company']._ems_centre_env()
        for minute in self.filtered(lambda item: item.attendance_mode == 'nfc' and item.presence_id and item.state != 'approved'):
            lines = minute.presence_id.sudo().line_ids
            present = lines.filtered(lambda line: line.state == 'present')
            justified = lines.filtered(lambda line: line.state == 'justified')
            minute.sudo().write({
                'attendee_ids': [(6, 0, present.employee_id.ids)],
                'absentee_ids': [(6, 0, (lines - present).employee_id.ids)],
                'absence_notes': "; ".join(
                    f"{line.employee_id.name}: {line.notes}" if line.notes else centre._("%s (justified)", line.employee_id.name)
                    for line in justified) or False,
            })

    def action_open_attendance_kiosk(self):
        """Open the kiosk the attendees pass their tag at, starting the session if it has not."""
        self.ensure_one()
        self.check_access('write')
        presence = self.presence_id.sudo()
        if not presence:
            raise UserError(_("This minute does not take attendance with the NFC tag."))
        self._ems_check_meeting_held()
        if presence.state == 'draft':
            presence.action_open()
        return {'type': 'ir.actions.act_url', 'url': presence.kiosk_url, 'target': 'new'}

    def action_correct_attendance(self):
        """The attendance session itself, to correct it by hand while the minute is not approved:
        someone who left their tag at home, a broken tag, an absence to justify."""
        self.ensure_one()
        self.check_access('write')
        if not self.presence_id:
            raise UserError(_("This minute does not take attendance with the NFC tag."))
        if self.state == 'draft':
            raise UserError(_("Attendance is taken once the meeting has started."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Correct the attendance"),
            'res_model': 'ems.meeting.presence',
            'res_id': self.presence_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_close_attendance(self):
        """Stop taking attendance: whoever has not passed the tag by now was absent."""
        self.ensure_one()
        self.check_access('write')
        self._ems_check_meeting_held()
        presence = self.presence_id.sudo()
        if presence.state == 'open':
            presence.action_close()
        self._ems_sync_attendance()
        return True

    def _ems_check_meeting_held(self):
        """The kiosk opens and closes only while the meeting is being held."""
        if self.state != 'meeting':
            raise UserError(_("Attendance is taken once the meeting has started."))

    def action_start_meeting(self):
        """From preparing the meeting to holding it: the minute opens for writing. A meeting held
        by email opens its thread."""
        for minute in self:
            if minute.state != 'draft' or minute.type_kind == 'record':
                raise UserError(_("Only a meeting that is still being prepared can be started."))
            if minute.modality == 'email':
                minute._ems_open_thread()
            else:
                minute._ems_state_flow().state = 'meeting'

    def action_back_to_meeting(self):
        for minute in self:
            if minute.state != 'to_approve':
                raise UserError(_("Only a minute waiting for approval can go back to the meeting."))
            if not self.env.su and minute.type_kind == 'record':
                raise UserError(_("An evidence record has no meeting to go back to."))
            minute._ems_state_flow().write({'state': 'meeting', 'submission_date': False, 'submitted_by_id': False})

    def action_delete(self):
        """Delete the minute from its own form and go back to the list it was opened from."""
        self.unlink()
        return self.env['ir.actions.act_window']._for_xml_id('ems.action_minute')

    def action_back_to_draft(self):
        """Back to draft takes back the sending for approval too: the minute is no longer what
        was sent."""
        if any(minute.state == 'meeting' and minute.presence_id and not minute.presence_id.sudo()._ems_nobody_registered()
               and minute.presence_id.sudo().state != 'draft' for minute in self):
            raise UserError(_("Attendance has already been taken at the kiosk: the meeting can no longer go back to being prepared."))
        if any(minute.state == 'meeting' and minute.modality == 'email' for minute in self):
            raise UserError(_("The thread has already been opened to the participants: it can no longer go back to being prepared."))
        if not self.env.su and any(minute.state == 'to_approve' and minute.type_kind != 'record' for minute in self):
            raise UserError(_("A meeting's minute goes back to the meeting, not to draft."))
        result = super().action_back_to_draft()
        self.write({'submission_date': False, 'submitted_by_id': False})
        return result

    def action_submit(self):
        # The server's own flows (su) also send a board's minute whose session was never started.
        if not self.env.su and any(minute.type_kind != 'record' and minute.state != 'meeting' for minute in self):
            raise UserError(_("Only a meeting being held can be sent for approval."))
        self._ems_check_team()
        self._ems_sync_attendance()
        held = self.filtered(lambda minute: minute.state == 'meeting')
        for minute in held:
            minute._ems_compose_development()
            minute._ems_state_flow().state = 'to_approve'
        result = super(EmsMinute, self - held).action_submit()
        self.write({'submission_date': fields.Date.context_today(self), 'submitted_by_id': self.env.uid})
        return result

    def _ems_compose_development(self):
        """Put the development of the session together from what was written on each item to
        discuss. Nothing to do for a minute whose development is a text of its own."""
        self.ensure_one()
        development = self.section_value_ids.filtered(lambda value: value.kind == 'development' and not value.is_written)
        items = self.agenda_ids.sorted('sequence')
        if not development or not any(items.mapped('notes')):
            return
        development.content = Markup().join(
            Markup("<h4>%s. %s</h4>%s") % (position, item.name, item.notes or Markup())
            for position, item in enumerate(items, start=1))

    def _ems_check_can_approve(self):
        self.ensure_one()
        if not self.redactor_employee_id:
            raise UserError(_("A minute needs to say who wrote it before it can be approved."))
        missing = self.section_value_ids.filtered(lambda value: value.required and not value._ems_is_filled())
        if missing:
            raise UserError(_("These sections are required by this type of minute and are still empty: %s",
                              ", ".join(missing.mapped('section_id.name'))))
        self._ems_check_team()
        return True

    def action_approve(self):
        """Record who approved it, on top of what the shared machinery does."""
        employee = self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1)
        for minute in self:
            # Before anything is written: the check below names who was meant to approve it.
            if not minute._ems_user_may_approve():
                raise UserError(_("Only %s can approve this minute.",
                                  minute.approver_employee_id.name or minute.approver_role_id.name or _("the person who approves it")))
            if not self.env.su and minute.state in ('draft', 'meeting'):
                raise UserError(_("Only a minute waiting for approval can be approved."))
            # Who actually approves it, when that is somebody other than the person it was meant for.
            if employee:
                minute.approver_employee_id = employee
            # Approved again after being reopened: the date says when the changes were approved.
            minute.approval_date = self.env['ems.datetime_utils'].get_local_today()
        result = super().action_approve()
        self._ems_send_approved()
        return result

    def _ems_send_approved(self):
        """Tell everybody convened that the minute of their meeting is approved, with its approved
        PDF, which closes the process: the staff get a link to it, the guests from outside EMS get it
        attached, and a meeting held by email gets it by its own thread."""
        for minute in self.filtered(lambda item: item.type_kind == 'meeting' and item.pdf_attachment_id):
            staff, guests = minute._ems_draft_recipients()
            if not staff and not guests:
                continue
            centre = minute.with_env(minute.env['res.company']._ems_centre_env())
            date_label = format_date(centre.env, centre.date)
            values = {
                'minute': centre,
                'date_label': date_label,
                'approver_name': centre.approver_employee_id.name or centre.approver_role_id.name,
                'approval_label': format_date(centre.env, centre.approval_date),
                'pdf_url': f"{centre.get_base_url()}/web/content/{minute.sudo().pdf_attachment_id.id}?download=false",
                'changes': centre._ems_changes_since_draft(),
            }
            subject = centre.env._("Approved minute: %(name)s (%(date)s)", name=centre.name, date=date_label)
            if minute.modality == 'email':
                minute._ems_thread_subscribe()
                centre._ems_thread_post('ems.minute_approved_email', subject, values)
                count = len(minute.message_partner_ids - self.env.user.partner_id)
            else:
                count = centre._ems_mail_people('ems.minute_approved_email', subject, values, staff, guests,
                                                {'pdf_url': False}, lambda: minute.sudo().pdf_attachment_id.raw)
            minute.sudo().message_post(body=_("Approved minute sent to %s people.", count), author_id=self.env.user.partner_id.id)

    def _ems_changes_since_draft(self):
        """What the approved minute's email lists as changed since the draft: only the evaluation
        boards keep track of it (minute_board_changes.py)."""
        return []

    def action_reopen(self):
        """Take back the approval to change the minute (issue #756): it goes back to waiting for
        approval, open to whoever writes it, and is approved again once corrected - on a new date,
        with a new PDF. The PDF approved before stays attached to it, for the record."""
        for minute in self:
            if minute.state != 'approved':
                raise UserError(_("Only an approved minute can be reopened."))
            if not minute._ems_user_may_reopen():
                raise UserError(_("Only whoever approves this minute, whoever answers for the scope that met or whoever wrote it can reopen it."))
            # With sudo: nobody writes an approved minute, which is what this checked exception undoes.
            minute.sudo().write({'state': 'to_approve', 'approval_date': False, 'pdf_attachment_id': False})
            minute.message_post(body=_("Approval taken back to change the minute."), subtype_xmlid='mail.mt_note')
        return True

    @api.model
    def _ems_people_label(self, people):
        """Who is responsible, as the minute prints it: their names while they are few, how many
        they are beyond that (a whole department answering for an agreement is said as a number)."""
        return ", ".join(people.mapped('name')) if len(people) <= 3 else _("%s people", len(people))

    def action_open_draft_pdf(self):
        """Show the minute as it stands, before it is approved: the same document the approval
        will file, rendered on the spot and marked as a draft. Nothing is stored."""
        self.ensure_one()
        if self.state == 'approved':
            return self.action_open_pdf()
        return {'type': 'ir.actions.act_url', 'url': f"/report/pdf/ems.report_minute/{self.id}", 'target': 'new'}

    def action_open_previous_pdf(self):
        self.ensure_one()
        return self.previous_minute_id.action_open_pdf()

    def _ems_report_xmlid(self):
        return 'ems.action_report_minute'

    def _ems_file_name(self):
        self.ensure_one()
        scope = (self.scope_name or '').replace('/', '-')
        return f"{self.code} {scope} {self.date}.pdf".replace('  ', ' ')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for minute in self:
            minute.display_name = f"{minute.code} {minute.name}" if minute.code else (minute.name or "")


class EmsMinuteSubmitWizard(models.TransientModel):
    """Sending a minute for approval, and with it, if wanted, its draft to the participants."""
    _name = "ems.minute.submit.wizard"
    _description = "Send a minute for approval, optionally emailing its draft to the participants."

    minute_id = fields.Many2one(string="Minute", comodel_name="ems.minute", required=True, ondelete='cascade')
    send_draft = fields.Boolean(
        string="Also send the draft to the participants",
        help="Everybody convened, whether they came or not: the staff get a link to the draft's PDF, and the guests from "
             "outside EMS get it attached, so they can review it while the meeting is fresh.")
    recipient_count = fields.Integer(string="Participants with an email address", compute="_compute_recipient_count")

    @api.depends('minute_id')
    def _compute_recipient_count(self):
        for wizard in self:
            staff, guests = wizard.minute_id._ems_draft_recipients() if wizard.minute_id else ((), ())
            wizard.recipient_count = len(staff) + len(guests)

    def action_confirm(self):
        self.ensure_one()
        self.minute_id.action_submit()
        if self.send_draft and self.recipient_count:
            return self.minute_id.action_send_draft()
        return {'type': 'ir.actions.act_window_close'}


class EmsMinuteInterventionWizard(models.TransientModel):
    """A participant's interventions in a meeting held by email, written in EMS (issue #822): on
    any of the items of the agenda and in general, all at once. They go into the minute and, in a
    single email by the thread, to everybody."""
    _name = "ems.minute.intervention.wizard"
    _description = "Add interventions to a meeting held by email."

    minute_id = fields.Many2one(string="Minute", comodel_name="ems.minute", required=True, ondelete='cascade')
    line_ids = fields.One2many(string="Interventions", comodel_name="ems.minute.intervention.wizard.line", inverse_name="wizard_id")

    @api.model
    def default_get(self, fields_list):
        """One block per item of the agenda, in its order, and one for any other business."""
        values = super().default_get(fields_list)
        minute = self.env['ems.minute'].browse(values.get('minute_id'))
        if minute and 'line_ids' in fields_list:
            requests = minute.section_value_ids.filtered(lambda value: value.kind == 'requests')[:1]
            values['line_ids'] = [
                (0, 0, {'agenda_id': item.id, 'title': f"{position}. {item.name}"})
                for position, item in enumerate(minute.agenda_ids.sorted('sequence'), start=1)
            ] + [(0, 0, {'agenda_id': False, 'title': requests.name or _("Any other business")})]
        return values

    def action_confirm(self):
        self.ensure_one()
        minute = self.minute_id
        if not minute.can_intervene:
            raise UserError(_("Only the people convened can take part, while the meeting held by email is open."))
        written = self.line_ids.filtered(lambda line: not is_html_empty(line.body))
        if not written:
            raise UserError(_("Write at least one intervention first."))
        employee = self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1)
        now = fields.Datetime.now()
        positions = {item.id: position for position, item in enumerate(minute.agenda_ids.sorted('sequence'), start=1)}
        parts = []
        for line in written:
            minute._ems_add_intervention(employee.name, now, line.body, item=line.agenda_id, employee=employee)
            heading = (_("On item %(number)s: %(item)s", number=positions[line.agenda_id.id], item=line.agenda_id.name)
                       if line.agenda_id else line.title)
            parts.append(Markup('<p><strong>%s</strong></p>%s') % (heading, line.body))
        # Already written into the minute: posted to the thread, in one message, only so everybody gets it.
        minute.sudo().with_context(ems_thread_own_post=True).message_post(
            body=Markup().join(parts), author_id=self.env.user.partner_id.id, message_type='comment', subtype_xmlid='mail.mt_comment')
        return {'type': 'ir.actions.act_window_close'}


class EmsMinuteInterventionWizardLine(models.TransientModel):
    """What a participant says on one item of the agenda, or under any other business."""
    _name = "ems.minute.intervention.wizard.line"
    _description = "An intervention on one item of a meeting held by email."
    _order = "id"

    wizard_id = fields.Many2one(string="Wizard", comodel_name="ems.minute.intervention.wizard", required=True, ondelete='cascade')
    agenda_id = fields.Many2one(string="Item to discuss", comodel_name="ems.minute.agenda", ondelete='cascade')
    title = fields.Char(string="Item", readonly=True)
    body = fields.Html(string="Intervention")
