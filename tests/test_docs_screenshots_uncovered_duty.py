"""Regenerates the screenshots of the warning about classes and guard duties nobody covers (issue
#1030): the email a Department Chief gets and the settings dialog that chooses who gets it. Invented
people only.

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsUncoveredDuty' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots; copy them into docs/assets/<role>/ by hand afterwards.
"""
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user
from .test_uncovered_duty import UncoveredDutyCase


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsUncoveredDuty(DocsScreenshotMixin, UncoveredDutyCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.chief.user_id.write({'lang': 'ca_ES', 'notification_type': 'email'})
        cls.chief.name = 'Joan Exemple Vila'
        cls.deputy.name = 'Marta Exemple Riu'
        cls.head.name = 'Pere Exemple Sala'
        cls.teacher_a.name = 'Anna Exemple Font'
        cls.space.write({'name': 'Aula 12', 'code': 'A12'})
        cls.subject.acronym = 'MP 0484'
        cls.group_a.name = 'SMX1A'

    def test_capture_email(self):
        self._class_today(periods=((11, 12), (12, 13)))
        with patch.object(type(self.env['mail.mail']), 'send', lambda *args, **kwargs: True):
            message = self._run()[self.chief.user_id]
        mail = self.env['mail.mail'].sudo().search([('mail_message_id', '=', message.id)], limit=1)
        self._capture_email(message.subject, mail.body_html, 'uncovered-duty-email.png', login=self.chief.user_id.login)

    def test_capture_settings(self):
        self.area.name = 'Formació Professional'
        self.area2.name = 'ESO i Batxillerat'
        create_role_user(self, 'settings_admin', 'doc_shot_uncovered', lang='ca_ES', name='Administrador EMS')
        areas = (self.area | self.area2).ids
        with patch.object(type(self.env['ems.course']), '_get_guard_duty_board_area_records',
                          lambda course: course.env['hr.department'].browse(areas)):
            self._capture(
                '/odoo/action-ems.action_uncovered_duty_settings', '.modal-content', 'admin-uncovered-duty-areas.png',
                login='doc_shot_uncovered', wait_for='.modal .o_data_row + .o_data_row')
