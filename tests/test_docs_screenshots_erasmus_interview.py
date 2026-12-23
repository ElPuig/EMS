# -*- coding: utf-8 -*-
"""Regenerates the screenshot of the Erasmus+ interview form for the teachers' manual (issue #970):
the fixed questions above each criterion and the four options, taken as the evaluator, a plain
teacher.

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmusInterview' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy them into
docs/assets/erasmus/ by hand afterwards. Fictitious data only, created in the test's own
transaction.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email
from .test_erasmus import upload
from .test_portal_erasmus import create_portal_erasmus_fixtures


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusInterview(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.student.name = 'Laia Exemple Soler'
        cls.call.name = 'Alumnat (exemple)'
        cls.call.modality_ids.name = 'Grau mitjà'
        cls.evaluator = create_role_user(cls, 'teacher', 'doc_shot_erasmus_evaluator', lang='ca_ES',
                                         name='Avaluadora Exemple')
        application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, cls.student)
        upload(application, cls.cv)
        application.action_submit()
        application.interview_place = 'Aula 2.04'
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        cls.call.action_close()
        cls.interview = cls.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': cls.evaluator.id,
            'motivation': '5', 'maturity': '3', 'difficulties': '3', 'money_management': '1'})

    def _shot(self, name, width, height=None, **kwargs):
        # Cut at the window's height, so a shot shows what fits without scrolling.
        self._capture(f'/odoo/action-ems.action_erasmus_my_interviews/{self.interview.id}', '.o_web_client', name,
                      login='doc_shot_erasmus_evaluator', viewport_width=width, max_height=height, padding=0,
                      wait_for='.o_ems_interview_scoring .o_ems_criterion', **kwargs)

    def test_interview_form(self):
        self._shot('entrevista-preguntes.png', 1440, 1000)
        self._shot('entrevista-1280x800.png', 1280, 800)
        self._shot('entrevista-1024x768.png', 1024, 768)
        self.interview.write({'comprehension': '3', 'fluency': '3', 'accuracy': '5'})
        self.interview.application_id.interview_date = fields.Datetime.now() - timedelta(hours=1)
        # No animation: the shot would catch the dialog half way in.
        self._capture(f'/odoo/action-ems.action_erasmus_my_interviews/{self.interview.id}', '.modal-content',
                      'entrevista-revisio.png', login='doc_shot_erasmus_evaluator', viewport_width=1280,
                      wait_for='.o_ems_interview_scoring .o_ems_criterion',
                      run="document.head.insertAdjacentHTML('beforeend', '<style>*{transition:none!important;"
                          "animation:none!important}</style>'); document.querySelector('.o_ems_interview_submit').click()",
                      wait_after='.modal .o_ems_interview_review')
