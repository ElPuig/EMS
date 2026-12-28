# -*- coding: utf-8 -*-
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestScreenLayoutTour(HttpCase):
    """The style sheet that comes with EMS keeps lists and contact forms readable."""

    def test_long_texts_and_contact_data(self):
        create_role_user(self, 'secretary', login='screen_layout', lang='en_US')
        self.env.company.write({'ems_custom_style_enabled': True, 'ems_custom_style_css': False})
        self.env['res.partner'].create({
            'name': 'Long provider ' + 'with a name that never ends ' * 20,
            'contact_type': 'provider', 'is_company': True,
            'email': 'a.rather.long.address@provider.example.com', 'phone': '930 000 000',
        })
        self.start_tour('/odoo/action-ems.action_provider_kanban?view_type=list', 'ems_screen_layout',
                        login='screen_layout')
