# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .equipment import AT_CENTRE


class EmsEquipmentCount(models.Model):
    """Calling the roll of a place: the labels of what is there are read one by one and EMS says what
    is missing, what belongs somewhere else and what nobody had registered. Finishing it moves each
    piece of equipment to where it was found and stamps the day it was seen."""
    _name = 'ems.equipment.count'
    _description = "Equipment count of a place"
    _inherit = ['ems.equipment.scan_mixin']
    _order = 'date desc, id desc'

    space_id = fields.Many2one(string="Place", comodel_name='ems.space', required=True, index=True, ondelete='restrict')
    date = fields.Date(string="Date", required=True, readonly=True, copy=False,
                       default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    user_id = fields.Many2one(string="Counted by", comodel_name='res.users', required=True, readonly=True, copy=False,
                              default=lambda self: self.env.user, ondelete='restrict')
    state = fields.Selection(selection=[('draft', "In progress"), ('done', "Finished")], string="State",
                             default='draft', required=True, readonly=True, copy=False)
    line_ids = fields.One2many(string="Read", comodel_name='ems.equipment.count.line', inverse_name='count_id', copy=False)
    pending_ids = fields.Many2many(string="Not read yet", comodel_name='ems.equipment', compute='_compute_pending_ids')
    read_count = fields.Integer(string="Labels read", compute='_compute_totals')
    missing_count = fields.Integer(string="Missing", compute='_compute_totals')
    issue_count = fields.Integer(string="From elsewhere or unknown", compute='_compute_totals')

    @api.depends('space_id', 'date')
    def _compute_display_name(self):
        for count in self:
            count.display_name = f"{count.space_id.display_name or ''} - {fields.Date.to_string(count.date) or ''}"

    @api.depends('space_id', 'state', 'line_ids.equipment_id')
    def _compute_pending_ids(self):
        Equipment = self.env['ems.equipment']
        for count in self:
            if count.state != 'draft' or not count.space_id:
                count.pending_ids = False
                continue
            count.pending_ids = Equipment.search(
                self._ems_expected_domain(count.space_id) + [('id', 'not in', count.line_ids.equipment_id.ids)])

    @api.depends('line_ids.result')
    def _compute_totals(self):
        for count in self:
            results = count.line_ids.mapped('result')
            count.missing_count = results.count('missing')
            count.read_count = len(results) - count.missing_count
            count.issue_count = count.read_count - results.count('found')

    @api.model
    def _ems_expected_domain(self, space):
        """What should be in `space`."""
        return [('space_id', '=', space.id), ('state', 'in', AT_CENTRE)]

    def write(self, vals):
        if not self.env.su and ({'state', 'date', 'user_id'} & vals.keys() or self.filtered(lambda c: c.state == 'done')):
            raise UserError(_("A finished count cannot be changed."))
        if 'space_id' in vals and self.line_ids:
            raise UserError(_("The place cannot be changed once something has been read: start another count."))
        return super().write(vals)

    def ems_scan(self, code):
        """A label read by the scanner widget (static/src/js/backend/equipment_scan.js), which shows
        the returned message and reloads the form."""
        self.ensure_one()
        self.check_access('write')
        if self.state == 'done':
            raise UserError(_("A finished count cannot be changed."))
        Equipment = self.env['ems.equipment']
        equipment = Equipment._ems_find_by_label(code)
        serial = equipment.serial or equipment.code or Equipment._ems_suggested_serial(code)
        if not serial:
            return {'type': 'warning', 'message': _("Nothing was read.")}
        if self.line_ids.filtered(lambda line: line.serial == serial):
            return {'type': 'info', 'message': _("%(serial)s had already been read.", serial=serial)}
        line = self.env['ems.equipment.count.line'].sudo().create({
            'count_id': self.id, 'serial': serial, 'equipment_id': equipment.id,
            'result': self._ems_result(equipment), 'previous_space_id': equipment.space_id.id})
        messages = {
            'found': ('success', _("%(equipment)s: right place.", equipment=equipment.display_name)),
            'moved': ('warning', _("%(equipment)s belongs somewhere else: it moves here when you finish.",
                                   equipment=equipment.display_name)),
            'lent': ('warning', _("%(equipment)s is lent to %(borrower)s: register its return.",
                                  equipment=equipment.display_name, borrower=equipment.borrower_name)),
            'retired': ('danger', _("%(equipment)s is retired!", equipment=equipment.display_name)),
            'unknown': ('warning', _("%(serial)s is not registered.", serial=serial)),
        }
        kind, message = messages[line.result]
        return {'type': kind, 'message': message}

    def _ems_result(self, equipment):
        if not equipment:
            return 'unknown'
        if equipment.state == 'retired':
            return 'retired'
        if equipment.state == 'lent':
            return 'lent'
        return 'found' if equipment.space_id == self.space_id else 'moved'

    def action_finish(self):
        """Closes the count: what was read is here and has been seen today, what was not is listed as
        missing (nothing is retired by itself)."""
        for count in self:
            count.check_access('write')
            if count.state == 'done':
                raise UserError(_("A finished count cannot be changed."))
            here = count.line_ids.filtered(lambda line: line.result in ('found', 'moved')).equipment_id
            missing = count.pending_ids
            here.write({'space_id': count.space_id.id, 'last_check_date': count.date})
            self.env['ems.equipment.count.line'].sudo().create([{
                'count_id': count.id, 'serial': equipment.serial or equipment.code, 'equipment_id': equipment.id,
                'result': 'missing', 'previous_space_id': count.space_id.id} for equipment in missing])
            count.sudo().state = 'done'


class EmsEquipmentCountLine(models.Model):
    _name = 'ems.equipment.count.line'
    _description = "Label read in an equipment count"
    _order = 'id desc'
    _sql_constraints = [('unique_serial', 'unique(count_id, serial)', "This label had already been read.")]

    count_id = fields.Many2one(string="Count", comodel_name='ems.equipment.count', required=True, index=True, ondelete='cascade')
    serial = fields.Char(string="Serial number", required=True, readonly=True)
    equipment_id = fields.Many2one(string="Equipment", comodel_name='ems.equipment', readonly=True, index=True, ondelete='cascade')
    previous_space_id = fields.Many2one(string="Where it was registered", comodel_name='ems.space', readonly=True, ondelete='set null')
    result = fields.Selection(
        selection=[('found', "Right place"), ('moved', "From another place"), ('unknown', "Not registered"),
                   ('lent', "Lent"), ('retired', "Retired"), ('missing', "Missing")],
        string="Result", required=True, readonly=True)

    def unlink(self):
        if not self.env.su and self.count_id.filtered(lambda count: count.state == 'done'):
            raise UserError(_("A finished count cannot be changed."))
        return super().unlink()

    def action_register(self):
        """Registers what the count found and nobody had: its form, already filled in."""
        self.ensure_one()
        return self.env['ems.equipment']._ems_register_action(
            self.serial, self.count_id.space_id)
