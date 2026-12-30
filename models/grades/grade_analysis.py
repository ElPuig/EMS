# -*- coding: utf-8 -*-

"""The evaluation analysis (issue #917): what the teachers of a subject write about each evaluation
of a group, mandatory before the board and the finalisation, and its archive once the live sessions
are gone."""

from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from ..shared import base
from ..shared.server_flag import server_flag
from .grade_subject import EVALUATED_DOMAIN, grade_round_selection

ANALYSIS_FIELDS = ("analysis_results", "analysis_improvements", "analysis_planning", "analysis_harmonization")
# Only required when other groups of the study have the subject with a different team of teachers.
HARMONIZATION_FIELD = "analysis_harmonization"
# Set by whoever may let an evaluation move on without every analysis (the state wizard's and the
# board minute's "anyway", both checking who asks).
SKIP_ANALYSIS = "ems_skip_analysis_check"
ANALYSIS_TASK = "ems.mail_activity_grade_analysis"
# For whoever cannot write it while the evaluation is in the board (issue #951).
SEND_ANALYSIS_TASK = "ems.mail_activity_grade_analysis_to_tutor"


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    analysis_results = fields.Text(string="Results analysis")
    analysis_improvements = fields.Text(string="Improvement proposals")
    analysis_planning = fields.Text(string="Planning accomplishment")
    analysis_harmonization = fields.Text(string="Harmonization analysis",
                                         help="Mandatory only when other groups of the study have the subject with a different team of teachers.")
    analysis_pending = fields.Boolean(string="Analysis pending", compute="_compute_analysis_state", search="_search_analysis_pending")
    analysis_notice = fields.Char(string="Analysis notice", compute="_compute_analysis_state")
    can_edit_analysis = fields.Boolean(string="Can edit the analysis", compute="_compute_can_edit_analysis")

    # --- what is required ------------------------------------------------------------------------

    def _ems_harmonization_sessions(self):
        """The ids of these sessions whose subject another group of the study has with a different
        team of teachers (ems.teaching). One search."""
        teams = defaultdict(lambda: defaultdict(set))
        for teaching in self.env["ems.teaching"].sudo().search([
                ("subject_id", "in", self.subject_id.ids), ("group_id.study_id", "in", self.group_id.study_id.ids)]):
            teams[(teaching.group_id.study_id.id, teaching.subject_id.id)][teaching.group_id.id].add(teaching.teacher_id.id)
        required = set()
        for session in self:
            by_group = teams.get((session.group_id.study_id.id, session.subject_id.id), {})
            team = by_group.get(session.group_id.id) or set(session.teacher_id.ids)
            if any(other != team for group_id, other in by_group.items() if group_id != session.group_id.id):
                required.add(session._origin.id)
        return required

    def _ems_required_analysis(self):
        """{session id: the analysis fields it must have}. Only a session with some student to
        evaluate (not convalidated, nor waiting for it) asks for one. Two queries for every session."""
        evaluated = {session.id for session, in self.env["ems.grade_subject_line"].sudo()._read_group(
            [("grade_subject_id", "in", self._origin.ids), *EVALUATED_DOMAIN], ["grade_subject_id"])}
        harmonized = self._ems_harmonization_sessions()
        return {
            grade_subject_id: tuple(name for name in ANALYSIS_FIELDS if name != HARMONIZATION_FIELD or grade_subject_id in harmonized)
            for grade_subject_id in evaluated
        }

    def _ems_missing_analysis(self, required=None):
        """{session id: the required analysis fields still empty}, only for the sessions missing any."""
        required = self._ems_required_analysis() if required is None else required
        missing = {session._origin.id: [name for name in required.get(session._origin.id, ()) if not (session[name] or "").strip()]
                   for session in self}
        return {grade_subject_id: names for grade_subject_id, names in missing.items() if names}

    def _ems_analysis_labels(self, names):
        return ", ".join(self._fields[name]._description_string(self.env) for name in names)

    def _ems_pending_analysis_lines(self):
        """One line per session with something missing: what it is, who writes it and what."""
        missing = self._ems_missing_analysis()
        return [
            _("%(session)s - %(teachers)s: %(missing)s", session=session.display_name,
              teachers=", ".join(session.teaching_teacher_ids.mapped("name")) or "-",
              missing=session._ems_analysis_labels(missing[session.id]))
            for session in self if session.id in missing
        ]

    @api.depends(*ANALYSIS_FIELDS, "group_id", "subject_id", "teacher_id")
    @api.depends_context("lang")
    def _compute_analysis_state(self):
        required = self._ems_required_analysis()
        missing = self._ems_missing_analysis(required)
        for session in self:
            names = missing.get(session._origin.id, [])
            total = len(required.get(session._origin.id, ()))
            session.analysis_pending = bool(names)
            session.analysis_notice = _("Mandatory: evaluation analysis (%(done)s of %(total)s). Missing: %(missing)s.",
                                        done=total - len(names), total=total,
                                        missing=session._ems_analysis_labels(names)) if names else False

    def _search_analysis_pending(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise NotImplementedError(_("Unsupported search on analysis_pending"))
        pending = list(self.search([("state", "!=", "final")])._ems_missing_analysis())
        return [("id", "in" if (operator == "=") == value else "not in", pending)]

    def _ems_uses(self):
        return super()._ems_uses() + [
            (session.group_id, _("evaluation analysis"), session.subject_id) for session in self.sudo()
            if any((session[name] or "").strip() for name in ANALYSIS_FIELDS)]

    # --- who writes it ----------------------------------------------------------------------------

    @api.depends_context("uid")
    @api.depends("state", "group_id", "subject_id", "teacher_id")
    def _compute_can_edit_analysis(self):
        # Until finalised (the grades may already be read-only by then), except while the evaluation
        # is ready to publish, when teachers and tutors change nothing (issue #921): the subject's
        # teachers and the group's tutorship chain. In the board only the chain, which the teachers
        # send their texts to (issue #951). The administrator always.
        user = self.env.user
        is_admin = user.has_group("ems.group_academic_admin")
        # Nothing is written in a board before its session is started.
        unstarted = self.filtered(lambda session: session.state == "board")._ems_unstarted()
        for session in self:
            session.can_edit_analysis = is_admin or (session.state not in ("ready", "final") and (
                (session.state != "board" and user in session.sudo().teaching_user_ids)
                or (session.state != "open" and base.EmsBase.user_acts_as_tutor(self, session.group_id.tutor_id)
                    and not (session.state == "board" and (session.group_id.id, session.round) in unstarted))))

    def ems_analysis_conflict(self, loaded, values):
        """The message to show instead of saving `values` over what somebody else wrote since the
        form was loaded with `loaded`, or False (issue #917)."""
        self.ensure_one()
        self.check_access("read")
        theirs = [
            f"{self._ems_analysis_labels([name])}:\n{self[name]}"
            for name in ANALYSIS_FIELDS
            if name in values and (self[name] or "") not in ((loaded.get(name) or ""), (values[name] or ""))
        ]
        if not theirs:
            return False
        return _("Somebody else wrote this meanwhile, so nothing has been saved. What you typed is still on screen: join both texts, then reload the page and save them.\n\n%(texts)s",
                 texts="\n\n".join(theirs))

    def action_open_analysis(self, name=None):
        """The analysis on its own, in a dialog: asked after saving grades while it is missing, and
        opened from the board's minute (issue #959)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": name or _("Grades saved. The evaluation analysis is missing"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("ems.view_grade_subject_analysis_form").id, "form")],
            "target": "new",
        }

    # --- the task and the copies ------------------------------------------------------------------

    def _ems_sync_analysis_task(self):
        """A quiet task for each teacher of the session, done for all of them once it is complete:
        "Write the evaluation analysis" for whoever can write it, "Send the evaluation analysis to
        the tutor" while it is in the board, and none while it is ready to publish (issue #951)."""
        write_type, send_type = self.env.ref(ANALYSIS_TASK), self.env.ref(SEND_ANALYSIS_TASK)
        today = self.env["ems.datetime_utils"].get_local_today()
        sessions = self.sudo()
        required = sessions._ems_required_analysis()
        missing = sessions._ems_missing_analysis(required)
        sessions = sessions.filtered(lambda session: session.id in required)
        # Both read for every session before any task changes: changing one empties the cache, and
        # the teachers (and their substitutes) and the chains of command cost several queries each.
        teachers = {session.id: session.teaching_user_ids for session in sessions}
        chains = {tutor.id: tutor.tutor_scope_user_ids
                  for tutor in sessions.filtered(lambda session: session.state == "board").group_id.tutor_id}
        for session in sessions:
            users = teachers[session.id]
            writers = senders = users.browse()
            if session.state == "board":
                writers = users & chains.get(session.group_id.tutor_id.id, users.browse())
                senders = users - writers
            elif session.state != "ready":
                writers = users
            done = session.id not in missing
            session._ems_sync_user_tasks(write_type, writers, today, done=done)
            session._ems_sync_user_tasks(send_type, senders, today, done=done)

    def write(self, vals):
        analysis = set(ANALYSIS_FIELDS) & set(vals)
        if analysis and not self.env.su and not all(session.can_edit_analysis for session in self):
            if any(session.state == "board" and base.EmsBase.user_acts_as_tutor(self, session.group_id.tutor_id)
                   for session in self.filtered(lambda session: not session.can_edit_analysis)):
                raise UserError(self.env["ems.minute"]._ems_board_not_started_message())
            raise UserError(_("The evaluation analysis is written by the subject's teachers and, once the evaluation has left open, by the group's tutor, until it is finalised and except while it is ready to publish. In the board only the tutor writes it. An administrator always can."))
        result = super().write(vals)
        if analysis:
            self._ems_sync_analysis_task()
        return result

    @api.model
    def apply_grade_changes(self, outcome_vals, subject_vals, provisional_outcomes=None, loaded=None, **kwargs):
        result = super().apply_grade_changes(outcome_vals, subject_vals, provisional_outcomes, loaded, **kwargs)
        if result is True:
            # The task exists from the first grade saved, not only once the board comes.
            sessions = self.env["ems.grade_outcome_line"].browse([int(key) for key in outcome_vals]).grade_subject_id
            sessions |= self.env["ems.grade_subject_line"].browse([int(key) for key in subject_vals]).grade_subject_id
            sessions._ems_sync_analysis_task()
        return result

    def _ems_archive_analysis(self, course):
        """Keep the written analyses of these sessions, which the course transition deletes."""
        self.env["ems.grade_analysis_record"].sudo().create([{
            "course_id": course.id,
            "study_id": session.group_id.study_id.id,
            "group_id": session.group_id.id,
            "subject_id": session.subject_id.id,
            "round": session.round,
            "teacher_ids": [(6, 0, session.teaching_teacher_ids.ids)],
            **{name: session[name] for name in ANALYSIS_FIELDS},
        } for session in self if any(session[name] for name in ANALYSIS_FIELDS)])


class EmsGradeEvaluation(models.Model):
    _inherit = "ems.grade_evaluation"

    def _ems_state_changed(self, before, new_state):
        super()._ems_state_changed(before, new_state)
        self.grade_subject_ids._ems_sync_analysis_task()

    def _ems_check_state_change(self, new_state):
        """No evaluation reaches the board without its analysis, unless whoever moves it says so;
        none is finalised without it."""
        super()._ems_check_state_change(new_state)
        if new_state == "board" and not server_flag(self.env, SKIP_ANALYSIS):
            moving = self.filtered(lambda evaluation: evaluation.state == "open")
        elif new_state == "final":
            moving = self.filtered(lambda evaluation: evaluation.state != "final")
        else:
            return
        lines = moving.grade_subject_ids._ems_pending_analysis_lines()
        if lines:
            raise UserError(_("The evaluation analysis is missing:\n%(lines)s", lines="\n".join(lines)))


class EmsGradeAnalysisRecord(models.Model):
    """The evaluation analysis of a past evaluation, kept when the course transition deletes its
    session (issue #917). Read only."""
    _name = "ems.grade_analysis_record"
    _description = "Archived evaluation analysis of a subject in a group."
    _order = "course_id desc, study_id, group_id, subject_id, round"

    course_id = fields.Many2one(string="Course", comodel_name="ems.course", required=True, index=True)
    study_id = fields.Many2one(string="Study", comodel_name="ems.study", index=True)
    group_id = fields.Many2one(string="Group", comodel_name="ems.group")
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", required=True, index=True)
    round = fields.Selection(string="Round", selection=grade_round_selection, required=True)
    teacher_ids = fields.Many2many(string="Teachers", comodel_name="hr.employee")
    analysis_results = fields.Text(string="Results analysis")
    analysis_improvements = fields.Text(string="Improvement proposals")
    analysis_planning = fields.Text(string="Planning accomplishment")
    analysis_harmonization = fields.Text(string="Harmonization analysis")

    @api.depends("group_id", "subject_id", "round", "course_id")
    def _compute_display_name(self):
        labels = dict(self._fields["round"]._description_selection(self.env))
        for record in self:
            record.display_name = f"{record.group_id.name or ''} {record.subject_id.display_name} ({labels.get(record.round, '')}) {record.course_id.name}"
