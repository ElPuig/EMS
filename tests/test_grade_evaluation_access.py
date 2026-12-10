from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestGradeEvaluationAccess(TransactionCase):
    """Issue #956: who reads an evaluation board without taking part in it, and who does not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.orientation = create_role_user(cls, 'orientation', 'test_eval_access_orientation', name='Access Orientation')
        cls.coexistence = create_role_user(cls, 'coexistence', 'test_eval_access_coexistence', name='Access Coexistence')
        cls.group_teacher = create_role_user(cls, 'teacher', 'test_eval_access_teacher', name='Access Group Teacher')
        cls.env['ems.teaching'].create({
            'teacher_id': create_role_employee(cls, cls.group_teacher).id,
            'group_id': cls.group.id, 'subject_id': cls.subject.id})
        write_grade_analysis(cls.grade_subject)
        cls.grade_subject.with_user(cls.head_of_studies).write({'state': 'board'})
        cls.minute = cls.grade_subject._ems_board_minutes()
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
        for user in (self.orientation, self.coexistence, self.group_teacher):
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
        self.assertFalse(self.env['ems.minute'].with_user(user).ems_board_session_data(self.group.id, '1'))
        self.assertFalse(self._board_lines(user))
