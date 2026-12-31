# -*- coding: utf-8 -*-

from collections import defaultdict

from markupsafe import Markup

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date, format_list, plaintext2html
from odoo.addons.ems.models.shared.mail_thread import STAFF_MAIL_LAYOUT

from ..shared.ir_mail_server import INLINE_IMAGE_PREFIX
from ..shared.schedule_report_mixin import HOUR_EPSILON
from .guard_board_log import board_audited

# How a group's day changes because of a teacher's absence (issues #539/#581), as communicated
# to its students and families through an ems.notice. Each one belongs to one "side" of the day:
# the start (entry), the end (leave), or one of the group's breaks. 'no_classes' is the start side
# stretched over the whole day, 'long_break' a break stretched over the empty lessons right before
# and/or after it, and the 'normal_*' values are the rectification that puts a side back to the
# usual timetable after something was communicated for it.
CHANGE_TYPES = [
    ('late_entry', 'Late entry'),
    ('early_leave', 'Early leave'),
    ('no_classes', 'No classes'),
    ('long_break', 'Longer break'),
    ('normal_entry', 'Usual start time'),
    ('normal_leave', 'Usual finish time'),
    ('normal_break', 'Usual break'),
]
CHANGE_SIDES = {
    'late_entry': 'entry',
    'no_classes': 'entry',
    'normal_entry': 'entry',
    'early_leave': 'leave',
    'normal_leave': 'leave',
    'long_break': 'break',
    'normal_break': 'break',
}
NORMAL_CHANGE = {'entry': 'normal_entry', 'leave': 'normal_leave', 'break': 'normal_break'}
# A break change carries its own span - (change_type, hour_from, hour_to) - every other one only
# its time: (change_type, hour).
BREAK_CHANGES = ('long_break', 'normal_break')

# A notice already on its way counts as communicated: a scheduled one is going to reach the
# families, and a failed one reached at least some of them. Only a draft has told nobody yet.
COMMUNICATED_NOTICE_STATES = ('scheduled', 'sent', 'failed')

# How a class left without its teacher gets resolved (issues #571/#605): a guard teacher is sent to
# it, or the teachers rearrange themselves (two of them swap lessons, one moves a lesson earlier so
# the group leaves sooner...) so that nobody has to cover it. A guard can also be sent to a class
# whose teacher is there, to support them (issue #725): nothing is left to cover then, the guard is
# simply busy with that class.
COVER_TYPES = [
    ('guard', 'Guard teacher'),
    ('arrangement', 'Internal arrangement'),
    ('support', 'Support for the teacher'),
]
# The arrangements: the two lessons of the group swapped between their teachers (nobody loses a
# lesson), a lesson at the start or end of the group's day moved into the empty one (the group
# comes in later or leaves earlier, which the families must be told), or anything else the
# teachers agreed and the board cannot work out by itself (two groups joined for the same subject,
# for instance), recorded by hand so that it is on record.
ARRANGEMENT_TYPES = [
    ('swap', 'Lesson swap'),
    ('move', 'Lesson moved'),
    ('manual', 'Other arrangement'),
]

# Same 'GWC' code the board and its PDF check to tag a WC guard "(WC)". Who may cover a class is
# decided by ems.non_teaching_type.is_regular_guard instead (issue #606), never by this code.
WC_GUARD_CODE = 'GWC'


def overlaps(start, stop, other_start, other_stop):
    return start < other_stop - HOUR_EPSILON and stop > other_start + HOUR_EPSILON


class EmsAbsenceCover(models.Model):
    """One class left without its teacher by an absence, and the guard teacher sent to cover it
    (issue #571) - or, instead of a class, a guard duty that is not regular (WC, break...) left
    without its teacher, which a regular guard covers the same way (issue #606): `duty_id` is then
    set and `group_id` empty, exactly one of the two always. Keyed by the absent teacher, the date, the period and the group, never by the
    absence record itself: a detected absence entered by the Head of Studies and the request
    the teacher files afterwards (which takes its place) are the same absence for whoever plans
    the guards, so an assignment made on the first one stays valid on the second without being
    copied, and only the days or hours the request adds come up as new rows to cover.

    An internal arrangement (issue #605) is the other way of resolving the class: no guard is
    sent because the teachers rearranged themselves ('arrangement_type'). 'guard_employee_id' is
    then the teacher who is with the group instead (they are busy, so the board never offers them
    as a guard then) and 'vacated_hour_from'/'vacated_hour_to' their own lesson with the group:
    in a swap the absent teacher teaches it, in a moved lesson nobody does, which changes the
    group's day (it comes in later or leaves earlier) - the families have to be told, 'notice_id'
    is that notice, and the arrangement only counts once it has been sent ('is_effective'), which
    accepting it from the board does at once (issue #652). A manual arrangement is a description
    ('message'), with the teacher involved if there is one.

    A swap or a moved lesson also changes when the group has a subject: its students are told by
    a notice of their own (issue #649, 'student_notice_id', see notice_arrangement.py), which the
    arrangement never waits for.

    Co-teachers are a pack (issue #678): a lesson swapped or moved goes with all its teachers, one
    cover per teacher who moves it (and per absent teacher and group, as usual), all of them one
    decision. A co-teacher who cannot follow it ('stayed_employee_ids', the same on every cover of
    the decision) stays on guard at the lesson's usual time while it is gone.

    A support (issue #725, 'cover_type' 'support') sends a guard to a class whose teacher is there,
    to help them: 'absent_employee_id' is then the teacher supported, who is not away. It resolves
    nothing on the absences table; it only makes the guard busy then, like an arrangement does."""
    _name = 'ems.absence_cover'
    _description = "Absence cover: a guard teacher sent to a class left without its teacher"
    # The guard duty board reloads on every change of a cover (issue #692).
    _inherit = ['mail.thread', 'ems.guard_board_notifier']
    _order = 'date desc, hour_from, id'
    _sql_constraints = [
        ('class_or_duty', 'CHECK((group_id IS NULL) != (duty_id IS NULL))',
         'A cover is either for a class or for a guard duty.'),
    ]

    date = fields.Date(string="Date", required=True, index=True)
    hour_from = fields.Float(string="From", required=True)
    hour_to = fields.Float(string="To", required=True)
    absent_employee_id = fields.Many2one(string="Absent teacher", comodel_name='hr.employee', required=True, index=True)
    group_id = fields.Many2one(string="Group", comodel_name='ems.group', ondelete='restrict')
    duty_id = fields.Many2one(string="Guard duty", comodel_name='ems.non_teaching_type', ondelete='restrict')
    subject_id = fields.Many2one(string="Subject", comodel_name='ems.subject')
    space_id = fields.Many2one(string="Room", comodel_name='ems.space')
    cover_type = fields.Selection(string="Resolved by", selection=COVER_TYPES, default='guard', required=True)
    arrangement_type = fields.Selection(string="Arrangement", selection=ARRANGEMENT_TYPES)
    guard_employee_id = fields.Many2one(string="Guard teacher", comodel_name='hr.employee')
    message = fields.Text(string="Message")
    # Issue #660: a moved lesson taught together with the other half of a split group, the one the
    # teacher was already teaching at that time (same subject): the group joins it, in its room.
    joined_group_ids = fields.Many2many(
        string="Joined with", comodel_name='ems.group', relation='ems_absence_cover_joined_group_rel',
        column1='cover_id', column2='group_id',
        help="The other half of the group, which the teacher was already teaching at that time: both halves are taught together.")
    vacated_hour_from = fields.Float(string="Lesson left free from")
    vacated_hour_to = fields.Float(string="Lesson left free until")
    stayed_employee_ids = fields.Many2many(
        string="Co-teachers left on guard", comodel_name='hr.employee', relation='ems_absence_cover_stayed_employee_rel',
        column1='cover_id', column2='employee_id')
    # Deleting the draft notice discards the arrangement waiting for it: it was never accepted.
    notice_id = fields.Many2one(string="Notice", comodel_name='ems.notice', ondelete='cascade', index='btree_not_null')
    is_effective = fields.Boolean(string="Effective", compute='_compute_is_effective')
    # The notice telling the group's students that a lesson changes time (issue #649): the draft
    # still to send, or the last one sent. Unlike notice_id, the arrangement never waits for it.
    student_notice_id = fields.Many2one(
        string="Notice to the students", comodel_name='ems.notice', ondelete='set null', index='btree_not_null', copy=False)
    state = fields.Selection(
        string="State",
        selection=[('assigned', 'Assigned'), ('released', 'Released')],
        default='assigned',
        required=True,
    )
    assigned_by_id = fields.Many2one(string="Assigned by", comodel_name='res.users', default=lambda self: self.env.user)
    is_self_assigned = fields.Boolean(string="Self-assigned", compute='_compute_is_self_assigned')

    @api.depends('group_id', 'duty_id')
    def _compute_display_name(self):
        for cover in self:
            cover.display_name = cover.group_id.name or cover.duty_id.name

    @api.depends('assigned_by_id', 'guard_employee_id.user_id')
    def _compute_is_self_assigned(self):
        """Whether the guard took the class themselves (issue #601) rather than being sent to it."""
        for cover in self:
            cover.is_self_assigned = (cover.cover_type == 'guard' and bool(cover.assigned_by_id)
                                      and cover.assigned_by_id == cover.guard_employee_id.user_id)

    @api.depends('cover_type', 'notice_id.state')
    def _compute_is_effective(self):
        """Whether the cover resolves its class: always for a guard; for an arrangement, once the
        notice its free lesson needs has left the draft state (issue #605) - accepting it and
        telling the families go together, never one without the other."""
        for cover in self:
            cover.is_effective = (cover.cover_type != 'arrangement' or not cover.notice_id
                                  or cover.notice_id.state in COMMUNICATED_NOTICE_STATES)

    @api.constrains('cover_type', 'arrangement_type', 'guard_employee_id', 'message', 'vacated_hour_from', 'vacated_hour_to')
    def _check_arrangement(self):
        for cover in self:
            if cover.cover_type in ('guard', 'support') or cover.arrangement_type in ('swap', 'move'):
                if not cover.guard_employee_id:
                    raise ValidationError(_("Choose the teacher who will be with the group."))
            if cover.cover_type != 'arrangement':
                continue
            if not cover.arrangement_type:
                raise ValidationError(_("Choose the kind of arrangement."))
            if cover.arrangement_type == 'manual' and not (cover.message or '').strip():
                raise ValidationError(_("Describe the arrangement: who moves which lesson."))
            if cover.arrangement_type in ('swap', 'move') and (
                    not cover.vacated_hour_to
                    or overlaps(cover.vacated_hour_from, cover.vacated_hour_to, cover.hour_from, cover.hour_to)):
                raise ValidationError(_("The lesson left free cannot be the one being covered."))

    def _arrangement_label(self):
        """What the arrangement is, in one sentence, for the board, the PDF and the teachers'
        messages: worded as the board's proposal step was (issue #709, see
        ems.course._arrangement_step_label), with what kind of move it is for each teacher."""
        self.ensure_one()
        if self.cover_type == 'support':
            return _("Support for %s", self.absent_employee_id.name)
        if self.arrangement_type not in ('swap', 'move'):
            if self.guard_employee_id:
                return _("%(teacher)s: %(note)s", teacher=self.guard_employee_id.name, note=self.message)
            return self.message
        course = self.env['ems.course']
        pack = self._decision_pack()
        teachers, absents = pack.guard_employee_id.sorted('name'), pack.absent_employee_id.sorted('name')
        values = {
            'teacher': format_list(self.env, teachers.mapped('name')),
            'teachers': format_list(self.env, (teachers | absents).mapped('name')),
            'groups': format_list(self.env, self._with_siblings().group_id.sorted('name').mapped('name')),
            'joined': format_list(self.env, self.joined_group_ids.mapped('name')),
            'lesson': course._format_report_time(self.vacated_hour_from),
            'target': course._format_report_time(self.hour_from),
        }
        kind = 'swap' if self.arrangement_type == 'swap' else 'join' if self.joined_group_ids else 'move'
        label = course._arrangement_step_label(kind, values)
        details = course._arrangement_step_details({'how': course._cover_step_how(self, kind, teachers)}, values)
        label = (_("%(step)s, %(how)s.", step=label, how="; ".join(detail['text'] for detail in details)) if details
                 else _("%s.", label))
        if self.stayed_employee_ids:
            label = " ".join([label, _(
                "On guard at %(other_time)s instead: %(teachers)s.", other_time=values['lesson'],
                teachers=format_list(self.env, self.stayed_employee_ids.sorted('name').mapped('name')))])
        return label

    @api.constrains('date', 'hour_from', 'hour_to', 'absent_employee_id', 'group_id', 'duty_id', 'state')
    def _check_one_guard_per_class(self):
        # A support (issue #725) covers nothing: a class may have several, and a cover besides.
        for cover in self.filtered(lambda cover: cover.state == 'assigned' and cover.cover_type != 'support'):
            others = self.search([
                ('id', '!=', cover.id), ('state', '=', 'assigned'), ('date', '=', cover.date),
                ('cover_type', '!=', 'support'),
                ('absent_employee_id', '=', cover.absent_employee_id.id),
                ('group_id', '=', cover.group_id.id), ('duty_id', '=', cover.duty_id.id),
            ])
            # The co-teachers who move a lesson together (issue #678) each have their cover of it.
            if any(overlaps(other.hour_from, other.hour_to, cover.hour_from, cover.hour_to)
                   and not self._same_decision(cover, other) for other in others):
                raise ValidationError(_("This class already has a guard teacher assigned."))

    def _guard_board_spans(self):
        return {(day, day) for day in self.mapped('date')}

    # The roll-call follows the arrangements (issue #661).

    @api.model_create_multi
    def create(self, vals_list):
        covers = super().create(vals_list)
        covers._ems_update_roll_calls()
        return covers

    def write(self, vals):
        result = super().write(vals)
        # The state, the notice an arrangement waits for or the hours, not what is only told.
        if vals.keys() - {'message', 'assigned_by_id', 'student_notice_id'}:
            self._ems_update_roll_calls()
        return result

    def unlink(self):
        days, groups = set(self.mapped('date')), self.group_id
        result = super().unlink()
        self.env['ems.attendance_session_header']._ems_follow_arrangements(days, groups)
        return result

    def _ems_update_roll_calls(self):
        self.env['ems.attendance_session_header']._ems_follow_arrangements(
            set(self.mapped('date')), self.group_id)

    @api.model
    def _get_day_lessons(self, day):
        """What the arrangements in effect change in the roll-calls of `day` (issue #661), by
        ems.attendance_schedule line, never touching the timetable itself:
        - 'hours': `{line id: (hour_from, hour_to)}`, the classes held at another time: a lesson
          moved or swapped, and the absent teacher's in a swap. False for a class not held: the one a
          moved lesson took the place of - unless a guard is sent to the hour the last move of the
          chain left free: then the group has nobody else's class there, and that is where this one
          is held - or a different class of a co-teacher left on guard. A class shared with a group
          the arrangement does not touch is still held.
        - 'stayed': `{line id: set(employee ids)}`, the co-teachers who could not follow it (#678).
        One query on a day without arrangements, the same few however many there are, and what is
        worked out for a group only looks at that group's covers."""
        hours, stayed = {}, defaultdict(set)
        covers = self.sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('group_id', '!=', False),
            ('cover_type', 'in', ('arrangement', 'guard'))])
        moves = covers.filtered(lambda cover: cover.arrangement_type in ('swap', 'move') and cover.is_effective)
        if not moves:
            return {'hours': hours, 'stayed': stayed}
        # Archived lines too: a session can hang from one a room change replaced.
        lines = self.env['ems.attendance_schedule'].sudo().with_context(active_test=False).search([
            ('weekday', '=', str(fields.Date.to_date(day).weekday())),
            ('attendance_template_id.start_date', '<=', day), ('attendance_template_id.end_date', '>=', day),
            ('attendance_template_id.group_ids', 'in', moves.group_id.ids),
            ('attendance_template_id.teacher_ids', 'in',
             (moves.guard_employee_id | moves.absent_employee_id | moves.stayed_employee_ids).ids)])
        by_class = defaultdict(list)
        for line in lines:
            for teacher in line.attendance_template_id.teacher_ids:
                for group in line.attendance_template_id.group_ids:
                    by_class[(teacher, group)].append(line)

        def lessons(teacher, cover, span):
            return [line for line in by_class[(teacher, cover.group_id)] if overlaps(line.start_time, line.end_time, *span)]

        def gap(cover):
            return cover.hour_from, cover.hour_to

        def vacated(cover):
            return cover.vacated_hour_from, cover.vacated_hour_to

        for cover in moves:
            for line in lessons(cover.guard_employee_id, cover, vacated(cover)):
                hours[line.id] = gap(cover)
                stayed[line.id].update(cover.stayed_employee_ids.ids)
        replaced = defaultdict(dict)
        for cover in moves:
            for line in lessons(cover.absent_employee_id, cover, gap(cover)):
                if cover.arrangement_type == 'swap':
                    hours.setdefault(line.id, vacated(cover))
                else:
                    replaced[line][cover.group_id] = cover
            for teacher in cover.stayed_employee_ids:
                for line in lessons(teacher, cover, vacated(cover)):
                    hours.setdefault(line.id, False)

        group_moves = moves.grouped('group_id')
        group_guards = covers.filtered(lambda cover: cover.cover_type == 'guard').grouped('group_id')

        def guarded_gap(cover):
            """The hour the chain of moves starting at `cover` leaves free, if a guard is sent there."""
            pending = [move for move in group_moves[cover.group_id] if move != cover]
            following = cover
            while following:
                last = following
                following = next((move for move in pending if overlaps(*gap(move), *vacated(last))), None)
                if following:
                    pending.remove(following)
            return any(overlaps(*gap(guard), *vacated(last)) for guard in group_guards.get(cover.group_id, ())) and vacated(last)

        for line, by_group in replaced.items():
            if line.id not in hours and not line.attendance_template_id.group_ids - self.env['ems.group'].union(*by_group):
                hours[line.id] = next(filter(None, map(guarded_gap, by_group.values())), False)
        return {'hours': hours, 'stayed': stayed}

    def _time_label(self):
        course = self.env['ems.course']
        return f"{course._format_report_time(self.hour_from)}-{course._format_report_time(self.hour_to)}"

    @staticmethod
    def _guard_partner(guard):
        return guard.user_id.partner_id or guard.work_contact_id

    def _notify_guard(self, guard, released, message=False):
        """Tells `guard` they have been sent to (or released from) this class: an Odoo message,
        delivered to their inbox or by email as their own notification preference says. Always
        the direct result of a button the planner pressed, never sent on its own."""
        self.ensure_one()
        partner = self._guard_partner(guard)
        if not partner:
            return
        cover = self.with_context(lang=partner.lang or self.env.lang)
        values = {
            'group': cover.display_name,
            'date': format_date(cover.env, cover.date),
            'time': cover._time_label(),
        }
        if released:
            subject = cover.env._("Guard duty cancelled: %(group)s, %(date)s %(time)s", **values)
            intro = (cover.env._("You no longer need to cover this guard duty:") if cover.duty_id
                     else cover.env._("You no longer need to cover this class:"))
        else:
            subject = cover.env._("Guard duty: cover %(group)s, %(date)s %(time)s", **values)
            intro = (cover.env._("You have been assigned to cover this guard duty:") if cover.duty_id
                     else cover.env._("You have been assigned to cover this class:"))
        details = cover._class_details() + [cover.env._("Absent teacher: %s", cover.absent_employee_id.name)]
        cover._send_notification(partner, subject, intro, details, message)

    def _class_details(self):
        """The date, time, group (or guard duty), subject and room lines of a message about this
        cover, in the language of its environment."""
        details = [
            self.env._("Date: %s", format_date(self.env, self.date)),
            self.env._("Time: %s", self._time_label()),
            self.env._("Guard duty: %s", self.display_name) if self.duty_id else self.env._("Group: %s", self.display_name),
        ]
        if self.subject_id:
            details.append(self.env._("Subject: %s", self.subject_id.display_name))
        if self.space_id:
            details.append(self.env._("Room: %s", self.space_id.display_name))
        return details

    def _send_notification(self, partner, subject, intro, details, message=False):
        body = Markup("<p>{}</p>{}").format(intro, self.env['ems.base'].build_html_list(details))
        if message:
            body += plaintext2html(message)
        self.sudo().message_notify(partner_ids=partner.ids, subject=subject, body=body,
                                   email_layout_xmlid=STAFF_MAIL_LAYOUT)

    def _notify_support(self, released, message=False):
        """Tells the guard and the teacher they support (issue #725) that the guard is sent to the
        class, or no longer: an Odoo message each, as their own notification preference says. The
        planner's message goes to both."""
        self.ensure_one()
        for teacher, is_guard in ((self.guard_employee_id, True), (self.absent_employee_id, False)):
            partner = self._guard_partner(teacher)
            if not partner:
                continue
            cover = self.with_context(lang=partner.lang or self.env.lang)
            values = {'group': cover.display_name, 'date': format_date(cover.env, cover.date), 'time': cover._time_label()}
            if released:
                subject = cover.env._("Support cancelled: %(group)s, %(date)s %(time)s", **values)
                intro = (cover.env._("You no longer need to support %s in this class:", cover.absent_employee_id.name) if is_guard
                         else cover.env._("%s will no longer come to support you in this class:", cover.guard_employee_id.name))
            else:
                subject = cover.env._("Support: %(group)s, %(date)s %(time)s", **values)
                intro = (cover.env._("You have been sent to support %s in this class:", cover.absent_employee_id.name) if is_guard
                         else cover.env._("%s, on guard duty, has been sent to support you in this class:", cover.guard_employee_id.name))
            cover._send_notification(partner, subject, intro, cover._class_details(), message)

    def _notify_arrangements(self, cancelled=False):
        """_notify_arrangement for each of these covers, telling each teacher once about each
        lesson of theirs that moves: the covers of one move (one per group and per teacher whose
        class it fills) are one decision."""
        notified = set()
        for cover in self:
            cover._notify_arrangement(cancelled=cancelled, notified=notified)

    def _notify_arrangement(self, cancelled=False, notified=None):
        """Tells the teachers an internal arrangement involves (issue #605) - whoever is with the
        group instead and, in a swap or a moved lesson, the absent teacher - what it is, or that it
        no longer applies. Like a guard, an Odoo message as their own preference says, sent once
        the arrangement is in effect (a moved lesson waits for its notice to the families). A
        teacher whose own lesson was moved to fill another gap (issue #645) is not away: they are
        told about their own move, and the absent teacher named is the one the chain started from;
        a shared lesson moved for several groups is one message naming them all. `notified`: the
        `(teacher told, teacher who moves, day, arrangement, lesson left free)` already told by the
        same action, skipped and filled in (see _notify_arrangements)."""
        self.ensure_one()
        course = self.env['ems.course']
        absent = course._cover_original_absent(self)
        pack = self._decision_pack()
        # Every co-teacher of the lesson (issue #678): those who move it and those left on guard.
        teachers = pack.guard_employee_id | self.stayed_employee_ids
        if self.arrangement_type in ('swap', 'move') and absent == self.absent_employee_id:
            teachers |= pack.absent_employee_id
        groups = format_list(self.env, self._with_siblings().group_id.mapped('name'))
        diagrams = {}  # the picture of this decision, drawn once per language
        for teacher in teachers:
            if notified is not None:
                key = (teacher.id, self.date, self.arrangement_type, self.vacated_hour_from, self.hour_from,
                       self.guard_employee_id.id if self.arrangement_type == 'manual' else False)
                if key in notified:
                    continue
                notified.add(key)
            partner = self._guard_partner(teacher)
            if not partner:
                continue
            cover = self.with_context(lang=partner.lang or self.env.lang)
            values = {'group': groups, 'date': format_date(cover.env, cover.date)}
            if cancelled:
                subject = cover.env._("Arrangement cancelled: %(group)s, %(date)s", **values)
                intro = cover.env._("This arrangement no longer applies, the usual timetable is back:")
            else:
                subject = cover.env._("Timetable arrangement: %(group)s, %(date)s", **values)
                intro = cover.env._("A change in your timetable has been agreed to cover an absence:")
            details = [
                cover._arrangement_label(),
                cover.env._("Date: %s", values['date']),
                cover.env._("Group: %s", values['group']),
                cover.env._("Absent teacher: %s", absent.name),
            ]
            own_move = cover._own_move_box(teacher, pack, cancelled)
            picture = Markup() if cancelled else cover._diagram_html(diagrams)
            outcome = Markup() if cancelled else cover._arrangement_outcome()
            body = Markup("<p>{}</p>{}{}{}{}").format(intro, own_move, picture, outcome, self.env['ems.base'].build_html_list(details))
            cover.sudo().message_notify(partner_ids=partner.ids, subject=subject, body=body,
                                        email_layout_xmlid=STAFF_MAIL_LAYOUT)

    def _diagram_html(self, diagrams):
        """The picture of this decision's moves (issue #991) for the message, in this record's
        language, drawn once per language (`diagrams`). It is an attachment whose image the email
        carries inside, never a link anybody could open: it shows the centre's timetables (see
        ir_mail_server.py). Nothing when there is no move to draw: the text says the same."""
        self.ensure_one()
        lang = self.env.lang
        if lang not in diagrams:
            diagram = self.env['ems.arrangement_diagram']
            png = diagram._render_png(diagram._build_days(self._with_siblings() | self))
            url = False
            if png:
                attachment = self.env['ir.attachment'].sudo().create({
                    'name': f"{INLINE_IMAGE_PREFIX}arrangement-{self.id}-{lang}.png", 'raw': png, 'mimetype': 'image/png',
                    'res_model': self._name, 'res_id': self.id})
                url = f"/web/image/{attachment.id}?access_token={attachment.generate_access_token()[0]}"
            diagrams[lang] = url
        if not diagrams[lang]:
            return Markup()
        return Markup('<p><strong>{}</strong></p><p><img src="{}" alt="{}" style="max-width:100%;height:auto"/></p>').format(
            self.env._("All the moves"), diagrams[lang], self.env._("Original timetable and new timetable, with an arrow for each lesson that moves"))

    def _arrangement_outcome(self):
        """What the whole decision gains and costs, under its picture (issue #991): the hours the
        group keeps with a normal class instead of a guard teacher, and what it costs - every
        entry or exit time it changes, and the hour a moved lesson leaves without class."""
        self.ensure_one()
        course = self.env['ems.course']
        moves = (self._with_siblings() | self).filtered(
            lambda cover: cover.cover_type == 'arrangement' and cover.arrangement_type in ('swap', 'move'))
        if not moves:
            return Markup()
        costs = [label for cover in moves for label in course._cover_schedule_changes(cover)]
        costs += [self.env._("The group has no class at %s.", course._format_report_time(cover.vacated_hour_from))
                  for cover in moves if cover.arrangement_type == 'move' and cover.vacated_hour_to]
        return Markup('<p><strong>{}</strong> {}</p><p><strong>{}</strong></p>{}').format(
            self.env._("What it gains:"),
            self.env._("%s h of normal class instead of a guard teacher.", self.env['ems.arrangement_diagram']._moved_hours(moves)),
            self.env._("What it costs:"),
            self.env['ems.base'].build_html_list(list(dict.fromkeys(costs)) or [self.env._("Nobody's entry or exit time changes.")]))

    def _own_move_box(self, teacher, pack, cancelled):
        """The box that opens an arrangement's message to `teacher` (issue #991): what changes in
        their own timetable, before and now, whatever the rest of the arrangement does; nothing
        when it is cancelled (the usual timetable is simply back) or it is not a move of theirs
        (a manual arrangement is free text)."""
        self.ensure_one()
        if cancelled or self.arrangement_type not in ('swap', 'move'):
            return Markup()
        course = self.env['ems.course']
        groups = format_list(self.env, self._with_siblings().group_id.sorted('name').mapped('name'))
        usual = f"{course._format_report_time(self.vacated_hour_from)}-{course._format_report_time(self.vacated_hour_to)}"
        gap = f"{course._format_report_time(self.hour_from)}-{course._format_report_time(self.hour_to)}"
        if teacher in pack.guard_employee_id:
            lines = [self.env._("Before: %(time)s with %(groups)s", time=usual, groups=groups),
                     self.env._("Now: %(time)s with %(groups)s", time=gap, groups=groups)]
        elif teacher in pack.absent_employee_id:
            lines = [self.env._("Before: %(time)s with %(groups)s", time=gap, groups=groups),
                     self.env._("Now: %(time)s with %(groups)s", time=usual, groups=groups)]
        else:  # a co-teacher left on guard at their lesson's usual time
            lines = [self.env._("Before: %(time)s with %(groups)s", time=usual, groups=groups),
                     self.env._("Now: %(time)s on guard duty", time=usual)]
        own = pack.filtered(lambda other: other.guard_employee_id == teacher)[:1]
        shifts = course._cover_schedule_changes(own.with_env(self.env) if own else self, reader=teacher)
        lines += shifts or [self.env._("Your entry and exit times do not change.")]
        return Markup('<div style="background-color:#fdeedc;border-left-width:4px;border-left-style:solid;border-left-color:#ef902a;'
                      'padding:8px 12px;margin:8px 0">'
                      '<strong>{}</strong>{}</div>').format(self.env._("Your move"), self.env['ems.base'].build_html_list(lines))

    def _board_records(self, absent_employee_id, group_id, guard_employee_id, duty_id=False):
        """The records a board action names: the absent teacher, what of theirs is covered - a
        class of `group_id`, or (issue #606) their guard duty `duty_id` - and the guard."""
        absent = self.env['hr.employee'].browse(absent_employee_id).exists()
        group = self.env['ems.group'].browse(group_id).exists() if group_id else self.env['ems.group']
        duty = self.env['ems.non_teaching_type'].browse(duty_id).exists() if duty_id else self.env['ems.non_teaching_type']
        guard = self.env['hr.employee'].browse(guard_employee_id).exists()
        if not (absent and bool(group) != bool(duty) and guard):
            raise UserError(_("The class or the guard teacher no longer exists."))
        return absent, group, duty, guard

    def _check_board_assignable(self, day, hour_from, hour_to, absent, group, duty, guard):
        """What `guard` may be sent to: the block of `group`'s day, or the absent teacher's own
        guard duty `duty` - the day is not over, it still needs a guard, `guard` is on regular
        guard duty then and the user may send them (issue #721: another area may organise them, see
        ems.course._can_move_teacher). Raises otherwise. Returns that block (or duty entry) and the
        part of the period `guard` covers (issue #637: their guard duty may only overlap part of it)."""
        course = self.env['ems.course']
        course._check_board_day_open(day)
        if duty:
            needed = course._get_needed_duty_entry(day, duty, absent, hour_from, hour_to)
            if not needed:
                raise UserError(_("This guard duty no longer needs covering: the absence or the timetable has changed. Reload the board."))
        else:
            needed = course._get_needed_absence_block(day, group, absent, hour_from, hour_to)
            if not needed:
                raise UserError(_("This class no longer needs covering: the absence or the class has changed. Reload the board."))
        span = course._get_guard_candidates(day, hour_from, hour_to).get(guard)
        if not span:
            raise UserError(_("%s is not on guard duty in this period.", guard.name))
        course._check_can_move_teacher(guard)
        return needed, span

    def _board_current_covers(self, day, hour_from, hour_to, absent, group, duty):
        """Whatever resolves this class (or guard duty) now - a guard or an arrangement, effective
        or not."""
        return self.sudo().search([
            ('state', '=', 'assigned'), ('date', '=', day), ('absent_employee_id', '=', absent.id),
            ('group_id', '=', group.id), ('duty_id', '=', duty.id),
        ]).filtered(lambda cover: overlaps(cover.hour_from, cover.hour_to, hour_from, hour_to))

    def _board_create_cover(self, day, hour_from, hour_to, absent, group, duty, guard, needed, message=False, **values):
        # A guard duty has no subject or room of its own; a class takes its absent teacher's.
        first = (self.env['resource.calendar.attendance'] if duty
                 else needed['entries'].filtered(lambda attendance: attendance.employee_id == absent)[:1])
        return self.sudo().create({
            'date': day, 'hour_from': hour_from, 'hour_to': hour_to,
            'absent_employee_id': absent.id, 'group_id': group.id, 'duty_id': duty.id,
            'subject_id': first.subject_id.id, 'space_id': first.space_id.id,
            'guard_employee_id': guard.id, 'message': message, 'assigned_by_id': self.env.uid,
            **values,
        })

    def _with_siblings(self):
        """These covers and the other covers of the same decisions, applied and withdrawn as a
        whole: for a shared lesson moved for several groups (issue #645), that same move's covers of
        the other groups; for a lesson moved or swapped with its co-teachers (issue #678), theirs."""
        arrangements = self.filtered(lambda cover: cover.arrangement_type in ('swap', 'move') and cover.state == 'assigned')
        if not arrangements:
            return self
        candidates = self.sudo().search([
            ('date', 'in', arrangements.mapped('date')), ('arrangement_type', 'in', ('swap', 'move')),
            ('state', '=', 'assigned')])
        result = pending = self | arrangements
        while pending:
            pending = candidates.filtered(lambda other: other not in result and any(
                self._same_decision(cover, other) for cover in pending))
            result |= pending
        return result

    def _decision_pack(self):
        """This arrangement's covers of its class (issue #678): one per co-teacher moving the
        lesson and per absent teacher, in the same state."""
        self.ensure_one()
        if self.arrangement_type not in ('swap', 'move'):
            return self
        others = self.sudo().search([
            ('date', '=', self.date), ('group_id', '=', self.group_id.id), ('arrangement_type', '=', self.arrangement_type),
            ('state', '=', self.state)])
        return self | others.filtered(lambda other: self._same_decision(self, other))

    @staticmethod
    def _same_decision(cover, other):
        """Whether two arrangement covers are part of one decision: the same lesson taken to the
        same gap - for the same group (the co-teachers who move it, issue #678, and the absent
        teachers of the gap), or by the same teacher for another group (a shared lesson, #645)."""
        return (cover.cover_type == other.cover_type == 'arrangement' and cover.arrangement_type == other.arrangement_type
                and cover.arrangement_type in ('swap', 'move') and cover.date == other.date
                and overlaps(other.vacated_hour_from, other.vacated_hour_to, cover.vacated_hour_from, cover.vacated_hour_to)
                and overlaps(other.hour_from, other.hour_to, cover.hour_from, cover.hour_to)
                and (cover.group_id == other.group_id
                     or (cover.arrangement_type == 'move' and cover.guard_employee_id == other.guard_employee_id)))

    def _arrangement_notice_pairs(self):
        """`{(group id, day)}` whose students' notice these covers concern (issue #649): those of
        the swaps and moved lessons among them."""
        return {(cover.group_id.id, cover.date) for cover in self
                if cover.cover_type == 'arrangement' and cover.arrangement_type in ('swap', 'move')}

    def _board_withdraw(self, message=False):
        """Takes these covers off their class: a guard is released and told so; an arrangement
        simply stops counting, and one still waiting for its notice loses that draft too (nobody
        was told anything yet). A moved shared lesson is withdrawn from all its groups. The
        students' notice of the lessons it moved is brought up to date (issue #649)."""
        covers = self._with_siblings()
        pairs = covers.filtered(lambda cover: cover.state == 'assigned')._arrangement_notice_pairs()
        arrangements = self.browse()
        for cover in covers:
            if not cover.exists() or cover.state != 'assigned':
                continue  # gone with a draft notice of the same move
            if cover.cover_type == 'arrangement' and cover.notice_id.state == 'draft':
                cover.notice_id.unlink()  # cascades to the arrangement waiting for it
                continue
            cover.write({'state': 'released'})
            if cover.cover_type == 'guard':
                cover._notify_guard(cover.guard_employee_id, released=True, message=message)
            elif cover.cover_type == 'support':
                cover._notify_support(released=True, message=message)
            else:
                arrangements |= cover
        arrangements._notify_arrangements(cancelled=True)
        # The co-teachers it left on guard (issue #678) are back at their lesson: whatever they
        # were sent to cover meanwhile is released.
        stayed = arrangements.filtered('stayed_employee_ids')
        if stayed:
            self.sudo().search([
                ('date', 'in', stayed.mapped('date')), ('state', '=', 'assigned'), ('cover_type', '=', 'guard'),
                ('guard_employee_id', 'in', stayed.stayed_employee_ids.ids),
            ]).filtered(lambda guard: any(
                guard.date == cover.date and guard.guard_employee_id in cover.stayed_employee_ids
                and overlaps(guard.hour_from, guard.hour_to, cover.vacated_hour_from, cover.vacated_hour_to)
                for cover in stayed))._board_withdraw(message=message)
        self.env['ems.notice']._sync_arrangement_notices(pairs)

    # Board actions. Called from the guard duty board's absences table
    # (static/src/js/backend/guard_duty_board.js); every one re-checks on the server that the
    # current user may manage the absent teacher's cover, whatever the screen showed.

    @api.model
    @board_audited
    def board_assign(self, day, hour_from, hour_to, absent_employee_id, group_id, guard_employee_id, message=False,
                     duty_id=False):
        """Sends `guard_employee_id` to cover `absent_employee_id`'s class of `group_id` in the
        period - or, with `duty_id` and no group, their guard duty (issue #606) - notifying them.
        The guard covers the part of the period their own guard duty overlaps, all of it or only
        some (issue #637), so several guards can each cover part of one class. Assigning someone
        else to a part that already had a guard releases (and tells) the previous one, and replaces
        an internal arrangement; assigning the same one again re-sends the message, which is how a
        planner adds or corrects the instructions."""
        day = fields.Date.to_date(day)
        absent, group, duty, guard = self._board_records(absent_employee_id, group_id, guard_employee_id, duty_id)
        self.env['ems.course']._check_cover_manager(day, absent, group, hour_from, hour_to)
        needed, (span_from, span_to) = self._check_board_assignable(day, hour_from, hour_to, absent, group, duty, guard)

        # Only what overlaps the part `guard` covers is replaced: another guard may be covering the
        # rest of the class (issue #637).
        current = self._board_current_covers(day, span_from, span_to, absent, group, duty)
        same = current.filtered(lambda cover: cover.cover_type == 'guard' and cover.guard_employee_id == guard
                                and (cover.hour_from, cover.hour_to) == (span_from, span_to))[:1]
        (current - same)._board_withdraw()
        if same:
            cover = same
            cover.write({'message': message, 'assigned_by_id': self.env.uid})
        else:
            cover = self._board_create_cover(day, span_from, span_to, absent, group, duty, guard, needed, message)
        cover._notify_guard(guard, released=False, message=message)
        return cover.id

    @api.model
    @board_audited
    def board_arrange(self, day, hour_from, hour_to, absent_employee_id, group_id, arrangement_type,
                      employee_id=False, note=False, vacated_hour_from=0.0, vacated_hour_to=0.0):
        """Resolves `absent_employee_id`'s class of `group_id` in the period with an internal
        arrangement instead of a guard (issue #605), replacing whatever covered it (a guard is
        released and told). A swap must be one of those the board detected (see
        ems.course._get_arrangement_options): `employee_id` and their lesson with the group at
        `vacated_hour_from`/`_to`. A manual one is `note`, with `employee_id` if a teacher is
        involved. Moved lessons are applied as part of a plan instead (board_apply_plan). The
        teachers involved are told, and a swap sends the notice to the group's students at once
        (issues #649, #652). Returns `{'cover_id', 'notice_action', 'notice_error'}`: the latter two
        that notice's form and the reason, if it could not be sent and stays a draft to review
        (False otherwise)."""
        covers = self._board_arrange_cover(day, hour_from, hour_to, absent_employee_id, group_id, arrangement_type,
                                           employee_id, note, vacated_hour_from, vacated_hour_to)
        students = self.env['ems.notice']._sync_arrangement_notices(covers._arrangement_notice_pairs())
        return {'cover_id': covers[:1].id, **self._board_send_notices(students)}

    def _board_arrange_cover(self, day, hour_from, hour_to, absent_employee_id, group_id, arrangement_type,
                             employee_id=False, note=False, vacated_hour_from=0.0, vacated_hour_to=0.0):
        """board_arrange's arrangement itself, checked, applied and told to the teachers involved,
        without the students' notice: a plan (board_apply_plan) prepares that once for all its
        steps."""
        day = fields.Date.to_date(day)
        absent = self.env['hr.employee'].browse(absent_employee_id).exists()
        group = self.env['ems.group'].browse(group_id).exists()
        teacher = self.env['hr.employee'].browse(employee_id).exists() if employee_id else self.env['hr.employee']
        if not (absent and group) or (employee_id and not teacher):
            raise UserError(_("The class or the guard teacher no longer exists."))
        course = self.env['ems.course']
        course._check_cover_manager(day, absent, group, hour_from, hour_to)
        course._check_board_day_open(day)
        block = course._get_needed_absence_block(day, group, absent, hour_from, hour_to)
        if not block:
            raise UserError(_("This class no longer needs covering: the absence or the class has changed. Reload the board."))
        if block['absences'].get(absent.id) == 'unchecked':
            # Issue #692: they may still be in the building - a guard, or checking them in.
            raise UserError(_("%s has not checked in yet: send a guard teacher, or say they are in the classroom.", absent.name))
        # Teachers rearrange a group's lessons: an arrangement is always about a class, never a
        # guard duty (issue #606), which only a guard can cover.
        duty = self.env['ems.non_teaching_type']
        # A swap takes over the class of every teacher away from it (issue #678): co-teachers are
        # a pack.
        absents = course._block_absents(block) if arrangement_type == 'swap' else absent
        current = self.sudo().browse().union(*(self._board_current_covers(day, hour_from, hour_to, teacher, group, duty)
                                        for teacher in absents))
        values = {'cover_type': 'arrangement', 'arrangement_type': arrangement_type}
        option = None
        if arrangement_type not in ('swap', 'manual'):
            raise UserError(_("This arrangement is no longer possible: the absences or the timetable have changed. Reload the board."))
        if arrangement_type == 'manual':
            if not (note or '').strip():
                raise UserError(_("Describe the arrangement: who moves which lesson."))
            if teacher and course._guard_duty_absence_state(
                    course._get_guard_duty_absence_intervals(day, teacher), teacher, hour_from, hour_to):
                raise UserError(_("%s is away in this period.", teacher.name))
            if teacher:
                course._check_can_move_teacher(teacher)
        else:
            option = next((option for option in course._get_arrangement_options(
                day, group, absents, hour_from, hour_to, exclude=current)
                if option['type'] == arrangement_type and teacher in option['teacher']
                and overlaps(option['hour_from'], option['hour_to'], vacated_hour_from, vacated_hour_to)), None)
            if not option:
                raise UserError(_("This arrangement is no longer possible: the absences or the timetable have changed. Reload the board."))
            values.update(vacated_hour_from=option['hour_from'], vacated_hour_to=option['hour_to'],
                          stayed_employee_ids=[Command.set(option['stays'].ids)])
        current._board_withdraw()
        if option:
            covers = self.sudo().browse().union(*(
                self._board_create_cover(day, hour_from, hour_to, away, group, duty, mover, block, note, **values)
                for away in absents for mover in option['teacher']))
        else:
            covers = self._board_create_cover(day, hour_from, hour_to, absent, group, duty, teacher, block, note, **values)
        covers._notify_arrangements()
        return covers

    @api.model
    def _board_send_notices(self, notices):
        """Sends the notices a board action prepared (issue #652: accepting the arrangement is the
        confirmation) and returns `{'notice_action', 'notice_error'}`: the form of the first one
        that could not be sent and stays a draft to review, and why (both False when every one
        was sent)."""
        drafts, error = notices._send_or_keep_draft()
        if not drafts:
            return {'notice_action': False, 'notice_error': False}
        return {'notice_action': drafts[:1]._absence_change_form_action(),
                'notice_error': _("The notice could not be sent and stays a draft for you to review: %s", error)}

    @api.model
    @board_audited
    def board_apply_plan(self, day, steps, reopen=None, offered=None):
        """Applies the steps of a detected plan (issue #645) the planner kept, in their order:
        `steps` are their 'payload' (see ems.course._arrangement_plan_data). Any subset is
        possible as long as no kept step needs one left out - a move into the gap another one
        leaves, a notice freeing the group from a lesson a move left free - which the server checks
        again, with everything else, against the day as it is now: a stale screen can never apply
        something no longer possible.

        - A moved lesson is an arrangement of each of its groups, one per teacher whose class it
          fills (the absent one, or one whose lesson an earlier step moved); without its notice it
          is in effect at once, and the lesson it leaves free is a class to cover like any other.
        - The notices are one notice per group (issue #652), telling every change the kept steps
          bring to its day (a later entry, an earlier leave, a longer break), sent at once: keeping
          the step is the confirmation. The moves whose lessons it frees the group from wait for it
          as with a single moved lesson, so they are in effect as soon as it is sent. A draft
          prepared earlier for one of those same changes is replaced by it.
        - A swap is applied as board_arrange applies it.
        - Every group whose lessons a move or a swap changes gets a notice to its students (issue
          #649), sent at once too, in effect or not: the arrangement does not wait for it.
        - A correction (issue #659) of what a group's families were told goes in that same notice,
          which is then a correction: one email per group. `reopen`, `(group id, side)`, is the
          side whose communicated change the plan replaces (see
          ems.course.get_change_proposal_options): it is planned as if nothing had been told.
        `offered` (issue #1027) is every step the board showed, checked or not: it is only
        recorded in the board's log (see board_audited), to tell afterwards what was left out.
        The teachers whose lessons move are told once, when their move is in effect. A notice that
        cannot be sent stays a draft, and the moves waiting for it with it, for the planner to
        review and send from its form. Returns `{'cover_ids', 'notice_action', 'notice_error',
        'gaps'}`: the form of the first notice left in draft (to the families first), and why, or
        False; and the classes the applied steps still leave to a guard (issue #710, `{'group_id',
        'hour_from', 'hour_to'}`), for the board to ask who goes."""
        if reopen:
            self = self.with_context(ems_reopen_side=list(reopen))
        day = fields.Date.to_date(day)
        course = self.env['ems.course']
        course._check_board_day_open(day)
        Group, Employee = self.env['ems.group'], self.env['hr.employee']
        moves, notices, corrections = [], [], []
        for step in steps:
            groups = Group.browse(step.get('group_ids') or []).exists()
            if not groups or len(groups) != len(set(step['group_ids'])):
                raise UserError(_("The class or the guard teacher no longer exists."))
            if step['kind'] in ('notice', 'correction'):
                (notices if step['kind'] == 'notice' else corrections).append((groups, tuple(step['change'])))
                continue
            ids = [set(step.get(key) or []) for key in ('teacher_ids', 'absent_ids', 'stay_ids')]
            teachers, absents, stays = (Employee.browse(sorted(employee_ids)).exists() for employee_ids in ids)
            joined = Group.browse(step.get('joined_group_ids') or []).exists()
            if step['kind'] not in ('move', 'swap', 'join') or not teachers or (step['kind'] == 'swap' and not absents) \
                    or len(teachers) + len(absents) + len(stays) != sum(map(len, ids)) \
                    or len(joined) != len(set(step.get('joined_group_ids') or [])) or (step['kind'] == 'join') != bool(joined):
                raise UserError(_("The class or the guard teacher no longer exists."))
            moves.append((step['kind'], teachers, tuple(step['lesson']), tuple(step['target']), groups, absents, stays, joined))
        if not moves and not notices and not corrections:
            raise UserError(_("Choose at least one step of the arrangement."))
        context = course._arrangement_context(day)
        linked = course._linked_groups(context, (moves[0][4] if moves else (notices + corrections)[0][0])[:1])
        if any((move[4] | move[7]) - linked for move in moves) \
                or any(groups - linked for groups, _change in notices + corrections):
            raise UserError(_("This arrangement is no longer possible: the absences or the timetable have changed. Reload the board."))
        planner, _states = course._arrangement_planner(context, linked)
        planned = [(kind, frozenset(teachers.ids), lesson, target, frozenset(groups.ids), frozenset(absents.ids),
                    frozenset(stays.ids), frozenset(joined.ids))
                   for kind, teachers, lesson, target, groups, absents, stays, joined in moves]
        if planner.check(planned, [(group.id, change) for groups, change in notices for group in groups]):
            raise UserError(_("This arrangement is no longer possible: the absences or the timetable have changed. Reload the board."))
        gaps = planner.gaps(planned, [(group.id, change) for groups, change in notices + corrections for group in groups])

        created = self.browse()
        applied = ()
        for (kind, teachers, lesson, target, groups, absents, stays, joined), step in zip(moves, planned):
            if kind == 'swap':
                created |= self._board_arrange_cover(day, *target, absents[:1].id, groups.id, 'swap', teachers[:1].id, False,
                                                     *lesson)
            else:
                created |= self._board_create_move(context, planner.simulate(applied), day, teachers, lesson, target, groups,
                                                   stays, joined=joined)
            applied = (*applied, step)
        for cover in created:
            course._check_cover_manager(day, cover.absent_employee_id, cover.group_id, cover.hour_from, cover.hour_to)

        Notice = self.env['ems.notice']
        changes_by_group = {}
        for groups, change in notices + corrections:
            for group in groups:
                changes_by_group.setdefault(group, []).append(change)
        families = Notice
        group_states = course._get_absence_change_states(day, Group.union(*changes_by_group)) if changes_by_group else {}
        for group, changes in changes_by_group.items():
            states = group_states[group.id].values()
            replaced = Notice
            rectification = False
            for change in changes:
                # A side already told is changed as a correction (issue #659): a stale one, or one
                # whoever organises it changes their mind about.
                state, _option = course._find_change_state(states, change)
                if not state:
                    raise UserError(_("This arrangement is no longer possible: the absences or the timetable have changed. Reload the board."))
                rectification = rectification or bool(state['communicated'])
                if not any(course._is_absence_manager(course._original_absent(context['covers'] | created, teacher, group, 0, 24), group)
                           for teacher in state['teachers']):
                    raise AccessError(_("Only whoever organises the absences of this group's classes can do this."))
                if course._same_change(state['draft_change'], change):
                    replaced |= state['draft']
            notice = Notice._create_absence_change_notice(changes, group, day, rectification=rectification)
            created.sudo().filtered(lambda cover, group=group, changes=changes: cover.group_id == group
                                    and cover.arrangement_type == 'move' and any(course._change_window_contains(
                                        change, cover.vacated_hour_from, cover.vacated_hour_to) for change in changes)
                                    ).notice_id = notice
            # A draft prepared earlier for these same changes (proposed alone, or a plan's notice
            # that could not be sent) is replaced: whatever waited for it now waits for this one.
            replaced = replaced.filtered(lambda draft, changes=changes: all(any(
                course._same_change(told, change) for change in changes) for told in draft._absence_change_tuples()))
            if replaced:
                self.sudo().search([('notice_id', 'in', replaced.ids)]).notice_id = notice
                replaced.sudo().unlink()
            families |= notice
        # Every teacher is told once below, for everything in effect: not once per notice sent.
        sent = self._board_send_notices(families.with_context(ems_skip_arrangement_notify=True))
        created.filtered(lambda cover: cover.arrangement_type == 'move' and cover.is_effective)._notify_arrangements()
        students = Notice._sync_arrangement_notices(created._arrangement_notice_pairs())
        result = self._board_send_notices(students)
        if sent['notice_action']:
            result = sent
        return {'cover_ids': created.ids, **result, 'gaps': [
            {'group_id': group_id, 'hour_from': period[0], 'hour_to': period[1]} for group_id, period in gaps]}

    def _board_create_move(self, context, day_blocks, day, teachers, lesson, target, groups, stays, joined=None):
        """The covers of one moved lesson (issue #645): one per group, per teacher whose class in
        the gap it fills, the gap being as earlier steps of the plan left it (`day_blocks`, see
        ArrangementPlanner.simulate), and per co-teacher who moves it (`teachers`, issue #678);
        `stays`, those who cannot follow it. Joined with the other half of a split group (`joined`,
        issue #660), the lesson is the one the teachers teach that half then, in its room."""
        Employee = self.env['hr.employee']
        Attendance = self.env['resource.calendar.attendance']
        joint = Attendance.union(*(context['by_teacher'].get(teacher.id, Attendance) for teacher in teachers)).filtered(
            lambda attendance: joined and attendance.group_ids & joined
            and overlaps(attendance.hour_from, attendance.hour_to, *target))[:1]
        vals = []
        for group in groups:
            block = next(block for block in day_blocks[group.id] if overlaps(block['hour_from'], block['hour_to'], *target))
            for absent in Employee.browse(sorted(block['teachers'])):
                first = context['by_teacher'].get(absent.id, self.env['resource.calendar.attendance']).filtered(
                    lambda attendance, block=block, group=group: group in attendance.group_ids
                        and overlaps(attendance.hour_from, attendance.hour_to, block['hour_from'], block['hour_to']))[:1]
                vals += [{
                    'date': day, 'hour_from': block['hour_from'], 'hour_to': block['hour_to'],
                    'absent_employee_id': absent.id, 'group_id': group.id,
                    'subject_id': first.subject_id.id, 'space_id': (joint or first).space_id.id,
                    'guard_employee_id': teacher.id, 'assigned_by_id': self.env.uid,
                    'cover_type': 'arrangement', 'arrangement_type': 'move',
                    'vacated_hour_from': lesson[0], 'vacated_hour_to': lesson[1],
                    'stayed_employee_ids': [Command.set(stays.ids)],
                    'joined_group_ids': [Command.set((joined or self.env['ems.group']).ids)],
                } for teacher in teachers]
        return self.sudo().create(vals)

    # Support (issue #725): a guard sent to a class whose teacher is there, to help them.

    @api.model
    def get_support_options(self, day, hour_from, hour_to, guard_employee_id):
        """What the guard duty board's dialog needs to send `guard_employee_id`, on guard in the
        period, as a support: the classes they could go to ('options', see
        ems.course._get_support_options) and the supports they already give then ('current'), each
        with whether the user may withdraw it."""
        day = fields.Date.to_date(day)
        guard = self.env['hr.employee'].browse(guard_employee_id).exists()
        if not guard:
            raise UserError(_("The class or the guard teacher no longer exists."))
        course = self.env['ems.course']
        covers = self.sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('cover_type', '=', 'support'),
            ('guard_employee_id', '=', guard.id), ('hour_from', '<', hour_to), ('hour_to', '>', hour_from)])
        editable = day >= self.env['ems.datetime_utils'].get_local_today()
        return {
            'options': course._get_support_options(day, hour_from, hour_to, guard) if not covers else [],
            'current': [{
                'id': cover.id,
                'label': _("%(group)s - %(teacher)s", group=cover.group_id.name, teacher=cover.absent_employee_id.name),
                'time': course._period_label(cover.hour_from, cover.hour_to),
                'message': cover.message or '',
                'can_release': editable and course._is_absence_manager(cover.absent_employee_id, cover.group_id),
            } for cover in covers],
        }

    @api.model
    @board_audited
    def board_support(self, day, hour_from, hour_to, guard_employee_id, teacher_employee_id, group_id, message=False):
        """Sends `guard_employee_id`, on guard in the period, to `teacher_employee_id`'s class of
        `group_id` to support them, for the part of the class their guard duty overlaps, and tells
        both. Only whoever manages that teacher's absences in that group may (the same people who
        would organise the class if the teacher were away), and only a guard of their area."""
        day = fields.Date.to_date(day)
        guard = self.env['hr.employee'].browse(guard_employee_id).exists()
        teacher = self.env['hr.employee'].browse(teacher_employee_id).exists()
        group = self.env['ems.group'].browse(group_id).exists()
        if not (guard and teacher and group):
            raise UserError(_("The class or the guard teacher no longer exists."))
        course = self.env['ems.course']
        course._check_board_day_open(day)
        course._check_absence_manager(teacher, group)
        option = next((option for option in course._get_support_options(day, hour_from, hour_to, guard)
                       if option['teacher_id'] == teacher.id and option['group_id'] == group.id), None)
        if not option:
            raise UserError(_("%(guard)s cannot be sent to support this class now: they are no longer free, or the "
                              "class or its teacher has changed. Reload the board.", guard=guard.name))
        lesson = self.env['resource.calendar.attendance'].browse(option['attendance_id'])
        cover = self._board_create_cover(
            day, option['hour_from'], option['hour_to'], teacher, group, self.env['ems.non_teaching_type'], guard,
            {'entries': lesson}, message, cover_type='support')
        cover._notify_support(released=False, message=message)
        return cover.id

    @api.model
    @board_audited
    def board_release(self, cover_id, message=False):
        """Takes the guard off a class (because it no longer needs covering, or the planner
        changed their mind) and tells them so; on an internal arrangement, withdraws it."""
        cover = self.sudo().browse(cover_id).exists()
        if not cover or cover.state != 'assigned':
            raise UserError(_("This assignment no longer exists. Reload the board."))
        self.env['ems.course']._check_cover_manager(
            cover.date, cover.absent_employee_id, cover.group_id, cover.hour_from, cover.hour_to)
        cover._board_withdraw(message=message)
        return True

    # Self-assignment (issue #601): a teacher on guard duty takes a class still left without
    # anybody on their own, without waiting for its planner. Nobody is told - the board already
    # shows it - and only a class with no guard yet can be taken; changing someone else's
    # assignment stays with the absent teacher's chain of command.

    @api.model
    @board_audited
    def board_self_assign(self, day, hour_from, hour_to, absent_employee_id, group_id, duty_id=False):
        """The current user, on regular guard duty in the period, covers `absent_employee_id`'s
        class of `group_id` - or their guard duty `duty_id` (issue #606) - themselves: the part of
        it their own guard duty overlaps (issue #637)."""
        day = fields.Date.to_date(day)
        guard = self.env.user.employee_id
        if not guard:
            raise UserError(_("Only a teacher on guard duty can cover a class."))
        absent, group, duty, guard = self._board_records(absent_employee_id, group_id, guard.id, duty_id)
        needed, (span_from, span_to) = self._check_board_assignable(day, hour_from, hour_to, absent, group, duty, guard)
        # Their own part of the class (issue #637), as long as nobody covers it yet.
        if self._board_current_covers(day, span_from, span_to, absent, group, duty):
            raise UserError(_("This class already has a guard teacher assigned. Reload the board."))
        return self._board_create_cover(day, span_from, span_to, absent, group, duty, guard, needed).id

    @api.model
    @board_audited
    def board_self_release(self, cover_id):
        """The current user stops covering a class they took themselves. One their planner sent
        them to can only be released by the planner."""
        cover = self.sudo().browse(cover_id).exists()
        if not cover or cover.state != 'assigned':
            raise UserError(_("This assignment no longer exists. Reload the board."))
        if not cover.is_self_assigned or cover.assigned_by_id != self.env.user:
            raise AccessError(_("Only the guard teacher who took this class themselves can leave it."))
        self.env['ems.course']._check_board_day_open(cover.date)
        cover.write({'state': 'released'})
        return True

    # "The teacher is in the classroom" (issue #692): a class on the table only because its teacher
    # has not checked in, resolved by checking them in at the current time.

    @api.model
    @board_audited
    def board_mark_present(self, day, hour_from, hour_to, absent_employee_id, group_id=False, duty_id=False):
        """Checks `absent_employee_id` in now, on behalf of the current user - on guard in the period
        or managing the absence (ems.course._can_mark_present) - because they are in the classroom
        after all, and tells them. Only while their class (of `group_id`, or their guard duty
        `duty_id`) is going on and they have still not checked in. With neither (issue #725), it is
        their regular guard duty in the period: a guard on the board's guard column."""
        day = fields.Date.to_date(day)
        absent = self.env['hr.employee'].browse(absent_employee_id).exists()
        group = self.env['ems.group'].browse(group_id).exists() if group_id else self.env['ems.group']
        if not absent or (group_id and duty_id) or (group_id and not group):
            raise UserError(_("The class or the teacher no longer exists."))
        course = self.env['ems.course']
        course._check_board_day_open(day)
        if not course._can_mark_present(day, absent, group, hour_from, hour_to):
            raise AccessError(_("Only a guard teacher on duty then, or whoever manages the absences of %s, can "
                                "register their check-in.", absent.name))
        if not course._is_unchecked_in_progress(day, absent, hour_from, hour_to):
            raise UserError(_("%s can no longer be checked in from here: the class is not going on now, or they "
                              "have already checked in. Reload the board.", absent.name))
        # Naive UTC with no microseconds, as the automatic check-in does (see
        # ems.attendance_session_header._auto_checkin_teacher): hr.employee's last_attendance_id is
        # computed against exactly that "now".
        attendance = self.env['hr.attendance'].sudo().create({
            'employee_id': absent.id,
            'check_in': fields.Datetime.now(),
            'in_mode': 'manual',
            'ems_checked_in_by_id': self.env.uid,
        })
        attendance._notify_checked_in_by()
        return attendance.id
