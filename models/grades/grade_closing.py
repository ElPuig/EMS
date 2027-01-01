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
                 "grade_subject_id.grade_subject_line_ids.convalidation_requested", "grade_subject_id.group_id",
                 "grade_subject_id.subject_id", "student_id.enrollment_ids.active", "student_id.enrollment_ids.group_id",
                 "student_id.enrollment_ids.subject_id")
    def _compute_closing_gap(self):
        """Only the students enrolled in the module with the session's group count: whoever left it after the
        board keeps the rows, which stop nothing."""
        candidates = self.filtered(lambda line: line.grade_subject_id.round == CLOSING_ROUND and line.grade_subject_id.active
                                   and (not line.is_scored or line.is_provisional))
        # sudo: whether a student is evaluated does not depend on who looks.
        not_evaluated = {(line.grade_subject_id.id, line.student_id.id) for line in self.env["ems.grade_subject_line"].sudo().search(
            [("grade_subject_id", "in", candidates.grade_subject_id.ids), *NOT_EVALUATED_DOMAIN])} if candidates else set()
        sessions = candidates.grade_subject_id
        enrolled = {(enrollment.student_id, enrollment.group_id, enrollment.subject_id) for enrollment in self.env["ems.enrollment"].sudo().search([
            ("student_id", "in", candidates.student_id.ids), ("group_id", "in", sessions.group_id.ids),
            ("subject_id", "in", sessions.subject_id.ids)])} if candidates else set()
        candidate_ids = set(candidates._ids)
        for line in self:
            session = line.grade_subject_id
            if line.id not in candidate_ids or (session.id, line.student_id.id) in not_evaluated \
                    or (line.student_id, session.group_id, session.subject_id) not in enrolled:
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
        """The ids of the lines with these gaps. The student's subject line and their enrollment, which say
        whether they are evaluated at all, have no relation with the outcome's: hence the SQL."""
        self.env["ems.grade_outcome_line"].flush_model(["grade_subject_id", "student_id", "is_scored", "is_provisional"])
        self.env["ems.grade_subject"].flush_model(["round", "active", "group_id", "subject_id"])
        self.env["ems.enrollment"].flush_model(["student_id", "group_id", "subject_id", "active"])
        self.env["ems.grade_subject_line"].flush_model(["grade_subject_id", "student_id", "is_convalidated", "convalidation_requested"])
        # MATERIALIZED: who is evaluated is worked out once for the whole search. Left to the planner, it
        # looked it up grade by grade: 20 times slower over the whole centre.
        return SQL("""(
            WITH not_evaluated AS MATERIALIZED (
                SELECT grade_subject_id, student_id FROM ems_grade_subject_line WHERE is_convalidated OR convalidation_requested
            ), evaluated AS MATERIALIZED (
                SELECT session.id AS session_id, enrollment.student_id
                  FROM ems_grade_subject session
                  JOIN ems_enrollment enrollment ON enrollment.group_id = session.group_id
                       AND enrollment.subject_id = session.subject_id AND enrollment.active
                 WHERE session.round = %(round)s AND session.active
                   AND NOT EXISTS (SELECT 1 FROM not_evaluated
                                    WHERE not_evaluated.grade_subject_id = session.id AND not_evaluated.student_id = enrollment.student_id))
            SELECT line.id
              FROM ems_grade_outcome_line line
              JOIN evaluated ON evaluated.session_id = line.grade_subject_id AND evaluated.student_id = line.student_id
             WHERE (%(ungraded)s AND line.is_scored IS NOT TRUE)
                OR (%(orientative)s AND line.is_scored AND line.is_provisional))""",
                   round=CLOSING_ROUND, ungraded="ungraded" in kinds, orientative="orientative" in kinds)

    @api.model
    def _ems_closing_gap_lines(self, domain):
        """The missing grades of `domain` the user may read, as text, one line per group: "SMX2A: 3 without
        a grade, 1 orientative (M01, M02)". One query for every group."""
        missing, marked, subjects = defaultdict(int), defaultdict(int), defaultdict(set)
        for session, is_scored, count in self._read_group(domain, ["grade_subject_id", "is_scored"], ["__count"]):
            session = session.sudo()  # a tutor reads the grades of their student, not the other group's session
            group = session.group_id.name
            (marked if is_scored else missing)[group] += count
            subjects[group].add(session.subject_id.acronym or session.subject_id.name)
        lines = []
        for group in sorted(subjects):
            counts = ([_("%(count)s without a grade", count=missing[group])] if missing[group] else []) \
                + ([_("%(count)s orientative", count=marked[group])] if marked[group] else [])
            lines.append(f"{group}: {', '.join(counts)} ({', '.join(sorted(subjects[group]))})")
        return lines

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
        """_ems_closing_gap_domain() as text, one line per group."""
        if CLOSING_ROUND not in self.mapped("round"):
            return []
        # sudo: what is missing does not depend on who closes it.
        return self.env["ems.grade_outcome_line"].sudo()._ems_closing_gap_lines(self._ems_closing_gap_domain(orientative))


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
