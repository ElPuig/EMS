from datetime import date, timedelta
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_level_study, create_role_user, shift_ems_clock, mock_outgoing_email, next_student_id


class TestAttendanceIssue(TransactionCase):
    """models/attendance/attendance_issue.py — EmsAttendanceIssueTutor/
    _Student/_Status, the notification-tracking backend written to by
    ems.attendance_session_line's _update_notification() (see
    docs/en/developers/attendance/attendance_session.md). Zero coverage
    existed before this pass.

    send_notification() calls send_mail(force_send=True) — mocked per
    CLAUDE.md's email-safety rule for every test in this file, even the
    ones that never reach it, as defense in depth."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = shift_ems_clock(cls).date()
        cls.mail_transport = mock_outgoing_email(cls)

        cls.level, cls.study = create_level_study(cls, 'TAI', study={
            'name': 'Test Study (Attendance Issue)', 'date': cls.today,
        }, level={'name': 'Test Level (Attendance Issue)'})
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TAI001', 'acronym': 'TAI', 'name': 'Test Subject (Attendance Issue)',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'TAI-A', 'name': 'Test Space (Attendance Issue)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        cls.teacher = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Attendance Issue)', 'employee_type': 'teacher'})
        cls.tutor_user = create_role_user(cls, 'tutor', 'issue_tutor', email='issue.tutor@example.com')
        cls.tutor_employee = cls.env['hr.employee'].create({
            'name': 'Test Tutor (Attendance Issue)', 'employee_type': 'teacher',
            'work_email': 'issue.tutor@example.com', 'user_id': cls.tutor_user.id})
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TAI', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.tutor_employee.id,
        })
        cls.student1 = cls.env['res.partner'].create({
            'name': 'Issue Student 1', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
            'student_email': 'issue.student1@example.com',
        })
        cls.student2 = cls.env['res.partner'].create({
            'name': 'Issue Student 2', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
            'student_email': 'issue.student2@example.com',
        })
        cls.template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.teacher.id])], 'study_ids': [(6, 0, [cls.study.id])],
            'subject_id': cls.subject.id, 'group_ids': [(6, 0, [cls.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        cls.schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': str(cls.today.weekday()),
            'start_time': 8.0, 'end_time': 9.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id, cls.student2.id])],
        })
        cls.session = cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': cls.schedule.id, 'date': cls.today,
            'mode': 'scheduled', 'session_teacher_id': cls.teacher.id,
        })

    def _mark_miss(self, student):
        line = self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == student)
        line.status_id = self.env.ref('ems.attendance_status_miss')
        return line

    def _issue_tutor(self, session=None):
        return self.env['ems.attendance_issue_tutor'].search([
            ('tutor_id', '=', self.tutor_employee.id), ('issue_date', '=', (session or self.session).date),
        ])

    def _mark_miss_on(self, session, student):
        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == student)
        line.status_id = self.env.ref('ems.attendance_status_miss')
        return line

    def _last_week_session(self):
        """Same class a week earlier: another day of issues for the same tutor."""
        return self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today - timedelta(days=7),
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })

    def _tutor_reports(self):
        """Bodies (decoded html) of the emails actually handed to the (mocked) mail server for the tutor."""
        bodies = []
        for call in self.mail_transport.call_args_list:
            message = call.args[0] if call.args else call.kwargs['message']
            if self.tutor_employee.work_email in message['To']:
                bodies.append(''.join(
                    part.get_payload(decode=True).decode() for part in message.walk()
                    if part.get_content_type() == 'text/html'))
        return bodies

    # --- _compute_pending: the real multi-record bug -----------------------------------

    def test_compute_pending_does_not_crash_on_multiple_records(self):
        """Regression test: _compute_pending used self.notification_status
        instead of rec.notification_status inside its per-record loop — a
        ValueError: Expected singleton on any batch read of more than one
        record (e.g. the Daily Issues list view, or simply reading .pending
        on 2+ statuses at once, as done here). Fixed in this DTON pass."""
        self._mark_miss(self.student1)
        self._mark_miss(self.student2)
        statuses = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        self.assertEqual(len(statuses), 2)
        # Must not raise; both entries are freshly queued, so both pending.
        self.assertTrue(all(statuses.mapped('pending')))

    # --- remove_if_empty cascade ---------------------------------------------------------

    def test_marking_back_to_attended_removes_the_whole_chain(self):
        self._mark_miss(self.student1)
        issue_tutor = self._issue_tutor()
        self.assertTrue(issue_tutor)

        line = self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line.status_id = self.env.ref('ems.attendance_status_attended')

        self.assertFalse(issue_tutor.exists())

    def test_remove_if_empty_keeps_tutor_with_remaining_students(self):
        self._mark_miss(self.student1)
        self._mark_miss(self.student2)
        issue_tutor = self._issue_tutor()

        line1 = self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line1.status_id = self.env.ref('ems.attendance_status_attended')

        self.assertTrue(issue_tutor.exists())
        self.assertEqual(len(issue_tutor.attendance_issue_student_ids), 1)

    def test_a_substituted_tutor_s_issues_go_to_the_substitute(self):
        """Issue #748: while a substitute replaces the tutor, the issues of their students are the
        substitute's, in their daily summary, not the absent tutor's."""
        substitute = self.env['hr.employee'].create({
            'name': 'Test Substitute Tutor (Attendance Issue)', 'employee_type': 'teacher',
            'substitute_of_id': self.tutor_employee.id})

        self._mark_miss(self.student1)

        self.assertFalse(self._issue_tutor())
        self.assertTrue(self.env['ems.attendance_issue_tutor'].search([
            ('tutor_id', '=', substitute.id), ('issue_date', '=', self.session.date)]))

    # --- unlink cancels the queued notification -------------------------------------------

    def test_unlink_status_cancels_notification_job(self):
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        job = status.notification_id
        self.assertTrue(job)
        status.unlink()
        self.assertIn(job.state, ('cancelled', 'done'))

    def test_deleting_the_session_leaves_no_failing_notification_job(self):
        """Issue #816: deleting a session removes its lines and, through the database's own
        ON DELETE CASCADE, their statuses, which never goes through the status's unlink() and so
        never cancels the queued notification. The job then ran on a record that no longer
        existed (MissingError). It must end quietly and send nothing."""
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        status_ids = status.ids
        self.session.unlink()
        self.assertFalse(self.env['ems.attendance_issue_status'].browse(status_ids).exists())

        self.mail_transport.reset_mock()
        orphan = self.env['ems.attendance_issue_status'].browse(status_ids)
        self.assertTrue(orphan.send_notification())
        self.mail_transport.assert_not_called()

    # --- a notification already sent, whose job queue_job has purged (issue #1053) --------

    def _status_of(self, line):
        return self.env['ems.attendance_issue_status'].search([('attendance_session_line_id', '=', line.id)])

    def _send_and_purge(self, status):
        """What happens to a notification a month on: its job ran, and queue_job's autovacuum
        deleted it (notification_id is set null)."""
        status.send_notification()
        status.notification_id.sudo().unlink()
        status.invalidate_recordset()
        self.assertFalse(status.notification_id)

    def test_sent_notification_is_not_queued_again_once_its_job_is_gone(self):
        first = self._status_of(self._mark_miss(self.student1))
        self._send_and_purge(first)
        self.assertTrue(first.family_notified)
        self.assertFalse(first.pending)

        # Another issue of the same tutor and day: only its own notification is queued.
        second = self._status_of(self._mark_miss(self.student2))
        self.assertTrue(second.notification_id)
        self.assertFalse(first.notification_id)

    def test_correcting_an_absence_notified_long_ago_sends_a_rectification(self):
        """Before #1053 the issue looked unsent once its job was gone, and was deleted silently."""
        line = self._mark_miss(self.student1)
        original = self._status_of(line)
        self._send_and_purge(original)

        line.status_id = self.env.ref('ems.attendance_status_attended')

        rectification = self._status_of(line).filtered('rectification')
        self.assertEqual(len(rectification), 1)
        self.assertTrue(rectification.notification_id)
        self.assertEqual(original.rectified_by, rectification)

    def test_teacher_who_is_not_the_tutor_queues_the_notification(self):
        teacher_user = create_role_user(self, 'teacher', 'issue_session_teacher')
        self.teacher.user_id = teacher_user
        line = self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line.with_user(teacher_user).status_id = self.env.ref('ems.attendance_status_miss')
        self.assertTrue(self._status_of(line).notification_id)

    def test_only_the_system_records_a_sent_notification(self):
        status = self._status_of(self._mark_miss(self.student1))
        teacher = create_role_user(self, 'teacher', 'issue_teacher_rpc')
        with self.assertRaises(AccessError):
            status.with_user(teacher).write({'family_notified': True})

    def test_issue_recorded_without_family_notification_stays_without_it(self):
        """The absences restored by reverting an expected withdrawal reach only the tutor
        (ems_skip_family_notification): another line of the same tutor and day must not queue them."""
        line = self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line.with_context(ems_skip_family_notification=True).status_id = self.env.ref('ems.attendance_status_miss')
        silent = self._status_of(line)
        self.assertFalse(silent.notification_id)

        self._mark_miss(self.student2)
        self.assertFalse(silent.notification_id)

    # --- the tutor's daily summary, with everything not reported yet ----------------------

    def _send_summary(self):
        return self.tutor_user._ems_send_daily_summary()

    def test_issues_schedule_the_tutor_summary(self):
        self.assertFalse(self.tutor_user.ems_digest_next)
        self._mark_miss(self.student1)
        self.assertTrue(self.tutor_user.ems_digest_next)
        self.assertEqual(self._issue_tutor().status, 'pending')
        self.assertEqual(self._issue_tutor().schedule_date, self.tutor_user.ems_digest_next)

    def test_summary_lists_every_pending_day_once(self):
        self.mail_transport.reset_mock()
        self._mark_miss(self.student1)
        earlier = self._last_week_session()
        self._mark_miss_on(earlier, self.student2)
        message = self._send_summary()

        reports = self._tutor_reports()
        self.assertEqual(len(reports), 1)
        self.assertIn(self.student1.display_name, reports[0])
        self.assertIn(self.student2.display_name, reports[0])
        issue_tutors = self._issue_tutor() | self._issue_tutor(earlier)
        self.assertTrue(all(issue_tutors.attendance_issue_student_ids.attendance_issue_status_ids.mapped('tutor_notified')))
        self.assertEqual(issue_tutors.summary_message_id, message)
        self.assertEqual(set(issue_tutors.mapped('status')), {'sent'})

        self.assertFalse(self._send_summary(), "Nothing left to report: no second summary")
        self.assertEqual(len(self._tutor_reports()), 1)

    def test_issue_recorded_after_the_summary_goes_in_the_next_one(self):
        self._mark_miss(self.student1)
        issue_tutor = self._issue_tutor()
        self._send_summary()
        self.assertFalse(self.tutor_user.ems_digest_next)

        self._mark_miss(self.student2)
        self.assertTrue(self.tutor_user.ems_digest_next, "No new summary scheduled")
        self.assertEqual(issue_tutor.status, 'pending')
        status1 = issue_tutor.attendance_issue_student_ids.filtered(lambda s: s.student_id == self.student1).attendance_issue_status_ids
        status2 = issue_tutor.attendance_issue_student_ids.filtered(lambda s: s.student_id == self.student2).attendance_issue_status_ids
        self.assertTrue(status1.tutor_notified)
        self.assertFalse(status2.tutor_notified)
        body = self._send_summary().body
        self.assertIn(self.student2.display_name, body)
        self.assertNotIn(self.student1.display_name, body)

    def test_failed_delivery_shows_on_daily_issues(self):
        """The summary's notification bounced: "Daily issues" says Failed, with the reason."""
        self._mark_miss(self.student1)
        message = self._send_summary()
        message.notification_ids.sudo().write({'notification_status': 'exception', 'failure_reason': 'Mailbox full'})
        issue_tutor = self._issue_tutor()
        issue_tutor.invalidate_recordset(['status', 'exception'])
        self.assertEqual(issue_tutor.status, 'failed')
        self.assertIn('Mailbox full', issue_tutor.exception)
        self.assertFalse(issue_tutor.schedule_date)

    def test_removing_every_issue_leaves_nothing_to_send(self):
        self._mark_miss(self.student1)
        earlier = self._last_week_session()
        self._mark_miss_on(earlier, self.student2)
        for session, student in ((earlier, self.student2), (self.session, self.student1)):
            line = session.attendance_session_line_ids.filtered(lambda l, student=student: l.student_id == student)
            line.status_id = self.env.ref('ems.attendance_status_attended')
        self.assertFalse(self._issue_tutor(earlier) | self._issue_tutor())
        self.assertFalse(self._send_summary())

    # --- send_notification (mail mocked) --------------------------------------------------

    def test_status_send_notification_rectification_does_not_raise(self):
        """Regression test: mail_attendance_issue_rectification's 'Status:' row
        referenced object.attendance_session_line_id (a Many2one whose display_name
        just echoes session+student info again) instead of object.attendance_status_id
        — wrong content, not a crash, but still a real bug in the shipped English
        source (not just a translation), fixed alongside the crash bug above."""
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        status.rectification = True
        self.assertTrue(status.send_notification())

    def test_status_send_notification_does_not_raise(self):
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        self.assertTrue(status.send_notification())

    # --- display names -------------------------------------------------------------------

    def test_display_names(self):
        self._mark_miss(self.student1)
        issue_tutor = self._issue_tutor()
        issue_student = issue_tutor.attendance_issue_student_ids
        issue_status = issue_student.attendance_issue_status_ids

        self.assertIn(self.tutor_employee.display_name, issue_tutor.display_name)
        self.assertIn(self.student1.display_name, issue_student.display_name)
        self.assertIn(self.student1.display_name, issue_status.display_name)

    # --- action helpers --------------------------------------------------------------------

    def test_open_notification_form(self):
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        action = status.open_notification_form()
        self.assertEqual(action['res_model'], 'queue.job')
        self.assertEqual(action['res_id'], status.notification_id.id)

    def test_open_exception_popup(self):
        self._mark_miss(self.student1)
        status = self._issue_tutor().attendance_issue_student_ids.attendance_issue_status_ids
        action = status.open_exception_popup()
        self.assertEqual(action['res_model'], 'ems.attendance_issue_status')
        self.assertEqual(action['res_id'], status.id)

    # --- how the summary shows a student's day (issue #768) -------------------------------
    # Consecutive classes of a subject with the same status are one line (times and hours of the
    # whole run); a student with the same status in every class of their day gets one "All day" line.

    def _summary_day(self):
        """student1's day: TAI 8-9 (self.session), TAI 9-10, TAI2 10-11, TAI 11-12."""
        subject2 = self.env['ems.subject'].create({
            'code': 'TAI002', 'acronym': 'TAI2', 'name': 'Test Subject 2 (Attendance Issue)',
            'study_ids': [(6, 0, [self.study.id])],
        })
        template2 = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [self.teacher.id])], 'study_ids': [(6, 0, [self.study.id])],
            'subject_id': subject2.id, 'group_ids': [(6, 0, [self.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        return (self.session, self._session_at(self.template, 9.0, 10.0),
                self._session_at(template2, 10.0, 11.0), self._session_at(self.template, 11.0, 12.0))

    def _session_at(self, template, start, end):
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': str(self.today.weekday()),
            'start_time': start, 'end_time': end, 'space_id': self.space.id,
            'student_ids': [(6, 0, [self.student1.id])],
        })
        return self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })

    def _mark_status(self, session, status='ems.attendance_status_miss'):
        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line.status_id = self.env.ref(status)

    def _report_entry(self, slots=()):
        """student1's entry in the summary, with 'slots' (start, end) as their schedule of the day."""
        calendar = self.env['resource.calendar'].create({'name': 'Summary lines calendar', 'attendance_ids': []})
        attendances = self.env['resource.calendar.attendance'].create([{
            'calendar_id': calendar.id, 'name': 'Slot', 'dayofweek': str(self.today.weekday()),
            'hour_from': start, 'hour_to': end, 'day_period': 'morning',
        } for start, end in slots])
        IssueTutor = self.env['ems.attendance_issue_tutor']
        with patch.object(type(self.env['res.partner']), '_ems_teaching_attendances_on', lambda partner, day: attendances):
            days = IssueTutor._tutor_report_days(IssueTutor._tutor_report_pending_statuses(self.tutor_employee.ids))
        return next(entry for entry in days[0]['students'] if entry['student'] == self.student1)

    def test_summary_joins_consecutive_classes_of_a_subject(self):
        at_8, at_9, _at_10, _at_11 = self._summary_day()
        self._mark_status(at_8)
        self._mark_status(at_9)
        lines = self._report_entry()['lines']
        self.assertEqual([(line['start'], line['end'], line['hours']) for line in lines], [('08:00', '10:00', '2 h')])
        body = self._send_summary().body
        self.assertIn('10:00', body)
        self.assertIn('2 h', body)
        self.assertNotIn('All day', body)

    def test_summary_keeps_apart_classes_with_another_in_between(self):
        """TAI at 8 and at 11, TAI2 attended in between: two lines."""
        at_8, _at_9, _at_10, at_11 = self._summary_day()
        self._mark_status(at_8)
        self._mark_status(at_11)
        lines = self._report_entry()['lines']
        self.assertEqual([(line['start'], line['hours']) for line in lines], [('08:00', '1 h'), ('11:00', '1 h')])

    def test_summary_keeps_apart_different_statuses(self):
        at_8, at_9, _at_10, _at_11 = self._summary_day()
        self._mark_status(at_8)
        self._mark_status(at_9, 'ems.attendance_status_delayed_severe')
        self.assertEqual(len(self._report_entry()['lines']), 2)

    def test_summary_every_class_missed_is_the_whole_day(self):
        for session in self._summary_day():
            self._mark_status(session)
        entry = self._report_entry(slots=[(8.0, 10.0), (10.0, 11.0), (11.0, 12.0)])
        self.assertEqual(entry['whole_day']['subjects'], 'TAI, TAI2')
        self.assertEqual(entry['whole_day']['status'].attendance_status_id, self.env.ref('ems.attendance_status_miss'))

    def test_summary_not_the_whole_day_while_a_class_has_no_roll_call(self):
        """A summary sent before the last class of the day: that class could still be attended."""
        for session in self._summary_day():
            self._mark_status(session)
        self.assertIsNone(self._report_entry(slots=[(8.0, 12.0), (12.0, 13.0)])['whole_day'])

    def test_summary_not_the_whole_day_when_a_class_was_attended(self):
        for session in self._summary_day()[:3]:
            self._mark_status(session)
        entry = self._report_entry(slots=[(8.0, 12.0)])
        self.assertIsNone(entry['whole_day'])
        self.assertEqual(len(entry['lines']), 2)
