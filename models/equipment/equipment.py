# -*- coding: utf-8 -*-

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..shared.server_flag import SERVER_FLAG, server_flag
from .equipment_loan import ACTIVE_STATES, GUEST_USER
from .vpn_range import AUDIENCES, parse_ip

RETIRE_REASONS = [
    ('stolen', "Stolen"),
    ('lost', "Lost"),
    ('withdrawn', "Withdrawn (broken or obsolete)"),
    ('replaced', "Replaced after a breakdown"),
    ('returned', "Returned to the Generalitat"),
    ('other', "Other"),
]
# Physically at the centre, whatever still has to be done to it.
AT_CENTRE = ('registered', 'available', 'assigned')
# Computed, or set only by EMS's own flows (retiring it and undoing it): see write().
FLOW_FIELDS = frozenset({'state', 'config_step', 'retire_date', 'retire_reason', 'retire_note', 'ansible_key', 'ansible_state',
                         'kea_key', 'kea_state'})
# What there still is to do with Ansible: see _ems_config_step().
ANSIBLE_STEPS = ('ansible', 'guest', 'password')
# What a person may type in different ways and must be compared as one: kept in a single form.
IDENTIFIERS = ('serial', 'code', 'sace', 'mac', 'lan_ip', 'vpn_ip')
# Lenovo's '1S' code: 1S + the 10 characters of the machine type + the 8 of the serial number.
LENOVO_1S = re.compile(r'^1S([A-Z0-9]{10})([A-Z0-9]{8})$')
# What a box also carries next to the serial number.
MAC_CODE = re.compile(r'^[0-9A-F]{12}$')
PRODUCT_CODE = re.compile(r'^\d{13}$')
# A photo of some boxes has about eight codes for each one.
PHOTO_CODES = 100
# How many are named in a notice; the rest are only counted.
NAMED = 10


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
    guest_user = fields.Boolean(
        string="Guest user", copy=False, tracking=True,
        help="It works with the \"convidat\" user, whoever has it, instead of with one of the borrower's own.")
    to_configure = fields.Boolean(
        string="To be configured again", copy=False, tracking=True,
        help="It has been returned and has to be checked before it is lent again.")
    label_photo = fields.Image(string="Photo of the label", max_width=1600, max_height=1600, copy=False)
    space_id = fields.Many2one(
        string="Place", comodel_name='ems.space', index=True, ondelete='restrict', tracking=True,
        help="The classroom or store where it is kept.")
    note = fields.Text(string="Notes")
    state = fields.Selection(
        selection=[('registered', "Registered"), ('available', "Available"), ('assigned', "Assigned"), ('lent', "Lent"),
                   ('retired', "Retired")],
        string="State", compute='_compute_state', store=True, compute_sudo=True, index=True, tracking=True,
        help="Registered: it still has to be configured. Assigned: it is known whose it will be, but they do not have it yet.")
    config_step = fields.Selection(
        selection=[('network', "Write its addresses"), ('check', "Check it: it has been returned"),
                   ('guest', "Prepare it with the guest user"), ('ansible', "Prepare it for its borrower"),
                   ('password', "Change its password")],
        string="To do", compute='_compute_state', store=True, compute_sudo=True, index='btree_not_null')
    ansible_key = fields.Char(
        readonly=True, copy=False, help="What the last file for Ansible said of it: see _ems_ansible_key().")
    ansible_state = fields.Selection(
        selection=[('missing', "Not generated"), ('ready', "Generated")], string="Ansible file",
        compute='_compute_ansible_state', store=True, compute_sudo=True,
        help="Whether it is in a file for Ansible. When its user, its password or its addresses change afterwards, "
             "another file is needed.")
    kea_key = fields.Char(readonly=True, copy=False, help="The MAC and WiFi addresses Kea has reserved: see _ems_kea_key().")
    kea_state = fields.Selection(
        selection=[('missing', "Not generated"), ('changed', "Changed: replace it in Kea"), ('ready', "Generated")],
        string="Kea reservation", compute='_compute_kea_state', store=True, compute_sudo=True, index='btree_not_null',
        help="Whether the reservation of its WiFi address is in a file for Kea.")
    next_state = fields.Selection(
        selection=[('available', "Available"), ('assigned', "Assigned"), ('lent', "Lent")], string="It becomes",
        compute='_compute_next_state', help="Its state once it is configured.")
    retire_date = fields.Date(string="Retired on", readonly=True, copy=False, tracking=True)
    retire_reason = fields.Selection(
        selection=RETIRE_REASONS, string="Reason for retiring", readonly=True, copy=False, tracking=True)
    retire_note = fields.Text(string="Retirement details", readonly=True, copy=False)
    retire_report = fields.Binary(
        string="Police report", attachment=True, copy=False,
        help="Of a stolen or lost one: it goes in the documents for a claim.")
    retire_report_name = fields.Char(copy=False)
    replacement_id = fields.Many2one(
        string="Replaced by", comodel_name='ems.equipment', copy=False, index='btree_not_null', ondelete='restrict',
        tracking=True, help="The one received in its place after a breakdown.")
    external_ids = fields.One2many(string="INDIC and GLPI", comodel_name='ems.equipment.external', inverse_name='equipment_id')
    delivery_line_ids = fields.One2many(
        string="Delivery notes", comodel_name='ems.equipment.delivery.line', inverse_name='equipment_id')
    documented = fields.Boolean(
        string="Has a delivery note", compute='_compute_documented', store=True, compute_sudo=True,
        help="A delivery note, with its file, that lists its serial number: what the insurance company asks for.")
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

    @api.depends('retire_reason', 'current_loan_id.state', 'current_loan_id.password_state', 'category_id.network_required',
                 'vpn_ip', 'lan_ip', 'to_configure', 'guest_user', 'installed_username')
    def _compute_state(self):
        for equipment in self:
            loan = equipment.current_loan_id
            step = equipment._ems_config_step()
            equipment.config_step = step
            if equipment.retire_reason:
                equipment.state = 'retired'
            elif loan:
                equipment.state = 'lent' if loan.state == 'delivered' else 'assigned'
            else:
                equipment.state = 'registered' if step else 'available'

    def _ems_config_step(self):
        """What the technician still has to do to it, if anything: the list of Configuration."""
        self.ensure_one()
        loan = self.current_loan_id
        if self.retire_reason:
            return False
        if loan:
            return 'ansible' if loan.state == 'assigned' else loan.password_state == 'pending' and 'password'
        if self.category_id.network_required and not (self.vpn_ip and self.lan_ip):
            return 'network'
        if self.to_configure:
            return 'check'
        return self.guest_user and self.installed_username != GUEST_USER and 'guest'

    def _ems_ansible_key(self):
        """What a file for Ansible says of it, as a text: another one means that the file is out of date."""
        self.ensure_one()
        loan = self.current_loan_id
        return "|".join(str(value or '') for value in (
            self.serial, self.lan_ip, self.vpn_ip, self.audience, self.installed_username, loan.id,
            loan._ems_borrower_username() if loan else GUEST_USER, loan.password_ids.sorted('id')[-1:].id))

    @api.depends('ansible_key', 'config_step', 'serial', 'lan_ip', 'vpn_ip', 'audience', 'installed_username', 'guest_user',
                 'current_loan_id.password_ids', 'current_loan_id.student_id.student_email', 'current_loan_id.employee_id.work_email')
    def _compute_ansible_state(self):
        for equipment in self:
            if equipment.config_step not in ANSIBLE_STEPS:
                equipment.ansible_state = False
            else:
                ready = equipment.ansible_key and equipment.ansible_key == equipment._ems_ansible_key()
                equipment.ansible_state = 'ready' if ready else 'missing'

    def _ems_in_ansible_file(self):
        """They have just been written in a file. sudo: nobody has access to the passwords."""
        for equipment in self.sudo():
            equipment.ansible_key = equipment._ems_ansible_key()

    def _ems_kea_key(self):
        self.ensure_one()
        return f"{self.mac or ''}|{self.lan_ip or ''}"

    @api.depends('kea_key', 'mac', 'lan_ip', 'retire_reason', 'category_id.network_required')
    def _compute_kea_state(self):
        for equipment in self:
            if equipment.retire_reason or not equipment.category_id.network_required:
                equipment.kea_state = False
            elif not equipment.kea_key:
                equipment.kea_state = 'missing'
            else:
                # What was not known when it was written down may be completed later: it is the same reservation.
                same = all(before in ('', now) for before, now in zip(equipment.kea_key.split('|'), equipment._ems_kea_key().split('|')))
                equipment.kea_state = 'ready' if same else 'changed'

    def _ems_in_kea_file(self):
        """Their reservations have just been written in a file, or Kea already had them."""
        for equipment in self._ems_flow():
            equipment.kea_key = equipment._ems_kea_key()

    @api.depends('current_loan_id.state')
    def _compute_next_state(self):
        for equipment in self:
            loan = equipment.current_loan_id
            equipment.next_state = ('lent' if loan.state == 'delivered' else 'assigned') if loan else 'available'

    @api.depends('delivery_line_ids.delivery_id.has_file')
    def _compute_documented(self):
        for equipment in self:
            equipment.documented = any(equipment.delivery_line_ids.delivery_id.mapped('has_file'))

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
                raise ValidationError(_("%(value)s is not a MAC address, like C8:95:CE:00:00:4C.", value=equipment.mac))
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
        words = (code or '').upper().split()
        # The QR of a Lenovo box is a text of several lines, with the long code in one of them. A
        # barcode reader sends them one by one, their headings ("SN.MO:") included.
        code = next((word for word in words if LENOVO_1S.match(word)), ''.join(words))
        if not code or code.endswith(':'):
            return []
        candidates = [code]
        lenovo = LENOVO_1S.match(code)
        if lenovo:
            candidates.append(lenovo.group(2))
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
    def _ems_photo_labels(self, codes, known_labels):
        """What the codes of a photo are: its labels ({'serial', 'mac', 'machine'}) and the codes that may
        be a serial number too. `known_labels` answers which of some codes are expected."""
        texts = list(dict.fromkeys(
            candidates[0] for candidates in map(self._ems_label_candidates, map(str, codes[:PHOTO_CODES])) if candidates))
        macs = [text for text in texts if MAC_CODE.match(text)]
        texts = [text for text in texts if not MAC_CODE.match(text) and not PRODUCT_CODE.match(text)]
        # Lenovo's own codes say by themselves which the serial number is.
        machines = {match.group(2): match.group(1) for match in map(LENOVO_1S.match, texts) if match}
        serials = [self._ems_suggested_serial(text) for text in texts
                   if LENOVO_1S.match(text) or (text.startswith('S') and len(text) == 9) or len(text) == 20]
        others = []
        if not serials:
            serials = known_labels(texts) or (texts if len(texts) == 1 else [])
            others = [text for text in texts if text not in serials]
        serials = list(dict.fromkeys(serials))
        # With several boxes in the photo there is no telling which one an address belongs to.
        mac = macs[0] if len(macs) == 1 and len(serials) == 1 else False
        return [{'serial': serial, 'mac': mac, 'machine': machines.get(serial, False)} for serial in serials], others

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
        if not self._ems_in_flow() and any(vals.get(name) for vals in vals_list for name in FLOW_FIELDS):
            raise UserError(_("Equipment is retired with its own action, once it is registered."))
        equipments = super().create([self._ems_normalize(vals) for vals in vals_list])
        equipments._ems_link_count_lines()
        equipments._ems_link_delivery_lines()
        equipments._ems_link_external()
        # In use before EMS: Kea has had its reservation since then.
        equipments.filtered('installed_username')._ems_in_kea_file()
        return equipments

    def _ems_link_delivery_lines(self):
        """What a delivery note lists and was not registered yet."""
        self.env['ems.equipment.delivery.line'].sudo().search([
            ('serial', 'in', self.filtered('serial').mapped('serial')), ('equipment_id', '=', False),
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

    def unlink(self):
        """Registered by mistake: what its delivery notes list is again to be registered. sudo: their
        lines are only written by the flows."""
        self.check_access('unlink')
        self.sudo().delivery_line_ids.write({'equipment_id': False, 'read_date': False, 'read_uid': False})
        return super().unlink()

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

    def ems_store_label_photo(self, photo):
        """The photo its label was read from (base64). One that is already there is only changed on the form."""
        self.check_access('write')
        (self - self.browse(self._ems_label_photo_attachments().mapped('res_id'))).label_photo = photo

    def _ems_label_photo_attachments(self):
        """Where the photos are, to know which ones there are without loading any. sudo: nobody reads the
        attachments of a field by themselves; check first the access to the equipment."""
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', self._name), ('res_field', '=', 'label_photo'), ('res_id', 'in', self.ids)])

    # --- actions -------------------------------------------------------------------------------

    def action_configured(self):
        """The technician has done what each one had pending: it is always confirmed first (see
        ems.equipment.configured_wizard)."""
        return self._ems_to_configure()._ems_wizard_action(
            'ems.equipment.configured_wizard', _("It is configured"), dialog_size='large')

    def _ems_to_configure(self):
        """Those of self that can be marked as configured."""
        self.check_access('write')
        pending = self.filtered('config_step')
        if not pending:
            raise UserError(_("There is nothing to configure in what you have chosen."))
        lacking = pending.filtered(lambda equipment: equipment.config_step == 'network')
        if lacking:
            raise UserError(_("Write first the VPN and WiFi addresses of: %(equipment)s.",
                              equipment=", ".join(lacking.mapped('display_name'))))
        return pending

    def _ems_configured(self):
        """Marks as done what each one had pending (see _ems_config_step())."""
        pending = self._ems_to_configure()
        by_step = pending.grouped('config_step')
        nothing = self.browse()
        by_step.get('ansible', nothing).current_loan_id.action_prepare()
        by_step.get('password', nothing).current_loan_id.action_password_applied()
        free = by_step.get('check', nothing) | by_step.get('guest', nothing)
        free.filtered('guest_user').installed_username = GUEST_USER
        free.to_configure = False
        return pending

    def action_configure_again(self):
        self.check_access('write')
        if self.filtered(lambda equipment: equipment.state != 'available'):
            raise UserError(_("Only available equipment can be sent back to be configured."))
        self.to_configure = True
        return self._ems_state_notification(_("To be configured"))

    def _ems_state_notification(self, title):
        """Says where each one has gone: it usually leaves the list it was chosen in."""
        states = dict(self._fields['state']._description_selection(self.env))
        steps = dict(self._fields['config_step']._description_selection(self.env))
        lines = []
        for (state, step), equipments in self.grouped(lambda equipment: (equipment.state, equipment.config_step)).items():
            names = [equipment.serial or equipment.code for equipment in equipments[:NAMED]]
            if len(equipments) > NAMED:
                names.append(_("%(count)s more", count=len(equipments) - NAMED))
            lines.append(f"{', '.join(names)}: {states[state]}{f' ({steps[step]})' if step else ''}")
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
                'title': title, 'type': 'success', 'message': "\n".join(lines),
                'next': {'type': 'ir.actions.act_window_close'}}}

    def action_give_addresses(self):
        return self._ems_wizard_action('ems.equipment.address_wizard', _("Give addresses"), dialog_size='extra-large')

    def action_ansible_file(self):
        """The file for Ansible of the chosen ones (see ems.equipment.ansible_wizard)."""
        return {
            'type': 'ir.actions.act_window', 'name': _("File for Ansible"), 'res_model': 'ems.equipment.ansible_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {
                'default_loan_ids': self.current_loan_id.ids, 'dialog_size': 'extra-large',
                'default_guest_ids': self.filtered(lambda equipment: equipment.config_step == 'guest').ids},
        }

    def action_kea_file(self):
        """The file for Kea of the chosen ones (see ems.equipment.kea_wizard)."""
        return self._ems_wizard_action('ems.equipment.kea_wizard', _("File for Kea"), dialog_size='large')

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
            'retire_reason': reason, 'retire_date': date, 'retire_note': note, 'space_id': False,
            'replacement_id': replacement.id if replacement else False})

    def _ems_wizard_action(self, model, name, **context):
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'view_mode': 'form', 'target': 'new',
            'context': {'default_equipment_ids': self.ids, **context}}

    def action_claim_documents(self):
        return self._ems_wizard_action('ems.equipment.claim_wizard', _("Documents for a claim"))

    def action_attach_report(self):
        if self.filtered(lambda equipment: equipment.retire_reason not in ('stolen', 'lost')):
            raise UserError(_("The police report goes with what was retired as stolen or lost."))
        return self._ems_wizard_action('ems.equipment.report_wizard', _("Attach the police report"))

    def _ems_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'current'}

    def action_retire(self):
        return self._ems_wizard_action('ems.equipment.retire_wizard', _("Retire equipment"))

    def action_undo_retire(self):
        retired = self.filtered(lambda equipment: equipment.state == 'retired')
        retired._ems_flow().write({
            'retire_reason': False, 'retire_date': False, 'retire_note': False, 'replacement_id': False,
            'retire_report': False, 'retire_report_name': False})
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
