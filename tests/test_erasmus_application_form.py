# -*- coding: utf-8 -*-
"""Issue #1065 - an application's form: what comes now in one sentence with at most one button, its
documents answered from their lines, and the rest folded."""
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email
from .test_erasmus import create_erasmus_fixtures
from .test_erasmus_application_board import BoardCase
from .test_erasmus_staff import create_staff_call_fixtures


@tagged('post_install', '-at_install')
class TestErasmusApplicationForm(BoardCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def _now(self, application, user=None):
        application.invalidate_recordset()
        record = application.with_user(user or self.erasmus_user).with_context(lang='en_US')
        return record.now_title, record.now_text, record.now_action

    def test_the_sentence_of_each_situation(self):
        review = self._application('Form Review', pending=(self.cv,))
        self.assertEqual(self._now(review), (
            "Review 1 document", "When it is valid, the application will be ready to admit.", False))
        owing = self._application('Form Owing', pending=(self.cv,), returned=(self.authorization,),
                                  birth_date='2012-01-01')
        self.assertEqual(self._now(owing)[1], "The applicant also has documents to correct or hand in.")
        waiting = self._application('Form Waiting', returned=(self.cv,))
        self.assertEqual(self._now(waiting), ("Waiting for the applicant", "1 document to correct or hand in.", False))
        ready = self._application('Form Ready')
        self.assertEqual(self._now(ready), ("Ready to admit", "Nothing stops its admission.", 'admit'))
        ready.action_admit()
        self.assertEqual(self._now(ready), ("Admitted", "Next: the interview and the scoring.", False))
        draft = self._application('Form Draft', submit=False)
        self.assertEqual(self._now(draft), ("Draft", False, False))

    def test_the_sentence_with_several_documents_and_the_checked_state(self):
        application = self._application('Form Several', pending=(self.cv, self.authorization), birth_date='2012-01-01')
        self.assertEqual(self._now(application)[1], "When they are valid, the application will be ready to admit.")
        line = application.document_ids.filtered(lambda line: line.call_document_id == self.cv)
        self.assertEqual(line.check_state, 'to_review')
        line.with_user(self.erasmus_user).action_mark_valid()
        self.assertEqual((line.check_state, line.file_state), ('valid', 'complete'))

    def test_after_closing_the_corrections_are_the_button(self):
        application = self._application('Form Closed', returned=(self.cv,))
        self.call.action_close()
        self.assertEqual(self._now(application)[::2], ("Request the corrections", 'corrections'))

    def test_validating_from_the_line_makes_it_ready(self):
        application = self._application('Form Valid', pending=(self.cv,))
        line = application.document_ids.filtered(lambda line: line.call_document_id == self.cv)
        line.with_user(self.erasmus_user).action_mark_valid()
        self.assertEqual(self._now(application)[0], "Ready to admit")
        line.with_user(self.erasmus_user).action_mark_needs_change()
        self.assertEqual(self._now(application)[0], "Waiting for the applicant")

    def test_whoever_does_not_manage_only_reads_the_state(self):
        application = self._application('Form Reader', pending=(self.cv,))
        reader = create_role_user(self, 'head_of_studies', 'test_form_hos')
        title, text, action = self._now(application, reader)
        self.assertEqual((title, text, action), ("Submitted", False, False))

    def test_header_and_folded_lines(self):
        application = self._application('Form Minor', birth_date='2012-01-01')
        application.image_consent = True
        record = application.with_user(self.erasmus_user).with_context(lang='en_US')
        self.assertIn(self.group.name, record.header_line)
        self.assertIn("Under 18", record.header_line)
        self.assertEqual((record.details_summary, record.conduct_summary),
                         ("Image consent: yes", "No warnings this course"))


@tagged('post_install', '-at_install')
class TestErasmusApplicationFormStaff(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)

    def test_a_staff_application(self):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id).with_context(lang='en_US')
        self.assertEqual(application.header_line, self.staff_call.name)
        self.assertFalse(application.conduct_summary)


@tagged('post_install', '-at_install')
class TestErasmusApplicationFormTour(BoardCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def test_application_form_tour(self):
        technician = create_role_user(self, 'erasmus', 'test_form_tour_technician')
        technician.lang = 'en_US'
        first = self._application('Form Alpha', pending=(self.cv,))
        second = self._application('Form Beta', pending=(self.cv,))
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_application_form',
                        login=technician.login)
        self.assertEqual(first.state, 'admitted')
        self.assertEqual(second.state, 'submitted')
        self.assertEqual(second.review_group, 'waiting')
