# -*- coding: utf-8 -*-

import base64
import io
import json
import re
import zipfile

import psycopg2
from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import file_open, mute_logger
from odoo.tools.image import base64_to_image

from .common import create_role_user


def image_to_bytes(size):
    buffer = io.BytesIO()
    Image.new('RGB', size, 'white').save(buffer, 'JPEG')
    return buffer.getvalue()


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
        self.assertEqual(len(fields), 11)
        result = wizard.execute_import(fields, fields, options)
        self.assertFalse(result['messages'])
        laptop = self.Equipment.browse(result['ids'])
        self.assertEqual((laptop.serial, laptop.audience, laptop.category_id),
                         ('AB12CD34', 'student', self.env.ref('ems.equipment_category_laptop')))
        self.assertFalse(laptop.last_check_date)

    # --- identifiers -----------------------------------------------------------------------

    def test_identifiers_are_stored_in_one_form(self):
        laptop = self.Equipment.create({'serial': ' tq0aaaa2 ', 'mac': 'c895ce00004c', 'sace': ''})
        self.assertEqual((laptop.serial, laptop.mac, laptop.sace), ('TQ0AAAA2', 'C8:95:CE:00:00:4C', False))
        laptop.mac = 'c8-95-ce-00-00-4d'
        self.assertEqual(laptop.mac, 'C8:95:CE:00:00:4D')

    @mute_logger('odoo.sql_db')
    def test_duplicates_are_refused_even_against_a_retired_one(self):
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.7'})
        self.laptop._ems_retire('stolen', '2026-01-10')
        for vals in ({'serial': 'tq0aaaa1'}, {'serial': 'TQ0AAAA9', 'audience': 'student', 'vpn_ip': '198.51.100.7'}):
            with self.subTest(vals=vals), self.assertRaises(psycopg2.errors.UniqueViolation), self.cr.savepoint():
                self.Equipment.create(vals)

    def test_label_formats(self):
        """Every code a box or a laptop carries leads to the same serial number."""
        for code in ('TQ0AAAA1', 'tq0aaaa1', 'STQ0AAAA1', '1S83LGS08E00TQ0AAAA1', 'tQ0AAAA1R990B0000000'):
            with self.subTest(code=code):
                self.assertEqual(self.Equipment._ems_find_by_label(code), self.laptop)

    def test_qr_of_a_box(self):
        """It is a text of several lines, that a barcode reader sends one by one."""
        code = 'SN.MO:\nTQ0AAAA1PW90B0B00000\n(1S)MTM.SN:\n1S83LGS08E00TQ0AAAA1'
        self.assertEqual(self.Equipment._ems_find_by_label(code), self.laptop)
        self.assertEqual(self.Equipment._ems_suggested_serial(code), 'TQ0AAAA1')
        self.assertFalse(self.Equipment._ems_suggested_serial('SN.MO:'))

    def test_photo_of_a_label(self):
        """Every code of a box at once: only its serial number and its MAC address count."""
        expected = lambda codes: [code for code in codes if code == 'TQ0AAAA1']
        box = ['0TPHO01', '3790000000017', 'C895CE00004C', 'TQ0PHO01', '1S83LGS08E00TQ0PHO01', 'TQ0PHO01PW90B0B00000', 'STQ0PHO01']
        for codes, labels, others in (
                (box, [('TQ0PHO01', 'C895CE00004C', '83LGS08E00')], []),
                (['STQ0PHO01', 'STQ0PHO02', 'C895CE00004C'], [('TQ0PHO01', False, False), ('TQ0PHO02', False, False)], []),
                (['0TQAAA1', 'TQ0AAAA1', 'C895CE00004C'], [('TQ0AAAA1', 'C895CE00004C', False)], ['0TQAAA1']),
                (['5CG1234XYZ', 'L24X0X00'], [], ['5CG1234XYZ', 'L24X0X00']),
                (['3790000000017', 'C895CE00004C'], [], [])):
            with self.subTest(codes=codes):
                found, left = self.Equipment._ems_photo_labels(codes, expected)
                self.assertEqual([(label['serial'], label['mac'], label['machine']) for label in found], labels)
                self.assertEqual(left, others)

    def test_find_with_a_photo(self):
        wizard = self.env['ems.equipment.scan_wizard'].with_user(self.manager).create({})
        [answer] = wizard.ems_scan_photo(['0TQAAA1', 'TQ0AAAA1', 'C895CE00004C'])
        self.assertEqual((answer['res_id'], answer['photo_for']), (self.laptop.id, self.laptop.id))
        for codes in (['STQ0PHO01', 'STQ0PHO02'], ['STQ0PHO01'], [], ['3790000000017']):
            with self.subTest(codes=codes):
                [answer] = wizard.ems_scan_photo(codes)
                self.assertEqual((answer['type'], 'options' in answer), ('warning', False))
        [answer] = wizard.ems_scan_photo(['5CG1234XYZ', 'L24X0X00'])
        self.assertEqual([(option['method'], option['args']) for option in answer['options']],
                         [('ems_scan', ['5CG1234XYZ']), ('ems_scan', ['L24X0X00'])], "Another brand: whoever reads it chooses")

    def test_photo_is_kept_once(self):
        first, second = (base64.b64encode(image_to_bytes(size)) for size in ((10, 20), (30, 40)))
        self.laptop.ems_store_label_photo(first)
        self.laptop.ems_store_label_photo(second)
        self.assertEqual(base64_to_image(self.laptop.label_photo).size, (10, 20))
        with self.assertRaises(AccessError):
            self.laptop.with_user(create_role_user(self, 'secretary', 'test_photo_secretary')).ems_store_label_photo(first)

    def test_suggested_serial_keeps_a_real_leading_s(self):
        for code, expected in (('SPW0XXXX1', 'PW0XXXX1'), ('S1234567', 'S1234567'), ('1S83LGS08E00PW0XXXX1', 'PW0XXXX1'),
                               ('r900X9XDR990B0000000', 'R900X9XD'), ('', False)):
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
        for vals in ({'mac': 'C8:95'}, {'lan_ip': '192.168.300.1'}, {'audience': 'staff', 'vpn_ip': '198.51.100.16620'},
                     {'audience': False, 'vpn_ip': '198.51.100.166'}):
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
        self.assertEqual((self.laptop.state, self.laptop.retire_reason, self.laptop.retire_date), ('registered', False, False))

    def test_retirement_cannot_be_written_directly(self):
        """Read only on the form means read only by RPC, a forged context included."""
        for context in ({}, {'ems_equipment_flow': True}):
            for vals in ({'state': 'retired'}, {'config_step': False}, {'retire_reason': 'lost'}):
                with self.subTest(context=context, vals=vals), self.assertRaises(UserError):
                    self.laptop.with_context(**context).write(vals)
            with self.subTest(context=context), self.assertRaises(UserError):
                self.Equipment.with_context(**context).create({'serial': 'TQ0AAAA5', 'state': 'retired'})

    def test_secretary_reads_only(self):
        secretary = create_role_user(self, 'secretary', 'test_equipment_secretary')
        self.assertEqual(self.laptop.with_user(secretary).serial, 'TQ0AAAA1')
        with self.assertRaises(AccessError):
            self.laptop.with_user(secretary).action_undo_retire() or self.laptop.with_user(secretary).write({'note': 'x'})
        answer = self.env['ems.equipment.scan_wizard'].with_user(secretary).create({}).ems_scan('TQ0ZZZZ9')
        self.assertEqual(answer['type'], 'warning')

    def test_secretary_is_offered_nothing_to_change(self):
        views = self.Equipment.with_user(create_role_user(self, 'secretary', 'test_equipment_arch'))
        for view, offered in (('view_equipment_list', ['action_claim_documents']), ('view_equipment_configure_list', [])):
            arch = views.get_view(self.env.ref(f'ems.{view}').id, 'list')['arch']
            self.assertEqual(re.findall(r'<button name="(\w+)"', arch), offered, view)

    def test_scan_wizard(self):
        wizard = self.env['ems.equipment.scan_wizard'].with_user(self.manager).create({})
        self.assertEqual(wizard.ems_scan('STQ0AAAA1')['res_id'], self.laptop.id)
        answer = wizard.ems_scan('SPW0ZZZZ9')
        self.assertEqual(answer['type'], 'warning')
        self.assertIn('PW0ZZZZ9 is not registered', answer['message'])

    def test_state_follows_what_is_known(self):
        self.assertEqual((self.laptop.state, self.laptop.config_step), ('registered', 'network'))
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.7', 'lan_ip': '192.0.2.7'})
        self.assertEqual((self.laptop.state, self.laptop.config_step), ('available', False))
        self.laptop.lan_ip = False
        self.assertEqual(self.laptop.state, 'registered')

    def test_police_report(self):
        """One for everything stolen at once, also added later; it goes once in the documents for a claim."""
        other = self.Equipment.create({'serial': 'TQ0AAAA7'})
        both = self.laptop | other
        report = base64.b64encode(b'%PDF-1.4 report')
        with self.assertRaises(UserError):
            both.action_attach_report()
        self.env['ems.equipment.retire_wizard'].with_user(self.manager).create({
            'equipment_ids': [(6, 0, both.ids)], 'reason': 'stolen', 'date': '2026-01-10', 'report': report,
            'report_name': 'report.pdf'}).action_confirm()
        self.assertEqual((self.laptop.retire_report, other.retire_report_name), (report, 'report.pdf'))
        self.assertEqual(self._claim_reports(both), {'Police reports/1 report.pdf': b'%PDF-1.4 report'})
        action = other.action_attach_report()
        self.env[action['res_model']].with_user(self.manager).with_context(**action['context']).create(
            {'report': base64.b64encode(b'second'), 'report_name': 'second.pdf'}).action_confirm()
        self.assertEqual(len(self._claim_reports(both)), 2)
        both.action_undo_retire()
        self.assertFalse(self.laptop.retire_report or other.retire_report_name)
        self.assertFalse(self._claim_reports(both))

    def _claim_reports(self, equipments):
        wizard = self.env['ems.equipment.claim_wizard'].with_user(self.manager).create({'equipment_ids': [(6, 0, equipments.ids)]})
        with wizard._ems_zip() as file, zipfile.ZipFile(file) as archive:
            return {name: archive.read(name) for name in archive.namelist() if name.startswith('Police reports/')}

    # --- giving addresses to many (issue #1089) ------------------------------------------------

    def _addresses(self, equipments, **vals):
        context = equipments.action_give_addresses()['context']
        return self.env['ems.equipment.address_wizard'].with_user(self.manager).with_context(**context).create(vals)

    def test_give_addresses(self):
        """In order, without the ones somebody has, retired laptops included; nothing is saved before confirming."""
        self.env['ems.equipment.vpn_range'].search([]).unlink()
        self.env['ems.equipment.vpn_range'].create([
            {'audience': 'student', 'ip_from': '198.51.100.253', 'ip_to': '198.51.101.4'},
            {'audience': 'staff', 'ip_from': '203.0.113.1', 'ip_to': '203.0.113.50'}])
        self.laptop.write({'audience': 'student', 'vpn_ip': '198.51.100.253', 'lan_ip': '192.0.2.11'})
        self.laptop._ems_retire('stolen', '2026-01-10')
        given, first, second, third, teachers = self.Equipment.create([
            {'serial': 'TQ0DDDD0', 'audience': 'student', 'vpn_ip': '198.51.101.1', 'lan_ip': '192.0.2.50'},
            {'serial': 'TQ0DDDD1'}, {'serial': 'TQ0DDDD2', 'audience': 'student', 'lan_ip': '192.0.2.60'},
            {'serial': 'TQ0DDDD3'}, {'serial': 'TQ0DDDD4', 'audience': 'staff'}])
        chosen = third | first | second | given
        wizard = self._addresses(chosen, first_lan='192.0.2.10')
        self.assertEqual((wizard.audience, wizard.first_vpn, wizard.ready_count), ('student', '198.51.100.254', 3))
        self.assertEqual(wizard.line_ids.mapped(lambda line: (line.equipment_id, line.vpn_ip, line.lan_ip, line.given)), [
            (given, '198.51.101.1', '192.0.2.50', False), (first, '198.51.100.254', '192.0.2.10', True),
            (second, '198.51.101.2', '192.0.2.60', True), (third, '198.51.101.3', '192.0.2.12', True)])
        self.assertFalse(first.vpn_ip)
        notice = wizard.action_confirm()['params']['message']
        self.assertEqual(notice, 'TQ0DDDD1, TQ0DDDD2, TQ0DDDD3: Available')
        self.assertEqual((third.vpn_ip, third.lan_ip, third.audience, third.state), ('198.51.101.3', '192.0.2.12', 'student', 'available'))
        # Only one address left, and one laptop that is for others.
        rest = self.Equipment.create([{'serial': 'TQ0DDDD5'}, {'serial': 'TQ0DDDD6'}])
        wizard = self._addresses(rest | teachers, audience='student', first_vpn='198.51.101.2')
        self.assertEqual(wizard.line_ids.mapped(lambda line: (line.vpn_ip, bool(line.problem))),
                         [(False, True), ('198.51.101.4', False), (False, True)])
        for wrong in ({'first_vpn': '203.0.113.9'}, {'first_lan': '10.0.x'}):
            with self.subTest(wrong=wrong):
                wizard = self._addresses(rest, audience='student', **wrong)
                self.assertTrue(wizard.warning)
                with self.assertRaises(UserError):
                    wizard.action_confirm()

    # --- counts ----------------------------------------------------------------------------

    def _count(self, space):
        return self.env['ems.equipment.count'].with_user(self.manager).create({'space_id': space.id})

    def _kea(self, equipments=None):
        """The wizard and, once downloaded, what its file says."""
        Wizard = self.env['ems.equipment.kea_wizard'].with_user(self.manager)
        return Wizard.create({'equipment_ids': [(6, 0, equipments.ids)]} if equipments is not None else {})

    def test_kea_file(self):
        ready, no_mac = self.Equipment.create([
            {'serial': 'TQ0KKKK1', 'mac': 'C8-95-CE-00-00-4C', 'lan_ip': '192.0.2.31'}, {'serial': 'TQ0KKKK2', 'lan_ip': '192.0.2.32'}])
        wizard = self._kea()
        self.assertIn(ready, wizard.ready_ids)
        self.assertLessEqual(no_mac | self.laptop, wizard.lacking_ids)
        wizard = self._kea(ready | no_mac)
        self.assertEqual((wizard.ready_ids, wizard.lacking_ids, wizard.changed_count), (ready, no_mac, 0))
        action = wizard.action_download()
        self.assertRegex(action['url'], r'/kea-[0-9-]+\.json\?download=true$')
        # The names of Kea's manual, and a MAC in its form.
        self.assertEqual(json.loads(base64.b64decode(wizard.file)), [
            {'hw-address': 'c8:95:ce:00:00:4c', 'ip-address': '192.0.2.31', 'hostname': 'TQ0KKKK1'}])
        self.assertEqual((ready.kea_state, no_mac.kea_state), ('ready', 'missing'))
        self.assertNotIn(ready, self._kea().equipment_ids)
        ready.lan_ip = '192.0.2.33'
        self.assertEqual((ready.kea_state, self._kea(ready).changed_count), ('changed', 1))
        with self.assertRaises(UserError):
            self._kea(no_mac).action_download()
        ready._ems_retire('stolen', '2026-01-10')
        self.assertFalse(ready.kea_state or self._kea(ready).ready_ids)

    def test_kea_already_has_what_was_in_use(self):
        laptop = self.Equipment.create({'serial': 'TQ0KKKK1', 'lan_ip': '192.0.2.31', 'installed_username': 'someone'})
        self.assertEqual(laptop.kea_state, 'ready')
        laptop.mac = 'C8:95:CE:00:00:4C'
        self.assertEqual(laptop.kea_state, 'ready', "it was not known when it was loaded: the reservation is the same")
        laptop.lan_ip = '192.0.2.34'
        self.assertEqual(laptop.kea_state, 'changed')
        with self.assertRaises(UserError):
            laptop.kea_key = False
        laptop.category_id.sudo().network_required = False
        self.assertFalse(laptop.kea_state)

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
