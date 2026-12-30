from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import create_level_study_group, create_head_of_studies_branch, create_role_employee, create_role_user, grade_subject_form_url, next_student_id


@tagged('post_install', '-at_install')
class TestGradeMatrixTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # ems.group.name is computed from study_id.acronym/course/acronym for 'main' groups (any
        # override here is silently discarded) - the tour instead identifies the seeded session
        # by its subject's name, a plain writable field.
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'TGMX',
            level={'name': 'Test Level (Grade Matrix Tour)'},
            study={'code': 'TGMX001', 'name': 'Test Study (Grade Matrix Tour)', 'date': date.today()},
        )
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TGMX001', 'acronym': 'TGMX', 'name': 'Test Subject (Grade Matrix Tour)',
            'study_ids': [(4, cls.study.id)],
        })
        cls.outcome1 = cls.env['ems.outcome'].create({
            'code': 'TGMX001_01RA', 'acronym': 'RA1', 'name': 'Outcome 1 (Grade Matrix Tour)',
            'subject_id': cls.subject.id,
        })
        cls.outcome2 = cls.env['ems.outcome'].create({
            'code': 'TGMX001_02RA', 'acronym': 'RA2', 'name': 'Outcome 2 (Grade Matrix Tour)',
            'subject_id': cls.subject.id,
        })
        cls.env['ems.planning'].create({
            'study_id': cls.study.id,
            'subject_id': cls.subject.id,
            'internal_ponderation': 90.0,
            'external_ponderation': 10.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': cls.outcome1.id, 'ponderation': 60.0}),
                (0, 0, {'outcome_id': cls.outcome2.id, 'ponderation': 40.0}),
            ],
        })
        # Firstname/lastname chosen so 'Alpha' sorts first (the matrix's default sort is by
        # lastname) - the tour edits the first row's first outcome cell, so the test needs to
        # know exactly which student that row belongs to, to assert on the right DB record.
        cls.student_first = cls.env['res.partner'].create({
            'name': 'Ada Alpha', 'firstname': 'Ada', 'lastname': 'Alpha', 'contact_type': 'student', 'student_id': next_student_id(),
        })
        cls.student_second = cls.env['res.partner'].create({
            'name': 'Bea Beta', 'firstname': 'Bea', 'lastname': 'Beta', 'contact_type': 'student', 'student_id': next_student_id(),
        })
        for student in (cls.student_first, cls.student_second):
            cls.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id,
            })
        cls.teacher_employee = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Grade Matrix Tour)', 'employee_type': 'teacher',
        })
        cls.grade_subject = cls.env['ems.grade_subject'].create({
            'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': '1',
            'teacher_id': cls.teacher_employee.id,
        })
        cls.grade_subject.fill_students()

    def test_grade_matrix_entry_tour(self):
        self.start_tour("/odoo", "ems_grade_matrix_entry", login="admin")

        line = self.env['ems.grade_outcome_line'].search([
            ('grade_subject_id', '=', self.grade_subject.id),
            ('student_id', '=', self.student_first.id),
            ('outcome_id', '=', self.outcome1.id),
        ])
        self.assertEqual(len(line), 1)
        self.assertTrue(line.is_scored)
        self.assertEqual(line.score, 8)

    def test_grade_matrix_typed_while_saving_tour(self):
        self.grade_subject.fill_students()
        self.start_tour("/odoo", "ems_grade_matrix_typed_while_saving", login="admin")
        lines = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first and line.is_scored)
        self.assertEqual(sorted(lines.mapped('score')), [6, 8])

    def test_grade_matrix_pager_tour(self):
        # Issue #878: the grid follows the pager to another session without reloading the page.
        subject = self.env['ems.subject'].create({
            'code': 'TGMX002', 'acronym': 'TGMP', 'name': 'Pager Subject (Grade Matrix Tour)',
            'study_ids': [(4, self.study.id)],
        })
        self.env['ems.outcome'].create({
            'code': 'TGMX002_01RA', 'acronym': 'RA1', 'name': 'Outcome (Grade Matrix Pager)', 'subject_id': subject.id,
        })
        for student in (self.student_first, self.student_second):
            self.env['ems.enrollment'].create({'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        other = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id,
        })
        other.fill_students()
        other.grade_outcome_line_ids.write({'score': 9, 'is_scored': True})
        self.grade_subject.grade_outcome_line_ids.write({'score': 3, 'is_scored': True})
        self.start_tour("/odoo", "ems_grade_matrix_pager", login="admin")
        # The change pending at the pager was saved, on its own session only.
        self.assertEqual(sorted(other.grade_outcome_line_ids.mapped('score')), [5, 9])
        self.assertEqual(set(self.grade_subject.grade_outcome_line_ids.mapped('score')), {3})

    def test_grade_matrix_keyboard_tour(self):
        # Issue #960: the grade is kept on a click on another cell, the up/down arrows and Shift+Tab.
        user = create_role_user(self, 'teacher', 'tour_teacher_grade_keyboard')
        employee = create_role_employee(self, user)
        self.env['ems.teaching'].create({
            'teacher_id': employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.start_tour("/odoo", "ems_grade_matrix_keyboard", login="tour_teacher_grade_keyboard")
        scores = {(line.student_id, line.outcome_id): line.score
                  for line in self.grade_subject.grade_outcome_line_ids if line.is_scored}
        self.assertEqual(scores, {
            (self.student_first, self.outcome1): 6, (self.student_first, self.outcome2): 7,
            (self.student_second, self.outcome1): 4, (self.student_second, self.outcome2): 5,
        })

    def test_grade_matrix_student_link_tour(self):
        # Issue #1012: the student's photo and name open their form, as a teacher of the group.
        user = create_role_user(self, 'teacher', 'tour_teacher_grade_student_link')
        employee = create_role_employee(self, user)
        self.env['ems.teaching'].create({
            'teacher_id': employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.start_tour("/odoo", "ems_grade_matrix_student_link", login="tour_teacher_grade_student_link")

    def test_grade_matrix_ra_order_tour(self):
        subject = self.env['ems.subject'].create({
            'code': 'TGMX003', 'acronym': 'TGMO', 'name': 'Order Subject (Grade Matrix Tour)',
            'study_ids': [(4, self.study.id)],
        })
        self.env['ems.outcome'].create([{
            'code': f'TGMX003_{number:02d}RA', 'acronym': f'RA{number}', 'name': 'Outcome', 'subject_id': subject.id,
        } for number in (10, 2, 1)])
        self.env['ems.enrollment'].create({
            'student_id': self.student_first.id, 'group_id': self.group.id, 'subject_id': subject.id})
        self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id,
        }).fill_students()
        self.start_tour("/odoo", "ems_grade_matrix_ra_order", login="admin")

    def test_grade_matrix_second_sitting_tour(self):
        self.grade_subject.action_archive()
        self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '4',
            'teacher_id': self.teacher_employee.id,
        }).fill_students()
        user = create_role_user(self, 'teacher', 'tour_teacher_second_sitting')
        employee = create_role_employee(self, user)
        self.env['ems.teaching'].create({
            'teacher_id': employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.start_tour("/odoo", "ems_grade_matrix_second_sitting", login="tour_teacher_second_sitting")

    def test_grade_matrix_pdac_tour(self):
        user = create_role_user(self, 'teacher', 'tour_teacher_pdac')
        employee = create_role_employee(self, user)
        self.env['ems.teaching'].create({
            'teacher_id': employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.start_tour("/odoo", "ems_grade_matrix_pdac", login="tour_teacher_pdac")
        pdac = self.grade_subject.grade_outcome_line_ids.filtered('is_pdac')
        # Three marked, one of them corrected afterwards.
        self.assertEqual((len(pdac), set(pdac.mapped('score'))), (2, {1}))

        pdac_students = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first)
        pdac_students.write({'is_pdac': True})
        self.grade_subject.evaluation_id.state = 'final'
        self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2',
            'teacher_id': self.teacher_employee.id,
        }).fill_students()
        self.grade_subject.action_archive()
        self.start_tour("/odoo", "ems_grade_matrix_pdac_carried", login="tour_teacher_pdac")

    def _prepare_stats(self):
        """Four students: one passing both outcomes, one failing RA1 (RA2 is a provisional column), one
        convalidated and one not evaluated yet; graded by a teacher of the subject."""
        gamma, delta = self.env['res.partner'].create([{
            'name': f'{firstname} {lastname}', 'firstname': firstname, 'lastname': lastname,
            'contact_type': 'student', 'student_id': next_student_id(),
        } for firstname, lastname in (('Cai', 'Gamma'), ('Dora', 'Delta'))])
        for student in (gamma, delta):
            self.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
            })
        user = create_role_user(self, 'teacher', 'tour_teacher_grade_stats')
        employee = create_role_employee(self, user)
        self.env['ems.teaching'].create({
            'teacher_id': employee.id, 'group_id': self.group.id, 'subject_id': self.subject.id,
        })
        lines = self.grade_subject.grade_outcome_line_ids
        for student, outcome, score in (
                (self.student_first, self.outcome1, 8), (self.student_first, self.outcome2, 6),
                (self.student_second, self.outcome1, 3), (self.student_second, self.outcome2, 7)):
            lines.filtered(lambda line: line.student_id == student and line.outcome_id == outcome).write(
                {'score': score, 'is_scored': True})
        self.grade_subject.provisional_outcome_ids = self.outcome2
        self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == delta).write(
            {'is_convalidated': True, 'convalidation_grade': 7})

    def test_grade_matrix_stats_tour(self):
        # Issue #919: passed and failed counts at the foot of the grid.
        self._prepare_stats()
        self.start_tour("/odoo", "ems_grade_matrix_stats", login="tour_teacher_grade_stats")

    def test_grade_matrix_requested_tour(self):
        """Issue #1091: "VR" instead of Beta's grades (one of them failed), out of the counts."""
        self._prepare_stats()
        line = self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student_second)
        line.with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        self.start_tour(grade_subject_form_url(self.env, self.grade_subject), "ems_grade_matrix_requested", login="tour_teacher_grade_stats")
        self.assertEqual(line.notes, "Waiting for the resolution")
        kept = self.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student_second)
        self.assertEqual(sorted(kept.mapped('score')), [3, 7])

    def test_grade_matrix_override_tour(self):
        """Issue #928: the Head of Studies above the teacher overrides a centre grade."""
        self._prepare_stats()
        create_head_of_studies_branch(self, 'TGMX928', self.teacher_employee)
        self.grade_subject.evaluation_id.state = 'ready'
        self.start_tour(grade_subject_form_url(self.env, self.grade_subject), "ems_grade_matrix_override", login=self.head_of_studies.login)
        self.assertEqual(self.grade_subject.grade_subject_line_ids.filtered('is_overridden').mapped('internal_score'), [7])

    def test_grade_matrix_stats_readonly_tour(self):
        self._prepare_stats()
        self.grade_subject.evaluation_id.state = 'published'
        self.start_tour(grade_subject_form_url(self.env, self.grade_subject), "ems_grade_matrix_stats_readonly", login="tour_teacher_grade_stats")

    def test_grade_matrix_stats_without_external_weight(self):
        """No work placement weight: nothing is counted in the External column."""
        self._prepare_stats()
        self.grade_subject.planning_id.write({'internal_ponderation': 100.0, 'external_ponderation': 0.0})
        self.start_tour("/odoo", "ems_grade_matrix_stats_no_external", login="tour_teacher_grade_stats")

    def test_grade_matrix_locked_tour(self):
        """Issue #923: an outcome passed in an earlier evaluation is marked with a padlock drawn with
        Odoo's own icon font, not an emoji the viewer's system may not have."""
        self._prepare_stats()
        self.grade_subject.evaluation_id.state = 'final'
        session = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2',
            'teacher_id': self.teacher_employee.id,
        })
        session.fill_students()
        self.start_tour("/odoo", "ems_grade_matrix_locked", login="tour_teacher_grade_stats")

    def test_grade_matrix_ready_tour(self):
        """Issue #921: while ready to publish, the Head of Studies corrects a grade in the grid."""
        create_role_user(self, 'head_of_studies', 'tour_hos_grade_ready')
        self.grade_subject.fill_students()
        self.grade_subject.evaluation_id.state = 'ready'
        self.start_tour(grade_subject_form_url(self.env, self.grade_subject), "ems_grade_matrix_ready", login="tour_hos_grade_ready")
        line = self.grade_subject.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == self.student_first and line.outcome_id == self.outcome1)
        self.assertEqual((line.is_scored, line.score), (True, 8))
