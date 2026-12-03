from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user
from .test_grade_claim import build_claim_fixture


class TestGradeCoTeaching(TransactionCase):
    """Issue #917: every teacher of a subject in a group shares its one evaluation session, with the
    same rights as the teacher the session carries."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.co_user = create_role_user(cls, 'teacher', 'test_co_teacher', name='Co Teacher')
        cls.co_teacher = create_role_employee(cls, cls.co_user)
        cls.substitute_user = create_role_user(cls, 'teacher', 'test_co_substitute', name='Co Substitute')
        cls.substitute = create_role_employee(cls, cls.substitute_user, substitute_of_id=cls.co_teacher.id)
        cls.teachings = cls.env['ems.teaching'].create([
            {'teacher_id': teacher.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id}
            for teacher in (cls.teacher, cls.co_teacher)])
        cls.subject_line = cls.grade_session.grade_subject_line_ids

    def _reads(self, user):
        return self.env['ems.grade_session'].with_user(user).search([('id', '=', self.grade_session.id)])

    def test_every_teacher_of_the_subject_is_listed(self):
        self.assertEqual(self.grade_session.teaching_teacher_ids, self.teacher | self.co_teacher)
        self.assertEqual(self.grade_session.teaching_user_ids,
                         self.teacher_user | self.co_user | self.substitute_user)

    def test_co_teacher_and_substitute_grade_the_session(self):
        for user, score in ((self.co_user, 7), (self.substitute_user, 8)):
            self.assertTrue(self._reads(user))
            session = self.grade_session.with_user(user)
            self.assertTrue(session.can_edit)
            self.line2.with_user(user).write({'score': score, 'is_scored': True})
            self.subject_line.with_user(user).write({'notes': f'by {user.login}'})
            self.assertEqual(self.line2.score, score)

    def test_a_teacher_of_another_group_gets_nothing(self):
        other_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        self.env['ems.teaching'].create({
            'teacher_id': self.other_teacher_user.employee_id.id, 'group_id': other_group.id,
            'subject_id': self.subject.id})
        self.assertFalse(self._reads(self.other_teacher_user))
        with self.assertRaises(AccessError):
            self.line2.with_user(self.other_teacher_user).write({'score': 9, 'is_scored': True})

    def test_the_access_ends_with_the_teaching(self):
        self.teachings.filtered(lambda teaching: teaching.teacher_id == self.co_teacher).action_archive()
        self.assertFalse(self._reads(self.co_user))
        self.assertTrue(self._reads(self.teacher_user))

    def test_found_by_the_name_of_any_of_its_teachers(self):
        found = self.env['ems.grade_session'].search([('teaching_teacher_ids', 'ilike', self.co_teacher.name)])
        self.assertIn(self.grade_session, found)

    def test_co_teacher_answers_the_claims(self):
        self.grade_session.state = 'published'
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out a project')
        self.assertEqual(claim._ems_answer_users(), self.teacher_user | self.co_user | self.substitute_user)
        self.assertTrue(claim.with_user(self.co_user).can_answer)
        claim.with_user(self.co_user).ems_accept(6)
        self.assertEqual(claim.state, 'accepted')
