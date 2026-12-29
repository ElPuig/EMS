# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged
from odoo.tools.image import base64_to_image

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestEquipmentDeliveryTour(HttpCase):

    def test_equipment_delivery_tour(self):
        create_role_user(self, 'head_of_studies', 'test_delivery_tour')
        self.start_tour('/odoo', 'ems_equipment_delivery', login='test_delivery_tour')
        laptops = self.env['ems.equipment'].search([('serial', 'like', 'TDTOUR')])
        self.assertEqual(set(laptops.mapped('serial')), {'TDTOUR01', 'TDTOUR0X', 'TDTOUR99'})

    def test_equipment_delivery_secretary_tour(self):
        create_role_user(self, 'secretary', 'test_delivery_secretary_tour')
        self.start_tour('/odoo', 'ems_equipment_delivery_secretary', login='test_delivery_secretary_tour')

    def test_equipment_delivery_photo_tour(self):
        create_role_user(self, 'tac_admin', 'test_delivery_photo_tour')
        self.start_tour('/odoo', 'ems_equipment_delivery_photo', login='test_delivery_photo_tour')
        laptops = self.env['ems.equipment'].search([('serial', 'in', ('TDPHOT01', 'TDPHOT02', 'TDPHOT99'))], order='serial')
        self.assertEqual(laptops.mapped('mac'), ['C8:95:CE:00:00:01', 'C8:95:CE:00:00:02', 'C8:95:CE:00:00:99'])
        self.assertEqual([max(base64_to_image(laptop.label_photo).size) for laptop in laptops], [1400] * 3)
        self.assertEqual(laptops.mapped('model')[2], '83LGS08E00')
