# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

from .grade_outcome_line import check_typed_grade_fields
from .grade_subject import SECOND_SITTING
from ..shared.server_flag import server_flag

# What a grade grid types (issue #1069); the rest of a line is EMS's own.
SUBJECT_TYPED_FIELDS = {"external_score", "external_is_scored", "internal_score", "is_overridden", "notes"}


class EmsGradeSubjectLine(models.Model):
    _name = "ems.grade_subject_line"
    _inherit = ['ems.course_data_mixin']
    _ems_course_from = ('grade_subject_id',)
    _ems_transition_scope = "t.student_id = ANY(%(students)s)"
    _description = "Grade subject line: a student's subject grade within a grade session (computed from outcomes, teacher can override)."
    _order = "student_id asc"

    grade_subject_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_subject", required=True, ondelete="cascade", index=True)
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", related="grade_subject_id.subject_id", store=False)
    subject_name = fields.Char(string="Subject name", related="subject_id.display_name", store=False)
    # Issue #1014: through sudo (a related field), since a tutor reads the lines of a module their
    # students take with another group, not its session.
    teacher_names = fields.Char(string="Teachers' names", related="grade_subject_id.teacher_names")
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]", index=True)
    student_firstname = fields.Char(string="First name", related="student_id.firstname", store=False)
    student_lastname = fields.Char(string="Last name", related="student_id.lastname", store=False)
    image_1920 = fields.Binary(string="Image", related="student_id.image_1920")

    # Copied from the planning, not related: a published or finalised evaluation keeps the weights
    # it was published with (issue #926, ems.grade_subject._ems_refresh_weights).
    internal_ponderation = fields.Float(string="Internal ponderation (%)", compute="_compute_main_ponderations", store=True)
    external_ponderation = fields.Float(string="External ponderation (%)", compute="_compute_main_ponderations", store=True)
    is_overridden = fields.Boolean(string="Overridden", default=False, help="When set, the internal grade typed by hand is kept; otherwise it is computed from the outcomes.")
    internal_score = fields.Integer(string="Internal score", compute="_compute_internal_score", store=True, readonly=False, help="Internal grade (from the outcomes). Computed unless the teacher overrides it.")
    internal_is_scored = fields.Boolean(string="Internal scored", compute="_compute_internal_is_scored", store=True, help="Whether the internal grade is informed (an outcome scored, or the teacher overrode it).")
    internal_is_complete = fields.Boolean(string="Internal complete", compute="_compute_internal_is_complete", store=True, help="Whether every learning outcome has been evaluated (or the internal grade was overridden). An incomplete internal grade is orientative.")
    # What the asterisk marks (issue #929): the centre grade, and the final one that comes from it.
    internal_is_provisional = fields.Boolean(string="Internal orientative", compute="_compute_internal_is_provisional", store=True, help="Whether some learning outcome behind the internal grade is not evaluated yet or has an orientative grade.")
    # Issue #934: not sitting is not failing - the sitting is not used up, and Esfera gets "NP".
    is_not_sat = fields.Boolean(string="Did not sit", compute="_compute_is_not_sat", store=True,
                                help="Second sitting with no outcome evaluated in it: the final grade is NP.")
    external_score = fields.Integer(string="External score", default=0, help="External grade (e.g. work placement); informed manually.")
    external_is_scored = fields.Boolean(string="External scored", default=False, help="Whether the external grade has been informed (an empty external grade is excluded from the subject grade).")
    computed_score = fields.Integer(string="Computed grade", compute="_compute_computed_score", store=True, help="Suggested subject grade applying the planning ponderations.")
    computed_is_scored = fields.Boolean(string="Computed scored", compute="_compute_computed_score", store=True, help="Whether every weighted component (internal / external) required by the planning has been informed.")
    final_score = fields.Integer(string="Final grade", compute="_compute_computed_score", store=True, help="Final subject grade (equal to the computed grade).")
    has_final = fields.Boolean(string="Has final", compute="_compute_has_final", store=True, help="Whether there is a final grade (the computed grade is available).")
    notes = fields.Char(string="Comments", help="Free per-student remark for this subject grade.")
    # Mirrored from the student's completed convalidations (ems.convalidation.line._ems_sync_grades):
    # a convalidated subject is passed and complete, with the grade the resolution carries,
    # whatever its outcomes say.
    is_convalidated = fields.Boolean(string="Convalidated", default=False, readonly=True,
                                     help="The subject is convalidated for this student.")
    convalidation_grade = fields.Integer(string="Convalidation grade", default=0, readonly=True,
                                         help="Grade the convalidation was resolved with, 0 when it has none. "
                                              "Only meaningful while 'Convalidated' is set.")
    # Issue #1079: only the centre part is convalidated, with convalidation_grade; the final grade
    # waits for the work placement, as in any other module.
    convalidated_without_em = fields.Boolean(string="Convalidated without the placement", default=False, readonly=True,
                                             help="The convalidation leaves the work placement (EM) to be graded.")
    # Issue #1091: the grades typed before are kept and hidden behind "VR"; none can be typed meanwhile.
    # Mirrored as is_convalidated (ems.convalidation.line._ems_sync_grades).
    convalidation_requested = fields.Boolean(string="Convalidation requested", default=False, readonly=True,
                                             help="The student has asked to convalidate the subject and the request is still to be resolved.")
    # {learning outcome id: grade} as resolved, which the grade views show instead of the outcomes graded here.
    convalidated_outcomes = fields.Json(string="Convalidated outcomes", compute="_compute_convalidated_outcomes")

    # Read by the tutors' view, whose rows belong to several sessions.
    can_override = fields.Boolean(string="Can override the centre grade", related="grade_subject_id.can_override")

    # Used only for access-rule filtering.
    teacher_id = fields.Many2one(string="Teacher", related="grade_subject_id.teacher_id", store=False)
    # Read by the tutors' view (issue #878), which groups the students by the group whose tutor
    # follows them and may show subjects of several groups' sessions.
    tutorship_group_id = fields.Many2one(string="Tutorship group", related="student_id.tutorship_group_id")
    # Both stored so the tutors' view can filter by them: a search through grade_subject_id applies
    # the session's record rules, which hide the sessions of other groups from the tutor.
    round = fields.Selection(string="Round", related="grade_subject_id.round", store=True)
    evaluation_state = fields.Selection(string="Evaluation state", related="grade_subject_id.state", store=True)

    @api.depends(
        "is_overridden",
        "grade_subject_id.grade_outcome_line_ids.score",
        "grade_subject_id.grade_outcome_line_ids.is_scored",
        "grade_subject_id.grade_outcome_line_ids.ponderation",
        "grade_subject_id.round",
    )
    def _compute_internal_score(self):
        # Computed-but-writable: computed from the outcomes unless the teacher overrides it, in which case
        # the manual value is kept until the override is cleared.
        outcomes = self._ems_outcome_lines_by_student()
        for subject_line in self:
            if subject_line.is_overridden:
                continue
            lines = outcomes[subject_line._ems_outcome_key()]
            scored = lines.filtered("is_scored")
            internal = self._internal_from_outcomes([(line.score, line.ponderation) for line in scored])
            # An outcome not sat in the second sitting fails the module (issue #934).
            if subject_line.grade_subject_id.round == SECOND_SITTING and lines - scored:
                internal = min(internal, 4)
            subject_line.internal_score = internal

    @api.model
    def _internal_from_outcomes(self, scored_outcomes):
        # Internal grade from the (score, ponderation) pairs of the outcomes that HAVE been
        # evaluated (passed or failed): their weighted average, renormalized to their own
        # ponderations and expressed on a 0-10 scale. Outcomes still pending are left out, so an
        # incomplete evaluation yields a provisional grade rather than counting the missing ones
        # as zeros. The grade is a whole number (round half up).
        # Shared with the archived history (ems.student.year_record.subject._recompute_from_outcomes),
        # which recomputes a grade reviewd subject from its frozen outcomes: the formula must be the
        # same one in both places.
        scored_pond = sum(ponderation for _score, ponderation in scored_outcomes)
        if not scored_pond:
            return 0
        internal = int(sum(score * ponderation for score, ponderation in scored_outcomes) / scored_pond + 0.5)
        # A failed evaluated outcome (score below 5) means the subject cannot be passed: the internal
        # grade is capped at 4.
        if any(score < 5 for score, _ponderation in scored_outcomes) and internal > 4:
            internal = 4
        return internal

    @api.depends("grade_subject_id.planning_id")
    def _compute_main_ponderations(self):
        for subject_line in self:
            planning = subject_line.grade_subject_id.planning_id
            subject_line.internal_ponderation = planning.internal_ponderation
            subject_line.external_ponderation = planning.external_ponderation

    def _ems_outcome_key(self):
        return (self.grade_subject_id.id, self.student_id.id)

    def _ems_outcome_lines_by_student(self):
        """{(session id, student id): outcome lines} for every session of these subject lines,
        built once per batch: filtering the session's outcome lines for each student made the
        computes quadratic in the session's size (issue #878: 52 sessions took 28 s to create)."""
        by_student = defaultdict(lambda: self.env["ems.grade_outcome_line"])
        for line in self.grade_subject_id.grade_outcome_line_ids:
            by_student[(line.grade_subject_id.id, line.student_id.id)] |= line
        return by_student

    @api.depends(
        "is_overridden",
        "grade_subject_id.grade_outcome_line_ids.is_scored",
    )
    def _compute_internal_is_scored(self):
        # Kept apart from _compute_internal_score: writing the (computed-writable) internal_score would
        # skip a shared compute and leave this flag stale.
        outcomes = self._ems_outcome_lines_by_student()
        for subject_line in self:
            if subject_line.is_overridden:
                subject_line.internal_is_scored = True
            else:
                subject_line.internal_is_scored = any(outcomes[subject_line._ems_outcome_key()].mapped("is_scored"))

    @api.depends(
        "is_overridden",
        "is_convalidated",
        "grade_subject_id.grade_outcome_line_ids.is_scored",
        "grade_subject_id.round",
    )
    def _compute_internal_is_complete(self):
        # Kept apart from _compute_internal_score for the same reason as _compute_internal_is_scored: the
        # writable internal_score would skip a shared compute and leave this flag stale.
        outcomes = self._ems_outcome_lines_by_student()
        for subject_line in self:
            if subject_line.is_overridden or subject_line.is_convalidated:
                subject_line.internal_is_complete = True
                continue
            lines = outcomes[subject_line._ems_outcome_key()]
            # In the second sitting a blank outcome is one not sat, nothing left to evaluate (#934).
            subject_line.internal_is_complete = bool(lines) and (
                subject_line.grade_subject_id.round == SECOND_SITTING or all(line.is_scored for line in lines))

    @api.depends(
        "is_overridden",
        "is_convalidated",
        "internal_is_scored",
        "internal_is_complete",
        "grade_subject_id.grade_outcome_line_ids.is_provisional",
    )
    def _compute_internal_is_provisional(self):
        outcomes = self._ems_outcome_lines_by_student()
        for subject_line in self:
            subject_line.internal_is_provisional = bool(
                not (subject_line.is_overridden or subject_line.is_convalidated) and subject_line.internal_is_scored
                and (not subject_line.internal_is_complete
                     or any(outcomes[subject_line._ems_outcome_key()].mapped("is_provisional"))))

    @api.model
    def _final_from_parts(self, internal_score, internal_is_scored, external_score, external_is_scored, internal_ponderation, external_ponderation):
        # Weighted subject grade from its internal / external parts; returns (score, is_scored).
        # Shared with the archived history (ems.student.year_record.subject.apply_external_grade),
        # which completes a pending final with the weights frozen in the record: the formula must
        # be the same one in both places.
        internal_weight = internal_ponderation / 100.0
        external_weight = external_ponderation / 100.0
        # The computed grade needs every weighted component to be informed: a component only counts
        # as required when its ponderation is greater than 0 (e.g. subjects with no work placement
        # carry a 0% external weight and never need an external grade).
        internal_ok = internal_is_scored or internal_weight == 0
        external_ok = external_is_scored or external_weight == 0
        if not (internal_ok and external_ok and (internal_is_scored or external_is_scored)):
            # A failed centre part fails the module whatever the placement turns out to be: the
            # grade is definitive and only the placement stays pending (issue #927).
            if internal_weight > 0 and internal_is_scored and internal_score < 5:
                return int(internal_score), True
            return 0, False
        # Round half up (int(x + 0.5)).
        computed = int(internal_score * internal_weight + external_score * external_weight + 0.5)
        # The subject can only be passed when every weighted part is passed (>= 5): if the
        # internal or external part is failed, the computed grade is capped at 4.
        failed_part = (internal_weight > 0 and internal_score < 5) or (external_weight > 0 and external_score < 5)
        if failed_part and computed > 4:
            computed = 4
        return computed, True

    @api.depends(
        "internal_score",
        "internal_is_scored",
        "external_score",
        "external_is_scored",
        "internal_ponderation",
        "external_ponderation",
        "is_convalidated",
        "convalidation_grade",
        "convalidated_without_em",
    )
    def _compute_computed_score(self):
        for subject_line in self:
            if subject_line.is_convalidated and not subject_line.convalidated_without_em:
                # 0 when convalidated without a grade: the grade views read it as a plain CV.
                subject_line.computed_score = subject_line.final_score = subject_line.convalidation_grade
                subject_line.computed_is_scored = True
                continue
            planned = subject_line.grade_subject_id.planning_id
            internal_ponderation = subject_line.internal_ponderation if planned else 100.0
            external_ponderation = subject_line.external_ponderation if planned else 0.0
            centre = (subject_line.convalidation_grade, True) if subject_line.is_convalidated \
                else (subject_line.internal_score, subject_line.internal_is_scored)
            subject_line.computed_score, subject_line.computed_is_scored = self._final_from_parts(
                *centre,
                subject_line.external_score, subject_line.external_is_scored,
                internal_ponderation, external_ponderation)
            # Assigned in the same compute (not aliased from a separate one): a stored
            # compute that only reads another stored compute of the same model can flush
            # stale when both are pending in the same transaction (the re-mark triggered
            # by the dependency is suppressed while the field is protected).
            subject_line.final_score = subject_line.computed_score

    @api.depends("is_overridden", "is_convalidated", "grade_subject_id.round",
                 "grade_subject_id.grade_outcome_line_ids.is_scored",
                 "grade_subject_id.grade_outcome_line_ids.is_lock_released")
    def _compute_is_not_sat(self):
        # Sat: some grade in an outcome that did not come already passed (locked) from before.
        second = self.filtered(lambda line: line.grade_subject_id.round == SECOND_SITTING
                               and not (line.is_overridden or line.is_convalidated))
        second.grade_subject_id.grade_outcome_line_ids.mapped("is_locked")  # one search for all of them
        outcomes = second._ems_outcome_lines_by_student()
        for subject_line in self:
            subject_line.is_not_sat = subject_line in second and not any(
                line.is_scored and not line.is_locked for line in outcomes[subject_line._ems_outcome_key()])

    @api.depends("computed_is_scored", "internal_is_complete", "is_not_sat")
    def _compute_has_final(self):
        for subject_line in self:
            # A final grade only exists for a complete evaluation: every weighted component informed
            # (handled by computed_is_scored) AND every outcome evaluated or the internal grade overridden
            # (internal_is_complete). While the evaluation is incomplete the subject stays pending, with no
            # provisional final; the provisional grade is only shown on the internal ("Centre") column.
            subject_line.has_final = (subject_line.computed_is_scored and subject_line.internal_is_complete
                                      and not subject_line.is_not_sat)

    @api.depends("convalidated_without_em", "student_id", "grade_subject_id.subject_id")
    def _compute_convalidated_outcomes(self):
        pending = self.filtered("convalidated_without_em")
        grades = self.env["ems.convalidation.line"]._ems_convalidated_outcomes(pending.student_id) if pending else {}
        for subject_line in self:
            subject_line.convalidated_outcomes = subject_line.convalidated_without_em and grades.get(
                (subject_line.student_id.id, subject_line.grade_subject_id.subject_id.id), {})

    def write(self, vals):
        # open: scoped teachers/tutors; board: only the group's tutor; published and final: only admin.
        # The Head of Studies: any grade not published.
        # Exception — the work placement (EM) grade: it arrives when each student finishes the
        # internship, i.e. AFTER the rounds are closed, so the state guard would block the normal
        # case. The EM grading wizard (which does its own ownership check: tutor of the group,
        # secretary or admin) asks for the exception with this context key, which only server code
        # can raise (server_flag); it only lifts the guard for the external fields.
        if server_flag(self.env, 'ems_em_grading') and set(vals) <= {'external_score', 'external_is_scored'}:
            # Except while ready to publish (issue #921): only who manages the evaluation then.
            sessions = self.grade_subject_id
            if not sessions._ems_user_manages_sessions() and any(session.state == 'ready' for session in sessions):
                raise sessions._ems_ready_error()
            return super().write(vals)
        # Same for a convalidation: resolved by the Head of Studies whenever the Department answers,
        # whatever state the evaluation is in. Only what the convalidation says is let through, and the
        # placement grade of the ones that left it pending, which their academic record holds.
        if server_flag(self.env, 'ems_convalidation_sync') and set(vals) <= {
                'is_convalidated', 'convalidation_grade', 'convalidated_without_em', 'convalidation_requested',
                'external_score', 'external_is_scored'}:
            return super().write(vals)
        check_typed_grade_fields(self.env, vals, SUBJECT_TYPED_FIELDS)
        for subject_line in self:
            # An accepted grade claim writes its one grade in a published session (issue #879), in
            # sudo after checking who answers it: a context flag alone, which any RPC can send, is not enough.
            if not (self.env.su and self.env.context.get("ems_grade_claim_apply")):
                subject_line.grade_subject_id._ems_check_can_edit(subject_line.student_id)
        if set(vals) - {"notes"} and not server_flag(self.env, "ems_grade_import_bypass_lock"):
            self._ems_check_not_requested()
        # Overriding is not grading (issue #928). The official import runs as an administrator and an
        # accepted claim in sudo.
        if {"is_overridden", "internal_score"} & set(vals) and not self.env.su \
                and not all(self.grade_subject_id.mapped("can_override")):
            raise UserError(_("Only the Head of Studies above this teacher (until the evaluation is published) or an administrator can override the centre grade."))
        result = super().write(vals)
        if {"external_score", "external_is_scored"} & set(vals):
            self.filtered("convalidated_without_em")._ems_placement_to_record()
        return result

    def _ems_check_not_requested(self):
        """No grade is typed while the subject's convalidation is requested (issue #1091). EMS's own code
        (an accepted claim, the official import) still writes the hidden one."""
        blocked = self.filtered("convalidation_requested")[:1]
        if blocked and not self.env.su:
            raise UserError(_("%(student)s has requested the convalidation of %(subject)s: it cannot be graded until the request is resolved.",
                              student=blocked.student_id.name, subject=blocked.sudo().subject_id.display_name))

    def _ems_placement_to_record(self):
        """The placement of a module convalidated without it (issue #1079) is kept on the academic
        record of the course: one graded here, in an evaluation that still lists it, goes there too."""
        subject_records = self.env["ems.student.year_record.subject"].sudo()
        for subject_line in self:
            subject_records.search([
                ("record_id.student_id", "=", subject_line.student_id.id),
                ("subject_id", "=", subject_line.grade_subject_id.subject_id.id),
                ("record_id.is_provisional", "=", True), ("convalidated_without_em", "=", True),
            ]).apply_external_grade(subject_line.external_score, subject_line.external_is_scored)

    @api.model
    def _ems_placement_grade(self, student, subject):
        """The work placement grade the student already has in `subject` this course (its latest
        round's), None when it is not graded yet."""
        lines = self.sudo().search([
            ("student_id", "=", student.id), ("grade_subject_id.subject_id", "=", subject.id),
            ("external_is_scored", "=", True)])
        return max(lines, key=lambda line: line.round).external_score if lines else None

    @api.constrains("internal_score", "external_score", "final_score")
    def _check_scores(self):
        for subject_line in self:
            if subject_line.internal_score < 0 or subject_line.internal_score > 10:
                raise ValidationError(_("The internal score must be within the range [0, 10]."))
            if subject_line.external_score < 0 or subject_line.external_score > 10:
                raise ValidationError(_("The external score must be within the range [0, 10]."))
            if subject_line.final_score < 0 or subject_line.final_score > 10:
                raise ValidationError(_("The final grade must be within the range [0, 10]."))

    @api.depends("student_id")
    def _compute_display_name(self):
        for subject_line in self:
            subject_line.display_name = subject_line.student_id.display_name or ""
