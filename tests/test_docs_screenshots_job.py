# -*- coding: utf-8 -*-
"""Screenshot of the administrator manual's job position section (see test_docs_screenshots.py
for how to run it: '-standard' on purpose)."""
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsJob(DocsScreenshotMixin, HttpCase):

    def test_capture_job_position_form(self):
        create_role_user(self, 'academic_admin', 'doc_shot_job_admin', lang='ca_ES', name='Administració')
        job = self.env.ref('ems.job_social_integrator')
        self._capture(
            '/odoo/action-ems.action_job_tree/%d' % job.id, '.o_form_sheet', 'job-position-form.png',
            login='doc_shot_job_admin', wait_for=".o_form_sheet div[name='group_id']")
