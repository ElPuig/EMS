import importlib.util
import os

from odoo.tests.common import TransactionCase, tagged

from .common import create_level_study, next_student_id


@tagged('post_install', '-at_install')
class TestPfiOutcomes(TransactionCase):
    """Issue #995: every module of a PFI profile has the learning outcomes (RA) of its official
    curriculum, so its evaluation session lists the students; and the sessions created before the
    outcomes existed get their lines."""

    PFI_STUDY = 'ems.study_pfi_ag10_ao_2024'
    # Learning outcomes per module of the PFI AG01 profile (official curriculum, 2024 versions).
    EXPECTED = {'E001': 2, 'MP': 4, 'MPRL': 2, 'MFG1': 6, 'MFG2': 4, 'MFG3': 6, 'MFG4': 7}

    def test_pfi_modules_have_their_outcomes(self):
        study = self.env.ref(self.PFI_STUDY)
        subjects = study.subject_ids.filtered(lambda subject: subject.code in self.EXPECTED)
        self.assertEqual(set(subjects.mapped('code')), set(self.EXPECTED))
        for subject in subjects:
            self.assertEqual(len(subject.outcome_ids), self.EXPECTED[subject.code], subject.code)
            self.assertEqual(
                subject.outcome_ids.mapped('acronym'),
                [f"RA{number}" for number in range(1, self.EXPECTED[subject.code] + 1)], subject.code)

    def _post_migrate(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'migrations', '18.0.0.55.11', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_post_migrate_18_0_0_55_11', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_migration_fills_sessions_without_outcome_lines(self):
        level, study = create_level_study(self, 'T995', level={'name': 'Test 995 Level'}, study={
            'code': 'T995ST', 'acronym': 'T95', 'name': 'Test 995 Study',
        })
        group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id,
        })
        students = self.env['res.partner']
        for number in range(2):
            students |= self.env['res.partner'].create({
                'name': f'Student 995 {number}', 'contact_type': 'student', 'student_id': next_student_id()})
        subjects = {}
        for code in ('T995A', 'T995B'):
            subjects[code] = self.env['ems.subject'].create({
                'code': code, 'acronym': code, 'name': f'Subject {code}', 'study_ids': [(4, study.id)]})
            for student in students:
                self.env['ems.enrollment'].create({
                    'student_id': student.id, 'group_id': group.id, 'subject_id': subjects[code].id})
        sessions = {}
        for code, subject in subjects.items():
            sessions[code] = self.env['ems.grade_subject'].create({
                'group_id': group.id, 'subject_id': subject.id, 'round': '1'})
            sessions[code].fill_students()
            self.assertEqual(len(sessions[code].grade_subject_line_ids), 2)
            self.assertFalse(sessions[code].grade_outcome_line_ids)

        # The outcomes arrive with the catalog; one session already has a grade written by a teacher.
        for code, subject in subjects.items():
            for number in (1, 2, 3):
                self.env['ems.outcome'].create({
                    'code': f'{code}_0{number}RA', 'acronym': f'RA{number}', 'name': f'Outcome {number}',
                    'subject_id': subject.id})
        # The state the migration finds: since issue #997 a new outcome adds its lines by itself.
        for session in sessions.values():
            session.grade_outcome_line_ids.unlink()
        sessions['T995B'].grade_subject_line_ids[:1].write({'notes': 'Written by the teacher'})

        self._post_migrate().fill_sessions_without_outcome_lines(self.env)

        self.assertEqual(len(sessions['T995A'].grade_outcome_line_ids), 6)
        self.assertEqual(len(sessions['T995A'].grade_subject_line_ids), 2)
        self.assertFalse(sessions['T995B'].grade_outcome_line_ids, "A session with grades is left alone")
