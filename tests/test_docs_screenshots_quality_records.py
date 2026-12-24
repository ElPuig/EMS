# -*- coding: utf-8 -*-
"""Screenshots of the quality records (issue #889), for the quality manual
(docs/{en,ca,es}/quality/records.md, shots in docs/assets/quality/) and the teachers' manual
(docs/{en,ca,es}/teachers/quality-proposals.md, shots in docs/assets/teachers/). Same mechanism and same
rules as `test_docs_screenshots.py`: tagged '-standard' (never part of a normal run), every person and
record made up inside the test's own rolled-back transaction, the records list narrowed to them, and PNGs
written to /tmp/ems_doc_screenshots, copied into docs/assets/ by hand. Run it with:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsQualityRecords' --stop-after-init -c /etc/odoo/odoo.conf"
"""

from datetime import date

from odoo.addons.ems.models.quality.issue import PLAN_ACTION_TYPES
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_employee, create_role_user, mock_outgoing_email
from .test_quality_issue_import import filled_template


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsQualityRecords(DocsScreenshotMixin, HttpCase):
    BROWSER_TIMEZONE = 'Europe/Madrid'

    COORDINATION = 'doc_shot_quality_coordination'
    TEACHER = 'doc_shot_quality_teacher'

    HIDE_CHATTER = "(function () { var c = document.querySelector('.o-mail-Form-chatter'); if (c) { c.style.display = 'none'; } })()"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env.company.partner_id.write({'lang': 'ca_ES', 'tz': 'Europe/Madrid'})

        def _user(role, login, name, employee_type='teacher'):
            user = create_role_user(cls, role, login, lang='ca_ES', tz='Europe/Madrid', name=name,
                                    email=f'{login}@example.com')
            return user, create_role_employee(cls, user, employee_type=employee_type, name=name)

        cls.coordination, _ = _user('quality_admin', cls.COORDINATION, 'Biel Exemple', employee_type='asp')
        cls.teacher, cls.teacher_employee = _user('teacher', cls.TEACHER, 'Nerea Prova')
        _, cls.colleague = _user('teacher', 'doc_shot_quality_colleague', 'Jordi Mostra')

        ref = cls.env.ref
        Issue = cls.env['ems.quality.issue'].with_user(cls.coordination).with_context(tracking_disable=True)
        cls.nc = Issue.create({
            'type': 'nc', 'entry_date': date(2026, 10, 7), 'process_id': ref('__import__.quality_process_pc2').id,
            'origin_id': ref('__import__.quality_origin_audit').id, 'impact': 7,
            'description': "Dues programacions de 1r de CFGM no recullen els criteris d'avaluació actualitzats.",
            'proposal_date': date(2026, 10, 14),
            'analysis': "La plantilla de programació no s'havia actualitzat després del canvi de currículum.",
            'completion_criteria': 'Totes les programacions del cicle revisades amb la plantilla nova.',
            'efficacy_criteria': "Cap desviació en la propera auditoria interna.",
            'action_ids': [
                (0, 0, {'type': 'repair', 'name': 'Revisar les dues programacions afectades',
                        'responsible_employee_ids': [(6, 0, cls.colleague.ids)], 'deadline_date': date(2026, 10, 30)}),
                (0, 0, {'type': 'corrective', 'name': 'Actualitzar la plantilla de programació i comunicar-la',
                        'responsible_workgroup_ids': [(6, 0, ref('__import__.workgroup_management_team').ids)],
                        'deadline_text': 'Abans de la segona avaluació'}),
            ],
        })
        cls.env['ems.quality.followup'].with_user(cls.coordination).create([
            {'issue_id': cls.nc.id, 'date': date(2026, 10, 20), 'state': 'in_progress',
             'description': 'Programacions afectades en revisió.'},
            {'issue_id': cls.nc.id, 'date': date(2026, 11, 10), 'state': 'in_progress',
             'description': 'Programacions corregides; queda comunicar la plantilla nova.'},
        ])
        Issue.create({
            'type': 'risk', 'entry_date': date(2026, 9, 15), 'process_id': ref('__import__.quality_process_ps2').id,
            'origin_id': ref('__import__.quality_origin_swot_process').id, 'impact': 4, 'probability': 3,
            'description': "Avaria dels ordinadors de l'aula d'informàtica en període d'exàmens.",
        })
        Issue.create({
            'type': 'om', 'entry_date': date(2026, 11, 3), 'process_id': ref('__import__.quality_process_pc1').id,
            'origin_id': ref('__import__.quality_origin_survey').id, 'impact': 6, 'opportunity': 8,
            'description': "Les famílies demanen rebre el calendari de reunions a l'inici de curs.",
        })
        # A teacher's proposal, still to be analysed.
        cls.proposal = cls.env['ems.quality.issue'].with_user(cls.teacher).create({
            'type': 'om',
            'description': "Els horaris de les aules d'informàtica es podrien publicar a la intranet per "
                           "reservar-les sense haver de preguntar a consergeria.",
            'links': '<p><a href="https://example.com/horaris">Horaris de les aules</a></p>',
        })

        records = Issue.sudo().search([('description', 'in', [cls.nc.description, cls.proposal.description,
                                                       "Avaria dels ordinadors de l'aula d'informàtica en període d'exàmens.",
                                                       "Les famílies demanen rebre el calendari de reunions a l'inici de curs."])])
        cls.records_action = cls.env['ir.actions.act_window'].create({
            'name': 'Registres', 'res_model': 'ems.quality.issue', 'view_mode': 'list,form',
            'search_view_id': ref('ems.view_quality_issue_search').id,
            'domain': [('id', 'in', records.ids)],
            'context': ref('ems.action_quality_issue').context,
        })
        # The processes shown are the coordination's own, so "My processes" has something to show.
        post = cls.env['ems.role'].create({'name': 'Càrrec de prova', 'employee_type': 'asp', 'employee_ids': [
            (6, 0, cls.env['hr.employee.public'].search([('user_id', '=', cls.coordination.id)]).ids)]})
        records.process_id.owner_role_id = post

        # The import assistant after checking a filled template, opened in a dialog as the list's
        # button opens it (a form shows its footer only there).
        wizard = cls.env['ems.quality.issue.import'].with_user(cls.coordination).create({})
        wizard.file = filled_template(
            wizard,
            [{'ref': f'R-{number}', 'type': 'Improvement opportunity', 'entry_date': date(2025, 10, number),
              'description': f'Millora de prova {number}'} for number in range(1, 13)],
            [{'ref': f'R-{number}', 'type': 'Improvement action', 'name': f'Acció de prova {number}'} for number in range(1, 9)],
            [{'ref': f'R-{number}', 'date': date(2025, 11, number), 'state': 'Closed', 'description': 'Feta'}
             for number in range(1, 6)],
        )
        wizard.file_name = 'registres_qualitat.xlsx'
        wizard.action_check()
        cls.import_action = cls.env['ir.actions.act_window'].create({
            'name': 'Importar registres', 'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
            'target': 'new'})

    def test_capture_records(self):
        action = self.records_action.id
        self._capture(f'/odoo/action-{action}', '.o_action_manager', 'registres-01-llistat.png', login=self.COORDINATION,
                      wait_for='.o_list_view .o_group_open',
                      run="document.querySelector('.o_group_header:not(.o_group_open) .o_group_name').click()",
                      wait_after='.o_list_view .o_data_row', max_height=620, viewport_width=1700)
        self._capture(f'/odoo/action-{action}/{self.nc.id}', '.o_form_sheet', 'registres-02-formulari.png',
                      login=self.COORDINATION, wait_for='.o_field_widget[name=action_ids] .o_ems_record_card',
                      run=self.HIDE_CHATTER, wait_after='.o_form_sheet')
        self._capture(f'/odoo/action-{self.import_action.id}', '.modal-content', 'registres-03-importacio.png',
                      login=self.COORDINATION, wait_for=".modal-content button[name='action_import']", padding=0)

    def test_capture_dashboard(self):
        """Made-up records only: every other one is archived inside the test's transaction."""
        Issue = self.env['ems.quality.issue'].with_context(tracking_disable=True)
        Issue.search([]).active = False
        processes = [self.env.ref(f'__import__.quality_process_{code}') for code in ('pc2', 'pc1', 'ps2')]
        origins = [self.env.ref(f'__import__.quality_origin_{code}') for code in ('audit', 'survey')]
        plan = {'risk': (0, 2, 3, 1, 4), 'nc': (1, 1, 4, 2, 6), 'om': (2, 3, 6, 3, 14), 'obs': (1, 0, 1, 0, 3), 'change': (0, 1, 2, 1, 2)}
        # Of several lengths, as the real ones: the cards keep every fact in its place.
        texts = ('.', ": les programacions no recullen els criteris d'avaluació actualitzats.",
                 ": les famílies demanen rebre el calendari de reunions a l'inici de curs, amb les dates d'avaluació, les "
                 "sortides previstes i el contacte de cada tutor, en un sol document que es pugui consultar des del portal.")
        for kind, counts in plan.items():
            for state, count in zip(('new', 'analysed', 'in_progress', 'review', 'closed'), counts):
                for number in range(count):
                    issue = Issue.create({
                        'type': kind, 'description': f'Registre de prova {number}' + texts[number % 3], 'origin_id': origins[number % 2].id,
                        'process_id': processes[(number + len(state)) % 3].id, 'impact': 3 + number % 3 if kind == 'risk' else 4 + 2 * (number % 3),
                        'probability': 4 if kind == 'risk' else 0, 'opportunity': 0 if kind in ('risk', 'nc') else 8})
                    if state != 'new':
                        self.env['ems.quality.action'].create({
                            'issue_id': issue.id, 'type': PLAN_ACTION_TYPES[kind][0], 'name': 'Acció de prova',
                            'deadline_date': date(2026, 10, 1) if state == 'in_progress' and not number else False})
                    if state not in ('new', 'analysed'):
                        self.env['ems.quality.followup'].create({'issue_id': issue.id, 'state': state, 'date': date(2026, 11, 2), 'description': 'Feta'})
        self.env['ems.quality.process'].browse([process.id for process in processes]).owner_role_id = self.env['ems.role'].search([('name', '=', 'Càrrec de prova')])
        self._capture('/odoo/action-ems.action_quality_dashboard', '.o_ems_qd_wrap', 'registres-04-panell.png',
                      login=self.COORDINATION, wait_for='.o_ems_qd_panel', padding=0, viewport_width=1500)
        self._capture('/odoo/action-ems.action_quality_dashboard', '.o_action_manager', 'registres-05-targetes.png',
                      login=self.COORDINATION, wait_for='.o_ems_qd_panel',
                      run="document.querySelector('.o_ems_qd_tile[data-tile=open]').click()",
                      wait_after='.o_kanban_view .o_kanban_record', max_height=700, viewport_width=1800)

    def test_capture_proposal(self):
        self._capture(f'/odoo/action-ems.action_quality_issue_proposal/{self.proposal.id}', '.o_form_sheet',
                      'propostes-01-formulari.png', login=self.TEACHER, wait_for='.o_field_widget[name=links]',
                      run=self.HIDE_CHATTER, wait_after='.o_form_sheet')
