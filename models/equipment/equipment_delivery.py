# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression

from ..shared.server_flag import SERVER_FLAG, server_flag
from .equipment import MAC_CODE, PRODUCT_CODE

# Set by registering the equipment, never by hand.
LINE_FLOW_FIELDS = frozenset({'delivery_id', 'serial', 'printed_serial', 'read_date', 'read_uid', 'equipment_id'})
# How long the laptop just registered waits for the MAC address of its box, read apart.
MAC_WAIT = timedelta(minutes=10)


class EmsEquipmentDelivery(models.Model):
    """The delivery note some equipment arrived with. Its lines are what has arrived and nobody has
    registered yet: the equipment itself exists once its label is read. The insurance company only
    accepts equipment whose serial number is in one of these, so it is kept from then on. See
    docs/en/developers/equipment/equipment_delivery.md."""
    _name = 'ems.equipment.delivery'
    _description = "Delivery note of equipment"
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _rec_name = 'number'
    _rec_names_search = ['number', 'order_ref', 'supplier_id.name']

    number = fields.Char(string="Number", required=True, tracking=True)
    date = fields.Date(string="Date", required=True, tracking=True, default=lambda self: self._ems_today())
    origin = fields.Selection(
        selection=[('generalitat', "Generalitat"), ('purchase', "Bought by the centre")], string="Comes from",
        required=True, default='generalitat', tracking=True)
    supplier_id = fields.Many2one(
        string="Supplier", comodel_name='res.partner', index=True, ondelete='restrict', tracking=True,
        # Without the people of each supplier, who are its contacts.
        domain="[('contact_type', '=', 'provider'), ('parent_id', '=', False)]")
    order_ref = fields.Char(string="Order number")
    file = fields.Binary(string="File", attachment=True, copy=False)
    file_name = fields.Char(string="File name", copy=False)
    has_file = fields.Boolean(string="Has its file", compute='_compute_has_file', store=True)
    receive_date = fields.Date(string="Received on", default=lambda self: self._ems_today(), tracking=True)
    receive_uid = fields.Many2one(
        string="Received by", comodel_name='res.users', default=lambda self: self.env.user, ondelete='restrict', tracking=True)
    space_id = fields.Many2one(string="Place where it is kept", comodel_name='ems.space', ondelete='restrict')
    note = fields.Text(string="Notes")
    line_ids = fields.One2many(string="Equipment", comodel_name='ems.equipment.delivery.line', inverse_name='delivery_id')
    state = fields.Selection(
        selection=[('pending', "To register"), ('partial', "Partly registered"), ('done', "Registered")], string="State",
        compute='_compute_state', store=True, tracking=True, compute_sudo=True)
    line_count = fields.Integer(string="Units", compute='_compute_state', store=True, compute_sudo=True)
    pending_count = fields.Integer(string="Still to register", compute='_compute_state', store=True, compute_sudo=True)

    @api.model
    def _ems_today(self):
        return self.env['ems.datetime_utils'].get_local_today()

    @api.depends('file')
    def _compute_has_file(self):
        for delivery in self:
            delivery.has_file = bool(delivery.file)

    @api.depends('line_ids.state')
    def _compute_state(self):
        for delivery in self:
            pending = len(delivery.line_ids.filtered(lambda line: line.state == 'received'))
            delivery.line_count = len(delivery.line_ids)
            delivery.pending_count = pending
            if delivery.line_ids and not pending:
                delivery.state = 'done'
            else:
                delivery.state = 'partial' if pending < delivery.line_count else 'pending'

    def write(self, vals):
        if 'file' in vals and not vals['file'] and self.line_ids.filtered('read_date'):
            raise UserError(_("The file is the proof of the delivery: it can be replaced, but not removed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_registered(self):
        if self.line_ids.filtered('read_date'):
            raise UserError(_("Equipment was registered with this delivery note: it is kept as the proof of the delivery."))

    def action_add_serials(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Add the serial numbers"), 'res_model': 'ems.equipment.delivery_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {'default_delivery_id': self.id},
        }

    def action_open_register(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_equipment_register')
        action['context'] = {'search_default_pending': 1, 'search_default_delivery_id': self.id}
        return action


class EmsEquipmentDeliveryLine(models.Model):
    """A serial number of a delivery note. Registering it, by reading its label, creates the equipment."""
    _name = 'ems.equipment.delivery.line'
    _description = "Equipment of a delivery note"
    _inherit = ['ems.equipment.scan_mixin']
    _order = 'delivery_id desc, id'
    _rec_name = 'serial'
    _sql_constraints = [('unique_serial', 'unique(delivery_id, serial)', "This serial number is already in the delivery note.")]

    delivery_id = fields.Many2one(
        string="Delivery note", comodel_name='ems.equipment.delivery', required=True, index=True, ondelete='cascade')
    receive_date = fields.Date(related='delivery_id.receive_date')
    space_id = fields.Many2one(related='delivery_id.space_id')
    serial = fields.Char(string="Serial number", required=True, index=True)
    printed_serial = fields.Char(
        string="As written in the document", readonly=True, help="When the delivery note has it with a mistake.")
    category_id = fields.Many2one(
        string="Category", comodel_name='ems.equipment.category', required=True, ondelete='restrict',
        default=lambda self: self.env['ems.equipment.category'].search([], limit=1))
    brand = fields.Char(string="Brand")
    model = fields.Char(string="Model")
    sace = fields.Char(string="SACE code")
    currency_id = fields.Many2one(comodel_name='res.currency', default=lambda self: self.env.company.currency_id)
    price_untaxed = fields.Monetary(string="Price without VAT")
    price_total = fields.Monetary(string="Price with VAT")
    read_date = fields.Datetime(string="Label read on", readonly=True)
    read_uid = fields.Many2one(string="Read by", comodel_name='res.users', readonly=True, ondelete='restrict')
    equipment_id = fields.Many2one(
        string="Registered as", comodel_name='ems.equipment', readonly=True, index=True, ondelete='restrict')
    state = fields.Selection(
        selection=[('received', "Received"), ('registered', "Registered")], string="State", compute='_compute_state', store=True)

    @api.depends('equipment_id')
    def _compute_state(self):
        for line in self:
            line.state = 'registered' if line.equipment_id else 'received'

    # --- CRUD ----------------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not self._ems_in_flow() and any(
                vals.get(name) for vals in vals_list for name in ('read_date', 'read_uid', 'equipment_id', 'printed_serial')):
            raise UserError(_("Equipment is registered by reading its label."))
        lines = super().create([self.env['ems.equipment']._ems_normalize(vals) for vals in vals_list])
        lines._ems_link_known()
        return lines

    def write(self, vals):
        if not self._ems_in_flow() and LINE_FLOW_FIELDS & vals.keys():
            raise UserError(_("To correct a serial number, delete its line and add it again."))
        return super().write(self.env['ems.equipment']._ems_normalize(vals))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_registered(self):
        if not self._ems_in_flow() and self.filtered('read_date'):
            raise UserError(_("This equipment was registered with this delivery note."))

    def _ems_in_flow(self):
        return self.env.su or server_flag(self.env, 'ems_equipment_flow')

    def _ems_flow(self):
        return self.with_context(ems_equipment_flow=SERVER_FLAG)

    def _ems_link_known(self):
        """Links the lines whose equipment is already registered: what the centre had before its
        delivery note was. What the note knows and the inventory did not is completed."""
        lines = self.filtered(lambda line: not line.equipment_id)
        # sudo: the secretariat adds serial numbers and only reads the equipment.
        known = {equipment.serial: equipment for equipment in self.env['ems.equipment'].sudo().search(
            [('serial', 'in', lines.mapped('serial'))])}
        for line in lines._ems_flow().filtered(lambda line: line.serial in known):
            equipment = known[line.serial]
            line.equipment_id = equipment.id
            missing = {name: line[name] for name in ('brand', 'model', 'sace') if line[name] and not equipment[name]}
            if missing:
                equipment.write(missing)

    # --- registering ---------------------------------------------------------------------------

    def _ems_check_registers(self):
        if not self.env['ems.equipment'].has_access('create'):
            raise UserError(_("Registering equipment is up to whoever manages it."))

    def action_register(self):
        """The one of this line is in front of whoever clicks: the same as reading its label."""
        self._ems_check_registers()
        self.filtered(lambda line: not line.equipment_id)._ems_register()

    def _ems_register(self, mac=False, machine=False):
        """The equipment of these lines, with what the delivery note and the label say of it."""
        equipments = self.env['ems.equipment']
        for line in self._ems_flow():
            # Before creating it: the equipment links itself to the lines with its serial number.
            line.write({'read_date': fields.Datetime.now(), 'read_uid': self.env.uid})
            equipments |= equipments.create({
                'serial': line.serial, 'category_id': line.category_id.id, 'brand': line.brand, 'model': line.model,
                'sace': line.sace, 'space_id': line.delivery_id.space_id.id, **self._ems_label_values(line, mac, machine)})
        return equipments

    @api.model
    def _ems_label_values(self, line, mac, machine):
        """What the label adds: `machine` is Lenovo's machine type, better than no model at all."""
        values = {'mac': mac, 'last_check_date': self.env['ems.datetime_utils'].get_local_today()}
        if machine:
            values.update(brand=line.brand or 'Lenovo', model=line.model or machine)
        return values

    def _ems_registered_answer(self, equipment):
        return {'type': 'success', 'photo_for': equipment.id, 'message': _("%(serial)s: registered.", serial=equipment.serial)}

    def ems_scan(self, code):
        """A label read on the list of what has arrived (static/src/js/backend/equipment_register_list.js)."""
        return self._ems_scan_label({'serial': code})

    def _ems_scan_label(self, label):
        self._ems_check_registers()
        Equipment = self.env['ems.equipment']
        code, mac, machine = label['serial'], label.get('mac', False), label.get('machine', False)
        candidates = Equipment._ems_label_candidates(code)
        if not candidates:
            return {'type': 'warning', 'message': _("Nothing was read.")}
        known = Equipment._ems_find_by_label(code)
        if known:
            return {'type': 'info', 'photo_for': known.id, 'message': _("%(serial)s was already registered.", serial=known.serial or known.code)}
        by_serial = {line.serial: line for line in self.search([('serial', 'in', candidates), ('state', '=', 'received')])}
        line = next((by_serial[candidate] for candidate in candidates if candidate in by_serial), None)
        if line:
            return self._ems_registered_answer(line._ems_register(mac, machine))
        address = candidates[0].replace(':', '').replace('-', '')
        if MAC_CODE.match(address):
            return self._ems_scan_mac(address)
        if PRODUCT_CODE.match(candidates[0]):
            return {'type': 'warning', 'message': _("That is the product's code. Read the one of the serial number.")}
        return self._ems_unknown_answer(Equipment._ems_suggested_serial(code), mac, machine)

    def _ems_unknown_answer(self, serial, mac, machine):
        """In no delivery note: whoever has it in their hands says what it is."""
        patterns = [f'{serial[:position]}_{serial[position + 1:]}' for position in range(len(serial))]
        alike = self.search(expression.AND([
            [('state', '=', 'received')], expression.OR([[('serial', '=like', pattern)] for pattern in patterns])]))
        alike = alike.filtered(lambda line: self._ems_one_apart(line.serial, serial))
        options = [{
            'label': _("It is %(serial)s of %(delivery)s", serial=line.serial, delivery=line.delivery_id.number),
            'method': 'ems_scan_pair', 'args': [line.id, serial, mac, machine]} for line in alike]
        options.append({'label': _("Register it without a delivery note"), 'method': 'ems_scan_new', 'args': [serial, mac, machine]})
        message = _("%(serial)s is in no delivery note, but there is one almost the same: it may be a typing mistake.", serial=serial) \
            if alike else _("%(serial)s is in no delivery note.", serial=serial)
        return {'type': 'warning', 'message': message, 'options': options}

    @api.model
    def _ems_one_apart(self, one, other):
        return len(one) == len(other) and sum(a != b for a, b in zip(one, other)) == 1

    def ems_scan_pair(self, line_id, serial, mac=False, machine=False):
        """The delivery note has this one with a mistake: what the label says is what counts, and what
        was written in the document is kept."""
        self._ems_check_registers()
        line = self.browse(line_id).exists()
        if not line or line.equipment_id or not self._ems_one_apart(line.serial, serial):
            raise UserError(_("There is no similar serial number to register any more."))
        line._ems_flow().write({'printed_serial': line.serial, 'serial': serial})
        return self._ems_registered_answer(line._ems_register(mac, machine))

    def ems_scan_new(self, serial, mac=False, machine=False):
        """It is here, but no delivery note lists it."""
        self._ems_check_registers()
        return self._ems_registered_answer(self.env['ems.equipment'].create(
            {'serial': serial, **self._ems_label_values(self.browse(), mac, machine)}))

    def _ems_scan_mac(self, mac):
        """A box has the serial number and, in another code, the address of its WiFi card: with a
        barcode reader it is read just after."""
        last = self.env['ems.equipment'].search(
            [('create_uid', '=', self.env.uid), ('create_date', '>', fields.Datetime.now() - MAC_WAIT)], order='id desc', limit=1)
        if not last or last.mac:
            return {'type': 'warning', 'message': _("That is a MAC address: read first the serial number of its box.")}
        last.mac = mac
        return {'type': 'success', 'message': _("MAC address of %(serial)s: %(mac)s.", serial=last.serial, mac=last.mac)}

    def _ems_known_labels(self, codes):
        known = super()._ems_known_labels(codes)
        candidates = {candidate: code for code in codes for candidate in self.env['ems.equipment']._ems_label_candidates(code)}
        lines = self.search([('serial', 'in', list(candidates)), ('state', '=', 'received')])
        return list(dict.fromkeys(known + [candidates[line.serial] for line in lines]))
