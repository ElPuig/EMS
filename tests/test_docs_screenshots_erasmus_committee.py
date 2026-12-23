# -*- coding: utf-8 -*-
"""Screenshots of the evaluation committee of a call, the replacement of its rules and its applicants'
emails (issue #1045) for the Erasmus+ team's manuals (docs/{en,ca,es}/erasmus/{process-and-deadlines,
calls-and-applications}.md; shots in docs/assets/erasmus/). Same mechanism and rules as
`test_docs_screenshots.py`: tagged '-standard', every record made up inside the test's rolled-back
transaction. Run it with the service stopped:

    scripts/testing/as_odoo.sh bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmusCommittee' --stop-after-init -c /etc/odoo/odoo.conf"
"""

import base64
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, mock_outgoing_email
from .test_docs_screenshots_erasmus import INFO_CARD
from .test_erasmus import PDF, create_erasmus_fixtures
from .test_erasmus_committee import create_committee

ACTIONS = '.o_form_statusbar .o_ems_actions_toggle'
CARD = '.o_ems_call_next_step button.o_ems_path_primary'


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusCommittee(DocsScreenshotMixin, HttpCase):
    allow_end_on_form = True
    BROWSER_TIMEZONE = 'Europe/Madrid'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        create_committee(cls)
        cls.minute_type.name = 'Acta de reunió genèrica'
        cls.team.write({'lang': 'ca_ES', 'tz': 'Europe/Madrid', 'name': 'Laia Exemple'})
        for user, employee, name in zip(cls.members, cls.member_employees, ('Marta Mostra', 'Pere Prova')):
            user.name = employee.name = name
        now = fields.Datetime.now()
        cls.call.sudo().write({
            'name': 'Mobilitats de pràctiques 2026-2027', 'description': INFO_CARD,
            'rules_document': base64.b64encode(PDF), 'rules_filename': 'bases-2026-2027.pdf',
            'date_close': now + timedelta(days=20), 'interview_deadline': now + timedelta(days=34),
            'panel_ids': [(5, 0, 0)] + [(0, 0, {'user_id': user.id, 'post': post}) for user, post in zip(
                cls.members, ("Cap d'estudis", 'Coordinació Erasmus+'))]})
        for partner, name, email in ((cls.student, 'Marina Exemple', 'marina.exemple@example.com'),
                                     (cls.minor, 'Arnau Mostra', 'arnau.mostra@example.com')):
            partner.write({'name': name, 'student_email': email})
            application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, partner)
            application.sudo().state = 'submitted'
        cls.call.modality_ids.write({'name': 'GM', 'level_ids': [(6, 0, cls.env.ref('ems.level_cfgm').ids)]})
        cls.url = f'/odoo/action-ems.action_erasmus_call/{cls.call.id}'

    def _shot(self, selector, filename, **options):
        self._capture(options.pop('url', self.url), selector, filename, login=self.team.login, **options)

    def test_capture_the_step(self):
        self._shot('.o_form_sheet', 'convocatoria-comissio-acta.png', wait_for=CARD, max_height=560)

    def test_capture_waiting(self):
        """The minute's thread open: the step and the call wait, both in orange."""
        self.call.with_user(self.team).action_prepare_committee_minute()
        minute = self.call.committee_minute_id.with_user(self.team)
        minute.approver_employee_id = self.member_employees[0].id
        minute.action_start_meeting()
        self.env.cr.precommit.run()
        self._shot('.o_form_sheet', 'convocatoria-cami-oberta.png', wait_for='.o_ems_call_path', max_height=560)

    def test_capture_replace_rules(self):
        entry = 'button[name=action_replace_rules]'
        self._shot('.modal-content', 'convocatoria-substituir-bases.png', wait_for=ACTIONS, click=[ACTIONS, entry],
                   wait_after=[entry, '.modal-content .note-editable .card'], padding=0)

    def test_capture_emails(self):
        entry = 'button[name=action_copy_applicant_emails]'
        self._shot('.modal-content', 'convocatoria-copiar-correus.png', wait_for=ACTIONS, click=[ACTIONS, entry],
                   wait_after=[entry, '.modal-content .o_clipboard_button'], padding=0)
