import base64
import io
from datetime import date

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import create_level_study_group, create_role_employee, create_role_user, next_student_id


def build_grade_spreadsheet_fixture(cls, prefix):
    """A subject with RA1, RA2 and RA10 (so the natural order shows), a planning giving the work
    placement a weight, two students and a teacher of their own session. Shared with the tour."""
    cls.level, cls.study, cls.group = create_level_study_group(
        cls, prefix, study={'code': f'{prefix}001', 'name': f'Test Study {prefix}', 'date': date.today()})
    cls.subject = cls.env['ems.subject'].create({
        'code': f'{prefix}001', 'acronym': prefix, 'name': f'Test Subject {prefix}', 'study_ids': [(4, cls.study.id)],
    })
    cls.outcomes = cls.env['ems.outcome'].browse()
    for number in (10, 1, 2):
        cls.outcomes |= cls.env['ems.outcome'].create({
            'code': f'{prefix}001_{number:02d}RA', 'acronym': f'RA{number}', 'name': f'Outcome {number} {prefix}',
            'subject_id': cls.subject.id,
        })
    cls.ra10, cls.ra1, cls.ra2 = cls.outcomes
    cls.planning = cls.env['ems.planning'].create({
        'study_id': cls.study.id, 'subject_id': cls.subject.id,
        'internal_ponderation': 90.0, 'external_ponderation': 10.0,
        'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                 for outcome, weight in ((cls.ra1, 40.0), (cls.ra2, 40.0), (cls.ra10, 20.0))],
    })
    # Bea sorts after Ada by last name, whatever order they are created in.
    cls.student_b = cls.env['res.partner'].create({
        'name': 'Bea Beta', 'firstname': 'Bea', 'lastname': 'Beta', 'contact_type': 'student',
        'student_id': next_student_id(), 'email': f'bea.{prefix.lower()}@example.com',
    })
    cls.student_a = cls.env['res.partner'].create({
        'name': 'Ada Alpha', 'firstname': 'Ada', 'lastname': 'Alpha', 'contact_type': 'student',
        'student_id': next_student_id(), 'email': f'ada.{prefix.lower()}@example.com',
    })
    for student in (cls.student_a, cls.student_b):
        cls.env['ems.enrollment'].create({'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
    cls.teacher_user = create_role_user(cls, 'teacher', f'{prefix.lower()}_teacher')
    cls.teacher = create_role_employee(cls, cls.teacher_user)
    cls.grade_session = make_grade_spreadsheet_session(cls, '1')


def make_grade_spreadsheet_session(cls, round_):
    session = cls.env['ems.grade_subject'].create({
        'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': round_, 'teacher_id': cls.teacher.id,
    })
    session.fill_students()
    return session


class TestGradeSpreadsheet(TransactionCase):
    """Issue #961: a session's grades and comments downloaded as an .xlsx and uploaded back."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_grade_spreadsheet_fixture(cls, 'TGSS')

    def _make_session(self, round_):
        return make_grade_spreadsheet_session(self, round_)

    def test_nobody_else_reaches_somebody_elses_file(self):
        """The wizard is open to every internal user and holds students' data: Odoo does not limit
        transient records to their creator by itself, a record rule does."""
        self.grade_session.with_user(self.teacher_user).action_upload_grades()
        wizard = self.env['ems.grade_spreadsheet_wizard'].search(
            [('grade_subject_id', '=', self.grade_session.id)], order='id desc', limit=1)
        wizard.with_user(self.teacher_user).write({'file_name': 'mine.xlsx'})
        other = create_role_user(self, 'secretary', 'tgss_other')
        self.assertFalse(wizard.with_user(other).search([('id', '=', wizard.id)]))
        for attempt in (lambda record: record.read(['file']), lambda record: record.write({'file_name': 'theirs.xlsx'})):
            self.env.invalidate_all()
            with self.assertRaises(AccessError):
                attempt(wizard.with_user(other))

    # --- helpers -------------------------------------------------------------------------------

    def _line(self, session, student, outcome):
        return session.grade_outcome_line_ids.filtered(lambda line: line.student_id == student and line.outcome_id == outcome)

    def _subject_line(self, session, student):
        return session.grade_subject_line_ids.filtered(lambda line: line.student_id == student)

    def _template(self, session=None):
        session = (session or self.grade_session).with_user(self.teacher_user)
        session.action_download_grade_template()
        wizard = self.env['ems.grade_spreadsheet_wizard'].search([('grade_subject_id', '=', session.id)], order='id desc', limit=1)
        return wizard, openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.file)))

    def _rows(self, workbook):
        return [list(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]

    def _edit(self, workbook, edits):
        """Set {(row number, header): value} on the first sheet."""
        sheet = workbook.worksheets[0]
        header = [cell.value for cell in sheet[1]]
        for (row, column), value in edits.items():
            sheet.cell(row, header.index(column) + 1).value = value
        return workbook

    def _encode(self, workbook):
        buffer = io.BytesIO()
        workbook.save(buffer)
        return base64.b64encode(buffer.getvalue())

    def _upload(self, workbook_or_file, session=None):
        session = (session or self.grade_session).with_user(self.teacher_user)
        action = session.action_upload_grades()
        wizard = self.env['ems.grade_spreadsheet_wizard'].with_user(self.teacher_user).browse(action['res_id'])
        data = workbook_or_file if isinstance(workbook_or_file, bytes) else self._encode(workbook_or_file)
        wizard.write({'file': data, 'file_name': 'grades.xlsx'})
        wizard.action_check()
        return wizard

    # --- download ------------------------------------------------------------------------------

    def test_template_layout_and_values(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        self._line(self.grade_session, self.student_a, self.ra2).write({'is_pdac': True})
        self._subject_line(self.grade_session, self.student_a).write({'notes': 'Good work', 'external_score': 8, 'external_is_scored': True})
        wizard, workbook = self._template()
        rows = self._rows(workbook)
        self.assertEqual(rows[0], ['IDALU', 'Last name', 'First name', 'Email', 'RA1', 'RA2', 'RA10', 'External', 'Comments'])
        self.assertEqual(rows[1], [self.student_a.student_id, 'Alpha', 'Ada', self.student_a.email, 7, 'P', None, 8, 'Good work'])
        self.assertEqual(rows[2][:5], [self.student_b.student_id, 'Beta', 'Bea', self.student_b.email, None])
        self.assertEqual(wizard.file_name, f'{self.group.name} TGSS 1a.xlsx')
        # Free to sort and to add rows or columns of the teacher's own; only the header row is frozen,
        # so the analysis texts merged across the columns are not split.
        self.assertFalse(workbook.worksheets[0].protection.sheet)
        self.assertEqual(workbook.worksheets[0].freeze_panes, 'A2')

    def test_template_without_placement_weight_has_no_external_column(self):
        self.planning.write({'internal_ponderation': 100.0, 'external_ponderation': 0.0})
        self.grade_session._ems_refresh_weights()
        _wizard, workbook = self._template()
        self.assertNotIn('External', self._rows(workbook)[0])

    def test_template_locks_outcomes_passed_before(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        second = self._make_session('2')
        _wizard, workbook = self._template(second)
        sheet = workbook.worksheets[0]
        self.assertEqual(sheet.cell(2, 5).value, 7)
        self.assertEqual(sheet.cell(2, 5).fill.fgColor.rgb, 'FFD9D9D9', "RA1 was passed in the 1st evaluation: grey")
        self.assertNotEqual(sheet.cell(2, 6).fill.fgColor.rgb, 'FFD9D9D9')

    def test_download_refused_without_edit_rights(self):
        other_user = create_role_user(self, 'teacher', 'tgss_other_teacher', name='Test Other Teacher TGSS')
        create_role_employee(self, other_user)
        with self.assertRaises(UserError):
            self.grade_session.with_user(other_user).action_download_grade_template()
        with self.assertRaises(UserError):
            self.grade_session.with_user(other_user).action_upload_grades()

    # --- upload --------------------------------------------------------------------------------

    def test_template_uploaded_untouched_changes_nothing(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        _wizard, workbook = self._template()
        upload = self._upload(workbook)
        self.assertFalse(upload.has_changes)
        self.assertFalse(upload.issues_html)

    def test_upload_replaces_grades_and_comments(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        self._subject_line(self.grade_session, self.student_b).write({'notes': 'Old comment'})
        _wizard, workbook = self._template()
        self._edit(workbook, {
            (2, 'RA1'): 4, (2, 'RA2'): 'pdac', (2, 'RA10'): '9', (2, 'External'): 6,
            (3, 'RA1'): '5,0', (3, 'Comments'): 'New comment',
        })
        upload = self._upload(workbook)
        self.assertIn('5 grade(s), 1 comment(s) and 0 section(s)', upload.summary)
        self.assertTrue(upload.has_changes)
        upload.action_import()
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 4)
        self.assertTrue(self._line(self.grade_session, self.student_a, self.ra2).is_pdac)
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra10).score, 9)
        self.assertEqual(self._subject_line(self.grade_session, self.student_a).external_score, 6)
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra1).score, 5)
        self.assertEqual(self._subject_line(self.grade_session, self.student_b).notes, 'New comment')

    def test_empty_cells_keep_the_current_values(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        self._subject_line(self.grade_session, self.student_a).write({'notes': 'Keep me'})
        _wizard, workbook = self._template()
        self._edit(workbook, {(2, 'RA1'): None, (2, 'Comments'): '  ', (2, 'RA2'): 6})
        self._upload(workbook).action_import()
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 7)
        self.assertEqual(self._subject_line(self.grade_session, self.student_a).notes, 'Keep me')
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra2).score, 6)

    def test_requested_convalidation_only_takes_the_comment(self):
        """Issue #1091: "VR" instead of the grades, whatever is typed over it ignored."""
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        self._subject_line(self.grade_session, self.student_a).with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        _wizard, workbook = self._template()
        self.assertEqual(self._rows(workbook)[1][4:8], ['VR'] * 4)
        self.assertFalse(self._upload(workbook).issues_html)
        self._edit(workbook, {(2, 'RA1'): 4, (2, 'External'): 6, (2, 'Comments'): 'Waiting', (3, 'RA1'): 5})
        upload = self._upload(workbook)
        self.assertIn('1 student(s) will be ignored', upload.summary)
        upload.action_import()
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 7)
        self.assertFalse(self._subject_line(self.grade_session, self.student_a).external_is_scored)
        self.assertEqual(self._subject_line(self.grade_session, self.student_a).notes, 'Waiting')
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra1).score, 5)

    def test_locked_outcome_is_counted_and_left(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'score': 7, 'is_scored': True})
        second = self._make_session('2')
        _wizard, workbook = self._template(second)
        self._edit(workbook, {(2, 'RA1'): 3, (2, 'RA2'): 6})
        upload = self._upload(workbook, second)
        self.assertIn('1 grade(s), 0 comment(s)', upload.summary)
        self.assertIn('1 cell(s) will be ignored', upload.summary)
        upload.action_import()
        self.assertEqual(self._line(second, self.student_a, self.ra1).score, 7)
        self.assertEqual(self._line(second, self.student_a, self.ra2).score, 6)

    def test_decimals_are_rounded_like_the_grid(self):
        _wizard, workbook = self._template()
        self._edit(workbook, {(2, 'RA1'): 6.49, (2, 'RA2'): '6,5', (3, 'RA1'): 9.5, (3, 'RA2'): 0.4})
        upload = self._upload(workbook)
        self.assertFalse(upload.issues_html)
        upload.action_import()
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 6)
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra2).score, 7)
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra1).score, 10)
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra2).score, 0)

    def test_invalid_values_are_reported_and_not_imported(self):
        _wizard, workbook = self._template()
        # Provisional is the column's mark, never typed (issue #931): "6*" is not a grade, as in the grid.
        self._edit(workbook, {(2, 'RA1'): 11, (2, 'RA2'): '6*', (2, 'RA10'): 'abc', (2, 'External'): 'P', (3, 'RA1'): 8})
        upload = self._upload(workbook)
        issues = upload.issues_html
        for value in ('«11»', '«6*»', '«abc»'):
            self.assertIn(value, issues)
        self.assertIn('Row 2, External: P', issues)
        self.assertIn('1 grade(s)', upload.summary)
        upload.action_import()
        self.assertFalse(self._line(self.grade_session, self.student_a, self.ra1).is_scored)
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra1).score, 8)

    def test_pdac_not_accepted_in_second_sitting(self):
        sitting = self._make_session('4')
        _wizard, workbook = self._template(sitting)
        self._edit(workbook, {(2, 'RA1'): 'P'})
        upload = self._upload(workbook, sitting)
        self.assertIn('is not possible here', upload.issues_html)
        self.assertFalse(upload.has_changes)

    def test_carried_pdac_needs_the_head_of_studies(self):
        self._line(self.grade_session, self.student_a, self.ra1).write({'is_pdac': True})
        second = self._make_session('2')
        _wizard, workbook = self._template(second)
        self._edit(workbook, {(2, 'RA1'): 6})
        upload = self._upload(workbook, second)
        self.assertIn('Head of Studies', upload.issues_html)
        self.assertFalse(upload.has_changes)

    def test_key_columns_carry_a_note(self):
        _wizard, workbook = self._template()
        sheet = workbook.worksheets[0]
        for col in (1, 4):  # IDALU, Email
            self.assertIn('identifies the student', sheet.cell(1, col).comment.text)
        self.assertIsNone(sheet.cell(1, 2).comment)

    def test_rows_matched_by_idalu_or_email_in_any_order(self):
        _wizard, workbook = self._template()
        sheet = workbook.worksheets[0]
        sheet.move_range('E1:E3', rows=0, cols=10)  # RA1 moved to the far right
        sheet.cell(1, 2).value = 'Cognoms'  # a Catalan header is also recognised
        sheet.cell(3, 1).value = 'TYPO'  # Bea: a mistyped IDALU, matched by her email
        sheet.cell(2, 15).value, sheet.cell(3, 15).value = 3, 4
        sheet.cell(4, 1).value, sheet.cell(4, 15).value = 'NOBODY', 5
        sheet.cell(5, 1).value, sheet.cell(5, 15).value = self.student_a.student_id, 9
        sheet.cell(1, 16).value = 'Mystery'
        upload = self._upload(workbook)
        self.assertIn('2 grade(s)', upload.summary)
        # A student of another list (e.g. repeating a module) is only counted, not listed.
        self.assertIn('1 row(s) are ignored because neither their IDALU nor their email matches a student', upload.summary)
        self.assertNotIn('NOBODY', upload.issues_html)
        for text in ('Row 5: Ada Alpha is already in an earlier row', 'are ignored: Mystery'):
            self.assertIn(text, upload.issues_html)
        upload.action_import()
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 3)
        self.assertEqual(self._line(self.grade_session, self.student_b, self.ra1).score, 4)

    def test_files_that_cannot_be_used_are_refused(self):
        other = openpyxl.Workbook()
        other.active.append(['Name', 'Grade'])
        no_keys = openpyxl.Workbook()
        no_keys.active.append(['Last name', 'RA1'])
        for data in (base64.b64encode(b'not a spreadsheet'), other, no_keys):
            with self.assertRaises(UserError):
                self._upload(data)

    def test_row_without_idalu_nor_email_is_reported(self):
        _wizard, workbook = self._template()
        self._edit(workbook, {(3, 'IDALU'): None, (3, 'Email'): None, (3, 'RA1'): 5})
        upload = self._upload(workbook)
        self.assertIn('Row 3 has neither an IDALU nor an email', upload.issues_html)
        self.assertFalse(upload.has_changes)

    def test_file_of_another_session_is_refused(self):
        _wizard, workbook = self._template()
        other = self._make_session('2')
        with self.assertRaises(UserError):
            self._upload(workbook, other)

    def test_import_rereads_the_session_state(self):
        _wizard, workbook = self._template()
        self._edit(workbook, {(2, 'RA1'): 6})
        upload = self._upload(workbook)
        self.grade_session.evaluation_id.state = 'board'  # superuser: moves on while the wizard is open
        with self.assertRaises(UserError):
            upload.action_import()

    # --- evaluation analysis -------------------------------------------------------------------
    # Under the two students and a blank row: the title (row 5), then one row per section (6 to 9).

    def test_template_carries_the_analysis(self):
        self.grade_session.analysis_results = 'Most of them passed.'
        _wizard, workbook = self._template()
        sheet = workbook.worksheets[0]
        self.assertEqual(sheet.cell(5, 1).value, 'Evaluation analysis (mandatory)')
        self.assertEqual([(sheet.cell(row, 1).value, sheet.cell(row, 2).value) for row in (6, 7)],
                         [('Results analysis', 'Most of them passed.'), ('Improvement proposals', None)])
        self.assertEqual(sheet.cell(9, 1).value, 'Harmonization analysis')
        self.assertNotEqual(sheet.cell(6, 2).fill.fgColor.rgb, 'FFD9D9D9')

    def test_upload_writes_the_analysis(self):
        self.grade_session.analysis_planning = 'Keep me'
        _wizard, workbook = self._template()
        sheet = workbook.worksheets[0]
        sheet.cell(6, 2).value = 'Results text'
        sheet.cell(8, 2).value = None  # empty: the planning text stays
        # A section row moved elsewhere (the sheet sorted, say) is still read by its label.
        sheet.cell(7, 1).value = None
        sheet.cell(15, 1).value, sheet.cell(15, 2).value = 'Improvement proposals', 'Improvements text'
        upload = self._upload(workbook)
        self.assertIn('0 grade(s), 0 comment(s) and 2 section(s)', upload.summary)
        self.assertFalse(upload.issues_html)
        upload.action_import()
        self.assertEqual((self.grade_session.analysis_results, self.grade_session.analysis_improvements,
                          self.grade_session.analysis_planning), ('Results text', 'Improvements text', 'Keep me'))

    def test_analysis_left_when_it_cannot_be_written(self):
        # Ready to publish: the Head of Studies corrects grades, but nobody writes the analysis (issue #921).
        head = create_role_user(self, 'head_of_studies', 'tgss_head', name='Test Head TGSS')
        self.grade_session.evaluation_id.state = 'ready'
        session = self.grade_session.with_user(head)
        session.action_download_grade_template()
        wizard = self.env['ems.grade_spreadsheet_wizard'].search([('grade_subject_id', '=', session.id)], order='id desc', limit=1)
        workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.file)))
        sheet = workbook.worksheets[0]
        self.assertEqual(sheet.cell(6, 2).fill.fgColor.rgb, 'FFD9D9D9')
        sheet.cell(6, 2).value = 'Not allowed'
        self._edit(workbook, {(2, 'RA1'): 5})
        upload = self.env['ems.grade_spreadsheet_wizard'].with_user(head).browse(session.action_upload_grades()['res_id'])
        upload.write({'file': self._encode(workbook)})
        upload.action_check()
        self.assertIn('Results analysis: the evaluation analysis cannot be written', upload.issues_html)
        upload.action_import()
        self.assertFalse(self.grade_session.analysis_results)
        self.assertEqual(self._line(self.grade_session, self.student_a, self.ra1).score, 5)
