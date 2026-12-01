from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .common import create_role_employee, create_role_user


@tagged('post_install', '-at_install')
class TestGoogleGroupTour(HttpCase):
    """Issue #708. Google is always simulated: nothing here reaches the network."""

    def setUp(self):
        super().setUp()
        self.env.company.write({'google_ws_enabled': True, 'google_ws_dry_run': True})
        gw = type(self.env['google.workspace.mixin'])
        for name, kwargs in (('_gw_groups_mode', {'return_value': 'simulated'}),
                             ('_gw_get_group_service', {'side_effect': AssertionError("never reach Google")})):
            patcher = patch.object(gw, name, **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        user = create_role_user(self, 'secretary', 'google_group_secretary', name='Google Group Secretary')
        create_role_employee(self, user, employee_type='asp', name='Google Group Secretary')
        self.group = self.env['ems.google_group'].create({
            'name': 'Tour Catalog 708', 'email': 'ems-test-catalog708@example.com'})
        self.department = self.env['hr.department'].create({'name': 'Tour department 708'})

    def test_catalog(self):
        self.start_tour("/odoo", "ems_google_group", login='google_group_secretary')
        self.assertTrue(self.env['ems.google_group'].search([('email', '=', 'ems-test-tour708@example.com')]))

    def test_department_groups(self):
        self.start_tour(f"/odoo/action-ems.action_department_tree/{self.department.id}",
                        "ems_google_group_department", login='google_group_secretary')
        self.assertEqual(self.department.google_group_ids, self.group)

    def test_employee_groups(self):
        self.department.google_group_ids = self.group
        employee = self.env['hr.employee'].create({
            'name': 'Tour member 708', 'employee_type': 'teacher', 'department_id': self.department.id,
            'work_email': 'tour708@elpuig.xeill.net', 'google_ws_groups_managed': True})
        self.start_tour(f"/odoo/action-hr.open_view_employee_list_my/{employee.id}",
                        "ems_google_group_employee", login='google_group_secretary')
        self.assertEqual(employee.google_ws_group_ids, self.group)
