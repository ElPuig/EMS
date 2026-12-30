# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError

from ..shared import base
from .grade_subject import STATE_ORDER, UNPUBLISHED_STATES, grade_round_selection, grade_state_selection

# Context key for a sudo bulk operation that calls _ems_sync() itself once it is done.
DEFER_SYNC = "ems_defer_evaluation_sync"
# Groups listed in a message before the rest are only counted: a whole level has dozens.
LISTED_GROUPS = 10


def capped_lines(lines):
    """A message's list of groups, one per line, as text."""
    if len(lines) > LISTED_GROUPS:
        lines[LISTED_GROUPS:] = [_("... and %(count)s more group(s).", count=len(lines) - LISTED_GROUPS)]
    return "\n".join(lines)


class EmsGradeEvaluation(models.Model):
    """A group's evaluation of one round (issue #958): its subjects (ems.grade_subject) and its board
    minute hang from it. Nobody creates or edits it by hand: it follows the subjects, and the grades
    of the students each group tutors (_ems_sync)."""
    _name = "ems.grade_evaluation"
    _description = "Evaluation of a group in one round."
    _order = "round, group_id"
    _inherit = ["mail.thread"]
    # The conversation of the evaluation (an asynchronous board): whoever reads it may write in it.
    _mail_post_access = "read"
    _sql_constraints = [
        ("grade_evaluation_is_duped", "UNIQUE(group_id, round)", "This group already has this evaluation."),
    ]

    group_id = fields.Many2one(string="Group", comodel_name="ems.group", required=True, ondelete="cascade", index=True, readonly=True)
    study_id = fields.Many2one(string="Study", comodel_name="ems.study", related="group_id.study_id", store=True)
    round = fields.Selection(string="Round", selection=grade_round_selection, required=True, readonly=True)
    state = fields.Selection(string="State", selection=grade_state_selection, default="open", required=True, readonly=True,
                             tracking=True,
                             help="The state of the subject furthest behind.")
    grade_subject_ids = fields.One2many(string="Subjects", comodel_name="ems.grade_subject", inverse_name="evaluation_id")
    minute_ids = fields.One2many(string="Board minutes", comodel_name="ems.minute", inverse_name="evaluation_id")
    claim_date_from = fields.Datetime(string="Claims from", compute="_compute_claim_dates")
    claim_date_to = fields.Datetime(string="Claims until", compute="_compute_claim_dates")
    board_readiness = fields.Selection(string="Ready for the board", selection=[("yes", "Yes"), ("no", "No")],
                                       compute="_compute_board_readiness", search="_search_board_readiness",
                                       help="While the evaluation is open: every subject has its grades and its analysis.")
    board_missing = fields.Text(string="Subjects to check", compute="_compute_board_readiness")

    @api.depends("group_id.name", "round")
    @api.depends_context("lang")
    def _compute_display_name(self):
        rounds = dict(self._fields["round"]._description_selection(self.env))
        for evaluation in self:
            evaluation.display_name = f"{evaluation.group_id.name} - {rounds.get(evaluation.round, '')}"

    @api.depends("grade_subject_ids.claim_date_from", "grade_subject_ids.claim_date_to")
    def _compute_claim_dates(self):
        for evaluation in self:
            published = evaluation.grade_subject_ids.filtered(lambda subject: subject.state in ("published", "final"))
            evaluation.claim_date_from = min(filter(None, published.mapped("claim_date_from")), default=False)
            evaluation.claim_date_to = max(filter(None, published.mapped("claim_date_to")), default=False)

    @api.depends("state", "grade_subject_ids")
    def _compute_board_readiness(self):
        # The whole group's, whoever looks (sudo), reinforcement groups' sessions included: their
        # grades reach this board (issue #989). Empty once past open, and without subjects of its own.
        evaluations = self.sudo().filtered(lambda evaluation: evaluation.state == "open" and evaluation.grade_subject_ids)
        reinforcement = defaultdict(self.env["ems.grade_subject"].browse)
        for session in self.env["ems.grade_subject"].sudo().search([
                ("group_id.group_type", "=", "reinforcement"), ("round", "in", evaluations.mapped("round")),
                ("group_id.parent_group_ids", "in", evaluations.group_id.ids)]):
            for parent in session.group_id.parent_group_ids:
                reinforcement[parent.id, session.round] |= session
        subjects_of = {evaluation: evaluation.grade_subject_ids | reinforcement.get((evaluation.group_id.id, evaluation.round), self.env["ems.grade_subject"])
                       for evaluation in evaluations}
        graded = self.env["ems.grade_subject"].sudo().concat(*subjects_of.values())._ems_with_board_grades()
        for evaluation in self:
            subjects = subjects_of.get(evaluation.sudo())
            if not subjects:
                evaluation.board_readiness = evaluation.board_missing = False
                continue
            missing = []
            for subject in subjects.sorted(lambda subject: (subject.subject_id.display_name, subject.group_id.name)):
                reasons = ([_("grades")] if subject not in graded else []) + ([_("analysis")] if subject.analysis_pending else [])
                if reasons:
                    group = subject.group_id.name if subject.group_id != evaluation.group_id else ""
                    missing.append(f"{subject.subject_id.display_name}{f' [{group}]' if group else ''} ({', '.join(reasons)})")
            evaluation.board_readiness = "no" if missing else "yes"
            evaluation.board_missing = "\n".join([_("To check:")] + missing) if missing else False

    def _search_board_readiness(self, operator, value):
        values = value if isinstance(value, (list, tuple)) else [value]
        found = self.search([("state", "=", "open")]).filtered(lambda evaluation: evaluation.board_readiness in values)
        return [("id", "in" if operator in ("=", "in") else "not in", found.ids)]

    def message_post(self, **kwargs):
        # Nobody follows an evaluation: a message reaches only whoever is mentioned in it, so that
        # writing one does not email the whole teaching team.
        return super(EmsGradeEvaluation, self.with_context(mail_create_nosubscribe=True)).message_post(**kwargs)

    def action_open(self):
        """The evaluation screen (the list's rows open it)."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("ems.action_grade_evaluation_screen")
        # active_id goes in the address, which is what survives a reload.
        return {**action, "name": self.display_name, "context": {"active_id": self.id}}

    def action_modify_selected(self):
        """"Modify evaluation" on the groups of the rows selected in the list (issue #1020). The wizard
        changes each group's evaluation in progress, so a row of any other one is refused."""
        if not self.env["ems.grade_subject"]._ems_user_manages_sessions():
            raise UserError(_("Only the Head of Studies or an administrator can modify an evaluation."))
        # A reinforcement group is moved with its main groups (issue #989).
        groups = self.group_id.filtered(lambda group: group.group_type != "reinforcement") | self.group_id.parent_group_ids
        wizard = self.env["ems.grade_evaluation_state_wizard"].new({"mode": "group", "group_ids": [Command.set(groups.ids)]})
        current = {session.group_id.id: session.round for session in wizard._target_sessions()._origin}
        others = self.filtered(lambda evaluation: current.get(evaluation.group_id.id, evaluation.round) != evaluation.round)
        if others:
            rounds = dict(self._fields["round"]._description_selection(self.env))
            listed = [f"{group.name}: {', '.join(rounds[evaluation.round] for evaluation in found)}"
                      for group, found in others.grouped("group_id").items()]
            raise UserError(_("Only the evaluation in progress of each group can be modified. Unselect these:\n%(evaluations)s",
                              evaluations=capped_lines(listed)))
        action = self.env["ir.actions.actions"]._for_xml_id("ems.action_grade_evaluation_state_wizard")
        return {**action, "context": {"default_mode": "group", "default_group_ids": groups.ids}}

    @api.model
    def get_screen(self, evaluation_id):
        """get_evaluation_view() of the evaluation in the screen's address; False if the user does
        not see it (or it is gone)."""
        evaluation = self.search([("id", "=", evaluation_id)])
        return self.get_evaluation_view(evaluation.group_id.id, evaluation.round) if evaluation else False

    @api.model
    def get_evaluation_view(self, group_id, grade_round):
        """What the evaluation screen of a group and round shows this user: the subjects one by one
        while it is open, the students one by one from the board on. While it is open, whoever acts as
        tutor gets only the subjects they can edit, and may also look at all their students without
        editing there (issue #973)."""
        Subject = self.env["ems.grade_subject"]
        subjects = Subject.search([("group_id", "=", group_id), ("round", "=", grade_round)])
        group = self.env["ems.group"].browse(group_id)
        # The students' view is the group's own students (the ones it tutors, whose board it is),
        # with every subject they take, in whichever group it is (issues #878, #958).
        # A reinforcement group has no students to tutor: its own sessions' lines (issue #989).
        reinforcement = group.group_type == "reinforcement"
        lines_domain = ([("grade_subject_id.group_id", "=", group_id)] if reinforcement
                        else [("tutorship_group_id", "=", group_id)]) + [("round", "=", grade_round)]
        evaluation = self.search([("group_id", "=", group_id), ("round", "=", grade_round)])
        Line = self.env["ems.grade_subject_line"]
        states = subjects.mapped("state") or Line.search(lines_domain).mapped("evaluation_state")
        if not states:
            return False
        state = min(states, key=STATE_ORDER.index)
        is_tutor = base.EmsBase.user_acts_as_tutor(self, group.tutor_id)
        manages = Subject._ems_user_manages_sessions()
        is_admin = self.env.user.has_group("ems.group_academic_admin")
        tutor_edits = (is_tutor and state == "board"
                       and (group_id, grade_round) not in self.env["ems.minute"]._ems_unstarted_boards([group_id], [grade_round]))
        # Whoever manages evaluations also corrects, from the students' view, anything not published of a
        # student whose other subjects are elsewhere (a repeater), whatever this group's own state.
        students_readonly = not (is_admin or tutor_edits or (manages and Line.search_count(
            lines_domain + [("evaluation_state", "in", UNPUBLISHED_STATES)], limit=1)))
        # A student's subject may be further on than the group's evaluation (a repeater's module with
        # another group): it stays in sight, and only these states can be changed there.
        if is_admin:
            editable_states = STATE_ORDER
        else:
            editable_states = list(UNPUBLISHED_STATES) if manages else ["open", "board"] if tutor_edits else []
        listed = subjects.filtered("can_edit") if is_tutor and not is_admin and state == "open" else subjects
        return {
            "evaluation_id": evaluation.id,
            "group_id": group_id, "group_name": group.display_name, "round": grade_round, "state": state,
            "round_label": dict(self._fields["round"]._description_selection(self.env))[grade_round],
            "progress": [{"state": step, "label": label} for step, label in self._fields["state"]._description_selection(self.env)],
            "mode": "subjects" if listed and (state == "open" or reinforcement) else "students",
            "tabs": bool(listed) and state == "open" and is_tutor,
            # Issue #1051: whether they may ask for a grade they cannot change to be changed.
            "can_request_change": bool(evaluation and Line.sudo().search_count(evaluation._ems_request_domain(), limit=1)),
            # "readonly" is about the whole screen: the subjects' forms and the students' view.
            "readonly": students_readonly and not any(subjects.mapped("can_edit")),
            "students_readonly": students_readonly, "lines_domain": lines_domain, "editable_states": editable_states,
            "sessions": [{"id": subject.id, "name": subject.subject_id.display_name, "can_edit": subject.can_edit}
                         for subject in listed.sorted(lambda subject: subject.subject_id.display_name)],
        }

    def _ems_request_domain(self):
        """The subject lines of this evaluation whose grades the user may ask the Head of Studies to
        change (ems.grade_change_request): of the group's own students, in whichever group they take
        the subject, and of the group's sessions."""
        self.ensure_one()
        group = self.sudo().group_id
        return [("round", "=", self.sudo().round), "|", ("tutorship_group_id", "=", group.id), ("grade_subject_id.group_id", "=", group.id),
                *self.env["ems.grade_change_request"]._ems_user_subject_lines_domain()]

    @api.model
    def _ems_sync(self, rounds):
        """Creates, updates and removes the evaluations of these rounds. There is one for every group
        with subjects in the round and one for every group whose own students are graded elsewhere
        (its board is still theirs); its state is that of what is furthest behind. Links the subjects
        and the current board minutes to theirs.

        A bulk creation of sessions (sudo) defers it and syncs once at the end: after every session
        and its lines it was a fifth of the time of creating the whole centre's evaluations."""
        rounds = list(set(filter(None, rounds)))
        if not rounds or (self.env.su and self.env.context.get(DEFER_SYNC)):
            return
        Subject = self.env["ems.grade_subject"].sudo()
        subjects = Subject.search([("round", "in", rounds)])
        states = defaultdict(set)
        for subject in subjects:
            states[(subject.group_id.id, subject.round)].add(subject.state)
        # Only the students of groups without subjects of their own are read from the grades.
        Line = self.env["ems.grade_subject_line"].sudo()
        for grade_round in rounds:
            own = [group_id for group_id, number in list(states) if number == grade_round]
            for student, line_states in Line._read_group(
                    [("round", "=", grade_round), ("student_id.tutorship_group_id", "!=", False),
                     ("student_id.tutorship_group_id", "not in", own)], ["student_id"], ["evaluation_state:array_agg"]):
                states[(student.tutorship_group_id.id, grade_round)].update(line_states)
        existing = {(evaluation.group_id.id, evaluation.round): evaluation
                    for evaluation in self.sudo().search([("round", "in", rounds)])}
        state_of = {key: min(values, key=STATE_ORDER.index) for key, values in states.items()}
        missing = [key for key in state_of if key not in existing]
        created = self.sudo().with_context(mail_create_nolog=True, mail_create_nosubscribe=True).create([{"group_id": group_id, "round": grade_round, "state": state_of[(group_id, grade_round)]}
                                      for group_id, grade_round in missing])
        existing.update(zip(missing, created))
        by_state = defaultdict(lambda: self.sudo())
        for key, state in state_of.items():
            if existing[key].state != state:
                by_state[state] |= existing[key]
        for state, evaluations in by_state.items():
            evaluations.write({"state": state})
        # Out of `existing` too: nothing below may be linked to them.
        obsolete = self.sudo().browse([existing.pop(key).id for key in list(existing) if key not in state_of])
        if obsolete:
            # A link set earlier in this same request is still to be written: written first, so that
            # the database empties it with the rest instead of writing it after the record is gone.
            self.env["ems.grade_subject"].flush_model(["evaluation_id"])
            self.env["ems.minute"].flush_model(["evaluation_id"])
            obsolete.unlink()
        unlinked = defaultdict(lambda: Subject)
        for subject in subjects:
            evaluation = existing[(subject.group_id.id, subject.round)]
            if subject.evaluation_id != evaluation:
                unlinked[evaluation.id] |= subject
        for evaluation_id, group_subjects in unlinked.items():
            group_subjects.write({"evaluation_id": evaluation_id})
        for minute in self.env["ems.minute"].sudo().search(
                [("grade_round", "in", rounds), ("evaluation_id", "=", False), ("board_is_current", "=", True)]):
            minute.evaluation_id = existing.get((minute.group_id.id, minute.grade_round), self.browse()).id


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    evaluation_id = fields.Many2one(string="Evaluation", comodel_name="ems.grade_evaluation", ondelete="set null",
                                    index=True, readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        subjects = super().create(vals_list)
        self.env["ems.grade_evaluation"]._ems_sync(subjects.mapped("round"))
        return subjects

    def write(self, vals):
        follows = {"state", "active", "group_id", "round"} & set(vals)
        rounds = self.mapped("round") if follows else []
        result = super().write(vals)
        if follows:
            self.env["ems.grade_evaluation"]._ems_sync(rounds + self.mapped("round"))
        return result

    def unlink(self):
        rounds = self.mapped("round")
        result = super().unlink()
        self.env["ems.grade_evaluation"]._ems_sync(rounds)
        return result


class EmsGradeSubjectLine(models.Model):
    _inherit = "ems.grade_subject_line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self.env["ems.grade_evaluation"]._ems_sync(lines.mapped("round"))
        return lines

    def unlink(self):
        rounds = self.mapped("round")
        result = super().unlink()
        self.env["ems.grade_evaluation"]._ems_sync(rounds)
        return result


class ResPartner(models.Model):
    _inherit = "res.partner"

    def write(self, vals):
        result = super().write(vals)
        if {"main_group_id", "transferred_group_id"} & set(vals):
            lines = self.env["ems.grade_subject_line"].sudo().search([("student_id", "in", self.ids)])
            self.env["ems.grade_evaluation"]._ems_sync(lines.mapped("round"))
        return result

