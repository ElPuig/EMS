# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import api, fields, models, _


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

    def _ems_send_approved(self):
        """What changed after the draft is also noted in the evaluation's conversation."""
        super()._ems_send_approved()
        for minute in self.filtered("evaluation_id"):
            centre = minute.with_env(minute.env["res.company"]._ems_centre_env())
            changes = centre._ems_changes_since_draft()
            if changes:
                body = Markup("<p>%s</p>%s") % (
                    centre.env._("Changes made after the draft was sent:"), self.env["ems.base"].build_html_list(changes))
                minute.sudo().evaluation_id.message_post(
                    body=body, author_id=self.env.user.partner_id.id, subtype_xmlid="mail.mt_note")

