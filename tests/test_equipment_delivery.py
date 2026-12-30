# -*- coding: utf-8 -*-

import base64
import io
import zipfile

from openpyxl import load_workbook
from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from .common import create_role_user
from .test_equipment import image_to_bytes

PDF = base64.b64encode(b'%PDF-1.4 test')


class DeliveryCase:
    """One delivery note with three laptops, that whoever manages the equipment registers."""

    @classmethod
    def _set_up_delivery(cls):
        cls.manager = create_role_user(cls, 'head_of_studies', 'test_delivery_manager')
        cls.secretary = create_role_user(cls, 'secretary', 'test_delivery_secretary')
        cls.store = cls.env['ems.space'].create({'code': 'TDL-A', 'name': 'Test Delivery Store'})
        cls.Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        cls.delivery = cls.env['ems.equipment.delivery'].with_user(cls.manager).create({
            'number': 'TDL-1', 'file': PDF, 'file_name': 'note.pdf', 'space_id': cls.store.id})
        cls.lines = cls.env['ems.equipment.delivery.line'].with_user(cls.manager)
        cls._add(cls.delivery, "TDL0AAA1\n1S83LGS08E00TDL0AAA2, TDL0AAA3 TDL0AAA1")

    @classmethod
    def _add(cls, delivery, serials, **vals):
        cls.env['ems.equipment.delivery_wizard'].with_user(delivery.env.user).create(
            {'delivery_id': delivery.id, 'serials': serials, 'brand': 'Test', 'model': '300w', **vals}).action_confirm()

    def _line(self, serial, delivery=None):
        return (delivery or self.delivery).line_ids.filtered(lambda line: line.serial == serial)


@tagged('post_install', '-at_install')
class TestEquipmentDelivery(DeliveryCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_up_delivery()

    def _laptop(self, serial):
        return self.Equipment.search([('serial', '=', serial)])

    # --- the delivery note -----------------------------------------------------------------

    def test_pasted_serials_are_cleaned_and_not_repeated(self):
        self.assertEqual(self.delivery.line_ids.mapped('serial'), ['TDL0AAA1', 'TDL0AAA2', 'TDL0AAA3'])
        self._add(self.delivery, "tdl0aaa3 TDL0AAA4")
        self.assertEqual((self.delivery.line_count, self.delivery.pending_count, self.delivery.state), (4, 4, 'pending'))

    def test_suppliers_offered(self):
        """The companies, not the people who work in them."""
        company = self.env['res.partner'].create({'name': 'Tdl Supplier', 'contact_type': 'provider', 'is_company': True})
        self.env['res.partner'].create({'name': 'Tdl Person', 'contact_type': 'provider', 'parent_id': company.id})
        field = self.delivery.fields_get(['supplier_id'])['supplier_id']
        domain = safe_eval(field['domain']) if isinstance(field['domain'], str) else field['domain']
        self.assertEqual(self.env['res.partner'].search(domain + [('name', 'like', 'Tdl')]), company)

    def test_delivery_note_of_what_was_already_registered(self):
        """What the centre had before EMS: its delivery note only has to be uploaded."""
        laptop = self.Equipment.create({'serial': 'TDL0CCC1', 'model': 'Own name'})
        self.assertFalse(laptop.documented)
        delivery = self.env['ems.equipment.delivery'].with_user(self.secretary).create({'number': 'TDL-2'})
        self._add(delivery, 'TDL0CCC1')
        line = self._line('TDL0CCC1', delivery)
        self.assertEqual((line.equipment_id, delivery.state), (laptop, 'done'))
        self.assertEqual((laptop.brand, laptop.model), ('Test', 'Own name'))
        self.assertFalse(laptop.documented, "Without its file it proves nothing")
        delivery.file = PDF
        self.assertTrue(laptop.documented)

    # --- registering -----------------------------------------------------------------------

    def test_reading_a_label_registers_it(self):
        answer = self.lines.ems_scan('STDL0AAA1')
        laptop = self._laptop('TDL0AAA1')
        self.assertEqual((answer['type'], answer['photo_for']), ('success', laptop.id))
        self.assertEqual((laptop.brand, laptop.model, laptop.space_id, laptop.state), ('Test', '300w', self.store, 'registered'))
        self.assertTrue(laptop.documented and laptop.last_check_date)
        line = self._line('TDL0AAA1')
        self.assertEqual((line.equipment_id, line.read_uid, line.state), (laptop, self.manager, 'registered'))
        self.assertEqual((self.delivery.state, self.delivery.pending_count), ('partial', 2))
        self.assertEqual(self.lines.ems_scan('C895CE00004C')['type'], 'success', "its MAC address, read apart")
        self.assertEqual(laptop.mac, 'C8:95:CE:00:00:4C')
        for code, kind in (('TDL0AAA1', 'info'), ('C895CE00004D', 'warning'), ('0195891234567', 'warning'), ('', 'warning')):
            with self.subTest(code=code):
                self.assertEqual(self.lines.ems_scan(code)['type'], kind)
        self._line('TDL0AAA2').action_register()
        self.lines.ems_scan('TDL0AAA3')
        self.assertEqual(self.delivery.state, 'done')

    def test_photo_of_the_boxes(self):
        answers = self.lines.ems_scan_photo(['STDL0AAA1', 'STDL0AAA2', 'C895CE00004C'])
        self.assertEqual([answer['type'] for answer in answers], ['success', 'success'])
        self.assertFalse(self._laptop('TDL0AAA1').mac or self._laptop('TDL0AAA2').mac, "Which of the two it belongs to is not known")
        # Without Lenovo's codes, the one a delivery note lists; the other code is said, not dropped.
        found, rest = self.lines.ems_scan_photo(['TDL0AAA3', 'L24X0X00', 'C895CE00004D'])
        self.assertEqual((found['type'], self._laptop('TDL0AAA3').mac), ('success', 'C8:95:CE:00:00:4D'))
        self.assertEqual([option['args'] for option in rest['options']], [['L24X0X00']])

    def test_every_box_can_be_registered(self):
        """In no delivery note: it is registered all the same, with what its label says."""
        [answer] = self.lines.ems_scan_photo(['1S83LGS08E00TDL0ZZZ9', 'STDL0ZZZ9', 'C895CE00004C'])
        self.assertEqual(answer['type'], 'warning')
        self.assertFalse(self._laptop('TDL0ZZZ9'), "Whoever has it in their hands decides")
        [option] = answer['options']
        self.assertEqual(getattr(self.lines, option['method'])(*option['args'])['type'], 'success')
        laptop = self._laptop('TDL0ZZZ9')
        self.assertEqual((laptop.brand, laptop.model, laptop.mac, laptop.documented), ('Lenovo', '83LGS08E00', 'C8:95:CE:00:00:4C', False))
        # Its delivery note comes later.
        self._add(self.delivery, 'TDL0ZZZ9')
        self.assertEqual((self._line('TDL0ZZZ9').equipment_id, laptop.documented), (laptop, True))

    def test_a_typing_mistake_of_the_delivery_note(self):
        answer = self.lines.ems_scan('TDL0AAX3')
        pair, new = answer['options']
        self.assertEqual((pair['method'], pair['args'][0], new['method']), ('ems_scan_pair', self._line('TDL0AAA3').id, 'ems_scan_new'))
        self.lines.ems_scan_pair(*pair['args'])
        line = self._line('TDL0AAX3')
        self.assertEqual((line.printed_serial, line.equipment_id), ('TDL0AAA3', self._laptop('TDL0AAX3')))
        self.assertEqual(len(self.delivery.line_ids), 3)
        for line_id, serial in ((line.id, 'TDL0AAX4'), (self._line('TDL0AAA1').id, 'TDL0BBB1')):
            with self.subTest(serial=serial), self.assertRaises(UserError):
                self.lines.ems_scan_pair(line_id, serial)

    def test_all_the_alike_ones_are_offered(self):
        options = self.lines.ems_scan('TDL0AAA9')['options']
        self.assertEqual([option['args'][0] for option in options[:-1]], self.delivery.line_ids.ids)

    def test_deleted_goes_back_to_be_registered(self):
        self.lines.ems_scan('TDL0AAA1')
        admin = create_role_user(self, 'tac_admin', 'test_delivery_admin')
        self._laptop('TDL0AAA1').with_user(admin).unlink()
        line = self._line('TDL0AAA1')
        self.assertEqual((line.state, line.read_date, self.delivery.state), ('received', False, 'pending'))

    def test_only_who_manages_the_equipment_registers(self):
        """The secretariat uploads the delivery notes; registering is refused by the server too."""
        delivery = self.env['ems.equipment.delivery'].with_user(self.secretary).create({'number': 'TDL-3', 'file': PDF})
        self._add(delivery, 'TDL0EEE1')
        lines = self.lines.with_user(self.secretary)
        line = self._line('TDL0EEE1', delivery)
        for attempt in (line.action_register, lambda: lines.ems_scan('TDL0EEE1'), lambda: lines.ems_scan_photo(['STDL0EEE1']),
                        lambda: lines.ems_scan_new('TDL0EEE1'), lambda: lines.ems_scan_pair(line.id, 'TDL0EEE2')):
            with self.assertRaisesRegex(UserError, 'manages'):
                attempt()
        with self.assertRaises(AccessError):
            self.Equipment.with_user(self.secretary).create({'serial': 'TDL0EEE1'})
        self.assertFalse(self._laptop('TDL0EEE1'))

    # --- what is kept ----------------------------------------------------------------------

    def test_a_registered_delivery_note_is_kept(self):
        self.lines.ems_scan('TDL0AAA1')
        for change in (self.delivery.unlink, lambda: self.delivery.write({'file': False}), self._line('TDL0AAA1').unlink):
            with self.assertRaises(UserError):
                change()
        self.delivery.file = base64.b64encode(b'%PDF-1.4 better scan')
        self._line('TDL0AAA2').unlink()

    def test_registering_cannot_be_written_by_hand(self):
        line = self._line('TDL0AAA1').with_context(ems_equipment_flow=True)
        laptop = self.Equipment.create({'serial': 'TDL0DDD1'})
        for vals in ({'read_date': '2026-01-01'}, {'equipment_id': laptop.id}, {'serial': 'X'}):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                line.write(vals)
        for vals in ({'read_date': '2026-01-01'}, {'equipment_id': laptop.id}, {'printed_serial': 'X'}):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                line.create({'delivery_id': self.delivery.id, 'serial': 'TDL0EEE1', **vals})

    # --- replacement and claim -------------------------------------------------------------

    def test_replaced_after_a_breakdown(self):
        old, new = self.Equipment.create([{'serial': 'TDL0FFF1'}, {'serial': 'TDL0FFF2'}])
        self.env['ems.equipment.retire_wizard'].with_user(self.manager).create({
            'equipment_ids': old.ids, 'reason': 'replaced', 'date': '2026-01-10', 'replacement_id': new.id}).action_confirm()
        self.assertEqual((old.state, old.replacement_id), ('retired', new))
        old.action_undo_retire()
        self.assertFalse(old.replacement_id)
        with self.assertRaises(ValidationError):
            old.replacement_id = new

    def test_claim_has_each_delivery_note_once_and_says_what_lacks_one(self):
        self.lines.ems_scan('TDL0AAA1')
        self.lines.ems_scan('TDL0AAA2')
        self._laptop('TDL0AAA1').ems_store_label_photo(base64.b64encode(image_to_bytes((10, 20))))
        laptops = self.Equipment.search([('serial', 'in', ('TDL0AAA1', 'TDL0AAA2'))]) + self.Equipment.create({'serial': 'TDL0GGG1'})
        claim = self.env['ems.equipment.claim_wizard'].with_user(self.secretary).create({'equipment_ids': laptops.ids})
        self.assertEqual(claim.undocumented_ids.mapped('serial'), ['TDL0GGG1'])
        with zipfile.ZipFile(claim._ems_zip()) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), 3, "The spreadsheet, the delivery note and the photo of a label")
            self.assertEqual(archive.read(names[1]), b'%PDF-1.4 test')
            self.assertEqual(Image.open(io.BytesIO(archive.read(names[2]))).size, (10, 20))
            book = load_workbook(io.BytesIO(archive.read(names[0])))
        everything, lacking = book.worksheets
        self.assertEqual({row[0].value for row in everything.iter_rows(min_row=2)}, {'TDL0AAA1', 'TDL0AAA2', 'TDL0GGG1'})
        self.assertEqual([row[0].value for row in lacking.iter_rows(min_row=2)], ['TDL0GGG1'])

    def test_claim_only_for_who_reads_equipment(self):
        teacher = create_role_user(self, 'teacher', 'test_delivery_teacher')
        with self.assertRaises(AccessError):
            self.env['ems.equipment.claim_wizard'].with_user(teacher).create({'equipment_ids': []})


@tagged('post_install', '-at_install')
class TestEquipmentClaimDownload(DeliveryCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_up_delivery()

    def test_only_who_prepared_it_downloads_it(self):
        laptop = self.Equipment.create({'serial': 'TDL0AAA1'})
        claim = self.env['ems.equipment.claim_wizard'].with_user(self.manager).create({'equipment_ids': laptop.ids})
        url = claim.action_download()['url']
        self.authenticate(self.manager.login, self.manager.login)
        answer = self.url_open(url)
        self.assertEqual(answer.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
            self.assertEqual(len(archive.namelist()), 2)
        self.authenticate(self.secretary.login, self.secretary.login)
        self.assertEqual(self.url_open(url).status_code, 404)
