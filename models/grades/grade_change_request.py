# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .grade_subject import EVALUATED_DOMAIN, UNPUBLISHED_STATES

ANSWER_TASK = "ems.mail_activity_grade_change_request_answer"
# While the evaluation is ready to publish or published: before, the teacher or the tutor changes the grade;
# once final nobody does (developer, issue #1051: there has been more than enough time to ask).
REQUEST_STATES = ("ready", "published")


class EmsGradeChangeRequest(models.Model):
    """A teacher or a tutor asks the Head of Studies to change a student's grades in a subject once
    they can no longer change them themselves (issue #1051). Accepting writes exactly the grades
    asked; nothing else of the evaluation opens. Nobody writes it directly: every step is a method
    that checks who takes it. See docs/en/developers/grades/grade_change_request.md."""
    _name = "ems.grade_change_request"
    _description = "Grade change request"
    _inherit = ["mail.thread", "mail.activity.mixin", "ems.grade_decision_mixin", 'ems.course_data_mixin']
    _ems_course_from = ('grade_subject_id',)
    _order = "create_date desc, id desc"

    grade_subject_id = fields.Many2one(string="Evaluation session", comodel_name="ems.grade_subject", required=True,
                                       ondelete="cascade", index=True)
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", required=True, index=True)
    group_id = fields.Many2one(string="Group", related="grade_subject_id.group_id", store=True)
    subject_id = fields.Many2one(string="Subject", related="grade_subject_id.subject_id", store=True)
    round = fields.Selection(string="Round", related="grade_subject_id.round", store=True)
    line_ids = fields.One2many(string="Grades to change", comodel_name="ems.grade_change_request.line", inverse_name="request_id")
    reason = fields.Text(string="Reason", required=True, help="Why the grade has to change.")
    requested_by_id = fields.Many2one(string="Requested by", comodel_name="res.users", readonly=True, default=lambda self: self.env.user)
    state = fields.Selection(string="State", selection=[
        ("pending", "Pending"), ("accepted", "Accepted"), ("denied", "Denied"), ("withdrawn", "Withdrawn"),
    ], default="pending", required=True, tracking=True, index=True)
    answered_by_id = fields.Many2one(string="Answered by", comodel_name="res.users", readonly=True)
    answer_date = fields.Date(string="Answered on", readonly=True)
    answer_note = fields.Text(string="Why it was denied", readonly=True)

    can_answer = fields.Boolean(string="Can answer", compute="_compute_user_rights")
    can_withdraw = fields.Boolean(string="Can withdraw", compute="_compute_user_rights")
    has_changed = fields.Boolean(string="Changed since it was requested", compute="_compute_has_changed")
    is_overridden = fields.Boolean(string="Centre grade typed by hand", compute="_compute_is_overridden", compute_sudo=True)

    # --- computes -----------------------------------------------------------------------------------

    @api.depends_context("uid")
    @api.depends("state", "requested_by_id", "student_id.tutor_id", "grade_subject_id.state")
    def _compute_user_rights(self):
        for request in self:
            pending = request.state == "pending"
            request.can_answer = pending and request.sudo().grade_subject_id.state in REQUEST_STATES and request._ems_user_mediates()
            request.can_withdraw = pending and request.requested_by_id == self.env.user

    @api.depends("state", "line_ids.has_changed")
    def _compute_has_changed(self):
        for request in self:
            request.has_changed = request.state == "pending" and any(request.line_ids.mapped("has_changed"))

    @api.depends("grade_subject_id", "student_id")
    def _compute_is_overridden(self):
        # The centre grade does not follow the outcomes then. One search for every request.
        overridden = {(line.grade_subject_id.id, line.student_id.id) for line in self.env["ems.grade_subject_line"].search([
            ("grade_subject_id", "in", self.grade_subject_id.ids), ("student_id", "in", self.student_id.ids), ("is_overridden", "=", True)])}
        for request in self:
            request.is_overridden = (request.grade_subject_id.id, request.student_id.id) in overridden

    @api.depends("student_id.name", "subject_id.acronym", "subject_id.name")
    def _compute_display_name(self):
        for request in self:
            request.display_name = f"{request.student_id.name} - {request.subject_id.acronym or request.subject_id.name}"

    # --- what can be asked --------------------------------------------------------------------------

    @api.model
    def _ems_user_request_states(self):
        """The states in which the user cannot change a grade but may ask for it. Whoever still can
        does not need to ask: the Head of Studies until it is published, an administrator always."""
        if self.env.user.has_group("ems.group_academic_admin"):
            return []
        manages = self.env["ems.grade_subject"]._ems_user_manages_sessions()
        return [state for state in REQUEST_STATES if not (manages and state in UNPUBLISHED_STATES)]

    @api.model
    def _ems_user_subject_lines_domain(self):
        """The subject lines (a student in a subject) whose grades the user may ask to change: their
        own subjects', and any of the students they act as tutor of."""
        return [("evaluation_state", "in", self._ems_user_request_states()), *EVALUATED_DOMAIN,
                "|", ("grade_subject_id.teaching_user_ids", "=", self.env.uid),
                ("student_id.tutor_id.tutor_scope_user_ids", "=", self.env.uid)]

    @api.model
    def _ems_requestable_lines(self, session, student):
        """The student's outcome grades in this session that may be asked to change (sudo). Not the ones
        nobody may change (passed in an earlier evaluation, a loss of continuous assessment carried
        over), nor those already being settled: in another request, or in the student's claim."""
        lines = self.env["ems.grade_outcome_line"].sudo().search([
            ("grade_subject_id", "=", session.id), ("student_id", "=", student.id)], order="outcome_id")
        requested = self.sudo().search([
            ("grade_subject_id", "=", session.id), ("student_id", "=", student.id), ("state", "=", "pending")]).line_ids.outcome_line_id
        return lines.filtered(lambda line: not line.is_locked and not line.is_pdac_carried) - requested - self._ems_claimed_lines(lines)

    @api.model
    def _ems_claimed_lines(self, lines):
        """Those of `lines` (one student's, in one session) with an unanswered claim; all of them when
        it is the final grade that is claimed."""
        Claim = self.env["ems.grade_claim"].sudo()
        claims = Claim.search([
            ("state", "in", Claim._ems_pending_states()), ("student_id", "in", lines.student_id.ids),
            "|", ("grade_subject_id", "in", lines.grade_subject_id.ids), ("target_session_id", "in", lines.grade_subject_id.ids),
        ]).filtered(lambda claim: claim._ems_session() in lines.grade_subject_id)
        if "final" in claims.mapped("kind"):
            return lines
        return lines.filtered(lambda line: line.outcome_id in claims.outcome_id)

    # --- filing -------------------------------------------------------------------------------------

    @api.model
    def _ems_file(self, session, student, scores, reason):
        """File a request of the current user: `scores` is {outcome line id: the grade it should have}.
        Everything is checked here, whatever the box offered. Returns the request (sudo)."""
        reason = (reason or "").strip()
        if not reason:
            raise UserError(_("Explain why the grade has to change."))
        if not self.env["ems.grade_subject_line"].sudo().search_count(
                [("grade_subject_id", "=", session.id), ("student_id", "=", student.id)] + self._ems_user_subject_lines_domain(), limit=1):
            raise UserError(_("You cannot ask for this grade to be changed. Only the teachers of the subject and the student's tutor "
                              "can, while the evaluation is ready to publish or published and they cannot change it themselves."))
        requestable = {line.id: line for line in self._ems_requestable_lines(session, student)}
        if set(scores) - set(requestable):
            raise UserError(_("Some of these grades cannot be changed now: they were passed in an earlier evaluation, or there is "
                              "already a request or a claim about them waiting for an answer."))
        changes = {requestable[line_id]: score for line_id, score in scores.items()
                   if not requestable[line_id].is_scored or requestable[line_id].is_pdac or requestable[line_id].score != score}
        if not changes:
            raise UserError(_("Enter the new grade of at least one learning outcome."))
        if any(not 0 <= score <= 10 for score in changes.values()):
            raise UserError(_("The score must be within the range [0, 10]."))
        request = self.sudo().create({
            "grade_subject_id": session.id,
            "student_id": student.id,
            "reason": reason,
            "requested_by_id": self.env.user.id,
            "line_ids": [(0, 0, {"outcome_line_id": line.id, "old_grade": line._ems_grade_label(), "new_score": score})
                         for line, score in changes.items()],
        })
        request._ems_sync_answer_task()
        teachers = request.grade_subject_id.teaching_user_ids
        if self.env.user not in teachers:
            request._ems_queue_notice(teachers, lambda env: env._(
                "%(user)s has asked the Head of Studies to change grades of %(student)s in %(subject)s: %(changes)s.", **request._ems_notice_values(env)))
        return request

    # --- answering ----------------------------------------------------------------------------------

    def _ems_check_can_answer(self):
        for request in self:
            if not request._ems_user_mediates():
                raise AccessError(_("Only the Head of Studies above the student's tutor can answer this request."))
            if request.state != "pending":
                raise UserError(_("This request has already been answered or withdrawn."))
            if request.sudo().grade_subject_id.state not in REQUEST_STATES:
                raise UserError(_("A request can only be answered while the evaluation is ready to publish or published."))

    def action_accept(self):
        """Write the grades asked, and only those."""
        self.ensure_one()
        self._ems_check_can_answer()
        request = self._ems_correcting()
        if self._ems_claimed_lines(request.line_ids.outcome_line_id):
            raise UserError(_("The student has claimed this grade and the claim is not answered yet: settle the claim first."))
        for line in request.line_ids:
            line.outcome_line_id.write({"score": line.new_score, "is_scored": True})
        self._ems_close("accepted")
        self._ems_log_change()
        # Before publishing, the student has not seen the grade that changes.
        if self.sudo().grade_subject_id.state == "published":
            self._ems_mail_student("ems.email_template_grade_changed")
        return True

    def ems_deny(self, note):
        self.ensure_one()
        self._ems_check_can_answer()
        note = (note or "").strip()
        if not note:
            raise UserError(_("Explain why the request is denied."))
        self._ems_close("denied", answer_note=note)
        return True

    def action_deny(self):
        self.ensure_one()
        self._ems_check_can_answer()
        action = self.env["ir.actions.act_window"]._for_xml_id("ems.action_grade_change_request_deny_wizard")
        action["context"] = {"default_request_id": self.id}
        return action

    def action_withdraw(self):
        self.ensure_one()
        if self.requested_by_id != self.env.user:
            raise AccessError(_("Only whoever made the request can withdraw it."))
        if self.state != "pending":
            raise UserError(_("This request has already been answered or withdrawn."))
        self.sudo().state = "withdrawn"
        self.sudo()._ems_sync_answer_task()
        return True

    def _ems_close(self, state, **vals):
        request = self.sudo()
        request.write({"state": state, "answered_by_id": self.env.user.id,
                       "answer_date": self.env["ems.datetime_utils"].get_local_today(), **vals})
        request._ems_sync_answer_task()
        users = request.requested_by_id | request.grade_subject_id.teaching_user_ids | request.student_id.tutor_id.acting_user_ids
        if state == "accepted":
            compose = lambda env: env._("%(user)s has changed grades of %(student)s in %(subject)s: %(changes)s.", **request._ems_notice_values(env))
        else:
            compose = lambda env: env._("%(user)s has denied the request to change grades of %(student)s in %(subject)s: %(note)s",
                                        note=request.answer_note, **request._ems_notice_values(env))
        request._ems_queue_notice(users - self.env.user, compose)

    # --- telling everybody --------------------------------------------------------------------------

    def _ems_sync_answer_task(self):
        """A quiet task (the daily summary tells its owners), due the day the request is made. Withdrawn,
        it just goes away; answered, it is done."""
        self.ensure_one()
        users = self._ems_head_users() if self.state == "pending" else self.env["res.users"]
        self._ems_sync_user_tasks(self.env.ref(ANSWER_TASK), users, self.env["ems.datetime_utils"].get_local_today(),
                                  done=self.state in ("accepted", "denied"))

    def _ems_notice_values(self, env):
        return {"user": env.user.name, "student": self.student_id.name, "subject": self.subject_id.with_env(env).name,
                "changes": self.with_env(env)._ems_changes_text()}

    def _ems_changes_text(self):
        """'RA1: 4 → 6, RA2: Not graded → 7'."""
        return ", ".join(f"{line.outcome_id.acronym}: {line.old_grade_text} → {line.new_score}" for line in self.line_ids)

    def _ems_queue_notice(self, users, compose):
        """In the daily summary of each of `users`; `compose(env)` writes it in their language."""
        self.env["ems.info_notice"]._ems_queue(
            users, self, lambda user: compose(self.sudo().with_context(lang=user.lang or self.env.lang).env))

    def _ems_log_change(self):
        """The evaluation's conversation keeps who asked, who accepted and each grade before and after."""
        request = self.sudo()
        request.grade_subject_id.evaluation_id.message_post(subtype_xmlid="mail.mt_note", body=Markup("<p>%s</p><p>%s</p>") % (
            _("Grades of %(student)s in %(subject)s changed at the request of %(requester)s: %(changes)s.",
              student=request.student_id.name, subject=request.subject_id.name, requester=request.requested_by_id.name,
              changes=request._ems_changes_text()),
            _("Reason: %(reason)s", reason=request.reason)))


class EmsGradeChangeRequestLine(models.Model):
    _name = "ems.grade_change_request.line"
    _inherit = ['ems.course_data_mixin']
    _ems_course_from = ('request_id',)
    _description = "Grade change request: one learning outcome."
    _order = "outcome_id, id"

    request_id = fields.Many2one(string="Request", comodel_name="ems.grade_change_request", required=True, ondelete="cascade", index=True)
    outcome_line_id = fields.Many2one(string="Learning outcome grade", comodel_name="ems.grade_outcome_line", required=True, ondelete="cascade", index=True)
    outcome_id = fields.Many2one(string="Learning outcome", related="outcome_line_id.outcome_id", store=True)
    old_grade = fields.Char(string="Stored grade when requested", readonly=True, help="Empty when it was not graded.")
    old_grade_text = fields.Char(string="Grade when requested", compute="_compute_current_grade", compute_sudo=True)
    current_grade = fields.Char(string="Current grade", compute="_compute_current_grade", compute_sudo=True)
    new_score = fields.Integer(string="New grade", required=True)
    has_changed = fields.Boolean(string="Changed since it was requested", compute="_compute_current_grade", compute_sudo=True)

    @api.depends_context("lang")
    @api.depends("old_grade", "outcome_line_id.score", "outcome_line_id.is_scored", "outcome_line_id.is_pdac")
    def _compute_current_grade(self):
        blank = _("Not graded")
        for line in self:
            current = line.outcome_line_id._ems_grade_label()
            line.current_grade = current or blank
            line.old_grade_text = line.old_grade or blank
            line.has_changed = (current or "") != (line.old_grade or "")


class EmsGradeChangeRequestWizard(models.TransientModel):
    """The box the evaluation screen opens. It only offers what _ems_file() accepts, which checks it
    again."""
    _name = "ems.grade_change_request.wizard"
    _description = "Ask the Head of Studies to change a grade."

    evaluation_id = fields.Many2one(string="Evaluation", comodel_name="ems.grade_evaluation", required=True, ondelete="cascade")
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", required=True, ondelete="cascade")
    # By subject, not by session: a tutor cannot read the session of a module taken with another group.
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", required=True, ondelete="cascade")
    available_student_ids = fields.Many2many(string="Available students", comodel_name="res.partner", compute="_compute_available_student_ids")
    available_subject_ids = fields.Many2many(string="Available subjects", comodel_name="ems.subject", compute="_compute_available_subject_ids")
    line_ids = fields.One2many(string="Grades", comodel_name="ems.grade_change_request.wizard_line", inverse_name="wizard_id")
    reason = fields.Text(string="Reason", required=True)

    @api.depends("evaluation_id")
    def _compute_available_student_ids(self):
        for wizard in self:
            wizard.available_student_ids = wizard._ems_subject_lines().student_id

    @api.depends("evaluation_id", "student_id")
    def _compute_available_subject_ids(self):
        for wizard in self:
            wizard.available_subject_ids = wizard._ems_subject_lines(wizard.student_id).subject_id if wizard.student_id else False

    def _ems_subject_lines(self, student=None):
        """What the user may ask about in this evaluation (sudo)."""
        self.ensure_one()
        domain = self.evaluation_id._ems_request_domain()
        if student:
            domain += [("student_id", "=", student.id)]
        return self.env["ems.grade_subject_line"].sudo().search(domain)

    @api.model
    def default_get(self, fields_list):
        """The student on screen, unless the user has nothing to ask about them (a teacher sees the
        whole group), or the only one there is."""
        defaults = super().default_get(fields_list)
        if defaults.get("evaluation_id"):
            students = self.new({"evaluation_id": defaults["evaluation_id"]}).available_student_ids.ids
            if defaults.get("student_id") not in students:
                defaults["student_id"] = students[0] if len(students) == 1 else False
        return defaults

    @api.onchange("student_id", "subject_id")
    def _onchange_student_subject(self):
        # _origin: read from a record not saved yet, the subjects carry provisional ids, which match no real one.
        subjects = self.available_subject_ids._origin
        if self.subject_id not in subjects:
            self.subject_id = subjects if len(subjects) == 1 else False
        session = self._ems_session()
        lines = self.env["ems.grade_change_request"]._ems_requestable_lines(session, self.student_id) if session else []
        self.line_ids = [(5, 0, 0)] + [(0, 0, {"outcome_line_id": line.id, "new_grade": "keep"}) for line in lines]

    def _ems_session(self):
        """The session of the chosen student and subject (sudo), the evaluation's own group first."""
        lines = self._ems_subject_lines(self.student_id).filtered(lambda line: line.subject_id == self.subject_id) \
            if self.student_id and self.subject_id else self.env["ems.grade_subject_line"]
        sessions = lines.grade_subject_id
        return (sessions.filtered(lambda session: session.group_id == self.evaluation_id.sudo().group_id) or sessions)[:1]

    def action_send(self):
        self.ensure_one()
        session = self._ems_session()
        if not session:
            raise UserError(_("Choose the student and the subject."))
        self.env["ems.grade_change_request"]._ems_file(session, self.student_id, {
            line.outcome_line_id.id: int(line.new_grade) for line in self.line_ids if line.new_grade != "keep"}, self.reason)
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"type": "success", "message": _("Request sent to the Head of Studies. You will find the answer in your daily summary."),
                       "next": {"type": "ir.actions.act_window_close"}},
        }


class EmsGradeChangeRequestWizardLine(models.TransientModel):
    _name = "ems.grade_change_request.wizard_line"
    _description = "Ask the Head of Studies to change a grade: one learning outcome."

    wizard_id = fields.Many2one(comodel_name="ems.grade_change_request.wizard", required=True, ondelete="cascade")
    outcome_line_id = fields.Many2one(string="Learning outcome grade", comodel_name="ems.grade_outcome_line", required=True, ondelete="cascade")
    outcome_name = fields.Char(string="Learning outcome", compute="_compute_grade", compute_sudo=True)
    current_grade = fields.Char(string="Current grade", compute="_compute_grade", compute_sudo=True)
    # A choice and not a number: "No change" is said, where a number would read 0.
    new_grade = fields.Selection(string="New grade", selection=[("keep", "No change")] + [(str(score), str(score)) for score in range(11)],
                                 required=True, default="keep")

    @api.depends_context("lang", "uid")
    @api.depends("outcome_line_id")
    def _compute_grade(self):
        """In sudo (a tutor cannot read the sessions of other groups), so only for the grades the user
        may ask about: anyone could put any other grade in a row of their own."""
        blank = _("Not graded")
        grades = self.outcome_line_id
        askable = {(line.grade_subject_id.id, line.student_id.id) for line in self.env["ems.grade_subject_line"].search([
            ("grade_subject_id", "in", grades.grade_subject_id.ids), ("student_id", "in", grades.student_id.ids),
            *self.env["ems.grade_change_request"]._ems_user_subject_lines_domain()])}
        for line in self:
            grade = line.outcome_line_id
            allowed = (grade.grade_subject_id.id, grade.student_id.id) in askable
            line.outcome_name = f"{grade.outcome_id.acronym}. {grade.outcome_id.name}" if allowed else False
            line.current_grade = (grade._ems_grade_label() or blank) if allowed else False


class EmsGradeChangeRequestDenyWizard(models.TransientModel):
    _name = "ems.grade_change_request.deny_wizard"
    _description = "Deny a grade change request, with the reason."

    request_id = fields.Many2one(string="Request", comodel_name="ems.grade_change_request", required=True, ondelete="cascade")
    note = fields.Text(string="Reason", required=True)

    def action_confirm(self):
        self.ensure_one()
        self.request_id.ems_deny(self.note)
        return {"type": "ir.actions.act_window_close"}
