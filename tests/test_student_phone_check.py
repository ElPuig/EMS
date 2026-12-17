# -*- coding: utf-8 -*-
"""Issue #463: the day's "phone stored / not stored" mark of each student, taken from the roll-call.

Specification: docs/en/developers/attendance/student_phone_check.md. Written before the code
(Red): the names used here (ems.student_phone_check.set_state(), ems.attendance_session_line.
phone_state, ems.attendance_issue_status.issue_kind, res.partner.auth_phone,
res.company.phone_storage_level_ids) are the contract the implementation must meet.
"""
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger

from .common import (
    create_level_study, create_role_employee, create_role_user, mock_outgoing_email, next_student_id,
    shift_ems_clock,
)


class TestStudentPhoneCheck(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = shift_ems_clock(cls).date()
        cls.mail_transport = mock_outgoing_email(cls)
        Partner = cls.env['res.partner']

        cls.level, cls.study = create_level_study(cls, 'TPC', study={'date': cls.today})
        cls.other_level, cls.other_study = create_level_study(cls, 'TPX', study={'date': cls.today})
        # The levels that store their phones are a company setting; the second level is outside it.
        cls.env.company.phone_storage_level_ids = [(6, 0, cls.level.ids)]

        cls.teacher_user = create_role_user(cls, 'teacher', 'phone_teacher', name='Phone Teacher', email='phone.teacher@example.com')
        cls.teacher = create_role_employee(cls, cls.teacher_user)
        cls.other_user = create_role_user(cls, 'teacher', 'phone_other_teacher', name='Phone Other Teacher', email='phone.other@example.com')
        create_role_employee(cls, cls.other_user)
        cls.tutor_user = create_role_user(cls, 'tutor', 'phone_tutor', name='Phone Tutor', email='phone.tutor@example.com')
        cls.tutor = create_role_employee(cls, cls.tutor_user, work_email='phone.tutor@example.com')
        cls.secretary_user = create_role_user(cls, 'secretary', 'phone_secretary', name='Phone Secretary', email='phone.secretary@example.com')
        cls.admin_user = create_role_user(cls, 'academic_admin', 'phone_admin', name='Phone Admin', email='phone.admin@example.com')

        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TPC', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.tutor.id,
        })
        cls.other_group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TPX', 'level_id': cls.other_level.id, 'study_id': cls.other_study.id,
            'tutor_id': cls.tutor.id,
        })
        cls.family = Partner.create({
            'name': 'Phone Family', 'contact_type': 'family', 'email': 'phone.family@example.com'})

        def student(name, group, years=15, **values):
            record = Partner.create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'student_email': f"{name.split()[0].lower()}.phone@example.com", 'main_group_id': group.id,
                'birth_date': cls.today - relativedelta(years=years), **values,
            })
            cls.env['res.partner.relation'].sudo().create({
                'left_partner_id': cls.family.id, 'right_partner_id': record.id,
                'type_id': cls.env.ref('ems.relation_type_father').id,
            })
            # relation_all_ids (a SQL view) was cached empty when the student was created.
            record.invalidate_recordset(['relation_all_ids'])
            return record

        cls.minor = student('Minor Phone', cls.group)
        cls.second = student('Second Phone', cls.group)
        cls.adult = student('Adult Phone', cls.group, years=20)
        cls.authorized = student('Authorized Phone', cls.group)
        cls.elsewhere = student('Elsewhere Phone', cls.other_group)
        cls.students = cls.minor | cls.second | cls.adult | cls.authorized | cls.elsewhere

        # The declaration: accepted for the course in force, for 'authorized' only.
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2096, 'end': 2097, 'is_current': True})
        template = cls.env['ems.authorization.template'].create({
            'name': 'Test No Phone (Phone Check)', 'legal_text': '<p>No phone</p>', 'auth_type': 'phone',
            'sendable_during_course': True, 'apply_on_enrollment': False,
        })
        authorization = cls.env['ems.authorization'].create({
            'partner_id': cls.authorized.id, 'course_id': cls.course.id, 'template_id': template.id,
        })
        authorization.write({'status': 'yes', 'signed_document': 'ZmFrZQ==', 'signed_document_name': 'x.pdf'})

        cls.subject = cls.env['ems.subject'].create({
            'code': 'TPC001', 'acronym': 'TPC', 'name': 'Test Subject (Phone Check)',
            'study_ids': [(6, 0, (cls.study | cls.other_study).ids)],
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'TPC-A', 'name': 'Test Space (Phone Check)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        cls.template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, cls.teacher.ids)], 'study_ids': [(6, 0, (cls.study | cls.other_study).ids)],
            'subject_id': cls.subject.id, 'group_ids': [(6, 0, (cls.group | cls.other_group).ids)],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        cls.session = cls._session(cls.today, 8.0, 9.0)
        cls.next_session = cls._session(cls.today, 9.0, 10.0)

    @classmethod
    def _session(cls, day, start, end):
        schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': str(day.weekday()),
            'start_time': start, 'end_time': end, 'space_id': cls.space.id,
            'student_ids': [(6, 0, cls.students.ids)],
        })
        return cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': day, 'mode': 'scheduled',
            'session_teacher_id': cls.teacher.id,
        })

    def _line(self, student, session=None):
        return (session or self.session).attendance_session_line_ids.filtered(lambda line: line.student_id == student)

    def _set(self, student, state, session=None, user=None):
        line = self._line(student, session)
        return self.env['ems.student_phone_check'].with_user(user or self.teacher_user).set_state(line.id, state)

    def _issues(self, student, kind='phone'):
        return self.env['ems.attendance_issue_status'].sudo().search([
            ('attendance_issue_student_id.student_id', '=', student.id), ('issue_kind', '=', kind)])

    # --- phone_state: what the roll-call screen draws -----------------------------------------

    def test_phone_state_of_every_case(self):
        self.assertEqual(self._line(self.minor).phone_state, 'pending')
        self.assertEqual(self._line(self.authorized).phone_state, 'authorized')
        self.assertEqual(self._line(self.elsewhere).phone_state, 'not_applicable')
        self._set(self.minor, 'stored')
        self._set(self.second, 'not_stored')
        self.assertEqual(self._line(self.minor).phone_state, 'stored')
        self.assertEqual(self._line(self.second).phone_state, 'not_stored')

    def test_the_mark_is_for_the_day_so_the_next_class_shows_it(self):
        self._set(self.minor, 'not_stored')
        self.assertEqual(self._line(self.minor, self.next_session).phone_state, 'not_stored')

    def test_another_day_is_pending_again(self):
        self._set(self.minor, 'stored')
        yesterday = self._session(self.today - timedelta(days=1), 8.0, 9.0)
        self.assertEqual(self._line(self.minor, yesterday).phone_state, 'pending')

    def test_an_empty_setting_turns_the_feature_off(self):
        self.env.company.phone_storage_level_ids = [(5, 0, 0)]
        self.assertEqual(self._line(self.minor).phone_state, 'not_applicable')
        with self.assertRaises(UserError):
            self._set(self.minor, 'stored')

    def test_phone_state_costs_the_same_queries_whatever_the_number_of_lines(self):
        """One batch for the whole session (docs: Efficiency), never one query per line."""
        def cost(lines):
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            lines.mapped('phone_state')
            return self.env.cr.sql_log_count - before
        one = cost(self._line(self.minor))
        every = cost(self.session.attendance_session_line_ids | self.next_session.attendance_session_line_ids)
        self.assertLessEqual(every, one + 2)

    # --- set_state(): the mark ---------------------------------------------------------------

    def test_stored_records_who_and_when_and_creates_no_issue(self):
        check = self._set(self.minor, 'stored')
        self.assertEqual((check.student_id, check.date, check.state), (self.minor, self.today, 'stored'))
        self.assertEqual(check.teacher_id, self.teacher)
        self.assertTrue(check.marked_at)
        self.assertEqual(check.attendance_session_line_id, self._line(self.minor))
        self.assertFalse(self._issues(self.minor))

    def test_one_mark_per_student_and_day(self):
        first = self._set(self.minor, 'stored')
        self.assertEqual(self._set(self.minor, 'stored', session=self.next_session), first)
        with self.assertRaises(Exception), mute_logger('odoo.sql_db'):
            self.env['ems.student_phone_check'].create({
                'student_id': self.minor.id, 'date': self.today, 'state': 'stored'})

    def test_not_stored_is_not_a_strike(self):
        self._set(self.minor, 'not_stored')
        self.assertFalse(self.env['ems.strike'].search([('student_id', '=', self.minor.id)]))

    # --- not stored: the issue and who is told -----------------------------------------------

    def test_not_stored_creates_a_phone_issue_for_the_tutor(self):
        self._set(self.minor, 'not_stored')
        issue = self._issues(self.minor)
        self.assertEqual(len(issue), 1)
        self.assertFalse(issue.attendance_status_id, "a present student: no attendance status")
        self.assertEqual(issue.attendance_session_line_id, self._line(self.minor))
        self.assertEqual(issue.tutor_id, self.tutor)
        self.assertTrue(issue.notification_id, "the student and family email is queued, after the usual delay")
        self.assertTrue(self.tutor_user.ems_digest_next, "the tutor gets it in the daily summary")

    def test_a_minor_family_and_the_student_are_told(self):
        self._set(self.minor, 'not_stored')
        recipients = self._issues(self.minor).send_to.split('; ')
        self.assertCountEqual(recipients, [self.minor.student_email, self.family.email])

    def test_an_adult_family_is_not_told_without_authorization_to_share(self):
        self._set(self.adult, 'not_stored')
        self.assertEqual(self._issues(self.adult).send_to, self.adult.student_email)

    def test_the_issue_email_says_the_phone_was_not_stored(self):
        self._set(self.minor, 'not_stored')
        self.mail_transport.reset_mock()
        self._issues(self.minor).send_notification()
        sent = [call.args[0] for call in self.mail_transport.call_args_list]
        self.assertTrue(sent)
        body = ''.join(part.get_payload(decode=True).decode() for message in sent for part in message.walk()
                       if part.get_content_type() == 'text/html')
        # Rendered in each recipient's language: the closet is the armari (ca), the armario (es), the closet (en).
        self.assertTrue(any(word in body for word in ('armari', 'armario', 'closet')), body[:200])
        self.assertEqual(len(sent), 2, 'the student and the family')

    # --- corrections --------------------------------------------------------------------------

    def test_correcting_before_the_emails_go_out_cancels_them(self):
        self._set(self.minor, 'not_stored')
        job = self._issues(self.minor).notification_id
        self._set(self.minor, 'stored', session=self.next_session)
        self.assertFalse(self._issues(self.minor))
        self.assertIn(job.state, ('cancelled', 'done'))
        self.assertEqual(self._line(self.minor).phone_state, 'stored')

    def test_correcting_after_the_emails_went_out_sends_a_rectification(self):
        self._set(self.minor, 'not_stored')
        original = self._issues(self.minor)
        original.send_notification()
        original.notification_id.sudo().state = 'done'
        self._set(self.minor, 'stored')
        rectification = self._issues(self.minor).filtered('rectification')
        self.assertEqual(len(rectification), 1)
        self.assertEqual(original.rectified_by, rectification)
        self.assertCountEqual(rectification.send_to.split('; '), [self.minor.student_email, self.family.email])

    def test_marking_not_stored_again_after_a_correction_notifies_again(self):
        self._set(self.minor, 'not_stored')
        self._set(self.minor, 'stored')
        self._set(self.minor, 'not_stored')
        self.assertEqual(len(self._issues(self.minor)), 1)

    # --- one line, two kinds of issue ---------------------------------------------------------

    def test_a_phone_issue_and_an_absence_issue_on_the_same_line_do_not_swallow_each_other(self):
        line = self._line(self.minor)
        line.status_id = self.env.ref('ems.attendance_status_delayed_severe')
        self.assertTrue(self._issues(self.minor, kind='attendance'))
        self._set(self.minor, 'not_stored')
        self.assertEqual(len(self._issues(self.minor, kind='attendance')), 1)
        self.assertEqual(len(self._issues(self.minor, kind='phone')), 1)

    def test_rectifying_the_phone_never_rectifies_the_absence(self):
        line = self._line(self.minor)
        line.status_id = self.env.ref('ems.attendance_status_delayed_severe')
        absence = self._issues(self.minor, kind='attendance')
        self._set(self.minor, 'not_stored')
        self._issues(self.minor).notification_id.sudo().state = 'done'
        self._set(self.minor, 'stored')
        self.assertFalse(absence.rectified_by)

    def test_the_tutor_summary_lists_the_phone_apart_and_never_as_a_whole_day(self):
        Issue = self.env['ems.attendance_issue_tutor']
        for session in (self.session, self.next_session):
            self._line(self.minor, session).status_id = self.env.ref('ems.attendance_status_delayed_severe')
        self._set(self.minor, 'not_stored')
        statuses = Issue._tutor_report_pending_statuses(self.tutor.ids)
        student_entry = Issue._tutor_report_days(statuses)[0]['students'][0]
        kinds = [line['status'].issue_kind for line in student_entry['lines']]
        self.assertCountEqual(kinds, ['attendance', 'phone'], "never joined to the consecutive absences")
        self.assertIsNone(student_entry['whole_day'])

    # --- what the interface hides, the server refuses ----------------------------------------

    def test_an_authorized_student_cannot_be_marked(self):
        for state in ('stored', 'not_stored'):
            with self.assertRaises(UserError):
                self._set(self.authorized, state)

    def test_a_student_of_another_level_cannot_be_marked(self):
        with self.assertRaises(UserError):
            self._set(self.elsewhere, 'stored')

    def test_an_absent_student_cannot_be_marked(self):
        self._line(self.second).status_id = self.env.ref('ems.attendance_status_miss')
        with self.assertRaises(UserError):
            self._set(self.second, 'stored')

    def test_a_student_removed_from_the_roll_call_cannot_be_marked(self):
        self._line(self.second).active = False
        with self.assertRaises(UserError):
            self._set(self.second, 'stored')

    def test_a_past_day_cannot_be_edited(self):
        yesterday = self._session(self.today - timedelta(days=1), 8.0, 9.0)
        with self.assertRaises(UserError):
            self._set(self.minor, 'stored', session=yesterday)

    def test_only_the_two_states_exist(self):
        with self.assertRaises(UserError):
            self._set(self.minor, 'whatever')

    def test_a_user_who_cannot_take_the_roll_call_is_refused(self):
        with self.assertRaises(AccessError):
            self._set(self.minor, 'stored', user=self.secretary_user)

    def test_any_teacher_may_mark_todays_class_of_a_colleague_as_on_guard_duty(self):
        self._set(self.minor, 'stored', user=self.other_user)
        self.assertEqual(self._line(self.minor).phone_state, 'stored')

    def test_no_context_key_opens_the_door(self):
        check = self.env['ems.student_phone_check'].with_user(self.secretary_user).with_context(
            force_su=True, ems_skip_family_notification=True, tracking_disable=True, mail_notrack=True)
        with self.assertRaises(AccessError):
            check.set_state(self._line(self.minor).id, 'stored')

    def test_the_marks_cannot_be_written_directly_by_a_teacher(self):
        check = self._set(self.minor, 'stored')
        with self.assertRaises(AccessError):
            check.with_user(self.teacher_user).write({'state': 'not_stored'})
        with self.assertRaises(AccessError):
            self.env['ems.student_phone_check'].with_user(self.teacher_user).create({
                'student_id': self.second.id, 'date': self.today, 'state': 'stored'})

    def test_the_administrator_may_mark_any_class(self):
        self.assertEqual(self._set(self.minor, 'stored', user=self.admin_user).state, 'stored')
