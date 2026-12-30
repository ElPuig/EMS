# -*- coding: utf-8 -*-

"""The evaluation board held from the tutors' view and its minute following the evaluation (issue
#949): the session is started and finished from there, and the minute is sent for approval when the
evaluation is ready to publish, approved when its grades are published, and goes back with it."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..grades.grade_analysis import SKIP_ANALYSIS
from ..grades.grade_subject import STATE_ORDER, grade_state_selection
from ..shared.server_flag import SERVER_FLAG, server_flag
# The evaluation states in which the board has not finished yet.
BOARD_OPEN_STATES = ("open", "board")
PUBLISHED_STATES = ("published", "final")


class EmsMinute(models.Model):
    _inherit = "ems.minute"

    board_sessions_state = fields.Selection(
        string="Evaluation state", selection=grade_state_selection, compute="_compute_board_sessions_state",
        help="The least advanced state of the evaluation's grade sessions.")

    @api.depends("group_id", "grade_round", "course_id")
    def _compute_board_sessions_state(self):
        """One grouped query for the whole batch. sudo: the minute's writer need not read every
        session."""
        states = {}
        boards = self.filtered("grade_round")
        if boards:
            for group, grade_round, state in self.env["ems.grade_subject"].sudo()._read_group(
                    [("group_id", "in", boards.group_id.ids), ("round", "in", boards.mapped("grade_round"))],
                    groupby=["group_id", "round", "state"]):
                key = (group.id, grade_round)
                states[key] = min(states.get(key, state), state, key=STATE_ORDER.index)
        for minute in self:
            # An earlier course's minute has no sessions left (issue #947).
            minute.board_sessions_state = minute.board_is_current and states.get((minute.group_id.id, minute.grade_round), False)

    # --- the session, from the tutors' view -------------------------------------------------------

    @api.model
    def ems_board_session_data(self, group_id, grade_round):
        """What the tutors' view needs to offer the board's steps: the evaluation's minute, or False
        while it has none, is open (a reopened one keeps its minute, issue #973) or the user cannot
        read it."""
        sessions = self.env["ems.grade_subject"].sudo().search([("group_id", "=", group_id), ("round", "=", grade_round)])
        if "open" in sessions.mapped("state"):
            return False
        minute = self.search([("id", "in", sessions._ems_board_minutes().ids)], limit=1, order="id desc")
        return minute._ems_board_step_data() if minute else False

    def _ems_board_students_to_see(self):
        """The minute's students the tutors' view shows: those with a subject graded in this round, in
        any group's sessions (issue #958: a repeater may only take another group's). One search."""
        self.ensure_one()
        graded = self.env["ems.grade_subject_line"].sudo().search(
            [("student_id", "in", self.board_student_ids.student_id.ids), ("round", "=", self.grade_round)]).student_id
        return self.board_student_ids.filtered(lambda line: line.student_id in graded)

    def _ems_board_step_data(self):
        self.ensure_one()
        students = self._ems_board_students_to_see()
        unseen = students.filtered(lambda line: not line.reviewed)
        return {
            "students": len(students),
            "seen": len(students - unseen),
            "unseen": unseen.mapped("student_id.name"),
            "id": self.id,
            "state": self.state,
            "state_label": dict(self._fields["state"]._description_selection(self.env))[self.state],
            "can_edit": self.can_edit_board,
            "sessions_state": self.board_sessions_state,
            "can_force": self._ems_board_user_may_force(),
            "missing_analysis": self.board_analysis_warning,
        }

    def ems_board_step_data(self):
        """The same, for the group step, which is the minute's own form."""
        self.check_access("read")
        return self._ems_board_step_data()

    def action_board_start_session(self):
        """The board starts now: the minute was dated when the evaluation reached the board, maybe
        days earlier."""
        self.ensure_one()
        self.check_access("write")
        if self.state == "draft":
            if self._ems_board_unfilled():
                raise UserError(_("The evaluation has not reached the board yet."))
            self.with_context(ems_board_flow=SERVER_FLAG).start_datetime = fields.Datetime.now().replace(second=0, microsecond=0)
        self.with_context(ems_board_flow=SERVER_FLAG).action_start_meeting()
        self._ems_board_refresh_withdrawals()
        return True

    def action_board_finish_session(self, force=False):
        """The board is over: its evaluation moves to ready to publish, which sends the minute
        (EmsGradeSubject.write). Whoever writes the minute (the group's tutor and the chain of
        command above them) may finish it although they cannot change an evaluation's state, so the
        rules of that change are checked here and the sessions written with sudo. A student not seen
        yet or a missing analysis stops it, unless the Head of Studies or an administrator forces
        it."""
        self.ensure_one()
        self.check_access("write")
        if self.state != "meeting":
            raise UserError(_("Only a session that has been started can be finished."))
        sessions = self._ems_board_sessions()
        behind = sessions.filtered(lambda session: session.state != "board")
        if behind or not sessions:
            raise UserError(_("The session can only be finished while the whole evaluation is in the board:\n%(sessions)s",
                              sessions="\n".join(behind.mapped("display_name"))))
        if not (force and self._ems_board_user_may_force()):
            problems = []
            unseen = self._ems_board_students_to_see().filtered(lambda line: not line.reviewed)
            if unseen:
                problems.append(_("The session cannot be finished, these students have not been seen yet:\n%(students)s",
                                  students="\n".join(unseen.mapped("student_id.name"))))
            lines = sessions._ems_pending_analysis_lines()
            if lines:
                problems.append(_("The session cannot be finished, the evaluation analysis is missing:\n%(lines)s",
                                  lines="\n".join(lines)))
            if problems:
                raise UserError("\n\n".join(problems))
        if self.start_datetime:
            hours = self.env["ems.datetime_utils"].hours_between(self.start_datetime, fields.Datetime.now())
            self.duration = max(round(hours * 60), 1) / 60
        sessions.with_context(**{SKIP_ANALYSIS: SERVER_FLAG}).write({"state": "ready"})
        return True

    def action_board_open_group_step(self):
        """The group step of the board: the minute's own form, without the students already seen."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Evaluation board"),
            "res_model": self._name,
            "res_id": self.id,
            "views": [(self.env.ref("ems.view_minute_board_group_form").id, "form")],
            "target": "current",
        }

    # --- the room ----------------------------------------------------------------------------------

    def _ems_sync_space_reservation(self):
        """A board's reservation is its plan (date, hours and room): the room is held for the team to
        evaluate, so starting it, finishing it or holding the boards in another order never touches
        it nor fails on it (issue #1015). It follows the minute only while the board is not started."""
        if server_flag(self.env, "ems_board_flow"):
            return
        super(EmsMinute, self.filtered(
            lambda minute: not minute.grade_round or minute.state == "draft"))._ems_sync_space_reservation()

    # --- following the evaluation -----------------------------------------------------------------

    def _ems_board_submit(self):
        """The evaluation is ready to publish: the minute waits for approval, its attendance closed,
        and its draft goes to everybody convened, in the background."""
        self._ems_board_refresh_withdrawals()
        for minute in self.sudo():
            if minute.presence_id.state == "open":
                minute.presence_id.action_close()
            minute.with_context(**{SKIP_ANALYSIS: SERVER_FLAG}).action_submit()
            minute.with_delay(description=_("Send the draft of the board minute"))._ems_board_send_draft()

    def _ems_board_send_draft(self):
        """Job. Nothing if the evaluation went back meanwhile or nobody has an email address."""
        for minute in self.sudo():
            if minute.state == "to_approve" and any(minute._ems_draft_recipients()):
                minute.action_send_draft()

    def _ems_board_approve(self):
        """Job: the grades are published, so the minute is approved by whoever published them.
        A minute that cannot be approved (no writer, a required section empty) says why, and the
        grades stay published."""
        for minute in self.sudo():
            states = set(minute._ems_board_sessions().mapped("state"))
            if minute.state == "approved" or not states or states - set(PUBLISHED_STATES):
                continue
            try:
                minute._ems_check_can_approve()
            except UserError as error:
                minute.message_post(body=_("Not approved when the grades were published: %(reason)s", reason=error.args[0]),
                                    subtype_xmlid="mail.mt_note")
                continue
            minute.action_approve()

    board_flow_locked = fields.Boolean(string="Moved by its evaluation", compute="_compute_board_flow_locked",
                                       help="The call, the meeting and the approval of an evaluation board's minute follow "
                                            "the evaluation: only the administrator does them by hand.")

    @api.depends("grade_round", "board_is_current")
    @api.depends_context("uid")
    def _compute_board_flow_locked(self):
        admin = self.env.user.has_group("ems.group_academic_admin")
        for minute in self:
            minute.board_flow_locked = bool(minute.grade_round) and minute.board_is_current and not admin

    def _ems_check_board_flow(self):
        """Refuses doing by hand what the evaluation does (the board's own steps and jobs pass)."""
        if not self.env.su and not server_flag(self.env, "ems_board_flow") and any(self.mapped("board_flow_locked")):
            raise UserError(_("This is done by advancing the evaluation: only the administrator can do it by hand."))

    def action_send_call(self):
        self._ems_check_board_flow()
        return super().action_send_call()

    def action_start_meeting(self):
        self._ems_check_board_flow()
        return super().action_start_meeting()

    def action_back_to_draft(self):
        self._ems_check_board_flow()
        return super().action_back_to_draft()

    def action_back_to_meeting(self):
        self._ems_check_board_flow()
        return super().action_back_to_meeting()

    def action_open_submit_dialog(self):
        self._ems_check_board_flow()
        return super().action_open_submit_dialog()

    def action_submit(self):
        self._ems_check_board_flow()
        self._ems_check_board_over()
        return super().action_submit()

    def _ems_check_board_over(self):
        # As the form: while the board is open the minute is sent by finishing its session.
        if not self.env.su and any(minute.board_sessions_state in ("open", "board") for minute in self):
            raise UserError(_("While the board is open the minute is sent by finishing its session."))

    def action_send_draft(self):
        self._ems_check_board_flow()
        return super().action_send_draft()

    def action_reopen(self):
        self._ems_check_board_flow()
        return super().action_reopen()

    def write(self, vals):
        # The date and the room are part of the call: only "Modify evaluation", which sends it again.
        if ({"start_datetime", "space_id"} & set(vals) and not self.env.su and not server_flag(self.env, "ems_board_flow")
                and any(self.mapped("board_flow_locked"))):
            raise UserError(_("The date and the room of an evaluation board are changed from \"Modify evaluation\"."))
        # Its length too while not started: the room's reservation follows it (issue #1015).
        if ("duration" in vals and not self.env.su and not server_flag(self.env, "ems_board_flow")
                and any(minute.board_flow_locked and minute.state == "draft" for minute in self)):
            raise UserError(_("The end of an evaluation board not started yet is changed from \"Modify evaluation\"."))
        return super().write(vals)

    def unlink(self):
        self._ems_check_board_flow()
        return super().unlink()

    def _ems_board_send_call(self):
        """Job: the call of a board just dated. Nothing if its evaluation was deleted meanwhile."""
        for minute in self.sudo().exists():
            if minute.state in ("draft", "meeting") and any(minute._ems_call_recipients()):
                minute.action_send_call()

    def _ems_board_cancel(self):
        """Delete the boards of an evaluation being deleted (issue #976): whoever was already called
        is emailed that it is not held, and the room is freed with the minute."""
        minutes = self.sudo()
        for minute in minutes.filtered("call_sent_datetime"):
            minute._ems_send_call_cancelled()
        minutes.unlink()

    def _ems_user_may_approve_now(self):
        """A board minute is approved by publishing its grades (_ems_board_approve): until then only
        the administrator may do it by hand (issue #958), since it would be sent early and stay as it
        is while the grades can still be corrected."""
        self.ensure_one()
        return (self.board_sessions_state in (False, *PUBLISHED_STATES)
                or self.env.su or self.env.user.has_group("ems.group_academic_admin"))

    @api.depends("approver_employee_id", "approver_role_id", "board_sessions_state")
    @api.depends_context("uid")
    def _compute_can_approve(self):
        super()._compute_can_approve()
        for minute in self.filtered("can_approve"):
            minute.can_approve = minute._ems_user_may_approve_now()

    def action_approve(self):
        if not all(minute._ems_user_may_approve_now() for minute in self):
            raise UserError(_("An evaluation board's minute is approved when its grades are published."))
        return super().action_approve()

    def _ems_approver_users(self):
        # Approved by the publication of the grades: nobody gets a task to approve it.
        self.ensure_one()
        return self.env["res.users"] if self.grade_round else super()._ems_approver_users()


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    def write(self, vals):
        before = {session.id: session.state for session in self} if "state" in vals else {}
        result = super().write(vals)
        if before:
            self._ems_board_minutes_follow(before, vals["state"])
            self._ems_reinforcement_follow(before, vals["state"])
        return result

    def _ems_reinforcement_follow(self, before, new_state):
        """A reinforcement group has no board: its evaluation follows those of its students' main
        groups (issue #1019). Ready once all of them are, back to the board when one is reopened.
        Only on crossing that step, so that "Modify evaluation", which moves both groups together,
        is never undone."""
        ready = STATE_ORDER.index("ready")
        new = STATE_ORDER.index(new_state)
        forward = new == ready
        crossed = self.filtered(lambda session: session.group_id.group_type != "reinforcement" and (
            (forward and STATE_ORDER.index(before[session.id]) < ready)
            or (new < ready <= STATE_ORDER.index(before[session.id]))))
        if not crossed:
            return
        linked = self.env["ems.grade_subject_line"].sudo().search([
            ("student_id.main_group_id", "in", crossed.group_id.ids), ("round", "in", crossed.mapped("round")),
            ("grade_subject_id.group_id.group_type", "=", "reinforcement"),
            ("grade_subject_id.state", "=", "board" if forward else "ready")]).grade_subject_id
        if forward:
            linked._ems_reinforcement_ready()
        elif linked:
            linked.write({"state": "board"})

    def _ems_reinforcement_ready(self):
        """Move to "ready to publish" these reinforcement sessions whose students' main groups have
        all finished their boards. Sudo: whoever finishes a board is not their teacher."""
        sessions = self.sudo()
        mains = {session: session.grade_outcome_line_ids.student_id.main_group_id for session in sessions}
        groups = self.env["ems.group"].union(*mains.values())
        # One grouped query for the whole batch.
        behind, finished = set(), set()
        for group, grade_round, state in self.env["ems.grade_subject"].sudo()._read_group(
                [("group_id", "in", groups.ids), ("round", "in", sessions.mapped("round"))],
                groupby=["group_id", "round", "state"]):
            done = STATE_ORDER.index(state) >= STATE_ORDER.index("ready")
            (finished if done else behind).add((group.id, grade_round))
        ready = sessions.filtered(lambda session: any((group.id, session.round) in finished for group in mains[session])
                                  and not any((group.id, session.round) in behind for group in mains[session]))
        if ready:
            # Their analysis is not the board's: it was asked for when they reached it.
            ready.with_context(**{SKIP_ANALYSIS: SERVER_FLAG}).write({"state": "ready"})

    def _ems_board_minutes_follow(self, before, new_state):
        """Move the board minutes of the sessions that just moved forwards or backwards."""
        new = STATE_ORDER.index(new_state)
        forward = self.filtered(lambda session: STATE_ORDER.index(before[session.id]) < new)
        backward = self.filtered(lambda session: STATE_ORDER.index(before[session.id]) > new)
        if forward and new_state == "ready":
            forward._ems_board_minutes([("state", "in", ("draft", "meeting"))])._ems_board_submit()
        elif forward and new_state == "published":
            minutes = forward._ems_board_minutes([("state", "!=", "approved")])
            for minute in minutes:
                # One job each: rendering a PDF and emailing it takes seconds.
                minute.with_delay(description=_("Approve the board minute"))._ems_board_approve()
        elif backward and (new_state == "ready" or new_state in BOARD_OPEN_STATES):
            minutes = backward._ems_board_minutes([("state", "in", ("to_approve", "approved"))])
            minutes.filtered(lambda minute: minute.state == "approved").action_reopen()
            if new_state in BOARD_OPEN_STATES:
                minutes.action_back_to_meeting()
