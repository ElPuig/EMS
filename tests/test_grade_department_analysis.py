import io

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from odoo.addons.ems.models.grades.grade_department_analysis import pass_rate
from .common import (
    create_role_employee, create_role_user, finish_course_transition, next_student_id, previous_course, write_grade_analysis)
from .test_grade_claim import build_claim_fixture


def build_department_analysis_fixture(cls):
    """The claim fixture's study managed by a department with a Department Chief and a Seminar Chief,
    plus a second subject, transversal, of another department. Four students in the first subject:
    one failed (the fixture's), one passed, one not evaluated and one convalidated."""
    build_claim_fixture(cls)
    cls.course = cls.env.company.current_course_id
    if not cls.course:
        cls.course = cls.env.company.current_course_id = cls.env['ems.course'].create({'start': 2097, 'end': 2098})
    cls.chief_user = create_role_user(cls, 'department_chief', 'test_da_chief', name='DA Chief')
    cls.seminar_user = create_role_user(cls, 'department_chief', 'test_da_seminar', name='DA Seminar')
    cls.transversal_user = create_role_user(cls, 'department_chief', 'test_da_transversal', name='DA Transversal')
    chief, seminar, transversal = [create_role_employee(cls, user) for user in (
        cls.chief_user, cls.seminar_user, cls.transversal_user)]
    cls.department, cls.transversal_department = cls.env['hr.department'].create([
        {'name': 'DA Department', 'manager_id': chief.id, 'seminar_chief_id': seminar.id},
        {'name': 'DA Transversal Department', 'manager_id': transversal.id}])
    cls.study.managing_department_id = cls.department
    cls.transversal_subject = cls.env['ems.subject'].create({
        'code': 'TGCTRA', 'acronym': 'TGCT', 'name': 'Test Transversal', 'study_ids': [(4, cls.study.id)],
        'analysis_department_id': cls.transversal_department.id})
    outcome = cls.env['ems.outcome'].create(
        {'code': 'TGCTRA_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': cls.transversal_subject.id})
    cls.env['ems.planning'].create({
        'study_id': cls.study.id, 'subject_id': cls.transversal_subject.id,
        'internal_ponderation': 100.0, 'external_ponderation': 0.0,
        'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 100.0})]})
    cls.passed, cls.ungraded, cls.convalidated = cls.env['res.partner'].create([{
        'name': f'DA {name}', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
    } for name in ('Passed', 'Ungraded', 'Convalidated')])
    cls.env['ems.enrollment'].create([{
        'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id,
    } for student in (cls.passed, cls.ungraded, cls.convalidated)] + [{
        'student_id': cls.passed.id, 'group_id': cls.group.id, 'subject_id': cls.transversal_subject.id}])
    cls.transversal_session = cls.env['ems.grade_subject'].create({
        'group_id': cls.group.id, 'subject_id': cls.transversal_subject.id, 'round': '1', 'teacher_id': cls.teacher.id})
    cls.sessions = cls.grade_subject | cls.transversal_session
    cls.sessions.fill_students()
    cls.grade_subject.grade_outcome_line_ids.filtered(
        lambda line: line.student_id == cls.student and line.outcome_id == cls.outcome1).write({'score': 4, 'is_scored': True})
    cls.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.student_id == cls.passed).write({'score': 8, 'is_scored': True})
    cls.transversal_session.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == outcome).write({'score': 9, 'is_scored': True})
    cls.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == cls.convalidated).write(
        {'is_convalidated': True, 'convalidation_grade': 7})
    write_grade_analysis(cls.sessions)


class TestGradeDepartmentAnalysis(TransactionCase):
    """Issue #924: the analysis of each study's evaluation by its departments' chiefs."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_department_analysis_fixture(cls)
        cls.Analysis = cls.env['ems.grade_department_analysis']

    def _analyses(self):
        return self.Analysis.search([('study_id', '=', self.study.id)])

    def _past_board(self):
        self.sessions.evaluation_id.state = 'ready'
        analyses = self._analyses()
        return (analyses.filtered(lambda analysis: analysis.department_id == self.department),
                analyses.filtered(lambda analysis: analysis.department_id == self.transversal_department))

    def test_pass_rate_rounds_like_the_grid(self):
        self.assertEqual([pass_rate(1, 1), pass_rate(1, 7), pass_rate(2, 1), pass_rate(0, 3)], [50, 13, 67, 0])
        self.assertIsNone(pass_rate(0, 0))

    def test_asked_for_once_every_group_is_past_its_board(self):
        other_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        other = self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': self.subject.id, 'round': '1', 'teacher_id': self.teacher.id})
        self.sessions.evaluation_id.state = 'board'
        self.sessions.evaluation_id.state = 'ready'
        self.assertFalse(self._analyses(), "The other group has not held its board")
        other.evaluation_id.state = 'ready'
        analyses = self._analyses()
        self.assertEqual(analyses.department_id, self.department | self.transversal_department)
        self.assertEqual(analyses.activity_ids.user_id, self.chief_user | self.seminar_user | self.transversal_user)

    def test_no_longer_asked_for_when_the_evaluation_goes_back(self):
        own, _transversal = self._past_board()
        own.results_analysis = 'Kept'
        self.sessions.evaluation_id.state = 'board'
        self.assertEqual(self._analyses(), own, "Only what is written is kept")
        self.assertFalse(own.activity_ids)
        self.sessions.evaluation_id.state = 'ready'
        self.assertEqual(len(self._analyses()), 2)
        self.assertEqual(own.activity_ids.user_id, self.chief_user | self.seminar_user)

    def test_the_task_of_both_chiefs_ends_with_the_two_texts(self):
        own, transversal = self._past_board()
        own.with_user(self.chief_user).results_analysis = 'Half of them passed'
        self.assertEqual(len(own.activity_ids), 2)
        own.with_user(self.seminar_user).improvement_proposals = 'More practice'
        self.assertFalse(own.is_pending)
        self.assertFalse(own.activity_ids)
        self.assertTrue(transversal.activity_ids)

    def test_figures_add_up(self):
        own, transversal = self._past_board()
        figures = own._ems_figures()[own.id]
        self.assertEqual([row['subject_id'] for row in figures], [self.subject.id], "Not the transversal subject")
        self.assertEqual({key: figures[0][key] for key in ('passed', 'failed', 'pending', 'convalidated')},
                         {'passed': 1, 'failed': 1, 'pending': 1, 'convalidated': 1})
        self.assertEqual(own._ems_add_up(figures)['total'], len(self.grade_subject.grade_subject_line_ids))
        self.assertEqual((own.passed_rate, transversal.passed_rate), (50, 100))
        self.assertIn('Written for the test', own.results_html)

    def test_a_requested_convalidation_is_counted_apart(self):
        """Issue #1091: out of the percentage, with its own column only when there is any."""
        own, _transversal = self._past_board()
        self.assertNotIn('data-figure="requested"', own.results_html)
        self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student).with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        own.invalidate_recordset()
        [figures] = own._ems_figures()[own.id]
        self.assertEqual({key: figures[key] for key in ('passed', 'failed', 'pending', 'convalidated', 'requested')},
                         {'passed': 1, 'failed': 0, 'pending': 1, 'convalidated': 1, 'requested': 1})
        self.assertEqual(own._ems_add_up([figures])['total'], len(self.grade_subject.grade_subject_line_ids))
        self.assertEqual(own.passed_rate, 100)
        self.assertIn('data-figure="requested"', own.results_html)

    def test_not_sat_is_not_a_fail(self):
        self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '4', 'teacher_id': self.teacher.id}).fill_students()
        second = self.env['ems.grade_subject'].search([('group_id', '=', self.group.id), ('round', '=', '4')])
        not_sat = second.grade_subject_line_ids.filtered('is_not_sat')
        self.assertTrue(not_sat)
        self.assertGreaterEqual(self.Analysis._ems_count_grades(second)[second.id]['pending'], len(not_sat))

    def test_earlier_rounds_and_previous_course(self):
        previous = previous_course(self.env, self.course)
        for index, grade in enumerate((8, 7, 3)):
            student = self.env['res.partner'].create({
                'name': f'DA Old {index}', 'contact_type': 'student', 'student_id': next_student_id()})
            self.env['ems.student.year_record'].create({
                'student_id': student.id, 'course_id': previous.id, 'study_id': self.study.id, 'group_name': self.group.name,
                'subject_record_ids': [(0, 0, {'subject_id': self.subject.id, 'internal_grade': grade})]})
        self._past_board()
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.fill_students()
        second.evaluation_id.state = 'ready'
        analysis = self._analyses().filtered(lambda analysis: analysis.round == '2' and analysis.department_id == self.department)
        row = analysis._ems_figures()[analysis.id][0]
        self.assertEqual(row['rounds'], {'1': 50})
        self.assertIn('50%', analysis.results_html, "The earlier rounds' columns are drawn")
        self.assertIn('67%', analysis.results_html)
        self.assertEqual((row['previous'], row['previous_subject']), (67, 67))

    def test_a_reinforcement_group_counts_in_its_main_groups_study(self):
        reinforcement = self.env['ems.group'].create({
            'group_type': 'reinforcement', 'name': 'DA Reinforcement', 'parent_group_ids': [(6, 0, self.group.ids)]})
        session = self.env['ems.grade_subject'].create({
            'group_id': reinforcement.id, 'subject_id': self.subject.id, 'round': '1', 'teacher_id': self.teacher.id})
        self.assertIn(session, self.Analysis._ems_study_sessions(self.study)[(self.study, '1')])
        self.sessions.evaluation_id.state = 'ready'
        self.assertFalse(self._analyses(), "The reinforcement group's evaluation is still open")

    def test_spreadsheet(self):
        own, transversal = self._past_board()
        own.write({'results_analysis': '=1+1', 'improvement_proposals': 'More practice'})
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.fill_students()
        second.evaluation_id.state = 'ready'
        content = own.with_user(self.chief_user).with_context(lang='en_US')._ems_spreadsheet()
        workbook = openpyxl.load_workbook(io.BytesIO(content))
        self.assertEqual(len(workbook.sheetnames), 2, "Only the chief's department")
        texts, counts = workbook.worksheets
        self.assertEqual([texts.cell(1, column).value for column in (5, 11)], ['1a', '2a'], "The whole course, side by side")
        self.assertEqual([texts.cell(4, column).value for column in (1, 4, 5, 9, 10)],
                         [self.subject.code, 0.5, 'Written for the test', '=1+1', 'More practice'])
        self.assertEqual(texts.cell(4, 9).data_type, 's', "What is written is never a formula")
        self.assertEqual([counts.cell(row, 2).value for row in range(5, 9)], [1, 1, 2, 0.5])
        both = openpyxl.load_workbook(io.BytesIO((own | transversal)._ems_spreadsheet()))
        self.assertEqual(len(both.sheetnames), 4, "Two departments of the same study: names never clash")
        self.assertEqual({both.worksheets[index].cell(4, 1).value for index in (0, 2)}, {self.subject.code, self.transversal_subject.code},
                         "Each on its own sheet")
        self.assertEqual([both.worksheets[index].max_row for index in (0, 2)], [4, 4])
        with self.assertRaises(AccessError):
            own.with_user(self.transversal_user)._ems_spreadsheet()

    def test_optional_subjects_go_before_the_common_ones(self):
        self.assertEqual(sorted(['1664', 'OPT7', '0228'], key=self.Analysis._ems_subject_order), ['0228', 'OPT7', '1664'])

    def test_who_writes_it(self):
        own, _transversal = self._past_board()
        own.with_user(self.chief_user).results_analysis = 'Chief'
        self.assertEqual(self.Analysis.with_user(self.transversal_user).search([('study_id', '=', self.study.id)]).department_id,
                         self.transversal_department)
        with self.assertRaises(AccessError):
            own.with_user(self.transversal_user).results_analysis = 'Not theirs'
        with self.assertRaises(AccessError):
            own.with_user(self.teacher_user).read(['results_analysis'])
        # Out of the department's chain: reads, does not write.
        self.assertTrue(own.with_user(self.other_head_of_studies).results_html)
        self.assertFalse(own.with_user(self.other_head_of_studies).can_edit)
        with self.assertRaises(UserError):
            own.with_user(self.other_head_of_studies).results_analysis = 'Not theirs'
        # Above the department.
        area = self.env['hr.department'].create({'name': 'DA Area', 'manager_id': self.head_of_studies.employee_id.id})
        self.department.parent_id = area
        own.with_user(self.head_of_studies).results_analysis = 'Head of Studies'
        admin = create_role_user(self, 'academic_admin', 'test_da_admin')
        own.with_user(admin).results_analysis = 'Administrator'

    def test_the_rest_is_not_written_by_rpc(self):
        own, _transversal = self._past_board()
        for values in ({'department_id': self.transversal_department.id}, {'figures_archive': []}, {'round': '2'}):
            with self.assertRaises(UserError):
                own.with_user(self.chief_user).write(values)
        with self.assertRaises(AccessError):
            own.with_user(self.chief_user).unlink()

    def test_the_course_transition_keeps_the_figures(self):
        """Issue #1100: the whole transition, which deletes the grades the figures come from."""
        own, transversal = self._past_board()
        html, course = own.results_html, self.course
        self.sessions.evaluation_id.state = 'final'
        target = self.env['ems.course'].search([('start', '=', course.end)]) \
            or self.env['ems.course'].create({'start': course.end, 'end': course.end + 1})
        wizard = self.env['ems.course_transition_wizard'].create({
            'source_course_id': course.id, 'target_course_id': target.id, 'study_ids': [(6, 0, self.study.ids)],
            'backup_done': True})
        wizard.action_preview()
        self.assertFalse(wizard.has_blockers, wizard.blocking_html)
        run = finish_course_transition(self.env['ems.course_transition'].browse(wizard.action_apply()['res_id']))
        self.assertEqual(run.state, 'done', run.error)
        self.env.invalidate_all()
        self.assertFalse(self.sessions.exists())
        self.assertEqual(own.results_html, html)
        self.assertEqual((own.passed_rate, transversal.passed_rate), (50, 100))
        self.env.company.current_course_id = target
        self.assertFalse(own.with_user(self.chief_user).can_edit, "Its course is over")

    def test_backfill_only_marks_transversal_subjects(self):
        self.transversal_subject.analysis_department_id = False
        self.teacher.department_id = self.department
        languages = create_role_employee(self, create_role_user(self, 'teacher', 'test_da_languages'),
                                         department_id=self.transversal_department.id)
        self.env['ems.teaching'].create([
            {'teacher_id': self.teacher.id, 'group_id': self.group.id, 'subject_id': self.subject.id},
            {'teacher_id': languages.id, 'group_id': self.group.id, 'subject_id': self.transversal_subject.id}])
        self.env['ems.subject']._backfill_analysis_department()
        self.assertFalse(self.subject.analysis_department_id)
        self.assertEqual(self.transversal_subject.analysis_department_id, self.transversal_department)
