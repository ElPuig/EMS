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
# The user's initial gets a random colour, orange among them: none in the manuals.
GREY_AVATAR = ("document.head.insertAdjacentHTML('beforeend', '<style>.o_user_menu img {filter: grayscale(1)}"
               "</style>');")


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
        run = f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu}); {GREY_AVATAR} {kwargs.pop('run', '')}"
        self._capture(f'/odoo/action-ems.{path}', '.o_web_client', name, login=self.staff_users[0].login,
                      viewport_width=1440, padding=0, wait_for=f'{FORM % screen} .o_ems_call_head', run=run,
                      wait_after=kwargs.pop('wait_after', '.o_ems_erasmus_bar'),
                      **{'max_height': 1000, **kwargs})

    def test_capture_call(self):
        self._shot(f'action_erasmus_staff_calls/{self.staff_call.id}', 'call', 'convocatoria-personal-docent.png')

    def _shot_follow(self, application, name, fold=None):
        run = f"document.querySelector('details.o_ems_fold_{fold}').open = true;" if fold else ''
        self._shot(f'action_erasmus_my_applications/{application.id}', 'follow', name, run=run)

    def test_capture_follow_up(self):
        application = self._application(**PLAN)
        self._shot_follow(application, '3c-seguiment-esborrany.png')
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01'},
            {self.id_document.id: [('document.pdf', PDF)]})
        application.action_submit()
        self._shot_follow(application, '3c-seguiment-presentada.png')

    def test_capture_follow_up_place(self):
        self._accepted_staff()
        application = self.staff_call.application_ids.filtered(lambda application: application.state == 'selected')
        application.write(PLAN)
        # Every shot logs in as the first teacher of the list: here, the one with the place offered.
        self.staff_users = [application.partner_id.user_ids]
        self._shot_follow(application, 'sollicitud-personal-placa.png')
        self._shot_follow(application, '3c-seguiment-placa-resultat.png', fold='result')
        self._shot_follow(application, '3c-seguiment-que-ve-despres.png', fold='after')
        application.offer_ids.action_accept()
        self._shot_follow(application, '3c-seguiment-acceptada.png')

    def test_capture_mobility(self):
        """"My mobility", the proposal to send, waiting for the Direction and once validated."""
        mobility = self._accepted_staff()
        self.staff_users = [mobility.partner_id.user_ids]
        path = f'action_erasmus_my_mobilities/{mobility.id}'
        self._shot(path, 'follow', '4c-meva-mobilitat-proposta.png')
        self._send_proposal(mobility, proposal_host='Escola Profissional Exemplo')
        self._shot(path, 'follow', '4c-meva-mobilitat-direccio.png',
                   run="document.querySelector('details.o_ems_fold_activity').open = true;")
        mobility.with_user(self.director_user).action_validate_proposal()
        mobility.write({'project_id': self.staff_vet_project.id, 'grant_amount': 1200})
        self._shot(path, 'follow', 'la-meva-mobilitat.png', max_height=1300)
        self._shot(path, 'follow', '4c-meva-mobilitat-beca.png', max_height=1500,
                   run="document.querySelectorAll('details.o_ems_path_fold').forEach((fold) => (fold.open = "
                       "fold.matches('.o_ems_fold_grant, .o_ems_fold_steps')));")

    def test_capture_direction(self):
        """What the Direction validates, and a change of what they had validated."""
        mobility = self._accepted_staff()
        mobility.partner_id.name = 'Queralt Mostra'
        self.director_user.lang = 'ca_ES'
        menu = self.env.ref('ems.menu_erasmus').id

        def shot(name):
            self._capture(f'/odoo/action-ems.action_erasmus_mobility/{mobility.id}', '.o_web_client', name,
                          login=self.director_user.login, viewport_width=1440, padding=0, max_height=1100,
                          wait_for='.o_ems_decision_card',
                          run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu});",
                          wait_after='.o_ems_erasmus_bar')
        self._send_proposal(mobility, proposal_host='Escola Profissional Exemplo', proposal_contact='Persona Exemple',
                            proposal_notes='Veure com organitzen la formació dual.')
        shot('validacio-direccio.png')
        mobility.with_user(self.director_user).action_validate_proposal()
        self._send_proposal(mobility, proposal_date_start='2027-06-21', proposal_date_end='2027-06-25')
        shot('4f-direccio-canvi.png')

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
                      run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu}); {GREY_AVATAR}",
                      wait_after='.o_ems_erasmus_bar', **kwargs)

    def test_capture_form_steps(self):
        self._capture_form('plan', '3b-formulari-1-pla-buit.png', self._application())
        application = self._application(**PLAN)
        self._capture_form('plan', 'sollicitud-personal-formulari.png', application)
        self._capture_form('about', '3b-formulari-2-sobre-tu.png', application)
        self._capture_form('review', '3b-formulari-3-falta.png', application)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01',
             'declared_language_level': 'c1', 'centre_projects': 'Equip de millora (el coordino)'},
            {self.id_document.id: [('document.pdf', PDF)], self.staff_certificate.id: [('certificat-c1.pdf', PDF)]})
        self._capture_form('review', 'sollicitud-personal-revisa.png', application)
