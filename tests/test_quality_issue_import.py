# -*- coding: utf-8 -*-

import base64
import io
from datetime import date, datetime

import openpyxl

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email

EVOLUTION = ['Data', 'Estat', 'Descripció', 'Data', 'Estat', 'Descripció']
PLAN = ['Data', 'Acció a emprendre', 'Responsable', 'Recursos']
CLOSING = ['Quan estarà finalitzada', "Com es mesurarà l'eficàcia"]
OM_HEADERS = ['ID', 'Entrada', 'Descripció', 'Tipus', 'Origen', 'Avaluació oportunitat', 'Impacte sobre el sistema',
              'Documents i enllaços'] + PLAN + CLOSING + EVOLUTION
NC_HEADERS = ['ID', 'Entrada', 'Descripció', 'Origen', 'Impacte sobre el sistema', 'Indicadors que\nprovoquen la NC',
              'Documents i enllaços', 'Anàlisi de la causa'] + PLAN + PLAN[1:] + CLOSING + EVOLUTION
RISK_HEADERS = ['ID', 'Entrada', 'Descripció', 'Impacte sobre el sistema', 'Prob.', 'Origen',
                'Documents i enllaços'] + PLAN + CLOSING + EVOLUTION

POST = 'Responsable de proves Zeta'
GROUP = 'Grup de proves Zeta'
UNKNOWN = 'Algú desconegut Zeta'


def registry_attachment(attachments, name, tabs):
    """An attachment holding a workbook: {tab: (headers, rows)}, a title row above the headers
    as in the registries, (value, address) for a cell with a hyperlink."""
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    for tab, (headers, rows) in tabs.items():
        sheet = workbook.create_sheet(tab)
        sheet.cell(row=1, column=1, value='Registre de proves')
        for column, header in enumerate(headers, 1):
            sheet.cell(row=2, column=column, value=header)
        for row, values in enumerate(rows, 3):
            for column, cell_value in enumerate(values, 1):
                if isinstance(cell_value, tuple):
                    sheet.cell(row=row, column=column, value=cell_value[0]).hyperlink = cell_value[1]
                else:
                    sheet.cell(row=row, column=column, value=cell_value)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return attachments.create({'name': name, 'datas': base64.b64encode(buffer.getvalue())})


class TestQualityIssueImport(TransactionCase):
    """Issue #889: the historical registries (08.01 Riscos, 08.02 Oportunitats..., 08.03 No
    Conformitats) are imported from their .xlsx exports, once, by quality coordination. Synthetic
    workbooks with the registries' own headers, fictitious content."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.coordination = create_role_user(cls, 'quality_admin', 'qimport.coordination@example.com', name='QImport Coordination')
        create_role_employee(cls, cls.coordination, employee_type='asp')
        cls.member = create_role_user(cls, 'teacher', 'qimport.member@example.com', name='QImport Member')
        member = cls.env['hr.employee.public'].browse(create_role_employee(cls, cls.member).id)
        cls.post = cls.env['ems.role'].create({'name': POST})
        cls.group = cls.env['ems.workgroup'].create({'name': GROUP, 'employee_ids': [(6, 0, member.ids)]})
        cls.document = cls.env['ems.quality.document'].create({'name': 'Procediment de proves', 'code': 'PS9.01'})

    # --- Helpers --------------------------------------------------------------------------------

    def _file(self, name, tabs):
        return registry_attachment(self.env['ir.attachment'].with_user(self.coordination), name, tabs)

    def _registries(self):
        improvements = self._file('08.02 proves.xlsx', {'PC2': (OM_HEADERS, [
            [1, datetime(2025, 10, 15), 'Zeta: la programació no es troba', 'Obs', 'Observació', 5, 3,
             ('Acta de proves', 'https://example.com/acta'), '20/10/2025', 'Publicar-la al web', GROUP, '',
             '', '', '01/11/2025', 'En procés', 'Comencem', '01/11/2025', 'En procés', 'Comencem'],
            [2, '03/11/2025', 'Zeta: el calendari arriba tard', 'OM', 'Reunió', 4, 2, 'N/A',
             '', 'Avançar-lo', f'{GROUP}, {POST}', '', '', '', '05/11/2025', 'Analitzat', 'Ho mirem',
             None, 'Tancat (finalitzat)', 'Fet'],
            [3, '10/11/2025', 'Zeta: relacionada amb #1, canviar la plantilla', 'PC', 'Altres', 0, 0,
             'Veure PS9.01', '', 'Canviar la plantilla', UNKNOWN],
        ])})
        nonconformities = self._file('08.03 proves.xlsx', {'PC2': (NC_HEADERS, [
            [4, '01/12/2025', 'Zeta: un expedient sense signar', 'Auditoria', 5, 'Signatures', '',
             'Falta de control', '02/12/2025', 'Signar-lo', POST, '', 'Revisar-los tots', GROUP, '',
             'Quan estiguin tots signats', 'Mostreig', '03/12/2025', 'En procés', 'Signat el primer'],
        ])})
        risks = self._file('08.01 proves.xlsx', {'PE1': (RISK_HEADERS, [
            [7, '01/10/2025', 'Zeta: risc mal valorat', 3, 9, 'Altres', '', '', 'Vigilar-lo', GROUP],
        ])})
        return improvements | nonconformities | risks

    def _wizard(self, files=None):
        wizard = self.env['ems.quality.issue.import'].with_user(self.coordination).create(
            {'file_ids': [(6, 0, (files or self._registries()).ids)]})
        wizard.action_analyse()
        return wizard

    def _imported(self, wizard):
        wizard.responsible_ids.write({'confirmed': True})
        wizard.action_import()
        return self.env['ems.quality.issue'].search([('description', '=like', 'Zeta:%')])

    def _record(self, records, ref):
        return records.filtered(lambda record: record.legacy_ref == ref)

    # --- Reading and mapping --------------------------------------------------------------------

    def test_analysing_reads_every_registry_and_maps_the_obvious_responsibles(self):
        wizard = self._wizard()
        self.assertEqual(wizard.record_count, 5)
        lines = {line.text: line for line in wizard.responsible_ids}
        self.assertEqual(lines[GROUP].count, 3)
        self.assertEqual((lines[POST].role_id, lines[POST].confirmed), (self.post, True))
        self.assertEqual(lines[GROUP].workgroup_ids, self.group)
        both = lines[f'{GROUP}, {POST}']
        self.assertEqual((both.role_id, both.workgroup_ids, both.confirmed), (self.post, self.group, True))
        self.assertFalse(lines[UNKNOWN].confirmed, "Nobody in EMS by that name: coordination decides.")
        self.assertEqual(wizard.to_review_count, 1)

    def test_nothing_is_imported_until_every_responsible_is_confirmed(self):
        wizard = self._wizard()
        with self.assertRaises(UserError):
            wizard.action_import()
        self.assertFalse(self.env['ems.quality.issue'].search([('description', '=like', 'Zeta:%')]))

    def test_a_file_that_is_not_a_registry_is_refused(self):
        other = self._file('altres.xlsx', {'PC2': (['ID', 'Nom'], [[1, 'Zeta']])})
        with self.assertRaises(UserError):
            self._wizard(other)
        no_tabs = self._file('sense pestanyes.xlsx', {'Full1': (OM_HEADERS, [])})
        with self.assertRaises(UserError):
            self._wizard(no_tabs)

    # --- Importing ------------------------------------------------------------------------------

    def test_records_keep_the_registry_content(self):
        records = self._imported(self._wizard())
        self.assertEqual(len(records), 5)
        observation = self._record(records, '08.02 PC2 #1')
        self.assertEqual(observation.type, 'obs')
        self.assertEqual(observation.process_id, self.env.ref('__import__.quality_process_pc2'))
        self.assertEqual(observation.course_id.start, 2025, "October 2025 falls in 2025-2026.")
        self.assertEqual(observation.origin_id, self.env.ref('__import__.quality_origin_observation'))
        self.assertEqual(observation.entry_date, date(2025, 10, 15))
        self.assertEqual(observation.proposal_date, date(2025, 10, 20))
        self.assertIn('href="https://example.com/acta"', observation.links)
        self.assertIn('Acta de proves', observation.links)
        self.assertTrue(observation.code.startswith('OM-'))
        self.assertFalse(self._record(records, '08.02 PC2 #2').links, "N/A says there is nothing to link.")
        change = self._record(records, '08.02 PC2 #3')
        self.assertEqual((change.type, change.document_ids), ('change', self.document))
        self.assertEqual(self._record(records, '08.01 PE1 #7').type, 'risk')

    def test_the_evolution_sets_the_state_once_per_entry(self):
        records = self._imported(self._wizard())
        observation = self._record(records, '08.02 PC2 #1')
        self.assertEqual(len(observation.followup_ids), 1, "The registry wrote that entry twice.")
        self.assertEqual(observation.state, 'in_progress')
        closed = self._record(records, '08.02 PC2 #2')
        self.assertEqual(closed.state, 'closed')
        self.assertEqual(sorted(closed.followup_ids.mapped('date')), [date(2025, 11, 5)] * 2,
                         "An entry without a date takes the previous one's.")
        self.assertEqual(self._record(records, '08.02 PC2 #3').state, 'analysed', "A plan but no evolution yet.")

    def test_a_nonconformity_gets_its_repair_and_its_corrective_action(self):
        records = self._imported(self._wizard())
        nonconformity = self._record(records, '08.03 PC2 #4')
        self.assertEqual(nonconformity.impact, 5)
        self.assertEqual(nonconformity.analysis, 'Falta de control')
        repair, corrective = nonconformity.action_ids.sorted('id')
        self.assertEqual((repair.type, repair.name, repair.responsible_role_id), ('repair', 'Signar-lo', self.post))
        self.assertEqual((corrective.type, corrective.responsible_workgroup_ids), ('corrective', self.group))
        self.assertEqual(set(nonconformity.action_ids.mapped('state')), {'in_progress'}, "The actions take the record's state.")
        self.assertEqual(repair.legacy_responsible, POST)

    def test_the_summary_reports_what_needs_a_look(self):
        wizard = self._wizard()
        records = self._imported(wizard)
        risk = self._record(records, '08.01 PE1 #7')
        self.assertEqual((risk.probability, risk.rating), (0, False), "Outside the 1-5 scale: imported unrated.")
        self.assertIn('08.01 PE1 #7', wizard.result)
        self.assertIn(self._record(records, '08.02 PC2 #3').code, wizard.result, "A change plan citing #1 is listed.")
        self.assertIn('08.02 PC2 #2', wizard.result, "The entry without a date is reported.")

    def test_importing_again_leaves_the_imported_records_as_they_are(self):
        files = self._registries()
        records = self._imported(self._wizard(files))
        records[0].description = 'Zeta: edited after the import'
        again = self._wizard(files)
        self.assertEqual(len(self._imported(again)), 5)
        self.assertEqual(records[0].description, 'Zeta: edited after the import')
        self.assertIn('5', again.result.splitlines()[1])

    def test_open_actions_get_their_task_but_nobody_gets_a_notice(self):
        notices = self.env['ems.info_notice'].sudo().search_count([])
        records = self._imported(self._wizard())
        tasks = self.env['mail.activity'].search([
            ('res_model', '=', 'ems.quality.action'), ('res_id', 'in', records.action_ids.ids), ('user_id', '=', self.member.id)])
        open_actions = records.filtered(lambda record: record.state != 'closed').action_ids.filtered('responsible_workgroup_ids')
        self.assertEqual(set(tasks.mapped('res_id')), set(open_actions.ids))
        self.assertNotIn(self._record(records, '08.02 PC2 #2').action_ids.id, tasks.mapped('res_id'), "Closed: no task.")
        self.assertEqual(self.env['ems.info_notice'].sudo().search_count([]), notices)
