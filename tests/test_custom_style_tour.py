# -*- coding: utf-8 -*-
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestCustomStyleTour(HttpCase):
    """Issue #597: restoring the style sheet from Settings."""

    def test_restore_the_default_sheet(self):
        create_role_user(self, 'settings_admin', login='style_reset')
        self.env.company.write({'ems_custom_style_enabled': True, 'ems_custom_style_css': '/* ems-own-sheet */'})
        self.start_tour('/odoo/action-base_setup.action_general_configuration', 'ems_custom_style_reset',
                        login='style_reset')
        self.assertFalse(self.env.company.ems_custom_style_css)
