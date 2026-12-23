# -*- coding: utf-8 -*-
"""Screenshots of a resolution's form (issue #1065). Tagged '-standard': run by hand, see
test_docs_screenshots.py. Fictitious data only, created in the test's own transaction."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import create_erasmus_fixtures

NAMES = ['Aina Exemple', 'Biel Prova', 'Clara Mostra', 'Dídac Exemple', 'Emma Prova', 'Ferran Mostra', 'Gala Exemple',
         'Hug Prova', 'Irina Mostra', 'Jan Exemple']


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusResolution(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.coordinator = create_role_user(cls, 'erasmus_coordinator', 'doc_shot_erasmus_resolution', lang='ca_ES',
                                           name='Coordinadora Exemple')
        cls.call.write({'name': 'Alumnat (exemple)', 'state': 'closed',
                        'claims_deadline': fields.Datetime.now() + timedelta(days=7)})
        cls.modality = cls.call.modality_ids[:1]

    def _resolution(self, kind, results, **vals):
        """A list with these results, one per name, frozen as they are."""
        lines = []
        for index, result in enumerate(results):
            student = self.env['res.partner'].create({
                'name': NAMES[index], 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': self.group.id, 'birth_date': '2000-01-01'})
            application = self.env['ems.erasmus.application'].create({
                'call_id': self.call.id, 'partner_id': student.id, 'modality_id': self.modality.id})
            score = 0 if result == 'excluded' else 92.5 - 4.25 * index
            lines.append((0, 0, {
                'application_id': application.id, 'modality_id': self.modality.id, 'result': result, 'rank': index + 1,
                'sequence': index + 1, 'public_id': f'***{4100 + index * 37}**', 'score_total': score,
                'exclusion_reason': result == 'excluded' and 'Falta el certificat d\'idiomes.'}))
        return self.env['ems.erasmus.resolution'].create({
            'call_id': self.call.id, 'kind': kind, 'line_ids': lines, 'prepare_date': fields.Datetime.now(), **vals})

    def _shot(self, resolution, name, run='', wait_after='.o_ems_erasmus_bar'):
        # Opened by its address the screen belongs to no app: say which, for the bar's colour.
        menu = self.env.ref('ems.menu_erasmus').id
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}/ems.erasmus.resolution/{resolution.id}',
                      '.o_web_client', name,
                      login='doc_shot_erasmus_resolution', viewport_width=1440, max_height=900, padding=0,
                      wait_for='.o_ems_resolution_form .o_ems_rail', wait_after=wait_after,
                      run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu}); {run}")

    def test_capture_resolution(self):
        self._resolution('admission', [], state='published', publish_date=fields.Datetime.now())
        provisional = self._resolution('provisional', ['selected'] * 5 + ['reserve'] * 4 + ['excluded'])
        self._shot(provisional, 'resolucio-passos.png')
        unfold = "document.querySelector('.o_ems_fold_%s').open = true"
        self._shot(provisional, '2e-resolucio-seleccionats.png', run=unfold % 'selected',
                   wait_after=".o_field_widget[name='selected_line_ids'] .o_data_row")
        self._shot(provisional, '2e-resolucio-exclosos.png', run=unfold % 'excluded',
                   wait_after=".o_field_widget[name='excluded_line_ids'] .o_data_row")
        provisional.write({'state': 'published', 'publish_date': fields.Datetime.now(),
                           'published_by_id': self.coordinator.id})
        self._shot(provisional, '2e-resolucio-publicada.png')
        self._resolution('definitive', [], state='published', publish_date=fields.Datetime.now())
        rectification = self.env['ems.erasmus.resolution'].create({
            'call_id': self.call.id, 'kind': 'rectification', 'prepare_date': fields.Datetime.now(),
            'line_ids': [(0, 0, line.copy_data()[0]) for line in provisional.line_ids]})
        self._shot(rectification, '2e-resolucio-rectificacio.png')
