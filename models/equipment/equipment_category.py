# -*- coding: utf-8 -*-

from odoo import fields, models


class EmsEquipmentCategory(models.Model):
    _name = 'ems.equipment.category'
    _description = "Equipment category: laptops, and whatever else the centre keeps track of one by one."
    _inherit = ['ems.in_use_guard.mixin']
    _order = 'sequence, name'
    _sql_constraints = [('unique_name', 'unique(name)', "There is already a category with this name.")]

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(string="Active", default=True)
    serial_required = fields.Boolean(
        string="Has a serial number", default=True,
        help="Untick it for things without a serial number (keys...): they are identified by a code of the "
             "centre's own, printed on a label.")
    network_required = fields.Boolean(
        string="Needs VPN and WiFi addresses",
        help="It cannot be lent until its addresses are written.")
