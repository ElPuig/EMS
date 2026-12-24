# -*- coding: utf-8 -*-
"""Screenshots of the mobilities' paths (issue #1002) and the projects' (#1017) for the Erasmus+ team's, the teachers' and the
Secretary's manuals (docs/{en,ca,es}/erasmus/{mobility-preparation,group-mobilities,economy}.md,
docs/{en,ca,es}/teachers/erasmus-group-mobility.md, docs/{en,ca,es}/secretary/erasmus-economy.md;
shots in docs/assets/erasmus/). Same mechanism and rules as `test_docs_screenshots.py`: tagged
'-standard', every record made up inside the test's rolled-back transaction, and EMS's own flows take
each mobility to the step shown. Run it with the service stopped:

    scripts/testing/as_odoo.sh bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmusMobilityPath,*/ems:TestDocsScreenshotsErasmusProjectPath,*/ems:TestDocsScreenshotsErasmusGroupPath' --stop-after-init -c /etc/odoo/odoo.conf"
"""

from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin
from .test_erasmus import PDF
from .test_erasmus_economy import ErasmusEconomyMixin
from .test_erasmus_mobility import ErasmusMobilityCase
from .test_erasmus_pocket_money import ErasmusPocketMoneyCase

STUDENTS = ['Marina Exemple', 'Arnau Mostra', 'Jana Prova', 'Pol Fictici', 'Laia Inventada', 'Nil Suposat',
            'Ona Figurada', 'Biel Imaginat', 'Aina Model', 'Roc Simulat']


def in_catalan(user):
    user.write({'lang': 'ca_ES', 'tz': 'Europe/Madrid'})


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusMobilityPath(DocsScreenshotMixin, HttpCase, ErasmusMobilityCase):
    allow_end_on_form = True

    def test_capture_path_and_review(self):
        """An individual mobility at its documents: the path, and the review one after the other."""
        in_catalan(self.erasmus_user)
        self.call.name = 'Pràctiques a Europa 2026-2027'
        mobility, _second = self._accepted()
        mobility.partner_id.name = STUDENTS[0]
        mobility.partner_id.main_group_id.name = 'SMX2A'
        mobility.level_id.acronym = 'GM'
        host = self.env['res.partner'].create({
            'name': 'Musterschule Reutlingen', 'is_company': True, 'is_erasmus_host': True, 'city': 'Reutlingen',
            'country_id': self.env.ref('base.de').id})
        project = self.env['ems.erasmus.project'].create({'name': '2026-1-ES01-KA121-VET-000000000',
                                                          'kind': 'ka121_vet'})
        start = fields.Date.today() + timedelta(days=60)
        mobility._ems_set_state('preparing', host_partner_id=host.id, city='Reutlingen',
                                country_id=self.env.ref('base.de').id, date_start=start,
                                date_end=start + timedelta(days=29), project_id=project.id, grant_amount=1800)
        lines = mobility.document_ids.filtered(
            lambda line: line.stage == 'preparation' and line.is_required and line.handled_by == 'participant')
        for line in lines[:2]:
            mobility._ems_portal_upload({line.call_document_id.id: [('document.pdf', PDF)]})
        url = f'/odoo/action-ems.action_erasmus_mobility/{mobility.id}'
        button = '.o_ems_path_card button[name=action_open_review_wizard]'
        self._capture(url, '.o_form_sheet', 'mobilitat-cami.png', login=self.erasmus_user.login, wait_for=button)
        self._capture(url, '.modal-content', 'mobilitat-revisio.png', login=self.erasmus_user.login,
                      wait_for=button, click=[button], wait_after=['.modal-content footer button'])


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusProjectPath(DocsScreenshotMixin, HttpCase, ErasmusEconomyMixin, ErasmusMobilityCase):
    allow_end_on_form = True

    def test_capture_path_and_transfer(self):
        """A project with an invoice to review, and the Secretary's transfer with its reference (#1017)."""
        for user in (self.erasmus_user, self.secretary_user):
            in_catalan(user)
        first, second = self._accepted()
        for mobility, name in ((first, STUDENTS[0]), (second, STUDENTS[1])):
            mobility.partner_id.name = name
        (first | second)._ems_set_state('preparing')
        project = self.env['ems.erasmus.project'].create({
            'name': '2026-1-ES01-KA121-VET-000000000', 'kind': 'ka121_vet', 'budget': 42000,
            'date_start': '2026-09-01', 'date_end': '2027-11-30', 'support_adjustment': 2100,
            'support_adjustment_reason': 'Mostra'})
        self.env['ems.erasmus.project.income'].create({'project_id': project.id, 'amount': 33600})
        self.env['ems.erasmus.partner.share'].create({'project_id': project.id, 'name': 'Institut Soci', 'amount': 12000})
        self.env['ems.erasmus.project.document'].create({
            'project_id': project.id, 'name': 'Conveni', 'document_type': 'agreement',
            'attachment_ids': [(0, 0, {'name': 'conveni.pdf', 'raw': PDF})]})
        (first | second).write({'project_id': project.id, 'grant_amount': 1600})
        invoice = self.env['ems.erasmus.invoice'].create({
            'name': 'F-208', 'amount': 640, 'mobility_ids': [(6, 0, (first | second).ids)]})
        self._expense(project, 180, concept='Material de difusió')
        url = f'/odoo/action-ems.action_erasmus_project/{project.id}'
        self._capture(url, '.o_form_sheet', 'projecte-cami.png', login=self.erasmus_user.login,
                      wait_for='.o_ems_path_card button[name=action_review_invoices]')
        add = '.o_ems_money_tiles button[name=action_add_support_expense]'
        self._capture(url, '.modal-content', 'projecte-despesa.png', login=self.erasmus_user.login, wait_for=add,
                      click=[add], wait_after=['.modal-content footer button'])
        invoice.action_review()
        button = '.o_form_statusbar .o_ems_actions_toggle, .o_statusbar_buttons button[name=action_register_transfer]'
        self._capture(f'/odoo/action-ems.action_erasmus_invoice/{invoice.id}', '.modal-content',
                      'transferencia-referencia.png', login=self.secretary_user.login, wait_for=button, click=[button],
                      wait_after=['.modal-content footer button'])


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusGroupPath(DocsScreenshotMixin, HttpCase, ErasmusPocketMoneyCase):
    allow_end_on_form = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for user in (cls.technician_user, cls.coordinator_user, cls.leader_user, cls.secretary_user):
            in_catalan(user)
        cls.mobility.name = 'SMX2 matí'
        cls.project.name = '2026-1-ES01-KA121-VET-000000000'
        for student, name in zip(cls.students, STUDENTS):
            student.name = name
        cls.leader.name = cls.leader_user.name = 'Pere Mostra'
        cls.companion.name = cls.companion_user.name = 'Carla Exemple'
        cls.url = f'/odoo/ems.erasmus.group.mobility/{cls.mobility.id}'

    def test_capture_leader_step(self):
        """The leader teacher's own step, as they see it."""
        self._ranked()
        self._capture(self.url, '.o_form_sheet', 'mobilitat-grup-responsable.png', login=self.leader_user.login,
                      wait_for='.o_ems_call_next_step button[name=action_submit_proposal]')

    def test_capture_path(self):
        """The team's step once the selection is approved."""
        self._approved()
        self._capture(self.url, '.o_form_sheet', 'mobilitat-grup-cami.png', login=self.technician_user.login,
                      wait_for='.o_ems_call_next_step button[name=action_ems_confirm_destination]')

    def test_capture_refund(self):
        """The Secretary records what a student who withdrew gives back."""
        self._ready()
        for payment in self._request():
            self._pay(payment, self.secretary_user)
        self.students[0].sudo().state = 'withdrawn'
        button = '.o_ems_call_next_step button[name=action_open_refund_wizard]'
        # From the start screen, as the Secretary does: a link straight to the record opens outside the app.
        self._capture(self.url.replace('/odoo/', '/odoo/erasmus-pending/'), '.modal-content', 'mobilitat-devolucio.png', login=self.secretary_user.login,
                      wait_for=button, click=[button], wait_after=['.modal-content footer button'])

    def test_capture_new_group_and_cards(self):
        """The new group's dialog, and the cards of made-up groups only."""
        groups = self.mobility
        for name, state in (('SMX2 tarda', 'draft'), ('GA2 matí', 'selection'), ('CAI2 tarda', 'stay')):
            group = self.mobility.copy({'name': name})
            group.sudo().state = state
            groups |= group
        self.env['ir.rule'].create({
            'name': "Only the groups of the shot", 'domain_force': [('id', 'in', groups.ids)],
            'model_id': self.env['ir.model']._get_id('ems.erasmus.group.mobility')})
        button = '.o_control_panel button.btn-primary'
        action = '/odoo/erasmus-pending/action-ems.action_erasmus_group_mobility'
        self._capture(action, '.o_kanban_renderer', 'mobilitats-grup-targetes.png', login=self.technician_user.login,
                      wait_for='.o_kanban_record .o_ems_bar', max_height=520)
        self._capture(action, '.modal-content', 'mobilitat-grup-nou.png', login=self.technician_user.login,
                      wait_for=button, click=[button], wait_after=['.modal-content footer button'])
