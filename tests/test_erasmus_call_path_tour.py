from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import mock_outgoing_email
from .test_erasmus_committee import create_committee


class ErasmusCallPathTourMixin:

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_committee(cls)
        # The team, who also teaches: writing minutes is the teachers' (issue #1045).
        cls.technician = cls.team
        cls.technician.lang = 'en_US'
        now = fields.Datetime.now()
        cls.call = cls.env['ems.erasmus.call'].create({
            'name': 'Tour path call', 'audience': 'staff',
            'staff_level_ids': [(6, 0, cls.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, cls.technician.ids)],
            'panel_ids': [(0, 0, {'user_id': user.id}) for user in cls.members],
            'description': '<p>Tour first text</p>',
            'date_open': now + timedelta(days=1), 'date_close': now + timedelta(days=10)})
        cls.env['ems.erasmus.application'].create({
            'call_id': cls.call.id, 'partner_id': cls.members[0].partner_id.id, 'state': 'submitted'})


@tagged('post_install', '-at_install')
class TestErasmusCallPathTour(ErasmusCallPathTourMixin, HttpCase):
    """Issue #1000 - the call's path in the browser, as the Mobility technician (the call action's
    list and form)."""

    def test_call_path_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_call_path', login=self.technician.login)
        self.assertEqual(self.call.state, 'published')
        self.assertEqual(self.call.committee_minute_id.state, 'draft')
        self.assertIn('Tour second text', self.call.description)


@tagged('post_install', '-at_install')
class TestErasmusCallCommitteePhoneTour(ErasmusCallPathTourMixin, HttpCase):
    browser_size = '390x844'
    touch_enabled = True

    def test_call_committee_phone_tour(self):
        self.call.with_user(self.technician).action_publish()
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_call_committee_phone',
                        login=self.technician.login)
        self.assertEqual(self.call.committee_minute_id.state, 'draft')
