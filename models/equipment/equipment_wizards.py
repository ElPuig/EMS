# -*- coding: utf-8 -*-

from odoo import _, fields, models

from .equipment import RETIRE_REASONS


class EmsEquipmentRetireWizard(models.TransientModel):
    _name = 'ems.equipment.retire_wizard'
    _description = "Retire equipment"

    equipment_ids = fields.Many2many(string="Equipment", comodel_name='ems.equipment', required=True)
    date = fields.Date(string="Date", required=True, default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    reason = fields.Selection(selection=RETIRE_REASONS, string="Reason", required=True)
    note = fields.Text(string="Details")

    def action_confirm(self):
        self.ensure_one()
        self.equipment_ids._ems_retire(self.reason, self.date, self.note)
        return {'type': 'ir.actions.act_window_close'}


class EmsEquipmentScanWizard(models.TransientModel):
    """Read a label: opens the equipment it belongs to, or its registration when it is new."""
    _name = 'ems.equipment.scan_wizard'
    _description = "Read an equipment label"

    def ems_scan(self, code):
        Equipment = self.env['ems.equipment']
        equipment = Equipment._ems_find_by_label(code)
        if equipment:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'ems.equipment', 'res_id': equipment.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
        serial = Equipment._ems_suggested_serial(code)
        if not serial:
            return {'type': 'warning', 'message': _("Nothing was read.")}
        if not Equipment.has_access('create'):
            return {'type': 'warning', 'message': _("%(serial)s is not registered.", serial=serial)}
        return Equipment._ems_register_action(serial)
