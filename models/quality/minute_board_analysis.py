# -*- coding: utf-8 -*-

"""The evaluation analyses in the board's minute (issue #917): a copy of each subject's, kept in
step while the minute is being written, and the minute not sent for approval while any is missing."""

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..grades.grade_analysis import ANALYSIS_FIELDS, SKIP_ANALYSIS
from ..shared import base
from ..shared.server_flag import SERVER_FLAG, server_flag

# The states in which the minute is still being written: its copies follow the sessions.
WRITING_STATES = ("draft", "meeting")


class EmsMinuteBoardAnalysis(models.Model):
    """A subject's evaluation analysis as the board's minute keeps it. A copy: the live sessions are
    deleted at the end of the course. Written by EMS only."""
    _name = "ems.minute.board.analysis"
    _inherit = "ems.minute.line.mixin"
    _description = "Evaluation analysis of a subject in an evaluation board's minute."
    _order = "minute_id, subject_id"

    minute_id = fields.Many2one(string="Minute", comodel_name="ems.minute", required=True, ondelete="cascade", index=True)
    grade_subject_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_subject", ondelete="set null", index=True)
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", required=True)
    teacher_names = fields.Char(string="Teachers")
    # The names of the fields still empty: stored, and told to each reader in their language.
    missing_fields = fields.Char(string="Missing fields")
    status = fields.Char(string="Pending", compute="_compute_status", help="What the subject's teachers have not written yet.")
    analysis_results = fields.Text(string="Results analysis")
    analysis_improvements = fields.Text(string="Improvement proposals")
    analysis_planning = fields.Text(string="Planning accomplishment")
    analysis_harmonization = fields.Text(string="Harmonization analysis")
    can_edit = fields.Boolean(string="Can edit the analysis", compute="_compute_can_edit")

    @api.depends("missing_fields")
    @api.depends_context("lang")
    def _compute_status(self):
        for line in self:
            line.status = self.env["ems.grade_subject"]._ems_analysis_labels(
                line.missing_fields.split(",")) if line.missing_fields else False

    @api.depends_context("uid")
    @api.depends("minute_id.state", "grade_subject_id")
    def _compute_can_edit(self):
        # Whoever may write the session's analysis, while the minute still follows it (issue #959).
        for line in self:
            line.can_edit = line.minute_id.state in WRITING_STATES and line.grade_subject_id.sudo().can_edit_analysis

    def action_open_analysis(self):
        """The subject's analysis in a dialog, written on its grade session: the line is a copy that
        follows it while the minute is being written (issue #959). The session's own write checks
        who may save it."""
        self.ensure_one()
        return self.grade_subject_id.action_open_analysis(
            name=_("Evaluation analysis - %(subject)s", subject=self.subject_id.display_name))


class EmsMinute(models.Model):
    _inherit = "ems.minute"

    board_analysis_ids = fields.One2many(string="Evaluation analyses", comodel_name="ems.minute.board.analysis",
                                         inverse_name="minute_id")
    board_analysis_warning = fields.Text(string="Missing analyses", compute="_compute_board_analysis_warning")
    can_force_analysis = fields.Boolean(string="Can send without every analysis", compute="_compute_board_analysis_warning")

    def _ems_board_sessions(self):
        """The grade sessions the minute is about: none for an earlier course's minute, whose
        sessions the course transition deleted (issue #947)."""
        self.ensure_one()
        Session = self.env["ems.grade_subject"].sudo()
        if not self.board_is_current:
            return Session
        return Session.search([("group_id", "=", self.group_id.id), ("round", "=", self.grade_round)])

    def _ems_board_user_may_force(self):
        """Who may send the minute or finish the session although something is missing: the Head
        of Studies (or Deputy) in the tutor's chain, or the administrator."""
        self.ensure_one()
        user = self.env.user
        return user.has_group("ems.group_academic_admin") or (
            user.has_group("ems.group_head_of_studies") and base.EmsBase.user_acts_as_tutor(self, self.group_id.tutor_id))

    @api.depends("state", "group_id", "grade_round")
    @api.depends_context("uid", "lang")
    def _compute_board_analysis_warning(self):
        for minute in self:
            lines = []
            if minute.grade_round and minute.state in WRITING_STATES:
                lines = minute._origin._ems_board_sessions()._ems_pending_analysis_lines()
            minute.board_analysis_warning = "\n".join(lines) or False
            minute.can_force_analysis = bool(lines) and minute._ems_board_user_may_force()

    def _ems_sync_board_analysis(self):
        """Copy the sessions' analyses into the minutes still being written. A line whose session is
        gone stays as it was."""
        for minute in self.sudo().filtered(lambda minute: minute.grade_round and minute.state in WRITING_STATES
                                           and minute.board_period_from):
            sessions = minute._ems_board_sessions()
            required = sessions._ems_required_analysis()
            missing = sessions._ems_missing_analysis(required)
            lines = {line.grade_subject_id.id: line for line in minute.board_analysis_ids if line.grade_subject_id}
            for session in sessions:
                if session.id not in required and not any(session[name] for name in ANALYSIS_FIELDS):
                    continue
                vals = {
                    "subject_id": session.subject_id.id,
                    "teacher_names": ", ".join(session.teaching_teacher_ids.mapped("name")),
                    "missing_fields": ",".join(missing.get(session.id, ())) or False,
                    **{name: session[name] for name in ANALYSIS_FIELDS},
                }
                if session.id in lines:
                    lines[session.id].write(vals)
                else:
                    self.env["ems.minute.board.analysis"].sudo().create(dict(vals, minute_id=minute.id, grade_subject_id=session.id))

    def _ems_board_prefill(self):
        super()._ems_board_prefill()
        self._ems_sync_board_analysis()

    def write(self, vals):
        result = super().write(vals)
        if vals.get("state") in WRITING_STATES:
            self._ems_sync_board_analysis()
        return result

    def _ems_check_board_analysis(self):
        if server_flag(self.env, SKIP_ANALYSIS):
            return
        for minute in self.filtered("grade_round"):
            lines = minute._ems_board_sessions()._ems_pending_analysis_lines()
            if lines:
                raise UserError(_("The minute cannot be sent for approval, the evaluation analysis is missing:\n%(lines)s",
                                  lines="\n".join(lines)))

    def action_open_submit_dialog(self):
        self._ems_check_board_analysis()
        return super().action_open_submit_dialog()

    def action_submit(self):
        self._ems_check_board_analysis()
        # The copies as they are when sent: they are frozen from here on.
        self._ems_sync_board_analysis()
        return super().action_submit()

    def action_submit_without_analysis(self):
        """Send the minute although some analyses are missing: the Head of Studies in the tutor's
        chain or the administrator, whether or not they write it. A current board's minute is sent by
        its evaluation, so there only the administrator does it by hand (issue #958)."""
        self.ensure_one()
        self._ems_check_board_flow()
        self._ems_check_board_over()
        if not self.can_force_analysis:
            raise AccessError(_("Only the Head of Studies or an administrator can send the minute without every analysis."))
        return self.sudo().with_context(**{SKIP_ANALYSIS: SERVER_FLAG}).action_submit()


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    def write(self, vals):
        result = super().write(vals)
        if set(ANALYSIS_FIELDS) & set(vals):
            self.sudo()._ems_board_minutes([("state", "in", WRITING_STATES)])._ems_sync_board_analysis()
        return result
