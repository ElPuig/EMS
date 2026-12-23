import io
from datetime import timedelta
from unittest.mock import patch

from odoo.addons.base.models.ir_actions_report import IrActionsReport
from odoo.tests.common import tagged
from odoo.tools.pdf import PdfFileReader, PdfFileWriter

from .test_erasmus_records import ErasmusRecordsCase


@tagged('post_install', '-at_install')
class TestErasmusSpeed(ErasmusRecordsCase):
    """What must not grow with the number of participants: the queries of the two lists, and the PDFs of
    a project's ZIP, each of which starts wkhtmltopdf (about two seconds)."""

    def _queries(self, records, field):
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        records.with_user(self.erasmus_user).web_read({field: {}})
        return self.env.cr.sql_log_count - before

    def _assert_no_query_per_row(self, records, field):
        self._queries(records, field)  # what the first call of the test loads once
        self.assertLessEqual(self._queries(records, field), self._queries(records[:1], field))

    def _assessed(self):
        first, second = self._on_project()
        for number, mobility in enumerate((first, second), start=1):
            self.env['ems.erasmus.self_assessment'].create({
                'mobility_id': mobility.id, 'week': 1, 'date_from': '2027-06-01', 'date_to': '2027-06-07',
                'answer_ids': [(0, 0, {'question': "What did you do?", 'kind': 'text',
                                       'text': f"Answer {number}"})]})
        return first, second

    def test_the_mobilities_list_has_no_query_per_row(self):
        first, second = self._on_project()
        self._assert_no_query_per_row(first | second, 'record_progress')

    def test_the_applications_list_has_no_query_per_row(self):
        first, second = self._on_project()
        self._assert_no_query_per_row(first.application_id | second.application_id, 'course_strike_count')

    def test_conduct_warnings_are_each_student_s_own_of_this_course(self):
        first, second = self._on_project()
        start = self.env['ems.erasmus.call']._ems_course_start(first.call_id.course_id)
        teacher = self.env['hr.employee'].create({'name': 'Erasmus speed teacher'})
        last_year = start - timedelta(days=30)
        self.env['ems.strike'].create([
            {'student_id': student.id, 'teacher_id': teacher.id, 'date': date} for student, date in (
                (first.partner_id, start), (first.partner_id, last_year), (second.partner_id, start), (second.partner_id, start))])
        applications = first.application_id | second.application_id
        applications.invalidate_recordset()
        self.assertEqual(applications.mapped('course_strike_count'), [1, 2], "Last year's do not count.")

    def test_a_project_zip_makes_the_self_assessments_together(self):
        first, second = self._assessed()
        renders = []

        def wkhtmltopdf(_report, bodies, **_kwargs):
            """One page per document, 100 wide for "Answer 1" and 200 for "Answer 2": whose page is whose."""
            renders.append(len(bodies))
            writer = PdfFileWriter()
            for body in bodies:
                writer.addBlankPage(width=200 if 'Answer 2' in str(body) else 100, height=100)
            content = io.BytesIO()
            writer.write(content)
            return content.getvalue()

        self.env = self.env(context={**self.env.context, 'force_report_rendering': True})
        with patch.object(IrActionsReport, '_run_wkhtmltopdf', wkhtmltopdf), \
                patch.object(IrActionsReport, 'get_wkhtmltopdf_state', lambda _report: 'ok'):
            names, contents, _export = self._export(self.erasmus_user, scope='project', project_id=self.project.id)
        self.assertEqual(renders.count(2), 1, "Both in one go.")
        for mobility, width in ((first, 100), (second, 200)):
            [name] = [name for name in names if f'ALU{mobility.id:05d}_' in name and name.endswith('self-assessment.pdf')]
            page = PdfFileReader(io.BytesIO(contents[name])).getPage(0)
            self.assertEqual(float(page.mediaBox.getWidth()), width, "Each one's file carries their own answers.")
