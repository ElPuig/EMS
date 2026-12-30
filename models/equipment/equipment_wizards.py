# -*- coding: utf-8 -*-

import ipaddress
from itertools import count

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .equipment import RETIRE_REASONS
from .vpn_range import AUDIENCES, parse_ip

# Addresses asked to the database at once.
BATCH = 64


class EmsEquipmentRetireWizard(models.TransientModel):
    _name = 'ems.equipment.retire_wizard'
    _description = "Retire equipment"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    date = fields.Date(string="Date", required=True, default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    reason = fields.Selection(selection=RETIRE_REASONS, string="Reason", required=True)
    note = fields.Text(string="Details")
    report = fields.Binary(
        string="Police report", attachment=False, help="One for all of them. It can also be attached later, on their forms.")
    report_name = fields.Char()
    replacement_id = fields.Many2one(
        string="Replaced by", comodel_name='ems.equipment', ondelete='cascade',
        domain="[('state', '!=', 'retired'), ('id', 'not in', equipment_ids)]",
        help="The one received in its place, if it is already registered.")

    def action_confirm(self):
        self.ensure_one()
        self.equipment_ids._ems_retire(
            self.reason, self.date, self.note, self.reason == 'replaced' and len(self.equipment_ids) == 1 and self.replacement_id)
        if self.report and self.reason in ('stolen', 'lost'):
            self.equipment_ids.write({'retire_report': self.report, 'retire_report_name': self.report_name})
        return {'type': 'ir.actions.act_window_close'}


class EmsEquipmentReportWizard(models.TransientModel):
    """The police report usually comes after they were retired, and one is for all of them."""
    _name = 'ems.equipment.report_wizard'
    _description = "Attach the police report to stolen or lost equipment"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    report = fields.Binary(string="Police report", attachment=False, required=True)
    report_name = fields.Char()

    def action_confirm(self):
        self.ensure_one()
        self.equipment_ids.write({'retire_report': self.report, 'retire_report_name': self.report_name})
        return {'type': 'ir.actions.act_window_close'}


class EmsEquipmentConfiguredWizard(models.TransientModel):
    """Confirming that the laptops are configured: what each one will become, and which ones have not been
    in a file for Ansible."""
    _name = 'ems.equipment.configured_wizard'
    _description = "Confirm that the equipment is configured"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    missing_count = fields.Integer(compute='_compute_missing_count')

    @api.depends('equipment_ids.ansible_state')
    def _compute_missing_count(self):
        for wizard in self:
            wizard.missing_count = len(wizard.equipment_ids.filtered(lambda equipment: equipment.ansible_state == 'missing'))

    def action_confirm(self):
        self.ensure_one()
        return self.equipment_ids._ems_configured()._ems_state_notification(_("It is configured"))


class EmsEquipmentAddressWizard(models.TransientModel):
    """Giving the VPN and WiFi addresses of many laptops at once: the first of each kind is written, and
    each laptop without one takes the next that is free. Nothing is saved until the list is confirmed."""
    _name = 'ems.equipment.address_wizard'
    _description = "Give addresses to several laptops"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    audience = fields.Selection(selection=AUDIENCES, string="For", default=lambda self: self._default_audience())
    first_vpn = fields.Char(
        string="First VPN address", compute='_compute_first_vpn', store=True, readonly=False,
        help="Empty: no VPN address is given.")
    first_lan = fields.Char(string="First WiFi address", help="Empty: no WiFi address is given.")
    line_ids = fields.One2many(
        string="Laptops", comodel_name='ems.equipment.address_wizard.line', inverse_name='wizard_id',
        compute='_compute_line_ids', store=True)
    warning = fields.Char(compute='_compute_line_ids', store=True)
    ready_count = fields.Integer(compute='_compute_ready_count')

    @api.model
    def _default_audience(self):
        audiences = set(self.env['ems.equipment'].browse(self.env.context.get('default_equipment_ids')).mapped('audience')) - {False}
        return audiences.pop() if len(audiences) == 1 else False

    @api.depends('audience')
    def _compute_first_vpn(self):
        ranges = self.env['ems.equipment.vpn_range'].search([])
        for wizard in self:
            free = (next(wizard._ems_free('vpn_ip', parse_ip(vpn_range.ip_from), parse_ip(vpn_range.ip_to)), None)
                    for vpn_range in ranges if vpn_range.audience == wizard.audience)
            wizard.first_vpn = next(filter(None, free), False)

    @api.depends('line_ids.given')
    def _compute_ready_count(self):
        for wizard in self:
            wizard.ready_count = len(wizard.line_ids.filtered('given'))

    @api.model
    def _ems_free(self, field, first, last=None):
        """The addresses nobody has, retired equipment included, from `first` to `last`, in order. Those a
        network keeps for itself (.0 and .255) are skipped."""
        top = int(last or ipaddress.IPv4Address('255.255.255.254'))
        for start in count(int(first), BATCH):
            batch = [str(ipaddress.IPv4Address(number)) for number in range(start, min(start + BATCH, top + 1))
                     if number % 256 not in (0, 255)]
            used = set(self.env['ems.equipment'].search([(field, 'in', batch)]).mapped(field))
            yield from (address for address in batch if address not in used)
            if start + BATCH > top:
                return

    def _ems_addresses(self, field, value):
        """The addresses to give from the one that was written, and what is wrong with it, if anything."""
        if not value:
            return iter(()), False
        first, last = parse_ip(value), None
        if first is None:
            return iter(()), _("%(value)s is not an IP address, like 192.168.0.1.", value=value)
        if field == 'vpn_ip':
            ranges = self.env['ems.equipment.vpn_range'].search([('audience', '=', self.audience)])
            inside = ranges.filtered(lambda vpn_range: parse_ip(vpn_range.ip_from) <= first <= parse_ip(vpn_range.ip_to))
            if ranges and not inside:
                return iter(()), _("The VPN address %(address)s is not in the ranges of \"%(audience)s\".", address=value, audience=dict(
                    self._fields['audience']._description_selection(self.env))[self.audience])
            last = parse_ip(inside[:1].ip_to)
        return self._ems_free(field, first, last), False

    @api.depends('equipment_ids', 'audience', 'first_vpn', 'first_lan')
    def _compute_line_ids(self):
        for wizard in self:
            wizard.line_ids = [(5, 0, 0)]
            wizard.warning = False
            if not wizard.audience:
                continue
            vpns, wrong_vpn = wizard._ems_addresses('vpn_ip', wizard.first_vpn)
            lans, wrong_lan = wizard._ems_addresses('lan_ip', wizard.first_lan)
            wizard.warning = wrong_vpn or wrong_lan
            if not wizard.warning:
                equipments = wizard.equipment_ids._origin.sorted(lambda equipment: equipment.serial or equipment.code)
                wizard.line_ids = [(0, 0, wizard._ems_line_values(equipment, vpns, lans)) for equipment in equipments]

    def _ems_line_values(self, equipment, vpns, lans):
        values = {'equipment_id': equipment.id, 'vpn_ip': equipment.vpn_ip, 'lan_ip': equipment.lan_ip}
        if equipment.state == 'retired':
            return {**values, 'problem': _("It is retired.")}
        if equipment.audience and equipment.audience != self.audience:
            return {**values, 'problem': _("It is for others: change it first on its form.")}
        lacking = []
        for name, first, addresses in (('vpn_ip', self.first_vpn, vpns), ('lan_ip', self.first_lan, lans)):
            if first and not values[name]:
                values[name] = next(addresses, False)
                values['given'] = values.get('given') or bool(values[name])
                if not values[name]:
                    lacking.append(_("There are no free addresses left in the range."))
        return {**values, 'problem': " ".join(lacking)}

    def action_confirm(self):
        self.ensure_one()
        lines = self.line_ids.filtered('given')
        if self.warning or not lines:
            raise UserError(self.warning or _("There is no address to give."))
        for line in lines:
            line.equipment_id.write({'audience': self.audience, 'vpn_ip': line.vpn_ip, 'lan_ip': line.lan_ip})
        return lines.equipment_id._ems_state_notification(_("Addresses given"))


class EmsEquipmentAddressWizardLine(models.TransientModel):
    _name = 'ems.equipment.address_wizard.line'
    _description = "Laptop and the addresses it is given"

    wizard_id = fields.Many2one(comodel_name='ems.equipment.address_wizard', required=True, ondelete='cascade')
    equipment_id = fields.Many2one(string="Equipment", comodel_name='ems.equipment', required=True, ondelete='cascade')
    vpn_ip = fields.Char(string="VPN address")
    lan_ip = fields.Char(string="WiFi IP address")
    given = fields.Boolean(string="Given")
    problem = fields.Char(string="Remarks")


class EmsEquipmentScanWizard(models.TransientModel):
    """Read a label: opens the equipment it belongs to."""
    _name = 'ems.equipment.scan_wizard'
    _description = "Read an equipment label"
    _inherit = ['ems.equipment.scan_mixin']
    _ems_one_label = True

    def ems_scan(self, code):
        Equipment = self.env['ems.equipment']
        equipment = Equipment._ems_find_by_label(code)
        if equipment:
            return {**equipment._ems_open_form(), 'photo_for': equipment.id if equipment.has_access('write') else False}
        serial = Equipment._ems_suggested_serial(code)
        if not serial:
            return {'type': 'warning', 'message': _("Nothing was read.")}
        return {'type': 'warning', 'message': _(
            "%(serial)s is not registered. New equipment is registered in Reception > Register equipment.", serial=serial)}
