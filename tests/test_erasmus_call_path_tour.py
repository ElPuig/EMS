from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email


@tagged('post_install', '-at_install')
class TestErasmusCallPathTour(HttpCase):
    """Issue #1000 - the call's path in the browser, as the Mobility technician (the call action's
    list and form)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.technician = create_role_user(cls, 'erasmus', 'test_call_path_tour_technician')
        now = fields.Datetime.now()
        cls.call = cls.env['ems.erasmus.call'].create({
            'name': 'Tour path call', 'audience': 'staff',
            'staff_level_ids': [(6, 0, cls.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, cls.technician.ids)],
            'date_open': now + timedelta(days=1), 'date_close': now + timedelta(days=10)})

    def test_call_path_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_call_path', login=self.technician.login)
        self.assertEqual(self.call.state, 'published')
