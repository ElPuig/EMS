# -*- coding: utf-8 -*-

import base64
import io
import zipfile

from openpyxl import load_workbook

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import create_role_user

PDF = base64.b64encode(b'%PDF-1.4 test')


class DeliveryCase:
    """One document with three laptops, being checked by whoever manages the equipment."""

    @classmethod
    def _set_up_delivery(cls):
        cls.manager = create_role_user(cls, 'head_of_studies', 'test_delivery_manager')
        cls.secretary = create_role_user(cls, 'secretary', 'test_delivery_secretary')
        cls.store = cls.env['ems.space'].create({'code': 'TDL-A', 'name': 'Test Delivery Store'})
        cls.Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        cls.delivery = cls.env['ems.equipment.delivery'].with_user(cls.manager).create({
            'number': 'TDL-1', 'file': PDF, 'file_name': 'note.pdf', 'space_id': cls.store.id, 'audience': 'student'})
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

    # --- roll call -------------------------------------------------------------------------

    def test_pasted_serials_are_cleaned_and_not_repeated(self):
        self.assertEqual(self.delivery.line_ids.mapped('serial'), ['TDL0AAA1', 'TDL0AAA2', 'TDL0AAA3'])
        self._add(self.delivery, "tdl0aaa3 TDL0AAA4")
        self.assertEqual(self.delivery.listed_count, 4)
        self.assertEqual(self.delivery.state, 'draft')

    def test_what_each_reading_answers(self):
        for code, kind in (('STDL0AAA1', 'success'), ('TDL0AAA1', 'info'), ('C895CEF2754C', 'success'), ('C895CEF2754D', 'warning'),
                           ('0195891234567', 'warning'), ('', 'warning'), ('TDL0BBB9', 'warning')):
            with self.subTest(code=code):
                self.assertEqual(self.delivery.ems_scan(code)['type'], kind)
        self.assertEqual(self._line('TDL0AAA1').mac, 'C8:95:CE:F2:75:4C')
        self.assertEqual(self._line('TDL0BBB9').result, 'unlisted')
        self.assertEqual((self.delivery.received_count, self.delivery.missing_count, self.delivery.unlisted_count), (1, 2, 1))

    def test_a_typing_mistake_of_the_document_is_paired(self):
        self.delivery.ems_scan('TDL0AAX3')
        read = self._line('TDL0AAX3')
        self.assertEqual(read.suggestion_id, self._line('TDL0AAA3'))
        read.action_pair()
        line = self._line('TDL0AAX3')
        self.assertEqual((line.printed_serial, line.listed, line.result), ('TDL0AAA3', True, 'received'))
        self.assertEqual(len(self.delivery.line_ids), 3)

    def test_two_alike_are_not_suggested(self):
        self.delivery.ems_scan('TDL0AAA9')
        self.assertFalse(self._line('TDL0AAA9').suggestion_id)
        with self.assertRaises(UserError):
            self._line('TDL0AAA9').action_pair()

    def test_read_before_being_written_down(self):
        self.delivery.ems_scan('TDL0BBB1')
        self._add(self.delivery, 'TDL0BBB1')
        self.assertEqual(self._line('TDL0BBB1').result, 'received')

    # --- registering -----------------------------------------------------------------------

    def test_registers_what_was_received_and_later_what_was_missing(self):
        self.delivery.ems_scan('TDL0AAA1')
        self.delivery.ems_scan('C895CEF2754C')
        self.delivery.ems_scan('TDL0AAA2')
        self.delivery.action_confirm()
        laptop = self._line('TDL0AAA1').equipment_id
        self.assertEqual((laptop.brand, laptop.mac, laptop.audience, laptop.space_id), ('Test', 'C8:95:CE:F2:75:4C', 'student', self.store))
        self.assertTrue(laptop.documented)
        self.assertFalse(self._line('TDL0AAA3').equipment_id)
        self.assertEqual(self.delivery.state, 'incomplete')
        self.delivery.ems_scan('TDL0AAA3')
        self.assertEqual(self.delivery.to_register_count, 1)
        self.delivery.action_confirm()
        self.assertEqual(self.delivery.state, 'complete')
        self.assertTrue(self._line('TDL0AAA3').equipment_id)

    def test_document_of_what_was_already_registered(self):
        """What the centre had before EMS: its document only has to be uploaded."""
        laptop = self.Equipment.create({'serial': 'TDL0CCC1', 'model': 'Own name'})
        self.assertFalse(laptop.documented)
        delivery = self.env['ems.equipment.delivery'].with_user(self.secretary).create({'number': 'TDL-2', 'doc_type': 'invoice'})
        self._add(delivery, 'TDL0CCC1')
        line = self._line('TDL0CCC1', delivery)
        self.assertEqual((line.equipment_id, line.result), (laptop, 'received'))
        self.assertFalse(laptop.documented, "Without its file it proves nothing")
        delivery.file = PDF
        self.assertTrue(laptop.documented)
        delivery.with_user(self.manager).action_confirm()
        self.assertEqual((laptop.brand, laptop.model), ('Test', 'Own name'))
        self.assertEqual(delivery.state, 'complete')

    def test_a_certificate_does_not_document(self):
        laptop = self.Equipment.create({'serial': 'TDL0AAA1'})
        self.assertTrue(laptop.documented)
        self.delivery.doc_type = 'certificate'
        self.assertFalse(laptop.documented)

    def test_what_is_not_in_the_document_is_not_registered_with_it(self):
        self.delivery.ems_scan('TDL0BBB1')
        self.delivery.action_confirm()
        self.assertFalse(self.Equipment.search([('serial', '=', 'TDL0BBB1')]))
        laptop = self.Equipment.create({'serial': 'TDL0BBB1'})
        self.assertFalse(laptop.documented)

    def test_empty_document_is_not_registered(self):
        delivery = self.env['ems.equipment.delivery'].with_user(self.manager).create({'number': 'TDL-3'})
        with self.assertRaises(UserError):
            delivery.action_confirm()

    # --- what is kept ----------------------------------------------------------------------

    def test_a_registered_document_is_kept(self):
        self.delivery.ems_scan('TDL0AAA1')
        self.delivery.action_confirm()
        with self.assertRaises(UserError):
            self.delivery.unlink()
        with self.assertRaises(UserError):
            self.delivery.file = False
        with self.assertRaises(UserError):
            self._line('TDL0AAA1').unlink()
        self.delivery.file = base64.b64encode(b'%PDF-1.4 better scan')

    def test_the_roll_call_cannot_be_written_by_hand(self):
        line = self._line('TDL0AAA1').with_context(ems_equipment_flow=True)
        laptop = self.Equipment.create({'serial': 'TDL0DDD1'})
        for vals in ({'read_date': '2026-01-01'}, {'equipment_id': laptop.id}, {'serial': 'X'}, {'listed': False}):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                line.write(vals)
        for vals in ({'read_date': '2026-01-01'}, {'listed': False}, {'equipment_id': laptop.id}):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                line.create({'delivery_id': self.delivery.id, 'serial': 'TDL0EEE1', **vals})
        with self.assertRaises(UserError):
            self.delivery.confirm_date = '2026-01-01'

    def test_secretary_uploads_and_reads_but_does_not_register(self):
        delivery = self.delivery.with_user(self.secretary)
        delivery.ems_scan('TDL0AAA1')
        with self.assertRaises(UserError):
            delivery.action_confirm()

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

    def test_claim_has_each_document_once_and_says_what_lacks_one(self):
        self.delivery.ems_scan('TDL0AAA1')
        self.delivery.ems_scan('TDL0AAA2')
        self.delivery.action_confirm()
        laptops = self.Equipment.search([('serial', 'in', ('TDL0AAA1', 'TDL0AAA2'))]) + self.Equipment.create({'serial': 'TDL0GGG1'})
        claim = self.env['ems.equipment.claim_wizard'].with_user(self.secretary).create({'equipment_ids': laptops.ids})
        self.assertEqual(claim.undocumented_ids.mapped('serial'), ['TDL0GGG1'])
        with zipfile.ZipFile(claim._ems_zip()) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), 2)
            self.assertEqual(archive.read(names[1]), b'%PDF-1.4 test')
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
