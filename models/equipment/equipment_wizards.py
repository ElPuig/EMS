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
    replacement_id = fields.Many2one(
        string="Replaced by", comodel_name='ems.equipment', ondelete='cascade',
        domain="[('state', '!=', 'retired'), ('id', 'not in', equipment_ids)]",
        help="The one received in its place, if it is already registered.")

    def action_confirm(self):
        self.ensure_one()
        self.equipment_ids._ems_retire(
            self.reason, self.date, self.note, self.reason == 'replaced' and len(self.equipment_ids) == 1 and self.replacement_id)
        return {'type': 'ir.actions.act_window_close'}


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
