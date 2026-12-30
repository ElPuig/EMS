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
        cls.subject_line = cls.grade_subject.grade_subject_line_ids

    def _reads(self, user):
        return self.env['ems.grade_subject'].with_user(user).search([('id', '=', self.grade_subject.id)])

    def test_every_teacher_of_the_subject_is_listed(self):
        self.assertEqual(self.grade_subject.teaching_teacher_ids, self.teacher | self.co_teacher)
        self.assertEqual(self.grade_subject.teaching_user_ids,
                         self.teacher_user | self.co_user | self.substitute_user)

    def test_teacher_names_read_without_employee_rights(self):
        # Issue #1014: the tutors' view names every teacher of the session, for users who cannot
        # read employees (a plain teacher here).
        names = ', '.join((self.teacher | self.co_teacher).sorted('name').mapped('name'))
        self.assertEqual(self.grade_subject.with_user(self.co_user).teacher_names, names)
        self.assertEqual(self.subject_line.with_user(self.co_user).teacher_names, names)

    def test_co_teacher_and_substitute_grade_the_session(self):
        for user, score in ((self.co_user, 7), (self.substitute_user, 8)):
            self.assertTrue(self._reads(user))
            session = self.grade_subject.with_user(user)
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
        found = self.env['ems.grade_subject'].search([('teaching_teacher_ids', 'ilike', self.co_teacher.name)])
        self.assertIn(self.grade_subject, found)

    def test_co_teacher_answers_the_claims(self):
        self.grade_subject.evaluation_id.state = 'published'
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out a project')
        self.assertEqual(claim._ems_answer_users(), self.teacher_user | self.co_user | self.substitute_user)
        self.assertTrue(claim.with_user(self.co_user).can_answer)
        claim.with_user(self.co_user).ems_accept(6)
        self.assertEqual(claim.state, 'accepted')


class TestGradeSimultaneousEdit(TransactionCase):
    """Issue #917: a grade somebody else changed since the screen was loaded is never overwritten
    without asking."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.Session = cls.env['ems.grade_subject']
        cls.subject_line = cls.grade_subject.grade_subject_line_ids

    def _apply_outcome(self, line, loaded_score, score, **kwargs):
        loaded = {'outcomes': {str(line.id): {'score': loaded_score or 0, 'is_scored': loaded_score is not None,
                                              'is_provisional': False}}}
        return self.Session.apply_grade_changes(
            {str(line.id): {'score': score, 'is_scored': True, 'is_provisional': False}}, {},
            loaded=loaded if kwargs.get('check', True) else None)

    def test_untouched_since_loaded_is_written(self):
        self.assertIs(self._apply_outcome(self.line1, 4, 6), True)
        self.assertEqual(self.line1.score, 6)

    def test_changed_by_somebody_else_writes_nothing(self):
        self.line1.score = 8
        result = self.Session.apply_grade_changes(
            {str(self.line1.id): {'score': 6, 'is_scored': True, 'is_provisional': False},
             str(self.line2.id): {'score': 5, 'is_scored': True, 'is_provisional': False}}, {},
            loaded={'outcomes': {
                str(self.line1.id): {'score': 4, 'is_scored': True, 'is_provisional': False},
                str(self.line2.id): {'score': 0, 'is_scored': False, 'is_provisional': False}}})
        self.assertEqual(result['conflicts'], [
            {'student': 'Claim Student', 'column': 'TGCS RA1', 'theirs': '8', 'yours': '6'}])
        self.assertEqual((self.line1.score, self.line2.is_scored), (8, False))

    def test_same_value_is_no_conflict(self):
        self.line1.score = 8
        self.assertIs(self._apply_outcome(self.line1, 4, 8), True)

    def test_without_the_loaded_values_it_overwrites(self):
        self.line1.score = 8
        self.assertIs(self._apply_outcome(self.line1, 4, 6, check=False), True)
        self.assertEqual(self.line1.score, 6)

    def test_comment_changed_by_somebody_else(self):
        self.subject_line.notes = 'Theirs'
        result = self.Session.apply_grade_changes(
            {}, {str(self.subject_line.id): {'notes': 'Mine'}},
            loaded={'subjects': {str(self.subject_line.id): {'notes': ''}}})
        self.assertEqual([(conflict['theirs'], conflict['yours']) for conflict in result['conflicts']],
                         [('Theirs', 'Mine')])
        self.assertEqual(self.subject_line.notes, 'Theirs')

    def test_an_internal_grade_that_was_recomputed_is_no_conflict(self):
        # Somebody else graded an outcome, so the computed internal grade moved: overriding it is
        # not overwriting anybody's typing.
        loaded = {'subjects': {str(self.subject_line.id): {'is_overridden': False, 'internal_score': 4}}}
        self.line2.write({'score': 9, 'is_scored': True})
        self.assertIs(self.Session.apply_grade_changes(
            {}, {str(self.subject_line.id): {'is_overridden': True, 'internal_score': 7}}, loaded=loaded), True)

    def test_provisional_ticks_changed_by_somebody_else(self):
        self.grade_subject.provisional_outcome_ids = self.outcome1
        result = self.Session.apply_grade_changes(
            {}, {}, {str(self.grade_subject.id): [self.outcome2.id]},
            loaded={'provisional': {str(self.grade_subject.id): []}})
        self.assertEqual([(conflict['theirs'], conflict['yours']) for conflict in result['conflicts']],
                         [('RA1', 'RA2')])
        self.assertEqual(self.grade_subject.provisional_outcome_ids, self.outcome1)
