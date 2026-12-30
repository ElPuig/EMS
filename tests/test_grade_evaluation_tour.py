from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import (create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id, write_grade_analysis)


@tagged('post_install', '-at_install')
class TestGradeEvaluationTour(HttpCase):
    """Issue #958: the evaluation list (one line per group and round) and the screen it opens, by state."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'TGEV',
            level={'name': 'Test Level (Grade Evaluation Tour)'},
            study={'code': 'TGEV001', 'name': 'Test Study (Grade Evaluation Tour)', 'date': date.today()},
        )
        cls.teacher_user = create_role_user(cls, 'teacher', 'tour_teacher_grade_evaluation', name='Grade Evaluation Tour Teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user, name='Grade Evaluation Tour Teacher')
        other_user = create_role_user(cls, 'teacher', 'tour_other_grade_evaluation', name='Grade Evaluation Tour Other')
        other = create_role_employee(cls, other_user, name='Grade Evaluation Tour Other')
        student = cls.env['res.partner'].create({
            'name': 'Tgev Student', 'firstname': 'Tgev', 'lastname': 'Student', 'contact_type': 'student',
            'student_id': next_student_id(), 'main_group_id': cls.group.id,
        })
        cls.sessions = cls.env['ems.grade_subject']
        # Two subjects the teacher gives, a third one another teacher does.
        for index, (name, teacher) in enumerate([('Alpha', cls.teacher), ('Beta', cls.teacher), ('Gamma', other)], 1):
            subject = cls.env['ems.subject'].create({
                'code': f'TGEV00{index}', 'acronym': f'TGE{index}', 'name': f'{name} Subject', 'study_ids': [(4, cls.study.id)],
            })
            cls.env['ems.outcome'].create({
                'code': f'TGEV00{index}_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
            cls.env['ems.enrollment'].create({'student_id': student.id, 'group_id': cls.group.id, 'subject_id': subject.id})
            cls.env['ems.teaching'].create({'teacher_id': teacher.id, 'group_id': cls.group.id, 'subject_id': subject.id})
            session = cls.env['ems.grade_subject'].create({
                'group_id': cls.group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': teacher.id})
            session.fill_students()
            cls.sessions |= session

    def test_open_evaluation_shows_the_teachers_subjects_only(self):
        self.start_tour("/odoo", "ems_grade_evaluation_open_subjects", login="tour_teacher_grade_evaluation")

    def test_open_evaluation_back_from_the_board_for_the_tutor(self):
        """Issue #973: the minute stays when the evaluation is reopened; its steps do not."""
        tutor_user = create_role_user(self, 'teacher', 'tour_tutor_grade_evaluation_open', name='Grade Evaluation Tour Open Tutor')
        self.group.tutor_id = create_role_employee(self, tutor_user, name='Grade Evaluation Tour Open Tutor')
        # They teach one of the three subjects.
        self.env['ems.teaching'].create({'teacher_id': self.group.tutor_id.id, 'group_id': self.group.id,
                                         'subject_id': self.sessions[1].subject_id.id})
        self.sessions.evaluation_id.write({'state': 'board'})
        self.assertTrue(self.sessions.evaluation_id._ems_board_minutes())
        self.sessions.evaluation_id.write({'state': 'open'})
        self.start_tour("/odoo", "ems_grade_evaluation_reopened_tutor", login="tour_tutor_grade_evaluation_open")

    def test_board_evaluation_is_read_only_for_a_teacher(self):
        self.sessions.evaluation_id.write({'state': 'board'})
        self.start_tour("/odoo", "ems_grade_evaluation_board_read_only", login="tour_teacher_grade_evaluation")

    def test_board_evaluation_is_read_only_for_coexistence(self):
        # With a tutor: a minute without a writer is anybody's to write.
        tutor_user = create_role_user(self, 'teacher', 'tour_tutor_grade_evaluation', name='Grade Evaluation Tour Tutor')
        self.group.tutor_id = create_role_employee(self, tutor_user, name='Grade Evaluation Tour Tutor')
        create_role_user(self, 'coexistence', 'tour_coexistence_grade_evaluation', name='Grade Evaluation Tour Coexistence')
        self.sessions.evaluation_id.write({'state': 'board'})
        self.start_tour("/odoo", "ems_grade_evaluation_board_support_reader", login="tour_coexistence_grade_evaluation")

    def test_head_of_studies_corrects_a_module_of_another_group_tour(self):
        """Issue #977: the board of the student's group is ready to publish and one of their modules,
        taken with another group, is still in its board: it is graded from here."""
        create_role_user(self, 'head_of_studies', 'tour_hos_grade_evaluation', name='Grade Evaluation Tour HoS')
        student = self.sessions.grade_subject_line_ids.student_id
        group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        subject = self.env['ems.subject'].create({
            'code': 'TGEV004', 'acronym': 'TGE4', 'name': 'Delta Subject', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGEV004_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create({'student_id': student.id, 'group_id': group.id, 'subject_id': subject.id})
        elsewhere = self.env['ems.grade_subject'].create({
            'group_id': group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher.id})
        elsewhere.fill_students()
        self.sessions.evaluation_id.write({'state': 'ready'})
        elsewhere.evaluation_id.write({'state': 'board'})
        self.start_tour("/odoo", "ems_grade_evaluation_head_of_studies_elsewhere", login="tour_hos_grade_evaluation")
        self.assertEqual(elsewhere.grade_outcome_line_ids.mapped('score'), [8])


@tagged('post_install', '-at_install')
class TestGradeEvaluationReinforcementTour(HttpCase):
    """Issue #989: the evaluation screen with a reinforcement group, for its teacher and for the main group's tutor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'TGRF',
            level={'name': 'Test Level (Reinforcement Tour)'},
            study={'code': 'TGRF001', 'name': 'Test Study (Reinforcement Tour)', 'date': date.today()},
        )
        cls.reinforcement = cls.env['ems.group'].create({
            'name': 'Tgrf Reinforcement', 'group_type': 'reinforcement', 'acronym': 'TGR',
            'parent_group_ids': [(4, cls.group.id)]})
        cls.teacher_user = create_role_user(cls, 'teacher', 'tour_teacher_reinforcement', name='Reinforcement Tour Teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user, name='Reinforcement Tour Teacher')
        cls.tutor_user = create_role_user(cls, 'teacher', 'tour_tutor_reinforcement', name='Reinforcement Tour Tutor')
        cls.group.tutor_id = create_role_employee(cls, cls.tutor_user, name='Reinforcement Tour Tutor')
        student = cls.env['res.partner'].create({
            'name': 'Tgrf Student', 'firstname': 'Tgrf', 'lastname': 'Student', 'contact_type': 'student',
            'student_id': next_student_id(), 'main_group_id': cls.group.id,
        })
        cls.sessions = cls.env['ems.grade_subject']
        for index, (name, group, teacher) in enumerate([
                ('Main', cls.group, cls.group.tutor_id), ('Reinforced', cls.reinforcement, cls.teacher)], 1):
            subject = cls.env['ems.subject'].create({
                'code': f'TGRF00{index}', 'acronym': f'TGF{index}', 'name': f'{name} Subject', 'study_ids': [(4, cls.study.id)]})
            cls.env['ems.outcome'].create({
                'code': f'TGRF00{index}_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
            cls.env['ems.enrollment'].create({'student_id': student.id, 'group_id': group.id, 'subject_id': subject.id})
            cls.env['ems.teaching'].create({'teacher_id': teacher.id, 'group_id': group.id, 'subject_id': subject.id})
            session = cls.env['ems.grade_subject'].create({
                'group_id': group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': teacher.id})
            session.fill_students()
            cls.sessions |= session

    def test_the_reinforcement_teacher_grades_their_own_evaluation(self):
        self.start_tour("/odoo", "ems_grade_evaluation_reinforcement_teacher", login="tour_teacher_reinforcement")

    def test_the_subject_shows_in_the_main_group_from_the_board(self):
        self.sessions.evaluation_id.write({'state': 'board'})
        self.start_tour("/odoo", "ems_grade_evaluation_reinforcement_tutor", login="tour_tutor_reinforcement")
