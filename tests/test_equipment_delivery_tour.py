# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestEquipmentDeliveryTour(HttpCase):

    def test_equipment_delivery_tour(self):
        create_role_user(self, 'head_of_studies', 'test_delivery_tour')
        self.start_tour('/odoo', 'ems_equipment_delivery', login='test_delivery_tour')
        laptops = self.env['ems.equipment'].search([('serial', 'like', 'TDTOUR')])
        self.assertEqual(set(laptops.mapped('serial')), {'TDTOUR01', 'TDTOUR0X'})

    def test_equipment_delivery_secretary_tour(self):
        create_role_user(self, 'secretary', 'test_delivery_secretary_tour')
        self.start_tour('/odoo', 'ems_equipment_delivery_secretary', login='test_delivery_secretary_tour')
