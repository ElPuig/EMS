# -*- coding: utf-8 -*-

from odoo import api, fields, models


class EmsMinute(models.Model):
    """The evaluation a board minute belongs to (issue #958). The link is lost, and the minute kept,
    when the course change removes the evaluations."""
    _inherit = "ems.minute"

    evaluation_id = fields.Many2one(string="Evaluation (record)", comodel_name="ems.grade_evaluation", ondelete="set null",
                                    index=True, readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        minutes = super().create(vals_list)
        rounds = [minute.grade_round for minute in minutes if minute.grade_round]
        self.env["ems.grade_evaluation"]._ems_sync(rounds)
        return minutes
