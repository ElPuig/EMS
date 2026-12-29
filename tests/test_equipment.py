# -*- coding: utf-8 -*-

import psycopg2

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import file_open, mute_logger

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestEquipment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = create_role_user(cls, 'head_of_studies', 'test_equipment_manager')
        cls.Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        cls.room, cls.store = cls.env['ems.space'].create([
            {'code': 'TEQ-A', 'name': 'Test Equipment Room'}, {'code': 'TEQ-B', 'name': 'Test Equipment Store'}])
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.laptop = cls.Equipment.create({'serial': 'TQ0AAAA1', 'model': 'Test 300w', 'space_id': cls.store.id})

    def test_import_template_loads(self):
        """The template offered in the import screen: its columns are fields, whatever the language."""
        with file_open('ems/static/import/equipment.csv', 'rb') as template:
            wizard = self.env['base_import.import'].with_user(self.manager).with_context(lang='ca_ES').create({
                'res_model': 'ems.equipment', 'file': template.read(), 'file_type': 'text/csv'})
        options = {'has_headers': True, 'quoting': '"', 'separator': ',', 'encoding': 'utf-8'}
        fields = [path and path[0] for _index, path in sorted(wizard.parse_preview(options)['matches'].items())]
        self.assertEqual(len(fields), 10)
        result = wizard.execute_import(fields, fields, options)
        self.assertFalse(result['messages'])
        laptop = self.Equipment.browse(result['ids'])
        self.assertEqual((laptop.serial, laptop.audience, laptop.category_id),
                         ('AB12CD34', 'student', self.env.ref('ems.equipment_category_laptop')))
        self.assertFalse(laptop.last_check_date)

    # --- identifiers -----------------------------------------------------------------------

    def test_identifiers_are_stored_in_one_form(self):
        laptop = self.Equipment.create({'serial': ' tq0aaaa2 ', 'mac': 'c895cef2754c', 'sace': ''})
        self.assertEqual((laptop.serial, laptop.mac, laptop.sace), ('TQ0AAAA2', 'C8:95:CE:F2:75:4C', False))
        laptop.mac = 'c8-95-ce-f2-75-4d'
        self.assertEqual(laptop.mac, 'C8:95:CE:F2:75:4D')

    @mute_logger('odoo.sql_db')
    def test_duplicates_are_refused_even_against_a_retired_one(self):
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.7'})
        self.laptop._ems_retire('stolen', '2026-01-10')
        for vals in ({'serial': 'tq0aaaa1'}, {'serial': 'TQ0AAAA9', 'audience': 'student', 'vpn_ip': '198.51.100.7'}):
            with self.subTest(vals=vals), self.assertRaises(psycopg2.errors.UniqueViolation), self.cr.savepoint():
                self.Equipment.create(vals)

    def test_label_formats(self):
        """Every code a box or a laptop carries leads to the same serial number."""
        for code in ('TQ0AAAA1', 'tq0aaaa1', 'STQ0AAAA1', '1S83LGS08E00TQ0AAAA1', 'tQ0AAAA1R990B1302001'):
            with self.subTest(code=code):
                self.assertEqual(self.Equipment._ems_find_by_label(code), self.laptop)

    def test_suggested_serial_keeps_a_real_leading_s(self):
        for code, expected in (('SPW0MAVQ1', 'PW0MAVQ1'), ('S1234567', 'S1234567'), ('1S83LGS08E00PW0MAVQ1', 'PW0MAVQ1'),
                               ('r911R9VDR990B1302001', 'R911R9VD'), ('', False)):
            with self.subTest(code=code):
                self.assertEqual(self.Equipment._ems_suggested_serial(code), expected)

    def test_registered_serial_starting_with_s_wins(self):
        laptop = self.Equipment.create({'serial': 'STQ0AAAA3'})
        self.Equipment.create({'serial': 'TQ0AAAA3'})
        self.assertEqual(self.Equipment._ems_find_by_label('STQ0AAAA3'), laptop)

    def test_what_has_no_serial_needs_a_code(self):
        keys = self.env['ems.equipment.category'].create({'name': 'Test keys', 'serial_required': False})
        with self.assertRaises(ValidationError):
            self.Equipment.create({'category_id': keys.id})
        key = self.Equipment.create({'category_id': keys.id, 'code': 'key-012'})
        self.assertEqual(self.Equipment._ems_find_by_label('KEY-012'), key)
        with self.assertRaises(ValidationError):
            self.Equipment.create({'model': 'Laptop without serial'})

    # --- addresses -------------------------------------------------------------------------

    def test_wrong_addresses_are_refused(self):
        for vals in ({'mac': 'C8:95'}, {'lan_ip': '192.168.300.1'}, {'audience': 'staff', 'vpn_ip': '10.0.4.16620'},
                     {'audience': False, 'vpn_ip': '10.0.4.166'}):
            with self.subTest(vals=vals), self.assertRaises(ValidationError):
                self.laptop.write(vals)

    def test_vpn_must_be_in_the_ranges_of_the_audience(self):
        self.env['ems.equipment.vpn_range'].create([
            {'audience': 'student', 'ip_from': '198.51.100.1', 'ip_to': '198.51.100.50'},
            {'audience': 'student', 'ip_from': '198.51.100.200', 'ip_to': '198.51.100.210'},
            {'audience': 'staff', 'ip_from': '203.0.113.1', 'ip_to': '203.0.113.50'}])
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.205'})
        with self.assertRaises(ValidationError):
            self.laptop.vpn_ip = '198.51.100.100'
        # Another audience needs another address.
        with self.assertRaises(ValidationError):
            self.laptop.audience = 'staff'
        self.laptop.write({'audience': 'staff', 'vpn_ip': '203.0.113.9'})

    def test_vpn_ranges(self):
        Range = self.env['ems.equipment.vpn_range']
        Range.create({'audience': 'student', 'ip_from': '198.51.100.1', 'ip_to': '198.51.100.50'})
        for audience, first, last in (('staff', '198.51.100.50', '198.51.100.60'), ('student', '198.51.100.90', '198.51.100.80'),
                                      ('student', 'x', '198.51.100.80')):
            with self.subTest(first=first), self.assertRaises(ValidationError):
                Range.create({'audience': audience, 'ip_from': first, 'ip_to': last})

    # --- retiring --------------------------------------------------------------------------

    def test_retire_and_undo(self):
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.7'})
        wizard = self.env['ems.equipment.retire_wizard'].with_user(self.manager).create({
            'equipment_ids': [(6, 0, self.laptop.ids)], 'reason': 'stolen', 'date': '2026-01-10', 'note': 'Report 1'})
        with self.assertRaises(UserError):
            self.laptop.action_release_addresses()
        wizard.action_confirm()
        self.assertEqual((self.laptop.state, self.laptop.retire_reason, self.laptop.space_id.id), ('retired', 'stolen', False))
        self.assertEqual(self.laptop.vpn_ip, '198.51.100.7')
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.laptop.action_release_addresses()
        self.assertFalse(self.laptop.vpn_ip)
        self.laptop.action_undo_retire()
        self.assertEqual((self.laptop.state, self.laptop.retire_reason, self.laptop.retire_date), ('in_centre', False, False))

    def test_retirement_cannot_be_written_directly(self):
        """Read only on the form means read only by RPC, a forged context included."""
        for context in ({}, {'ems_equipment_flow': True}):
            with self.subTest(context=context), self.assertRaises(UserError):
                self.laptop.with_context(**context).write({'state': 'retired'})
            with self.subTest(context=context), self.assertRaises(UserError):
                self.Equipment.with_context(**context).create({'serial': 'TQ0AAAA5', 'state': 'retired'})

    def test_secretary_reads_only(self):
        secretary = create_role_user(self, 'secretary', 'test_equipment_secretary')
        self.assertEqual(self.laptop.with_user(secretary).serial, 'TQ0AAAA1')
        with self.assertRaises(AccessError):
            self.laptop.with_user(secretary).action_undo_retire() or self.laptop.with_user(secretary).write({'note': 'x'})
        answer = self.env['ems.equipment.scan_wizard'].with_user(secretary).create({}).ems_scan('TQ0ZZZZ9')
        self.assertEqual(answer['type'], 'warning')

    def test_scan_wizard(self):
        wizard = self.env['ems.equipment.scan_wizard'].with_user(self.manager).create({})
        self.assertEqual(wizard.ems_scan('STQ0AAAA1')['res_id'], self.laptop.id)
        context = wizard.ems_scan('SPW0ZZZZ9')['context']
        self.assertEqual(context['default_serial'], 'PW0ZZZZ9')
        self.assertTrue(context['default_last_check_date'])

    # --- counts ----------------------------------------------------------------------------

    def _count(self, space):
        return self.env['ems.equipment.count'].with_user(self.manager).create({'space_id': space.id})

    def test_count(self):
        here, elsewhere, missing, retired = self.Equipment.create([
            {'serial': 'TQ0BBBB1', 'space_id': self.room.id}, {'serial': 'TQ0BBBB2', 'space_id': self.store.id},
            {'serial': 'TQ0BBBB3', 'space_id': self.room.id}, {'serial': 'TQ0BBBB4'}])
        retired._ems_retire('lost', '2026-01-10')
        count = self._count(self.room)
        self.assertEqual(count.pending_ids, here + missing)
        kinds = [count.ems_scan(code)['type'] for code in ('STQ0BBBB1', 'TQ0BBBB2', 'TQ0BBBB4', 'SPW0XXXX5', 'TQ0BBBB1')]
        self.assertEqual(kinds, ['success', 'warning', 'danger', 'warning', 'info'])
        self.assertEqual(count.pending_ids, missing)
        self.assertEqual(sorted(count.line_ids.mapped('result')), ['found', 'moved', 'retired', 'unknown'])
        # Registering the unknown one from its line turns it into one that is here.
        unknown = count.line_ids.filtered(lambda line: line.result == 'unknown')
        new = self.Equipment.with_context(**unknown.action_register()['context']).create({})
        self.assertEqual((unknown.result, unknown.equipment_id, new.serial), ('found', new, 'PW0XXXX5'))
        count.action_finish()
        self.assertEqual((elsewhere.space_id, elsewhere.last_check_date), (self.room, count.date))
        self.assertEqual(count.line_ids.filtered(lambda line: line.result == 'missing').equipment_id, missing)
        self.assertFalse(missing.last_check_date)
        self.assertEqual((count.read_count, count.missing_count, count.issue_count), (4, 1, 2))
        for change in (lambda: count.ems_scan('TQ0BBBB3'), count.action_finish, count.line_ids.unlink,
                       lambda: count.write({'space_id': self.store.id})):
            with self.assertRaises(UserError):
                change()

    def test_count_state_cannot_be_written(self):
        count = self._count(self.room)
        with self.assertRaises(UserError):
            count.write({'state': 'done'})
