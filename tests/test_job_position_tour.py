from odoo.tests import HttpCase, tagged

from .common import create_role_employee, create_role_user


@tagged('post_install', '-at_install')
class TestJobPositionTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        user = create_role_user(cls, 'secretary', 'job_position_secretary', name='Job Position Secretary')
        create_role_employee(cls, user, employee_type='asp', name='Job Position Secretary')
        create_role_user(cls, 'academic_admin', 'job_position_admin', name='Job Position Admin')
        area = cls.env['hr.department'].create({'name': 'Job tour area', 'is_top_level': True, 'top_level_area': 'asp'})
        cls.department = cls.env['hr.department'].create(
            {'name': 'Job tour department', 'parent_id': area.id, 'shares_manager_with_parent': True})

    def test_secretary_creates_a_typed_position(self):
        self.start_tour("/odoo", "ems_job_position", login='job_position_secretary')
        job = self.env['hr.job'].search([('name', '=', 'Tour position 832')])
        self.assertEqual(job.employee_type, 'asp')

    def test_administrator_sees_the_security_group(self):
        job = self.env.ref('ems.job_secretary')
        self.start_tour(f"/odoo/action-ems.action_job_tree/{job.id}", "ems_job_position_group",
                        login='job_position_admin')

    def test_position_created_from_a_dropdown_is_typed(self):
        self.start_tour(f"/odoo/action-ems.action_department_tree/{self.department.id}",
                        "ems_job_position_from_dropdown", login='job_position_secretary')
        self.assertEqual(self.department.job_id.name, 'Dropdown position 832')
        self.assertEqual(self.department.job_id.employee_type, 'asp')
