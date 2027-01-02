# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import AccessError
from odoo.tools import format_duration


class EmsAttendanceIssueTutor(models.Model):
    _name = "ems.attendance_issue_tutor"
    _description = "Attendance issue (tutor): contains the data about isues that can be reviewed by the student's tutor."
    _inherit = ['ems.base', 'ems.quality.can.edit', 'ems.course_data_mixin']
    _ems_course_from = ('tutor_id',)

    attendance_issue_student_ids = fields.One2many(string="Students", comodel_name="ems.attendance_issue_student", inverse_name="attendance_issue_tutor_id")
    tutor_id = fields.Many2one(string="Tutor", comodel_name="hr.employee")
    issue_date = fields.Date(string="Date", index=True)
    # The tutor gets these issues in their daily summary (res.users._ems_send_daily_summary),
    # at the moment chosen in their profile: the last summary that reported this day, and when
    # the next one is due while some issue of the day is still waiting for it.
    summary_message_id = fields.Many2one(string="Daily summary", comodel_name="mail.message", readonly=True, copy=False, index='btree_not_null')
    sent_date = fields.Datetime(string="Sent on", related="summary_message_id.date")
    schedule_date = fields.Datetime(string="Scheduled on", compute="_compute_summary_state")
    status = fields.Selection(string="Status", compute="_compute_summary_state", selection=[
        ('pending', 'Pending'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ])
    exception = fields.Text(string="Exception", compute="_compute_summary_state")

    def _compute_display_name(self):
        for issue_tutor in self:
            issue_tutor.display_name = "%s: %s" % (issue_tutor.issue_date, issue_tutor.tutor_id.display_name)

    @api.depends('summary_message_id', 'attendance_issue_student_ids.attendance_issue_status_ids.tutor_notified')
    def _compute_summary_state(self):
        for issue_tutor in self:
            statuses = issue_tutor.sudo().attendance_issue_student_ids.attendance_issue_status_ids
            failures = issue_tutor.sudo().summary_message_id.notification_ids.filtered(
                lambda notification: notification.notification_status in ('exception', 'bounce'))
            if not statuses or statuses.filtered(lambda status: not status.tutor_notified):
                issue_tutor.status = 'pending'
                issue_tutor.schedule_date = issue_tutor.sudo().tutor_id.user_id.ems_digest_next
            else:
                issue_tutor.status = 'failed' if failures else 'sent'
                issue_tutor.schedule_date = False
            issue_tutor.exception = "\n".join(failure.failure_reason or failure.failure_type or '' for failure in failures) or False

    def _schedule_tutor_report(self):
        """The tutor's daily summary is due no later than the moment they chose for each day
        (res.users.ems_digest_moment): every issue not reported yet goes in the next one, so a
        report covering several days is a single message, and an issue recorded after a summary
        was sent goes in the next one instead of being lost."""
        for issue_tutor in self.sudo():
            user = issue_tutor.tutor_id.user_id
            if user:  # A student without tutor, or a tutor without user: nobody to report to.
                user._ems_digest_schedule_for(issue_tutor.issue_date)

    @api.model
    def _ems_pending_tutors(self, tutors=None):
        """The tutors (hr.employee) with issues not reported yet, among `tutors` if given."""
        domain = [('tutor_notified', '=', False)]
        if tutors is not None:
            domain.append(('attendance_issue_student_id.attendance_issue_tutor_id.tutor_id', 'in', tutors.ids))
        groups = self.env['ems.attendance_issue_status'].sudo()._read_group(
            domain, ['attendance_issue_student_id'])
        issue_students = self.env['ems.attendance_issue_student'].browse([issue_student.id for issue_student, in groups])
        return issue_students.attendance_issue_tutor_id.tutor_id

    @api.model
    def _tutor_report_pending_statuses(self, tutor_ids):
        return self.env['ems.attendance_issue_status'].sudo().search([
            ('attendance_issue_student_id.attendance_issue_tutor_id.tutor_id', 'in', tutor_ids),
            ('tutor_notified', '=', False),
        ])

    @api.model
    def _tutor_report_days(self, statuses):
        """The issues `statuses` (not reported yet), for the daily summary: one dict per day,
        oldest first, with 'issue' (this model's record of that day) and 'students' (a list of
        dicts with 'student' and how the summary shows its pending issues: 'lines',
        consecutive classes joined, and 'whole_day', see _tutor_report_student())."""
        issue_tutors = statuses.attendance_issue_student_id.attendance_issue_tutor_id.sorted('issue_date')
        # Every roll-call line of the reported students on the reported days, read at once: what
        # tells two issues apart from two consecutive classes (issue #768).
        day_lines = {}
        if statuses:
            lines = self.env['ems.attendance_session_line'].sudo().with_context(active_test=False).search([
                ('student_id', 'in', statuses.attendance_issue_student_id.student_id.ids),
                ('date', 'in', issue_tutors.mapped('issue_date')),
            ])
            for line in lines.sorted(lambda line: (line.attendance_session_id.start_time, line.id)):
                day_lines.setdefault((line.student_id.id, line.date), []).append(line)
        days = []
        for issue_tutor in issue_tutors:
            students = []
            for issue_student in issue_tutor.attendance_issue_student_ids:
                pending = issue_student.attendance_issue_status_ids & statuses
                if pending:
                    students.append(self._tutor_report_student(
                        issue_student.student_id, issue_tutor.issue_date, pending,
                        day_lines.get((issue_student.student_id.id, issue_tutor.issue_date), [])))
            days.append({'issue': issue_tutor, 'students': students})
        return days

    @api.model
    def _tutor_report_student(self, student, day, statuses, day_lines):
        """How the summary shows one student's issues of one day (issue #768): 'lines', one per
        run of consecutive classes of the same subject with the same status (no other class of
        theirs in between), and 'whole_day', set when every class of their schedule that day has
        the same status: then the summary only says so, with the subjects."""
        position = {line.id: index for index, line in enumerate(day_lines)}
        runs = []
        # The phone issues go after the attendance ones, so they never cut a run of consecutive classes.
        for status in statuses.sorted(lambda status: (status.issue_kind != 'attendance', status.attendance_session_id.start_time, status.id)):
            index = position.get(status.attendance_session_line_id.id)
            previous = runs[-1] if runs else None
            if (previous and index is not None and previous['index'] is not None
                    and index == previous['index'] + 1 and self._tutor_report_key(status) == previous['key']):
                previous['statuses'] |= status
                previous['index'] = index
            else:
                runs.append({'key': self._tutor_report_key(status), 'index': index, 'statuses': status})
        lines = [self._tutor_report_line(run['statuses']) for run in runs]
        return {
            'student': student,
            'lines': lines,
            'whole_day': self._tutor_report_whole_day(student, day, statuses, day_lines),
        }

    @api.model
    def _tutor_report_key(self, status):
        """What two issues must share to be joined: the class, what happened and whether it was
        rectified since."""
        return (status.attendance_session_id.attendance_schedule_id.attendance_template_id.id,
                status.issue_kind, status.attendance_status_id.id, status.not_expected_reason,
                bool(status.rectified_by))

    @api.model
    def _tutor_report_line(self, statuses):
        """One line of the summary for a run of consecutive classes: the first one's status says
        what happened, the times span the whole run and 'hours' adds up its classes."""
        sessions = statuses.attendance_session_id
        hours = sum(session.end_time - session.start_time for session in sessions)
        minutes = round(hours * 60)
        return {
            'status': statuses[0],
            'label': statuses[0].attendance_session_id.attendance_schedule_id.attendance_template_id.display_name,
            'start': format_duration(min(sessions.mapped('start_time'))),
            'end': format_duration(max(sessions.mapped('end_time'))),
            'hours': " ".join(part for part in (
                f"{minutes // 60} h" if minutes >= 60 else "",
                f"{minutes % 60} min" if minutes % 60 else "") if part),
            'notes': "; ".join(dict.fromkeys(note for note in statuses.mapped('notes') if note)),
        }

    @api.model
    def _tutor_report_whole_day(self, student, day, statuses, day_lines):
        """The student's whole day has one same status (e.g. missed every class): a dict with that
        'status' and the 'subjects' (acronyms, in class order), or None. Every roll-call taken
        that day must be one of these issues, and every class of the student's schedule that day
        must have had its roll-call, or a summary sent at noon would call half a day the whole
        day. Rectified issues, issues with notes and off-the-roll-call ones are listed as usual, and
        so is a day with a phone issue: that one is told apart, never part of "the whole day"."""
        if len(statuses) < 2 or statuses.filtered(lambda status: status.issue_kind != 'attendance') or len(statuses.attendance_status_id) != 1 \
                or statuses.filtered(lambda status: not status.attendance_status_id or status.rectified_by or status.notes) \
                or {line.id for line in day_lines if line.active} != set(statuses.attendance_session_line_id.ids):
            return None
        slots = student.sudo()._ems_teaching_attendances_on(day)
        sessions = statuses.attendance_session_id
        if not slots or not all(
                any(session.start_time < slot.hour_to and slot.hour_from < session.end_time for session in sessions)
                for slot in slots):
            return None
        ordered = statuses.sorted(lambda status: status.attendance_session_id.start_time)
        subjects = dict.fromkeys(status.attendance_session_id.subject_id.acronym for status in ordered)
        return {'status': ordered[0], 'subjects': ", ".join(subject for subject in subjects if subject)}

    def remove_if_empty(self):
        self.attendance_issue_student_ids.filtered(
            lambda issue_student: not issue_student.attendance_issue_status_ids).unlink()
        self.filtered(lambda issue_tutor: not issue_tutor.attendance_issue_student_ids).unlink()

    @api.model
    def _ems_mark_left_empty(self, transition_id):
        """Same rule for the notifications whose students this course transition deletes, which go
        with them. Returns how many."""
        self.env.cr.execute("""
            UPDATE ems_attendance_issue_tutor tutor SET pending_deletion_id = %(transition)s
             WHERE tutor.pending_deletion_id IS DISTINCT FROM %(transition)s
               AND EXISTS (SELECT 1 FROM ems_attendance_issue_student student
                            WHERE student.attendance_issue_tutor_id = tutor.id AND student.pending_deletion_id = %(transition)s)
               AND NOT EXISTS (SELECT 1 FROM ems_attendance_issue_student student
                                WHERE student.attendance_issue_tutor_id = tutor.id AND student.active
                                  AND student.pending_deletion_id IS DISTINCT FROM %(transition)s)
        """, {'transition': transition_id})
        return self.env.cr.rowcount

class EmsAttendanceIssueStudent(models.Model):
    _name = "ems.attendance_issue_student"
    _description = "Attendance issue (student): groups the attendance's issues by student."
    _inherit = ['ems.base', 'ems.course_data_mixin']
    _ems_course_from = ('student_id',)
    _ems_transition_scope = "t.active AND t.student_id = ANY(%(students)s)"

    attendance_issue_tutor_id = fields.Many2one(string="Tutor notification data", comodel_name="ems.attendance_issue_tutor", ondelete='cascade', index=True)
    attendance_issue_status_ids = fields.One2many(string="Sessions", comodel_name="ems.attendance_issue_status", inverse_name="attendance_issue_student_id")
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]", ondelete='cascade', index=True)
    date = fields.Date(string="Date", related="attendance_issue_tutor_id.issue_date")

    @api.depends('attendance_issue_tutor_id')
    def _compute_display_name(self):
        for issue_student in self:
            issue_student.display_name = "%s | %s" % (issue_student.student_id.display_name, issue_student.date)

class EmsAttendanceIssueStatus(models.Model):
    _name = "ems.attendance_issue_status"
    _description = "Attendance issue (status): contains the data about an attendance issue."
    _inherit = ['ems.base', 'ems.course_data_mixin']
    _ems_course_from = ('attendance_session_line_id',)

    attendance_issue_student_id = fields.Many2one(string="Student notification data", comodel_name="ems.attendance_issue_student", ondelete='cascade', index=True)
    attendance_session_line_id = fields.Many2one(string="Status data", comodel_name="ems.attendance_session_line", required=True, ondelete='cascade', index=True)
    attendance_session_id = fields.Many2one(string="Session", related="attendance_session_line_id.attendance_session_id", store=False)

    notification_id = fields.Many2one(string="Notification", comodel_name="queue.job", index='btree_not_null')
    # The tutor's daily summary, unlike the family's notification above, reports several days at
    # once (res.users._ems_send_daily_summary), so each issue records itself whether it has
    # already been reported.
    tutor_notified = fields.Boolean(string="Reported to the tutor", default=False, copy=False, readonly=True)
    # Issue #1053: queue_job deletes a finished job after 30 days (notification_id is then empty),
    # so whether the student and family were already told is recorded here, for good.
    family_notified = fields.Boolean(string="Sent to the student and family", default=False, copy=False, readonly=True)
    notification_status = fields.Selection(string="Notification status", related="notification_id.state")
    exception = fields.Text(string="Exception", related="notification_id.exc_info")

    # Issue #463: what the issue is about. A phone issue (a phone not stored in the closet) has no
    # attendance status: the student is present, as with not_expected_reason (#844).
    issue_kind = fields.Selection(string="Kind", selection=[
        ('attendance', 'Attendance'),
        ('phone', 'Phone not stored'),
    ], default='attendance', required=True, index=True)
    send_to = fields.Char(string="Send to", required=True)
    schedule_date = fields.Datetime(string="Scheduled on", related="notification_id.eta")
    subject_id = fields.Many2one(string="Subject", related="attendance_session_id.subject_id")
    group_ids = fields.Many2many(string="Groups", related="attendance_session_id.group_ids")
    space_id = fields.Many2one(string="Space", related="attendance_session_id.space_id")
    teacher_id = fields.Many2one(string="Teacher", related="attendance_session_id.session_teacher_id")
    time_range = fields.Char(string="Time range", related="attendance_session_id.time_range")
    pending = fields.Boolean(string="Pending", compute="_compute_pending", store=False)
    rectified_by = fields.Many2one(string="Rectified by", comodel_name="ems.attendance_issue_status", ondelete='cascade', index='btree_not_null')
    rectification = fields.Boolean(string="Rectification", default=False)

    # NOTE: tutor needed for permission purposes
    tutor_id = fields.Many2one(string='Tutor (sent to)', related="attendance_issue_student_id.student_id.tutor_id")

    # NOTE: We want a copy of the original status, because a miss can be justified later, but we want to keep the original notification status.
    attendance_status_id = fields.Many2one(string="Attendance status", comodel_name="ems.attendance_status")
    # Issue #844: why the line was off the roll-call when notified (a student walkout an unratified
    # minor joined): the notice then says so instead of a status.
    not_expected_reason = fields.Selection(string="Not required to attend because",
                                           selection='_selection_not_expected_reason', readonly=True)
    notes = fields.Text(string="Notes")

    @api.model
    def _selection_not_expected_reason(self):
        return self.env['ems.attendance_session_line']._fields['not_expected_reason']._description_selection(self.env)

    @api.depends('attendance_session_line_id')
    def _compute_display_name(self):
        for issue_status in self:
            what = issue_status.attendance_status_id.name or dict(self._fields['issue_kind'].selection)[issue_status.issue_kind]
            issue_status.display_name = "%s | %s (%s)" % (issue_status.attendance_session_id.display_name, issue_status.attendance_issue_student_id.student_id.display_name, what)

    @api.depends('family_notified', 'notification_status')
    def _compute_pending(self):
        for issue_status in self:
            issue_status.pending = not issue_status.family_notified and (
                issue_status.notification_status is False or issue_status.notification_status in ["pending", "enqueued"])

    def write(self, vals):
        # Issue #1053: whether the student and family were told is the server's to record
        # (send_notification): cleared by hand, the next edit of the day would send it again.
        if 'family_notified' in vals and not self.env.su:
            raise AccessError(_("Only the system records whether a notification was sent."))
        return super().write(vals)

    def unlink(self):
        # NOTE: button_cancel source: https://github.com/OCA/queue/blob/18.0/queue_job/models/queue_job.py
        self.notification_id.button_cancelled()
        return super().unlink()

    def _notification_templates(self):
        """(family, student) templates of this issue: its own wording for a phone issue (issue #463),
        the attendance one otherwise; a rectification is one template for everybody."""
        self.ensure_one()
        prefix = 'ems.mail_phone_not_stored' if self.issue_kind == 'phone' else 'ems.mail_attendance_issue_status'
        rectification = self.env.ref(
            'ems.mail_phone_not_stored_rectification' if self.issue_kind == 'phone'
            else 'ems.mail_attendance_issue_rectification', raise_if_not_found=True)
        if self.rectification:
            return rectification, rectification
        return (self.env.ref(f'{prefix}_family', raise_if_not_found=True),
                self.env.ref(f'{prefix}_student', raise_if_not_found=True))

    def send_notification(self):
        self.ensure_one()
        # Issue #816: the status can be gone by the time the delayed job runs. Deleting a session
        # (or a line, or a student) removes the status through the database's ON DELETE CASCADE,
        # which never reaches unlink() above and so never cancels this job. There is nothing left
        # to tell the family about, so the job just ends.
        if not self.exists():
            return True
        separator = "; "

        # The student and the family get the same underlying notification, but worded for
        # their own audience (mails/attendance/attendance_issue_status.xml has both). A
        # rectification keeps using the same template for everyone, as before.
        family_template, student_template = self._notification_templates()

        # Build email -> lang/kind maps so each recipient gets the mail in their own language
        # and with the wording that matches who they are.
        student = self.attendance_issue_student_id.student_id
        lang_by_email = {}
        kind_by_email = {}
        if student.student_email:
            lang_by_email[student.student_email] = student.lang
            kind_by_email[student.student_email] = 'student'

        for relation in student.relation_all_ids:
            partner = relation.other_partner_id
            if partner.contact_type == 'family' and partner.email:
                lang_by_email[partner.email] = partner.lang
                kind_by_email[partner.email] = 'family'

        # NOTE: there's no BBC field within the email template, and we want to protect personal addresses
        # when sending to multiple destinations. So, it will be send one by one setting up here the address.
        for to in self.send_to.split(separator):
            to = to.strip()
            lang = lang_by_email.get(to)
            template = student_template if kind_by_email.get(to) == 'student' else family_template
            tmpl = template.with_context(lang=lang).sudo() if lang else template.sudo()
            tmpl.send_mail(self.id, force_send=True, email_values={'email_to': to})

        self.sudo().family_notified = True
        return True

    def open_notification_form(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'queue.job',
            'res_id': self.notification_id.id,
            'view_id': self.env.ref('queue_job.view_queue_job_form').id,
            'view_mode': 'form',
            'target': 'new'
        }

    def open_exception_popup(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Error details'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('ems.view_attendance_issue_status_exception_popup').id,
            'target': 'new',
            'flags': {'mode': 'readonly'}
        }
