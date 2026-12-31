from odoo.tests.common import HttpCase, tagged

from .test_student_benefit_access import StudentDetailFixtures


@tagged('post_install', '-at_install')
class TestStudentDetailTour(StudentDetailFixtures, HttpCase):
    """Issue #544, in a real browser: what the student's tutor and any other teacher see of the
    benefits and the specific educational support needs, in the Students list and the form."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_student_detail_fixtures()

    def test_tutor_tour(self):
        self.start_tour("/odoo", "ems_student_detail_tutor", login=self.tutor_user.login)
        self.assertEqual(self.student.stored_special_needs, 'nee_b')

    def test_other_teacher_tour(self):
        self.start_tour("/odoo", "ems_student_detail_teacher", login=self.teacher.login)
        self.start_tour(f"/odoo/res.partner/{self.plain_student.id}", "ems_student_detail_teacher_none",
                        login=self.teacher.login)
