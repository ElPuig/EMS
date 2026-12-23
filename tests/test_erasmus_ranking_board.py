# -*- coding: utf-8 -*-
"""Issue #1065 - a call's ranking as tabs per modality and one line per application."""
from unittest.mock import patch

from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email
from .test_erasmus import create_erasmus_fixtures
from .test_erasmus_application_board import BoardCase
from .test_erasmus_staff import create_staff_call_fixtures


class RankingCase(BoardCase):

    def _at_the_provisional_step(self):
        """The call's path at its provisional resolution: every step before it has its own tests."""
        Call = type(self.env['ems.erasmus.call'])
        current_steps = Call._ems_current_steps

        def at_provisional(calls):
            return {call: (steps, {**next(step for step in steps if step['key'] == 'provisional'), 'state': 'now',
                                   'action': 'action_ems_open_provisional'})
                    for call, (steps, _current) in current_steps(calls).items()}
        return patch.object(Call, '_ems_current_steps', at_provisional)

    def _ranked(self, name, score, modality=None, **values):
        application = self._application(name)
        application.sudo().write({'state': 'admitted', 'score_a': score, 'score_b': 0, 'score_c': 0,
                                  'score_d': 0, 'score_e': 0, 'score_f': 0,
                                  'modality_id': (modality or self.application_modality).id, **values})
        application.sudo().score_complete = True
        return application

    def _setup_call(self):
        self.application_modality = self.call.modality_ids.sorted('sequence')[:1]
        self.other_modality = self.env['ems.erasmus.call.modality'].create(
            {'call_id': self.call.id, 'name': 'Other modality', 'places': 3, 'sequence': 99})
        self.application_modality.places = 2
        self.call.min_score = 0

    def _settle(self, applications):
        """Scores are stored computes over data these tests do not build: written, then ranked."""
        self.call.state = 'closed'
        self.env.flush_all()
        for application in applications:
            self.env.cr.execute("UPDATE ems_erasmus_application SET score_total = %s, score_complete = %s, is_eligible = %s "
                                "WHERE id = %s", (application[1], application[2], application[2], application[0].id))
        self.env.invalidate_all()
        records = self.env['ems.erasmus.application'].browse([application[0].id for application in applications])
        self.env.add_to_compute(records._fields['rank'], records)
        self.env.add_to_compute(records._fields['needs_draw'], records)
        records.mapped('rank')
        self.env.flush_all()
        return records


@tagged('post_install', '-at_install')
class TestErasmusRankingBoard(RankingCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def setUp(self):
        super().setUp()
        self._setup_call()

    def _lines(self, rows, modality=None):
        applications = [(self._ranked(f'Rank {index} {score}', 0, modality), score, complete)
                        for index, (score, complete) in enumerate(rows)]
        return self._settle(applications).with_user(self.erasmus_user)

    def test_the_places_line_and_the_results(self):
        records = self._lines([(80, True), (70, True), (60, True)])
        self.assertEqual(records.mapped('rank'), [1, 2, 3])
        self.assertEqual(records.mapped('ranking_line_result'),
                         ['Among the places', 'Among the places', 'Reserve'])
        self.assertEqual(records.mapped('ranking_places_line'), [False, 'Up to here, the 2 places', False])

    def test_a_tie_across_the_last_place(self):
        records = self._lines([(80, True), (70, True), (70, True)])
        self.assertEqual(records.mapped('ranking_line_result'), ['Among the places', 'Tie', 'Tie'])
        self.assertEqual(records.mapped('ranking_places_line'), [False] * 3)

    def test_an_incomplete_score(self):
        records = self._lines([(80, True), (70, False)])
        self.assertEqual(records.mapped('ranking_line_result'), ['Admitted', 'Score incomplete'])
        self.assertEqual(records.mapped('ranking_places_line'), [False] * 2)

    def test_modalities_are_never_mixed(self):
        first = self._lines([(80, True), (70, True)])
        self.call.state = 'published'
        other = self._lines([(90, True)], self.other_modality)
        self.assertEqual(other.rank, 1)
        self.assertEqual(first.mapped('rank'), [1, 2])
        board = self._board_ranking()
        self.assertEqual([(tab['id'], tab['count']) for tab in board['tabs']],
                         [(self.application_modality.id, 2), (self.other_modality.id, 1)])

    def test_one_modality_has_no_tabs(self):
        self._lines([(80, True)])
        self.assertEqual(self._board_ranking()['tabs'], [])

    def test_the_button_is_the_calls_next_step(self):
        self._lines([(80, True)])
        # Admission is not done yet: the path does not offer it.
        self.assertFalse(self._board_ranking()['can_prepare'])
        with self._at_the_provisional_step():
            self.env.invalidate_all()
            self.assertTrue(self._board_ranking()['can_prepare'])
            self.env.invalidate_all()
            self.assertFalse(self._board_ranking(self.hos_user)['can_prepare'])

    def test_constant_queries(self):
        def count(records):
            self.env.invalidate_all()
            start = self.env.cr.sql_log_count
            records.with_user(self.erasmus_user).web_read({name: {} for name in (
                'rank', 'ranking_group', 'score_total', 'scores_hidden', 'ranking_line_result',
                'ranking_line_in', 'ranking_places_line')})
            return self.env.cr.sql_log_count - start
        records = self._lines([(90 - index, True) for index in range(12)]).sudo(False)
        count(records[:2])
        self.assertEqual(count(records[:2]), count(records))

    def _board_ranking(self, user=None):
        return self.env['ems.erasmus.application'].with_user(user or self.erasmus_user).ems_ranking_board(self.call.id)


@tagged('post_install', '-at_install')
class TestErasmusRankingBoardStaff(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)

    def test_a_staff_call_has_no_tabs_and_keeps_scores_hidden(self):
        Application = self.env['ems.erasmus.application']
        application = Application._ems_portal_get_or_create(self.staff_call, self.staff_users[0].partner_id)
        application.sudo().state = 'admitted'
        board = Application.with_user(self.hos_user).ems_ranking_board(self.staff_call.id)
        self.assertEqual(board, {'tabs': [], 'can_prepare': False})
        line = application.with_user(self.hos_user)
        self.assertTrue(line.scores_hidden)
        self.assertEqual(line.ranking_line_result, 'Score incomplete')
        self.assertFalse(line.ranking_group)
        action = self.staff_call.action_view_ranking()
        self.assertEqual([mode for _view, mode in action['views']], ['kanban', 'list', 'form'])


@tagged('post_install', '-at_install')
class TestErasmusRankingBoardTour(RankingCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)

    def test_ranking_tour(self):
        self._setup_call()
        technician = create_role_user(self, 'erasmus', 'test_ranking_tour_technician')
        technician.lang = 'en_US'
        rows = [(self._ranked(f'Rank {name}', 0, modality), score, True) for name, score, modality in (
            ('Alpha', 80, None), ('Beta', 70, None), ('Gamma', 60, None), ('Delta', 90, self.other_modality))]
        self._settle(rows)
        with self._at_the_provisional_step():
            self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_ranking_board',
                            login=technician.login)
