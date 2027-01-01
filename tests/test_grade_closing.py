from odoo import Command
from odoo.addons.ems.models.shared.server_flag import SERVER_FLAG
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from .common import create_role_user, next_student_id, write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestGradeClosing(TransactionCase):
    """Issue #936: the 3rd evaluation closes with a definitive grade in every learning outcome; only
    the work placement may stay pending."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        # A 3rd evaluation published and ready to close but for the grades: RA1 is a 4, RA2 is missing.
        cls.grade_subject.write({'round': '3'})
        cls.evaluation = cls.grade_subject.evaluation_id
        cls.evaluation.write({'claim_date_from': '2030-01-01', 'claim_date_to': '2030-01-10', 'state': 'published'})
        write_grade_analysis(cls.grade_subject)
        cls.admin_user = create_role_user(cls, 'academic_admin', 'test_closing_admin')
        cls.gaps = [('grade_subject_id', '=', cls.grade_subject.id), ('closing_gap', '!=', False)]

    def _as(self, user, evaluations=None):
        """The evaluations as this user changes them."""
        return (evaluations or self.evaluation).with_user(user)

    def _close(self, user=None, **context):
        self._as(user or self.head_of_studies).with_context(**context).write({'state': 'final'})

    def _grade_everything(self):
        self.line2.write({'score': 0, 'is_scored': True})

    def _wizard(self, **vals):
        return self.env['ems.grade_evaluation_state_wizard'].with_user(self.head_of_studies).with_context(lang='en_US').create({
            'mode': 'group', 'group_ids': [Command.set(self.group.ids)], **vals})

    def test_not_closed_with_a_grade_missing_whoever_asks(self):
        for user in (self.head_of_studies, self.admin_user):
            with self.assertRaisesRegex(UserError, self.group.name):
                self._close(user)
        # What a client sends in the context opens nothing.
        with self.assertRaises(UserError):
            self._close(ems_skip_analysis_check=True, ems_grade_import_bypass_lock=True, SKIP='1')
        self.assertEqual(self.evaluation.state, 'published')

    def test_not_closed_with_an_orientative_grade(self):
        self._grade_everything()
        self.grade_subject.provisional_outcome_ids = self.outcome1
        with self.assertRaises(UserError):
            self._close()
        self.grade_subject.provisional_outcome_ids = False
        self._close()
        self.assertEqual(self.evaluation.state, 'final')
        self.assertEqual(self.grade_subject.grade_subject_line_ids.mapped('has_final'), [True])

    def test_a_grade_set_over_the_outcomes_does_not_replace_them(self):
        self.grade_subject.grade_subject_line_ids.write({'is_overridden': True, 'internal_score': 6})
        with self.assertRaises(UserError):
            self._close()

    def test_the_other_evaluations_close_with_grades_missing(self):
        self.grade_subject.write({'round': '2'})
        self.evaluation = self.grade_subject.evaluation_id
        self.evaluation.write({'claim_date_from': '2030-01-01', 'claim_date_to': '2030-01-10', 'state': 'published'})
        self._close()
        self.assertEqual((self.evaluation.state, self.evaluation.allow_provisional), ('final', True))

    def test_the_work_placement_may_stay_pending(self):
        self.evaluation.state = 'ready'  # a published evaluation keeps its weights
        self.grade_subject.planning_id.write({'internal_ponderation': 90.0, 'external_ponderation': 10.0})
        self.line1.write({'score': 8, 'is_scored': True})
        self.line2.write({'score': 8, 'is_scored': True})
        self.evaluation.state = 'published'
        self.assertFalse(self.grade_subject.grade_subject_line_ids.has_final)
        self._close()
        self.assertEqual(self.evaluation.state, 'final')

    def test_students_not_evaluated_do_not_count(self):
        subject_line = self.grade_subject.grade_subject_line_ids.with_context(ems_convalidation_sync=True)
        for field in ('is_convalidated', 'convalidation_requested'):
            subject_line.write({field: True})
            self.assertFalse(self.env['ems.grade_outcome_line'].search(self.gaps), field)
            self.assertFalse(self.line2.closing_gap)
            self.assertFalse(self.evaluation._ems_closing_gap_lines())
            subject_line.write({field: False})
        self.assertEqual(self.env['ems.grade_outcome_line'].search(self.gaps), self.line2)

    def _enrollment(self):
        return self.env['ems.enrollment'].search([
            ('student_id', '=', self.student.id), ('group_id', '=', self.group.id), ('subject_id', '=', self.subject.id)])

    def _unenroll(self):
        # As the server does (a withdrawal, a convalidation): RA1 is graded, which the screen refuses.
        self._enrollment().with_context(ems_bypass_grade_guard=SERVER_FLAG).unlink()

    def test_who_left_the_module_after_the_board_does_not_stop_it(self):
        for state in ('ready', 'published'):
            self.evaluation.state = state
            self.assertEqual(self.line2.closing_gap, 'ungraded')
        self._unenroll()
        lines = self.line1 | self.line2
        self.assertEqual(self.grade_subject.grade_outcome_line_ids, lines)
        self.grade_subject.provisional_outcome_ids = self.outcome1  # an orientative grade does not either
        self.assertTrue(self.line1.is_provisional)
        self.assertFalse(any(lines.mapped('closing_gap')))
        self.assertFalse(lines.search(self.gaps))
        self.assertEqual(lines.search([('grade_subject_id', '=', self.grade_subject.id), ('closing_gap', '=', False)]), lines)
        self.assertFalse(self._wizard(target_state='final').closing_warning)
        self._close()
        self.assertEqual(self.evaluation.state, 'final')

    def test_the_enrollment_that_counts_is_the_sessions_own(self):
        """A repeater takes the module with a group that is not theirs and counts there; the module
        taken with another group does not make the rows left here count."""
        other_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        self.student.sudo().main_group_id = other_group  # a repeater: the enrollment stays here
        self.assertEqual(self.line2.closing_gap, 'ungraded')
        self.env['ems.enrollment'].create({
            'student_id': self.student.id, 'group_id': other_group.id, 'subject_id': self.subject.id})
        self.assertEqual(self.line2.closing_gap, 'ungraded')
        self._unenroll()
        self.assertFalse(self.line2.closing_gap)
        self.assertFalse(self.line2.search(self.gaps))

    def test_an_archived_enrollment_is_not_one(self):
        enrollment = self._enrollment()
        for active, gap in ((False, False), (True, 'ungraded')):
            enrollment.active = active
            self.assertEqual(self.line2.closing_gap, gap)
            self.assertEqual(bool(self.line2.search(self.gaps)), active)

    def test_the_gap_is_found_as_it_is_computed(self):
        other = self.env['res.partner'].create({
            'name': 'Closing Student', 'contact_type': 'student', 'student_id': next_student_id()})
        self.env['ems.enrollment'].create({
            'student_id': other.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.grade_subject._ems_add_students_lines(other)
        self.line2.write({'score': 5, 'is_scored': True})
        self.grade_subject.provisional_outcome_ids = self.outcome2
        lines = self.grade_subject.grade_outcome_line_ids
        self.assertEqual((self.line1.closing_gap, self.line2.closing_gap), (False, 'orientative'))
        self.assertEqual(lines.filtered(lambda line: line.student_id == other).mapped('closing_gap'), ['ungraded'] * 2)
        for operator, value, matches in (
                ('=', 'ungraded', lambda gap: gap == 'ungraded'), ('!=', 'ungraded', lambda gap: gap != 'ungraded'),
                ('=', False, lambda gap: not gap), ('!=', False, bool), ('in', ['orientative', False], lambda gap: gap != 'ungraded'),
                ('not in', ['orientative'], lambda gap: gap != 'orientative')):
            found = lines.search([('grade_subject_id', '=', self.grade_subject.id), ('closing_gap', operator, value)])
            self.assertEqual(found, lines.filtered(lambda line: matches(line.closing_gap)), (operator, value))
        self.grade_subject.active = False
        self.assertFalse(any(lines.mapped('closing_gap')) or lines.search(self.gaps))

    def test_a_closed_evaluation_stays_graded_and_definitive(self):
        self._grade_everything()
        self._close()
        self.assertFalse(self.evaluation.allow_provisional)
        line = self.line2.with_user(self.admin_user)
        with self.assertRaises(UserError):
            line.write({'is_scored': False})
        with self.assertRaises(UserError):
            self.env['ems.grade_subject'].with_user(self.admin_user).apply_grade_changes(
                {str(line.id): {'score': 0, 'is_scored': False, 'is_pdac': False}}, {})
        for user in (self.head_of_studies, self.admin_user):
            with self.assertRaisesRegex(UserError, 'definitive'):
                self._as(user).write({'allow_provisional': True})
        # Correcting it is still possible, and so is reopening the evaluation.
        line.write({'score': 5, 'is_scored': True})
        self.assertEqual(line.score, 5)
        self._as(self.admin_user).write({'state': 'published'})
        line.write({'is_scored': False})
        self.assertEqual(line.closing_gap, 'ungraded')

    def test_the_wizard_warns_from_the_board_on_and_lists_them(self):
        self.evaluation.state = 'open'
        for target, expected in (('keep', False), ('board', True)):
            self.assertEqual(bool(self._wizard(target_state=target).closing_warning), expected, target)
        self.evaluation.state = 'ready'
        wizard = self._wizard(target_state='published')
        self.assertEqual(wizard.closing_warning, f'{self.group.name}: 1 without a grade (TGCS)')
        self.assertFalse(wizard.publish_warning)
        self.assertFalse(self._wizard(target_state='board').closing_warning)  # going back
        action = wizard.action_show_closing_gaps()
        lines = self.env[action['res_model']].with_user(self.head_of_studies).search(action['domain'])
        self.assertEqual(lines, self.line2)
        self.assertEqual((lines.group_id, lines.teacher_names), (self.group, self.teacher.name))
        self.assertEqual(lines.action_open_session()['res_id'], self.grade_subject.id)

    def test_the_wizard_makes_the_orientative_ones_definitive_and_closes(self):
        self._grade_everything()
        self.grade_subject.provisional_outcome_ids = self.outcome1
        wizard = self._wizard(target_state='final')
        self.assertIn('1 orientative', wizard.closing_warning)
        with self.assertRaises(UserError):
            wizard.action_apply_state()
        wizard = self._wizard(target_state='final', provisional='forbid', confirm_provisional=True)
        self.assertFalse(wizard.closing_warning)
        wizard.action_apply_state()
        self.assertEqual((self.evaluation.state, self.line1.is_provisional), ('final', False))

    def test_a_long_list_of_groups_is_capped(self):
        groups = self.env['ems.group'].create([{
            'course': 1, 'acronym': f'Z{number:02}', 'level_id': self.level.id, 'study_id': self.study.id} for number in range(12)])
        evaluations = self.env['ems.grade_evaluation']
        for group in groups:
            self.env['ems.enrollment'].create({'student_id': self.student.id, 'group_id': group.id, 'subject_id': self.subject.id})
            session = self.env['ems.grade_subject'].create({
                'group_id': group.id, 'subject_id': self.subject.id, 'round': '3', 'teacher_id': self.teacher.id})
            session.fill_students()
            write_grade_analysis(session)
            evaluations |= session.evaluation_id
        evaluations.write({'state': 'published'})
        with self.assertRaises(UserError) as error:
            self._as(self.head_of_studies, evaluations).with_context(lang='en_US').write({'state': 'final'})
        self.assertIn('2 more group(s)', str(error.exception))
