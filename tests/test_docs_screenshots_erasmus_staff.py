# -*- coding: utf-8 -*-
"""Screenshots of the screens of a teacher who applies to a staff call (issue #1065). Tagged
'-standard': run by hand, see test_docs_screenshots.py. Fictitious data only, created in the test's
own transaction."""
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin
from .test_erasmus_mobility import ErasmusStaffMobilityCase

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
