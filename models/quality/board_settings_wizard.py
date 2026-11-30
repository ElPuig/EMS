# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class EmsBoardSettingsWizard(models.TransientModel):
    """The evaluation boards' settings the Head of Studies keeps (issue #881): the share of a
    course's hours a student must pass for the extraordinary evaluation board to propose that they
    promote. Stored on the company; this dialog is how the Head of Studies reaches it, since the
    general Settings are the administrators' alone."""
    _name = "ems.board_settings_wizard"
    _description = "Evaluation board settings."

    promotion_rate = fields.Integer(string="Hours passed to promote (%)", required=True,
                                    default=lambda self: self.env.company.ems_board_promotion_rate,
                                    help="The extraordinary evaluation board proposes that a student of a course other than the "
                                         "study's last one promotes when the hours of the modules they passed reach this share "
                                         "of the hours of their modules, and that they repeat otherwise.")

    @api.constrains("promotion_rate")
    def _check_promotion_rate(self):
        for wizard in self:
            if not 0 <= wizard.promotion_rate <= 100:
                raise ValidationError(_("The percentage must be between 0 and 100."))

    def action_save(self):
        self.ensure_one()
        if not self.env["ems.grade_session"]._ems_user_manages_sessions():
            raise AccessError(_("Only the Head of Studies or an administrator can change the evaluation board settings."))
        self.env.company.sudo().ems_board_promotion_rate = self.promotion_rate
        return {"type": "ir.actions.act_window_close"}
