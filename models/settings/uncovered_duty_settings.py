# -*- coding: utf-8 -*-

from odoo import api, fields, models

WARN_FIELDS = ('ems_uncovered_warn_manager', 'ems_uncovered_warn_chiefs')


class EmsUncoveredDutySettings(models.TransientModel):
    """Issue #1030: Settings > Guard Duty Board Settings > Who is warned in each area. The areas of
    the guard duty board as one list. A wizard, like the student walkout levels: whoever enters
    Settings (base.group_system, the only one with access to it) changes only these two fields of the
    areas, without write access to the departments."""
    _name = 'ems.uncovered_duty_settings'
    _description = "Who is warned about uncovered classes and guard duties in each area"

    line_ids = fields.One2many(string="Areas", comodel_name='ems.uncovered_duty_settings.line', inverse_name='wizard_id',
                               default=lambda self: self._default_line_ids())

    @api.model
    def _default_line_ids(self):
        return [(0, 0, {'area_id': area.id, **{name: area[name] for name in WARN_FIELDS}})
                for area in self.env['ems.course']._get_guard_duty_board_area_records()]

    def action_save(self):
        self.ensure_one()
        for line in self.line_ids:
            line.area_id.sudo().write({name: line[name] for name in WARN_FIELDS})
        return {'type': 'ir.actions.act_window_close'}


class EmsUncoveredDutySettingsLine(models.TransientModel):
    _name = 'ems.uncovered_duty_settings.line'
    _description = "Who is warned about uncovered classes and guard duties in an area"

    wizard_id = fields.Many2one(comodel_name='ems.uncovered_duty_settings', required=True, ondelete='cascade')
    area_id = fields.Many2one(string="Area", comodel_name='hr.department', required=True, readonly=True, ondelete='cascade')
    manager_id = fields.Many2one(string="Area Manager", related='area_id.manager_id')
    ems_uncovered_warn_manager = fields.Boolean(string="Warn the Head of Studies or Deputy")
    ems_uncovered_warn_chiefs = fields.Boolean(string="Warn the Department and Seminar Chiefs")
