from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import as_modify_evaluation, create_role_employee, create_role_user, write_grade_analysis, start_board
from .test_grade_claim import build_claim_fixture


class TestGradeEvaluationAccess(TransactionCase):
    """Issue #956: who reads an evaluation board without taking part in it, and who does not. The
    group's own teachers are covered by test_minute_board and test_grade_subject."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.orientation = create_role_user(cls, 'orientation', 'test_eval_access_orientation', name='Access Orientation')
        cls.coexistence = create_role_user(cls, 'coexistence', 'test_eval_access_coexistence', name='Access Coexistence')
        write_grade_analysis(cls.grade_subject)
        as_modify_evaluation(cls.grade_subject.evaluation_id, cls.head_of_studies).write({'state': 'board'})
        cls.minute = cls.grade_subject.evaluation_id._ems_board_minutes()
        start_board(cls.grade_subject)
        cls.evaluation = cls.grade_subject.evaluation_id
        cls.board_line = cls.minute.board_student_ids.filtered(lambda line: line.student_id == cls.student)

    def _screen(self, user):
        return self.env['ems.grade_evaluation'].with_user(user).get_screen(self.evaluation.id)

    def _board_lines(self, user):
        # The very search of the students' view.
        return self.env['ems.minute.board.student'].with_user(user).search([
            ('minute_id.group_id', '=', self.group.id), ('minute_id.grade_round', '=', '1'),
            ('minute_id.board_is_current', '=', True)])

    def test_readers_see_the_whole_board_and_change_nothing(self):
        for user in (self.orientation, self.coexistence):
            with self.subTest(user=user.name):
                view = self._screen(user)
                self.assertEqual((view['mode'], view['readonly']), ('students', True))
                self.assertEqual(self.line1.with_user(user).score, 4)
                # What the board writes down: the minute's step and each student's line.
                data = self.env['ems.minute'].with_user(user).ems_board_session_data(self.group.id, '1')
                self.assertEqual((data['id'], data['can_edit']), (self.minute.id, False))
                self.assertEqual(self._board_lines(user), self.board_line)
                self.assertFalse(self.board_line.with_user(user).can_edit_line)
                with self.assertRaises(Exception):
                    self.line1.with_user(user).write({'score': 7})
                with self.assertRaises(AccessError):
                    self.minute.with_user(user).action_board_start_session()
                with self.assertRaises(AccessError):
                    self.board_line.with_user(user).write({'comments': 'x'})

    def test_a_teacher_unrelated_to_the_group_sees_nothing_of_it(self):
        user = self.other_teacher_user
        self.assertFalse(self.env['ems.grade_evaluation'].with_user(user).search([('id', '=', self.evaluation.id)]))
        # Nor through the screen's address.
        self.assertFalse(self._screen(user))
        self.assertFalse(self.env['ems.grade_subject_line'].with_user(user).search([('student_id', '=', self.student.id)]))
        self.assertFalse(self.env['ems.grade_outcome_line'].with_user(user).search([('student_id', '=', self.student.id)]))
        self.assertFalse(self.env['ems.minute'].with_user(user).search([('id', '=', self.minute.id)]))
        self.assertFalse(self.env['ems.minute'].with_user(user).ems_board_session_data(self.group.id, '1'))
        self.assertFalse(self._board_lines(user))


class TestGradeEvaluationChain(TransactionCase):
    """Issue #957: with the tutor away, whoever is above them guides the board."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
        director = create_role_user(cls, 'director', 'test_eval_chain_director', name='Chain Director')
        cls.env.company.director_id = create_role_employee(cls, director)
        # Not a teacher and nowhere in the hierarchy: still at the top of every permission.
        admin = create_role_user(cls, 'academic_admin', 'test_eval_chain_admin', name='Chain Admin')
        cls.chain = (cls.department_chief, cls.head_of_studies, director, admin)
        write_grade_analysis(cls.grade_subject)

    def _to_board(self):
        self.grade_subject.evaluation_id.sudo().write({'state': 'board'})
        return self.grade_subject.evaluation_id._ems_board_minutes().with_env(self.env)

    def _guide(self, user):
        """The whole board, as the evaluation screen does it."""
        minute = self._to_board().with_user(user)
        view = self.env['ems.grade_evaluation'].with_user(user).get_screen(self.grade_subject.evaluation_id.id)
        # Read only until the session starts, except for whoever manages the evaluations (issue #977).
        manages = self.env['ems.grade_subject'].with_user(user)._ems_user_manages_sessions()
        self.assertEqual((view['mode'], view['readonly']), ('students', not manages))
        minute.action_board_start_session()
        self.env.invalidate_all()
        view = self.env['ems.grade_evaluation'].with_user(user).get_screen(self.grade_subject.evaluation_id.id)
        self.assertEqual((view['mode'], view['readonly']), ('students', False))
        self.assertEqual(view['editable_states'][:2], ['open', 'board'])
        data = self.env['ems.minute'].with_user(user).ems_board_session_data(self.group.id, '1')
        self.assertEqual((data['id'], data['can_edit']), (minute.id, True))
        self.line2.with_user(user).write({'score': 6, 'is_scored': True})
        self.grade_subject.with_user(user).write({'analysis_improvements': 'Written by the chain'})
        line = minute.board_student_ids
        line.write({'comments': 'Seen without the tutor'})
        line.ems_mark_seen()
        minute.action_board_finish_session()
        self.assertEqual(self.grade_subject.state, 'ready')

    def test_the_tutors_chain_of_command_guides_the_board(self):
        for user in self.chain:
            with self.subTest(user=user.name), self.env.cr.savepoint() as savepoint:
                self._guide(user)
                savepoint.rollback()
                self.env.invalidate_all()

    def test_chiefs_outside_the_chain_do_not_guide_it(self):
        """Neither guides the board. Any Head of Studies still corrects its grades (issue #977)."""
        minute = self._to_board()
        for user in (self.other_department_chief, self.other_head_of_studies):
            with self.subTest(user=user.name):
                with self.assertRaises(AccessError):
                    minute.with_user(user).action_board_start_session()
        with self.assertRaises(Exception):
            self.line2.with_user(self.other_department_chief).write({'score': 6, 'is_scored': True})
        self.line2.with_user(self.other_head_of_studies).write({'score': 6, 'is_scored': True})
        self.assertEqual(self.line2.score, 6)
