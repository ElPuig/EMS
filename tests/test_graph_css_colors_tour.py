# -*- coding: utf-8 -*-
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestGraphCssColorsTour(HttpCase):
    """Issue #597: graph views take their colours from the custom style sheet."""

    def setUp(self):
        super().setUp()
        create_role_user(self, 'teacher', login='graph_colors', password='graph_colors', lang='en_US')
        # Two groups at least, so the pie has two slices.
        self.env['res.partner'].create([{'name': 'Graph Person', 'is_company': False},
                                        {'name': 'Graph Company', 'is_company': True}])
        self.action = self.env['ir.actions.act_window'].create({
            'name': 'Graph colours', 'res_model': 'res.partner', 'view_mode': 'graph',
            'context': "{'group_by': ['is_company']}",
        })

    def _tour(self, css, tour):
        self.env.company.write({'ems_custom_style_enabled': True, 'ems_custom_style_css': css})
        self.start_tour(f'/odoo/action-{self.action.id}', tour, login='graph_colors')

    def test_colors_from_the_style_sheet(self):
        self._tour('body { --ems-chart-color-1: #112233; --ems-chart-color-2: #445566; }', 'ems_graph_css_colors')

    def test_odoo_colors_without_them(self):
        self._tour('body { color: inherit; }', 'ems_graph_default_colors')
