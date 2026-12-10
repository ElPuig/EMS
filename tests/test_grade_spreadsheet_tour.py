import base64
import io

import openpyxl

from odoo.tests.common import HttpCase, tagged

from .test_grade_spreadsheet import build_grade_spreadsheet_fixture


@tagged('post_install', '-at_install')
class TestGradeSpreadsheetTour(HttpCase):
    """Issue #961: the upload of a filled-in template, from the session's "Actions", as its teacher."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_grade_spreadsheet_fixture(cls, 'TGST')

    def test_upload_from_the_session(self):
        session = self.grade_session.with_user(self.teacher_user)
        session.action_download_grade_template()
        template = self.env['ems.grade_spreadsheet_wizard'].search([('grade_subject_id', '=', session.id)], order='id desc', limit=1)
        workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(template.file)))
        sheet = workbook.worksheets[0]
        header = [cell.value for cell in sheet[1]]
        sheet.cell(2, header.index('RA1') + 1).value = 6
        sheet.cell(3, header.index('Comments') + 1).value = 'Imported comment'
        buffer = io.BytesIO()
        workbook.save(buffer)
        self.env['ir.attachment'].create({
            'name': 'ems_grade_spreadsheet_tour.xlsx', 'datas': base64.b64encode(buffer.getvalue()),
            'res_model': 'ems.grade_subject', 'res_id': self.grade_session.id,
        })
        self.start_tour('/odoo', 'ems_grade_spreadsheet_upload', login=self.teacher_user.login)
        lines = self.grade_session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student_a and line.outcome_id == self.ra1)
        self.assertEqual(lines.score, 6)
        self.assertEqual(self.grade_session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student_b).notes, 'Imported comment')
