# -*- coding: utf-8 -*-

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import create_level_study, create_role_user, next_student_id


class TestHistoryRecordDelete(TransactionCase):
    """A record added by hand to the academic history by mistake (a previous record or a previous
    curriculum, issue #984) or imported from a file (issue #998) is deleted after a confirmation that
    says what is deleted; a record EMS generated from the grades is not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Course = cls.env['ems.course']
        cls.past_course = Course.create({'start': 2084, 'end': 2085})
        cls.env.company.current_course_id = Course.create({'start': 2085, 'end': 2086})
        cls.level, cls.study = create_level_study(cls, 'HRD', study={'name': 'History Delete Study'})
        cls.subject = cls.env['ems.subject'].create({
            'code': 'HRDSUB', 'acronym': 'HRDS', 'name': 'History Delete Subject',
            'study_ids': [(4, cls.study.id)]})
        cls.secretary = create_role_user(cls, 'secretary', 'test_secretary_history_delete')
        cls.head_of_studies = create_role_user(cls, 'head_of_studies', 'test_hos_history_delete')
        cls.teacher = create_role_user(cls, 'teacher', 'test_teacher_history_delete')

    def setUp(self):
        super().setUp()
        self.student = self.env['res.partner'].create({
            'name': 'History Delete Student', 'contact_type': 'student',
            'student_id': next_student_id()})
        self.external = self.env['ems.student.year_record'].create({
            'student_id': self.student.id, 'course_id': self.past_course.id,
            'study_id': self.study.id, 'study_name': self.study.display_name,
            'is_external': True, 'origin_centre_name': 'Institut Equivocat',
            'subject_record_ids': [(0, 0, {'subject_id': self.subject.id,
                                           'subject_name': self.subject.display_name})],
        })
        self.previous = self.env['ems.student.previous_curriculum_record'].create({
            'student_id': self.student.id, 'curriculum_code': 'CFPS HRD0',
            'curriculum_name': 'Previous Delete Curriculum (LOE)', 'start_year': 2010, 'end_year': 2012,
            'centre_name': 'Institut Antic',
            'line_ids': [(0, 0, {'kind': 'module', 'name': 'Old module', 'grade': '7'})],
        })

    def _wizard(self, record, user=None):
        action = (record.with_user(user) if user else record).action_open_delete_wizard()
        Wizard = self.env['ems.history_record_delete_wizard']
        if user:
            Wizard = Wizard.with_user(user)
        return Wizard.with_context(**action['context']).create({})

    def test_the_confirmation_says_what_is_deleted(self):
        summary = self._wizard(self.external).summary
        for text in ('History Delete Student', '2084-2085', 'History Delete Study',
                     'Institut Equivocat', 'Modules: 1'):
            self.assertIn(text, summary)
        summary = self._wizard(self.previous).summary
        for text in ('History Delete Student', '2010-2012', 'Previous Delete Curriculum (LOE)',
                     'Institut Antic', 'Modules: 1'):
            self.assertIn(text, summary)

    def test_the_confirmation_of_a_record_without_modules_names_its_document(self):
        self.external.write({'is_document_only': True, 'document_type': 'homologation',
                             'origin_centre_name': False, 'origin_country_id': self.env.ref('base.ma').id,
                             'subject_record_ids': [(5, 0, 0)]})
        summary = self._wizard(self.external).summary
        for text in ('History Delete Student', '2084-2085', 'Document: Homologation', 'Origin country: Morocco'):
            self.assertIn(text, summary)
        self.assertNotIn('Modules', summary)

    def test_the_secretariat_deletes_a_previous_record_with_its_modules(self):
        subject_records = self.external.subject_record_ids
        action = self._wizard(self.external, user=self.secretary).action_delete()
        self.assertFalse(self.external.exists())
        self.assertFalse(subject_records.exists())
        # Opened from its own menu: back to its list.
        self.assertEqual((action['res_model'], action['target']), ('ems.student.year_record', 'main'))

    def test_from_the_students_history_the_form_underneath_is_reloaded(self):
        line = self.env['ems.student.history_line'].search([('year_record_id', '=', self.external.id)])
        context = line.action_open_record()['context']
        action = self._wizard(self.external.with_context(**context), user=self.secretary).action_delete()
        self.assertEqual(action, {'type': 'ir.actions.client', 'tag': 'soft_reload'})

    def test_the_secretariat_deletes_a_previous_curriculum_record(self):
        lines = self.previous.line_ids
        self._wizard(self.previous, user=self.secretary).action_delete()
        self.assertFalse(self.previous.exists())
        self.assertFalse(lines.exists())

    def test_the_deletion_is_logged_on_the_student(self):
        self._wizard(self.external, user=self.secretary).action_delete()
        message = self.student.message_ids[0]
        self.assertIn('2084-2085', message.body)
        self.assertIn('History Delete Study', message.body)
        self.assertEqual(message.author_id, self.secretary.partner_id)

    def test_the_head_of_studies_may_delete_one(self):
        # Read-only on the history otherwise: the wizard deletes with elevated rights.
        self._wizard(self.previous, user=self.head_of_studies).action_delete()
        self.assertFalse(self.previous.exists())

    def test_a_record_generated_by_ems_is_not_deleted(self):
        self.external.sudo().write({'is_external': False})
        with self.assertRaises(UserError):
            self.external.action_open_delete_wizard()
        wizard = self.env['ems.history_record_delete_wizard'].create({'year_record_id': self.external.id})
        with self.assertRaises(UserError):
            wizard.action_delete()
        self.assertTrue(self.external.exists())

    def test_a_teacher_may_not_delete_one(self):
        with self.assertRaises(AccessError):
            self.env['ems.history_record_delete_wizard'].with_user(self.teacher).create(
                {'previous_curriculum_record_id': self.previous.id})
        wizard = self.env['ems.history_record_delete_wizard'].create(
            {'previous_curriculum_record_id': self.previous.id})
        with self.assertRaises(UserError):
            wizard.with_user(self.teacher).action_delete()
        self.assertTrue(self.previous.exists())

    # --- records imported from a file (issue #998) ---

    def _import_record(self, user):
        """A year record created the way Odoo's import from a file creates it."""
        result = self.env['ems.student.year_record'].with_user(user).with_context(import_file=True).load(
            ['student_id/.id', 'course_id/.id', 'study_name'],
            [[str(self.student.id), str(self.past_course.id), 'Imported Delete Study']])
        self.assertFalse(result['messages'])
        return self.env['ems.student.year_record'].browse(result['ids'])

    def test_the_secretariat_deletes_a_record_imported_from_a_file(self):
        self.external.unlink()  # one record per student and course
        imported = self._import_record(self.secretary)
        self.assertTrue(imported.is_imported)
        self.assertFalse(imported.is_external)
        self.assertIn('Imported Delete Study', self._wizard(imported, user=self.secretary).summary)
        self._wizard(imported, user=self.secretary).action_delete()
        self.assertFalse(imported.exists())

    def test_only_the_import_flags_a_record_as_imported(self):
        self.external.unlink()
        vals = {'student_id': self.student.id, 'course_id': self.past_course.id}
        with self.assertRaises(UserError):
            self.env['ems.student.year_record'].with_user(self.secretary).create({**vals, 'is_imported': True})
        record = self.env['ems.student.year_record'].create(vals)
        self.assertFalse(record.is_imported)
        with self.assertRaises(UserError):
            record.with_user(self.secretary).action_open_delete_wizard()

    def test_a_generated_record_cannot_be_flagged_as_imported(self):
        self.external.sudo().write({'is_external': False})
        with self.assertRaises(UserError):
            self.external.with_user(self.secretary).write({'is_imported': True})
        with self.assertRaises(UserError):
            self.external.with_user(self.secretary).with_context(import_file=True).write({'is_imported': True})
        self.assertFalse(self.external.is_imported)
