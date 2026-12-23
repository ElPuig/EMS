# -*- coding: utf-8 -*-
"""Screenshots of the screens of a teacher who applies to a staff call (issue #1065). Tagged
'-standard': run by hand, see test_docs_screenshots.py. Fictitious data only, created in the test's
own transaction."""
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin
from .test_erasmus import PDF
from .test_erasmus_mobility import ErasmusStaffMobilityCase

PLAN = {
    'proposal_a': "Job shadowing a l'Escola Profissional Exemplo de Porto (Portugal), del 14 al 18 de juny. Vull veure "
                  "com organitzen la formació dual amb les empreses, per aplicar-ho al cicle d'SMX.",
    'proposal_b': "Un curs d'anglès a l'Accademia Esempio de Bolonya (Itàlia), del 5 al 9 de juliol. Vull poder fer una "
                  "part del meu mòdul en anglès."}
FORM = '.o_ems_staff_%s_form'


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusTeacher(DocsScreenshotMixin, HttpCase, ErasmusStaffMobilityCase):
    BROWSER_TIMEZONE = 'Europe/Madrid'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff_call.name = 'Convocatòria del personal 2026-2027'
        cls.staff_call.description = '<p>Text d\'exemple per als sol·licitants.</p>'
        for user, name in zip(cls.staff_users, ('Queralt Mostra', 'Roger Exemple', 'Sílvia Prova')):
            user.write({'lang': 'ca_ES', 'tz': 'Europe/Madrid'})
            user.partner_id.name = name
        cls.id_document.name, cls.staff_certificate.name = 'Document d\'identitat', 'Certificat d\'idiomes'

    def _shot(self, path, screen, name, **kwargs):
        # Opened by its address the screen belongs to no app: say which, for the bar's colour.
        menu = self.env.ref('ems.menu_erasmus').id
        run = f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu}); {kwargs.pop('run', '')}"
        self._capture(f'/odoo/action-ems.{path}', '.o_web_client', name, login=self.staff_users[0].login,
                      viewport_width=1440, padding=0, wait_for=f'{FORM % screen} .o_ems_call_head', run=run,
                      wait_after=kwargs.pop('wait_after', '.o_ems_erasmus_bar'),
                      **{'max_height': 1000, **kwargs})

    def test_capture_call(self):
        self._shot(f'action_erasmus_staff_calls/{self.staff_call.id}', 'call', '3a-convocatoria.png')

    def _application(self, **answers):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save(answers, {})
        return application

    def _capture_form(self, step, name, application, **kwargs):
        """The three steps as the teacher sees them, opened on `step`."""
        form = self.env['ems.erasmus.staff.application.wizard'].with_user(self.staff_users[0]).create(
            {'application_id': application.id, 'step': step})
        menu = self.env.ref('ems.menu_erasmus').id
        self._capture(f'/odoo/m-ems.erasmus.staff.application.wizard/{form.id}', '.o_web_client', name,
                      login=self.staff_users[0].login, viewport_width=1440, padding=0, max_height=1100,
                      wait_for='.o_ems_staff_application_form .o_ems_staff_guide',
                      run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu});",
                      wait_after='.o_ems_erasmus_bar', **kwargs)

    def test_capture_form_steps(self):
        self._capture_form('plan', '3b-formulari-1-pla-buit.png', self._application())
        application = self._application(**PLAN)
        self._capture_form('plan', '3b-formulari-1-pla.png', application)
        self._capture_form('about', '3b-formulari-2-sobre-tu.png', application)
        self._capture_form('review', '3b-formulari-3-falta.png', application)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01',
             'declared_language_level': 'c1', 'centre_projects': 'Equip de millora (el coordino)'},
            {self.id_document.id: [('document.pdf', PDF)], self.staff_certificate.id: [('certificat-c1.pdf', PDF)]})
        self._capture_form('review', '3b-formulari-3-revisa.png', application)
