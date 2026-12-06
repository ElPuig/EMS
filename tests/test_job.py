import importlib.util
from pathlib import Path

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, next_student_id


class TestJob(TransactionCase):
    """hr.job's own fields, and what changing a position's security group does to the people
    holding it. Assigning/removing the position on one employee is covered from hr.employee's
    side by test_employee_role_group_sync.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_orientation = cls.env.ref('ems.group_orientation')
        cls.group_reader = cls.env.ref('ems.group_student_data_reader')
        cls.group_secretary = cls.env.ref('ems.group_secretary')
        cls.job = cls.env['hr.job'].create({'name': 'Job 832', 'employee_type': 'asp'})

    def _holder(self, login):
        user = self.env['res.users'].with_context(no_reset_password=True).create({'name': login, 'login': login})
        employee = self.env['hr.employee'].create(
            {'name': login, 'employee_type': 'asp', 'user_id': user.id, 'job_id': self.job.id})
        return user, employee

    def test_changing_the_group_syncs_the_holders(self):
        user, _employee = self._holder('job832_holder')
        archived_user, archived = self._holder('job832_archived')
        archived.active = False
        self.job.group_id = self.group_orientation
        for holder in (user, archived_user):
            self.assertIn(self.group_orientation, holder.groups_id)
        self.job.group_id = self.group_secretary
        self.assertIn(self.group_secretary, user.groups_id)
        self.assertNotIn(self.group_orientation, user.groups_id)
        self.job.group_id = False
        self.assertNotIn(self.group_secretary, user.groups_id)

    def test_writing_the_same_group_again_syncs_nobody(self):
        """Every upgrade rewrites the catalog's positions with the group they already have."""
        self.job.group_id = self.group_orientation
        user, _employee = self._holder('job832_same')
        user.write({'groups_id': [(3, self.group_orientation.id)]})
        self.job.group_id = self.group_orientation
        self.assertNotIn(self.group_orientation, user.groups_id)

    def test_deleting_the_position_revokes_its_group(self):
        self.job.group_id = self.group_orientation
        user, _employee = self._holder('job832_unlink')
        self.job.unlink()
        self.assertNotIn(self.group_orientation, user.groups_id)
        self.assertNotIn(self.group_reader, user.groups_id)

    def test_only_administrators_set_the_security_group(self):
        """HR officers (secretary, Head of Studies...) write hr.job, but must not grant permissions."""
        secretary = create_role_user(self, 'secretary', 'job832_secretary')
        Job = self.env['hr.job'].with_user(secretary)
        with self.assertRaises(AccessError):
            self.job.with_user(secretary).write({'group_id': self.group_orientation.id})
        with self.assertRaises(AccessError):
            Job.create({'name': 'Job 832 secretary', 'employee_type': 'asp', 'group_id': self.group_orientation.id})
        with self.assertRaises(AccessError):
            Job.with_context(default_group_id=self.group_orientation.id).create(
                {'name': 'Job 832 context', 'employee_type': 'asp'})
        copied = self.env.ref('ems.job_secretary').with_user(secretary).copy({'name': 'Job 832 copy'})
        self.assertFalse(copied.sudo().group_id)
        self.job.with_user(secretary).write({'name': 'Job 832 renamed'})
        admin = create_role_user(self, 'academic_admin', 'job832_admin')
        self.job.with_user(admin).write({'group_id': self.group_orientation.id})
        self.assertEqual(self.job.group_id, self.group_orientation)

    def test_employee_manager_assigns_a_position_with_a_group(self):
        secretary = create_role_user(self, 'secretary', 'job832_assigner')
        user, employee = self._holder('job832_target')
        employee.job_id = False
        self.job.group_id = self.group_orientation
        employee.with_user(secretary).write({'job_id': self.job.id})
        self.assertIn(self.group_orientation, user.groups_id)

    def test_linking_a_user_grants_the_position_group(self):
        """A position given before the account exists: on creating the employee or linking it."""
        self.job.group_id = self.group_orientation
        Users = self.env['res.users'].with_context(no_reset_password=True)
        first = Users.create({'name': 'Link 832 a', 'login': 'job832_link_a'})
        create_role_employee(self, first, employee_type='asp', job_id=self.job.id)
        later = self.env['hr.employee'].create({'name': 'Link 832 b', 'employee_type': 'asp', 'job_id': self.job.id})
        second = Users.create({'name': 'Link 832 b', 'login': 'job832_link_b'})
        later.user_id = second
        for user in (first, second):
            self.assertIn(self.group_orientation, user.groups_id)

    def test_social_integrator_reaches_what_the_guidance_team_does(self):
        job = self.env.ref('ems.job_social_integrator')
        self.assertEqual((job.employee_type, job.group_id), ('asp', self.group_orientation))
        user = self.env['res.users'].with_context(no_reset_password=True).create(
            {'name': 'TIS 832', 'login': 'job832_tis'})
        create_role_employee(self, user, employee_type='asp', job_id=job.id)
        student = self.env['res.partner'].create({'name': 'Student 832', 'contact_type': 'student', 'student_id': next_student_id()})
        as_tis = student.with_user(user)
        as_tis.write({'special_needs': 'nee_a'})
        as_tis.write({'private_notes': '<p>Note 832</p>'})
        self.assertEqual(student.special_needs, 'nee_a')
        self.assertIn('Note 832', as_tis.private_notes)
        user.employee_id.job_id = False
        for group in (self.group_orientation, self.group_reader):
            self.assertNotIn(group, user.groups_id)


class TestJobMigration(TransactionCase):
    """migrations/18.0.0.55.7: the positions created by hand in production."""

    def _migrate(self):
        path = Path(__file__).resolve().parent.parent / 'migrations' / '18.0.0.55.7' / 'pre-migrate.py'
        spec = importlib.util.spec_from_file_location('migrate_55_7', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.env.flush_all()
        module.migrate(self.env.cr, '18.0.0.55.6')
        self.env.invalidate_all()

    def _remove_xmlid(self):
        """An installation from before this version: the position exists only if made by hand."""
        self.env.ref('ems.job_social_integrator').unlink()

    def test_links_the_hand_made_social_integrator(self):
        self._remove_xmlid()
        job = self.env['hr.job'].create({'name': 'Integració social'})
        self._migrate()
        self.assertEqual(self.env.ref('ems.job_social_integrator'), job)
        self.assertFalse(self.env['ir.model.data'].search(
            [('module', '=', 'ems'), ('name', '=', 'job_social_integrator')]).noupdate)

    def test_does_nothing_without_it(self):
        self._remove_xmlid()
        self._migrate()
        self.assertFalse(self.env.ref('ems.job_social_integrator', raise_if_not_found=False))

    def test_types_the_hand_made_teacher_positions(self):
        substitute = self.env['hr.job'].create({'name': 'Professor/a (substitut/a)'})
        untyped = self.env['hr.job'].create({'name': 'Something else 832'})
        typed = self.env['hr.job'].create({'name': 'Professor 832', 'employee_type': 'asp'})
        self._migrate()
        self.assertEqual(substitute.employee_type, 'teacher')
        self.assertFalse(untyped.employee_type)
        self.assertEqual(typed.employee_type, 'asp')
