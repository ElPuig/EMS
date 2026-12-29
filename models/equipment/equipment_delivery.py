# -*- coding: utf-8 -*-

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..shared.server_flag import SERVER_FLAG, server_flag
from .vpn_range import AUDIENCES

# What a box also carries next to the serial number.
MAC_CODE = re.compile(r'^[0-9A-F]{12}$')
PRODUCT_CODE = re.compile(r'^\d{13}$')
# Set by reading labels and by registering what was received, never by hand.
LINE_FLOW_FIELDS = frozenset({'delivery_id', 'serial', 'printed_serial', 'listed', 'read_date', 'read_uid', 'equipment_id'})


class EmsEquipmentDelivery(models.Model):
    """The document some equipment arrived with, and the roll call of what is really in the boxes.
    The insurance company only accepts equipment whose serial number is in one of these, so once
    registered it is never deleted. See docs/en/developers/equipment/equipment_delivery.md."""
    _name = 'ems.equipment.delivery'
    _description = "Delivery document of equipment"
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _rec_names_search = ['number', 'order_ref', 'supplier_id.name']

    doc_type = fields.Selection(
        selection=[('delivery_note', "Delivery note"), ('invoice', "Invoice"), ('certificate', "Handover certificate")],
        string="Document", required=True, default='delivery_note', tracking=True)
    number = fields.Char(string="Number", required=True, tracking=True)
    date = fields.Date(string="Date", required=True, tracking=True, default=lambda self: self._ems_today())
    origin = fields.Selection(
        selection=[('generalitat', "Generalitat"), ('purchase', "Bought by the centre")], string="Comes from",
        required=True, default='generalitat', tracking=True)
    supplier_id = fields.Many2one(
        string="Supplier", comodel_name='res.partner', index=True, ondelete='restrict', tracking=True,
        domain="[('contact_type', '=', 'provider')]")
    order_ref = fields.Char(string="Order number")
    file = fields.Binary(string="File", attachment=True, copy=False)
    file_name = fields.Char(string="File name", copy=False)
    has_file = fields.Boolean(string="Has its file", compute='_compute_has_file', store=True)
    receive_date = fields.Date(string="Received on", default=lambda self: self._ems_today(), tracking=True)
    receive_uid = fields.Many2one(
        string="Received by", comodel_name='res.users', default=lambda self: self.env.user, ondelete='restrict', tracking=True)
    audience = fields.Selection(selection=AUDIENCES, string="For")
    space_id = fields.Many2one(string="Place where it is kept", comodel_name='ems.space', ondelete='restrict')
    note = fields.Text(string="Notes")
    line_ids = fields.One2many(string="Equipment", comodel_name='ems.equipment.delivery.line', inverse_name='delivery_id')
    confirm_date = fields.Date(string="Registered on", readonly=True, copy=False)
    state = fields.Selection(
        selection=[('draft', "Being checked"), ('incomplete', "Incomplete"), ('complete', "Complete")], string="State",
        compute='_compute_state', store=True, tracking=True, compute_sudo=True)
    listed_count = fields.Integer(string="In the document", compute='_compute_counts')
    received_count = fields.Integer(string="Received", compute='_compute_counts')
    missing_count = fields.Integer(string="Missing", compute='_compute_counts')
    unlisted_count = fields.Integer(string="Not in the document", compute='_compute_counts')
    to_register_count = fields.Integer(string="To register", compute='_compute_counts')

    @api.model
    def _ems_today(self):
        return self.env['ems.datetime_utils'].get_local_today()

    @api.depends('doc_type', 'number')
    def _compute_display_name(self):
        types = dict(self._fields['doc_type']._description_selection(self.env))
        for delivery in self:
            delivery.display_name = f"{types.get(delivery.doc_type, '')} {delivery.number or ''}".strip()

    @api.depends('file')
    def _compute_has_file(self):
        for delivery in self:
            delivery.has_file = bool(delivery.file)

    @api.depends('confirm_date', 'line_ids.result')
    def _compute_state(self):
        for delivery in self:
            if not delivery.confirm_date:
                delivery.state = 'draft'
            else:
                delivery.state = 'incomplete' if 'missing' in delivery.line_ids.mapped('result') else 'complete'

    @api.depends('line_ids.result', 'line_ids.equipment_id')
    def _compute_counts(self):
        for delivery in self:
            results = delivery.line_ids.mapped('result')
            delivery.received_count = results.count('received')
            delivery.missing_count = results.count('missing')
            delivery.unlisted_count = results.count('unlisted')
            delivery.listed_count = delivery.received_count + delivery.missing_count
            delivery.to_register_count = len(delivery._ems_to_register())

    def write(self, vals):
        if not self.env.su and not self._ems_in_flow() and 'confirm_date' in vals:
            raise UserError(_("A delivery document is registered with its own action."))
        if 'file' in vals and not vals['file'] and self.filtered('confirm_date'):
            raise UserError(_("The file is the proof of the delivery: it can be replaced, but not removed."))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(vals.get('confirm_date') for vals in vals_list):
            raise UserError(_("A delivery document is registered with its own action."))
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_registered(self):
        if self.filtered('confirm_date'):
            raise UserError(_("A registered delivery document is kept: it is the proof of the delivery."))

    def _ems_in_flow(self):
        return self.env.su or server_flag(self.env, 'ems_equipment_flow')

    # --- the roll call -------------------------------------------------------------------------

    def ems_scan(self, code):
        """A label read from a box or from the equipment itself: see
        static/src/js/backend/equipment_scan.js."""
        self.ensure_one()
        self.check_access('write')
        Equipment = self.env['ems.equipment']
        candidates = Equipment._ems_label_candidates(code)
        if not candidates:
            return {'type': 'warning', 'message': _("Nothing was read.")}
        by_serial = {line.serial: line for line in self.line_ids._ems_flow()}
        line = next((by_serial[candidate] for candidate in candidates if candidate in by_serial), None)
        if line and line.read_date:
            return {'type': 'info', 'message': _("%(serial)s had already been read.", serial=line.serial)}
        read = {'read_date': fields.Datetime.now(), 'read_uid': self.env.uid}
        if line:
            line.write(read)
            return {'type': 'success', 'message': _("%(serial)s: received.", serial=line.serial)}
        mac = re.sub(r'[:.\-]', '', candidates[0])
        if MAC_CODE.match(mac):
            return self._ems_scan_mac(mac)
        if PRODUCT_CODE.match(candidates[0]):
            return {'type': 'warning', 'message': _("That is the product's code. Read the one of the serial number.")}
        serial = Equipment._ems_suggested_serial(code)
        line = self.line_ids._ems_flow().create({'delivery_id': self.id, 'serial': serial, 'listed': False, **read})
        if line.suggestion_id:
            return {'type': 'warning', 'message': _(
                "%(serial)s is not in the document, but %(other)s is: if it is a typing mistake, say so on its line.",
                serial=serial, other=line.suggestion_id.serial)}
        return {'type': 'warning', 'message': _("%(serial)s is not in the document.", serial=serial)}

    def _ems_scan_mac(self, mac):
        """A box has the serial number and, in another code, the address of its WiFi card, which is
        not on the laptop itself: it belongs to the serial number read just before."""
        last = self.line_ids._ems_flow().filtered('read_date').sorted(lambda line: (line.read_date, line.id))[-1:]
        if not last or last.mac:
            return {'type': 'warning', 'message': _("That is a MAC address: read first the serial number of its box.")}
        last.mac = mac
        return {'type': 'success', 'message': _("MAC address of %(serial)s: %(mac)s.", serial=last.serial, mac=last.mac)}

    def action_add_serials(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Add the serial numbers"), 'res_model': 'ems.equipment.delivery_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {'default_delivery_id': self.id},
        }

    def _ems_to_register(self):
        return self.line_ids.filtered(lambda line: line.result == 'received' and not line.equipment_id)

    def action_confirm(self):
        """Registers what was received and is not in the inventory yet. The document is then complete,
        or incomplete while something is missing: the roll can be called again later."""
        Equipment = self.env['ems.equipment']
        for delivery in self:
            if not delivery.listed_count:
                raise UserError(_("Add the serial numbers of the document first."))
            lines = delivery._ems_to_register()
            if lines and not Equipment.has_access('create'):
                raise UserError(_("Registering equipment is up to whoever manages it."))
            # Creating it links it to its line: see EmsEquipment._ems_link_delivery_lines().
            Equipment.create([{
                'serial': line.serial, 'category_id': line.category_id.id, 'brand': line.brand, 'model': line.model,
                'sace': line.sace, 'mac': line.mac, 'audience': delivery.audience, 'space_id': delivery.space_id.id,
                'last_check_date': delivery._ems_today()} for line in lines])
            if Equipment.has_access('write'):
                delivery.line_ids._ems_complete_equipment()
            if not delivery.confirm_date:
                delivery.with_context(ems_equipment_flow=SERVER_FLAG).confirm_date = delivery._ems_today()


class EmsEquipmentDeliveryLine(models.Model):
    """A serial number of a delivery document, or one read from a box that the document does not list."""
    _name = 'ems.equipment.delivery.line'
    _description = "Equipment of a delivery document"
    _order = 'listed desc, id'
    _rec_name = 'serial'
    _sql_constraints = [('unique_serial', 'unique(delivery_id, serial)', "This serial number is already in the document.")]

    delivery_id = fields.Many2one(
        string="Delivery document", comodel_name='ems.equipment.delivery', required=True, index=True, ondelete='cascade')
    serial = fields.Char(string="Serial number", required=True, index=True)
    printed_serial = fields.Char(
        string="As written in the document", readonly=True, help="When the document has it with a mistake.")
    listed = fields.Boolean(string="In the document", default=True, readonly=True)
    category_id = fields.Many2one(
        string="Category", comodel_name='ems.equipment.category', required=True, ondelete='restrict',
        default=lambda self: self.env['ems.equipment.category'].search([], limit=1))
    brand = fields.Char(string="Brand")
    model = fields.Char(string="Model")
    sace = fields.Char(string="SACE code")
    mac = fields.Char(string="WiFi MAC address")
    currency_id = fields.Many2one(comodel_name='res.currency', default=lambda self: self.env.company.currency_id)
    price_untaxed = fields.Monetary(string="Price without VAT")
    price_total = fields.Monetary(string="Price with VAT")
    read_date = fields.Datetime(string="Label read on", readonly=True)
    read_uid = fields.Many2one(string="Read by", comodel_name='res.users', readonly=True, ondelete='restrict')
    equipment_id = fields.Many2one(
        string="Registered as", comodel_name='ems.equipment', readonly=True, index=True, ondelete='restrict')
    result = fields.Selection(
        selection=[('received', "Received"), ('missing', "Missing"), ('unlisted', "Not in the document")], string="Result",
        compute='_compute_result', store=True)
    suggestion_id = fields.Many2one(
        string="Is it this one?", comodel_name='ems.equipment.delivery.line', compute='_compute_suggestion_id',
        help="A missing serial number of the document that only differs in one character: probably a typing mistake.")

    @api.depends('listed', 'read_date', 'equipment_id')
    def _compute_result(self):
        for line in self:
            if not line.listed:
                line.result = 'unlisted'
            else:
                line.result = 'received' if line.read_date or line.equipment_id else 'missing'

    @api.depends('result', 'serial', 'delivery_id.line_ids.result', 'delivery_id.line_ids.serial')
    def _compute_suggestion_id(self):
        for line in self:
            alike = line.result == 'unlisted' and line.delivery_id.line_ids.filtered(
                lambda other: other.result == 'missing' and self._ems_one_apart(other.serial or '', line.serial or ''))
            # With more than one, EMS cannot tell.
            line.suggestion_id = alike if alike and len(alike) == 1 else False

    @api.model
    def _ems_one_apart(self, one, other):
        return len(one) == len(other) and sum(a != b for a, b in zip(one, other)) == 1

    @api.model_create_multi
    def create(self, vals_list):
        if not self._ems_in_flow() and any(
                vals.get('listed') is False or any(vals.get(name) for name in ('read_date', 'equipment_id', 'printed_serial'))
                for vals in vals_list):
            raise UserError(_("What was received is registered by reading its label."))
        lines = super().create([self.env['ems.equipment']._ems_normalize(vals) for vals in vals_list])
        lines._ems_link_known()
        return lines

    def _ems_link_known(self):
        """Links the lines whose equipment is already in the inventory: just registered, or what the
        centre had before its document was."""
        lines = self.filtered(lambda line: line.listed and not line.equipment_id)
        known = {equipment.serial: equipment for equipment in self.env['ems.equipment'].search(
            [('serial', 'in', lines.mapped('serial'))])}
        for line in lines._ems_flow():
            if line.serial in known:
                line.equipment_id = known[line.serial]

    def write(self, vals):
        if not self._ems_in_flow() and LINE_FLOW_FIELDS & vals.keys():
            raise UserError(_("To correct a serial number, delete its line and add it again."))
        return super().write(self.env['ems.equipment']._ems_normalize(vals))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_registered(self):
        if not self._ems_in_flow() and self.filtered(lambda line: line.equipment_id and line.delivery_id.confirm_date):
            raise UserError(_("This equipment is registered with this document."))

    def _ems_complete_equipment(self):
        """What the document or the box says and the inventory did not know yet; nothing already
        written there is changed."""
        for line in self.filtered('equipment_id'):
            line.equipment_id.write({
                name: line[name] for name in ('brand', 'model', 'sace', 'mac') if line[name] and not line.equipment_id[name]})

    def _ems_in_flow(self):
        return self.env.su or server_flag(self.env, 'ems_equipment_flow')

    def _ems_flow(self):
        return self.with_context(ems_equipment_flow=SERVER_FLAG)

    def action_pair(self):
        """Somebody confirms that this is the one the document has with a mistake. What the label says
        is what counts; what was written in the document is kept."""
        self.ensure_one()
        listed = self.suggestion_id._ems_flow()
        if not listed:
            raise UserError(_("There is no similar serial number missing any more."))
        values = {'serial': self.serial, 'printed_serial': listed.serial, 'read_date': self.read_date,
                  'read_uid': self.read_uid.id, 'mac': self.mac or listed.mac}
        self.unlink()
        listed.write(values)
        listed._ems_link_known()

    def action_register(self):
        """Not in the document, but it is here: its form, to register it without one."""
        self.ensure_one()
        equipment = self.env['ems.equipment'].search([('serial', '=', self.serial)], limit=1)
        if equipment:
            return equipment._ems_open_form()
        return self.env['ems.equipment']._ems_register_action(self.serial, self.delivery_id.space_id)
