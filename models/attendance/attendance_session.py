# -*- coding: utf-8 -*-

import logging
from collections import defaultdict

from markupsafe import Markup

from odoo import models, fields, api, _
from .absence_coverage import overlaps
from .attendance_schedule import EmsAttendanceSchedule
from datetime import datetime, timedelta, timezone
from odoo.exceptions import ValidationError, UserError, AccessError
from odoo.osv import expression
from psycopg2 import IntegrityError

_logger = logging.getLogger(__name__)

# What a justified line can be switched to, besides justified itself (issue #811): only the ordinary absence stays locked.
JUSTIFIED_OVERRIDE_TARGETS = ('attended', 'delayed', 'delayed_severe')
# All the roll-call screen changes on a line, and the only fields guard duty may touch (issues #884, #940).
ROLL_CALL_FIELDS = {'status_id', 'notes', 'active'}

class EmsAttendanceSessionHeader(models.Model):
    _name = "ems.attendance_session_header"
    _description = "Attendance session header: contains the main data about an attendance session."
    _inherit = ['ems.base', 'ems.datetime_utils', 'mail.thread', 'mail.activity.mixin']
    _sql_constraints = [
        (
            'attendance_session_is_duped',
            'UNIQUE(date, attendance_schedule_id)',
            'Duped session (same schedule and date).' # Translated message within the method 'create'.
        )
    ]
    # NOTE: This is an statistical data model, should be unaltered if master-data (template, etc.) changes, so the parent data will be copied.
    weekday = fields.Selection(string="Weekday", compute="_compute_weekday", selection=EmsAttendanceSchedule.weekdays_selection, store=True)
    # When the class was held: the schedule line's own hours, or the ones an internal arrangement of
    # the guard duty board gave it that day (issue #661).
    start_time = fields.Float("Start Time", compute="_compute_hours", store=True)
    end_time = fields.Float("End Time", compute="_compute_hours", store=True)
    time_range = fields.Char("Time range", compute="_compute_hours", store=True)
    moved_from = fields.Char(string="Usual time", compute="_compute_class_label", compute_sudo=True,
                             help="The class's time in the timetable, when it was held at another one that day.")
    class_label = fields.Char(string="Class", compute="_compute_class_label", compute_sudo=True)

    date = fields.Date(string="Date", default=fields.Datetime.now, required=True)
    start_date = fields.Datetime(compute="_compute_hours", store=True)
    end_date = fields.Datetime(compute="_compute_hours", store=True)

    # TODO:
    #   1. Remove unnecessary data.
    #   2. Related data should not be never removed, but archived.
    #   For example:
    #    1. New course, so new templates.
    #   2. Removing templates, removes also the schedules.
    #   3. Sessions are linked to schedules, so cannot be removed because never should be removed by cascade (only manually).
    #    4. The same if a student's group is removed, it should really be archived.
    # NOTE: 'ems.attendance_template' no longer has its own 'level_id' (dropped 2026-08-05 - see
    # plans/attendance_template_multi_study.md), so this derives from the group instead - same
    # "first group wins" convention used everywhere else group-derived data is needed. Kept as a
    # real compute (not a plain related=) because the path goes through 'group_ids', a Many2many,
    # in the MIDDLE - Odoo's related mechanism only supports that as the FINAL segment.
    level_id = fields.Many2one(string="Level", comodel_name="ems.level", compute="_compute_level_id", store=True)
    # NOTE: Many2many since 2026-08-05 (was Many2one) - follows attendance_template.study_ids's
    # own cardinality change. Explicit relation/column names: this is a genuinely new relation
    # (the old field was a plain Many2one, no prior M2M table to preserve).
    study_ids = fields.Many2many(
        string="Studies", comodel_name="ems.study", related="attendance_schedule_id.attendance_template_id.study_ids",
        store=True, relation="ems_attendance_session_header_ems_study_rel",
        column1="ems_attendance_session_header_id", column2="ems_study_id",
    )
    # NOTE: plain 'related' fields since 2026-08-05 - safe now that ems.attendance_template's own
    # identity fields (subject_id/group_ids/teacher_ids) are locked once a template has real
    # sessions (see 'has_sessions'), so the source can never drift under an already-taken
    # attendance record. A 'related' field defaults to compute_sudo=True in Odoo
    # (see odoo/fields.py's own Field._setup_attrs), matching the '.sudo()' the old hand-written
    # computes needed to read through ems.attendance_template's own restrictive record rules.
    # NOTE: explicit relation/column names - unlike a compute=, a related= Many2many field doesn't
    # auto-derive the same relation table a plain stored field would; without these, Odoo tries to
    # create a brand-new (badly-named) one instead of reusing the one already holding real data.
    group_ids = fields.Many2many(
        string="Groups", comodel_name="ems.group", related="attendance_schedule_id.attendance_template_id.group_ids",
        store=True, relation="ems_attendance_session_header_ems_group_rel",
        column1="ems_attendance_session_header_id", column2="ems_group_id",
    )
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", related="attendance_schedule_id.attendance_template_id.subject_id", store=True)
    topic = fields.Char(string="Topic", related="attendance_schedule_id.attendance_template_id.topic", store=True)
    space_id = fields.Many2one(string="Space", comodel_name="ems.space", related="attendance_schedule_id.space_id", store=True)
    template_teacher_ids = fields.Many2many(
        string="Template's teachers", comodel_name="hr.employee", related="attendance_schedule_id.attendance_template_id.teacher_ids",
        store=True, relation="ems_attendance_session_header_hr_employee_rel",
        column1="ems_attendance_session_header_id", column2="hr_employee_id",
    )
    session_teacher_id = fields.Many2one(string="Session's teacher", comodel_name="hr.employee", domain="[('employee_type', '=', 'teacher')]", required=True, default=lambda self: self._default_teacher_id(), store=True)
    mode = fields.Selection(string="Mode", selection=[('scheduled', 'Scheduled'), ('guard', 'Guard'), ('manual', 'Manual')], default="scheduled", required=True)

    attendance_session_line_ids = fields.One2many(string="Statuses", comodel_name="ems.attendance_session_line", inverse_name="attendance_session_id")
    # Same lines, including the ones removed from the roll-call (issue #537), for the History form
    # to list them greyed out. A view-level context can't do it: the parent read already filters them.
    all_attendance_session_line_ids = fields.One2many(
        string="All statuses", comodel_name="ems.attendance_session_line", inverse_name="attendance_session_id",
        context={'active_test': False},
    )
    attendance_schedule_id = fields.Many2one(string="Session", comodel_name="ems.attendance_schedule", required=True)

    notes = fields.Text("Notes")

    @api.depends("attendance_schedule_id")
    def _compute_weekday(self):
        for session in self:
            session.weekday = session.attendance_schedule_id.weekday

    @api.depends("attendance_schedule_id", "date")
    def _compute_hours(self):
        """A later change of the arrangements only reaches the sessions still to come (see
        _ems_follow_arrangements): what was held keeps the time it was held at."""
        for date, sessions in self.grouped("date").items():
            moved = self.env["ems.absence_cover"]._get_day_lessons(date)["hours"] if date else {}
            for session in sessions:
                schedule = session.attendance_schedule_id
                held = moved.get(schedule.id)
                session.start_time, session.end_time = held or (schedule.start_time, schedule.end_time)
                session.time_range = self._time_range_label(*held) if held else schedule.time_range
                for name, hour in (("start_date", session.start_time), ("end_date", session.end_time)):
                    session[name] = session.datetime_to_odoo(session.time_float_to_utc_datetime(date, hour))

    @api.model
    def _time_range_label(self, start_time, end_time):
        """As ems.attendance_schedule.time_range writes it."""
        label = self.env["ems.course"]._format_report_time
        return f"{label(start_time)} - {label(end_time)}"

    @api.depends("attendance_schedule_id", "time_range")
    @api.depends_context("lang")
    def _compute_class_label(self):
        """The class as its schedule line names it, at the time it was held, and its usual one
        when it is not the same."""
        for session in self:
            schedule = session.attendance_schedule_id
            session.moved_from = schedule.time_range if session.time_range != schedule.time_range else False
            session.class_label = schedule._ems_label(schedule._weekday_label(schedule.weekday), session.time_range)

    @api.model
    def _ems_follow_arrangements(self, days, groups):
        """The internal arrangements of `groups` on `days` changed (issue #661): their sessions
        already started of classes still to come (a roll-call taken ahead) follow them. The rest
        keep their time. An arrangement never changes another group's class (_get_day_lessons), so
        the roll-calls started for the rest of the centre are not even read."""
        if groups:
            self.sudo().search([
                ("date", "in", list(days)), ("start_date", ">", fields.Datetime.now()),
                ("attendance_schedule_id.attendance_template_id.group_ids", "in", groups.ids)])._compute_hours()

    @api.depends("group_ids.level_id")
    def _compute_level_id(self):
        for session in self:
            session.level_id = session.group_ids[:1].level_id

    @api.depends('class_label', 'date')
    def _compute_display_name(self):
        for session in self:
            session.display_name = "%s | %s | %s" % (session.class_label, session.date, session.space_id.name)

    @api.constrains('date', 'attendance_schedule_id')
    def _check_class_taken_once(self):
        """One roll-call per class and day, whatever line it hangs from: a line with sessions whose
        room changes is archived and replaced by a copy with the same template, weekday and hours
        (ems.attendance_mixin._write_or_new_version), which the UNIQUE(date, schedule) constraint
        can't tell apart from the original (issue #699). A second session would count that class
        twice in every student's attendance. Overlapping hours, not equal ones: the next hour of
        the same template is a different class (a continuation). sudo() and active_test=False: the
        other session may be another teacher's, on an archived line."""
        for session in self:
            taken = self._taken_time_slots(session.date)
            if self._is_slot_taken(taken, session.attendance_schedule_id, exclude_id=session.id):
                raise ValidationError(self._duplicate_session_message())

    @api.constrains('date', 'attendance_schedule_id')
    def _check_may_take_class(self):
        """Issues #938, #940: somebody else's class is only taken on the days the roll-call screen
        offers it (today's, on guard duty, or one the user was sent to cover). Its teachers,
        whoever is above them in the hierarchy and an administrator may also take it later. Here
        and not only in create_scheduled_session(), so a plain create() or write() can't do it
        either. Not an ir.rule: on a new record 'create_uid' already satisfies the sessions' own
        rule."""
        if self.env['ems.attendance_session_line']._ems_unlimited_roll_call():
            return
        for session in self:
            if not session._ems_user_may_take_class():
                raise AccessError(self._roll_call_not_offered_message())

    def _ems_user_may_take_class(self):
        """Whether the current user may take (or act on) this session's roll-call: its teachers
        and their substitutes, whoever is above them in the hierarchy, today's class on guard duty,
        a class they were sent to cover, and the administrators. One rule for the constraint above
        and for every action the roll-call screen offers on a line (issue #463). It judges
        self.env.user whatever the environment's sudo: the reads are done as superuser, the
        decision never is."""
        self.ensure_one()
        user = self.env.user
        if user._ems_is_top_admin():
            return True
        session = self.sudo()
        if session._ems_open_to_guard():
            return True
        teachers = session.attendance_schedule_id.attendance_template_id.teacher_ids
        # tutor_scope_user_ids: the teacher plus their chiefs up the chain and the Director.
        # Only walked for somebody who does not teach the class.
        return user in teachers.acting_user_ids or user in teachers.tutor_scope_user_ids

    @api.model
    def _taken_time_slots(self, date):
        """{template id: [(session id, start_time, end_time)]} of every session of 'date', anyone's
        (sudo) and also those on archived lines (active_test=False): what '_is_slot_taken' checks
        against. The hours are the line's own: what tells a class apart is its place in the
        timetable, whatever time an arrangement gave it that day (issue #661). One search for the
        whole day, so a caller checking many lines pays it once."""
        taken = defaultdict(list)
        sessions = self.sudo().with_context(active_test=False).search([('date', '=', date)])
        for session in sessions:
            schedule = session.attendance_schedule_id
            taken[schedule.attendance_template_id.id].append((session.id, schedule.start_time, schedule.end_time))
        return taken

    @api.model
    def _is_slot_taken(self, taken, schedule, exclude_id=None):
        """Whether 'schedule's class already has a session in 'taken' ('_taken_time_slots'): same
        template and overlapping hours."""
        return any(
            session_id != exclude_id and start < schedule.end_time and end > schedule.start_time
            for session_id, start, end in taken.get(schedule.attendance_template_id.id, ())
        )

    def _duplicate_session_message(self):
        return _('The current session already exists. Please, edit the existing one (maybe has been created by another teacher) or choose another available session.')

    def _default_teacher_id(self):
        return self.env["hr.employee"].search([("user_id", "=", self.env.uid), ("employee_type", "=", "teacher")]) or False


    def _get_notification_status_eta(self):
        return fields.Datetime.now() + timedelta(seconds=self.env.company.attendance_issue_status_delay * 60) # from minutes to seconds

    def _get_or_create_issue_status(self, issue_student, attendance_session_line, send_to, rectification, issue_kind='attendance'):
        data = self.get_issue_status(attendance_session_line, issue_kind)
        repo = data["repo"]
        issue_status = data["values"]

        # A phone issue that follows its own correction starts a new one: the phone is not stored again.
        if not issue_status or rectification or (issue_kind == 'phone' and issue_status.rectification):
            # browse(), not search(): a line removed from the roll-call is archived, and its
            # rectification must still find it. No status then: the student wasn't required to attend.
            as_id = self.sudo().env['ems.attendance_session_line'].browse(attendance_session_line)
            # A phone issue (issue #463) says nothing about the attendance: no status, no notes.
            about_attendance = issue_kind == 'attendance'
            issue_status = repo.create({
                'attendance_issue_student_id': issue_student.id,
                'attendance_session_line_id': attendance_session_line,
                'issue_kind': issue_kind,
                'attendance_status_id': as_id.status_id.id if about_attendance and as_id.active else False,
                'not_expected_reason': False if not about_attendance or as_id.active else as_id.not_expected_reason,
                'rectification': rectification,
                'notes': as_id.notes if about_attendance else False,
                'send_to': send_to,
            })

            if rectification:
                must_rectify = self.sudo().env['ems.attendance_issue_status'].sudo().search([('attendance_session_line_id', '=', attendance_session_line), ('issue_kind', '=', issue_kind), ('rectified_by', '=', False), ('id', '!=', issue_status.id)])
                for rect in must_rectify:
                    rect.write({'rectified_by' : issue_status.id})

        return issue_status

    def _get_or_create_issue_student(self, issue_tutor, student_id):
        data = self.get_issue_student(issue_tutor, student_id)
        repo = data["repo"]
        issue_student = data["values"]

        if not issue_student:
            issue_student = repo.create({
                'student_id': student_id,
                'attendance_issue_tutor_id': issue_tutor.id
            })
        return issue_student

    def _get_or_create_issue_tutor(self, tutor_id, date):
        data = self.get_issue_tutor(tutor_id)
        repo = data["repo"]
        issue_tutor = data["values"]

        if not issue_tutor:
            issue_tutor = repo.create({
                'tutor_id': tutor_id.id,
                'issue_date': date
            })
        return issue_tutor

    def _schedule_family_assistance_notification(self, issue_status, eta, rectification):
        # family_notified as well as the job: queue_job deletes a finished job after 30 days (#1053).
        if issue_status.notification_id or issue_status.family_notified or not issue_status.send_to:
            return

        noti = issue_status.with_delay(
            eta = eta,
            description="Family assistance notification %s: ID=%s" % ("" if not rectification else " (rectification)", issue_status.id)
        ).send_notification()

        job = self.sudo().env['queue.job'].search([('uuid', '=', noti.uuid)]) or False
        if job: issue_status.sudo().write({
            'notification_id': job.id
        })

    def _setup_new_line_data(self, student_id, status_id=None, notes=None):
        return  {
            "student_id": student_id,
            # Not env.ref(): it checks that the record exists, one query per student of the class.
            "status_id": status_id or self.env["ir.model.data"]._xmlid_to_res_id("ems.attendance_status_attended", raise_if_not_found=True),
            "notes": notes,
        }

    def _setup_next_session_line_data(self, previous):
        justified = self.env.ref("ems.attendance_status_justified")
        delayed = self.env.ref("ems.attendance_status_delayed")
        delayed_severe = self.env.ref("ems.attendance_status_delayed_severe")
        attended = self.env.ref("ems.attendance_status_attended")
        miss = self.env.ref("ems.attendance_status_miss")
        if previous.status_id == justified:
            return {
                "student_id": previous.student_id,
                "status_id": miss.id,
                "notes": None,
            }
        return {
            "student_id": previous.student_id,
            "status_id": attended.id if previous.status_id in (delayed, delayed_severe) else previous.status_id.id,
            "notes": previous.notes,
        }

    def _auto_checkin_teacher(self, teacher, date, start_time=None):
        """Auto check-in the teacher if they haven't checked in yet today and the roll-call is
        being taken during their own working hours.

        Called from create() (see below) as a side effect of taking attendance, not the
        teacher's own primary action - so any failure here must never block the session that
        triggered it. See _do_auto_checkin() for the actual create() call and its own
        failure-isolation, mirroring hr.attendance._close_stale_attendance_safely()'s pattern
        (issue #422's own auto-checkout fix): a raw, unhandled error here (e.g. the exact
        UniqueViolation that fix resolves, still possible for a colliding stale record from
        before it was deployed) used to abort the whole session creation, blocking the
        roll-call itself over what is only ever a side effect of it."""
        mode = self.env.company.auto_checkin_mode
        if not mode or mode == 'disabled':
            return
        if not teacher or date != self.get_local_today():
            return

        # Naive UTC with no microseconds: exactly the "now" hr.employee's stored
        # last_attendance_id is computed against ('check_in' <= now). A check-in even a
        # fraction of a second later than that is left out of it and, being a stored compute
        # that only depends on 'attendance_ids', never picked up afterwards: the kiosk then
        # believes the teacher is checked out and tries a second check-in instead of the
        # check-out, which hr.attendance's own validity check rejects (found 2026-09-28).
        now = fields.Datetime.now()
        attendance_model = self.env['hr.attendance'].sudo()
        # Only a roll-call taken during the teacher's own working hours checks them in (a
        # teacher with no working schedule has none, so is never checked in automatically).
        if not attendance_model._is_within_working_hours(teacher, now):
            return

        day_start = datetime(date.year, date.month, date.day, 0, 0, 0)
        day_end   = datetime(date.year, date.month, date.day, 23, 59, 59)

        existing = attendance_model.search([
            ('employee_id', '=', teacher.id),
            ('check_in', '>=', day_start),
            ('check_in', '<=', day_end),
        ], limit=1)

        if existing:
            return

        if mode == 'first':
            # First working hour from the teacher's resource calendar
            weekday = str(date.weekday())
            calendar_attendances = teacher.resource_calendar_id.attendance_ids.filtered(
                lambda a: a.dayofweek == weekday
            ).sorted(key=lambda a: a.hour_from)
            if not calendar_attendances:
                return
            check_in = self.datetime_to_odoo(self.time_float_to_utc_datetime(date, calendar_attendances[0].hour_from))

        elif mode == 'start':
            # Start time of the current session
            if not start_time:
                return
            check_in = self.datetime_to_odoo(self.time_float_to_utc_datetime(date, start_time))

        elif mode == 'current':
            check_in = now

        else:
            return

        # Never in the future (e.g. roll-call opened a few minutes before the session starts),
        # for the same last_attendance_id reason as above.
        check_in_naive = min(check_in, now)

        try:
            with self.env.cr.savepoint():
                self.env['hr.attendance'].sudo().create({
                    'employee_id': teacher.id,
                    'check_in': check_in_naive,
                    'in_mode': 'auto_check_in',
                })
        except Exception:
            _logger.exception(
                "EMS auto-checkin: unexpected error auto-checking-in teacher %s while taking "
                "attendance — skipping, the roll-call itself must not be blocked by this.",
                teacher.name,
            )
            try:
                self._notify_auto_checkin_failure(teacher)
            except Exception:
                _logger.exception(
                    "EMS auto-checkin: could not notify about the failure above for "
                    "teacher %s.", teacher.name,
                )

    def _notify_auto_checkin_failure(self, teacher):
        """Same reasoning as hr.attendance._notify_close_failure() (issue #422): a failure here
        must surface somewhere a human will actually see it, since the roll-call itself no
        longer blocks on it and the server log alone is easy to miss."""
        admins = self.env['res.users'].sudo().search([
            ('groups_id', '=', self.env.ref('ems.group_academic_admin').id),
        ])
        for admin in admins:
            teacher.sudo().activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=admin.id,
                summary=_('Automatic check-in failed'),
                # Due today, not the to-do type's 5 days: the daily summary only lists what is due.
                date_deadline=self.env['ems.datetime_utils'].get_local_today(),
                note=_(
                    'Automatic check-in failed for %(employee)s while taking attendance '
                    '(session %(session)s) due to an unexpected error. Please review and '
                    'check them in manually if needed.'
                ) % {'employee': teacher.display_name, 'session': self.display_name},
            )

    def _previous_period(self):
        """The session this one continues: the last one taken today, ending by the time this one
        starts, of the same class. The same class is the same subject and topic, taught by at least
        one of this slot's teachers to at least one of its students, whatever the template: a
        period co-taught by A and B followed by one taught by A alone are two templates (the
        teachers are part of a template's identity), but the same class (issue #908). Removed
        students count (active_test=False), since a removal carries over too."""
        self.ensure_one()
        template = self.attendance_schedule_id.sudo().attendance_template_id
        # The user's own rules on the sessions, but not on their schedule lines too: reading a
        # session is enough to read its line, and that rule goes through every past session.
        Session = self.with_context(active_test=False)
        readable = Session._search([
            ('date', '=', self.date),
            ('end_time', '<=', self.start_time),
            ('id', '!=', self.id),
            ('subject_id', '=', template.subject_id.id),
        ])
        return Session.sudo().search([
            ('id', 'in', readable),
            ('attendance_schedule_id.attendance_template_id.topic', '=', template.topic),
            ('attendance_schedule_id.attendance_template_id.teacher_ids', 'in', template.teacher_ids.ids),
            ('attendance_session_line_ids.student_id', 'in', self.attendance_schedule_id.sudo().student_ids.ids),
        ], order='end_time DESC', limit=1).sudo(self.env.su)

    def _auto_populate_lines(self):
        """Populate session lines when created via ORM (onchange doesn't fire outside form view)."""
        schedule = self.attendance_schedule_id.sudo()
        template = schedule.attendance_template_id
        lines = []

        previous = self._previous_period()

        # The justification expecting each student's absence, if any (issue #795: one can cover many).
        previsions = self.env['ems.attendance_justification'].get_current_justification_by_student(self.start_date, self.end_date)

        # NOTE: 'schedule.student_ids' (moved here from the template 2026-08-11 - see
        # plans/calendar_driven_attendance_templates.md, point 1), not 'template.student_ids'
        # (removed) - the roster is this specific weekly slot's own, not shared across every
        # slot of the template.
        roster = schedule.student_ids
        # Issue #644: students not expected at this class (an expected withdrawal...) start off the
        # roll-call, with the reason, as if the teacher had removed them.
        not_expected = self.env['res.partner']._ems_not_expected_reasons(roster, template.subject_id, self.start_date)
        if previous:
            # active_test=False: a student removed from the previous period's roll-call (e.g. not
            # sitting an exam spanning both periods) stays removed, and restorable, in this one.
            # Only for this slot's own roster, though: the previous period of the same class
            # can have different students (issue #534: a custom schedule attending only one of two
            # consecutive hours), and a student only in this slot starts fresh below.
            carried_lines = previous.with_context(active_test=False).attendance_session_line_ids.filtered(
                lambda prev: prev.student_id in roster)
            for prev in carried_lines:
                prevision = previsions.get(prev.student_id.id)
                if prevision:
                    line = prevision.perform_justification(self._setup_new_line_data(prev.student_id), True)
                else:
                    line = self._setup_next_session_line_data(prev)
                # A removal by hand carries over; one the system made for a reason only while
                # the reason still applies (not_expected below decides).
                line["active"] = prev.active or bool(prev.not_expected_reason)
                line.update(not_expected.get(prev.student_id.id, {}))
                lines.append(line)
            roster -= carried_lines.student_id
        for student in roster:
            prevision = previsions.get(student.id)
            if prevision:
                line = prevision.perform_justification(self._setup_new_line_data(student), True)
            else:
                line = self._setup_new_line_data(student)
            line.update(not_expected.get(student.id, {}))
            lines.append(line)

        if lines:
            def _to_id(v):
                return v.id if hasattr(v, '_name') else v
            # sudo(): no teacher may create a line on its own (it would never be notified), only
            # along with a session they are allowed to create (issue #940).
            self.env['ems.attendance_session_line'].sudo().create([
                {k: _to_id(v) for k, v in line.items()} | {'attendance_session_id': self.id}
                for line in lines
            ])

    @api.model_create_multi
    def create(self, vals_list):
        try:
            records = super().create(vals_list)
        except IntegrityError as e:
            raise e if "attendance_session_is_duped" not in str(e) else ValidationError(self._duplicate_session_message())

        # NOTE: Optional, but computed here for optimization
        notification_status_eta = self._get_notification_status_eta()

        if not self.env['ems.attendance_session_line']._ems_unlimited_roll_call():
            records._ems_check_roll_call_offered()

        for record in records:
            if not record.attendance_session_line_ids:
                record._auto_populate_lines()

            # Only whoever is actually taking the roll-call gets checked in: an admin starting a
            # colleague's session on their behalf must not check that colleague in.
            if record.session_teacher_id.user_id == self.env.user:
                record._auto_checkin_teacher(record.session_teacher_id, record.date, record.start_time)

            # NOTE: Collecting all status data first allow some optimizations. The lines off the
            # roll-call too: a minor off it for a student walkout their family has not ratified is
            # told (issue #844, status_is_notificable).
            issue_status_by_tutor = dict()
            session_lines = record.with_context(active_test=False).attendance_session_line_ids
            session_lines = session_lines.with_context(
                ems_unratified_walkout_line_ids=session_lines._ems_unratified_walkout_lines().ids)
            for attendance_session_line in session_lines:
                record.collect_issue_status_data(attendance_session_line, issue_status_by_tutor)

            record.create_notification_entries(issue_status_by_tutor, notification_status_eta=notification_status_eta)
        return records

    # Teachers delete their own sessions from the roll-call screen only: the History also opens
    # colleagues' sessions to some roles, where Delete could only fail (issue #940). Done here
    # because Odoo accepts no groups on an inherited view, nor an expression on the form's root.
    @api.model
    def _get_view_cache_key(self, view_id=None, view_type='form', **options):
        key = super()._get_view_cache_key(view_id, view_type, **options)
        return key + (self.env['ems.attendance_session_line']._ems_unlimited_roll_call(),)

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'form' and not self.env['ems.attendance_session_line']._ems_unlimited_roll_call():
            arch.set('delete', '0')
        return arch, view

    def copy(self, default=None):
        raise UserError(_("Attendance sessions cannot be duplicated."))

    def _ems_check_roll_call_offered(self):
        """A new session must be one the roll-call screen offers its user, whoever calls (issue
        #940): in their own name and not in the future. Whose class it is, and on which day, is
        _check_may_take_class()'s."""
        today = self.get_local_today()
        lessons = {date: self.env['ems.absence_cover']._get_day_lessons(date) for date in set(self.mapped('date'))}
        for session in self:
            if lessons[session.date]['hours'].get(session.attendance_schedule_id.id) is False:
                raise ValidationError(_(
                    "This class is not held that day: an internal arrangement of the guard duty board put another one "
                    "in its place. Reload the roll-call."))
            if session.date > today:
                raise ValidationError(_("A roll-call can't be taken for a future date."))
            if session.session_teacher_id.user_id != self.env.user:
                raise AccessError(self._roll_call_not_offered_message())

    def _roll_call_not_offered_message(self):
        return _("You can only take your own roll-calls, today's ones on guard duty and those of the classes you cover.")

    def _ems_open_to_guard(self):
        """Whether this colleague's class is open to the user: today's (guard duty), or one they
        were sent to cover (issue #856)."""
        self.ensure_one()
        if self.date == self.get_local_today():
            return True
        employee = self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
        domain = employee and self._covered_class_domain(
            self.date, employee, self.env['ems.absence_cover']._get_day_lessons(self.date))
        return bool(domain) and bool(self.sudo().search_count([('id', '=', self.id)] + domain['session']))

    def unlink(self):
        # NOTE: removing the session removes also the statuses (database cascade, so their queued
        # notification jobs are not cancelled: ems.attendance_issue_status.send_notification() ends
        # quietly when its status is gone, issue #816)
        # TODO: should be blocked if the notifications have been sent? I guess so, but the admins should be ablte to delete those
        #  after confirming a popup.
        date = self.date
        res = super().unlink()

        for issue_tutor in self.env['ems.attendance_issue_tutor'].sudo().search([('issue_date', '=', date)]):
            issue_tutor.remove_if_empty()

        return res

    def create_notification_entries(self, issue_status_by_tutor, notification_status_eta=None, rectification=False, issue_kind='attendance'):
        if notification_status_eta is None: notification_status_eta = self._get_notification_status_eta()

        # NOTE: Status data is grouped by tutor and only got the ones which should be notified.
        # noti internal structure: attendance_issue_tutor (1) --> (N) attendance_issue_student (1) --> (N) attendance_issue_status
        # sudo(), as _get_or_create_*() returns them: the teacher taking the roll-call is usually
        # not the student's tutor, whose issues the record rules keep to the tutor's chain.
        issue_tutors = self.env['ems.attendance_issue_tutor'].sudo()
        issue_statuses = self.env['ems.attendance_issue_status'].sudo()
        for tutor_id in issue_status_by_tutor:
            for issue_status_data in issue_status_by_tutor[tutor_id]:
                issue_tutor = self._get_or_create_issue_tutor(tutor_id, self.date)
                issue_student = self._get_or_create_issue_student(issue_tutor, issue_status_data["student_id"])
                issue_statuses |= self._get_or_create_issue_status(issue_student, issue_status_data["attendance_session_line_id"], issue_status_data["send_to"], rectification, issue_kind)
                issue_tutors |= issue_tutor

        # The tutors: one pending report each, at the moment they chose (_schedule_tutor_report).
        issue_tutors._schedule_tutor_report()
        # Absences restored in bulk (a reverted expected withdrawal, issue #644) only reach
        # the tutor: a burst of past-dated emails would only confuse the family.
        if self.env.context.get('ems_skip_family_notification'):
            return
        # The student and family: after a timeout (default 15 minutes). Only the issues of these
        # lines: the rest of the tutor's day is not this call's business (issue #1053).
        for issue_status in issue_statuses:
            self._schedule_family_assistance_notification(issue_status, notification_status_eta, rectification)

    def collect_issue_status_data(self, attendance_session_line_id, status_by_tutor, rectification=False):
        if rectification or attendance_session_line_id.status_is_notificable():
            self._append_issue_status_data(attendance_session_line_id, status_by_tutor)

    def _append_issue_status_data(self, attendance_session_line_id, status_by_tutor):
        """One line's issue, filed under the tutor who gets it, with who is told by email. Shared by
        the attendance issues and the phone ones (issue #463), which differ only in when they apply."""
        separator = "; "
        student_id = attendance_session_line_id.student_id

        # The teacher acting as the tutor now (a substitute, issue #748) gets the issues.
        tutor = student_id.tutor_id._ems_acting_teacher()
        if tutor not in status_by_tutor:
            status_by_tutor[tutor] = []

        send_to = [student_id.student_email] if student_id.student_email else []
        if student_id.auth_share or not student_id.is_adult:
            for relation in student_id.relation_all_ids:
                if relation.other_partner_id.contact_type == 'family' and relation.other_partner_id.email:
                    send_to.append(relation.other_partner_id.email)

        # NOTE: The 'send_to' field will be empty if adult or family shared not authorized.
        #  All entries must be notified to the tutor, always. This trick simplifies a bit the logic.
        status_by_tutor[tutor].append({
            'attendance_session_line_id': attendance_session_line_id.id,
            'student_id': student_id.id,
            'send_to': separator.join(send_to)
        })

    def get_issue_tutor(self, tutor_id):
        repo = self.sudo().env['ems.attendance_issue_tutor']
        issue_tutor = repo.search([('issue_date', '=', self.date), ('tutor_id', '=', tutor_id.id)]) or False
        return {"repo": repo, "values": issue_tutor}

    def get_issue_student(self, issue_tutor, student_id):
        repo = self.sudo().env['ems.attendance_issue_student']
        issue_student = repo.search([('attendance_issue_tutor_id', '=', issue_tutor.id), ('student_id', '=', student_id)]) or False
        return {"repo": repo, "values": issue_student}

    def get_issue_status(self, attendance_session_line, issue_kind='attendance'):
        # NOTE: On rectification, multiple issue_status can be attanched to the same attendance_session_line, but we always
        #  whant the most recent. Of its own kind: a line can have an attendance issue and a phone one (issue #463).
        repo = self.sudo().env['ems.attendance_issue_status']
        issue_status = repo.search([('attendance_session_line_id', '=', attendance_session_line), ('issue_kind', '=', issue_kind)], order='id desc', limit=1) or False
        return {"repo": repo, "values": issue_status}

    # ── Guard mode (pass-list OWL component) ─────────────────────────────────

    @api.model
    def get_guard_sessions(self, date):
        # Guard teachers need to see all sessions for the day regardless of ownership,
        # except their own (already shown in normal mode).
        # sudo() is required here — see security/rules/attendance.xml and the same
        # pattern used in _get_allowed_attendance_schedule_ids().
        if not (self.env.user.has_group('ems.group_teacher') or
                self.env.user.has_group('ems.group_academic_admin')):
            raise AccessError(_("Guard mode requires teacher access."))
        own_emp = self.env['hr.employee'].search([['user_id', '=', self.env.uid]], limit=1)
        domain = [['date', '=', date]]
        if own_emp:
            domain += ['!', '|',
                ['template_teacher_ids', 'in', own_emp.id],
                ['session_teacher_id', '=', own_emp.id]]
        return self.sudo().search_read(
            domain,
            fields=['id', 'time_range', 'class_label', 'moved_from', 'subject_id', 'study_ids',
                    'attendance_schedule_id', 'start_time', 'end_time',
                    'attendance_session_line_ids'],
            order='start_time asc',
        )

    @api.model
    def get_guard_planned(self, date):
        # Guard mode: return planned schedules (no session yet today) for other teachers.
        # Own schedules are already shown in normal mode, so exclude them here.
        # sudo() required — see get_guard_sessions().
        if not (self.env.user.has_group('ems.group_teacher') or
                self.env.user.has_group('ems.group_academic_admin')):
            raise AccessError(_("Guard mode requires teacher access."))
        own_emp = self.env['hr.employee'].search([['user_id', '=', self.env.uid]], limit=1)
        domain = []
        if own_emp:
            domain.append(['attendance_template_id.teacher_ids', 'not in', own_emp.id])
        return self._read_planned(date, domain, self.env['ems.absence_cover']._get_day_lessons(date))

    @api.model
    def get_normal_sessions_and_planned(self, date):
        is_admin = self.env.user.has_group('ems.group_academic_admin')
        own_emp  = self.env['hr.employee'].search([['user_id', '=', self.env.uid]], limit=1)
        is_teacher_emp = own_emp.employee_type == 'teacher'
        lessons = self.env['ems.absence_cover']._get_day_lessons(date)
        session_fields = ['id', 'time_range', 'class_label', 'moved_from', 'subject_id', 'study_ids', 'attendance_schedule_id',
                          'attendance_session_line_ids', 'start_time', 'end_time']

        session_domain = [['date', '=', date]]
        if is_teacher_emp:
            # A teaching employee (admin or not) only ever sees their own sessions here.
            session_domain += ['|',
                ['template_teacher_ids', 'in', own_emp.id],
                ['session_teacher_id',  '=', own_emp.id]]
            # A class an arrangement took to an hour they could not follow (issue #678): on guard, not in it.
            left = [schedule_id for schedule_id, stayed in lessons['stayed'].items() if own_emp.id in stayed]
            if left:
                session_domain += ['|', ('attendance_schedule_id', 'not in', left), ('session_teacher_id', '=', own_emp.id)]
        elif not is_admin:
            # Neither a teacher nor an admin (e.g. secretary/PAS): nothing of their own to show -
            # without this, they'd see every teacher's current session, unfiltered.
            session_domain += [('id', '=', False)]
        # else: admin with no teaching employee - stays unfiltered, sees everything.
        sessions = self.search_read(session_domain, fields=session_fields, order='start_time asc')

        sched_domain = []
        if is_teacher_emp:
            sched_domain.append(['attendance_template_id.teacher_ids', 'in', own_emp.id])
            if left:
                sched_domain.append(('id', 'not in', left))
        elif not is_admin:
            sched_domain.append(('id', '=', False))
        planned = self._read_planned(date, sched_domain, lessons)
        for entry in sessions + planned:
            entry['is_cover'] = False

        # Issue #856: the classes a guard teacher was sent to are theirs to roll-call, no need to
        # switch to the guard mode. Read like the guard mode does (sudo, other teachers' sessions).
        # Same access as the guard mode: the Teacher group (or an administrator).
        if is_teacher_emp and (self.env.user.has_group('ems.group_teacher') or is_admin):
            cover_domain = self._covered_class_domain(date, own_emp, lessons)
            if cover_domain:
                covered = {entry['id']: entry for entry in self.sudo().search_read(
                    [['date', '=', date]] + cover_domain['session'], fields=session_fields, order='start_time asc')}
                # Already listed as theirs once they started it: still a colleague's class.
                for entry in sessions:
                    entry['is_cover'] = entry['id'] in covered
                listed = {entry['id'] for entry in sessions}
                sessions += [dict(entry, is_cover=True) for entry in covered.values() if entry['id'] not in listed]
                planned += [dict(entry, is_cover=True) for entry in self._read_planned(
                    date, cover_domain['schedule'], lessons)]
        return {'sessions': sessions, 'planned': planned}

    @api.model
    def _covered_class_domain(self, date, employee, lessons):
        """The session and schedule domains of the classes `employee` was sent to on `date` (the
        guard teacher, or the support, of an ems.absence_cover still assigned): the group's lessons
        held during the cover's hours, `lessons` being those an arrangement moved that day
        (ems.absence_cover._get_day_lessons). False when they were sent nowhere."""
        covers = self.env['ems.absence_cover'].sudo().search([
            ('date', '=', date), ('guard_employee_id', '=', employee.id), ('state', '=', 'assigned'),
            ('cover_type', 'in', ('guard', 'support')), ('group_id', '!=', False)])
        if not covers:
            return False

        def domain(prefix):
            """The classes of the covers' groups at their hours, from a session or (no prefix) a line:
            both have their own 'start_time'/'end_time'."""
            return expression.OR([[
                (f'{prefix}attendance_template_id.group_ids', 'in', cover.group_id.ids),
                ('start_time', '<', cover.hour_to), ('end_time', '>', cover.hour_from)] for cover in covers])

        moved = self.env['ems.attendance_schedule'].sudo().browse(lessons['hours'])
        here = moved.filtered(lambda line: lessons['hours'][line.id] and any(
            cover.group_id in line.attendance_template_id.group_ids
            and overlaps(*lessons['hours'][line.id], cover.hour_from, cover.hour_to) for cover in covers))
        # Their own lessons are theirs whatever a cover says.
        return {
            'schedule': [('attendance_template_id.teacher_ids', 'not in', employee.ids)] + expression.OR([
                [('id', 'in', here.ids)], [('id', 'not in', moved.ids)] + domain('')]),
            'session': [('attendance_schedule_id.attendance_template_id.teacher_ids', 'not in', employee.ids)]
                       + domain('attendance_schedule_id.'),
        }

    @api.model
    def _read_planned(self, date, domain, lessons):
        """The schedule lines of 'date' matching 'domain' whose class has no session that day yet,
        for the pass-list selector. Checked by class ('_is_slot_taken'), not by line: a line replaced
        after a room change (archived, with a copy carrying the same template and hours) would
        otherwise offer the copy on the days already taken with the original (issue #699).
        'display_name' labels them like the sessions, with the weekday translated. A class an
        internal arrangement moved that day ('lessons', ems.absence_cover._get_day_lessons) comes at
        its new time, with the usual one in 'moved_from', and one it replaced doesn't (issue #661).
        sudo(): 'domain' alone decides what the user is offered (their own classes, everyone's for an
        administrator, the guard's), all of which they may read; the record rules would only add a
        pass through every past session, on every load."""
        weekday = str(datetime.strptime(date, '%Y-%m-%d').weekday())
        Schedule = self.env['ems.attendance_schedule'].sudo()
        replaced = [schedule_id for schedule_id, held in lessons['hours'].items() if not held]
        schedules = Schedule.search(
            [['weekday', '=', weekday], ['start_date', '<=', date], ['end_date', '>=', date], ['id', 'not in', replaced]] + domain,
            order='start_time asc',
        )
        taken = self._taken_time_slots(date)
        schedules = schedules.filtered(lambda schedule: not self._is_slot_taken(taken, schedule))
        planned = schedules.read(['id', 'display_name', 'time_range', 'attendance_template_id', 'start_time', 'end_time'])
        for schedule, entry in zip(schedules, planned):
            held = lessons['hours'].get(schedule.id)
            entry['moved_from'] = bool(held) and entry['time_range']
            if held:
                time_range = self._time_range_label(*held)
                entry.update(start_time=held[0], end_time=held[1], time_range=time_range,
                             display_name=schedule._ems_label(schedule._weekday_label(weekday), time_range))
        return sorted(planned, key=lambda entry: entry['start_time'])

    @api.model
    def create_scheduled_session(self, date, schedule_id):
        # The date comes from the web client: never trust it to be today or earlier, a computer
        # with a wrong clock could send any day.
        if fields.Date.to_date(date) > self.get_local_today():
            raise ValidationError(_("A roll-call can't be taken for a future date."))
        vals = {'date': date, 'attendance_schedule_id': schedule_id, 'mode': 'scheduled'}
        if not self._default_teacher_id():
            # Someone without a teaching employee (e.g. an admin, who sees every slot) takes the
            # roll-call on behalf of the slot's own teacher.
            # (teacher_ids is required on the template, so there's always one.)
            schedule = self.env['ems.attendance_schedule'].browse(schedule_id)
            vals['session_teacher_id'] = schedule.attendance_template_id.teacher_ids[:1].id
        record = self.create(vals)
        return {'id': record.id, 'is_continuation': bool(record._previous_period())}

    @api.model
    def write_guard_session_line(self, line_id, values):
        """The roll-call screen's write on a class the user does not teach (guard duty, or a class
        they were sent to): only what that screen changes (issues #884, #940)."""
        Line = self.env['ems.attendance_session_line']
        line = Line._roll_call_line(line_id, guard=True)
        if not Line._ems_unlimited_roll_call():
            line._ems_check_roll_call_write(values)
        line.write(values)
        return True

# NOTE: moved here because the status is strongly related to the session, it has no own list or form (as happens with the
#  attendance issues).
class EmsAttendanceSessionLine(models.Model):
    _name = "ems.attendance_session_line"
    _description = "Attendance status line: information about a status per student within an attendance session."

    # Archived = removed from this roll-call (issue #537): neither attended nor missed, so it's
    # left out of reports and notifications, but can be restored from the roll-call widget.
    active = fields.Boolean(default=True)
    # Issue #644: why the system took the student off the roll-call (empty when the teacher did,
    # or when they are on it), so undoing the reason only restores what it removed.
    not_expected_reason = fields.Selection(string="Not required to attend because", copy=False, selection=[
        ('withdrawal', 'Expected withdrawal'),
    ])
    status_id = fields.Many2one(
        string="Status", comodel_name="ems.attendance_status", required=True,
        default=lambda self: self.env.ref("ems.attendance_status_attended", raise_if_not_found=False),
    )
    status_color = fields.Char(string="Status color", related="status_id.color")
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]")
    image_1920 = fields.Binary(string="Image", related='student_id.image_1920')
    attendance_session_id = fields.Many2one(string="Session", comodel_name="ems.attendance_session_header", ondelete="cascade")
    attendance_justification_id = fields.Many2one(string="Justification", comodel_name="ems.attendance_justification")
    attendance_prevision_id = fields.Many2one(string="Prevision", comodel_name="ems.attendance_justification")
    # Issue #811: a justified absence the student ended up attending anyway. The line keeps its
    # justification (and its notes), so undoing it is just putting the justified status back.
    came_despite_justification = fields.Boolean(string="Came despite the justification", copy=False)

    # The teacher_ids/session_teacher_id are used just for permission filtering pruposes.
    template_teacher_ids = fields.Many2many(string="Template's teachers", related="attendance_session_id.template_teacher_ids", store=False)
    session_teacher_id = fields.Many2one(string="Session's teacher", related="attendance_session_id.session_teacher_id", store=False)

    # Stored so the 'Attendance analysis' pivot/graph view can group by them efficiently.
    date = fields.Date(string="Date", related="attendance_session_id.date", store=True)
    level_id = fields.Many2one(string="Level", comodel_name="ems.level", related="attendance_session_id.level_id", store=True)
    # NOTE: Many2many since 2026-08-05 (was Many2one) - follows attendance_session_header.
    # study_ids's own cardinality change. Explicit relation/column names: genuinely new relation
    # (the old field was a plain Many2one, no prior M2M table to preserve).
    study_ids = fields.Many2many(
        string="Studies", comodel_name="ems.study", related="attendance_session_id.study_ids", store=True,
        relation="ems_attendance_session_line_ems_study_rel",
        column1="ems_attendance_session_line_id", column2="ems_study_id",
    )
    group_ids = fields.Many2many(
        string="Groups", comodel_name="ems.group", related="attendance_session_id.group_ids", store=True,
        relation="ems_attendance_session_line_group_rel", column1="attendance_session_line_id", column2="group_id",
    )
    # The student's own group when the roll-call was taken, which is what the reports filter and
    # group by. Not 'group_ids' (the session's groups): a session shared by several groups would
    # put each of its students under every one of them. Only depends on student_id on purpose: a
    # later group change moves the following roll-calls, never the earlier ones.
    student_group_id = fields.Many2one(
        string="Group", comodel_name="ems.group", compute="_compute_student_group_id", store=True, index=True,
    )
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", related="attendance_session_id.subject_id", store=True)
    topic = fields.Char(string="Topic", related="attendance_session_id.topic", store=True)
    # What the reports group by and list (issue #633): the subject and, when the schedule splits it
    # into topics taught apart (a CFGB module's Physical Education, its English...), the topic, each
    # one a subject of its own there.
    subject_label = fields.Char(string="Subject (topic)", compute="_compute_subject_label", store=True)
    # Current course = active session (the course transition archives them). Stored on the line so
    # filtering on it never goes through the header's record rules, which only let a teacher read
    # their own sessions: a tutor must still see the other teachers' sessions of their tutees.
    session_active = fields.Boolean(string="Active session", related="attendance_session_id.active", store=True)

    # 0/100 rather than a boolean so the 'Attendance reports' graph's default measure (avg,
    # grouped by subject) resolves directly to a percentage of absence.
    absence_rate = fields.Float(string="Absence rate", compute="_compute_absence_rate", store=True, aggregator="avg")
    # What the History form shows instead of the status of a student removed from the roll-call
    # (issue #713): their status is kept for a restore, but counts neither as attended nor absent.
    roll_call_label = fields.Char(string="Roll-call", compute="_compute_roll_call_label")

    notes = fields.Text("Notes")
    strike_ids = fields.One2many(string="Strikes", comodel_name="ems.strike", inverse_name="attendance_session_line_id")
    # store=True so it can be used as a pivot/graph measure (the 'Attendance reports' screen).
    strike_count = fields.Integer(string="Strike count", compute="_compute_strike_count", store=True)

    # Issue #463: what the roll-call's phone button draws (ems.student_phone_check). 'not_applicable':
    # the student's level does not store phones (no button); 'authorized': their family declared they
    # bring none (disabled button); else the day's mark, or 'pending' while nobody made one.
    phone_state = fields.Selection(string="Phone", compute="_compute_phone_state", selection=[
        ('not_applicable', 'Not applicable'),
        ('authorized', 'Does not bring a phone'),
        ('pending', 'Pending'),
        ('stored', 'Stored'),
        ('not_stored', 'Not stored'),
    ])

    # Who marked the phone and when, for the button's tooltip.
    phone_note = fields.Char(string="Phone mark", compute="_compute_phone_state")

    @api.depends('student_id', 'date', 'student_group_id')
    def _compute_phone_state(self):
        """One search of the marks for every line of the recordset (never one per line), as the
        roll-call screen reads a whole session's lines at once. sudo(): a teacher reads the state
        of their own lines whatever the ACL of the marks."""
        lines = self.sudo()
        levels = self.env.company.phone_storage_level_ids
        marks = {}
        if levels and lines.student_id:
            marks = {(check.student_id.id, check.date): check for check in self.env['ems.student_phone_check'].sudo().search([
                ('student_id', 'in', lines.student_id.ids), ('date', 'in', lines.mapped('date'))])}
        utils = self.env['ems.datetime_utils']
        for line, sudo_line in zip(self, lines):
            line.phone_note = False
            if sudo_line.student_group_id.level_id not in levels:
                line.phone_state = 'not_applicable'
            elif sudo_line.student_id.auth_phone:
                line.phone_state = 'authorized'
            else:
                check = marks.get((sudo_line.student_id.id, sudo_line.date))
                line.phone_state = check.state if check else 'pending'
                if check:
                    marked_at = utils.utc_datetime_to_local(check.marked_at.replace(tzinfo=timezone.utc))
                    line.phone_note = _("Marked by %(teacher)s at %(time)s", teacher=check.teacher_id.name or "-", time=marked_at.strftime("%H:%M"))

    def status_is_notificable(self):
        # TODO: we want to notify also a justified miss? Maybe to prevent falsification (inform about a preveision? But if legit, will be also notified...)
        # A removed line is never notified: archiving one behaves like marking it non-notifiable
        # (pending notification cancelled, already-sent one rectified), restoring it like the reverse.
        return bool(self.active and self.status_id.notifiable)

    @api.constrains("status_id")
    def _check_manual_justified(self):
        # A justified line always comes with its justification (or prevision), which
        # perform_justification() links in the same write; without one, the status was picked by
        # hand, which the company may not allow (issue #587). Lines from before keep their status.
        for line in self:
            if (not line.status_id.roll_call_selectable
                    and not (line.attendance_justification_id or line.attendance_prevision_id)):
                raise ValidationError(_("Only the student's tutor can justify an absence, by registering a justification."))

    # --- a justified student comes to class after all (issue #811) --------------------------------
    # Not a mail.thread on the line nor a new status: the line has no chatter, and a status of its
    # own would lose the original one (and its category/notifiable flags) that going back must restore.

    @api.model
    def get_justified_override_statuses(self):
        """What the roll-call offers on a justified line (issue #811): the ids of the justified
        status and of every status it can be switched to. The ordinary absence stays locked."""
        statuses = {xmlid: self.env.ref(f'ems.attendance_status_{xmlid}').id
                    for xmlid in ('justified', *JUSTIFIED_OVERRIDE_TARGETS)}
        return {'justified': statuses['justified'], 'allowed': list(statuses.values())}

    @api.model
    def change_justified_status(self, line_id, status_id, guard=False):
        """The student of a justified line came to class (or not after all): switches the line
        between justified, attended, minor delay and severe delay, keeping its justification
        and notes, and tells the student's tutor in their daily summary. Going back to
        justified is the undo."""
        line = self._roll_call_line(line_id, guard)
        justified = self.env.ref('ems.attendance_status_justified')
        status = self.env['ems.attendance_status'].browse(status_id)
        if not (line.attendance_justification_id or line.attendance_prevision_id) \
                or not (line.came_despite_justification or line.status_id == justified):
            raise UserError(_("Only a justified absence can be changed to attendance."))
        if status.id not in self.get_justified_override_statuses()['allowed']:
            raise UserError(_("A justified absence can only be changed to an attendance, a delay or a severe delay."))
        if status == line.status_id:
            return True
        line.write({'status_id': status.id, 'came_despite_justification': status != justified})
        if status == justified:
            line._queue_tutor_notice(lambda tutor_line: tutor_line.env._(
                "The attendance of %(student)s on %(date)s (%(session)s) has been undone: the absence is justified again.",
                student=tutor_line.student_id.name, date=tutor_line.attendance_session_id.date,
                session=tutor_line.attendance_session_id.display_name))
        else:
            line._queue_tutor_notice(lambda tutor_line: tutor_line.env._(
                "%(student)s, whose absence was justified, came to class (%(status)s) on %(date)s (%(session)s).",
                student=tutor_line.student_id.name, status=status.with_context(lang=tutor_line.env.lang).name,
                date=tutor_line.attendance_session_id.date, session=tutor_line.attendance_session_id.display_name))
        return True

    @api.model
    def _roll_call_line(self, line_id, guard):
        """The line (sudo), if the user may change it from the roll-call screen: an administrator,
        whoever the line's own record rules let write it (the session's teacher, the student's tutor
        and the chiefs above them, issue #483), or, with `guard`, any teacher on a class open to
        guard duty (issues #884, #940)."""
        line = self.browse(line_id).exists()
        user = self.env.user
        if not line:
            raise UserError(_("The line does not exist any more."))
        if self._ems_unlimited_roll_call():
            return line.sudo()
        if not guard or line.has_access('write'):
            line.check_access('write')
            return line.sudo()
        if not user.has_group('ems.group_teacher'):
            raise AccessError(_("Guard mode requires teacher access."))
        if not line.sudo().attendance_session_id._ems_open_to_guard():
            raise AccessError(self.env['ems.attendance_session_header']._roll_call_not_offered_message())
        return line.sudo()

    def _queue_tutor_notice(self, compose):
        """Tells the student's tutor, in their next daily summary (never an email on the spot).
        `compose(line)` writes the sentence in the tutor's language (the line comes with their lang)."""
        self.ensure_one()
        student = self.sudo().student_id
        tutor_user = student.tutor_id._ems_acting_teacher().user_id
        if tutor_user:
            self.env['ems.info_notice']._ems_queue(
                tutor_user, student, lambda user: Markup("<p>{}</p>").format(
                    compose(self.sudo().with_context(lang=user.lang or self.env.lang))))

    def _justification_vals(self):
        """This line's own vals, shaped for ems.attendance_justification.perform_justification() -
        includes 'id' so a subsequent write() targets this exact record."""
        self.ensure_one()
        vals = self.copy_data()[0]
        vals['id'] = self.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)

        for line in records:
            if line.attendance_prevision_id.id != False:
                # sudo() is required: this back-link is what registers the session's
                # teachers on the justification (session_teacher_ids), which is in turn
                # what rule_attendance_justification_teacher_own_read reads to grant them
                # access. Without it a teacher who is neither the student's tutor nor the
                # justification's author cannot write the very link that would let them
                # read it, and starting the session fails outright (issue #432).
                line.attendance_prevision_id.sudo().attendance_session_line_ids = [(4, line.id)]

        return records

    @api.model
    def _ems_unlimited_roll_call(self):
        """Whether the roll-call screen's limits don't apply: system code and administrators."""
        return self.env['ems.base'].get_user_is_top_admin()

    def _ems_check_roll_call_write(self, vals):
        """What the roll-call screen allows on a line: its status, its notes and removing or
        restoring the student; status and notes are locked once justified or removed."""
        if set(vals) - ROLL_CALL_FIELDS:
            raise AccessError(_("Only the status and the notes of a roll-call can be changed, or a student removed from it."))
        if set(vals) - {'active'} and any(
                # Restoring and setting the status at once is fine: both are allowed.
                not vals.get('active', line.active) or line.attendance_justification_id or line.attendance_prevision_id
                for line in self):
            raise AccessError(_("The status and notes of a justified or removed student are locked."))

    def _ems_write_checked(self, vals):
        """For the writes of other fields EMS makes on behalf of a user (justifications): the
        user's own right on the line (ACL and record rules) first, then the write as system."""
        self.check_access('write')
        return self.sudo().write(vals)

    def write(self, vals):
        if not self._ems_unlimited_roll_call():
            # On top of the ACL and record rules, which super().write() checks: a tutor
            # reaches colleagues' lines only through justifications (their record rule), never by
            # editing them. The substitutes are only worked out when the cheaper checks fail.
            user = self.env.user
            for session in self.sudo().attendance_session_id:
                if not (user == session.session_teacher_id.user_id or user == session.create_uid
                        or user in session.template_teacher_ids.acting_user_ids):
                    raise AccessError(_("Only the teachers of a session can change its roll-call."))
            self._ems_check_roll_call_write(vals)
        if vals.get("active") is False and self.filtered("strike_ids"):
            raise UserError(_("A student with strikes in this session can't be removed from the roll-call."))
        if vals.get("active") is True and "not_expected_reason" not in vals:
            # The teacher puts the student back (they came after all): the reason no longer applies
            # to this line, and undoing it later must not touch it.
            vals = dict(vals, not_expected_reason=False)
        if vals.get("active") is False and "not_expected_reason" not in vals:
            # Removed by hand (issue #844): a reason that still applies (put back by mistake) comes
            # back with it, and so does what it means (e.g. the family's notice of a walkout).
            vals = {**vals, **self._ems_current_not_expected_vals()}
        super().write(vals)
        self._update_notification()

    def _ems_current_not_expected_vals(self):
        """The values the system would leave this student off this session with now (its reason),
        or no reason. One line at a time, like _update_notification."""
        self.ensure_one()
        session = self.attendance_session_id
        reasons = self.env['res.partner']._ems_not_expected_reasons(
            self.student_id, session.attendance_schedule_id.attendance_template_id.subject_id, session.start_date)
        vals = dict(reasons.get(self.student_id.id) or {'not_expected_reason': False})
        vals.pop('active', None)
        return vals

    def report_eval(self, field):
        # NOTE: this is used within the 'details_table' template in order to render custom fields.
        return eval(field)

    def _update_notification(self):
        session = self.attendance_session_id

        # NOTE: Original data must be compared with the current one in order to update properly.
        previous_issue_status = False
        issue_tutor = (session.get_issue_tutor(self.student_id.tutor_id))["values"]
        if issue_tutor:
            issue_student = session.get_issue_student(issue_tutor, self.student_id.id)
            if issue_student:
                previous_issue_status = (session.get_issue_status(self.id))["values"]

        # NOTE: Possible scenarios when updating an attendance status:
                #       1. From issue to non-issue:
                #           1.1. If not notified yet, just remove.
                #           1.2. If notified, a rectification should be send to the family.
                #       2. From issue to issue:
                #           2.1. If not notified yet, update the notification data.
                #           2.2. If notified, a rectification should be send to the family.
                #       3. From non-issue to issue:
                #           3.1. Add the notification with the regular timeout.
                #       4. From non-issue to non-issue:
                #           4.1. Do nothing.
        create = 0
        if previous_issue_status:
            if not previous_issue_status.pending:
                # 1.2 & 2.2. If notified, a rectification should be send to the family.
                create = 1
            else:
                if not self.status_is_notificable():
                    # 1.1. If not notified yet, just remove.
                    # NOTE: also removes the notification. Except a rectification still pending
                    # (issue #811): the family was told about the absence, so the correction must
                    # still reach them, whatever the line moved to afterwards (justified, then attended).
                    if not previous_issue_status.rectification:
                        issue_tutor = previous_issue_status.attendance_issue_student_id.attendance_issue_tutor_id
                        previous_issue_status.unlink()
                        issue_tutor.remove_if_empty()
                else:
                    # 2.1. If not notified yet, update the notification data.
                    previous_issue_status.write({
                        "attendance_status_id": self.status_id.id,
                        "notes": self.notes
                    })
        elif self.status_is_notificable():
            # 3.1. Add the notification with the regular timeout.
            # TODO: do not notify to the families after certain timeout (eg: is from a few days ago).
            create = 2

        if create != 0:
            status_by_tutor = dict()
            session.collect_issue_status_data(self, status_by_tutor, create == 1)
            session.create_notification_entries(status_by_tutor, rectification=(create == 1))

    @api.depends('attendance_session_id', 'student_id')
    def _compute_display_name(self):
        for line in self:
            # sudo(): only the session's label - a tutor lists the lines of sessions taught by other
            # teachers (a justification's affected sessions), whose headers the teacher record rules
            # hide (issue #469).
            line.display_name = f"{line.attendance_session_id.sudo().display_name} | {line.student_id.display_name}"

    @api.depends('subject_id.acronym', 'subject_id.name', 'topic')
    def _compute_subject_label(self):
        for line in self:
            line.subject_label = line.subject_id._label_with_topic(line.topic) if line.subject_id else False

    @api.depends('strike_ids')
    def _compute_strike_count(self):
        for line in self:
            line.strike_count = len(line.strike_ids)

    @api.depends('student_id')
    def _compute_student_group_id(self):
        for line in self:
            line.student_group_id = line.student_id.main_group_id

    @api.depends('status_id')
    def _compute_absence_rate(self):
        for line in self:
            line.absence_rate = 100.0 if line.status_id.category == 'absence' else 0.0

    @api.depends('active', 'not_expected_reason')
    def _compute_roll_call_label(self):
        label = _("Not required to attend")
        reasons = dict(self._fields['not_expected_reason']._description_selection(self.env))
        for line in self:
            if line.active:
                line.roll_call_label = False
            elif line.not_expected_reason:
                line.roll_call_label = _("%(label)s: %(reason)s", label=label, reason=reasons[line.not_expected_reason].lower())
            else:
                line.roll_call_label = label

    def action_view_strikes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_strike_list')
        action['domain'] = [('attendance_session_line_id', '=', self.id)]
        action['context'] = {}
        return action

    @api.model
    def _get_reports_action(self):
        """The 'Reports' screen (pivot/graph): the lines of _get_reports_domain(), with the removable
        "My subjects" filter on by default for whoever doesn't see the whole centre. Opened from the
        menu (action_attendance_reports_open) and from a student's form (res.partner's
        action_view_attendance_reports)."""
        action = self.env.ref('ems.action_attendance_report_analysis').sudo().read()[0]
        # active_test forced on: a button's result inherits the context of the screen it is clicked
        # on, and the students' list turns it off, which made the screen opened from a student's
        # form count the students removed from the roll-call (archived lines, issue #628).
        action['context'] = {
            'pivot_measures': ['absence_rate', 'strike_count', '__count'], 'graph_measure': 'absence_rate',
            'active_test': True,
        }
        action['domain'] = self._get_reports_domain()
        if not self._user_sees_whole_centre():
            action['context']['search_default_my_subjects'] = 1
        return action

    @api.model
    def _get_reports_domain(self):
        """The attendance lines the user may consult, the single source of both the 'Reports' screen
        and the PDF report wizard (issue #633): the current course's only (the course transition
        archives every outgoing session) and, unless the user sees the whole centre, escalating by
        the chain of command, never by role alone:
        - a teacher: the subjects they teach (the template's teachers; a roll-call taken on guard
          duty or as a substitute belongs to the template's own teacher, not to them), and those of
          the teacher they substitute (acting_user_ids, issue #748);
        - a tutor, and above them their Department/Seminar Chief, Head of Studies and the Director:
          every subject of the tutor's students (tutor_scope_user_ids, issue #483);
        - a Department/Seminar Chief or a Head of Studies (an area's manager): every student of the
          studies their department or area manages (ems.study.managing_department_id, issue #622)."""
        domain = [('session_active', '=', True)]
        if self._user_sees_whole_centre():
            return domain
        managed = self.env['hr.department']._headed_by(self.env.user)
        managed_groups = self.env['ems.group'].sudo().search(
            self.env['ems.group']._managed_by_departments_domain(managed)) if managed else self.env['ems.group']
        return domain + [
            '|', '|', ('template_teacher_ids.acting_user_ids', '=', self.env.uid),
            ('student_id.tutor_id.tutor_scope_user_ids', '=', self.env.uid),
            ('student_group_id', 'in', managed_groups.ids),
        ]

    @api.model
    def _user_sees_whole_centre(self):
        """Whether the user consults every student's attendance: the Director (and the administrator
        above them), Guidance, Coexistence and Secretariat. Not the Head of Studies, although they
        read every student's file (group_student_data_reader, issue #448): their attendance reports
        cover their own area (_get_reports_domain())."""
        user = self.env.user
        return any(user.has_group(xmlid) for xmlid in (
            'ems.group_director', 'ems.group_orientation', 'ems.group_coexistence',
            'ems.group_secretary', 'ems.group_secretary_admin'))
