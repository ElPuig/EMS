# -*- coding: utf-8 -*-

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError
from .grade_session import SECOND_SITTING, grade_round_selection, grade_state_selection

class EmsGradeScopeMixin(models.AbstractModel):
    _name = "ems.grade_scope_mixin"
    _description = "Grade wizard scope: the sessions of some levels, studies or groups."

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
        self.ensure_one()
        if self.mode == "group":
            return self.group_ids
        return self.env["ems.group"].search([("study_id", "in", self._target_studies().ids)])

    def _session_scope_domain(self):
        """Domain of the sessions in scope, empty while nothing is chosen. By level or study it goes
        through the session's study, so the sessions of an archived group are not left out."""
        self.ensure_one()
        if self.mode == "group":
            return [("group_id", "in", self.group_ids.ids)] if self.group_ids else []
        studies = self._target_studies()
        return [("group_id.study_id", "in", studies.ids)] if studies else []


    def _ems_notify_and_reload(self, message, kind="success"):
        """Close the wizard, say what was done and reload the screen it was opened from, which
        keeps the user's own filters and grouping (issue #916)."""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": kind, "message": message,
                       "next": {"type": "ir.actions.client", "tag": "soft_reload"}},
        }


# A proposal line left out of the creation.
SKIP = "skip"


class EmsGradeSessionWizard(models.TransientModel):
    _name = "ems.grade_session_wizard"
    _inherit = ["ems.grade_scope_mixin"]
    _description = "Grade session wizard: bulk creation of grade sessions by level, study or group."

    # The proposal shown before creating anything (issue #916): one line per group of the scope,
    # each with the evaluation to create for it, or none.
    line_ids = fields.One2many(string="Proposal", comodel_name="ems.grade_session_wizard_line", inverse_name="wizard_id",
                               compute="_compute_line_ids", store=True, readonly=False)
    skipped_warning = fields.Text(string="Existing sessions", compute="_compute_skipped_warning",
                                  help="Groups that already have sessions: those are not created again.")

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_line_ids(self):
        last_round = len(grade_round_selection)
        for wizard in self:
            data = self.env["ems.grade_session_wizard_line"]._group_data(wizard._target_groups())
            # The evaluation of this batch: the highest existing one while some group of the scope
            # has none of its sessions, otherwise the next one.
            highest = max((group_data["last"] for group_data in data.values()), default=0)
            pending = any(group_data["last"] < highest for group_data in data.values())
            batch = highest if highest and pending else min(highest + 1, last_round)
            commands = [Command.clear()]
            for group, group_data in sorted(data.items(), key=lambda item: item[0].name or ""):
                if group_data["subjects"] <= group_data["rounds"].get(batch, set()):
                    action = SKIP
                else:
                    # A group left behind never jumps over an evaluation, and none opens the next
                    # one before the previous is finalised: its missing subjects are completed.
                    last = group_data["last"]
                    number = min(batch, last + 1)
                    if number > last and group_data["unfinished"]:
                        number = last if group_data["subjects"] - group_data["rounds"][last] else 0
                    action = str(number) if number else SKIP
                commands.append(Command.create({"group_id": group.id, "action": action}))
            wizard.line_ids = commands

    @api.depends("line_ids.action")
    def _compute_skipped_warning(self):
        for wizard in self:
            data = wizard.line_ids._group_data(wizard.line_ids.group_id)
            warnings = []
            for line in wizard.line_ids:
                group_data = data.get(line.group_id._origin)
                if not group_data:
                    continue
                shown = group_data["last"] if line.action == SKIP else int(line.action or 0)
                done = len(group_data["subjects"] & group_data["rounds"].get(shown, set()))
                if done:
                    warning = _("%(group)s: %(done)s of %(total)s subjects", group=line.group_id._origin.name,
                                done=done, total=len(group_data["subjects"]))
                    if group_data["unfinished"] and group_data["last"] < len(grade_round_selection):
                        warning = _("%(line)s - not finalised yet, so the next evaluation cannot be created", line=warning)
                    warnings.append(warning)
            wizard.skipped_warning = "\n".join(warnings) or False

    def action_create_sessions(self):
        self.ensure_one()
        if not self.env["ems.grade_session"]._ems_user_manages_sessions():
            raise UserError(_("Only the Head of Studies or an administrator can create evaluation sessions."))
        if not self._session_scope_domain():
            raise UserError(_("Please select at least one level, study or group."))
        lines = self.line_ids.filtered(lambda line: line.action != SKIP)
        if self.line_ids and not lines:
            raise UserError(_("Every group is marked as not to be created."))

        # sudo: the Head of Studies manages the sessions but has no rights on the grade lines
        # fill_students() creates (checked just above).
        session_model = self.env["ems.grade_session"].sudo()
        created = session_model
        # Groups that already had some of the subjects of the evaluation: completed, not created.
        partial = self.env["ems.group"]
        data = lines._group_data(lines.group_id)
        for line in lines:
            group, group_data = line.group_id, data.get(line.group_id)
            if not group_data:
                continue
            # Checked again here: the sessions may have changed since the proposal was made.
            if int(line.action) > group_data["last"] + (not group_data["unfinished"]):
                raise UserError(_("%(group)s still has an evaluation not finalised: finalise it before creating the next one.",
                                  group=group.name))
            existing = group_data["rounds"].get(int(line.action), set())
            for subject in sorted(group_data["subjects"], key=lambda subject: subject.id):
                if subject in existing:
                    partial |= group
                    continue
                session = session_model.create({
                    "group_id": group.id,
                    "subject_id": subject.id,
                    "round": line.action,
                    "teacher_id": session_model._derive_teacher(group, subject).id,
                })
                session.fill_students()
                if line.action == SECOND_SITTING and not session.grade_subject_line_ids:
                    # Every student passed the module in the continuous evaluation: nobody sits it.
                    session.unlink()
                    continue
                created += session

        if not created:
            raise UserError(_("No grade sessions were created (they may already exist for the selected round, or the groups have no enrolled subjects)."))

        # Counted in groups: an evaluation is opened and moved for a whole group, never by subject.
        completed, left_out = len(partial & created.group_id), len(self.line_ids - lines)
        return self._ems_notify_and_reload(
            _("Groups created: %(created)s. Of these, already partly created: %(completed)s. Groups left out: %(left_out)s.",
              created=len(created.group_id), completed=completed, left_out=left_out),
            "warning" if completed or left_out else "success")


class EmsGradeSessionWizardLine(models.TransientModel):
    _name = "ems.grade_session_wizard_line"
    _description = "Grade session wizard line: the evaluation to create for one group."

    wizard_id = fields.Many2one(comodel_name="ems.grade_session_wizard", required=True, ondelete="cascade")
    group_id = fields.Many2one(string="Group", comodel_name="ems.group", required=True, ondelete="cascade")
    action = fields.Selection(string="Evaluation", selection=[(SKIP, "Don't create")] + grade_round_selection, required=True)
    allowed_actions = fields.Char(string="Allowed evaluations", compute="_compute_group_summary",
                                  help="Comma-separated options: the group's existing evaluations and, once they are all finalised, the next one.")
    existing = fields.Char(string="Already created", compute="_compute_group_summary")

    @api.model
    def _group_data(self, groups):
        """{group: {subjects, rounds: {round: subjects}, last, unfinished}} of the groups with something
        to grade (subjects with students enrolled, tutorships aside), in two queries. Archived
        sessions count as existing, since they still hold their place (UNIQUE group, subject,
        round), but not as unfinished: they cannot be moved any more."""
        data = {}
        for group, subject in self.env["ems.enrollment"]._read_group(
                [("group_id", "in", groups.ids), ("subject_id.is_tutorship", "=", False)],
                groupby=["group_id", "subject_id"]):
            data.setdefault(group, {"subjects": set(), "rounds": {}, "last": 0, "unfinished": False})["subjects"].add(subject)
        for group, subject, session_round, state, active in self.env["ems.grade_session"].with_context(active_test=False)._read_group(
                [("group_id", "in", [group.id for group in data])], groupby=["group_id", "subject_id", "round", "state", "active"]):
            data[group]["rounds"].setdefault(int(session_round), set()).add(subject)
            data[group]["last"] = max(data[group]["last"], int(session_round))
            data[group]["unfinished"] |= active and state != "final"
        return data

    @api.depends("group_id")
    def _compute_group_summary(self):
        data = self._group_data(self.group_id)
        labels = dict(self.env["ems.grade_session"]._fields["round"]._description_selection(self.env))
        for line in self:
            group_data = data.get(line.group_id._origin, {"subjects": set(), "rounds": {}, "last": 0, "unfinished": False})
            total = len(group_data["subjects"])
            line.existing = ", ".join(
                _("%(round)s (%(done)s of %(total)s)", round=labels[str(number)],
                  done=len(group_data["subjects"] & subjects), total=total)
                for number, subjects in sorted(group_data["rounds"].items())) or False
            highest = min(group_data["last"] + (not group_data["unfinished"]), len(grade_round_selection))
            line.allowed_actions = ",".join([SKIP] + [value for value, _label in grade_round_selection[:highest]])


class EmsGradeSessionStateWizard(models.TransientModel):
    _name = "ems.grade_session_state_wizard"
    _inherit = ["ems.grade_scope_mixin"]
    _description = "Grade session state wizard: state transition of the sessions of whole levels, studies or groups."

    target_state = fields.Selection(string="Target state", selection=grade_state_selection,
                                    compute="_compute_target_state", store=True, readonly=False)
    allowed_states = fields.Char(string="Allowed states", compute="_compute_allowed_states",
                                 help="Comma-separated states every target session can move to (the dropdown's options).")
    announce = fields.Boolean(string="Announce the publication",
                              help="Email every student, and their family while a minor, that the grades are in the portal. The email carries no grades.")
    # The evaluation is not asked: each group has one in progress (issue #916). Shown instead.
    summary = fields.Text(string="Evaluations to change", compute="_compute_summary")
    publish_warning = fields.Text(string="Ungraded subjects", compute="_compute_publish_warning",
                                  help="Sessions about to be published with no outcome graded at all.")
    # Asked when publishing (issue #916): the claims open then, so that is when the dates are known.
    claim_date_from = fields.Date(string="Claims from", compute="_compute_claim_dates", store=True, readonly=False)
    claim_date_to = fields.Date(string="Claims until", compute="_compute_claim_dates", store=True, readonly=False)

    def _target_sessions(self):
        """Every session of each chosen group's evaluation in progress: the earliest one not
        finalised, else the latest (to undo its finalisation). Whole groups only (issue #916)."""
        self.ensure_one()
        domain = self._session_scope_domain()
        if not domain:
            return self.env["ems.grade_session"]
        sessions = self.env["ems.grade_session"].search(domain)
        latest, unfinished = {}, {}
        for session in sessions:
            group, number = session.group_id.id, int(session.round)
            latest[group] = max(latest.get(group, number), number)
            if session.state != "final":
                unfinished[group] = min(unfinished.get(group, number), number)
        return sessions.filtered(lambda session: int(session.round) == unfinished.get(session.group_id.id, latest[session.group_id.id]))

    def _sessions_to_move(self):
        """The target sessions the chosen state changes: not those already in it, nor those more
        than one step ahead (see _compute_allowed_states)."""
        order = [state for state, _label in grade_state_selection]
        return self._target_sessions().filtered(
            lambda session: session.state != self.target_state
            and order.index(session.state) <= order.index(self.target_state or "open") + 1)

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_summary(self):
        rounds = dict(self.env["ems.grade_session"]._fields["round"]._description_selection(self.env))
        states = dict(self.env["ems.grade_session"]._fields["state"]._description_selection(self.env))
        for wizard in self:
            current = {}
            for session in wizard._sessions_to_move():
                current.setdefault((session.group_id.name, session.round), set()).add(session.state)
            wizard.summary = "\n".join(
                f"{group}: {rounds[number]} ({', '.join(label for state, label in states.items() if state in found)})"
                for (group, number), found in sorted(current.items())) or False

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_claim_dates(self):
        # The period the target sessions already share. With different ones, none is proposed:
        # what is typed here replaces them all.
        for wizard in self:
            periods = {(session.claim_date_from, session.claim_date_to) for session in wizard._target_sessions()}
            wizard.claim_date_from, wizard.claim_date_to = periods.pop() if len(periods) == 1 else (False, False)

    @api.depends("mode", "level_ids", "study_ids", "group_ids")
    def _compute_allowed_states(self):
        # A session moves one step at a time (see ems.grade_session._ems_check_state_change): offer
        # only the states every target session can reach, leaving out the one they are all in already.
        order = [state for state, _label in grade_state_selection]
        for wizard in self:
            current = set(wizard._target_sessions().mapped("state"))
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
                # Too far apart (a session created after the others moved on): the ones behind
                # catch up first.
                allowed = {order[min(order.index(state) for state in current) + 1]}
            wizard.allowed_states = ",".join(state for state in order if state in allowed)

    @api.depends("allowed_states")
    def _compute_target_state(self):
        # The next state by default: the furthest one allowed.
        for wizard in self:
            allowed = [state for state in (wizard.allowed_states or "").split(",") if state]
            if not allowed:
                wizard.target_state = wizard.target_state or "board"
            elif wizard.target_state not in allowed:
                wizard.target_state = allowed[-1]

    @api.depends("target_state", "mode", "level_ids", "study_ids", "group_ids")
    def _compute_publish_warning(self):
        # A warning, not a block (issue #878): not every outcome is evaluated in every round.
        for wizard in self:
            lines = wizard._target_sessions()._ems_empty_grades_summary() if wizard.target_state == "published" else []
            wizard.publish_warning = "\n".join(lines) or False

    def action_apply_state(self):
        self.ensure_one()
        if not self._session_scope_domain():
            raise UserError(_("Please select at least one level, study or group."))
        sessions = self._target_sessions()
        if not sessions:
            raise UserError(_("No grade sessions were found for the selected scope."))
        # Those too far behind the target raise when written.
        sessions = self._sessions_to_move()
        if self.target_state == "published":
            if not (self.claim_date_from and self.claim_date_to):
                raise UserError(_("Please set the claims period."))
            # Before the state: publishing checks the sessions' period.
            sessions.write({"claim_date_from": self.claim_date_from, "claim_date_to": self.claim_date_to})
        sessions.write({"state": self.target_state})
        if self.announce and self.target_state == "published":
            # In the background: about 20 ms per email (rendering and queueing it), so a whole
            # round of every FP study (~1,400 emails) would keep the click waiting for half a minute.
            sessions.sudo().with_delay(description=_("Announce the publication of the grades"))._ems_announce_publication()

        return self._ems_notify_and_reload(_("Groups changed: %(count)s.", count=len(sessions.group_id)))
