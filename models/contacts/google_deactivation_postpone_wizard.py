# -*- coding: utf-8 -*-
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..shared.google_workspace_mixin import GW_DEACTIVATION_DELAY_DAYS


class EmsGoogleDeactivationPostponeWizard(models.TransientModel):
    """"Postpone deactivation", from a student's Actions dropdown (issue #1013): moves the
    scheduled suspension of their corporate account to a later date, by default the grace period
    again. There is no way to keep it for good: postponing as often as needed is."""
    _name = 'ems.google_deactivation_postpone_wizard'
    _description = "Postpone a Google account deactivation"

    partner_id = fields.Many2one(string="Student", comodel_name='res.partner', required=True, readonly=True)
    current_date = fields.Date(string="Scheduled deactivation", related='partner_id.google_ws_deactivation_date')
    new_date = fields.Date(string="New deactivation date", required=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        partner = self.env['res.partner'].browse(values.get('partner_id'))
        if 'new_date' in fields_list and partner.google_ws_deactivation_date:
            values['new_date'] = partner.google_ws_deactivation_date + relativedelta(days=GW_DEACTIVATION_DELAY_DAYS)
        return values

    @api.constrains('new_date')
    def _check_new_date(self):
        for wizard in self:
            if wizard.current_date and wizard.new_date <= wizard.current_date:
                raise ValidationError(_("The new date must be later than the scheduled deactivation."))

    def action_confirm(self):
        self.ensure_one()
        if not self.partner_id.google_ws_deactivation_date:
            raise UserError(_("This student's Google account has no deactivation scheduled."))
        self.partner_id._gw_postpone_deactivation(self.new_date)
        return {'type': 'ir.actions.act_window_close'}
