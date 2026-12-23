# -*- coding: utf-8 -*-
"""Screenshots for the Erasmus+ team's manual (docs/{en,ca,es}/erasmus/, shots in
docs/assets/erasmus/). Same mechanism and same rules as `test_docs_screenshots.py`: tagged
'-standard' (never part of a normal run), every record made up inside the test's own rolled-back
transaction, PNGs written to /tmp/ems_doc_screenshots and copied into docs/assets/ by hand. Run it
with:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmus' --stop-after-init -c /etc/odoo/odoo.conf"
"""

import base64
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus_group_mobility import create_group_mobility_fixtures
from .test_erasmus_staff import STAFF_PLAN, create_staff_call_fixtures
from .test_erasmus import PDF
from .test_portal_erasmus import create_portal_erasmus_fixtures

# The tabs of a mobility are folded under its path (issue #1002).
OPEN_RECORD = "document.querySelector('.o_ems_path_record').open = true"
# A block under the window's height is not drawn until the page is scrolled to it.
SCROLL_TO = "document.querySelector('%s').scrollIntoView()"
INFO_CARD = (
    '<div class="card border-primary"><div class="card-body">'
    '<h5 class="card-title">Mobilitats Erasmus+ 2026-2027</h5>'
    '<p class="card-text">Estades de pràctiques de 30 dies a empreses europees, per a l\'alumnat de '
    'segon curs de cicles formatius.</p></div></div>'
)


def catalan_names(cls):
    """Invented Catalan names for the call fixtures' English ones, as the manuals show them."""
    cls.student.name, cls.minor.name = 'Marina Exemple', 'Arnau Mostra'
    cls.student.main_group_id.name = 'SMX2A'
    cls.call.modality_ids.name = 'Grau mitjà'
    for document, name in ((cls.cv, 'Currículum Europass'), (cls.certificate, 'Certificat de llengua'),
                           (cls.authorization, 'Autorització familiar'),
                           (cls.evidence, 'Acreditació de menys oportunitats')):
        document.name = name


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmus(DocsScreenshotMixin, HttpCase):
    # The shot ends with the editor open, before saving.
    allow_end_on_form = True

    TECHNICIAN = 'doc_shot_erasmus_technician'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.call.write({'name': 'Mobilitats de pràctiques 2026-2027', 'description': INFO_CARD})
        catalan_names(cls)
        technician = create_role_user(cls, 'erasmus', cls.TECHNICIAN, lang='ca_ES', tz='Europe/Madrid', name='Laia Exemple')
        # The team's members are teachers too: the contact form needs it (see erasmus.md).
        technician.groups_id = [(4, cls.env.ref('ems.group_teacher').id)]
        cls.host = cls.env['res.partner'].create({
            'name': 'Musterschule Reutlingen', 'is_company': True, 'is_erasmus_host': True,
            'contact_type': 'provider', 'street': 'Beispielstrasse 1', 'city': 'Reutlingen', 'zip': '72764',
            'country_id': cls.env.ref('base.de').id, 'website': 'https://musterschule.example.com',
            'erasmus_oid': 'E00000000',
        })

    def test_capture_call_information(self):
        """Issue #774: the code view button in the call's Information for applicants."""
        field = '.o_field_widget[name=description]'
        button = f'{field} .o-we-toolbar button[name=codeview]'
        self.call.action_back_to_draft()  # only editable in draft (issue #1003)
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', field,
                      'convocatoria-informacio-codi.png', login=self.TECHNICIAN,
                      wait_for='.o_notebook a.nav-link[name=description]',
                      click=['.o_notebook a.nav-link[name=description]', f'mouse:{field} .note-editable'],
                      wait_after=[f'{field} .note-editable .card', button],
                      marks=[(button, 1, 'left')])

    def test_capture_call_calendar(self):
        """Issue #767: the call's two blocks, Settings and Calendar, with the deadlines unfolded."""
        utils = self.env['ems.datetime_utils']
        close = utils.datetime_to_odoo(utils.time_float_to_utc_datetime(fields.Date.to_date('2026-11-20'), 23.0))
        self.call.write({'date_open': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(
            fields.Date.to_date('2026-11-09'), 9.0)), 'date_close': close, **self.call._ems_deadlines(close)})
        summary = '.o_form_sheet details.o_ems_erasmus_call_deadlines > summary'
        config = '.o_form_sheet details.o_ems_call_config > summary'
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}',
                      '.o_form_sheet .o_group:has(> .o_inner_group details.o_ems_erasmus_call_deadlines), '
                      '.o_form_sheet .o_group:has(details.o_ems_erasmus_call_deadlines)',
                      'convocatoria-calendari.png', login=self.TECHNICIAN, wait_for=config, click=[config, summary],
                      wait_after=[summary, '.o_form_sheet details.o_ems_erasmus_call_deadlines[open] [name=claims_deadline]'])

    def test_capture_published_call(self):
        """Issue #1003: a published call, its settings in one folded line and only the tabs of its phase."""
        self.call.modality_ids.write({'name': 'GM', 'level_ids': [(6, 0, self.env.ref('ems.level_cfgm').ids)]})
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.o_form_sheet',
                      'convocatoria-publicada.png', login=self.TECHNICIAN,
                      wait_for='.o_form_sheet .o_ems_call_next_step', max_height=620)

    def test_capture_applications_list(self):
        """Issue #1065: a call's applications, in tabs, with the button that admits the ready ones."""
        for name, group in (('Arnau Mostra', 'ready'), ('Jana Prova', 'ready'), ('Pol Fictici', 'ready'),
                            ('Laia Inventada', 'review'), ('Nil Suposat', 'review'), ('Ona Figurada', 'waiting')):
            partner = self.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': self.student.main_group_id.id, 'birth_date': '2000-01-01'})
            application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, partner)
            application._ems_portal_save({}, {self.cv.id: [('cv-exemple.pdf', PDF)]})
            application.action_submit()
            if group != 'review':
                application.document_ids.filtered('attachment_ids').review_state = (
                    'valid' if group == 'ready' else 'needs_change')
        button = '.o_form_view .oe_stat_button[name=action_view_applications]'
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.o_action_manager',
                      'sollicituds-llista.png', login=self.TECHNICIAN, wait_for=button, click=[button],
                      wait_after=['.o_ems_app_tabs button.active[data-tab=review]'], max_height=420)

    def test_capture_application_documents(self):
        """Issue #1003: the documents, the conduct and the exclusion reason in one tab."""
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        application._ems_portal_save({}, {self.cv.id: [('cv-exemple.pdf', PDF)]})
        application.action_submit()
        card = '.o_ems_application_card'
        self._capture(f'/odoo/action-ems.action_erasmus_application/{application.id}', '#ems-clip',
                      'sollicitud-documents-admissio.png', login=self.TECHNICIAN, wait_for=card,
                      run=[self._union_clip_js((card, '.o_ems_fold_answers', '.o_ems_fold_conduct'))],
                      wait_after=['#ems-clip'])

    def test_capture_host_entity(self):
        """Issue #777: the host entity's address, country, website and OID, for the Erasmus team."""
        self._capture(f'/odoo/action-ems.action_erasmus_host_entity/{self.host.id}', '.o_form_sheet', 'entitat-acollida-dades.png',
                      login=self.TECHNICIAN, wait_for='.o_field_widget[name=erasmus_oid]', max_height=540)

    def test_capture_support_rates(self):
        """Issue #778: the organisational support rates, no limit and any length left empty."""
        self._capture('/odoo/action-ems.action_erasmus_support_rate', '.o_list_renderer',
                      'tarifes-suport-organitzatiu.png', login=self.TECHNICIAN,
                      wait_for='.o_list_renderer .o_data_row', max_height=320)

    def test_capture_points_over_maximum(self):
        """Issue #779: a criterion's points over their maximum."""
        application = self.env['ems.erasmus.application'].create({
            'call_id': self.call.id, 'partner_id': self.student.id, 'modality_id': self.call.modality_ids.id,
            'fewer_opportunities_check': 'yes', 'first_mobility': 'yes', 'language_level': 'b2', 'state': 'admitted',
            'scoring_frozen_date': fields.Datetime.now()})
        fold = 'details.o_ems_fold_scoring'
        self._capture(f'/odoo/action-ems.action_erasmus_application/{application.id}', fold,
                      'puntuacio-sobre-maxim.png', login=self.TECHNICIAN, wait_for=f'{fold} > summary',
                      click=[f'{fold} > summary'], wait_after=[f'{fold}[open] [name=score_total]'], max_height=380)

    def test_capture_team_checked_criteria(self):
        """Issue #982: criteria C, D and E as EMS works them out, each with the team's correction."""
        self.certificate.requirement = 'language_declared'
        application = self.env['ems.erasmus.application'].create({
            'call_id': self.call.id, 'partner_id': self.student.id, 'modality_id': self.call.modality_ids.id,
            'declared_language_level': 'b2', 'fewer_opportunities': True, 'first_mobility_ems': 'yes',
            'state': 'admitted', 'scoring_frozen_date': fields.Datetime.now()})
        tab = 'details.o_ems_fold_scoring > summary'
        block = '.o_inner_group:has(.o_field_widget[name=first_mobility_ems])'
        self._capture(f'/odoo/action-ems.action_erasmus_application/{application.id}', block,
                      'barem-comprovat-equip.png', login=self.TECHNICIAN, wait_for=tab, click=[tab],
                      wait_after=[block])

    def test_capture_portal_language_certificate(self):
        """Issue #982: the student declares the level of their certificate, which then asks for it."""
        self.certificate.write({'requirement': 'language_declared', 'name': "Certificats oficials de llengües"})
        self.student_user.lang = 'ca_ES'
        card = '.o_ems_erasmus_language'
        self._capture(f'/my/erasmus/call/{self.call.id}', card, 'portal-certificat-idiomes.png',
                      login=self.student_user.login, wait_for=card,
                      run=["const select = document.querySelector('#declared_language_level');"
                           " select.value = 'b2'; select.dispatchEvent(new Event('change', {bubbles: true}));"],
                      wait_after=['.o_ems_erasmus_language_documents .o_ems_erasmus_document'])

    def test_capture_application_header(self):
        """Issue #784 (3.4, 3.11): what decides an application, on top, and its Application tab."""
        application = self.env['ems.erasmus.application'].create({
            'call_id': self.call.id, 'partner_id': self.student.id, 'modality_id': self.call.modality_ids.id,
            'fewer_opportunities_check': 'yes', 'first_mobility': 'yes', 'language_level': 'b2', 'state': 'admitted',
            'scoring_frozen_date': fields.Datetime.now()})
        self._capture(f'/odoo/action-ems.action_erasmus_application/{application.id}', '.o_form_sheet',
                      'sollicitud-capcalera.png', login=self.TECHNICIAN,
                      wait_for='.o_field_widget[name=score_total]', max_height=420)

    def test_capture_ranking_of_a_call(self):
        """Issue #1065: a call's ranking, one tab per modality and the line after the last place."""
        modality = self.call.modality_ids
        modality.places = 2
        higher = self.env['ems.erasmus.call.modality'].create(
            {'call_id': self.call.id, 'name': 'Grau superior', 'places': 3, 'sequence': 99})
        self.call.write({'state': 'closed', 'min_score': 0})
        applications = self.env['ems.erasmus.application']
        scores = []
        for name, score, of in (('Marina Exemple', 72, modality), ('Arnau Mostra', 66, modality),
                                ('Jana Prova', 58, modality), ('Pol Fictici', 49, modality),
                                ('Laia Inventada', 70, higher)):
            partner = self.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': self.student.main_group_id.id, 'birth_date': '2000-01-01'})
            application = self.env['ems.erasmus.application'].create(
                {'call_id': self.call.id, 'partner_id': partner.id, 'modality_id': of.id, 'state': 'admitted'})
            applications |= application
            scores.append(score)
        # Scores are stored computes over data these shots do not build: written, then ranked.
        self.env.flush_all()
        for application, score in zip(applications, scores):
            self.env.cr.execute("UPDATE ems_erasmus_application SET score_total = %s, score_complete = true, "
                                "is_eligible = true WHERE id = %s", (score, application.id))
        self.env.invalidate_all()
        for field in ('rank', 'needs_draw'):
            self.env.add_to_compute(applications._fields[field], applications)
        applications.mapped('rank')
        ranking = '.o_form_view button[name=action_view_ranking]'
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.o_action_manager',
                      'classificacio-convocatoria.png', login=self.TECHNICIAN, wait_for=ranking, click=[ranking],
                      wait_after=['.o_ems_erasmus_ranking .o_kanban_record:not(.o_kanban_ghost)'], max_height=520)

    def test_capture_call_path(self):
        """Issue #1000: the call's path, the step that comes now with its button."""
        self._closed_call_with_applications()
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.o_form_sheet', 'convocatoria-cami.png',
                      login=self.TECHNICIAN, wait_for='.o_ems_call_next_step button[name=action_admit_ready]',
                      max_height=560)

    def test_capture_call_path_blocked(self):
        """Issue #1000: the path waiting for the Secretary, an applicant with no identity document."""
        applications = self._closed_call_with_applications()
        for application in applications:
            application.document_ids.filtered('attachment_ids').action_mark_valid()
            application.action_admit()
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.o_form_sheet',
                      'convocatoria-cami-bloquejat.png', login=self.TECHNICIAN,
                      wait_for='.o_ems_call_next_step .o_ems_path_waiting', max_height=560)

    def _closed_call_with_applications(self):
        self.student.document_id = '00000000T'
        applications = self.env['ems.erasmus.application']
        for partner in self.student | self.minor:
            application = applications._ems_portal_get_or_create(self.call, partner)
            application._ems_portal_save({}, {line.call_document_id.id: [('document.pdf', PDF)]
                                              for line in application.document_ids.filtered('is_required')})
            application.action_submit()
            applications |= application
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self.call.action_close()
        # The committee's own reminder is out of these shots (see the committee's class).
        self.call.committee_asked = False
        return applications

    def test_capture_interview_schedule(self):
        """Issue #966: the interview schedule, its list of applicants with the drag handle."""
        self.call.panel_ids = [(5, 0, 0)] + [(0, 0, {'user_id': create_role_user(self, 'teacher', login, name=name).id})
                                             for login, name in (('doc_shot_evaluator_1', 'Marta Mostra'),
                                                                 ('doc_shot_evaluator_2', 'Pere Prova'))]
        self.call.state = 'closed'
        second = self.env['res.partner'].create({
            'name': 'Pau Exemple', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.student.main_group_id.id, 'email': 'pau.exemple@example.com'})
        for partner in (self.student, second):
            self.env['ems.erasmus.application'].create({
                'call_id': self.call.id, 'partner_id': partner.id, 'modality_id': self.call.modality_ids.id,
                'state': 'admitted'})
        # From the Actions dropdown, or the header itself when it is the only action offered.
        open_schedule = (
            "(async () => { const toggle = document.querySelector('.o_ems_actions_toggle');"
            " if (toggle) { toggle.click(); await new Promise((resolve) => setTimeout(resolve, 500)); }"
            " document.querySelector('button[name=action_schedule_interviews]').click(); })()")
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', '.modal-content',
                      'programar-entrevistes.png', login=self.TECHNICIAN, wait_for='.o_form_statusbar',
                      run=[open_schedule], wait_after=['.modal .o_row_handle'])


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusStaff(DocsScreenshotMixin, HttpCase):
    """The staff call's shots, on made-up teachers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)
        create_role_user(cls, 'erasmus', TestDocsScreenshotsErasmus.TECHNICIAN, lang='ca_ES', tz='Europe/Madrid',
                         name='Laia Exemple')

    def test_capture_plan_ratings(self):
        """Issue #781: one row per applicant, with how many rated and the mean."""
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01', **STAFF_PLAN},
            {self.id_document.id: [('id.pdf', PDF)]})
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        rating = application.plan_rating_ids[:1]
        rating.write({'concreteness': '1', 'relevance': '1', 'activity_kind': '0.5'})
        rating.sudo().with_user(rating.panel_member_id).action_submit()
        self.staff_users[0].partner_id.name = 'Marta Vidal Roig'
        self.env['ir.rule'].create({
            'name': "Only the shot's", 'domain_force': [('id', 'in', application.plan_rating_ids.ids)],
            'model_id': self.env['ir.model']._get_id('ems.erasmus.plan_rating')})
        self._capture('/odoo/action-ems.action_erasmus_plan_rating', '.o_list_renderer',
                      'valoracions-per-sollicitant.png', login=TestDocsScreenshotsErasmus.TECHNICIAN,
                      wait_for='.o_list_renderer .o_group_header', max_height=180)

    def test_capture_plan_rubric(self):
        """Issue #824: criterion 1's rubric in the panel member's rating, as annex 2."""
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01',
             'proposal_a': "Job shadowing en un institut d'FP de Porto (Portugal), al juny, per veure com organitzen "
                           "la formació dual.",
             'proposal_b': "Un curs d'anglès en una acadèmia de Bolonya (Itàlia), al juliol, per millorar la meva "
                           "competència lingüística."},
            {self.id_document.id: [('id.pdf', PDF)]})
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        rating = application.plan_rating_ids.filtered(lambda line: line.panel_member_id == self.panel_teacher)
        self.panel_teacher.write({'lang': 'ca_ES', 'tz': 'Europe/Madrid'})
        self.panel_teacher.partner_id.name = 'Laia Ferrer Mas'
        self.staff_users[0].partner_id.name = 'Marta Vidal Roig'
        self.staff_call.name = 'Mobilitats de personal 2026-27'
        self._capture(f'/odoo/action-ems.action_erasmus_my_plan_ratings/{rating.id}', '.o_form_sheet',
                      'valoracio-pla-rubrica.png', login=self.panel_teacher.login,
                      wait_for='.o_field_widget[name=concreteness]')

    def test_capture_places_per_project(self):
        """Issue #772: the staff call's places, split among the projects that pay them."""
        self.staff_vet_project.code, self.staff_hed_project.code = '2026-VET', '2026-HED'
        self.staff_call.project_place_ids.filtered(lambda line: line.project_id == self.staff_vet_project).places = 2
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application.write({'state': 'accepted'})
        self.env['ems.erasmus.mobility'].create({'application_id': application.id,
                                                 'project_id': self.staff_vet_project.id})
        config = 'details.o_ems_call_config'
        field = f'{config} .o_field_widget[name=project_place_ids]'
        tab = f'{config} .o_notebook a.nav-link[name=project_places]'
        self._capture(f'/odoo/action-ems.action_erasmus_call/{self.staff_call.id}', field,
                      'convocatoria-personal-places-projecte.png', login=TestDocsScreenshotsErasmus.TECHNICIAN,
                      wait_for=tab, click=[f'{config} > summary', tab],
                      wait_after=[f'{config}[open]', f'{field} .o_data_row'])

    def test_capture_staff_criteria(self):
        """Issue #1003: criterion 2 as EMS says with the team's correction, and the merits with their title."""
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01', **STAFF_PLAN,
             'declared_language_level': 'c1',
             'centre_projects': "Coordinació de l'equip de millora de biblioteca, 2025-2026"},
            {self.id_document.id: [('id.pdf', PDF)]})
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        self.staff_call.action_close()
        application.write({'merits_checked': True, 'merit_ids': [(0, 0, {
            'kind': 'project_coordination', 'name': 'Equip de millora de biblioteca, 2025-2026',
            'document': base64.b64encode(PDF), 'document_filename': 'acta-exemple.pdf'})]})
        fold = 'details.o_ems_fold_staff_scoring'
        self._capture(f'/odoo/action-ems.action_erasmus_application/{application.id}', fold,
                      'personal-criteris-merits.png', login=TestDocsScreenshotsErasmus.TECHNICIAN,
                      wait_for=f'{fold} > summary',
                      run=["document.head.insertAdjacentHTML('beforeend', '<style>.o_ems_application_card, "
                           ".o_ems_fold_answers, .o_ems_call_next_step {display: none !important}</style>')",
                           f"document.querySelector('{fold} > summary').click()"],
                      wait_after=[f'{fold} > summary', f'{fold}[open] [name=merit_ids] .o_data_row'], max_height=1400)



@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusGroup(DocsScreenshotMixin, HttpCase):
    """The group mobilities' shots, on made-up groups and students."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        # Created by a coordinator whose language is English.
        create_group_mobility_fixtures(cls)
        technician = create_role_user(cls, 'erasmus', TestDocsScreenshotsErasmus.TECHNICIAN, lang='ca_ES',
                                      tz='Europe/Madrid', name='Laia Exemple')
        technician.groups_id = [(4, cls.env.ref('ems.group_teacher').id)]

    def test_capture_selection_criteria(self):
        """Issue #780: the default selection criteria, read in Catalan."""
        field = '.o_field_widget[name=tie_break]'
        self._capture(f'/odoo/action-ems.action_erasmus_group_mobility/{self.mobility.id}',
                      '.o_notebook .tab-content', 'mobilitat-grup-criteris.png', login=TestDocsScreenshotsErasmus.TECHNICIAN,
                      wait_for='.o_ems_path_record', run=[OPEN_RECORD, SCROLL_TO % '.o_notebook'],
                      wait_after=[field, field], max_height=295)

    def test_capture_selection_score(self):
        """Issue #773: the selection ranked by the score, next to the average."""
        for student, name in zip(self.students, ('Marina Model', 'Arnau Mostra', 'Jana Prova', 'Pol Fictici')):
            student.name = name
        for group, name in zip(self.students[:4].main_group_id, ('SMX2A', 'SMX2B')):
            group.name = name
        Registration = self.env['ems.erasmus.group.registration']
        first = Registration._ems_portal_enrol(self.mobility, self.students[0], fewer_opportunities=True)
        for student in self.students[1:4]:
            Registration._ems_portal_enrol(self.mobility, student)
        self.env['ems.strike'].create({'student_id': self.students[1].id, 'teacher_id': self.other_teacher.id,
                                       'date': fields.Datetime.now() - timedelta(minutes=5)})
        averages = dict(zip(self.students[:4], (7.0, 8.4, 7.6, 6.9)))
        with patch.object(type(self.env['ems.erasmus.application']), '_ems_partner_grade_values',
                          side_effect=lambda partner, _course: [{'grade': averages[partner], 'hours': 100}]):
            self.mobility.with_user(self.coordinator_user).action_close_enrolment()
        first.fewer_opportunities_check = 'yes'
        field = '.o_field_widget[name=registration_ids]'
        self._capture(f'/odoo/action-ems.action_erasmus_group_mobility/{self.mobility.id}', f'{field} table',
                      'mobilitat-grup-puntuacio.png', login=TestDocsScreenshotsErasmus.TECHNICIAN,
                      wait_for='.o_ems_path_record',
                      run=[OPEN_RECORD, "document.querySelector('.o_notebook a.nav-link[name=selection]').click()",
                           SCROLL_TO % field],
                      wait_after=['.o_notebook a.nav-link[name=selection]', f'{field} .o_data_row:nth-child(4)', field])
