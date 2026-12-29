# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .convalidation import CONVALIDATED_GRADE, GRADE_TYPE_HELP, GRADE_TYPES


class EmsConvalidationGrantWizard(models.TransientModel):
    _name = 'ems.convalidation.grant_wizard'
    _description = "The Head of Studies convalidates a subject of a request, with its grade or without one."

    line_id = fields.Many2one(string="Subject", comodel_name='ems.convalidation.line', required=True,
                              ondelete='cascade')
    grade = fields.Integer(string="Grade", default=CONVALIDATED_GRADE,
                           help="The grade the previous studies hold, from 5 to 10.")
    mode = fields.Selection(string="Mode", required=True, default='grade', selection=GRADE_TYPES,
                            help=GRADE_TYPE_HELP)
    # Only a subject whose teaching plan has a work placement can leave it pending (issue #1079).
    available_modes = fields.Json(compute='_compute_available_modes')
    outcome_line_ids = fields.One2many(string="Learning outcomes", comodel_name='ems.convalidation.grant_wizard.outcome',
                                       inverse_name='wizard_id', compute='_compute_outcome_line_ids', store=True,
                                       readonly=False)
    centre_grade = fields.Integer(string="Centre grade", compute='_compute_centre_grade',
                                  help="What the learning outcomes' grades yield with the teaching plan's weights.")

    @api.depends('line_id')
    def _compute_available_modes(self):
        for wizard in self:
            has_placement = bool(wizard.line_id and wizard.line_id._ems_planning().external_ponderation)
            wizard.available_modes = [mode for mode, _label in GRADE_TYPES if mode != 'em_pending' or has_placement]

    @api.depends('line_id')
    def _compute_outcome_line_ids(self):
        """One row per learning outcome of the teaching plan, blank unless the subject was already
        graded this way."""
        for wizard in self:
            grades = {outcome.outcome_id: str(outcome.grade) for outcome in wizard.line_id.outcome_ids}
            planned = wizard.line_id._ems_planning().planning_outcome_ids if wizard.line_id else []
            wizard.outcome_line_ids = [(5, 0, 0)] + [(0, 0, {
                'outcome_id': outcome.outcome_id.id,
                'weight': outcome.ponderation,
                'grade': grades.get(outcome.outcome_id, False),
            }) for outcome in planned]

    @api.depends('outcome_line_ids.grade', 'outcome_line_ids.weight')
    def _compute_centre_grade(self):
        for wizard in self:
            wizard.centre_grade = self.env['ems.grade_subject_line']._internal_from_outcomes(
                [(int(outcome.grade), outcome.weight) for outcome in wizard.outcome_line_ids if outcome.grade])

    def action_grant(self):
        """A grade out of range is refused by the line itself, leaving the dialog open."""
        self.ensure_one()
        if self.mode == 'em_pending':
            missing = self.outcome_line_ids.filtered(lambda outcome: not outcome.grade)
            if missing:
                raise UserError(_("Enter the grade of every learning outcome. Missing: %s")
                                % ", ".join(missing.outcome_id.mapped('acronym')))
            self.line_id._ems_grant_em_pending(
                {outcome.outcome_id: int(outcome.grade) for outcome in self.outcome_line_ids})
            return {'type': 'ir.actions.act_window_close'}
        vals = {'state': 'granted', 'grade_type': self.mode}
        if self.mode != 'without_grade':
            vals['grade'] = self.grade if self.mode == 'grade' else CONVALIDATED_GRADE
        self.line_id.write(vals)
        return {'type': 'ir.actions.act_window_close'}


class EmsConvalidationGrantWizardOutcome(models.TransientModel):
    _name = 'ems.convalidation.grant_wizard.outcome'
    _description = "Convalidate dialog: the grade of one learning outcome."
    _order = 'outcome_id'

    wizard_id = fields.Many2one(comodel_name='ems.convalidation.grant_wizard', required=True, ondelete='cascade')
    outcome_id = fields.Many2one(string="Learning outcome", comodel_name='ems.outcome', required=True,
                                 ondelete='cascade')
    weight = fields.Float(string="Weight (%)")
    # A selection, not a number: blank until somebody chooses, and never out of range.
    grade = fields.Selection(string="Grade", selection=[
        (str(grade), str(grade)) for grade in range(CONVALIDATED_GRADE, 11)])
