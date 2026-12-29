# -*- coding: utf-8 -*-
"""Regenerates the screenshots of the equipment manuals (issues #1082 and following).

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsEquipment' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy each into
docs/assets/admin/ by hand afterwards. Made-up equipment only, in the test's rolled-back
transaction, and addresses from the ranges reserved for documentation."""
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user

MANAGER = 'doc_shot_equipment'


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsEquipment(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = create_role_user(cls, 'tac_admin', MANAGER, lang='ca_ES', name='Coordinació TAC Exemple')
        # Only the fixtures are seen, whatever the database has.
        cls.env['ems.equipment.count'].search([]).sudo().line_ids.unlink()
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.env['ems.equipment.vpn_range'].create([
            {'audience': 'student', 'ip_from': '198.51.100.10', 'ip_to': '198.51.100.250'},
            {'audience': 'staff', 'ip_from': '203.0.113.10', 'ip_to': '203.0.113.120'}])
        cls.room, cls.store = cls.env['ems.space'].create([
            {'code': 'EX-1', 'name': 'Aula Exemple'}, {'code': 'EX-2', 'name': 'Magatzem Exemple'}])
        Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        common = {'brand': 'Lenovo', 'model': '300w Gen 5', 'last_check_date': '2026-10-05'}
        cls.laptops = Equipment.create([
            {**common, 'serial': f'EX0MAV{number}{number}', 'audience': 'student', 'space_id': cls.room.id,
             'mac': f'C8:95:CE:00:00:0{number}', 'lan_ip': f'192.0.2.{number + 10}', 'vpn_ip': f'198.51.100.{number + 10}'}
            for number in range(1, 5)] + [
            {**common, 'serial': 'EX0TPB01', 'model': 'ThinkBook 14', 'audience': 'staff', 'space_id': cls.store.id,
             'vpn_ip': '203.0.113.11'},
            {**common, 'serial': 'EX0TPB02', 'model': 'ThinkBook 14', 'audience': 'staff', 'space_id': cls.store.id,
             'last_check_date': False}])
        cls.laptops[3]._ems_retire('stolen', '2026-11-12', 'Denúncia presentada.')
        cls.count = cls.env['ems.equipment.count'].with_user(cls.manager).create({'space_id': cls.room.id})
        for code in ('EX0MAV11', 'EX0TPB01', 'EX0NEW07'):
            cls.count.ems_scan(code)
        cls.action = cls.env['ir.actions.act_window'].create({
            'name': 'Equipament', 'res_model': 'ems.equipment', 'view_mode': 'list,form',
            'domain': [('id', 'in', cls.laptops.ids)]})

    def test_capture_equipment_screenshots(self):
        self._capture(f'/odoo/action-{self.action.id}', '.o_list_renderer', 'admin-equipment-list.png', login=MANAGER,
                      wait_for='.o_list_renderer .o_data_row + .o_data_row')
        self._capture(f'/odoo/action-{self.action.id}/{self.laptops[0].id}', '.o_content', 'admin-equipment-form.png',
                      login=MANAGER, wait_for=".o_form_view .o_field_widget[name='serial']", max_height=520)
        self._capture('/odoo/action-ems.action_equipment_scan', '.modal-content', 'admin-equipment-scan.png',
                      login=MANAGER, wait_for='.modal .o_ems_equipment_scan')
        self._capture(f'/odoo/action-ems.action_equipment_count/{self.count.id}', '.o_form_sheet',
                      'admin-equipment-count.png', login=MANAGER,
                      wait_for=".o_field_widget[name='line_ids'] .o_data_row + .o_data_row")
        self._capture('/odoo/action-ems.action_equipment_vpn_range', '.o_list_renderer', 'admin-equipment-vpn.png',
                      login=MANAGER, wait_for='.o_list_renderer .o_data_row')
