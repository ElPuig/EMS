# -*- coding: utf-8 -*-
"""Issue #1065 - a call's applications in tabs ("To review", "Waiting", "Ready") and the one button
that admits the ready ones."""
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import create_erasmus_fixtures, upload
from .test_erasmus_staff import create_staff_call_fixtures


class BoardCase:
    """Applications of the test students' call, in each tab."""

    def _student(self, name, **values):
        return self.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'birth_date': '2000-01-01', **values})

    def _application(self, name, valid=(), pending=(), returned=(), submit=True, **values):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.call, self._student(name, **values))
        required = application.document_ids.filtered('is_required').call_document_id
        for document in required:
            if document not in valid + pending + returned:
                valid += (document,)
        for document in valid + pending + returned:
            upload(application, document)
        if submit:
            application.action_submit()
        lines = application.document_ids
        lines.filtered(lambda line: line.call_document_id in valid).review_state = 'valid'
        lines.filtered(lambda line: line.call_document_id in returned).review_state = 'needs_change'
        return application

    def _board(self, user=None):
        Application = self.env['ems.erasmus.application']
        return Application.with_user(user or self.erasmus_user).ems_review_board(self.call.id)


@tagged('post_install', '-at_install')
class TestErasmusApplicationBoard(BoardCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mail_transport = mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def _groups(self):
        board = self._board()
        return {name: set(board[name]) for name in ('review', 'waiting', 'ready')}

    def test_each_application_is_in_one_tab(self):
        review = self._application('Board Review', pending=(self.cv,))
        waiting = self._application('Board Waiting', returned=(self.cv,))
        ready = self._application('Board Ready')
        draft = self._application('Board Draft', submit=False)
        admitted = self._application('Board Admitted')
        admitted.action_admit()
        excluded = self._application('Board Excluded', pending=(self.cv,))
        excluded.exclusion_reason = 'Test'
        excluded.action_exclude()
        self.assertEqual(self._groups(), {'review': {review.id}, 'waiting': {waiting.id}, 'ready': {ready.id}})
        board = self._board()
        self.assertEqual(board['total'], 6)
        self.assertEqual((draft + admitted + excluded).mapped('review_group'), [False] * 3)
        Application = self.env['ems.erasmus.application']
        self.assertEqual(Application.search([('call_id', '=', self.call.id), ('review_group', '=', 'ready')]), ready)

    def test_an_optional_document_not_delivered_is_not_missing(self):
        application = self._application('Board Optional')
        self.assertEqual(application.document_ids.filtered(
            lambda line: line.call_document_id == self.certificate).file_state, 'optional')
        self.assertFalse(application.document_ids.filtered(lambda line: line.is_required and not line.attachment_ids))
        self.assertEqual(application.review_group, 'ready')

    def test_a_minor_without_family_authorization_waits(self):
        adult = self._application('Board Adult')
        minor = self._application('Board Minor', returned=(self.authorization,), birth_date='2012-01-01')
        self.assertEqual(adult.review_group, 'ready')
        self.assertEqual(minor.review_group, 'waiting')

    def test_no_longer_eligible_is_for_the_team(self):
        application = self._application('Board Gone')
        application.partner_id.main_group_id = False
        self.assertEqual(application.review_group, 'review')

    def test_after_closing_the_corrections_are_the_teams_turn_until_requested(self):
        application = self._application('Board Closed', returned=(self.cv,))
        self.assertEqual(application.review_group, 'waiting')
        self.call.action_close()
        application.invalidate_recordset()
        self.assertEqual(application.review_group, 'review')
        application.action_request_subsanation()
        application.invalidate_recordset()
        self.assertEqual(application.review_group, 'waiting')

    def test_admit_ready_admits_only_the_ready_ones(self):
        ready = self._application('Board Ready')
        review = self._application('Board Review', pending=(self.cv,))
        reader = create_role_user(self, 'head_of_studies', 'test_board_hos')
        self.assertFalse(self._board(reader)['can_admit'])
        Application = self.env['ems.erasmus.application']
        with self.assertRaises(AccessError):
            Application.with_user(reader).ems_admit_ready(self.call.id)
        # A forged context changes neither the set nor who may.
        Application.with_user(self.erasmus_user).with_context(active_ids=review.ids).ems_admit_ready(self.call.id)
        self.assertEqual(ready.state, 'admitted')
        self.assertEqual(review.state, 'submitted')

    def test_constant_queries(self):
        def queries():
            self.env.flush_all()
            self.env.invalidate_all()
            start = self.env.cr.sql_log_count
            board = self._board()
            records = self.env['ems.erasmus.application'].with_user(self.erasmus_user).search(
                [('call_id', '=', self.call.id)])
            records.mapped('review_summary')
            return self.env.cr.sql_log_count - start
        for index in range(2):
            self._application(f'Board few {index}', pending=(self.cv,))
        queries()
        few = queries()
        for index in range(8):
            self._application(f'Board many {index}', pending=(self.cv,))
        self.assertLessEqual(queries(), few + 2)

    def test_the_call_opens_on_the_first_tab_with_something(self):
        def defaults():
            action = self.call.with_user(self.erasmus_user).action_view_applications()
            return [key for key in action['context'] if key.startswith('search_default_tab_')]
        self.assertEqual(defaults(), [])
        self._application('Board Waiting', returned=(self.cv,))
        self.assertEqual(defaults(), ['search_default_tab_waiting'])
        self._application('Board Ready')
        self.assertEqual(defaults(), ['search_default_tab_ready'])
        self._application('Board Review', pending=(self.cv,))
        self.assertEqual(defaults(), ['search_default_tab_review'])


@tagged('post_install', '-at_install')
class TestErasmusApplicationBoardStaff(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)

    def test_a_staff_call(self):
        Application = self.env['ems.erasmus.application']
        application = Application._ems_portal_get_or_create(self.staff_call, self.staff_users[0].partner_id)
        for line in application.document_ids.filtered('is_required'):
            upload(application, line.call_document_id)
        application.sudo().state = 'submitted'
        self.assertEqual(application.review_group, 'review')
        application.document_ids.filtered('attachment_ids').review_state = 'valid'
        application.invalidate_recordset()
        self.assertEqual(application.review_group, 'ready')
        self.assertEqual(application.review_summary, 'Ready to admit')


@tagged('post_install', '-at_install')
class TestErasmusApplicationBoardTour(BoardCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def test_board_tour(self):
        technician = create_role_user(self, 'erasmus', 'test_board_tour_technician')
        technician.lang = 'en_US'
        first = self._application('Board Alpha', pending=(self.cv,))
        second = self._application('Board Beta', pending=(self.cv,))
        ready = self._application('Board Gamma')
        action = self.call.with_user(technician).action_view_applications()
        self.assertIn('search_default_tab_review', action['context'])
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_application_board',
                        login=technician.login)
        self.assertEqual(ready.state, 'admitted')
        self.assertEqual((first + second).mapped('state'), ['submitted', 'submitted'])
