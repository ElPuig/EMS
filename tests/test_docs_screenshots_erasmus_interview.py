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
        cls.evaluator = create_role_user(cls, 'teacher', 'doc_shot_erasmus_evaluator', lang='ca_ES',
                                         name='Avaluadora Exemple')
        application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, cls.student)
        upload(application, cls.cv)
        application.action_submit()
        application.write({'requirements_check': 'met', 'interview_place': 'Aula 2.04'})
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        cls.call.action_close()
        cls.interview = cls.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': cls.evaluator.id,
            'motivation': '5', 'maturity': '3', 'difficulties': '3', 'money_management': '1'})

    def test_interview_form(self):
        self._capture(f'/odoo/action-ems.action_erasmus_my_interviews/{self.interview.id}', '.o_form_sheet',
                      'entrevista-preguntes.png', login='doc_shot_erasmus_evaluator',
                      wait_for=".o_form_view div[name='english_questions']")
