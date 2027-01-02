# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

from ..shared.server_flag import server_flag

# Context flag only server code can raise (shared/server_flag.py): who may mark one student's grade.
STUDENT_MARK_FLAG = "ems_provisional_student"
STUDENT_MARK_FIELDS = ("is_provisional_student", "provisional_student_note")
# What a grade grid types (issue #1069); the rest of a line is EMS's own. The mark fields are dropped
# from whatever is sent unless server code sends them (_ems_without_student_mark).
OUTCOME_TYPED_FIELDS = {"score", "is_scored", "is_pdac", "is_provisional", *STUDENT_MARK_FIELDS}


def check_typed_grade_fields(env, vals, typed_fields):
    """Refuse a write of anything else than `typed_fields` on a grade line: a `readonly` field or a
    stored compute is only presentation, any RPC can write it. EMS's own code writes them in sudo."""
    if set(vals) - typed_fields and not (env.su or env.user.has_group("ems.group_academic_admin")):
        raise UserError(_("Only the grades and comments of a grade line can be changed."))


class EmsGradeOutcomeLine(models.Model):
    _name = "ems.grade_outcome_line"
    _inherit = ['ems.course_data_mixin']
    _ems_course_from = ('grade_subject_id',)
    _ems_transition_scope = "t.student_id = ANY(%(students)s)"
    _description = "Grade outcome line: a student's score for a single learning outcome within a grade session."
    _order = "student_id asc, outcome_id asc"

    grade_subject_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_subject", required=True, ondelete="cascade", index=True)
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", related="grade_subject_id.subject_id", store=False)
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]", index=True)
    student_firstname = fields.Char(string="First name", related="student_id.firstname", store=False)
    student_lastname = fields.Char(string="Last name", related="student_id.lastname", store=False)
    board_group_name = fields.Char(string="Evaluated at the board of", compute="_compute_board_group_name",
                                   help="Set when the student belongs to another group: its board discusses them.")
    image_1920 = fields.Binary(string="Image", related="student_id.image_1920")
    outcome_id = fields.Many2one(string="Outcome", comodel_name="ems.outcome", required=True)
    outcome_acronym = fields.Char(string="Outcome acronym", related="outcome_id.acronym", store=False)
    ponderation = fields.Float(string="Ponderation (%)", compute="_compute_ponderation", store=True)
    score = fields.Integer(string="Score")
    is_scored = fields.Boolean(string="Scored", default=False, help="Whether the score has been informed (an empty score is excluded from the subject grade).")
    is_locked = fields.Boolean(string="Locked", compute="_compute_earlier_grade_flags", store=False, help="Whether this outcome was already passed (score >= 5, not orientative) in an earlier round for the same student, group and subject; a passed outcome cannot be re-evaluated.")
    is_lock_released = fields.Boolean(string="Lock released", default=False, help="Set when the official grade import overwrites this line: the cross-round lock is released for this line only, so the imported grade is shown without the padlock. Earlier rounds are left untouched, preserving their history.")
    is_provisional = fields.Boolean(string="Orientative", default=False, help="The grade is not final yet; the student sees it as such. Set by ticking the whole outcome column on the session, never one grade at a time.")
    # Issue #1041: one student's grade marked as orientative apart from its column (a claim deferred
    # because the teacher is on sick leave). Only the claims' server code writes it.
    is_provisional_student = fields.Boolean(string="Orientative for this student", default=False, copy=False,
                                            help="This student's grade is orientative whatever the column says. Set when a grade claim is deferred; it is corrected in the next evaluation.")
    provisional_student_note = fields.Char(string="Why it is orientative", copy=False)
    is_auto_generated = fields.Boolean(default=False)
    # PDAC (issue #934): typed as "P" in the grids. A definitive 1 that only who may override the
    # centre grade takes back, carried to the later evaluations up to the second sitting.
    is_pdac = fields.Boolean(string="Continuous assessment lost", default=False)
    is_pdac_carried = fields.Boolean(string="Loss carried over", compute="_compute_earlier_grade_flags",
                                     help="The loss of continuous assessment comes from the previous evaluation.")

    # Used only for access-rule filtering.
    teacher_id = fields.Many2one(string="Teacher", related="grade_subject_id.teacher_id", store=False)

    @api.depends("student_id.tutorship_group_id", "grade_subject_id.group_id")
    def _compute_board_group_name(self):
        for line in self:
            group = line.student_id.sudo().tutorship_group_id
            line.board_group_name = group.display_name if group != line.grade_subject_id.group_id else False

    @api.depends("grade_subject_id.planning_id", "outcome_id")
    def _compute_ponderation(self):
        for line in self:
            planning_outcome = line.grade_subject_id.planning_id.planning_outcome_ids.filtered(lambda po: po.outcome_id == line.outcome_id)
            line.ponderation = planning_outcome[:1].ponderation

    @api.depends("student_id", "outcome_id", "grade_subject_id.group_id", "grade_subject_id.subject_id",
                 "grade_subject_id.round", "is_lock_released", "is_pdac")
    def _compute_earlier_grade_flags(self):
        # What the grades of earlier rounds (same student, outcome, group and subject) say of each line:
        # - locked: a passed outcome (5 or more, not provisional) is final and not re-evaluated;
        # - PDAC carried over: the grade this one started from, the latest earlier one, is a PDAC too.
        # This crosses grade sessions, so both are recomputed on read (store=False), like
        # grade_subject.can_edit. One search for the locks of the whole batch (a search_count per line
        # took 12 s to open a tutor's view of 1,400 lines, issue #878), and one more only for the few
        # lines holding a PDAC.
        passed = self.filtered(lambda line: not line.is_lock_released)._ems_earlier_grades(
            [("score", ">=", 5), ("is_provisional", "=", False)])
        lost = self.filtered("is_pdac")._ems_earlier_grades()
        for line in self:
            line.is_locked = bool(passed.get(line))
            line.is_pdac_carried = bool(lost.get(line)) and max(lost[line])[1]

    def _ems_earlier_grades(self, domain=()):
        """{line: [(round, is it a PDAC)] of its scored lines of earlier rounds (same student, outcome,
        group and subject) matching `domain`}. One search. sudo: what reads it are safety locks, so it
        counts every earlier grade, not only those the reader may see."""
        def key(line):
            session = line.grade_subject_id
            return (line.student_id.id, line.outcome_id.id, session.group_id.id, session.subject_id.id)

        keys, last_round = {}, ""
        for line in self:
            session = line.grade_subject_id
            line_key, session_round = key(line), session.round
            if all(line_key) and session_round:
                keys[line] = (line_key, session_round)
                last_round = max(last_round, session_round)
        grades = defaultdict(list)
        # Nothing to look for in the first round.
        if last_round > "1":
            for earlier in self.sudo().search([
                ("student_id", "in", list({line_key[0] for line_key, _round in keys.values()})),
                ("outcome_id", "in", list({line_key[1] for line_key, _round in keys.values()})),
                ("grade_subject_id.group_id", "in", list({line_key[2] for line_key, _round in keys.values()})),
                ("grade_subject_id.subject_id", "in", list({line_key[3] for line_key, _round in keys.values()})),
                ("grade_subject_id.round", "<", last_round),
                ("is_scored", "=", True),
                *domain,
            ]):
                grades[key(earlier)].append((earlier.grade_subject_id.round, earlier.is_pdac))
        # round is a single-digit selection, so a string comparison orders it.
        return {line: [grade for grade in grades.get(line_key, ()) if grade[0] < session_round]
                for line, (line_key, session_round) in keys.items()}

    def write(self, vals):
        # open: scoped teachers/tutors; board: only the group's tutor; published and final: only admin.
        # The Head of Studies: any grade not published.
        check_typed_grade_fields(self.env, vals, OUTCOME_TYPED_FIELDS)
        scoring = bool({"score", "is_scored", "is_pdac"} & set(vals))
        marking = vals.get("is_pdac")
        # The official grade importer may overwrite a locked outcome: the file is the source of
        # truth. This bypass is set only by ems.grade_import_wizard, never on manual editing.
        bypass_lock = server_flag(self.env, "ems_grade_import_bypass_lock")
        for line in self:
            # An accepted grade claim writes its one grade in a published session (issue #879), in
            # sudo after checking who answers it: a context flag alone, which any RPC can send, is not enough.
            if not (self.env.su and self.env.context.get("ems_grade_claim_apply")):
                line.grade_subject_id._ems_check_can_edit(line.student_id)
            # A passed outcome from an earlier round cannot be re-evaluated (no exception, not even for admins).
            if scoring and line.is_locked and not bypass_lock:
                raise UserError(_("This learning outcome was already passed in an earlier round; its grade cannot be modified."))
            # Any other grade written over a PDAC takes it back: free in the evaluation it was set in, not
            # once carried over. can_override is asked as the user, also in sudo (an accepted claim).
            if scoring and line.is_pdac_carried and not marking and not bypass_lock \
                    and not line.grade_subject_id.with_user(self.env.user).can_override:
                raise UserError(_("A loss of the right to continuous assessment carried over from an earlier evaluation "
                                  "can only be removed by the Head of Studies until the evaluation is published."))
        if scoring and not (bypass_lock or self.env.su):
            graded = {(line.grade_subject_id, line.student_id) for line in self}
            self.env["ems.grade_subject_line"].search([
                ("grade_subject_id", "in", self.grade_subject_id.ids), ("student_id", "in", self.student_id.ids),
                ("convalidation_requested", "=", True),
            ]).filtered(lambda line: (line.grade_subject_id, line.student_id) in graded)._ems_check_not_requested()
        if marking:
            self.grade_subject_id._ems_check_pdac_allowed()
        if scoring:
            vals = self._ems_pdac_vals({**vals, "is_pdac": bool(marking)})
        # The mark is the column's, never one grade's (issue #931): whatever is sent is dropped.
        vals = {name: value for name, value in vals.items() if name != "is_provisional"}
        vals = self._ems_without_student_mark(vals)
        result = super().write(vals)
        if scoring:
            self._ems_apply_column_mark()
        return result

    def _ems_without_student_mark(self, vals):
        """The per-student mark is never the client's to send (issue #1041): only server code, with
        the flag, sets it (a claim's deferral, a new evaluation carrying it over)."""
        if server_flag(self.env, STUDENT_MARK_FLAG):
            return vals
        return {name: value for name, value in vals.items() if name not in STUDENT_MARK_FIELDS}

    def _ems_set_student_mark(self, marked, note=False):
        """Mark these grades orientative for their student, or take the mark back. Past write(): the
        caller (the claim) has checked who may."""
        lines = self.sudo()
        super(EmsGradeOutcomeLine, lines).write({"is_provisional_student": marked, "provisional_student_note": note if marked else False})
        lines._ems_apply_column_mark()

    @api.model
    def _ems_pdac_vals(self, vals):
        """A PDAC is a 1, whatever else comes with it."""
        return {**vals, "score": 1, "is_scored": True} if vals.get("is_pdac") else vals

    @api.model_create_multi
    def create(self, vals_list):
        self.env["ems.grade_subject"].browse(
            [vals["grade_subject_id"] for vals in vals_list if vals.get("is_pdac")])._ems_check_pdac_allowed()
        lines = super().create([self._ems_without_student_mark(self._ems_pdac_vals(vals)) for vals in vals_list])
        lines._ems_apply_column_mark()
        return lines

    @api.constrains("score")
    def _check_score(self):
        for line in self:
            if line.score < 0 or line.score > 10:
                raise ValidationError(_("The score must be within the range [0, 10]."))

    @api.depends("student_id", "outcome_id")
    def _compute_display_name(self):
        for line in self:
            line.display_name = "%s | %s" % (line.student_id.display_name or "", line.outcome_id.display_name or "")

    def _ems_apply_column_mark(self):
        """A grade is provisional exactly when its outcome's column is ticked on the session (every
        grade of the column or none, whoever writes it: teacher, claim, official import, a student
        added later) or when it is marked for its student alone (issue #1041). A passed outcome locked from an earlier round stays definitive. Past write():
        the caller has checked who may. sudo: the student's tutor may grade a session of another
        group they cannot read."""
        lines = self.sudo()
        marked = lines.filtered(lambda line: line.is_scored and line.grade_subject_id.allow_provisional
                                and (line.outcome_id in line.grade_subject_id.provisional_outcome_ids or line.is_provisional_student)
                                and not line.is_locked and not line.is_pdac)
        for provisional, changed in ((True, marked.filtered(lambda line: not line.is_provisional)),
                                     (False, (lines - marked).filtered("is_provisional"))):
            if changed:
                super(EmsGradeOutcomeLine, changed).write({"is_provisional": provisional})

    def _ems_grade_label(self):
        """The grade as it is read: the number, PDAC, or False when it is not graded."""
        self.ensure_one()
        return "PDAC" if self.is_pdac else str(self.score) if self.is_scored else False

    def _ems_pdac_note(self):
        """What the student and family read when these outcomes (one student's, one module's) hold a
        PDAC: which ones, in full words."""
        lost = self.filtered("is_pdac")
        if not lost:
            return ""
        if lost == self:
            return _("Loss of the right to continuous assessment: whole module.")
        return _("Loss of the right to continuous assessment: %(outcomes)s.",
                 outcomes=", ".join(lost.outcome_id.sorted("code").mapped("acronym")))

    def _ems_lines_by_round(self):
        """{(student id, subject id, outcome id): {round: line}} over the scored lines of these: what
        a subject being passed and a grade "carried over unchanged" both read."""
        lines = defaultdict(dict)
        for line in self.filtered("is_scored"):
            key = (line.student_id.id, line.grade_subject_id.subject_id.id, line.outcome_id.id)
            lines[key][line.grade_subject_id.round] = line
        return lines

    def _ems_latest_grades(self):
        """{(student id, subject id, outcome id): the scored line of the latest round} over these
        lines: what a new round starts from, and what says whether a grade is still provisional."""
        return {(line.student_id.id, line.grade_subject_id.subject_id.id, line.outcome_id.id): line
                for line in self.filtered("is_scored").sorted(lambda line: line.grade_subject_id.round)}

    def _ems_subjects_passed(self, placement=True):
        """{(student id, subject id): passed} over these lines: a subject is passed when every one
        of its outcomes resolves to 5 or more, each outcome's grade being its latest scored round's,
        and its work placement is not failed (issue #927; a pending one fails nothing). The academic
        record's subject state and the evaluation board's failed modules share this rule.
        `placement=False` looks at the outcomes alone: what is left to sit in the second sitting."""
        lines_by_round = self._ems_lines_by_round()
        passed = {}
        for line in self:
            key = (line.student_id.id, line.grade_subject_id.subject_id.id, line.outcome_id.id)
            by_round = lines_by_round.get(key)
            # round is a single-digit selection, so max() on the string is the latest scored round.
            outcome_passed = bool(by_round) and by_round[max(by_round)].score >= 5
            passed[key[:2]] = passed.get(key[:2], True) and outcome_passed
        if placement:
            for key in self._ems_failed_placements():
                if key in passed:
                    passed[key] = False
        return passed

    def _ems_failed_placements(self):
        """{(student id, subject id)} whose latest informed work placement grade, among these
        lines' sessions, is failed. One search. sudo: callers scope the lines."""
        latest = {}
        for line in self.env["ems.grade_subject_line"].sudo().search([
                ("grade_subject_id", "in", self.grade_subject_id.ids), ("student_id", "in", self.student_id.ids),
                ("external_is_scored", "=", True), ("external_ponderation", ">", 0),
        ]).sorted(lambda line: line.grade_subject_id.round):
            latest[(line.student_id.id, line.grade_subject_id.subject_id.id)] = line.external_score
        return {key for key, score in latest.items() if score < 5}

    @api.model
    def _ems_subjects_passed_in(self, domain, placement=True):
        """{(student id, subject id): passed} over the outcome lines of `domain`
        (_ems_subjects_passed), a subject convalidated in any of its subject lines of `domain`
        counting as passed. `domain` only uses fields both line models have (student_id,
        grade_subject_id...). What the evaluation board and the second sitting's sessions read
        (issue #881). Two searches. sudo: callers scope the domain to their students."""
        passed = self.sudo().search(domain)._ems_subjects_passed(placement)
        for line in self.env["ems.grade_subject_line"].sudo().search(domain + [("is_convalidated", "=", True)]):
            # Unless it left the work placement to be done and that was failed (issue #1079).
            failed = placement and line.convalidated_without_em and line.has_final and line.final_score < 5
            passed[(line.student_id.id, line.grade_subject_id.subject_id.id)] = not failed
        return passed

    def _ems_unchanged_from_earlier_round(self):
        """The scored lines of these whose grade (the number, and whether it is a PDAC) is the one
        their outcome had in the latest earlier round that scored it (same student and subject):
        carried over, not evaluated again (issue #879). What the portal marks as coming from an
        earlier evaluation and what cannot be claimed again; a failed outcome the teacher grades
        again with another score is a new grade. One search. sudo: callers scope the lines to one
        student."""
        scored = self.filtered("is_scored")
        if not scored:
            return self.browse()
        earlier = self.sudo().search([
            ("student_id", "in", scored.student_id.ids),
            ("grade_subject_id.subject_id", "in", scored.grade_subject_id.subject_id.ids),
            ("grade_subject_id.round", "<", max(scored.grade_subject_id.mapped("round"))),
            ("is_scored", "=", True),
        ])
        lines_by_round = earlier._ems_lines_by_round()
        unchanged = self.browse()
        for line in scored:
            by_round = lines_by_round.get((line.student_id.id, line.grade_subject_id.subject_id.id, line.outcome_id.id), {})
            previous = [session_round for session_round in by_round if session_round < line.grade_subject_id.round]
            if previous:
                before = by_round[max(previous)]
                if (before.score, before.is_pdac) == (line.score, line.is_pdac):
                    unchanged |= line
        return unchanged
