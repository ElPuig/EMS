# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class EmsGradeOutcomeLine(models.Model):
    _name = "ems.grade_outcome_line"
    _description = "Grade outcome line: a student's score for a single learning outcome within a grade session."
    _order = "student_id asc, outcome_id asc"

    grade_session_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_session", required=True, ondelete="cascade")
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", related="grade_session_id.subject_id", store=False)
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]")
    student_firstname = fields.Char(string="First name", related="student_id.firstname", store=False)
    student_lastname = fields.Char(string="Last name", related="student_id.lastname", store=False)
    image_1920 = fields.Binary(string="Image", related="student_id.image_1920")
    outcome_id = fields.Many2one(string="Outcome", comodel_name="ems.outcome", required=True)
    outcome_acronym = fields.Char(string="Outcome acronym", related="outcome_id.acronym", store=False)
    ponderation = fields.Float(string="Ponderation (%)", compute="_compute_ponderation", store=True)
    score = fields.Integer(string="Score")
    is_scored = fields.Boolean(string="Scored", default=False, help="Whether the score has been informed (an empty score is excluded from the subject grade).")
    is_locked = fields.Boolean(string="Locked", compute="_compute_is_locked", store=False, help="Whether this outcome was already passed (score >= 5, not orientative) in an earlier round for the same student, group and subject; a passed outcome cannot be re-evaluated.")
    is_lock_released = fields.Boolean(string="Lock released", default=False, help="Set when the official grade import overwrites this line: the cross-round lock is released for this line only, so the imported grade is shown without the padlock. Earlier rounds are left untouched, preserving their history.")
    is_provisional = fields.Boolean(string="Orientative", default=False, help="The grade is not final yet; the student sees it as such. Set by ticking the whole outcome column on the session, never one grade at a time.")
    is_auto_generated = fields.Boolean(default=False)
    # PDAC (issue #934): typed as "P" in the grids. A definitive 1 that only who may override the
    # centre grade takes back, carried to the later evaluations up to the second sitting.
    is_pdac = fields.Boolean(string="Continuous assessment lost", default=False)
    is_pdac_carried = fields.Boolean(string="Loss carried over", compute="_compute_is_pdac_carried",
                                     help="The loss of continuous assessment comes from the previous evaluation.")

    # Used only for access-rule filtering.
    teacher_id = fields.Many2one(string="Teacher", related="grade_session_id.teacher_id", store=False)

    @api.depends("grade_session_id.planning_id", "outcome_id")
    def _compute_ponderation(self):
        for line in self:
            planning_outcome = line.grade_session_id.planning_id.planning_outcome_ids.filtered(lambda po: po.outcome_id == line.outcome_id)
            line.ponderation = planning_outcome[:1].ponderation

    @api.depends("student_id", "outcome_id", "grade_session_id.group_id", "grade_session_id.subject_id", "grade_session_id.round", "is_lock_released")
    def _compute_is_locked(self):
        # A passed outcome (score >= 5, not provisional) from an earlier round of the same group and
        # subject is final: it must not be re-evaluated. This crosses grade sessions, so it is recomputed on read (store=False),
        # like grade_session.can_edit. One query for the whole batch: a search_count per line took 12 s
        # to open a tutor's view of 1,400 lines (issue #878). sudo: it is a safety lock, so it counts
        # every earlier grade, not only those the reader may see.
        to_check = self.filtered(lambda line: not line.is_lock_released and line.student_id and line.outcome_id
                                 and line.grade_session_id.group_id and line.grade_session_id.subject_id
                                 and line.grade_session_id.round)
        passed_rounds = defaultdict(list)
        if to_check:
            sessions = to_check.grade_session_id
            for passed in self.sudo().search([
                ("student_id", "in", to_check.student_id.ids),
                ("outcome_id", "in", to_check.outcome_id.ids),
                ("grade_session_id.group_id", "in", sessions.group_id.ids),
                ("grade_session_id.subject_id", "in", sessions.subject_id.ids),
                ("grade_session_id.round", "<", max(sessions.mapped("round"))),
                ("is_scored", "=", True),
                ("score", ">=", 5),
                ("is_provisional", "=", False),
            ]):
                earlier = passed.grade_session_id
                passed_rounds[(passed.student_id.id, passed.outcome_id.id, earlier.group_id.id,
                               earlier.subject_id.id)].append(earlier.round)
        for line in self:
            session = line.grade_session_id
            rounds = passed_rounds.get((line.student_id.id, line.outcome_id.id, session.group_id.id,
                                        session.subject_id.id), ()) if line in to_check else ()
            # round is a single-digit selection, so a string comparison orders it.
            line.is_locked = any(earlier_round < session.round for earlier_round in rounds)

    @api.depends("is_pdac", "student_id", "outcome_id", "grade_session_id.group_id", "grade_session_id.subject_id",
                 "grade_session_id.round")
    def _compute_is_pdac_carried(self):
        # Carried over: the grade this one started from, the latest of an earlier round of the same
        # group and subject, is a PDAC too. One search. sudo: a safety lock, as is_locked.
        lost = self.filtered("is_pdac")
        earlier = self.sudo().search([
            ("student_id", "in", lost.student_id.ids), ("outcome_id", "in", lost.outcome_id.ids),
            ("grade_session_id.group_id", "in", lost.grade_session_id.group_id.ids),
            ("grade_session_id.subject_id", "in", lost.grade_session_id.subject_id.ids),
            ("is_scored", "=", True),
        ]) if lost else self.browse()
        rounds = defaultdict(dict)
        for line in earlier:
            session = line.grade_session_id
            rounds[(line.student_id.id, line.outcome_id.id, session.group_id.id, session.subject_id.id)][
                session.round] = line.is_pdac
        for line in self:
            session = line.grade_session_id
            by_round = rounds.get((line.student_id.id, line.outcome_id.id, session.group_id.id, session.subject_id.id), {})
            previous = [session_round for session_round in by_round if session_round < session.round]
            line.is_pdac_carried = line.is_pdac and bool(previous) and by_round[max(previous)]

    def write(self, vals):
        # open: scoped teachers/tutors; board: only the group's tutor; published and final: only admin.
        scoring = bool({"score", "is_scored", "is_pdac"} & set(vals))
        marking = vals.get("is_pdac")
        # The official grade importer may overwrite a locked outcome: the file is the source of
        # truth. This bypass is set only by ems.grade_import_wizard, never on manual editing.
        bypass_lock = self.env.context.get("ems_grade_import_bypass_lock")
        for line in self:
            # An accepted grade claim writes its one grade in a published session (issue #879), in
            # sudo after checking who answers it: a context flag alone, which any RPC can send, is not enough.
            if not (self.env.su and self.env.context.get("ems_grade_claim_apply")):
                line.grade_session_id._ems_check_can_edit(line.student_id)
            # A passed outcome from an earlier round cannot be re-evaluated (no exception, not even for admins).
            if scoring and line.is_locked and not bypass_lock:
                raise UserError(_("This learning outcome was already passed in an earlier round; its grade cannot be modified."))
            # Any other grade written over a PDAC takes it back: free in the evaluation it was set in, not
            # once carried over. can_override is asked as the user, also in sudo (an accepted claim).
            if scoring and line.is_pdac_carried and not marking and not bypass_lock \
                    and not line.grade_session_id.with_user(self.env.user).can_override:
                raise UserError(_("A loss of the right to continuous assessment carried over from an earlier evaluation "
                                  "can only be removed by the Head of Studies while the evaluation is ready to publish."))
        if scoring:
            vals = self._ems_pdac_vals({**vals, "is_pdac": bool(marking)})
        # The mark is the column's, never one grade's (issue #931): whatever is sent is dropped.
        vals = {name: value for name, value in vals.items() if name != "is_provisional"}
        result = super().write(vals)
        if scoring:
            self._ems_apply_column_mark()
        return result

    @api.model
    def _ems_pdac_vals(self, vals):
        """A PDAC is a 1, whatever else comes with it."""
        return {**vals, "score": 1, "is_scored": True} if vals.get("is_pdac") else vals

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create([self._ems_pdac_vals(vals) for vals in vals_list])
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
        """A grade is provisional exactly when its outcome's column is ticked on the session: every
        grade of the column or none, whoever writes it (teacher, claim, official import, a student
        added later). A passed outcome locked from an earlier round stays definitive. Past write():
        the caller has checked who may. sudo: the student's tutor may grade a session of another
        group they cannot read."""
        lines = self.sudo()
        marked = lines.filtered(lambda line: line.is_scored and line.grade_session_id.allow_provisional
                                and line.outcome_id in line.grade_session_id.provisional_outcome_ids
                                and not line.is_locked and not line.is_pdac)
        for provisional, changed in ((True, marked.filtered(lambda line: not line.is_provisional)),
                                     (False, (lines - marked).filtered("is_provisional"))):
            if changed:
                super(EmsGradeOutcomeLine, changed).write({"is_provisional": provisional})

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

    def _ems_scores_by_round(self):
        """{(student id, subject id, outcome id): {round: score}} over the scored lines of these:
        what the carry-over into a new round and the claims' "carried over unchanged" both read."""
        scores = defaultdict(dict)
        for line in self.filtered("is_scored"):
            scores[(line.student_id.id, line.grade_session_id.subject_id.id, line.outcome_id.id)][line.grade_session_id.round] = line.score
        return scores

    def _ems_latest_grades(self):
        """{(student id, subject id, outcome id): the scored line of the latest round} over these
        lines: what a new round starts from, and what says whether a grade is still provisional."""
        return {(line.student_id.id, line.grade_session_id.subject_id.id, line.outcome_id.id): line
                for line in self.filtered("is_scored").sorted(lambda line: line.grade_session_id.round)}

    def _ems_subjects_passed(self, placement=True):
        """{(student id, subject id): passed} over these lines: a subject is passed when every one
        of its outcomes resolves to 5 or more, each outcome's grade being its latest scored round's,
        and its work placement is not failed (issue #927; a pending one fails nothing). The academic
        record's subject state and the evaluation board's failed modules share this rule.
        `placement=False` looks at the outcomes alone: what is left to sit in the second sitting."""
        scores = self._ems_scores_by_round()
        passed = {}
        for line in self:
            key = (line.student_id.id, line.grade_session_id.subject_id.id, line.outcome_id.id)
            by_round = scores.get(key)
            # round is a single-digit selection, so max() on the string is the latest scored round.
            outcome_passed = bool(by_round) and by_round[max(by_round)] >= 5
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
                ("grade_session_id", "in", self.grade_session_id.ids), ("student_id", "in", self.student_id.ids),
                ("external_is_scored", "=", True), ("external_ponderation", ">", 0),
        ]).sorted(lambda line: line.grade_session_id.round):
            latest[(line.student_id.id, line.grade_session_id.subject_id.id)] = line.external_score
        return {key for key, score in latest.items() if score < 5}

    @api.model
    def _ems_subjects_passed_in(self, domain, placement=True):
        """{(student id, subject id): passed} over the outcome lines of `domain`
        (_ems_subjects_passed), a subject convalidated in any of its subject lines of `domain`
        counting as passed. `domain` only uses fields both line models have (student_id,
        grade_session_id...). What the evaluation board and the second sitting's sessions read
        (issue #881). Two searches. sudo: callers scope the domain to their students."""
        passed = self.sudo().search(domain)._ems_subjects_passed(placement)
        for line in self.env["ems.grade_subject_line"].sudo().search(domain + [("is_convalidated", "=", True)]):
            passed[(line.student_id.id, line.grade_session_id.subject_id.id)] = True
        return passed

    def _ems_unchanged_from_earlier_round(self):
        """The scored lines of these whose grade is the one their outcome had in the latest earlier
        round that scored it (same student and subject): carried over, not evaluated again (issue
        #879). What the portal marks as coming from an earlier evaluation and what cannot be claimed
        again; a failed outcome the teacher grades again with another score is a new grade. One
        search. sudo: callers scope the lines to one student."""
        scored = self.filtered("is_scored")
        if not scored:
            return self.browse()
        earlier = self.sudo().search([
            ("student_id", "in", scored.student_id.ids),
            ("grade_session_id.subject_id", "in", scored.grade_session_id.subject_id.ids),
            ("grade_session_id.round", "<", max(scored.grade_session_id.mapped("round"))),
            ("is_scored", "=", True),
        ])
        scores = earlier._ems_scores_by_round()
        unchanged = self.browse()
        for line in scored:
            by_round = scores.get((line.student_id.id, line.grade_session_id.subject_id.id, line.outcome_id.id), {})
            previous = [session_round for session_round in by_round if session_round < line.grade_session_id.round]
            if previous and by_round[max(previous)] == line.score:
                unchanged |= line
        return unchanged
