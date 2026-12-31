# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError
from ..shared.server_flag import SERVER_FLAG
from .grade_analysis import SKIP_ANALYSIS
from .grade_evaluation import DEFER_SYNC, capped_lines
from .grade_subject import CLOSING_ROUND, STATE_ORDER, grade_round_selection, grade_state_selection


class EmsGradeScopeMixin(models.AbstractModel):
    _name = "ems.grade_scope_mixin"
    _description = "Grade wizard scope: the evaluations of some levels, studies or groups."

    mode = fields.Selection(string="Mode", selection=[("level", "By level"), ("study", "By study"), ("group", "By group")],
                            default="study", required=True)
    level_ids = fields.Many2many(string="Levels", comodel_name="ems.level")
    study_ids = fields.Many2many(string="Studies", comodel_name="ems.study")
    # Main groups only (issue #916): a reinforcement group has no study, so no curriculum to grade.
    group_ids = fields.Many2many(string="Groups", comodel_name="ems.group", domain="[('group_type', '=', 'main')]")

    def _target_studies(self):
        self.ensure_one()
        if self.mode == "level":
            return self.env["ems.study"].search([("level_id", "in", self.level_ids.ids)])
        return self.study_ids

    def _target_groups(self):
        """The main groups of the scope and the reinforcement groups of those (issue #989): they are
        evaluated together, each with its own evaluation."""
        self.ensure_one()
        if self.mode == "group":
            main = self.group_ids
        else:
            main = self.env["ems.group"].search([("study_id", "in", self._target_studies().ids)])
        return main | self.env["ems.group"].search([("parent_group_ids", "in", main.ids), ("group_type", "=", "reinforcement")])

    def _evaluation_scope_domain(self):
        """Domain of the evaluations in scope, empty while nothing is chosen. By level or study it goes
        through the group's study, so the evaluations of an archived group are not left out."""
        self.ensure_one()
        if self.mode == "group":
            return ["|", ("group_id", "in", self.group_ids.ids), ("group_id.parent_group_ids", "in", self.group_ids.ids)] if self.group_ids else []
        studies = self._target_studies()
        return ["|", ("group_id.study_id", "in", studies.ids), ("group_id.parent_group_ids.study_id", "in", studies.ids)] if studies else []

    def _ems_check_board_dates(self, group_ids, lines):
        """Every group among these needs its line dated: the screen's required column does not see a row
        left untouched, nor one removed by a call from outside it. The server's own code (su) is exempt,
        and so is a reinforcement group, which has no board (issue #989)."""
        needed = set(self.env["ems.group"].browse(group_ids).filtered(lambda group: group.group_type != "reinforcement").ids)
        if not self.env.su and needed - {line.group_id.id for line in lines if line.start_datetime}:
            raise UserError(_("Set the date and time of each group's evaluation board."))

    def _ems_notify_and_reload(self, message, kind="success"):
        """Close the wizard, say what was done and reload the screen it was opened from, which
        keeps the user's own filters and grouping (issue #916)."""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": kind, "message": message,
                       "next": {"type": "ir.actions.client", "tag": "soft_reload"}},
        }


def _evaluation_labels(env, evaluations):
    """{round number: its states} as text, e.g. "1a (Finalised), 2a (Open)"."""
    session_fields = env["ems.grade_subject"]._fields
    rounds = dict(session_fields["round"]._description_selection(env))
    state_labels = session_fields["state"]._description_selection(env)
    return ", ".join(f"{rounds[str(number)]} ({', '.join(label for state, label in state_labels if state in states)})"
                     for number, states in sorted(evaluations.items()))


def _usage_lines(uses):
    """ems.grade_evaluation._ems_uses() as text, one line per group: "SMX2A: grades or comments (M01,
    M02); board minute"."""
    by_group = {}
    for group, what, subject in uses:
        subjects = by_group.setdefault(group.name, {}).setdefault(what, set())
        if subject:
            subjects.add(subject.acronym or subject.name)
    lines = [f"{group}: " + "; ".join(f"{what} ({', '.join(sorted(subjects))})" if subjects else what
                                      for what, subjects in found.items())
             for group, found in sorted(by_group.items())]
    return capped_lines(lines)


# A proposal line left out of the creation.
SKIP = "skip"
# What "Modify evaluation" leaves as it is.
KEEP = "keep"


class EmsGradeBoardLineMixin(models.AbstractModel):
    _name = "ems.grade_board_line_mixin"
    _description = "Grade wizard line: when and where a group's evaluation board is held."

    group_id = fields.Many2one(string="Group", comodel_name="ems.group", required=True, ondelete="cascade")
    is_reinforcement = fields.Boolean(string="Reinforcement group", compute="_compute_is_reinforcement",
                                      help="A reinforcement group has no evaluation board: its students' grades go to the board of their main group.")
    start_datetime = fields.Datetime(string="Starts")
    end_datetime = fields.Datetime(string="Ends", compute="_compute_end_datetime", store=True, readonly=False)
    # In hours: a later start keeps the board's length.
    duration = fields.Float(string="Duration", default=1.0)
    space_id = fields.Many2one(string="Room", comodel_name="ems.space", domain="[('reservable', '=', True)]")

    @api.depends("group_id.group_type")
    def _compute_is_reinforcement(self):
        for line in self:
            line.is_reinforcement = line.group_id.group_type == "reinforcement"

    @api.depends("start_datetime", "duration")
    def _compute_end_datetime(self):
        for line in self:
            line.end_datetime = line.start_datetime and line.start_datetime + timedelta(hours=line.duration)

    @api.onchange("end_datetime")
    def _onchange_end_datetime(self):
        for line in self:
            if line.start_datetime and line.end_datetime and line.end_datetime > line.start_datetime:
                line.duration = self.env["ems.datetime_utils"].hours_between(line.start_datetime, line.end_datetime)

    def _ems_typed_boards(self):
        """{group id: (start, room, end)} of the lines with something typed, kept while the list is rebuilt."""
        return {line.group_id.id: (line.start_datetime, line.space_id, line.end_datetime)
                for line in self if line.start_datetime or line.space_id}

    @api.model
    def _ems_line_vals(self, start, space, end):
        """A line's values for a board already typed or dated."""
        vals = {"start_datetime": start, "space_id": space.id}
        if start and end and end > start:
            vals.update(end_datetime=end, duration=self.env["ems.datetime_utils"].hours_between(start, end))
        elif start and end:
            # Kept as typed: dating it says what is wrong.
            vals["end_datetime"] = end
        return vals

    def _ems_board_schedule(self):
        """{group id: (start, room, end)} of the lines with a date."""
        return {group_id: board for group_id, board in self._ems_typed_boards().items() if board[0]}


class EmsGradeEvaluationWizard(models.TransientModel):
    _name = "ems.grade_evaluation_wizard"
    _inherit = ["ems.grade_scope_mixin"]
    _description = "Grade session wizard: bulk creation of grade sessions by level, study or group."

    # The proposal shown before creating anything (issue #916): one line per group of the scope,
    # each with the evaluation to create for it, or none.
    line_ids = fields.One2many(string="Proposal", comodel_name="ems.grade_evaluation_wizard_line", inverse_name="wizard_id",
                               compute="_compute_line_ids", store=True, readonly=False)
    allow_provisional = fields.Boolean(string="Orientative grades allowed", default=True,
                                       help="Teachers may mark a learning outcome's grade as orientative.")
    blocked_warning = fields.Text(string="Evaluations not finalised", compute="_compute_blocked_warning",
                                  help="Groups that get nothing until their evaluation is finalised.")

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_line_ids(self):
        last_round = len(grade_round_selection)
        for wizard in self:
            data = self.env["ems.grade_evaluation_wizard_line"]._group_data(wizard._target_groups())
            # The evaluation of this batch: the highest existing one while some group of the scope
            # has none of its sessions, otherwise the next one.
            highest = max((group_data["last"] for group_data in data.values()), default=0)
            pending = any(group_data["last"] < highest for group_data in data.values())
            batch = highest if highest and pending else min(highest + 1, last_round)
            # The boards already typed are kept while the scope changes.
            typed = {group_id: self.env["ems.grade_board_line_mixin"]._ems_line_vals(*board)
                     for group_id, board in wizard.line_ids._ems_typed_boards().items()}
            commands = [Command.clear()]
            for group, group_data in sorted(data.items(), key=lambda item: item[0].name or ""):
                # A group has an evaluation or it does not: it only gets its next one, never
                # jumping over one, and not while another is unfinished.
                if group_data["last"] >= batch or group_data["unfinished"]:
                    action = SKIP
                else:
                    action = str(group_data["last"] + 1)
                commands.append(Command.create({"group_id": group.id, "action": action, **typed.get(group.id, {})}))
            wizard.line_ids = commands

    @api.depends("line_ids.unfinished_evaluations")
    def _compute_blocked_warning(self):
        for wizard in self:
            wizard.blocked_warning = "\n".join(
                f"{line.group_id.name}: {line.unfinished_evaluations}"
                for line in wizard.line_ids if line.unfinished_evaluations) or False

    def action_create_sessions(self):
        self.ensure_one()
        if not self.env["ems.grade_subject"]._ems_user_manages_sessions():
            raise UserError(_("Only the Head of Studies or an administrator can create evaluation sessions."))
        if not self._evaluation_scope_domain():
            raise UserError(_("Please select at least one level, study or group."))
        lines = self.line_ids.filtered(lambda line: line.action != SKIP)
        if self.line_ids and not lines:
            raise UserError(_("Every group is marked as not to be created."))
        self._ems_check_board_dates(lines.group_id.ids, lines)

        # sudo: the Head of Studies manages the sessions but has no rights on the grade lines
        # fill_students() creates (checked just above).
        session_model = self.env["ems.grade_subject"].sudo().with_context(**{DEFER_SYNC: True})
        created = session_model
        data = lines._group_data(lines.group_id)
        for line in lines:
            group, group_data = line.group_id, data.get(line.group_id)
            if not group_data:
                continue
            # Checked again here: the sessions may have changed since the proposal was made.
            if group_data["unfinished"]:
                raise UserError(_("%(group)s still has an evaluation not finalised: finalise it before creating the next one.",
                                  group=group.name))
            if int(line.action) != group_data["last"] + 1:
                raise UserError(_("%(group)s can only get its next evaluation.", group=group.name))
            created += session_model._ems_create_group_sessions(
                group, group_data["subjects"], line.action, self.allow_provisional)

        # Issue #976: each board is dated and its team called now. Before the sync, which links them.
        self.env["ems.minute"].with_context(**{DEFER_SYNC: True})._ems_book_boards(created.evaluation_id, lines._ems_board_schedule())
        self.env["ems.grade_evaluation"]._ems_sync(lines.mapped("action"))

        if not created:
            raise UserError(_("No grade sessions were created: the chosen groups have no students enrolled, or no student has anything to be evaluated on."))

        # Counted in groups: an evaluation is opened and moved for a whole group, never by subject.
        left_out = len(self.line_ids - lines)
        return self._ems_notify_and_reload(
            _("Groups created: %(created)s. Groups left out: %(left_out)s.",
              created=len(created.group_id), left_out=left_out),
            "warning" if left_out else "success")


class EmsGradeEvaluationWizardLine(models.TransientModel):
    _name = "ems.grade_evaluation_wizard_line"
    _inherit = ["ems.grade_board_line_mixin"]
    _description = "Grade session wizard line: the evaluation to create for one group."

    wizard_id = fields.Many2one(comodel_name="ems.grade_evaluation_wizard", required=True, ondelete="cascade")
    action = fields.Selection(string="Evaluation", selection=[(SKIP, "Don't create")] + grade_round_selection, required=True)
    allowed_actions = fields.Char(string="Allowed evaluations", compute="_compute_group_summary",
                                  help="Comma-separated options: creating nothing and, once every evaluation of the group is finalised, the next one.")
    existing = fields.Char(string="Already created", compute="_compute_group_summary")
    unfinished_evaluations = fields.Char(string="Evaluations not finalised", compute="_compute_group_summary")

    @api.model
    def _group_data(self, groups):
        """{group: {subjects, rounds: {round: states}, last, unfinished: rounds}} of the groups with
        students enrolled. Their subjects (tutorships aside) are those enrolled plus those of their
        study taught to them, which get a session even with no student. Archived sessions count as
        existing, since they still hold their place (UNIQUE group, subject, round), but not as
        unfinished: they cannot be moved any more. Three queries."""
        data = {}
        for group, subject in self.env["ems.enrollment"]._read_group(
                [("group_id", "in", groups.ids), ("subject_id.is_tutorship", "=", False)],
                groupby=["group_id", "subject_id"]):
            data.setdefault(group, {"subjects": set(), "rounds": {}, "last": 0, "unfinished": set()})["subjects"].add(subject)
        group_ids = [group.id for group in data]
        for group, subject in self.env["ems.teaching"]._read_group(
                [("group_id", "in", group_ids), ("subject_id.is_tutorship", "=", False)],
                groupby=["group_id", "subject_id"]):
            if group.study_id in subject.study_ids:
                data[group]["subjects"].add(subject)
        for group, session_round, state, active in self.env["ems.grade_subject"].with_context(active_test=False)._read_group(
                [("group_id", "in", group_ids)], groupby=["group_id", "round", "state", "active"]):
            number = int(session_round)
            data[group]["rounds"].setdefault(number, set()).add(state)
            data[group]["last"] = max(data[group]["last"], number)
            if active and state != "final":
                data[group]["unfinished"].add(number)
        return data

    @api.depends("group_id")
    def _compute_group_summary(self):
        data = self._group_data(self.group_id)
        for line in self:
            group_data = data.get(line.group_id._origin, {"rounds": {}, "last": 0, "unfinished": set()})
            line.existing = _evaluation_labels(self.env, group_data["rounds"]) or False
            line.unfinished_evaluations = _evaluation_labels(
                self.env, {number: group_data["rounds"][number] for number in group_data["unfinished"]}) or False
            allowed = [SKIP]
            if not group_data["unfinished"] and group_data["last"] < len(grade_round_selection):
                allowed.append(str(group_data["last"] + 1))
            line.allowed_actions = ",".join(allowed)


class EmsGradeEvaluationStateWizard(models.TransientModel):
    _name = "ems.grade_evaluation_state_wizard"
    _inherit = ["ems.grade_scope_mixin"]
    _description = "Modify evaluation wizard: state, orientative grades and claims period of the evaluation in progress of whole levels, studies or groups, or its deletion while unused."

    target_state = fields.Selection(string="Target state", selection=[(KEEP, "Don't change")] + grade_state_selection,
                                    compute="_compute_target_state", store=True, readonly=False)
    provisional = fields.Selection(string="Orientative grades", selection=[(KEEP, "Don't change"), ("allow", "Allow"), ("forbid", "Don't allow")],
                                   default=KEEP, required=True)
    provisional_warning = fields.Text(string="Orientative grades given", compute="_compute_provisional_warning")
    confirm_provisional = fields.Boolean(string="Make them definitive")
    going_back = fields.Boolean(string="Going back", compute="_compute_going_back")
    has_published = fields.Boolean(string="Has published sessions", compute="_compute_has_published")
    can_delete = fields.Boolean(string="Can be deleted", compute="_compute_can_delete")
    delete_blockers = fields.Text(string="Why it cannot be deleted", compute="_compute_can_delete")
    delete_evaluation = fields.Boolean(string="Delete this evaluation",
                                       help="Nothing has been done in it yet. Once deleted, the previous evaluation is the one in progress again and can be taken back.")
    allowed_states = fields.Char(string="Allowed states", compute="_compute_allowed_states",
                                 help="Comma-separated states every target evaluation can move to (the dropdown's options).")
    announce = fields.Boolean(string="Announce the publication",
                              help="Email every student, and their family while a minor, that the grades are in the portal. The email carries no grades.")
    # The evaluation is not asked: each group has one in progress (issue #916). Shown instead.
    summary = fields.Text(string="Evaluations to change", compute="_compute_summary")
    publish_warning = fields.Text(string="Ungraded subjects", compute="_compute_publish_warning",
                                  help="Sessions about to be published with no outcome graded at all.")
    # Issue #917: the board needs every analysis unless forced; finalising always does.
    analysis_warning = fields.Text(string="Missing analyses", compute="_compute_analysis_warning")
    # Asked when publishing (issue #916): the claims open then, so that is when the dates are known.
    claim_date_from = fields.Datetime(string="Claims from", compute="_compute_claim_dates", store=True, readonly=False,
                                      help="Moment from which students may claim. Without a time, the day starts at 00:00.")
    claim_date_to = fields.Datetime(string="Claims until", compute="_compute_claim_dates", store=True, readonly=False,
                                    help="Last moment students may claim. Without a time, the day ends at 00:00, so the day itself "
                                         "is not included: write 23:59 to keep it open the whole day.")

    # When and where each group's board is held (issues #958, #976), while it has not started.
    meeting_ids = fields.One2many(string="Boards", comodel_name="ems.grade_evaluation_state_wizard.meeting", inverse_name="wizard_id",
                                  compute="_compute_meeting_ids", store=True, readonly=False)

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_meeting_ids(self):
        for wizard in self:
            typed = wizard.meeting_ids._ems_typed_boards()
            commands = [Command.clear()]
            for group, dated in wizard._ems_boards_to_schedule().items():
                start, space, end = typed.get(group.id, (dated.start_datetime, dated.space_id, dated.start_datetime
                                                         and dated.start_datetime + timedelta(hours=dated.duration)))
                commands.append(Command.create(dict(
                    self.env["ems.grade_board_line_mixin"]._ems_line_vals(start, space, end), group_id=group.id)))
            wizard.meeting_ids = commands

    def _ems_boards_to_schedule(self):
        """{group: its minute if dated, else empty} of the boards that can be dated: with nothing to
        change, every one not started yet; moving to the board, only those with no date. A minute
        counts as dated once called, or while only scheduled."""
        self.ensure_one()
        if self.target_state == KEEP:
            evaluations = self._target_evaluations().filtered(lambda evaluation: evaluation.state in ("open", "board"))
        else:
            evaluations = self._evaluations_to_move().filtered(
                lambda evaluation: evaluation.state == "open" and self.target_state == "board")
        # A reinforcement group has no board (issue #989).
        evaluations = evaluations.filtered(lambda evaluation: evaluation.group_id.group_type != "reinforcement")
        minutes = {minute.group_id.id: minute for minute in evaluations._ems_board_minutes()}
        none = self.env["ems.minute"].sudo()
        boards = {}
        for group in evaluations.group_id.sorted("name"):
            minute = minutes.get(group.id, none)
            if minute and minute.state != "draft":
                continue
            dated = minute if minute and (minute.call_sent_datetime or minute._ems_board_unfilled()) else none
            if not dated or self.target_state == KEEP:
                boards[group] = dated
        return boards

    def _target_evaluations(self):
        """Each chosen group's evaluation in progress: the earliest one not finalised, else the latest
        (to undo its finalisation)."""
        self.ensure_one()
        domain = self._evaluation_scope_domain()
        if not domain:
            return self.env["ems.grade_evaluation"]
        evaluations = self.env["ems.grade_evaluation"].search(domain)._ems_without_waiting()
        latest, unfinished = {}, {}
        for evaluation in evaluations:
            group, number = evaluation.group_id.id, int(evaluation.round)
            latest[group] = max(latest.get(group, number), number)
            if evaluation.state != "final":
                unfinished[group] = min(unfinished.get(group, number), number)
        return evaluations.filtered(lambda evaluation: int(evaluation.round) == unfinished.get(
            evaluation.group_id.id, latest[evaluation.group_id.id]))

    def _evaluations_to_move(self):
        """The target evaluations the chosen state changes: not those already in it, nor those more
        than one step ahead (see _compute_allowed_states)."""
        order = STATE_ORDER
        if self.target_state not in order:
            return self.env["ems.grade_evaluation"]
        return self._target_evaluations().filtered(
            lambda evaluation: evaluation.state != self.target_state
            and order.index(evaluation.state) <= order.index(self.target_state) + 1)

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_summary(self):
        for wizard in self:
            current = {}
            evaluations = wizard._target_evaluations() if wizard.target_state == KEEP else wizard._evaluations_to_move()
            for evaluation in evaluations:
                current[(evaluation.group_id.name, int(evaluation.round))] = {evaluation.state}
            wizard.summary = "\n".join(
                f"{group}: {_evaluation_labels(self.env, {number: found})}"
                for (group, number), found in sorted(current.items())) or False

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_claim_dates(self):
        # The period the target evaluations already share. With different ones, none is proposed:
        # what is typed here replaces them all.
        for wizard in self:
            periods = {(evaluation.claim_date_from, evaluation.claim_date_to) for evaluation in wizard._target_evaluations()}
            wizard.claim_date_from, wizard.claim_date_to = periods.pop() if len(periods) == 1 else (False, False)

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_allowed_states(self):
        # An evaluation moves one step at a time (see ems.grade_evaluation._ems_check_state_change): offer
        # only the states every target group can reach, leaving out the one they are all in already.
        order = STATE_ORDER
        for wizard in self:
            current = set(wizard._target_evaluations().mapped("state"))
            if not current:
                # Nothing chosen yet (from the menu): every state, until a scope is picked.
                wizard.allowed_states = False
                continue
            allowed = set(order)
            for state in current:
                index = order.index(state)
                allowed &= set(order[max(index - 1, 0):index + 2])
            if len(current) == 1:
                allowed -= current
            if not allowed:
                # Groups too far apart: the ones behind catch up first.
                allowed = {order[min(order.index(state) for state in current) + 1]}
            wizard.allowed_states = ",".join([KEEP] + [state for state in order if state in allowed])

    @api.depends("allowed_states")
    def _compute_target_state(self):
        # Nothing moves unless asked: this wizard also changes other things.
        for wizard in self:
            allowed = (wizard.allowed_states or "").split(",")
            if not wizard.target_state or (wizard.allowed_states and wizard.target_state not in allowed):
                wizard.target_state = KEEP

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_going_back(self):
        order = STATE_ORDER
        for wizard in self:
            wizard.going_back = any(order.index(evaluation.state) > order.index(wizard.target_state)
                                    for evaluation in wizard._evaluations_to_move())

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_has_published(self):
        for wizard in self:
            wizard.has_published = "published" in wizard._target_evaluations().mapped("state")

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_can_delete(self):
        for wizard in self:
            evaluations = wizard._target_evaluations()
            uses = evaluations._ems_uses()
            wizard.can_delete = bool(evaluations) and not uses
            wizard.delete_blockers = _usage_lines(uses) or False

    @api.depends("provisional", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_provisional_warning(self):
        for wizard in self:
            count = wizard.provisional == "forbid" and self.env["ems.grade_outcome_line"].sudo().search_count([
                ("grade_subject_id", "in", wizard._target_evaluations().grade_subject_ids.ids),
                ("is_provisional", "=", True), ("is_scored", "=", True)])
            wizard.provisional_warning = _("%(count)s orientative grade(s) will become definitive. They can still be changed in this evaluation; the passed ones are locked in the next one.",
                                           count=count) if count else False

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_publish_warning(self):
        # A warning, not a block (issue #878): not every outcome is evaluated in every round. The 3rd
        # evaluation has its own, grade by grade (closing_warning).
        for wizard in self:
            lines = []
            if wizard.target_state == "published":
                evaluations = wizard._evaluations_to_move().filtered(lambda evaluation: evaluation.round != CLOSING_ROUND)
                lines = evaluations.grade_subject_ids._ems_empty_grades_summary()
            wizard.publish_warning = "\n".join(lines) or False

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_analysis_warning(self):
        for wizard in self:
            lines = wizard._evaluations_to_move().grade_subject_ids._ems_pending_analysis_lines() \
                if wizard.target_state in ("board", "ready", "published", "final") else []
            wizard.analysis_warning = "\n".join(lines) or False

    def action_force_state(self):
        """"Force next step" (issue #951): to the board although some analyses are missing."""
        return self.with_context(**{SKIP_ANALYSIS: SERVER_FLAG}).action_apply_state()

    def action_apply_state(self):
        self.ensure_one()
        if not self._evaluation_scope_domain():
            raise UserError(_("Please select at least one level, study or group."))
        evaluations = self._target_evaluations()
        if not evaluations:
            raise UserError(_("No grade sessions were found for the selected scope."))
        if not self.env["ems.grade_subject"]._ems_user_manages_sessions():
            raise UserError(_("Only the Head of Studies or an administrator can modify an evaluation."))
        if self.delete_evaluation:
            return self._ems_delete_evaluation(evaluations)

        if self.target_state == "board":
            undated = [group.id for group, dated in self._ems_boards_to_schedule().items() if not dated]
            self._ems_check_board_dates(undated, self.meeting_ids)

        settings = {}
        if self.provisional != KEEP:
            if self.provisional_warning and not self.confirm_provisional:
                raise UserError(_("There are orientative grades: confirm that they become definitive."))
            settings["allow_provisional"] = self.provisional == "allow"
        # Those too far behind the target raise when written.
        moving = self._evaluations_to_move()
        if self.target_state == "published" and not (self.claim_date_from and self.claim_date_to):
            raise UserError(_("Please set the claims period."))
        if self.target_state == "published" or (self.target_state == KEEP and self.has_published):
            period = (self.claim_date_from, self.claim_date_to)
            if all(period) and any((evaluation.claim_date_from, evaluation.claim_date_to) != period for evaluation in evaluations):
                settings.update(claim_date_from=self.claim_date_from, claim_date_to=self.claim_date_to)
        # Before the state: publishing checks the period.
        if settings:
            evaluations.write(settings)
        if moving:
            moving.write({"state": self.target_state})
        booked = self.env["ems.minute"]._ems_book_boards(evaluations, self.meeting_ids._ems_board_schedule())
        if not settings and not booked and self.target_state == KEEP:
            raise UserError(_("Choose what to change."))
        if self.announce and self.target_state == "published":
            # In the background: about 20 ms per email (rendering and queueing it), so a whole
            # round of every FP study (~1,400 emails) would keep the click waiting for half a minute.
            moving.grade_subject_ids.sudo().with_delay(description=_("Announce the publication of the grades"))._ems_announce_publication()

        return self._ems_notify_and_reload(_("Groups changed: %(count)s.", count=len(evaluations)))

    def _ems_delete_evaluation(self, evaluations):
        """Delete an evaluation nothing has been done in (checked again here). sudo: only an
        administrator deletes sessions otherwise."""
        if not evaluations._ems_is_unused():
            raise UserError(_("This evaluation has already been used: it cannot be deleted."))
        groups, rounds = len(evaluations), evaluations.mapped("round")
        # Before the sessions: whoever was already called is told (issue #976).
        evaluations._ems_board_minutes()._ems_board_cancel()
        evaluations = evaluations.sudo()
        evaluations.with_context(**{DEFER_SYNC: True}).grade_subject_ids.unlink()
        evaluations.unlink()
        # One is created again if the group's students are still graded in other groups.
        evaluations._ems_sync(rounds)
        return self._ems_notify_and_reload(_("Evaluation deleted for %(count)s group(s).", count=groups))


class EmsGradeEvaluationStateWizardMeeting(models.TransientModel):
    _name = "ems.grade_evaluation_state_wizard.meeting"
    _inherit = ["ems.grade_board_line_mixin"]
    _description = "When and where a group's evaluation board is held (Modify evaluation wizard)."

    wizard_id = fields.Many2one(comodel_name="ems.grade_evaluation_state_wizard", required=True, ondelete="cascade")
