from lxml import etree

from odoo.tests.common import TransactionCase

from .common import (
    create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)


class TestPermissionForms(TransactionCase):
    """Issue #1073: a form opens for every role that reaches it, and it is offered as editable only
    to whoever can save it (ems.quality.can.edit). See docs/en/developers/shared/can_edit_form.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tutor = create_role_user(cls, 'tutor', 'test_forms_tutor')
        tutor_employee = create_role_employee(cls, cls.tutor)
        create_head_of_studies_branch(cls, 'FRM', tutor_employee)
        cls.tutor_employee = tutor_employee
        cls.level, cls.study, cls.group = create_level_study_group(cls, 'FRM', group={'tutor_id': tutor_employee.id})
        cls.student = cls.env['res.partner'].create({
            'name': 'Forms Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
        })
        cls.subject = cls.env['ems.subject'].create({
            'name': 'Forms Subject', 'code': 'FRMS', 'acronym': 'FRMS', 'study_ids': [(4, cls.study.id)]})
        cls.enrollment = cls.env['ems.enrollment'].create({
            'student_id': cls.student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
        cls.teacher = create_role_user(cls, 'teacher', 'test_forms_teacher')
        create_role_employee(cls, cls.teacher)

    def _can_edit(self, record, user):
        return record.with_user(user).can_edit

    def test_student_form_editable_only_to_who_may_write_the_student(self):
        coexistence = create_role_user(self, 'coexistence', 'test_forms_coexistence')
        self.assertTrue(self._can_edit(self.student, self.tutor))
        self.assertFalse(self._can_edit(self.student, self.teacher))
        # Writes the private notes on their own path, without write access on the student.
        self.assertTrue(self._can_edit(self.student, coexistence))

    def test_employee_form_editable_only_to_who_may_write_that_employee(self):
        # A Head of Studies writes teachers, not the administration and services staff.
        asp = create_role_employee(self, create_role_user(self, 'secretary', 'test_forms_asp'), employee_type='asp')
        self.assertTrue(self._can_edit(self.tutor_employee, self.head_of_studies))
        self.assertFalse(self._can_edit(asp, self.head_of_studies))

    def test_enrollment_form_editable_only_to_the_office(self):
        secretary = create_role_user(self, 'secretary', 'test_forms_secretary')
        self.assertTrue(self._can_edit(self.enrollment, secretary))
        for user in (self.tutor, self.teacher, self.head_of_studies):
            self.assertFalse(self._can_edit(self.enrollment, user), user.login)

    def test_teacher_opens_an_enrollment(self):
        # The form's old user_is_admin field raised "Only admins..." just by opening one.
        record = self.enrollment.with_user(self.teacher)
        record.web_read({name: {} for name in self._form_fields(record)})

    def test_survey_form_editable_only_to_its_author(self):
        author = create_role_user(self, 'quality', 'test_forms_quality_author')
        other = create_role_user(self, 'quality', 'test_forms_quality_other')
        header = self.env['ems.limesurvey_header'].with_user(author).create(
            {'name': 'Forms survey', 'title': 'Forms survey', 'description': 'Forms survey',
             'target': 'students', 'tsv_raw_text': 'class'})
        self.assertTrue(self._can_edit(header, author))
        self.assertFalse(self._can_edit(header, other))

    def _form_fields(self, record):
        view = record.get_view(view_type='form')
        root = etree.fromstring(view['arch'])
        return [node.get('name') for node in root.iter('field')
                if not any(parent.tag == 'field' for parent in node.iterancestors())]

    def test_forms_open_for_roles_without_student_or_catalog_data(self):
        records = [self.student, self.level, self.study, self.subject, self.group]
        for role in ('settings_admin', 'asp_schedule_manager', 'quality', 'erasmus'):
            user = create_role_user(self, role, f'test_forms_{role}')
            for record in records:
                record = record.with_user(user)
                if not record.has_access('read'):
                    continue
                for name in self._form_fields(record):
                    with self.subTest(role=role, model=record._name, field=name):
                        value = record[name]
                        if record._fields[name].relational:
                            value.mapped('display_name')
