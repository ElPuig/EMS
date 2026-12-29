# -*- coding: utf-8 -*-

import ipaddress

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

AUDIENCES = [('student', "Students"), ('staff', "Teachers")]


def parse_ip(value):
    """The IPv4 address `value` holds, or None."""
    try:
        return ipaddress.IPv4Address((value or '').strip())
    except ValueError:
        return None


class EmsEquipmentVpnRange(models.Model):
    """The VPN addresses the TAC coordination keeps for the students' laptops and for the teachers'
    ones. EMS doesn't hand addresses out: it only refuses one that is not in the ranges of the
    laptop's audience. An audience without ranges accepts any address."""
    _name = 'ems.equipment.vpn_range'
    _description = "VPN address range of an audience"
    _order = 'audience, id'

    audience = fields.Selection(selection=AUDIENCES, string="For", required=True)
    ip_from = fields.Char(string="First address", required=True)
    ip_to = fields.Char(string="Last address", required=True)

    @api.depends('ip_from', 'ip_to')
    def _compute_display_name(self):
        for vpn_range in self:
            vpn_range.display_name = f"{vpn_range.ip_from or ''} - {vpn_range.ip_to or ''}"

    @api.constrains('audience', 'ip_from', 'ip_to')
    def _check_range(self):
        ranges = self.search([])
        for vpn_range in self:
            first, last = parse_ip(vpn_range.ip_from), parse_ip(vpn_range.ip_to)
            if first is None or last is None:
                raise ValidationError(_("The first and the last address must be IP addresses, like 10.0.0.1."))
            if first > last:
                raise ValidationError(_("The first address of a range cannot be after its last one."))
            for other in ranges - vpn_range:
                if first <= parse_ip(other.ip_to) and parse_ip(other.ip_from) <= last:
                    raise ValidationError(_(
                        "The range %(range)s overlaps with %(other)s.",
                        range=vpn_range.display_name, other=other.display_name))

    @api.model
    def _ems_allows(self, audience, address):
        """Whether `address` may be given to a laptop of `audience`."""
        ranges = self.sudo().search([('audience', '=', audience)])
        ip = parse_ip(address)
        return not ranges or any(parse_ip(r.ip_from) <= ip <= parse_ip(r.ip_to) for r in ranges)
