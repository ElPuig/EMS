from datetime import date

from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user
from .test_erasmus_group_mobility import create_group_mobility_fixtures
from .test_erasmus_mobility import ErasmusMobilityCase, ErasmusStaffMobilityCase


@tagged('post_install', '-at_install')
class TestErasmusMobilityBoard(ErasmusMobilityCase):
    """Issue #1065 - "Mobilities", one screen: the lines the server gives."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ems.erasmus.mobility'].search([])._ems_set_state('cancelled')  # only the test's own (rolled back)
        cls.env.cr.execute("UPDATE ems_erasmus_group_mobility SET state = 'cancelled'")
        cls.env.invalidate_all()

    def _board(self, domain=None, user=None):
        board = self.env['ems.erasmus.mobility'].with_user(user or self.erasmus_user).ems_board(domain or [])
        return board, {section['key']: section for section in board['sections']}

    def test_the_students_by_the_month_they_leave(self):
        first, second = self._accepted()
        _board, sections = self._board()
        self.assertEqual(list(sections), ['no-dates', 'groups'])
        self.assertEqual(len(sections['no-dates']['rows']), 2)
        self.assertIn('2 students.', sections['no-dates']['summary'])
        # Getting its dates moves a mobility to its month by itself.
        first.write({'date_start': date(2027, 6, 14), 'date_end': date(2027, 6, 30)})
        _board, sections = self._board()
        self.assertEqual(list(sections), ['month-2027-06', 'no-dates', 'groups'])
        self.assertIn('June 2027', sections['month-2027-06']['title'])
        self.assertEqual([row['id'] for row in sections['month-2027-06']['rows']], first.ids)
        # The months in order, and the same month of another year apart.
        second.write({'date_start': date(2027, 3, 8), 'date_end': date(2027, 3, 30)})
        self.assertEqual(list(self._board()[1]), ['month-2027-03', 'month-2027-06', 'groups'])
        second.write({'date_start': date(2028, 6, 1), 'date_end': date(2028, 6, 30)})
        self.assertEqual(list(self._board()[1]), ['month-2027-06', 'month-2028-06', 'groups'])

    def test_whose_turn_each_one_is(self):
        first, second = self._accepted()
        self._destinations(1, 1, 1)
        self.call.action_open_destination_choice()
        rows = {row['id']: row for row in self._board()[1]['no-dates']['rows']}
        self.assertEqual({row['turn'] for row in rows.values()}, {'waiting'})
        self.assertIn('Choosing their destination.', self._board()[1]['no-dates']['summary'])
        self.assertIn('the participant', rows[first.id]['text'])
        first.action_choose_destination(self.call.destination_ids[:1])
        _board, sections = self._board()
        month = sections['month-2027-06']
        self.assertEqual((month['mine'], month['rows'][0]['text']), (1, first.with_user(self.erasmus_user).step_label))
        self.assertEqual(month['rows'][0]['place'], 'City 1, Germany')
        self.assertIn('1 is your turn.', month['summary'])
        # The Head of Studies only reads them: nothing is theirs.
        self.assertEqual(self._board(user=self.hos_user)[1]['month-2027-06']['mine'], 0)

    def test_the_search_and_the_finished_ones(self):
        first, second = self._accepted()
        finished = self._board()[0]['finished']
        second._ems_set_state('cancelled')
        board, sections = self._board()
        self.assertEqual(board['finished'], finished + 1, "Counted, never read one by one.")
        self.assertEqual([row['id'] for row in sections['no-dates']['rows']], first.ids)
        _board, sections = self._board([('id', '=', first.id)])
        self.assertEqual(list(sections), ['no-dates'], "A search is about people: no groups.")

    def test_the_groups_at_the_end(self):
        self.assertEqual(self._board()[1]['groups']['rows'], [])
        create_group_mobility_fixtures(self)
        rows = self._board()[1]['groups']['rows']
        self.assertEqual([(row['model'], row['id']) for row in rows], [('ems.erasmus.group.mobility', self.mobility.id)])

    def test_only_whoever_reads_the_paths(self):
        teacher = create_role_user(self, 'teacher', 'test_board_teacher')
        with self.assertRaises(AccessError):
            self._board(user=teacher)
        self.assertTrue(self._board()[0]['can_create_group'])
        self.assertFalse(self._board(user=self.hos_user)[0]['can_create_group'])

    def test_no_query_per_row(self):
        first, second = self._accepted()

        def queries(domain):
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self._board(domain)
            return self.env.cr.sql_log_count - before
        queries([('id', 'in', first.ids)])  # what the first call of the test loads once
        one = queries([('id', 'in', first.ids)])
        self.assertLessEqual(queries([('id', 'in', (first | second).ids)]), one + 1)


@tagged('post_install', '-at_install')
class TestErasmusMobilityBoardStaff(ErasmusStaffMobilityCase):

    def test_the_staff_apart_and_the_direction(self):
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        domain = [('id', '=', mobility.id)]
        Board = self.env['ems.erasmus.mobility']
        section = Board.with_user(self.erasmus_user).ems_board(domain)['sections'][0]
        self.assertEqual((section['key'], section['mine']), ('staff', 0))
        self.assertIn('1 waits for the Direction.', section['summary'])
        section = Board.with_user(self.director_user).ems_board(domain)['sections'][0]
        self.assertEqual(section['mine'], 1, "Validating it is the Director's.")


@tagged('post_install', '-at_install')
class TestErasmusMobilityBoardTour(HttpCase, ErasmusMobilityCase):

    def test_board_tour(self):
        first, second = self._accepted()
        create_group_mobility_fixtures(self)
        first.write({'date_start': date(2090, 6, 14), 'date_end': date(2090, 6, 30)})
        self.start_tour('/odoo/action-ems.action_erasmus_mobility', 'ems_erasmus_mobility_board',
                        login=self.erasmus_user.login)
