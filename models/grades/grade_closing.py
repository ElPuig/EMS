# -*- coding: utf-8 -*-

"""Closing the 3rd evaluation (issue #936): every learning outcome of every student has a definitive
grade by then, so that the module's grade can be computed. Only the work placement may stay pending."""

from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL

from .grade_evaluation import capped_lines
from .grade_subject import CLOSING_ROUND, NOT_EVALUATED_DOMAIN, STATE_ORDER


class EmsGradeOutcomeLine(models.Model):
    _inherit = "ems.grade_outcome_line"

    group_id = fields.Many2one(string="Group", related="grade_subject_id.group_id")
    teacher_names = fields.Char(string="Teachers' names", related="grade_subject_id.teacher_names")
    # Searched in the database: closing the whole centre looks at every grade of the evaluation.
    closing_gap = fields.Selection(string="What is missing", selection=[("ungraded", "Not graded"), ("orientative", "Orientative grade")],
                                   compute="_compute_closing_gap", search="_search_closing_gap",
                                   help="What stops the 3rd evaluation from being finalised.")

    @api.depends("is_scored", "is_provisional", "grade_subject_id.round", "grade_subject_id.active",
                 "grade_subject_id.grade_subject_line_ids.is_convalidated",
                 "grade_subject_id.grade_subject_line_ids.convalidation_requested")
    def _compute_closing_gap(self):
        candidates = self.filtered(lambda line: line.grade_subject_id.round == CLOSING_ROUND and line.grade_subject_id.active
                                   and (not line.is_scored or line.is_provisional))
        # sudo: whether a student is evaluated does not depend on who looks.
        not_evaluated = {(line.grade_subject_id.id, line.student_id.id) for line in self.env["ems.grade_subject_line"].sudo().search(
            [("grade_subject_id", "in", candidates.grade_subject_id.ids), *NOT_EVALUATED_DOMAIN])} if candidates else set()
        candidate_ids = set(candidates._ids)
        for line in self:
            if line.id not in candidate_ids or (line.grade_subject_id.id, line.student_id.id) in not_evaluated:
                line.closing_gap = False
            else:
                line.closing_gap = "orientative" if line.is_scored else "ungraded"

    def _search_closing_gap(self, operator, value):
        values = {item or False for item in (value if isinstance(value, (list, tuple, set)) else [value])}
        kinds = {"ungraded", "orientative"}
        wanted = {kind for kind in (*kinds, False) if (kind in values) == (operator in ("=", "in"))}
        if False in wanted:
            return [("id", "not in", self._ems_closing_gap_query(kinds - wanted))]
        return [("id", "in", self._ems_closing_gap_query(wanted))]

    def _ems_closing_gap_query(self, kinds):
        """The ids of the lines with these gaps. The student's subject line, which says whether they are
        evaluated at all, has no relation with the outcome's: hence the SQL."""
        self.env["ems.grade_outcome_line"].flush_model(["grade_subject_id", "student_id", "is_scored", "is_provisional"])
        self.env["ems.grade_subject"].flush_model(["round", "active"])
        self.env["ems.grade_subject_line"].flush_model(["grade_subject_id", "student_id", "is_convalidated", "convalidation_requested"])
        return SQL("""(
            SELECT line.id
              FROM ems_grade_outcome_line line
              JOIN ems_grade_subject session ON session.id = line.grade_subject_id
             WHERE session.round = %(round)s AND session.active
               AND ((%(ungraded)s AND line.is_scored IS NOT TRUE) OR (%(orientative)s AND line.is_scored AND line.is_provisional))
               AND NOT EXISTS (
                   SELECT 1 FROM ems_grade_subject_line subject
                    WHERE subject.grade_subject_id = line.grade_subject_id AND subject.student_id = line.student_id
                      AND (subject.is_convalidated OR subject.convalidation_requested)))""",
                   round=CLOSING_ROUND, ungraded="ungraded" in kinds, orientative="orientative" in kinds)

    def _ems_must_stay_graded(self):
        """Whether these are grades of a finalised 3rd evaluation, which cannot be left empty."""
        return any(line.grade_subject_id.round == CLOSING_ROUND and line.grade_subject_id.state == "final" for line in self)

    def write(self, vals):
        if not self.env.su and not vals.get("is_scored", True) and not vals.get("is_pdac") and self._ems_must_stay_graded():
            raise UserError(_("The 3rd evaluation is finalised: its grades can be corrected, but not left empty."))
        return super().write(vals)

    def action_open_session(self):
        """The subject's session, where the grade is typed (the list's rows open it)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.grade_subject_id.display_name,
            "res_model": "ems.grade_subject",
            "res_id": self.grade_subject_id.id,
            "views": [(self.env.ref("ems.view_grade_subject_form").id, "form")],
        }


class EmsGradeEvaluation(models.Model):
    _inherit = "ems.grade_evaluation"

    def write(self, vals):
        if vals.get("allow_provisional") and not self.env.su and any(
                evaluation.round == CLOSING_ROUND and vals.get("state", evaluation.state) == "final" for evaluation in self):
            raise UserError(_("The grades of a finalised 3rd evaluation are definitive: orientative grades cannot be allowed in it."))
        return super().write(vals)

    def _ems_state_changed(self, before, new_state):
        super()._ems_state_changed(before, new_state)
        if new_state == "final" and not self.env.su:
            # Nothing is orientative by now; nor can it be from now on.
            self.sudo().filtered(lambda evaluation: evaluation.round == CLOSING_ROUND and evaluation.allow_provisional
                                 ).write({"allow_provisional": False})

    def _ems_check_state_change(self, new_state):
        super()._ems_check_state_change(new_state)
        if new_state != "final":
            return
        lines = self.filtered(lambda evaluation: evaluation.state != "final")._ems_closing_gap_lines()
        if lines:
            raise UserError(_("The 3rd evaluation is finalised with a definitive grade in every learning outcome (0 if needed). "
                              "These groups have grades missing or orientative:\n%(groups)s\n\n"
                              "\"Modify evaluation\" shows them one by one.", groups=capped_lines(lines)))

    def _ems_closing_gap_domain(self, orientative=True):
        """The grades that stop these evaluations from being finalised: the ones missing and, unless
        they are about to become definitive, the orientative ones."""
        return [("grade_subject_id.evaluation_id", "in", self.filtered(lambda evaluation: evaluation.round == CLOSING_ROUND).ids),
                ("closing_gap", "!=", False) if orientative else ("closing_gap", "=", "ungraded")]

    def _ems_closing_gap_lines(self, orientative=True):
        """_ems_closing_gap_domain() as text, one line per group: "SMX2A: 3 without a grade, 1
        orientative (M01, M02)". One query for every group."""
        if CLOSING_ROUND not in self.mapped("round"):
            return []
        missing, marked, subjects = defaultdict(int), defaultdict(int), defaultdict(set)
        # sudo: what is missing does not depend on who closes it.
        for session, is_scored, count in self.env["ems.grade_outcome_line"].sudo()._read_group(
                self._ems_closing_gap_domain(orientative), ["grade_subject_id", "is_scored"], ["__count"]):
            group = session.group_id.name
            (marked if is_scored else missing)[group] += count
            subjects[group].add(session.subject_id.acronym or session.subject_id.name)
        lines = []
        for group in sorted(subjects):
            counts = ([_("%(count)s without a grade", count=missing[group])] if missing[group] else []) \
                + ([_("%(count)s orientative", count=marked[group])] if marked[group] else [])
            lines.append(f"{group}: {', '.join(counts)} ({', '.join(sorted(subjects[group]))})")
        return lines


class EmsGradeEvaluationStateWizard(models.TransientModel):
    _inherit = "ems.grade_evaluation_state_wizard"

    # From the board on, not only when finalising: once published, only an administrator grades.
    closing_warning = fields.Text(string="Grades missing to finalise", compute="_compute_closing_warning",
                                  help="Grades missing or orientative in the 3rd evaluation, which cannot be finalised with them.")

    @api.depends("target_state", "provisional", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_closing_warning(self):
        for wizard in self:
            lines = wizard._ems_evaluations_to_close()._ems_closing_gap_lines(wizard.provisional != "forbid")
            wizard.closing_warning = capped_lines(lines) or False

    def _ems_evaluations_to_close(self):
        """The 3rd evaluations this wizard moves forward."""
        self.ensure_one()
        return self._evaluations_to_move().filtered(
            lambda evaluation: evaluation.round == CLOSING_ROUND
            and STATE_ORDER.index(evaluation.state) < STATE_ORDER.index(self.target_state))

    def action_show_closing_gaps(self):
        """The grades behind the warning, one by one: the native list, paged and grouped by the server."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("ems.action_grade_closing_gap")
        return {**action, "domain": self._ems_evaluations_to_close()._ems_closing_gap_domain(self.provisional != "forbid")}
