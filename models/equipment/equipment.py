# -*- coding: utf-8 -*-

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..shared.server_flag import SERVER_FLAG, server_flag
from .equipment_loan import ACTIVE_STATES
from .vpn_range import AUDIENCES, parse_ip

RETIRE_REASONS = [
    ('stolen', "Stolen"),
    ('lost', "Lost"),
    ('withdrawn', "Withdrawn (broken or obsolete)"),
    ('replaced', "Replaced after a breakdown"),
    ('returned', "Returned to the Generalitat"),
    ('other', "Other"),
]
# The documents the insurance company accepts, as long as their file is there.
INSURANCE_DOCUMENTS = ('delivery_note', 'invoice')
# Only EMS's own flows (retiring, undoing it, a count) set these: see write().
FLOW_FIELDS = frozenset({'state', 'retire_date', 'retire_reason', 'retire_note'})
# What a person may type in different ways and must be compared as one: kept in a single form.
IDENTIFIERS = ('serial', 'code', 'sace', 'mac', 'lan_ip', 'vpn_ip')
# Lenovo's '1S' code: 1S + the 10 characters of the machine type + the 8 of the serial number.
LENOVO_1S = re.compile(r'^1S[A-Z0-9]{10}([A-Z0-9]{8})$')


class EmsEquipment(models.Model):
    # NOTE: a model of its own on purpose (issue #1082). Odoo's 'maintenance' brings an equipment
    # record, but 'hr_maintenance' installs itself with it: it only assigns equipment to employees or
    # departments (students borrow laptops too) and makes every HR user, which in EMS includes the
    # TAC and the management team, an equipment manager who may delete it. See
    # docs/en/developers/equipment/equipment.md.
    _name = 'ems.equipment'
    _description = "Equipment: each laptop (or other thing) the centre keeps track of one by one."
    _inherit = ['mail.thread', 'mail.activity.mixin', 'ems.in_use_guard.mixin']
    _order = 'category_id, brand, model, serial, id'
    _rec_names_search = ['serial', 'code', 'sace', 'model']
    _sql_constraints = [
        ('unique_serial', 'unique(serial)', "There is already a piece of equipment with this serial number (look among the retired ones too)."),
        ('unique_code', 'unique(code)', "There is already a piece of equipment with this code (look among the retired ones too)."),
        ('unique_sace', 'unique(sace)', "There is already a piece of equipment with this SACE code."),
        ('unique_mac', 'unique(mac)', "There is already a piece of equipment with this MAC address."),
        ('unique_lan_ip', 'unique(lan_ip)', "There is already a piece of equipment with this WiFi IP address."),
        ('unique_vpn_ip', 'unique(vpn_ip)', "There is already a piece of equipment with this VPN address (a retired one keeps its own until it is released)."),
    ]

    category_id = fields.Many2one(
        string="Category", comodel_name='ems.equipment.category', required=True, index=True, ondelete='restrict',
        default=lambda self: self.env['ems.equipment.category'].search([], limit=1), tracking=True)
    serial_required = fields.Boolean(related='category_id.serial_required')
    serial = fields.Char(string="Serial number", index=True, copy=False, tracking=True)
    code = fields.Char(
        string="Centre's code", index=True, copy=False, tracking=True,
        help="For what has no serial number (keys...): the code printed on the label the centre sticks on it.")
    brand = fields.Char(string="Brand", tracking=True)
    model = fields.Char(string="Model", tracking=True)
    sace = fields.Char(string="SACE code", copy=False, tracking=True, help="The Generalitat's inventory code.")
    mac = fields.Char(string="WiFi MAC address", copy=False, tracking=True)
    lan_ip = fields.Char(string="WiFi IP address", copy=False, tracking=True)
    vpn_ip = fields.Char(
        string="VPN address", copy=False, tracking=True,
        help="Given by the TAC coordination. EMS refuses an address already in use or outside the ranges of "
             "whoever the laptop is for.")
    audience = fields.Selection(
        selection=AUDIENCES, string="For", tracking=True,
        help="Whether the laptop is lent to students or to teachers: their VPN addresses are different.")
    installed_username = fields.Char(
        string="User on the laptop", copy=False, tracking=True,
        help="The user created on it, set when a loan is marked as prepared. Empty while it has not been installed "
             "yet: Ansible then installs it from scratch.")
    space_id = fields.Many2one(
        string="Place", comodel_name='ems.space', index=True, ondelete='restrict', tracking=True,
        help="The classroom or store where it is kept.")
    note = fields.Text(string="Notes")
    state = fields.Selection(
        selection=[('in_centre', "At the centre"), ('lent', "Lent"), ('retired', "Retired")],
        string="State", default='in_centre', required=True, readonly=True, copy=False, index=True, tracking=True)
    retire_date = fields.Date(string="Retired on", readonly=True, copy=False, tracking=True)
    retire_reason = fields.Selection(
        selection=RETIRE_REASONS, string="Reason for retiring", readonly=True, copy=False, tracking=True)
    retire_note = fields.Text(string="Retirement details", readonly=True, copy=False)
    replacement_id = fields.Many2one(
        string="Replaced by", comodel_name='ems.equipment', copy=False, index='btree_not_null', ondelete='restrict',
        tracking=True, help="The one received in its place after a breakdown.")
    external_ids = fields.One2many(string="INDIC and GLPI", comodel_name='ems.equipment.external', inverse_name='equipment_id')
    delivery_line_ids = fields.One2many(
        string="Delivery documents", comodel_name='ems.equipment.delivery.line', inverse_name='equipment_id')
    documented = fields.Boolean(
        string="Has a delivery document", compute='_compute_documented', store=True, compute_sudo=True,
        help="A delivery note or an invoice, with its file, that lists its serial number: what the insurance company asks for.")
    loan_ids = fields.One2many(string="Loans", comodel_name='ems.equipment.loan', inverse_name='equipment_id')
    current_loan_id = fields.Many2one(
        string="Current loan", comodel_name='ems.equipment.loan', compute='_compute_current_loan_id', store=True, index=True)
    borrower_name = fields.Char(related='current_loan_id.borrower_name', string="Lent to")
    last_check_date = fields.Date(
        string="Last seen", copy=False, tracking=True,
        help="The last day somebody read its label. Empty: nobody has checked yet that it is at the centre.")

    @api.depends('category_id.name', 'brand', 'model', 'serial', 'code')
    def _compute_display_name(self):
        for equipment in self:
            what = " ".join(filter(None, [equipment.brand, equipment.model])) or equipment.category_id.name
            identifier = equipment.serial or equipment.code
            equipment.display_name = f"{what} ({identifier})" if identifier else what

    @api.depends('loan_ids.state')
    def _compute_current_loan_id(self):
        for equipment in self:
            equipment.current_loan_id = equipment.loan_ids.filtered(lambda loan: loan.state in ACTIVE_STATES)[:1]

    @api.depends('delivery_line_ids.listed', 'delivery_line_ids.delivery_id.has_file', 'delivery_line_ids.delivery_id.doc_type')
    def _compute_documented(self):
        for equipment in self:
            equipment.documented = any(
                line.listed and line.delivery_id.has_file and line.delivery_id.doc_type in INSURANCE_DOCUMENTS
                for line in equipment.delivery_line_ids)

    @api.constrains('category_id', 'serial', 'code')
    def _check_identified(self):
        for equipment in self:
            if equipment.category_id.serial_required and not equipment.serial:
                raise ValidationError(_("Write the serial number."))
            if not equipment.serial and not equipment.code:
                raise ValidationError(_("Write the centre's code: it has no serial number to tell it apart."))

    @api.constrains('replacement_id', 'retire_reason')
    def _check_replacement(self):
        for equipment in self.filtered('replacement_id'):
            if equipment.retire_reason != 'replaced' or equipment.replacement_id == equipment:
                raise ValidationError(_("Only what was retired as replaced after a breakdown has another one in its place."))

    @api.constrains('mac', 'lan_ip')
    def _check_addresses(self):
        for equipment in self:
            if equipment.mac and not re.fullmatch(r'([0-9A-F]{2}:){5}[0-9A-F]{2}', equipment.mac):
                raise ValidationError(_("%(value)s is not a MAC address, like C8:95:CE:F2:75:4C.", value=equipment.mac))
            if equipment.lan_ip and parse_ip(equipment.lan_ip) is None:
                raise ValidationError(_("%(value)s is not an IP address, like 192.168.0.1.", value=equipment.lan_ip))

    @api.constrains('vpn_ip', 'audience')
    def _check_vpn_ip(self):
        VpnRange = self.env['ems.equipment.vpn_range']
        for equipment in self.filtered('vpn_ip'):
            if parse_ip(equipment.vpn_ip) is None:
                raise ValidationError(_("%(value)s is not an IP address, like 192.168.0.1.", value=equipment.vpn_ip))
            if not equipment.audience:
                raise ValidationError(_("Say who the laptop is for before giving it a VPN address."))
            if not VpnRange._ems_allows(equipment.audience, equipment.vpn_ip):
                raise ValidationError(_(
                    "The VPN address %(address)s is not in the ranges of \"%(audience)s\".", address=equipment.vpn_ip,
                    audience=dict(equipment._fields['audience']._description_selection(self.env))[equipment.audience]))

    @api.onchange('audience')
    def _onchange_audience(self):
        """Another audience, another VPN: the address it had is not valid any more."""
        if self._origin.audience and self.audience != self._origin.audience and self.vpn_ip == self._origin.vpn_ip:
            self.vpn_ip = False

    # --- identifiers ---------------------------------------------------------------------------

    @api.model
    def _ems_normalize(self, vals):
        """The identifiers of `vals` in the only form they are stored and compared in: no spaces,
        in capitals, a MAC with colons."""
        vals = dict(vals)
        for name in IDENTIFIERS:
            if vals.get(name) is not None and name in vals:
                value = re.sub(r'\s', '', str(vals[name] or '')).upper()
                if name == 'mac' and re.fullmatch(r'[0-9A-F]{12}', re.sub(r'[:.\-]', '', value)):
                    value = ':'.join(re.findall('..', re.sub(r'[:.\-]', '', value)))
                vals[name] = value or False
        return vals

    @api.model
    def _ems_label_candidates(self, code):
        """The serial numbers the text of a label may stand for, the text itself first. A box or a
        laptop carries the same serial number in several codes: alone, with an S in front (also how
        the Generalitat's INDIC writes it), after Lenovo's machine type, or followed by the
        manufacturing order in a QR."""
        code = re.sub(r'\s', '', code or '').upper()
        candidates = [code] if code else []
        lenovo = LENOVO_1S.match(code)
        if lenovo:
            candidates.append(lenovo.group(1))
        if code.startswith('S') and len(code) > 4:
            candidates.append(code[1:])
        if len(code) > 16:
            candidates.append(code[:8])
        return candidates

    @api.model
    def _ems_suggested_serial(self, code):
        """The serial number to propose for a label nobody has registered yet. A serial number may
        really start with an S: it is only dropped from Lenovo's length (8 characters), and whoever
        reads the label sees the proposal before saving."""
        candidates = self._ems_label_candidates(code)
        if not candidates:
            return False
        code = candidates[0]
        if LENOVO_1S.match(code) or (code.startswith('S') and len(code) == 9):
            return candidates[1]
        # 8 of the serial + 'MO' code of 12 characters.
        return code[:8] if len(code) == 20 else code

    @api.model
    def _ems_find_by_label(self, code):
        """The equipment a label belongs to (retired ones included), or an empty recordset."""
        candidates = self._ems_label_candidates(code)
        found = self.search(['|', '|', ('serial', 'in', candidates), ('code', 'in', candidates[:1]),
                             ('sace', 'in', candidates[:1])])
        by_serial = {equipment.serial: equipment for equipment in found if equipment.serial}
        for candidate in candidates:
            if candidate in by_serial:
                return by_serial[candidate]
        return found[:1]

    # --- CRUD ----------------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not self._ems_in_flow() and any(
                vals.get('state', 'in_centre') != 'in_centre' or any(vals.get(name) for name in FLOW_FIELDS - {'state'})
                for vals in vals_list):
            raise UserError(_("Equipment is retired with its own action, once it is registered."))
        equipments = super().create([self._ems_normalize(vals) for vals in vals_list])
        equipments._ems_link_count_lines()
        equipments._ems_link_delivery_lines()
        equipments._ems_link_external()
        return equipments

    def _ems_link_delivery_lines(self):
        """What a delivery document lists and was not registered yet."""
        self.env['ems.equipment.delivery.line'].sudo().search([
            ('serial', 'in', self.filtered('serial').mapped('serial')), ('listed', '=', True), ('equipment_id', '=', False),
        ])._ems_link_known()

    def _ems_link_external(self):
        """What INDIC and GLPI already said of it."""
        self.env['ems.equipment.external'].sudo()._ems_link(self)

    def _ems_link_count_lines(self):
        """What is registered while the place it was read in is still being counted counts as found."""
        by_serial = {equipment.serial: equipment for equipment in self if equipment.serial}
        lines = self.env['ems.equipment.count.line'].sudo().search([
            ('serial', 'in', list(by_serial)), ('result', '=', 'unknown'), ('count_id.state', '=', 'draft')])
        for line in lines:
            equipment = by_serial[line.serial]
            line.write({'equipment_id': equipment.id, 'result': line.count_id._ems_result(equipment)})

    def write(self, vals):
        if FLOW_FIELDS & vals.keys() and not self._ems_in_flow():
            raise UserError(_("Equipment is retired with its own action, not by changing its state."))
        result = super().write(self._ems_normalize(vals))
        if 'serial' in vals:
            self.sudo().external_ids.equipment_id = False
            self._ems_link_external()
        return result

    def _ems_in_flow(self):
        return self.env.su or server_flag(self.env, 'ems_equipment_flow')

    def _ems_flow(self):
        """self, allowed to change the fields only EMS's own flows change (see write())."""
        return self.with_context(ems_equipment_flow=SERVER_FLAG)

    @api.model
    def _ems_register_action(self, serial, space=None):
        """The form of a new piece of equipment whose label has just been read."""
        return {
            'type': 'ir.actions.act_window', 'name': _("New equipment"), 'res_model': 'ems.equipment',
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
            'context': {
                'default_serial': serial, 'default_space_id': space.id if space else False,
                # Whoever registers it from its label has it in their hands.
                'default_last_check_date': self.env['ems.datetime_utils'].get_local_today(),
            },
        }

    # --- actions -------------------------------------------------------------------------------

    def _ems_retire(self, reason, date, note=False, replacement=None):
        """Retires the equipment. It keeps its addresses, so a stolen laptop's VPN is not given to
        another one while its key is still valid: see action_release_addresses()."""
        already = self.filtered(lambda equipment: equipment.state == 'retired')
        if already:
            raise UserError(_("%(equipment)s is already retired.", equipment=", ".join(already.mapped('display_name'))))
        loans = self.current_loan_id
        delivered = loans.filtered(lambda loan: loan.state == 'delivered')
        if delivered and reason not in ('stolen', 'lost'):
            raise UserError(_("%(laptop)s is lent to %(borrower)s: register its return first.",
                              laptop=delivered[0].equipment_label, borrower=delivered[0].borrower_name))
        delivered._ems_set_lost(date)
        (loans - delivered).action_cancel()
        self._ems_flow().write({
            'state': 'retired', 'retire_reason': reason, 'retire_date': date, 'retire_note': note, 'space_id': False,
            'replacement_id': replacement.id if replacement else False})

    def action_claim_documents(self):
        return {
            'type': 'ir.actions.act_window', 'name': _("Documents for a claim"), 'res_model': 'ems.equipment.claim_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {'default_equipment_ids': self.ids},
        }

    def _ems_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'current'}

    def action_retire(self):
        return {
            'type': 'ir.actions.act_window', 'name': _("Retire equipment"), 'res_model': 'ems.equipment.retire_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {'default_equipment_ids': self.ids},
        }

    def action_undo_retire(self):
        retired = self.filtered(lambda equipment: equipment.state == 'retired')
        retired._ems_flow().write({
            'state': 'in_centre', 'retire_reason': False, 'retire_date': False, 'retire_note': False, 'replacement_id': False})
        for equipment in retired:
            equipment.loan_ids[:1]._ems_undo_lost()

    def action_lend(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Lend"), 'res_model': 'ems.equipment.loan', 'view_mode': 'form',
            'target': 'current', 'context': {
                'default_equipment_id': self.id, 'default_borrower_type': self.audience or 'student'},
        }

    def action_release_addresses(self):
        """The TAC coordination has revoked the VPN key: the addresses may be given to another laptop."""
        if self.filtered(lambda equipment: equipment.state != 'retired'):
            raise UserError(_("Only retired equipment releases its addresses."))
        self.write({'vpn_ip': False, 'lan_ip': False})

    @api.model
    def get_import_templates(self):
        return [{'label': _("Template for the equipment"), 'template': '/ems/static/import/equipment.csv'}]
