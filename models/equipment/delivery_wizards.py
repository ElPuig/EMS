# -*- coding: utf-8 -*-

import io
import re
import tempfile
import zipfile

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EmsEquipmentDeliveryWizard(models.TransientModel):
    """The serial numbers of a delivery note, typed, pasted from a list or read with a barcode reader
    (which types each one and presses Enter)."""
    _name = 'ems.equipment.delivery_wizard'
    _description = "Add the serial numbers of a delivery note"

    delivery_id = fields.Many2one(comodel_name='ems.equipment.delivery', required=True, ondelete='cascade')
    serials = fields.Text(string="Serial numbers", required=True)
    serial_count = fields.Integer(string="Serial numbers read", compute='_compute_serial_count')
    category_id = fields.Many2one(
        string="Category", comodel_name='ems.equipment.category', required=True, ondelete='cascade',
        default=lambda self: self.env['ems.equipment.category'].search([], limit=1))
    brand = fields.Char(string="Brand")
    model = fields.Char(string="Model")
    currency_id = fields.Many2one(comodel_name='res.currency', default=lambda self: self.env.company.currency_id)
    price_untaxed = fields.Monetary(string="Price of each one, without VAT")
    price_total = fields.Monetary(string="Price of each one, with VAT")

    @api.depends('serials')
    def _compute_serial_count(self):
        for wizard in self:
            wizard.serial_count = len(wizard._ems_serials())

    def _ems_serials(self):
        """Each one once, in the order written."""
        Equipment = self.env['ems.equipment']
        codes = re.split(r'[\s,;]+', self.serials or '')
        return list(dict.fromkeys(Equipment._ems_suggested_serial(code) for code in codes if code))

    def action_confirm(self):
        self.ensure_one()
        present = self.delivery_id.line_ids.mapped('serial')
        self.env['ems.equipment.delivery.line'].create([{
            'delivery_id': self.delivery_id.id, 'serial': serial, 'category_id': self.category_id.id, 'brand': self.brand,
            'model': self.model, 'price_untaxed': self.price_untaxed, 'price_total': self.price_total}
            for serial in self._ems_serials() if serial not in present])
        return {'type': 'ir.actions.act_window_close'}


class EmsEquipmentClaimWizard(models.TransientModel):
    """What the police or the insurance company ask for after a theft: which equipment, and the
    documents that prove the centre had it."""
    _name = 'ems.equipment.claim_wizard'
    _description = "Documents of some equipment, for a claim"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    equipment_count = fields.Integer(string="Chosen", compute='_compute_undocumented')
    undocumented_ids = fields.Many2many(
        string="Without a delivery note", comodel_name='ems.equipment', compute='_compute_undocumented')
    undocumented_count = fields.Integer(string="Without a delivery note (count)", compute='_compute_undocumented')

    @api.depends('equipment_ids')
    def _compute_undocumented(self):
        for wizard in self:
            wizard.undocumented_ids = wizard.equipment_ids.filtered(lambda equipment: not equipment.documented)
            wizard.undocumented_count = len(wizard.undocumented_ids)
            wizard.equipment_count = len(wizard.equipment_ids)

    def action_download(self):
        self.ensure_one()
        if not self.equipment_ids:
            raise UserError(_("Choose the equipment first."))
        return {'type': 'ir.actions.act_url', 'target': 'download', 'url': f'/ems/equipment/claim/{self.id}'}

    def _ems_zip(self):
        """A temporary file with the ZIP: the spreadsheet and each document once, read one by one."""
        self.ensure_one()
        self.equipment_ids.check_access('read')
        deliveries = self.equipment_ids.delivery_line_ids.delivery_id.filtered('has_file')
        archive = tempfile.TemporaryFile()  # pylint: disable=consider-using-with
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as target:
            target.writestr(f"{_('Equipment')}.xlsx", self._ems_spreadsheet())
            used = set()
            for delivery in deliveries:
                attachment = self.env['ir.attachment'].sudo().search([
                    ('res_model', '=', delivery._name), ('res_field', '=', 'file'), ('res_id', '=', delivery.id)], limit=1)
                extension = (delivery.file_name or '').rpartition('.')[2].lower()
                name = re.sub(r'[^\w.\- ]+', '_', f"{delivery.number} {delivery.date}")
                if name in used:
                    name = f"{name} {delivery.id}"
                used.add(name)
                target.writestr(f"{_('Delivery notes')}/{name}.{extension if re.fullmatch('[a-z]{3,4}', extension) else 'pdf'}",
                                attachment.raw or b'')
                attachment.invalidate_recordset()
            serials = {equipment.id: equipment.serial or equipment.code for equipment in self.equipment_ids}
            for photo in self.equipment_ids._ems_label_photo_attachments():
                name = re.sub(r'[^\w.\- ]+', '_', serials[photo.res_id])
                target.writestr(f"{_('Photos of the labels')}/{name}.{'png' if photo.mimetype == 'image/png' else 'jpg'}", photo.raw or b'')
                photo.invalidate_recordset()
            self._ems_zip_reports(target, serials)
        return archive

    def _ems_zip_reports(self, target, serials):
        """The police reports: one is usually the same for several, and it goes only once."""
        # sudo: nobody reads the attachments of a field by themselves; the access was checked before.
        reports = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'ems.equipment'), ('res_field', '=', 'retire_report'), ('res_id', 'in', self.equipment_ids.ids)])
        for position, same in enumerate(reports.grouped('checksum').values(), start=1):
            equipment = self.env['ems.equipment'].browse(same[0].res_id)
            name = re.sub(r'[^\w.\- ]+', '_', equipment.retire_report_name or f"{serials[equipment.id]}.pdf")
            target.writestr(f"{_('Police reports')}/{position} {name}", same[0].raw or b'')
            same.invalidate_recordset()

    def _ems_spreadsheet(self):
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {'in_memory': True})
        bold, day = book.add_format({'bold': True}), book.add_format({'num_format': 'dd/mm/yyyy'})
        reasons = dict(self.env['ems.equipment']._fields['retire_reason']._description_selection(self.env))
        head = [_("Serial number"), _("SACE code"), _("Category"), _("Brand"), _("Model"), _("Received on"), _("Delivery notes"),
                _("Price without VAT"), _("Price with VAT"), _("Last seen"), _("Retired on"), _("Reason for retiring")]
        for title, equipments in ((_("Equipment"), self.equipment_ids), (_("Without a delivery note"), self.undocumented_ids)):
            sheet = book.add_worksheet(title[:31])
            sheet.write_row(0, 0, head, bold)
            sheet.set_column(0, len(head), 18)
            for row, equipment in enumerate(equipments, start=1):
                lines = equipment.delivery_line_ids.sorted(lambda line: line.delivery_id.date)
                priced = lines.filtered(lambda line: line.price_untaxed or line.price_total)[:1]
                values = [equipment.serial or equipment.code, equipment.sace, equipment.category_id.name, equipment.brand,
                          equipment.model, lines[:1].delivery_id.receive_date, ", ".join(lines.delivery_id.mapped('display_name')),
                          priced.price_untaxed, priced.price_total, equipment.last_check_date, equipment.retire_date,
                          reasons.get(equipment.retire_reason)]
                for column, value in enumerate(values):
                    if isinstance(value, str):
                        sheet.write_string(row, column, value)
                    elif hasattr(value, 'year'):
                        sheet.write_datetime(row, column, value, day)
                    elif value:
                        sheet.write_number(row, column, value)
        book.close()
        return buffer.getvalue()
