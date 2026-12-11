from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from .common import mock_outgoing_email, next_student_id, shift_ems_clock
from .test_erasmus import create_erasmus_fixtures, upload


@tagged('post_install', '-at_install')
class TestErasmusCorrections(TransactionCase):
    """Issue #979 - corrections that reach the applicant: one request for the whole call after
    closing, with one deadline for everybody (`subsanation_days` school days)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.now = shift_ems_clock(cls)
        create_erasmus_fixtures(cls)
        cls.today = cls.now.date()
        cls.utils = cls.env['ems.datetime_utils']
        # The centre's holidays and breaks of the dev database stay out of the dates checked here.
        cls.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('date_from', '<', fields.Datetime.to_string(cls.now + timedelta(days=40))),
            ('date_to', '>', fields.Datetime.to_string(cls.now - timedelta(days=2)))]).unlink()
        cls.other = cls.env['res.partner'].create({
            'name': 'Erasmus Corrections Other', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'birth_date': '2000-01-01',
            'email': 'erasmus.other@example.com', 'student_email': 'erasmus.other@example.com'})

    # --- helpers ------------------------------------------------------------------------------

    def _submitted(self, partner):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, partner)
        upload(application, self.cv)
        application.action_submit()
        return application

    def _line(self, application, call_document):
        return application.document_ids.filtered(lambda line: line.call_document_id == call_document)

    def _needs_change(self, application, comment='The photo is missing'):
        line = self._line(application, self.cv)
        line.write({'review_comment': comment})
        line.action_mark_needs_change()
        return line

    def _school_day_deadline(self, count, holidays=()):
        """`count` school days after today (weekends and `holidays` skipped), at 14:00 in the centre,
        as Odoo stores it: worked out here, apart from the code under test."""
        day, seen = self.today, 0
        while seen < count:
            day += timedelta(days=1)
            if day.weekday() < 5 and day not in holidays:
                seen += 1
        return self.utils.datetime_to_odoo(self.utils.time_float_to_utc_datetime(day, 14.0))

    def _holiday(self, day):
        self.env['resource.calendar.leaves'].create({
            'name': 'Test corrections holiday',
            'date_from': self.utils.datetime_to_odoo(self.utils.time_float_to_utc_datetime(day, 0.0)),
            'date_to': self.utils.datetime_to_odoo(self.utils.time_float_to_utc_datetime(day, 23.99))})

    def _next_weekday(self):
        day = self.today + timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        return day

    # --- B2: one request for the whole call ---------------------------------------------------

    def test_a_new_call_gives_three_school_days_by_default(self):
        self.assertEqual(self.call.subsanation_days, 3)

    def test_the_call_asks_for_the_corrections_of_every_application_with_documents_to_correct(self):
        """`subsanation_days` school days from today, a holiday skipped; only the applications with
        documents to correct get the email, and the deadline is kept on the call."""
        to_correct, fine = self._submitted(self.student), self._submitted(self.other)
        self._needs_change(to_correct)
        self._line(fine, self.cv).action_mark_valid()
        self.call.action_close()
        holiday = self._next_weekday()
        self._holiday(holiday)
        self.call.with_user(self.erasmus_user).action_request_subsanation()
        self.assertEqual(self.call.subsanation_deadline, self._school_day_deadline(3, {holiday}))
        self.assertEqual(to_correct.state, 'subsanation')
        self.assertEqual(fine.state, 'submitted')
        self.assertTrue(self._line(to_correct, self.cv).correction_requested)

    def test_the_number_of_days_comes_from_the_call(self):
        self._needs_change(self._submitted(self.student))
        self.call.action_close()
        self.call.subsanation_days = 5
        self.call.action_request_subsanation()
        self.assertEqual(self.call.subsanation_deadline, self._school_day_deadline(5))

    def test_the_call_reuses_a_deadline_still_to_come(self):
        first, later = self._submitted(self.student), self._submitted(self.other)
        self._needs_change(first)
        self.call.action_close()
        self.call.action_request_subsanation()
        deadline = self.call.subsanation_deadline
        self._needs_change(later)
        self.call.subsanation_days = 10
        self.call.action_request_subsanation()
        self.assertEqual(self.call.subsanation_deadline, deadline, "Nobody gets a deadline of their own.")
        self.assertEqual(later.state, 'subsanation')

    def test_the_call_asks_for_nothing_without_documents_to_correct(self):
        self._line(self._submitted(self.student), self.cv).action_mark_valid()
        self.call.action_close()
        with self.assertRaises(UserError):
            self.call.action_request_subsanation()
        self.assertFalse(self.call.subsanation_deadline, "No deadline set for nobody.")

    def test_no_corrections_are_asked_for_while_the_call_is_open(self):
        """While the applications are open the applicant corrects from the portal (issue #979)."""
        application = self._submitted(self.student)
        self._needs_change(application)
        with self.assertRaises(UserError):
            application.action_request_subsanation()
        with self.assertRaises(UserError):
            self.call.action_request_subsanation()
        self.assertEqual(application.state, 'submitted')
        self.assertFalse(self.call.subsanation_deadline)

    def test_the_form_fixes_the_deadline_on_the_call_or_reuses_it(self):
        first, later = self._submitted(self.student), self._submitted(self.other)
        self._needs_change(first)
        self._needs_change(later)
        self.call.action_close()
        first.with_user(self.erasmus_user).action_request_subsanation()
        deadline = self._school_day_deadline(3)
        self.assertEqual(self.call.subsanation_deadline, deadline, "Without one, worked out and kept on the call.")
        self.call.subsanation_days = 10
        later.with_user(self.erasmus_user).action_request_subsanation()
        self.assertEqual(self.call.subsanation_deadline, deadline, "One still to come is not changed.")

    def test_a_deadline_already_past_is_worked_out_again(self):
        application = self._submitted(self.student)
        self._needs_change(application)
        self.call.action_close()
        self.call.subsanation_deadline = fields.Datetime.now() - timedelta(hours=1)
        application.action_request_subsanation()
        self.assertEqual(self.call.subsanation_deadline, self._school_day_deadline(3))

    def test_the_list_asks_for_what_it_can_and_says_why_not_the_rest(self):
        to_correct, fine = self._submitted(self.student), self._submitted(self.other)
        self._needs_change(to_correct)
        self._line(fine, self.cv).action_mark_valid()
        self.call.action_close()
        future = self._school_day_deadline(6)
        self.call.subsanation_deadline = future
        result = (to_correct | fine).with_user(self.erasmus_user).action_request_subsanation_bulk()
        self.assertEqual(self.call.subsanation_deadline, future, "The deadline in force is kept.")
        self.assertEqual((to_correct.state, fine.state), ('subsanation', 'submitted'))
        message = result['params']['message']
        self.assertIn(self.other.name, message, "Says why it was not asked for.")
        self.assertEqual(result['params']['type'], 'warning')
