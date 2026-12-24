# -*- coding: utf-8 -*-
"""Issue #1065 - the evaluator's own list of interviews and mobility plans."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus_staff import ErasmusStaffCase
from .test_portal_erasmus import create_portal_erasmus_fixtures


class InterviewBoardCase:

    @classmethod
    def _setup_interviews(cls):
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.evaluator = create_role_user(cls, 'teacher', 'test_erasmus_board_evaluator')
        cls.other = create_role_user(cls, 'teacher', 'test_erasmus_board_other')
        cls.call.action_close()

    def _interview(self, name, minutes=-60, user=None):
        """An interview starting `minutes` from now, of a new admitted student."""
        student = self.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'birth_date': '2000-01-01'})
        application = self.env['ems.erasmus.application'].create({
            'call_id': self.call.id, 'partner_id': student.id, 'modality_id': self.call.modality_ids[:1].id})
        application.write({'state': 'admitted', 'interview_place': 'Room 2.04',
                           'interview_date': fields.Datetime.now() + timedelta(minutes=minutes)})
        return self.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': (user or self.evaluator).id})

    def _board(self, user=None, domain=None, model='ems.erasmus.interview'):
        self.env.flush_all()
        return self.env[model].with_user(user or self.evaluator).ems_score_board(domain or [])

    def _submit(self, interview):
        interview.sudo().write({name: '3' for name in interview._ems_criteria})
        interview.with_user(interview.evaluator_id).action_submit()


@tagged('post_install', '-at_install')
class TestErasmusScoreBoard(InterviewBoardCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_interviews()

    def test_counts_and_next(self):
        done = self._interview('Board A', minutes=-120)
        following = self._interview('Board B', minutes=-60)
        later = self._interview('Board C', minutes=600)
        self._submit(done)
        board = self._board()
        call = board['calls'][0]
        self.assertEqual(call['segments'], ['done', 'next', 'rest'])
        self.assertEqual(board['next_id'], following.id)
        self.assertEqual([line['id'] for line in call['lines']], [done.id, following.id, later.id])
        first, second, third = call['lines']
        self.assertTrue(first['points'] and first['status'] and not first['link'])
        self.assertTrue(second['link'] and not second['status'] and not second['points'])
        self.assertTrue(third['status'] and not third['link'], "Not started yet: it says so")
        self.assertTrue(board['button'])
        self.assertFalse(board['all_done'])

    def test_not_started_is_never_next(self):
        self._interview('Board later', minutes=600)
        board = self._board()
        self.assertFalse(board['next_id'] or board['button'] or board['all_done'])
        self.assertEqual(board['calls'][0]['segments'], ['rest'])

    def test_all_done_and_search_keeps_the_progress(self):
        first, second = self._interview('Board A'), self._interview('Board B')
        self._submit(first)
        self._submit(second)
        board = self._board(domain=[('partner_id.name', '=', 'Board A')])
        self.assertTrue(board['all_done'])
        self.assertFalse(board['button'])
        self.assertEqual([line['id'] for line in board['calls'][0]['lines']], [first.id])
        self.assertEqual(board['calls'][0]['segments'], ['done', 'done'])

    def test_each_evaluator_sees_only_their_own(self):
        mine = self._interview('Board mine')
        theirs = self._interview('Board theirs', user=self.other)
        self._submit(theirs)
        self.assertEqual(self._board()['ids'], [mine.id])
        self.assertEqual(self._board(self.other)['ids'], [theirs.id])
        self.assertEqual(self._board(domain=[('evaluator_id', '=', self.other.id)])['calls'][0]['lines'], [])

    def test_constant_queries(self):
        def count():
            self.env.flush_all()
            self.env.invalidate_all()
            start = self.env.cr.sql_log_count
            self.env['ems.erasmus.interview'].with_user(self.evaluator).ems_score_board([])
            return self.env.cr.sql_log_count - start
        self._submit(self._interview('Board A'))
        self._interview('Board B')
        count()
        few = count()
        for index in range(10):
            interview = self._interview(f'Board extra {index}', minutes=-30 if index % 2 else 600)
            if index % 2:
                self._submit(interview)
        count()  # assigning evaluations clears Odoo's own caches (groups): warm them again
        self.assertEqual(count(), few)


@tagged('post_install', '-at_install')
class TestErasmusScoreBoardPlans(ErasmusStaffCase):

    def test_plan_ratings(self):
        first, second = self._admitted(0), self._admitted(1)
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        Rating = self.env['ems.erasmus.plan_rating'].with_user(self.panel_teacher)
        mine = Rating.search([('evaluator_id', '=', self.panel_teacher.id)])
        self.assertEqual(len(mine), 2)
        board = Rating.ems_score_board([])
        self.assertEqual((board['next_id'], board['ids']), (mine[0].id, mine.ids))
        self.assertEqual(board['calls'][0]['segments'], ['next', 'rest'])
        mine[0].write({'concreteness': '1', 'relevance': '1', 'activity_kind': '0.5'})
        mine[0].action_submit()
        board = Rating.ems_score_board([])
        line = board['calls'][0]['lines'][0]
        self.assertIn('2', line['points'])
        self.assertEqual(board['next_id'], mine[1].id)
        self.assertNotIn(self.panel_teacher.id, (first | second).sudo().plan_rating_ids.filtered(
            lambda rating: rating.id not in board['ids']).evaluator_id.ids)

        def count():
            self.env.flush_all()
            self.env.invalidate_all()
            start = self.env.cr.sql_log_count
            Rating.ems_score_board([])
            return self.env.cr.sql_log_count - start
        count()
        two = count()
        mine[1].sudo().write({'evaluator_id': False, 'abstention_reason': 'x'})
        count()  # the group sync clears Odoo's own caches
        self.assertLessEqual(count(), two)


@tagged('post_install', '-at_install')
class TestErasmusScoreBoardTour(InterviewBoardCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_interviews()

    def test_score_board_tour(self):
        self._submit(self._interview('Board Alpha', minutes=-120))
        self._interview('Board Beta')
        self.start_tour('/odoo/action-ems.action_erasmus_pending', 'ems_erasmus_score_board',
                        login='test_erasmus_board_evaluator')
