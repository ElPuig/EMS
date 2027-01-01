# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class EmsPlanningOutcome(models.Model):
    _name = "ems.planning_outcome"
    _description = "Teaching planning outcome ponderation"

    planning_id = fields.Many2one(string="Planning", comodel_name="ems.planning", required=True, ondelete='cascade', index=True)
    outcome_id = fields.Many2one(string="Outcome", comodel_name="ems.outcome", required=True)
    ponderation = fields.Float(string="Ponderation (%)", required=True)
    valid_outcome_ids = fields.One2many('ems.outcome', related='planning_id.subject_id.outcome_ids', store=False)

    @api.model_create_multi
    def create(self, vals_list):
        planning_outcomes = super().create(vals_list)
        planning_outcomes.planning_id._ems_refresh_grade_weights()
        return planning_outcomes

    def write(self, vals):
        plannings = self.planning_id
        result = super().write(vals)
        (plannings | self.planning_id)._ems_refresh_grade_weights()
        return result

    def unlink(self):
        plannings = self.planning_id
        result = super().unlink()
        plannings._ems_refresh_grade_weights()
        return result

    @api.constrains("ponderation")
    def check_ponderation(self):
        for outcome_line in self:
            if outcome_line.ponderation < 0 or outcome_line.ponderation > 100:
                raise ValidationError(_("The ponderation value must be within the range [0,100]."))
