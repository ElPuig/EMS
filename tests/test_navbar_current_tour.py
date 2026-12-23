from odoo.tests.common import HttpCase, tagged

from .common import create_role_employee, create_role_user


@tagged('post_install', '-at_install')
class TestNavbarCurrentTour(HttpCase):

    def test_current_section_and_entry_are_marked(self):
        teacher = create_role_user(self, 'teacher', 'navbar_current_teacher')
        create_role_employee(self, teacher)

        self.start_tour('/odoo/action-ems.action_student_kanban', 'ems_navbar_current', login=teacher.login)
