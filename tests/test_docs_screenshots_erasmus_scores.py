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
        self._shot('action_erasmus_my_interviews', '2f-entrevistes.png')
