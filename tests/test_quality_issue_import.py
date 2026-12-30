# -*- coding: utf-8 -*-

import base64
import io
from datetime import date, datetime, timedelta

import openpyxl

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email

POST = 'Responsable de proves Zeta'
GROUP = 'Grup de proves Zeta'
MEMBER_EMAIL = 'qimport.member@example.com'


def filled_template(wizard, records, actions=(), evolution=()):
    """The template `wizard` gives out, filled as a user would: rows of {column key: value} per
    sheet, (value, address) for a cell with a hyperlink. Returned base64, ready to upload."""
    wizard.action_download_template()
    workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.template_file)))
    sheets = {str(sheet.cell(row=1, column=1).value).split('.')[0]: sheet for sheet in workbook.worksheets}
    for kind, rows in (('records', records), ('actions', actions), ('evolution', evolution)):
        sheet = sheets[kind]
        columns = {str(cell.value).split('.', 1)[1]: cell.column for cell in sheet[1] if cell.value}
        for row, values in enumerate(rows, 3):
            for key, value in values.items():
                if isinstance(value, tuple):
                    sheet.cell(row=row, column=columns[key], value=value[0]).hyperlink = value[1]
                else:
                    sheet.cell(row=row, column=columns[key], value=value)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return base64.b64encode(buffer.getvalue())


class TestQualityIssueImport(TransactionCase):
    """Issue #889: quality records, with their actions and evolution, are imported from a template EMS
    gives out (as the grade spreadsheet does), checked before anything is written. A centre's own
    registries are a migration of that centre, which fills this template: EMS knows no centre's format."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.coordination = create_role_user(cls, 'quality_admin', 'qimport.coordination@example.com', name='QImport Coordination')
        create_role_employee(cls, cls.coordination, employee_type='asp')
        cls.member = create_role_user(cls, 'teacher', MEMBER_EMAIL, name='QImport Member')
        member = cls.env['hr.employee.public'].browse(create_role_employee(cls, cls.member, work_email=MEMBER_EMAIL).id)
        cls.post = cls.env['ems.role'].create({'name': POST})
        cls.group = cls.env['ems.workgroup'].create({'name': GROUP, 'employee_ids': [(6, 0, member.ids)]})
        cls.document = cls.env['ems.quality.document'].create({'name': 'Procediment de proves', 'code': 'PS9.01'})
        cls.process = cls.env.ref('__import__.quality_process_pc2')
        cls.origin = cls.env.ref('__import__.quality_origin_observation')
        # A clean install only has the current course: the import falls back to it for older dates.
        Course = cls.env['ems.course']
        cls.course = Course.search([('start', '=', 2025)], limit=1) or Course.create({'start': 2025, 'end': 2026})

    def _wizard(self):
        return self.env['ems.quality.issue.import'].with_user(self.coordination).create({})

    def _upload(self, records, actions=(), evolution=()):
        wizard = self._wizard()
        wizard.file = filled_template(wizard, records, actions, evolution)
        wizard.action_check()
        return wizard

    def _imported(self, records, actions=(), evolution=()):
        wizard = self._upload(records, actions, evolution)
        self.assertFalse(wizard.has_errors, wizard.issues_html)
        wizard.action_import()
        return self.env['ems.quality.issue'].search([('legacy_ref', 'in', [record['ref'] for record in records])])

    def _by_ref(self, records, ref):
        return records.filtered(lambda record: record.legacy_ref == ref)

    def _sample(self):
        """An observation with a hyperlink, a change plan deriving from it, a nonconformity with its two
        actions, and their evolution (the observation's entries out of order)."""
        records = [
            {'ref': 'Z-OM-1', 'type': 'Observation', 'entry_date': datetime(2025, 10, 15), 'process': self.process.code,
             'description': 'Zeta: the syllabus is hard to find', 'origin': self.origin.name, 'impact': 5, 'opportunity': 3,
             'links': ('Acta de proves', 'https://example.com/acta'), 'proposal_date': '20/10/2025'},
            {'ref': 'Z-PC-1', 'type': 'Change plan', 'entry_date': '10/11/2025', 'description': 'Zeta: change the template',
             'documents': 'PS9.01', 'parent': 'Z-OM-1'},
            {'ref': 'Z-NC-1', 'type': 'Nonconformity', 'entry_date': '01/12/2025', 'description': 'Zeta: an unsigned record',
             'impact': 5, 'indicators': 'Signatures', 'analysis': 'No control'},
        ]
        actions = [
            {'ref': 'Z-OM-1', 'type': 'Improvement action', 'name': 'Publish it', 'workgroups': GROUP},
            {'ref': 'Z-PC-1', 'type': 'Change plan', 'name': 'Change it', 'role': POST},
            {'ref': 'Z-NC-1', 'type': 'Repair action', 'name': 'Sign it', 'role': POST, 'deadline': '15/12/2025'},
            {'ref': 'Z-NC-1', 'type': 'Corrective action', 'name': 'Check them all', 'people': MEMBER_EMAIL, 'resources': 'Time'},
        ]
        evolution = [
            {'ref': 'Z-OM-1', 'date': '01/12/2025', 'state': 'In progress (implementation)', 'description': 'Second'},
            {'ref': 'Z-OM-1', 'date': '05/11/2025', 'state': 'Analysed (planning)', 'description': 'First'},
            {'ref': 'Z-NC-1', 'date': '20/12/2025', 'state': 'Closed', 'description': 'All signed'},
        ]
        return records, actions, evolution

    # --- The template ---------------------------------------------------------------------------

    def test_the_template_offers_what_ems_holds(self):
        wizard = self._wizard()
        wizard.action_download_template()
        workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.template_file)))
        keys = [sheet.cell(row=1, column=1).value for sheet in workbook.worksheets]
        self.assertEqual(sorted(key for key in keys if key and key.endswith('.ref')), ['actions.ref', 'evolution.ref', 'records.ref'])
        offered = {str(cell.value) for row in workbook.worksheets[-1].iter_rows() for cell in row if cell.value}
        self.assertTrue({POST, GROUP, 'Risk', 'Repair action', 'Closed', self.origin.name} <= offered)
        self.assertNotIn('Agreement', offered, "An agreement belongs to a minute, not to a record.")
        records = workbook.worksheets[keys.index('records.ref')]
        self.assertTrue(records.row_dimensions[1].hidden, "The keys EMS reads the columns by.")
        self.assertTrue(records.data_validations.dataValidation, "Type, process and origin are drop-downs.")

    # --- Checking -------------------------------------------------------------------------------

    def test_checking_writes_nothing_and_says_what_it_would_create(self):
        wizard = self._upload(*self._sample())
        self.assertFalse(wizard.has_errors)
        self.assertIn('3', wizard.summary)
        self.assertIn('4', wizard.summary)
        self.assertFalse(self.env['ems.quality.issue'].search([('legacy_ref', 'like', 'Z-')]))

    def test_every_error_is_reported_and_nothing_is_imported(self):
        records = [
            {'ref': 'Z-1', 'type': 'Risk', 'description': 'Zeta: rated outside the scale', 'impact': 3, 'probability': 9},
            {'ref': 'Z-1', 'type': 'Risk', 'description': 'Zeta: repeated reference'},
            {'ref': 'Z-2', 'type': 'Something else', 'description': 'Zeta: unknown type', 'documents': 'PX0.00',
             'parent': 'Z-404', 'entry_date': 'tomorrow'},
            {'ref': 'Z-3', 'type': 'Observation'},
        ]
        actions = [{'ref': 'Z-404', 'type': 'Repair action', 'name': 'Orphan'},
                   {'ref': 'Z-2', 'type': 'Agreement', 'name': 'Wrong type', 'role': 'Nobody Zeta', 'workgroups': 'No group Zeta',
                    'people': 'nobody@example.com'}]
        evolution = [{'ref': 'Z-2', 'state': 'Closed'}]
        wizard = self._upload(records, actions, evolution)
        self.assertTrue(wizard.has_errors)
        errors = wizard.issues_html
        for expected in ('Probability', 'Z-1', 'Something else', 'PX0.00', 'Z-404', 'tomorrow', 'Agreement', 'Nobody Zeta',
                         'No group Zeta', 'nobody@example.com'):
            self.assertIn(expected, errors)
        self.assertEqual(errors.count('<li>'), 13, errors)
        with self.assertRaises(UserError):
            wizard.action_import()
        self.assertFalse(self.env['ems.quality.issue'].search([('legacy_ref', 'like', 'Z-')]))

    def test_a_record_with_more_actions_than_its_plan_is_not_imported(self):
        wizard = self._upload(
            [{'ref': 'Z-1', 'type': 'Risk', 'description': 'Zeta: two plans'}],
            [{'ref': 'Z-1', 'type': 'Preventive action', 'name': 'One'}, {'ref': 'Z-1', 'type': 'Preventive action', 'name': 'Two'}])
        self.assertTrue(wizard.has_errors)
        self.assertIn('Preventive action', wizard.issues_html)

    def test_wrong_dates_in_the_evolution_stop_the_import(self):
        """The latest entry sets the state, so a mistyped date (0204 for 2024) would change it."""
        tomorrow = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        records = [{'ref': 'Z-1', 'type': 'Observation', 'description': 'Zeta: dates', 'entry_date': '01/02/2024'}]
        evolution = [{'ref': 'Z-1', 'date': '20/03/2024', 'state': 'Closed', 'description': 'Right'},
                     {'ref': 'Z-1', 'date': '30/06/0204', 'state': 'Closed', 'description': 'Meant 2024'},
                     {'ref': 'Z-1', 'date': tomorrow, 'state': 'Closed', 'description': 'Still to come'}]
        wizard = self._upload(records, (), evolution)
        self.assertTrue(wizard.has_errors)
        self.assertEqual(wizard.issues_html.count('<li>'), 2, wizard.issues_html)
        self.assertIn('30/06/0204', wizard.issues_html)
        self.assertIn(f'{tomorrow:%d/%m/%Y}', wizard.issues_html)
        with self.assertRaises(UserError):
            wizard.action_import()

    def test_dates_to_check_do_not_stop_the_import(self):
        tomorrow = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        records = [{'ref': ref, 'type': 'Observation', 'description': f'Zeta: {ref}', 'entry_date': '01/02/2024'}
                   for ref in ('Z-OLD', 'Z-FUTURE', 'Z-TIE', 'Z-FINE')]
        records[0]['entry_date'] = '01/02/0204'
        records[1]['proposal_date'] = tomorrow
        actions = [{'ref': 'Z-FINE', 'type': 'Improvement action', 'name': 'Do it', 'deadline': tomorrow}]
        in_progress = 'In progress (implementation)'
        evolution = [
            {'ref': 'Z-TIE', 'date': '02/11/2024', 'state': 'Closed', 'description': 'Closed'},
            {'ref': 'Z-TIE', 'date': '02/11/2024', 'state': in_progress, 'description': 'Written after it'},
            {'ref': 'Z-FINE', 'date': '01/04/2024', 'state': 'Closed', 'description': 'Closed last'},
            {'ref': 'Z-FINE', 'date': '01/03/2024', 'state': in_progress, 'description': 'First, written second'},
        ]
        wizard = self._upload(records, actions, evolution)
        self.assertFalse(wizard.has_errors, wizard.issues_html)
        warnings = wizard.warnings_html
        self.assertEqual(warnings.count('<li>'), 3, warnings)
        self.assertIn('01/02/0204', warnings)
        self.assertEqual(warnings.count(f'{tomorrow:%d/%m/%Y}'), 1, "The proposal; a deadline may be to come.")
        self.assertIn('Z-TIE', warnings)
        self.assertNotIn('Z-FINE', warnings, "Its evolution ends closed.")
        wizard.action_import()
        self.assertFalse(wizard.warnings_html)
        self.assertEqual(self.env['ems.quality.issue'].search_count([('legacy_ref', 'like', 'Z-')]), 4)
        again = self._upload(records, actions, evolution)
        self.assertFalse(again.warnings_html, "Records already imported are left as they are: nothing to warn about.")

    def test_posts_people_and_processes_are_found_as_people_write_them(self):
        """A post by its other spellings, a process by its code alone, a person by name."""
        director = self.env['ems.role'].create({'name': 'Director/a de proves Zeta'})
        records_ok = self._imported([{'ref': 'Z-1', 'type': 'Risk', 'description': 'Zeta: spellings', 'process': 'pc2'}], [
            {'ref': 'Z-1', 'type': 'Preventive action', 'name': 'Watch it', 'role': 'Directora de proves Zeta',
             'people': '0000 QImport Member'}])
        action = records_ok.action_ids
        self.assertEqual((records_ok.process_id, action.responsible_role_id), (self.process, director))
        self.assertEqual(action.responsible_employee_ids.user_id, self.member)

    def test_a_file_that_is_not_the_template_is_refused(self):
        workbook = openpyxl.Workbook()
        workbook.active.append(['ID', 'Descripció'])
        workbook.active.append([1, 'Zeta'])
        buffer = io.BytesIO()
        workbook.save(buffer)
        wizard = self._wizard()
        wizard.file = base64.b64encode(buffer.getvalue())
        with self.assertRaises(UserError):
            wizard.action_check()

    # --- Importing ------------------------------------------------------------------------------

    def test_records_keep_what_the_template_says(self):
        records = self._imported(*self._sample())
        observation, change, nonconformity = (self._by_ref(records, ref) for ref in ('Z-OM-1', 'Z-PC-1', 'Z-NC-1'))
        self.assertEqual((observation.type, observation.process_id, observation.origin_id), ('obs', self.process, self.origin))
        self.assertEqual((observation.entry_date, observation.proposal_date), (date(2025, 10, 15), date(2025, 10, 20)))
        self.assertEqual(observation.course_id, self.course, "October 2025 falls in 2025-2026.")
        self.assertIn('href="https://example.com/acta"', observation.links)
        self.assertTrue(observation.code.startswith('OM-'))
        self.assertEqual((change.document_ids, change.parent_id), (self.document, observation))
        repair, corrective = nonconformity.action_ids.sorted('id')
        self.assertEqual((repair.type, repair.responsible_role_id, repair.deadline_date), ('repair', self.post, date(2025, 12, 15)))
        self.assertEqual((corrective.type, corrective.responsible_employee_ids.user_id), ('corrective', self.member))
        self.assertEqual(observation.action_ids.responsible_workgroup_ids, self.group)

    def test_the_latest_evolution_entry_sets_the_state(self):
        records = self._imported(*self._sample())
        observation = self._by_ref(records, 'Z-OM-1')
        self.assertEqual(observation.state, 'in_progress', "The entry of 1 December, written first in the file.")
        self.assertEqual(observation.action_ids.state, 'in_progress', "Its actions take the record's state.")
        self.assertEqual(self._by_ref(records, 'Z-NC-1').state, 'closed')
        self.assertEqual(self._by_ref(records, 'Z-PC-1').state, 'analysed', "A plan and no evolution yet.")

    def test_importing_again_leaves_the_imported_records_as_they_are(self):
        sample = self._sample()
        records = self._imported(*sample)
        records[0].description = 'Zeta: edited after the import'
        again = self._upload(*sample)
        self.assertFalse(again.has_errors)
        again.action_import()
        self.assertEqual(self.env['ems.quality.issue'].search_count([('legacy_ref', 'like', 'Z-')]), 3)
        self.assertEqual(records[0].description, 'Zeta: edited after the import')

    def test_open_actions_get_their_task_but_nobody_gets_a_notice(self):
        notices = self.env['ems.info_notice'].sudo().search_count([])
        records = self._imported(*self._sample())
        tasks = self.env['mail.activity'].search([
            ('res_model', '=', 'ems.quality.action'), ('res_id', 'in', records.action_ids.ids), ('user_id', '=', self.member.id)])
        self.assertEqual(tasks.mapped('res_id'), self._by_ref(records, 'Z-OM-1').action_ids.ids,
                         "The open observation's action; the closed nonconformity's corrective action gets none.")
        self.assertEqual(self.env['ems.info_notice'].sudo().search_count([]), notices)
