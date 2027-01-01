# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestEquipmentTour(HttpCase):

    def test_equipment_tour(self):
        """As a Head of Studies, the least-privileged role that manages equipment."""
        create_role_user(self, 'head_of_studies', 'test_equipment_tour')
        room = self.env['ems.space'].create({'code': 'TEQT-A', 'name': '000 Tour Equipment Room'})
        self.env['ems.equipment'].create([
            {'serial': 'TQTOUR01', 'model': 'Tour laptop', 'space_id': room.id},
            {'serial': 'TQTOUR02', 'model': 'Tour laptop', 'space_id': room.id}])
        self.start_tour('/odoo', 'ems_equipment', login='test_equipment_tour')
        laptop = self.env['ems.equipment'].search([('serial', '=', 'PWTOUR03')])
        self.assertEqual((laptop.brand, laptop.space_id), ('Tour brand', room))
        self.assertTrue(laptop.last_check_date)
        retired = self.env['ems.equipment'].search([('serial', '=', 'TQTOUR01')])
        self.assertEqual((retired.state, retired.retire_reason), ('retired', 'lost'))

    def test_equipment_secretary_tour(self):
        create_role_user(self, 'secretary', 'test_equipment_secretary_tour')
        self.env['ems.equipment.vpn_range'].search([]).unlink()
        self.env['ems.equipment'].create({
            'serial': 'TQTOUR01', 'model': 'Tour laptop', 'audience': 'student', 'vpn_ip': '198.51.100.77', 'lan_ip': '192.0.2.77'})
        self.start_tour('/odoo', 'ems_equipment_secretary', login='test_equipment_secretary_tour')

    def test_equipment_configuration_tour(self):
        create_role_user(self, 'tac_admin', 'test_equipment_configuration_tour')
        self.start_tour('/odoo', 'ems_equipment_configuration', login='test_equipment_configuration_tour')

    def test_equipment_addresses_tour(self):
        create_role_user(self, 'head_of_studies', 'test_equipment_addresses_tour')
        self.env['ems.equipment.vpn_range'].search([]).unlink()
        laptops = self.env['ems.equipment'].create([{'serial': serial, 'model': 'Tour laptop'} for serial in ('TQTOUR01', 'TQTOUR02')])
        self.start_tour('/odoo', 'ems_equipment_addresses', login='test_equipment_addresses_tour')
        self.assertEqual(laptops.mapped('vpn_ip'), ['198.51.100.20', '198.51.100.21'])

    def test_equipment_configure_one_tour(self):
        create_role_user(self, 'head_of_studies', 'test_equipment_configure_tour')
        self.env['ems.equipment.vpn_range'].search([]).unlink()
        laptop = self.env['ems.equipment'].create({
            'serial': 'TQTOUR01', 'audience': 'student', 'vpn_ip': '198.51.100.77', 'lan_ip': '192.0.2.77', 'to_configure': True})
        self.start_tour('/odoo', 'ems_equipment_configure_one', login='test_equipment_configure_tour')
        self.assertEqual((laptop.state, laptop.retire_reason, laptop.guest_user), ('retired', 'stolen', False))

    def test_equipment_kea_tour(self):
        create_role_user(self, 'head_of_studies', 'test_equipment_kea_tour')
        ready, _lacking = self.env['ems.equipment'].create([
            {'serial': 'TQTOUR01', 'mac': 'C8:95:CE:00:00:4C', 'lan_ip': '192.0.2.77'}, {'serial': 'TQTOUR02'}])
        self.start_tour('/odoo', 'ems_equipment_kea', login='test_equipment_kea_tour')
        self.assertEqual(ready.kea_state, 'ready')
