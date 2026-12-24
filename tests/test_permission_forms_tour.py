from odoo.tests.common import HttpCase, tagged

from .common import (
    create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)


@tagged('post_install', '-at_install')
class TestPermissionFormsTour(HttpCase):
    """Issue #1073: in the browser, a form whoever cannot save it is plain reading."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tutor = create_role_user(cls, 'tutor', 'test_forms_tour_tutor')
        cls.tutor_employee = create_role_employee(cls, tutor)
        create_head_of_studies_branch(cls, 'FRMT', cls.tutor_employee)
        __, __, group = create_level_study_group(cls, 'FRMT', group={'tutor_id': cls.tutor_employee.id})
        cls.student = cls.env['res.partner'].create({
            'name': 'Forms Tour Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group.id,
        })
        create_role_employee(cls, create_role_user(cls, 'teacher', 'test_forms_tour_teacher'))

    def _open(self, action, record, login, tour):
        self.start_tour(f"/odoo/action-{action}/{record.id}", tour, login=login)

    def test_student_form(self):
        self._open('ems.action_student_kanban', self.student, 'test_forms_tour_teacher', 'ems_form_readonly')
        self._open('ems.action_student_kanban', self.student, 'test_forms_tour_tutor', 'ems_form_editable')

    def test_employee_form(self):
        asp = create_role_employee(self, create_role_user(self, 'secretary', 'test_forms_tour_asp'), employee_type='asp')
        self._open('ems.action_asp_kanban', asp, self.head_of_studies.login, 'ems_form_readonly')
        self._open('ems.action_employee_kanban', self.tutor_employee, self.head_of_studies.login, 'ems_form_editable')
