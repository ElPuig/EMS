# -*- coding: utf-8 -*-
from odoo.tests.common import HttpCase, tagged

from .common import create_role_employee, create_role_user, mock_outgoing_email


@tagged('post_install', '-at_install')
class TestScreenLayoutTour(HttpCase):
    """The style sheet that comes with EMS keeps lists and contact forms readable."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.secretary = create_role_user(cls, 'secretary', login='screen_layout', lang='en_US')
        cls.env.company.write({'ems_custom_style_enabled': True, 'ems_custom_style_css': False})

    def test_long_texts_and_contact_data(self):
        self.env['res.partner'].create({
            'name': 'Long provider ' + 'with a name that never ends ' * 20,
            'contact_type': 'provider', 'is_company': True,
            'email': 'a.rather.long.address@provider.example.com', 'phone': '930 000 000',
        })
        self.start_tour('/odoo/action-ems.action_provider_kanban?view_type=list', 'ems_screen_layout',
                        login='screen_layout')

    def test_cards(self):
        teacher = create_role_user(self, 'teacher', login='screen_layout_teacher', lang='en_US')
        create_role_employee(self, teacher, name='0000 Layout teacher',
                             private_email='layout.teacher@example.com')
        self.env['hr.department'].create({'name': 'Layout department'})
        self.start_tour('/odoo', 'ems_screen_layout_cards', login='screen_layout_teacher')
        self.start_tour('/odoo', 'ems_screen_layout_plain_cards', login='screen_layout')
