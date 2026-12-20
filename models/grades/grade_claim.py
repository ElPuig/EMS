# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..shared import base

ANSWER_TASK = "ems.mail_activity_grade_claim_answer"
# The school days a student has, after the teacher's denial, to take the claim to the tutor when
# the claims period is already over or about to be (developer, issue #879).
ESCALATION_SCHOOL_DAYS = 2
# Issue #1041: the circuit is teacher -> (student) tutor -> (the teacher reviews again, or the tutor denies)
# -> (student) Head of Studies. The tutor never changes a grade; the Head of Studies does, after talking
# to the teacher.
PENDING_STATES = ("teacher", "tutor", "teacher_return", "head")
TEACHER_STATES = ("teacher", "teacher_return")
# The instance (the prefix of its answer fields) that answers each pending state, and the state a denial leaves.
INSTANCE_BY_STATE = {"teacher": "teacher", "teacher_return": "review", "tutor": "tutor", "head": "head"}
DENIED_STATE = {"teacher": "teacher_denied", "review": "teacher_denied_final", "tutor": "tutor_denied", "head": "denied"}
# What the student can take further after each denial, and the answer date its deadline counts from.
ESCALATION_TARGET = {"teacher_denied": "tutor", "teacher_denied_final": "head", "tutor_denied": "head"}
ESCALATION_BASE = {"teacher_denied": "teacher_answer_date", "teacher_denied_final": "review_answer_date",
                   "tutor_denied": "tutor_answer_date"}


class EmsGradeClaimDenialReason(models.Model):
    """Why a teacher or a tutor denies a grade claim (issue #879): the catalog they pick from, edited
    in Planning and Grading > Configuration, as the convalidations' refusal reasons. A claim is about
    a grade that does not match the calculation the teacher shared, so the reasons say why it does."""
    _name = "ems.grade_claim.denial_reason"
    _inherit = "ems.reason.catalog"
    _description = "Grade claim denial reason"

    requires_details = fields.Boolean(string="Requires details",
                                      help="Whoever denies the claim must explain it in the details (e.g. 'Other').")


class EmsGradeClaim(models.Model):
    """A student's claim against a published grade (issue #879): a learning outcome's grade of the
    round, or the subject's final grade once every outcome is evaluated. A circuit before the
    official claim: the session's teacher answers first; if they deny it, the student may take it
    to their tutor. The Head of Studies in the tutor's chain (and an administrator) may answer
    either instance. Accepting it writes the corrected grade; nothing else in the session opens.
    See docs/en/developers/grades/grade_claim.md."""
    _name = "ems.grade_claim"
    _description = "Grade claim: a student asks for a published grade to be reviewed."
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"
    _sql_constraints = [
        ("grade_claim_unique", "UNIQUE(claim_key)", "This grade has already been claimed."),
    ]

    grade_subject_id = fields.Many2one(string="Evaluation session", comodel_name="ems.grade_subject", required=True,
                                 ondelete="cascade", index=True)
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", required=True, index=True)
    group_id = fields.Many2one(string="Group", related="grade_subject_id.group_id", store=True)
    subject_id = fields.Many2one(string="Subject", related="grade_subject_id.subject_id", store=True)
    round = fields.Selection(string="Round", related="grade_subject_id.round", store=True)
    kind = fields.Selection(string="What is claimed", selection=[("outcome", "Learning outcome"), ("final", "Final grade")],
                            required=True)
    outcome_line_id = fields.Many2one(string="Learning outcome grade", comodel_name="ems.grade_outcome_line",
                                      ondelete="cascade")
    outcome_id = fields.Many2one(string="Learning outcome", related="outcome_line_id.outcome_id", store=True)
    subject_line_id = fields.Many2one(string="Subject grade", comodel_name="ems.grade_subject_line", required=True,
                                      ondelete="cascade")
    claim_key = fields.Char(compute="_compute_claim_key", store=True)
    claimed_score = fields.Integer(string="Grade when claimed", readonly=True,
                                   help="The grade when the claim was filed.")
    reason = fields.Text(string="What does not match", required=True,
                         help="Why the student thinks the grade does not match the calculation the teacher shared.")
    filed_by_id = fields.Many2one(string="Filed by", comodel_name="res.partner", readonly=True)
    state = fields.Selection(string="State", selection=[
        ("teacher", "Pending: teacher"),
        ("teacher_denied", "Denied by the teacher"),
        ("tutor", "Pending: tutor"),
        ("teacher_return", "Pending: teacher (review requested)"),
        ("teacher_denied_final", "Denied by the teacher after the review"),
        ("tutor_denied", "Denied by the tutor"),
        ("head", "Pending: Head of Studies"),
        ("accepted", "Accepted"),
        ("denied", "Denied"),
        ("deferred", "Deferred to the next evaluation"),
    ], default="teacher", required=True, tracking=True, index=True)
    # Set when a deferred claim is reactivated: the next evaluation's session, where it is answered and
    # its grade corrected (the one it started from is closed).
    target_session_id = fields.Many2one(string="Answered in the evaluation", comodel_name="ems.grade_subject",
                                        readonly=True, ondelete="set null", index=True)
    deferred_by_id = fields.Many2one(string="Deferred by", comodel_name="res.users", readonly=True)
    deferred_date = fields.Date(string="Deferred on", readonly=True)
    new_score = fields.Integer(string="Corrected grade", readonly=True)

    teacher_reason_id = fields.Many2one(string="Teacher's reason", comodel_name="ems.grade_claim.denial_reason",
                                        readonly=True)
    teacher_details = fields.Text(string="Teacher's answer", readonly=True)
    teacher_answered_by_id = fields.Many2one(string="Answered by (first instance)", comodel_name="res.users",
                                             readonly=True)
    teacher_answer_date = fields.Date(string="Answered on (first instance)", readonly=True)
    escalation_reason = fields.Text(string="Why it goes to the tutor", readonly=True)
    escalation_date = fields.Date(string="Taken to the tutor on", readonly=True)
    tutor_reason_id = fields.Many2one(string="Tutor's reason", comodel_name="ems.grade_claim.denial_reason",
                                      readonly=True)
    tutor_details = fields.Text(string="Tutor's answer", readonly=True)
    tutor_answered_by_id = fields.Many2one(string="Answered by (second instance)", comodel_name="res.users",
                                           readonly=True)
    tutor_answer_date = fields.Date(string="Answered on (second instance)", readonly=True)

    review_message = fields.Text(string="The tutor's message to the teacher", readonly=True)
    review_answered_by_id = fields.Many2one(string="Answered by (teacher, after the review)", comodel_name="res.users", readonly=True)
    review_answer_date = fields.Date(string="Answered on (teacher, after the review)", readonly=True)
    review_reason_id = fields.Many2one(string="Teacher's reason (after the review)", comodel_name="ems.grade_claim.denial_reason", readonly=True)
    review_details = fields.Text(string="Teacher's answer (after the review)", readonly=True)
    head_escalation_reason = fields.Text(string="Why it goes to the Head of Studies", readonly=True)
    head_escalation_date = fields.Date(string="Taken to the Head of Studies on", readonly=True)
    head_answered_by_id = fields.Many2one(string="Answered by (third instance)", comodel_name="res.users", readonly=True)
    head_answer_date = fields.Date(string="Answered on (third instance)", readonly=True)
    head_reason_id = fields.Many2one(string="Head of Studies' reason", comodel_name="ems.grade_claim.denial_reason", readonly=True)
    head_details = fields.Text(string="Head of Studies' answer", readonly=True)
    head_talked_teacher = fields.Boolean(string="Talked to the teacher", readonly=True)
    head_talk_note = fields.Text(string="About the talk with the teacher", readonly=True,
                                 help="What was agreed with the teacher, or why it was not possible to talk to them.")

    escalation_deadline = fields.Datetime(string="Can be taken further until", compute="_compute_escalation_deadline")
    can_answer = fields.Boolean(string="Can answer", compute="_compute_can_answer")
    grade_is_provisional = fields.Boolean(string="Orientative grade", compute="_compute_grade_is_provisional",
                                          help="The claimed grade is not final yet: the student sees it as orientative.")
    teacher_unavailable = fields.Boolean(string="Teacher on sick leave", compute="_compute_teacher_unavailable",
                                         help="Nobody can answer for the teachers of the session today: they are on sick leave and have no substitute.")
    answerer_unavailable = fields.Boolean(string="Waiting for someone on sick leave", compute="_compute_answerer_unavailable",
                                          search="_search_answerer_unavailable",
                                          help="The teacher (or the tutor) the claim waits for is on sick leave and has no substitute: the Head of Studies answers for them.")
    can_defer = fields.Boolean(string="Can defer", compute="_compute_can_defer")
    provisional_marked = fields.Boolean(string="Marked orientative for this student", compute="_compute_provisional_marked")
    can_mark_provisional = fields.Boolean(string="Can mark orientative", compute="_compute_can_mark_provisional")

    @api.depends("grade_subject_id", "student_id", "kind", "outcome_line_id")
    def _compute_claim_key(self):
        # One claim per grade and round (each one can still go to the tutor once): an outcome's
        # line, or the subject's final grade.
        for claim in self:
            target = claim.outcome_line_id.outcome_id.id if claim.kind == "outcome" else "final"
            claim.claim_key = f"{claim.grade_subject_id.id}-{claim.student_id.id}-{target}"

    @api.depends("state", "teacher_answer_date", "review_answer_date", "tutor_answer_date", "grade_subject_id.claim_date_to")
    def _compute_escalation_deadline(self):
        # The end of the claims period, or the end of the second school day after the denial the student
        # takes further (the teacher's, the teacher's after the review, the tutor's) when that is later:
        # a denial on the last day still leaves time to go on. The holidays are read once for every
        # denied claim (_ems_nth_school_days).
        dates = {claim.id: claim[ESCALATION_BASE[claim.state]] for claim in self if claim.state in ESCALATION_BASE}
        dates = {claim_id: date for claim_id, date in dates.items() if date}
        datetime_utils = self.env["ems.datetime_utils"]
        after_denial = dict(zip(dates, map(datetime_utils.end_of_local_day, self.env["resource.calendar.leaves"]._ems_nth_school_days(
            list(dates.values()), ESCALATION_SCHOOL_DAYS)))) if dates else {}
        for claim in self:
            deadline = claim.grade_subject_id.claim_date_to
            if claim.id in after_denial:
                deadline = max(deadline, after_denial[claim.id]) if deadline else after_denial[claim.id]
            claim.escalation_deadline = deadline

    @api.depends_context("uid")
    @api.depends("state", "grade_subject_id.teaching_user_ids", "student_id.tutor_id", "target_session_id")
    def _compute_can_answer(self):
        for claim in self:
            claim.can_answer = claim.state in PENDING_STATES and claim._ems_user_answers()

    @api.depends("kind", "outcome_line_id.is_provisional", "subject_line_id.internal_is_provisional")
    def _compute_grade_is_provisional(self):
        for claim in self:
            claim.grade_is_provisional = claim.outcome_line_id.is_provisional if claim.kind == "outcome" \
                else claim.subject_line_id.internal_is_provisional

    @api.depends("state", "grade_subject_id", "target_session_id")
    def _compute_teacher_unavailable(self):
        unavailable = self._ems_unavailable_session_ids()
        for claim in self:
            claim.teacher_unavailable = claim._ems_session().id in unavailable

    @api.depends("state", "grade_subject_id", "target_session_id", "student_id.tutor_id")
    def _compute_answerer_unavailable(self):
        waiting = self._ems_waiting_on_leave_ids()
        for claim in self:
            claim.answerer_unavailable = claim.id in waiting

    def _search_answerer_unavailable(self, operator, value):
        waiting = self.sudo().search([("state", "in", PENDING_STATES)])._ems_waiting_on_leave_ids()
        return [("id", "in" if (operator == "=") == bool(value) else "not in", list(waiting))]

    @api.depends_context("uid")
    @api.depends("state", "grade_subject_id.allow_provisional", "target_session_id")
    def _compute_can_defer(self):
        unavailable = self._ems_unavailable_session_ids()
        for claim in self:
            claim.can_defer = claim._ems_may_defer(unavailable)

    @api.depends("kind", "outcome_line_id.is_provisional_student", "subject_line_id", "target_session_id")
    def _compute_provisional_marked(self):
        for claim in self:
            claim.provisional_marked = any(claim._ems_claim_outcome_lines().mapped("is_provisional_student"))

    @api.depends_context("uid")
    @api.depends("state", "provisional_marked", "grade_subject_id.allow_provisional", "grade_subject_id.teaching_user_ids", "target_session_id")
    def _compute_can_mark_provisional(self):
        for claim in self:
            claim.can_mark_provisional = bool(claim._ems_markable_lines()) and not claim._ems_mark_error()

    def _compute_display_name(self):
        for claim in self:
            target = claim.outcome_line_id.outcome_id.acronym if claim.kind == "outcome" else _("Final grade")
            claim.display_name = f"{claim.student_id.name} - {claim.subject_id.acronym or claim.subject_id.name} {target}"

    @api.constrains("kind", "outcome_line_id")
    def _check_outcome(self):
        for claim in self:
            if claim.kind == "outcome" and not claim.outcome_line_id:
                raise ValidationError(_("A claim about a learning outcome needs its grade."))

    @api.model
    def _ems_pending_states(self):
        return PENDING_STATES

    def _ems_session(self):
        """The session whose grade this claim is about now: the next evaluation's once a deferred claim
        has been reactivated, otherwise the one it was filed in."""
        self.ensure_one()
        return self.target_session_id or self.grade_subject_id

    # --- the teacher on sick leave -----------------------------------------------------------------

    def _ems_unavailable_employees(self, employees):
        """The employees among `employees` nobody acts for today: they are on a validated sick leave and
        have no substitute (whoever acts for a teacher is already among the session's teaching users,
        #748). One search for the leaves of all of them."""
        if not employees:
            return employees
        today = self.env["ems.datetime_utils"].get_local_today()
        on_leave = self.env["hr.leave"].sudo().search([
            ("employee_id", "in", employees.ids), ("holiday_status_id", "=", self.env.ref("ems.leave_type_sick_leave").id),
            ("state", "in", ("validate", "validate1")), ("request_date_from", "<=", today), ("request_date_to", ">=", today),
        ]).employee_id
        substitutes_of = self.env["hr.employee"]._ems_substitution_map()
        return on_leave.filtered(lambda employee: not employee._ems_substitutes(substitutes_of))

    def _ems_unavailable_session_ids(self):
        """The ids of the sessions of these claims whose teachers cannot answer today: every teacher is
        unavailable (issue #1041). A session with no teacher at all counts too."""
        sessions = self.env["ems.grade_subject"].sudo().concat(*[claim._ems_session() for claim in self])
        unavailable = self._ems_unavailable_employees(sessions.teaching_teacher_ids)
        return {session.id for session in sessions if all(teacher in unavailable for teacher in session.teaching_teacher_ids)}

    def _ems_waiting_on_leave_ids(self):
        """The ids of these claims whose pending instance nobody can answer today (issue #1038): the
        session's teachers when it waits for them, the student's tutor when it waits for the tutor, all of
        them on sick leave without a substitute. The Heads of Studies answer for them. One search for the
        leaves of every teacher and tutor involved."""
        claims = self.sudo().filtered(lambda claim: claim.state in PENDING_STATES)
        by_teacher = claims.filtered(lambda claim: claim.state in TEACHER_STATES)
        by_tutor = claims - by_teacher - claims.filtered(lambda claim: claim.state == "head")
        sessions = self.env["ems.grade_subject"].sudo().concat(*[claim._ems_session() for claim in by_teacher])
        unavailable = self._ems_unavailable_employees(sessions.teaching_teacher_ids | by_tutor.student_id.tutor_id)
        return {claim.id for claim in by_teacher
                if all(teacher in unavailable for teacher in claim._ems_session().teaching_teacher_ids)} \
            | {claim.id for claim in by_tutor if claim.student_id.tutor_id in unavailable}

    def _ems_may_defer(self, unavailable=None):
        """Whether the user may defer this claim now: it waits for a teacher who is on sick leave without a
        substitute, the session allows orientative grades (a grade that cannot be left orientative cannot
        wait for the next evaluation: the Head of Studies resolves it), and the user is the Head of Studies
        above the tutor, or an administrator."""
        self.ensure_one()
        if unavailable is None:
            unavailable = self._ems_unavailable_session_ids()
        return self.state in TEACHER_STATES and self._ems_session().id in unavailable \
            and self.grade_subject_id.allow_provisional and self._ems_user_mediates() and bool(self._ems_markable_lines())

    # --- who may do what -------------------------------------------------------------------------

    def _ems_user_mediates(self):
        """The Head of Studies in the student's tutor's chain (tutor_scope_user_ids, which reaches
        the Director too) and an administrator: the third instance, and whoever answers for a teacher
        on sick leave (developer, issue #1041: the studies management is responsible for them, not the
        department chiefs)."""
        self.ensure_one()
        user = self.env.user
        if user.has_group("ems.group_academic_admin"):
            return True
        return user.has_group("ems.group_head_of_studies") and base.EmsBase.user_acts_as_tutor(self, self.student_id.tutor_id)

    def _ems_user_answers(self):
        self.ensure_one()
        if self.env.user.has_group("ems.group_academic_admin"):
            return True
        if self.state in TEACHER_STATES:
            return self.env.user in self._ems_session().sudo().teaching_user_ids \
                or (self._ems_user_mediates() and self.id in self._ems_unavailable_claim_ids())
        if self.state == "tutor":
            return base.EmsBase.user_acts_as_tutor(self, self.student_id.tutor_id)
        if self.state == "head":
            return self._ems_user_mediates()
        return False

    def _ems_unavailable_claim_ids(self):
        self.ensure_one()
        return self.ids if self._ems_session().id in self._ems_unavailable_session_ids() else []

    def _ems_check_can_answer(self):
        for claim in self:
            if claim.state not in PENDING_STATES:
                raise UserError(_("This claim has already been answered."))
            session = claim._ems_session()
            if claim.target_session_id:
                if session.state == "final":
                    raise UserError(_("The grades of the evaluation where this claim is answered are already final."))
            elif session.state != "published":
                raise UserError(_("Claims can only be answered while the grades are published."))
            if not claim._ems_user_answers():
                raise AccessError(_("You cannot answer this claim."))

    # --- the student's grade as orientative ----------------------------------------------------------

    def _ems_claim_outcome_lines(self):
        """The outcome grades this claim is about, in the session it is answered in (sudo): the claimed
        outcome's, or every evaluated one for the final grade."""
        self.ensure_one()
        claim = self.sudo()
        domain = [("grade_subject_id", "=", claim._ems_session().id), ("student_id", "=", claim.student_id.id), ("is_scored", "=", True)]
        if claim.kind == "outcome":
            domain.append(("outcome_id", "=", claim.outcome_id.id))
        return self.env["ems.grade_outcome_line"].sudo().search(domain)

    def _ems_markable_lines(self):
        """Of those, the ones that can be left orientative: a passed grade of an earlier round is locked
        and a lost continuous assessment (PDAC) is definitive."""
        self.ensure_one()
        return self._ems_claim_outcome_lines().filtered(lambda line: not line.is_locked and not line.is_pdac)

    def _ems_mark_error(self):
        """Why the user cannot mark (or unmark) this claim's grade as orientative, or False."""
        self.ensure_one()
        if self.state not in PENDING_STATES:
            return _("Only a claim that is waiting for an answer can be changed.")
        if not self._ems_session().allow_provisional:
            return _("This evaluation does not allow orientative grades.")
        if not (self._ems_user_answers() or self._ems_user_mediates()):
            return _("You cannot mark this grade.")
        return False

    def _ems_set_orientative(self, marked):
        self.ensure_one()
        error = self._ems_mark_error()
        if error:
            raise UserError(error)
        lines = self._ems_markable_lines() if marked else self._ems_claim_outcome_lines()
        if not lines:
            raise UserError(_("This grade cannot be marked as orientative."))
        lines._ems_set_student_mark(marked, _("Grade claim: it is corrected in the next evaluation") if marked else False)

    def action_mark_provisional(self):
        for claim in self:
            claim._ems_set_orientative(True)
        return True

    def action_unmark_provisional(self):
        for claim in self:
            claim._ems_set_orientative(False)
        return True

    # --- filing (portal) -------------------------------------------------------------------------

    @api.model
    def _ems_claimable_items(self, student, partner):
        """What `partner` may claim for `student` now, from the portal: [(session, kind, line,
        score)], kind 'outcome' with its outcome line or 'final' with the subject line. Only
        published sessions of the student's current evaluation (the latest published one: the
        earlier ones are history) inside their claims period; every outcome with a new grade in that
        round (not one carried over unchanged from an earlier round, passed or not), the module's final
        grade once every outcome is evaluated (unless it is the same one an earlier round had), and
        nothing already claimed in the round. Empty when `partner` may not file for `student`
        (res.partner._ems_can_file_grade_claims_for: the student himself, minor or not, and whoever files for him). sudo: the portal user
        has no rights on the grades; scoped to that student."""
        if not student or not partner._ems_can_file_grade_claims_for(student):
            return []
        now = fields.Datetime.now()
        subject_lines = self.env["ems.grade_subject_line"].sudo().search([
            ("student_id", "=", student.id),
            ("grade_subject_id.round", "=", student._ems_portal_current_round()),
            ("evaluation_state", "=", "published"),
            ("grade_subject_id.claim_date_from", "<=", now),
            ("grade_subject_id.claim_date_to", ">=", now),
            ("is_convalidated", "=", False),
        ])
        if not subject_lines:
            return []
        sessions = subject_lines.grade_subject_id
        claimed = set(self.sudo().search([("student_id", "=", student.id), ("grade_subject_id", "in", sessions.ids)]).mapped("claim_key"))
        # A grade carried over unchanged from an earlier evaluation was claimable there, not again
        # (developer, 2026-11-30); one the teacher grades again with another score is a new grade.
        outcome_lines = self.env["ems.grade_outcome_line"].sudo().search([
            ("student_id", "=", student.id), ("grade_subject_id", "in", sessions.ids), ("is_scored", "=", True),
        ], order="outcome_id")
        unchanged = outcome_lines._ems_unchanged_from_earlier_round()
        outcome_lines_by_session = defaultdict(list)
        for line in outcome_lines - unchanged:
            outcome_lines_by_session[line.grade_subject_id.id].append(line)
        # The module's final grade, the same way: the latest earlier one, if any.
        earlier_finals = {}
        for line in self.env["ems.grade_subject_line"].sudo().search([
            ("student_id", "=", student.id), ("grade_subject_id.subject_id", "in", sessions.subject_id.ids),
            ("grade_subject_id.round", "<", sessions[:1].round), ("has_final", "=", True),
        ]).sorted(lambda line: line.grade_subject_id.round):
            earlier_finals[line.subject_id.id] = line.final_score
        items = []
        for subject_line in subject_lines.sorted(lambda line: (line.subject_id.code or "", line.id)):
            session = subject_line.grade_subject_id
            for line in outcome_lines_by_session[session.id]:
                if f"{session.id}-{student.id}-{line.outcome_id.id}" not in claimed:
                    items.append((session, "outcome", line, line.score))
            if subject_line.has_final and earlier_finals.get(subject_line.subject_id.id) != subject_line.final_score \
                    and f"{session.id}-{student.id}-final" not in claimed:
                items.append((session, "final", subject_line, subject_line.final_score))
        return items

    @api.model
    def ems_file_from_portal(self, student, partner, item_key, reason):
        """File a claim from the portal: `item_key` is 'outcome-<line id>' or 'final-<line id>', one
        of _ems_claimable_items(). Returns the claim (sudo)."""
        reason = (reason or "").strip()
        if not reason:
            raise UserError(_("Explain what does not match the calculation the teacher shared."))
        for session, kind, line, score in self._ems_claimable_items(student, partner):
            if f"{kind}-{line.id}" != item_key:
                continue
            subject_line = line if kind == "final" else self.env["ems.grade_subject_line"].sudo().search([
                ("grade_subject_id", "=", session.id), ("student_id", "=", student.id)], limit=1)
            claim = self.sudo().create({
                "grade_subject_id": session.id,
                "student_id": student.id,
                "kind": kind,
                "outcome_line_id": line.id if kind == "outcome" else False,
                "subject_line_id": subject_line.id,
                "claimed_score": score,
                "reason": reason,
                "filed_by_id": partner.id,
            })
            claim._ems_sync_answer_task()
            return claim
        raise UserError(_("This grade cannot be claimed now."))

    def ems_escalate_from_portal(self, partner, reason):
        """Take a denied claim further, from the portal, until escalation_deadline: to the tutor after the
        teacher's denial; to the Head of Studies after the teacher's denial following the review, or the
        tutor's."""
        self.ensure_one()
        claim = self.sudo()
        reason = (reason or "").strip()
        if not partner._ems_can_file_grade_claims_for(claim.student_id):
            raise AccessError(_("You cannot take this claim any further."))
        today = self.env["ems.datetime_utils"].get_local_today()
        target = ESCALATION_TARGET.get(claim.state)
        if not target or claim.grade_subject_id.state != "published" or fields.Datetime.now() > claim.escalation_deadline \
                or claim.round != claim.student_id._ems_portal_current_round():
            raise UserError(_("This claim can no longer be taken any further."))
        if not reason:
            raise UserError(_("Explain why you take the claim further."))
        prefix = "" if target == "tutor" else "head_"
        claim.write({"state": target, f"{prefix}escalation_reason": reason, f"{prefix}escalation_date": today})
        claim._ems_sync_answer_task()
        return claim

    # --- answering (backend) ----------------------------------------------------------------------

    def _ems_head_users(self):
        """The Heads of Studies above the student's tutor (the Director too, when they hold the role)."""
        self.ensure_one()
        return self.student_id.tutor_id.sudo().tutor_scope_user_ids.filtered(lambda user: user.has_group("ems.group_head_of_studies"))

    def _ems_answer_users(self, waiting=None):
        """Who gets the answering task: the session's teachers in the first instance, the student's tutor
        in the second (and, when they are on sick leave without a substitute, the Heads of Studies, who
        answer for them), the Heads of Studies in the third. Administrators find it in the claims' list.
        `waiting`: _ems_waiting_on_leave_ids() when already computed for several claims."""
        self.ensure_one()
        if self.state in TEACHER_STATES:
            users = self._ems_session().sudo().teaching_user_ids
        elif self.state == "tutor":
            users = self.student_id.tutor_id.sudo().acting_user_ids
        elif self.state == "head":
            return self._ems_head_users()
        else:
            return self.env["res.users"]
        if waiting is None:
            waiting = self._ems_waiting_on_leave_ids()
        return users | self._ems_head_users() if self.id in waiting else users

    @api.model
    def _cron_ems_sync_answer_tasks(self):
        """Keeps the answering tasks in step with the sick leaves (issue #1038): a leave that starts, is
        validated or ends after a claim was filed changes who answers it, and nothing else touches the
        claim. Only the claims whose task owners differ are updated, so a task keeps its due date."""
        claims = self.sudo().search([("state", "in", PENDING_STATES)])
        waiting = claims._ems_waiting_on_leave_ids()
        task_type = self.env.ref(ANSWER_TASK)
        for claim in claims:
            owners = claim.activity_ids.filtered(lambda activity: activity.activity_type_id == task_type).user_id
            if owners != claim._ems_answer_users(waiting):
                claim._ems_sync_answer_task(waiting)

    def _ems_sync_answer_task(self, waiting=None):
        # A quiet task (the daily summary tells its owner), due the day the instance reaches them:
        # Odoo's activity counter only counts what is due today or overdue, and a claim is to be
        # answered at once, not at the end of the claims period. Called when the claim is filed,
        # taken further or answered, so "today" is that day.
        today = self.env["ems.datetime_utils"].get_local_today()
        for claim in self.sudo():
            claim._ems_sync_user_tasks(self.env.ref(ANSWER_TASK), claim._ems_answer_users(waiting), today,
                                       done=claim.state not in PENDING_STATES)

    def _ems_target_outcome_line(self):
        """The outcome grade an accepted claim corrects: the claimed one, or the one the next evaluation
        carried over once a deferred claim is answered there."""
        self.ensure_one()
        if not self.target_session_id:
            return self.outcome_line_id
        line = self._ems_claim_outcome_lines()
        if not line:
            raise UserError(_("The next evaluation has no grade of this student for this learning outcome yet."))
        return line

    def _ems_target_subject_line(self):
        self.ensure_one()
        if not self.target_session_id:
            return self.subject_line_id
        line = self.env["ems.grade_subject_line"].sudo().search([
            ("grade_subject_id", "=", self.target_session_id.id), ("student_id", "=", self.student_id.id)], limit=1)
        if not line:
            raise UserError(_("The next evaluation has no grade of this student for this subject yet."))
        return line

    def ems_accept(self, new_score, head_talked=False, head_talk_note=""):
        """Accept the claim and write the corrected grade: the outcome's grade, or, for the final
        grade, the internal grade overridden (the grade the teacher sets for the centre's part). The
        tutor does not change grades (issue #1041); the Head of Studies, after talking to the teacher
        (or failing to, when they are on sick leave), sets whichever grade they decide."""
        self.ensure_one()
        self._ems_check_can_answer()
        if self.state == "tutor":
            raise UserError(_("The tutor does not change the grade: ask the teacher to review it again, or deny the claim."))
        if not 0 <= new_score <= 10:
            raise ValidationError(_("The score must be within the range [0, 10]."))
        head_talk_note = (head_talk_note or "").strip()
        if self.state == "head" and not (head_talk_note and (head_talked or self._ems_unavailable_claim_ids())):
            raise UserError(_("Before changing the grade, talk to the teacher and write down what you agreed (or why it was not possible)."))
        claim = self.sudo()
        # The session is published: only an accepted claim opens this one grade (and only it).
        apply_env = claim.with_context(ems_grade_claim_apply=True)
        if claim.kind == "outcome":
            apply_env._ems_target_outcome_line().write({"score": new_score, "is_scored": True})
        else:
            apply_env._ems_target_subject_line().write({"is_overridden": True, "internal_score": new_score})
        instance = INSTANCE_BY_STATE[claim.state]
        vals = dict(claim._ems_answer_vals(instance), state="accepted", new_score=new_score)
        if instance == "head":
            vals.update(head_talked_teacher=bool(head_talked), head_talk_note=head_talk_note)
        claim._ems_close_deferral_mark()
        claim.write(vals)
        claim._ems_sync_answer_task()
        claim._ems_send_resolution(instance)
        if instance == "head":
            claim._ems_notify_teachers_of_change()
        return True

    def ems_deny(self, reason, details):
        self.ensure_one()
        self._ems_check_can_answer()
        if not reason:
            raise UserError(_("Choose the reason for denying the claim."))
        if reason.requires_details and not (details or "").strip():
            raise UserError(_("Explain the reason for denying the claim."))
        claim = self.sudo()
        instance = INSTANCE_BY_STATE[claim.state]
        vals = claim._ems_answer_vals(instance)
        vals.update({f"{instance}_reason_id": reason.id, f"{instance}_details": details, "state": DENIED_STATE[instance]})
        claim._ems_close_deferral_mark()
        claim.write(vals)
        claim._ems_sync_answer_task()
        claim._ems_send_resolution(instance)
        return True

    def ems_request_review(self, message):
        """The tutor asks the teacher to review the grade again, with a message (issue #1041): the claim goes
        back to the teacher, who accepts it or denies it for good."""
        self.ensure_one()
        self._ems_check_can_answer()
        if self.state != "tutor":
            raise UserError(_("Only the tutor can ask the teacher to review a grade again."))
        message = (message or "").strip()
        if not message:
            raise UserError(_("Write the message for the teacher: why do you think the grade should be reviewed?"))
        claim = self.sudo()
        claim.write(dict(claim._ems_answer_vals("tutor"), state="teacher_return", review_message=message))
        claim._ems_sync_answer_task()
        return True

    def _ems_close_deferral_mark(self):
        """A claim deferred and answered in the next evaluation leaves the grade definitive."""
        self.ensure_one()
        if self.target_session_id:
            self._ems_claim_outcome_lines()._ems_set_student_mark(False)

    def _ems_answer_vals(self, instance):
        return {f"{instance}_answered_by_id": self.env.user.id,
                f"{instance}_answer_date": self.env["ems.datetime_utils"].get_local_today()}

    # --- deferring (the teacher is on sick leave) ---------------------------------------------------

    def action_defer(self):
        """Leave the claim for the next evaluation (issue #1041): the grade stays orientative for this
        student ("in progress" in the official records) and the claim waits, without blocking the end of
        this evaluation. Only for a teacher on sick leave without a substitute, in a session that allows
        orientative grades; the Head of Studies above the tutor or an administrator."""
        self.ensure_one()
        if not self._ems_may_defer():
            raise UserError(_("This claim cannot be deferred."))
        claim = self.sudo()
        claim._ems_claim_outcome_lines().filtered(lambda line: not line.is_locked and not line.is_pdac)._ems_set_student_mark(
            True, _("Grade claim: it is corrected in the next evaluation"))
        claim.write({"state": "deferred", "deferred_by_id": self.env.user.id,
                     "deferred_date": self.env["ems.datetime_utils"].get_local_today()})
        claim._ems_sync_answer_task()
        claim._ems_send_resolution("deferred")
        return True

    @api.model
    def _ems_reactivate_deferred(self, session):
        """A new evaluation of a group and subject takes over the claims deferred in an earlier one: they
        go back to the teacher, who answers them there (issue #1041)."""
        claims = self.sudo().search([("state", "=", "deferred"), ("group_id", "=", session.group_id.id),
                                     ("subject_id", "=", session.subject_id.id), ("round", "<", session.round)])
        if claims:
            claims.write({"state": "teacher", "target_session_id": session.id})
            claims._ems_sync_answer_task()

    # --- notifications -----------------------------------------------------------------------------

    def _ems_send_resolution(self, instance):
        """Email the student (and the family while a minor) the answer of one instance, or the deferral:
        card layout, a button to the portal. Queued, sent by the mail queue."""
        template = self.env.ref("ems.email_template_grade_claim_answered").sudo()
        for recipient in self.student_id._ems_informed_recipients().filtered("email"):
            lang = recipient.lang or self.student_id.lang or self.env.lang
            template.with_context(lang=lang, ems_claim_instance=instance).send_mail(
                self.id, force_send=False, email_values={"email_to": recipient.email})

    def _ems_notify_teachers_of_change(self):
        """The teachers of the session find in their daily summary that the Head of Studies changed a grade."""
        self.ensure_one()
        teachers = self._ems_session().sudo().teaching_user_ids
        self.env["ems.info_notice"]._ems_queue(teachers, self, lambda user: self.with_context(lang=user.lang or self.env.lang).env._(
            "The Head of Studies accepted the grade claim of %(student)s in %(subject)s and set the grade to %(score)s.",
            student=self.student_id.name, subject=self.subject_id.name, score=self.new_score))

    def _ems_portal_answers(self):
        """What each instance answered, for the student's page: [(who, user name, text)] in order."""
        self.ensure_one()
        accepted_by = next((instance for instance in ("head", "review", "tutor", "teacher")
                            if self[f"{instance}_answered_by_id"]), False) if self.state == "accepted" else False
        labels = {"teacher": _("Teacher"), "tutor": _("Tutor"), "review": _("Teacher (after the review)"), "head": _("Head of Studies")}
        answers = []
        for instance in ("teacher", "tutor", "review", "head"):
            user = self[f"{instance}_answered_by_id"]
            if not user:
                continue
            if instance == accepted_by:
                text = _("New grade: %(score)s", score=self.new_score)
            elif self[f"{instance}_reason_id"]:
                text = " ".join(filter(None, [self[f"{instance}_reason_id"].name + ".", self[f"{instance}_details"]]))
            else:
                text = _("Asked the teacher to review it again: %(message)s", message=self.review_message)
            answers.append((labels[instance], user.name, text))
        return answers

    def action_accept(self):
        return self._ems_answer_wizard("accept")

    def action_deny(self):
        return self._ems_answer_wizard("deny")

    def action_request_review(self):
        return self._ems_answer_wizard("review")

    def _ems_answer_wizard(self, decision):
        self.ensure_one()
        self._ems_check_can_answer()
        action = self.env["ir.actions.act_window"]._for_xml_id("ems.action_grade_claim_answer_wizard")
        action["context"] = {"default_claim_id": self.id, "default_decision": decision}
        return action

    def _ems_grades_portal_url(self):
        # The grades layout's button (ems.mail_layout_grades): the student's own link.
        return self.student_id._ems_grades_portal_url()


class EmsGradeClaimAnswerWizard(models.TransientModel):
    _name = "ems.grade_claim.answer_wizard"
    _description = "Answer a grade claim: accept it with the corrected grade, deny it with a reason, or (the tutor) ask the teacher to review it again."

    claim_id = fields.Many2one(string="Claim", comodel_name="ems.grade_claim", required=True, ondelete="cascade")
    kind = fields.Selection(related="claim_id.kind")
    claim_state = fields.Selection(related="claim_id.state")
    claimed_score = fields.Integer(related="claim_id.claimed_score")
    decision = fields.Selection(string="Decision", selection=[
        ("accept", "Accept"), ("deny", "Deny"), ("review", "Ask the teacher to review it again")], required=True, default="accept")
    new_score = fields.Integer(string="Corrected grade")
    reason_id = fields.Many2one(string="Reason", comodel_name="ems.grade_claim.denial_reason",
                                default=lambda self: self.env["ems.grade_claim.denial_reason"].default_reason())
    requires_details = fields.Boolean(related="reason_id.requires_details")
    details = fields.Text(string="Details")
    message = fields.Text(string="Message for the teacher")
    head_talked = fields.Boolean(string="I have talked to the teacher")
    head_talk_note = fields.Text(string="About the talk with the teacher",
                                 help="What was agreed with the teacher, or why it was not possible to talk to them.")

    def action_confirm(self):
        self.ensure_one()
        if self.decision == "accept":
            self.claim_id.ems_accept(self.new_score, self.head_talked, self.head_talk_note)
        elif self.decision == "review":
            self.claim_id.ems_request_review(self.message)
        else:
            self.claim_id.ems_deny(self.reason_id, self.details)
        return {"type": "ir.actions.act_window_close"}
