# -*- coding: utf-8 -*-

import json
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EmsEquipmentKeaWizard(models.TransientModel):
    """The address reservations Kea, the centre's DHCP server, lacks: with them each laptop always gets
    the same WiFi address, the one Ansible's file says. See docs/en/developers/equipment/kea_file.md."""
    _name = 'ems.equipment.kea_wizard'
    _description = "File with the address reservations for Kea"
    _inherit = ['ems.equipment.file_mixin']

    equipment_ids = fields.Many2many(
        string="Laptops", comodel_name='ems.equipment', default=lambda self: self.env['ems.equipment'].search(
            [('kea_state', 'in', ('missing', 'changed'))]))
    ready_ids = fields.Many2many(string="In the file", comodel_name='ems.equipment', compute='_compute_ready_ids')
    lacking_ids = fields.Many2many(string="Left out", comodel_name='ems.equipment', compute='_compute_ready_ids')
    changed_count = fields.Integer(string="Changed", compute='_compute_ready_ids')

    @api.depends('equipment_ids.kea_state', 'equipment_ids.mac', 'equipment_ids.lan_ip')
    def _compute_ready_ids(self):
        for wizard in self:
            # Retired, or without addresses of its own: it has no reservation.
            wanted = wizard.equipment_ids.filtered('kea_state')
            wizard.ready_ids = wanted.filtered(lambda equipment: equipment.mac and equipment.lan_ip)
            wizard.lacking_ids = wanted - wizard.ready_ids
            wizard.changed_count = len(wizard.ready_ids.filtered(lambda equipment: equipment.kea_state == 'changed'))

    def action_download(self):
        self.ensure_one()
        if not self.ready_ids:
            raise UserError(_("There is no laptop to put in the file."))
        content = json.dumps([self._ems_reservation(equipment) for equipment in self.ready_ids], indent=2)
        self.ready_ids._ems_in_kea_file()
        return self._ems_download(content + '\n', 'kea', 'json')

    @api.model
    def _ems_reservation(self, equipment):
        """One element of `reservations`, as Kea's manual gives it ("Host Reservations in DHCPv4")."""
        return {
            'hw-address': equipment.mac.lower(),
            'ip-address': equipment.lan_ip,
            # Only to tell them apart in Kea: a host name has no other characters.
            'hostname': re.sub(r'[^A-Za-z0-9-]', '-', equipment.serial or equipment.code),
        }
