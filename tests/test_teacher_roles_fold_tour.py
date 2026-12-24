from odoo.tests.common import HttpCase, tagged
from odoo.tools import file_open

from .common import create_role_employee, create_role_user


@tagged('post_install', '-at_install')
class TestTeacherRolesFoldTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.viewer = create_role_user(cls, 'teacher', 'roles_fold_viewer')
        create_role_employee(cls, cls.viewer)
        teacher = create_role_employee(
            cls, create_role_user(cls, 'teacher', 'roles_fold_teacher', name='0000 Fold Teacher'),
            name='0000 Fold Teacher')
        teacher.role_ids = cls.env['ems.role'].create([
            {'name': name, 'employee_type': 'teacher', 'unipersonal': False}
            for name in ('Fold role one', 'Fold role two')])

    def _run(self, tour, enabled):
        with file_open('ems/static/src/custom_style/institute.css') as sheet:
            self.env.company.write({'ems_custom_style_enabled': enabled, 'ems_custom_style_css': sheet.read()})
        self.start_tour('/odoo/action-ems.action_employee_kanban', tour, login=self.viewer.login)

    def test_roles_fold_with_the_style_sheet(self):
        self._run('ems_teacher_roles_fold', True)

    def test_roles_all_shown_without_the_style_sheet(self):
        self._run('ems_teacher_roles_unstyled', False)
