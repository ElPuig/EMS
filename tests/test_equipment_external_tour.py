# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestEquipmentExternalTour(HttpCase):

    def test_equipment_external_tour(self):
        create_role_user(self, 'head_of_studies', 'test_external_tour')
        laptop = self.env['ems.equipment'].create({'serial': 'TTX0AAA1'})
        self.start_tour('/odoo', 'ems_equipment_external', login='test_external_tour')
        self.assertEqual(laptop.sace, '900000000771')
        self.assertTrue(self.env['ems.equipment.external'].search([('serial', '=', 'TTX0AAA2')]).ignored)
        self.assertTrue(self.env['ems.equipment.external_type'].search([('name', '=', 'Tour monitor')]).followed)

    def test_equipment_external_secretary_tour(self):
        create_role_user(self, 'secretary', 'test_external_secretary_tour')
        self.env['ems.equipment.external']._ems_import('indic', [{'raw_serial': 'STTX0AAA3'}])
        self.start_tour('/odoo', 'ems_equipment_external_secretary', login='test_external_secretary_tour')
