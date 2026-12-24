# -*- coding: utf-8 -*-
"""Screenshots of the evaluator's lists (issue #1065). Tagged '-standard': run by hand, see
test_docs_screenshots.py. Fictitious data only, created in the test's own transaction."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus_staff import create_staff_call_fixtures


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusScores(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)
        cls.evaluator = create_role_user(cls, 'teacher', 'doc_shot_erasmus_scorer', lang='ca_ES',
                                         name='Avaluadora Exemple')
        cls.staff_call.name = 'Convocatòria del personal (exemple)'
        cls.call.name = 'Alumnat (exemple)'
        deadline = fields.Datetime.now() + timedelta(days=5)
        (cls.call | cls.staff_call).write({'interview_deadline': deadline.replace(hour=13, minute=0, second=0)})

    def _applications(self, call, names):
        applications = []
        for name in names:
            partner = self.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': self.group.id, 'birth_date': '2000-01-01'})
            applications.append(self.env['ems.erasmus.application'].create({
                'call_id': call.id, 'partner_id': partner.id, 'modality_id': call.modality_ids[:1].id,
                'state': 'admitted'}))
        return applications

    def _shot(self, action, name):
        self._capture(f'/odoo/action-ems.{action}', '.o_web_client', name, login='doc_shot_erasmus_scorer',
                      viewport_width=1440, max_height=900, padding=0, wait_for='.o_ems_scores_line')

    def test_capture_score_lists(self):
        names = ['Núria Exemple', 'Oriol Prova', 'Queralt Mostra', 'Roger Exemple', 'Sara Prova', 'Teo Mostra',
                 'Unai Exemple']
        for index, application in enumerate(self._applications(self.staff_call, names)):
            rating = self.env['ems.erasmus.plan_rating'].create({
                'application_id': application.id, 'panel_member_id': self.evaluator.id,
                'evaluator_id': self.evaluator.id})
            if index < 2:
                rating.write({'concreteness': '1', 'relevance': ('1', '0.5')[index],
                              'activity_kind': ('0.5', '0')[index]})
                rating.action_submit()
        self.env.ref('ems.group_erasmus_panel').users = [(4, self.evaluator.id)]
        now = fields.Datetime.now().replace(second=0)
        for index, application in enumerate(self._applications(self.call, names[:5])):
            application.write({'interview_place': 'Aula 2.04',
                               'interview_date': now + timedelta(minutes=30 * index - 70)})
            interview = self.env['ems.erasmus.interview'].create({
                'application_id': application.id, 'evaluator_id': self.evaluator.id})
            if index < 2:
                interview.write({field: '3' for field in interview._ems_criteria})
                interview.action_submit()
        self._shot('action_erasmus_my_plan_ratings', '2f-plans.png')
        self._shot('action_erasmus_my_interviews', 'entrevistes-llista.png')

    def test_capture_plan_rating(self):
        first, second = self._applications(self.staff_call, ['Queralt Mostra', 'Roger Exemple'])
        first.write({
            'proposal_a': "Job shadowing a l'Escola Professional Exemple de Porto (Portugal), del 14 al 18 de juny. "
                          "Vull veure com organitzen la formació dual amb les empreses per aplicar-ho al cicle d'SMX.",
            'proposal_b': "Curs d'anglès a l'Acadèmia Mostra de Bolonya (Itàlia), del 5 al 9 de juliol, per fer "
                          "classes en anglès al grau superior."})
        second.write({'proposal_a': first.proposal_a, 'proposal_b': first.proposal_b})
        create_role_user(self, 'erasmus', 'doc_shot_erasmus_rating_team', lang='ca_ES', name='Tècnica Exemple')
        open_one, sent = (self.env['ems.erasmus.plan_rating'].create({
            'application_id': application.id, 'panel_member_id': self.evaluator.id,
            'evaluator_id': self.evaluator.id}) for application in (first, second))
        open_one.write({'concreteness': '1', 'relevance': '1'})
        sent.write({'concreteness': '1', 'relevance': '0.5', 'activity_kind': '0.5'})
        sent.action_submit()
        menu = self.env.ref('ems.menu_erasmus').id
        for name, rating, login, action in (
                ('2g-pla.png', open_one, 'doc_shot_erasmus_scorer', 'action_erasmus_my_plan_ratings'),
                ('2g-pla-enviat.png', sent, 'doc_shot_erasmus_scorer', 'action_erasmus_my_plan_ratings'),
                ('2g-pla-equip.png', open_one, 'doc_shot_erasmus_rating_team', 'action_erasmus_plan_rating')):
            self._capture(f'/odoo/action-ems.{action}/{rating.id}', '.o_web_client', name, login=login,
                          viewport_width=1440, max_height=1150, padding=0, wait_for='.o_ems_plan_rating_form .o_ems_plan_bar',
                          run=f"odoo.__WOWL_DEBUG__.root.env.services.menu.setCurrentMenu({menu});",
                          wait_after='.o_ems_erasmus_bar')
