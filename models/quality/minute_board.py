# -*- coding: utf-8 -*-

from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

from ..grades.grade_subject import SECOND_SITTING, grade_round_selection
from ..shared import base

BOARD_TYPE_XMLID = "__import__.minute_type_board"
WRITE_TASK = "ems.mail_activity_board_minute_write"
# The statistics' thresholds, as a share of the group's hours in the term (the tutor's spreadsheet).
ABSENCE_THRESHOLD = 0.25
UNJUSTIFIED_THRESHOLD = 0.05
FINAL_ROUND = SECOND_SITTING
# The minute's own fields that hold what the board says (not what its call says).
BOARD_CONTENT_FIELDS = {"board_difficulty_ids", "board_student_ids", "section_value_ids", "agreement_ids",
                        "agreement_review_ids", "pending_topic_ids", "previous_approved", "previous_approval_notes"}
# What EMS calculates in the minute: nobody writes it by hand (developer, issue #1026). What is wrong
# is corrected where it comes from: the grades, the roll-calls, the student's exit.
CALCULATED_FIELDS = {"board_withdrawals", "board_absence_count", "board_unjustified_count", "board_period_from",
                     "board_period_to"}
CALCULATED_LINE_FIELDS = {"passed_count", "evaluated_count"}
# What the board decides for each student (issue #881). The 1st, 2nd and 3rd evaluations are the
# continuous evaluation (the course's first sitting) and the last round is the second sitting, which
# only the students with something pending reach. The 2nd evaluation forecasts; the 3rd evaluation
# and the second sitting decide. "Promotes" only exists before the study's last course, "Gets the
# title" only in it. Dropping out is a separate mark: the student still gets an enrollment proposal.
FORECAST_ROUND = "2"
DECISION_ROUNDS = ("3", FINAL_ROUND)
FORECASTS = ("repeat_risk", "next_course", "graduate_expected")
DECISIONS = ("promote", "graduate", "repeat")


def check_calculated(records, vals_list, names):
    """Refuses a user writing what EMS calculates, whatever screen or call it comes from."""
    if not records.env.su and any(names & set(vals) for vals in vals_list):
        raise UserError(_("This data of the minute is calculated by EMS and cannot be written by hand: correct "
                          "it where it comes from (the grades, the roll-calls or the student's exit data)."))


# What the tutors' evaluation view writes on a student's line (issue #898): everything the tutor
# types there, not the outcome counts, which come from the grades.
TUTOR_VIEW_FIELDS = ("comments", "family_comment", "works", "decision", "dropout")

# The four areas of the group's difficulties, as in the tutor's spreadsheet.
DIFFICULTY_AREAS = [
    ("a", "A. Prior knowledge and basic competences"),
    ("b", "B. Expectations and interests"),
    ("c", "C. Study techniques and habits"),
    ("d", "D. Behaviour"),
]


class EmsMinuteBoardDifficultyDefault(models.Model):
    """The texts a new evaluation board minute starts with for each difficulty area (developer,
    issue #880): the tests and the teaching team's objectives the tutor's spreadsheet came with.
    The centre's data (data/custom), maintained by the Head of Studies; each minute keeps its own
    copy, which the tutor adapts."""
    _name = "ems.minute.board.difficulty.default"
    _description = "Default texts of an evaluation board's difficulty area."
    _order = "area"
    _rec_name = "area"
    _sql_constraints = [("area_unique", "unique(area)", "Each difficulty area has a single set of default texts.")]

    area = fields.Selection(string="Difficulty", required=True, selection=DIFFICULTY_AREAS)
    tests = fields.Text(string="Tests")
    objectives = fields.Text(string="Teaching team's objectives")


class EmsMinuteBoardDifficulty(models.Model):
    """One of the four areas of the group's difficulties an evaluation board reviews (issue #880),
    as in the tutor's spreadsheet: how they were detected, the group's diagnosis, the teaching
    team's objectives and their priority."""
    _name = "ems.minute.board.difficulty"
    _inherit = "ems.minute.line.mixin"
    _ems_board_content = True
    _description = "Group difficulty reviewed by an evaluation board."
    _order = "minute_id, area"

    minute_id = fields.Many2one(string="Minute", comodel_name="ems.minute", required=True, ondelete="cascade", index=True)
    area = fields.Selection(string="Difficulty", required=True, selection=DIFFICULTY_AREAS)
    tests = fields.Text(string="Tests", help="How the difficulty was detected: an initial questionnaire, an interview, observation...")
    # A rating, as in the tutor's spreadsheet (developer, issue #880): the column stays narrow.
    diagnosis = fields.Selection(string="Group result or diagnosis", selection=[
        ("poor", "P"), ("fair", "F"), ("good", "G"), ("very_good", "VG"),
    ], help="P: poor, F: fair, G: good, VG: very good.")
    objectives = fields.Text(string="Teaching team's objectives")
    priority = fields.Selection(string="Priority", selection=[("high", "High"), ("medium", "Medium"), ("low", "Low")])


class EmsMinuteBoardStudent(models.Model):
    """A student of the group in an evaluation board's minute (issue #880): the outcomes passed and
    evaluated in the round (from the grades), whether they work, the teaching team's comments, which
    stay in the minute, and the tutor's comment for the student and the family, which the portal and
    the grades' PDF show once the round's grades are published."""
    _name = "ems.minute.board.student"
    _inherit = "ems.minute.line.mixin"
    _ems_board_content = True
    _description = "Student reviewed by an evaluation board."
    _order = "minute_id, student_lastname, student_id"

    minute_id = fields.Many2one(string="Minute", comodel_name="ems.minute", required=True, ondelete="cascade", index=True)
    student_id = fields.Many2one(string="Student", comodel_name="res.partner", required=True, index=True)
    student_lastname = fields.Char(related="student_id.lastname", store=True)
    passed_count = fields.Integer(string="Outcomes passed", readonly=True)
    evaluated_count = fields.Integer(string="Outcomes evaluated", readonly=True)
    works = fields.Boolean(string="Has a job", help="The student has a job outside their studies (it is not about how they work in class).")
    comments = fields.Text(string="Teaching team's comments", help="Stay in the minute: never shown to the student or the family.")
    family_comment = fields.Text(string="Tutor's comment for the family",
                                 help="Shown to the student and the family in the portal and the grades' PDF once the round's grades are published.")
    decision = fields.Selection(string="Board decision", selection=[
        ("repeat_risk", "Possible repeater"),
        ("next_course", "Moves up to the 2nd year"),
        ("graduate_expected", "Can graduate"),
        ("promote", "Promotes"),
        ("graduate", "Gets the title"),
        ("repeat", "Repeats"),
    ], help="A forecast in the 2nd evaluation; the decision in the 3rd evaluation and in the second sitting, which "
            "the enrollment proposal and the course transition use and the academic record keeps.")
    reviewed = fields.Boolean(string="Seen by the board", help="The student was shown in the tutors' view while the "
                              "board's session was being held.")
    dropout = fields.Boolean(string="Drops out", help="The tutor knows the student is leaving the studies. The "
                             "student still gets an enrollment proposal; the withdrawal is processed as usual.")
    allowed_decisions = fields.Char(string="Allowed decisions", compute="_compute_allowed_decisions",
                                    help="The decisions this student's board offers, comma-separated (none in the 1st evaluation).")
    enrollment_order_id = fields.Many2one(string="Enrollment proposal", comodel_name="sale.order",
                                          compute="_compute_enrollment_order_id",
                                          help="The student's enrollment for the course being enrolled in, once proposed.")
    # Which of the row's two enrollment buttons the user is offered: whoever reads the minute (the
    # whole teaching team) need not be able to enroll its students or read their enrollments.
    can_propose_enrollment = fields.Boolean(string="Can propose the enrollment", compute="_compute_enrollment_access")
    can_open_enrollment = fields.Boolean(string="Can open the enrollment", compute="_compute_enrollment_access")
    # Read by the tutors' evaluation view (issue #898), which edits the line outside the minute's
    # form: the same conditions the form puts on it.
    can_edit_line = fields.Boolean(string="Can edit the student's line", compute="_compute_can_edit_line")
    can_edit_family_comment = fields.Boolean(string="Can edit the comment for the family", compute="_compute_can_edit_line")

    @api.depends("student_id")
    def _compute_enrollment_order_id(self):
        """The student's enrollment for the course being enrolled in, as the enrollment proposal
        finds it. One search for the whole minute. sudo: only its id is read, opening it follows
        the reader's own rights."""
        wizard = self.env["ems.enrollment_proposal_wizard"]
        orders = wizard.sudo()._ems_existing_enrollments(self.student_id) if self.student_id else {}
        for line in self:
            line.enrollment_order_id = orders.get(line.student_id.id, False)

    @api.depends("student_id", "enrollment_order_id")
    @api.depends_context("uid")
    def _compute_enrollment_access(self):
        """The secretariat, the administrator and the student's tutorship chain create enrollments
        (the enrollment's own record rules); opening one takes read access to it. One access check
        for the whole minute."""
        user = self.env.user
        centre_wide = user.has_group("ems.group_secretary") or user.has_group("ems.group_academic_admin")
        readable = set(self.enrollment_order_id._filtered_access("read").ids)
        for line in self:
            line.can_propose_enrollment = centre_wide or base.EmsBase.user_acts_as_tutor(self, line.student_id.tutor_id)
            line.can_open_enrollment = line.enrollment_order_id.id in readable

    @api.depends("minute_id.state", "minute_id.can_edit_board", "minute_id.board_content_locked",
                 "minute_id.board_family_comment_frozen")
    @api.depends_context("uid")
    def _compute_can_edit_line(self):
        """Whoever writes the minute, from the start of its session until it is approved; the comment
        for the family not while the evaluation is ready to publish (issue #921). Batched by the
        minute's own computes."""
        for line in self:
            minute = line.minute_id
            line.can_edit_line = minute.state != "approved" and minute.can_edit_board and not minute.board_content_locked
            line.can_edit_family_comment = line.can_edit_line and not minute.board_family_comment_frozen

    @api.depends("minute_id.grade_round", "minute_id.group_id")
    def _compute_allowed_decisions(self):
        for minute, lines in self.grouped("minute_id").items():
            if minute.grade_round == FORECAST_ROUND:
                options = [key for key in FORECASTS if key != ("next_course" if minute._ems_board_last_course() else "graduate_expected")]
            elif minute.grade_round in DECISION_ROUNDS:
                options = [key for key in DECISIONS if key != ("promote" if minute._ems_board_last_course() else "graduate")]
            else:
                options = []
            lines.allowed_decisions = ",".join(options)

    @api.constrains("decision")
    def _check_decision(self):
        """The dropdown only offers the round's decisions; the server holds the same line."""
        for line in self.filtered("decision"):
            if line.decision not in (line.allowed_decisions or "").split(","):
                raise ValidationError(_("The decision %(decision)s does not apply to this evaluation of %(student)s.",
                                        decision=self._ems_decision_labels()[line.decision],
                                        student=line.student_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        check_calculated(self, vals_list, CALCULATED_LINE_FIELDS)
        return super().create(vals_list)

    def write(self, vals):
        check_calculated(self, [vals], CALCULATED_LINE_FIELDS)
        if "family_comment" in vals and not self.env.su and any(self.minute_id.mapped("board_family_comment_frozen")):
            raise UserError(_("This evaluation is ready to publish: only the Head of Studies (or an administrator) can change the comments for the family."))
        return super().write(vals)

    @api.model
    def _ems_value_text(self, name, value):
        """A value of the line as the user reads it, for the conflicts' dialog."""
        field = self._fields[name]
        if field.type == "boolean":
            return _("Yes") if value else _("No")
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, "-") if value else "-"
        return value or ""

    @api.model
    def _ems_board_conflicts(self, board_vals, loaded):
        """The values about to be written that somebody else changed since the tutors' view read
        them (the minute's form is the other place they are written), as the grade grids report
        them (issue #917). An empty text, no decision and an unticked box are all "nothing"."""
        conflicts = []
        for line in self.browse([int(line_id) for line_id in board_vals]):
            vals = board_vals.get(str(line.id)) or board_vals.get(line.id)
            before = loaded.get(str(line.id)) or loaded.get(line.id)
            if before is None:
                continue
            for name in TUTOR_VIEW_FIELDS:
                if name not in vals:
                    continue
                now, mine, old = line[name] or False, vals[name] or False, before.get(name) or False
                if now not in (old, mine):
                    conflicts.append({"student": line.student_id.name, "column": self._fields[name]._description_string(self.env),
                                      "theirs": self._ems_value_text(name, now), "yours": self._ems_value_text(name, mine)})
        return conflicts

    @api.model
    def _ems_write_from_tutor_view(self, board_vals):
        """Write what was typed in the tutors' view: only the tutor's fields, each line its own
        values, with the minute's rules (the line's write checks them)."""
        for line_id, vals in board_vals.items():
            self.browse(int(line_id)).write({name: vals[name] or False for name in TUTOR_VIEW_FIELDS if name in vals})

    @api.model
    def _ems_recount_open_minutes(self, student_ids, grade_rounds):
        """Updates the outcome counts of these students in their board minutes of these rounds still open,
        after their grades changed. sudo: counts that follow the grades, whoever may change them (a
        subject's teacher does not write the tutor's minute)."""
        self.sudo().search([
            ("student_id", "in", student_ids), ("minute_id.grade_round", "in", grade_rounds),
            ("minute_id.state", "!=", "approved"), ("minute_id.board_is_current", "=", True),
        ])._ems_count_outcomes()

    def _ems_count_outcomes(self):
        """The outcomes passed and evaluated by each of these lines' students in their minute's round,
        from the round's grades of every session, but for the subjects whose convalidation is requested
        (issue #1091). In the second sitting, only what was sat in it: not the outcomes already passed
        before (issue #936). Two searches per round, and one more in the second sitting."""
        for grade_round, lines in self.grouped(lambda line: line.minute_id.grade_round).items():
            if not grade_round:
                continue
            counts = defaultdict(lambda: [0, 0])
            requested = {(line.student_id, line.grade_subject_id) for line in self.env["ems.grade_subject_line"].sudo().search([
                ("student_id", "in", lines.student_id.ids), ("round", "=", grade_round), ("convalidation_requested", "=", True)])}
            for outcome_line in self.env["ems.grade_outcome_line"].sudo().search([
                    ("student_id", "in", lines.student_id.ids),
                    ("grade_subject_id.round", "=", grade_round),
                    ("is_scored", "=", True)]):
                if (outcome_line.student_id, outcome_line.grade_subject_id) in requested:
                    continue
                if grade_round == SECOND_SITTING and outcome_line.is_locked:
                    continue
                count = counts[outcome_line.student_id.id]
                count[1] += 1
                if outcome_line.score >= 5:
                    count[0] += 1
            for line in lines:
                passed, evaluated = counts[line.student_id.id]
                if (line.passed_count, line.evaluated_count) != (passed, evaluated):
                    line.sudo().write({"passed_count": passed, "evaluated_count": evaluated})

    @api.model
    def _ems_decision_labels(self):
        """{decision: its label in the user's language}, for messages built in Python."""
        return dict(self._fields["decision"]._description_selection(self.env))

    @api.model
    def _ems_final_decisions(self, students, course):
        """{student id: board line} with the board's decision of `course` (issue #881): the second
        sitting's when the student reached it, the 3rd evaluation's otherwise. What the enrollment
        proposal, the course transition and the academic record read. One search. sudo: the reader
        (the secretary) need not see the minute."""
        lines = self.sudo().search([
            ("student_id", "in", students.ids), ("decision", "in", DECISIONS),
            ("minute_id.grade_round", "in", DECISION_ROUNDS), ("minute_id.course_id", "=", course.id)])
        decisions = {}
        for line in lines.sorted(lambda line: line.minute_id.grade_round):
            decisions[line.student_id.id] = line
        return decisions

    def ems_mark_seen(self):
        """The tutors' view marks the student it shows while the session is held (issue #949): the
        session cannot be finished before every student has been seen. Whoever writes the minute."""
        self.check_access("write")
        self.filtered(lambda line: not line.reviewed and line.minute_id.state == "meeting").reviewed = True
        return True

    def action_board_enrollment_proposal(self):
        """The student's enrollment proposal for the next course, generated from the board's
        decision (developer, issue #881) and opened in a new tab for the teaching team to complete:
        the same course with only the pending modules when they repeat, the next course's template
        plus the pending modules when they promote. An enrollment the student already has is opened
        instead. Built by the enrollment proposal wizard, with the user's own rights."""
        self.ensure_one()
        order = self.enrollment_order_id
        if not order:
            if self.decision not in ("promote", "repeat"):
                raise UserError(_("Only a student who promotes or repeats gets an enrollment proposal."))
            student = self.student_id
            wizard = self.env["ems.enrollment_proposal_wizard"].with_context(active_ids=student.ids).create({})
            year = wizard._ems_board_target_year(student, self)
            template = wizard.available_template_ids.filtered(lambda template: template.study_year == year)[:1]
            if not template:
                raise UserError(_("%(study)s has no enrollment template for course %(course)s.",
                                  study=student.study_id.name, course=year))
            wizard.template_id = template
            wizard.action_create_enrollments()
            self.invalidate_recordset(["enrollment_order_id"])
            order = self.enrollment_order_id
        return {"type": "ir.actions.act_url", "target": "new",
                "url": f"/odoo/action-ems.action_ems_enrollments/{order.id}"}


class EmsMinute(models.Model):
    _inherit = "ems.minute"

    grade_round = fields.Selection(string="Evaluation", selection=grade_round_selection, tracking=True,
                                   help="The round an evaluation board's minute is about.")
    board_difficulty_ids = fields.One2many(string="Group difficulties", comodel_name="ems.minute.board.difficulty",
                                           inverse_name="minute_id")
    board_student_ids = fields.One2many(string="Students", comodel_name="ems.minute.board.student", inverse_name="minute_id")
    # Calculated, like the counts below (CALCULATED_FIELDS).
    board_withdrawals = fields.Text(string="Withdrawals (students and reasons)", readonly=True, copy=False)
    # Who is listed in the text above: the next minutes list the rest.
    board_withdrawn_student_ids = fields.Many2many(string="Withdrawn students listed", comodel_name="res.partner",
                                                   relation="ems_minute_board_withdrawn_rel", column1="minute_id",
                                                   column2="student_id", copy=False, groups="base.group_system",
                                                   context={"active_test": False})   # they are archived
    board_absence_count = fields.Integer(string="Students missing more than 25% of the hours", readonly=True, copy=False)
    board_unjustified_count = fields.Integer(string="Students with unjustified absences above 5% of the hours",
                                             readonly=True, copy=False)
    board_working_count = fields.Integer(string="Students with a job", compute="_compute_board_working_count")
    # The group's totals of the students' table, always in step with it (the refresh button included).
    board_outcomes_passed = fields.Integer(string="Outcomes passed", compute="_compute_board_outcomes")
    board_outcomes_evaluated = fields.Integer(string="Outcomes evaluated", compute="_compute_board_outcomes")
    board_outcomes_passed_rate = fields.Float(string="Outcomes passed (%)", compute="_compute_board_outcomes",
                                              help="Outcomes passed over outcomes evaluated, for the whole group.")
    board_period_from = fields.Date(string="Term from", readonly=True, copy=False)
    board_period_to = fields.Date(string="Term until", readonly=True, copy=False)
    can_edit_board = fields.Boolean(string="Can edit the board sections", compute="_compute_can_edit_board",
                                    help="Whether the current user writes this minute: whoever only reads it gets "
                                         "the evaluation board's sections read-only.")

    # Issue #921: while the evaluation is ready to publish, what the student and the family are
    # about to read is only the Head of Studies' to change.
    board_family_comment_frozen = fields.Boolean(string="Family comments frozen",
                                                 compute="_compute_board_family_comment_frozen")

    # --- the course a board minute belongs to (issue #947) -----------------------------------------

    board_is_current = fields.Boolean(string="Of the current course", compute="_compute_board_is_current",
                                      search="_search_board_is_current",
                                      help="Whether the minute records an evaluation of the current course.")

    @api.model
    def _ems_board_course(self):
        """The course whose evaluations are being held: the centre's current one, which the course
        transition moves on, and not the calendar's (a September board before the transition is
        still the old course's). The calendar's only while the centre has set none."""
        return self.env.company.current_course_id or self.env["ems.course"].browse(
            self._ems_vals_from_start(fields.Datetime.now()).get("course_id"))

    @api.depends("course_id")
    def _compute_board_is_current(self):
        course = self._ems_board_course()
        for minute in self:
            minute.board_is_current = minute.course_id == course

    def _search_board_is_current(self, operator, value):
        positive = (operator == "=") == bool(value)
        return [("course_id", "=" if positive else "!=", self._ems_board_course().id)]

    @api.depends("group_id", "grade_round", "course_id")
    @api.depends_context("uid")
    def _compute_board_family_comment_frozen(self):
        """One search for the whole batch. sudo: the minute's writer need not read every session."""
        Session = self.env["ems.grade_subject"]
        frozen = set()
        if not Session._ems_user_manages_sessions():
            frozen = {(group.id, grade_round) for group, grade_round in Session.sudo()._read_group(
                [("group_id", "in", self.group_id.ids), ("state", "=", "ready")], groupby=["group_id", "round"])}
        for minute in self:
            minute.board_family_comment_frozen = minute.board_is_current and (minute.group_id.id, minute.grade_round) in frozen

    @api.depends("board_student_ids.works")
    def _compute_board_working_count(self):
        for minute in self:
            minute.board_working_count = len(minute.board_student_ids.filtered("works"))

    @api.depends("board_student_ids.passed_count", "board_student_ids.evaluated_count")
    def _compute_board_outcomes(self):
        for minute in self:
            passed = sum(minute.board_student_ids.mapped("passed_count"))
            evaluated = sum(minute.board_student_ids.mapped("evaluated_count"))
            minute.board_outcomes_passed = passed
            minute.board_outcomes_evaluated = evaluated
            minute.board_outcomes_passed_rate = passed / evaluated if evaluated else 0.0

    # --- nothing is written before the session starts ------------------------------------------------

    board_content_locked = fields.Boolean(
        string="Board not started", compute="_compute_board_content_locked",
        help="An evaluation board's session has not been started: its minute and its evaluation are read only. "
             "The call can still be prepared, the Head of Studies can still correct grades, and the administrator "
             "is never stopped.")

    @api.depends("state", "grade_round", "course_id")
    @api.depends_context("uid")
    def _compute_board_content_locked(self):
        admin = self.env.user.has_group("ems.group_academic_admin")
        for minute in self:
            minute.board_content_locked = bool(
                not admin and minute.state == "draft" and minute.grade_round and minute.board_is_current)

    @api.model
    def _ems_board_not_started_message(self):
        return _("The board's session has not been started: until then its evaluation is read only. Start it from the "
                 "evaluation screen.")

    def _ems_check_board_started(self):
        if not self.env.su and any(self.mapped("board_content_locked")):
            raise UserError(self._ems_board_not_started_message())

    @api.model
    def _ems_unstarted_boards(self, group_ids, rounds):
        """{(group id, round)} of the current course's boards among these whose session has not been
        started. One search. sudo: whoever grades need not read the minute."""
        # A board only scheduled (issue #976) does not count: its evaluation has not reached it.
        return {(minute.group_id.id, minute.grade_round) for minute in self.sudo().search([
            ("group_id", "in", group_ids), ("grade_round", "in", rounds), ("state", "=", "draft"),
            ("board_period_from", "!=", False), ("board_is_current", "=", True)])}

    @api.depends("state", "redactor_employee_id", "approver_employee_id")
    @api.depends_context("uid")
    def _compute_can_edit_board(self):
        # The minute's own write rules decide, one check for the whole batch.
        writable = self._origin._filtered_access("write")
        for minute in self:
            minute.can_edit_board = not minute._origin or minute._origin in writable

    # --- creation: scheduled with the evaluation, filled when its sessions reach the board -------

    def _ems_board_unfilled(self):
        """Those with nothing of the evaluation yet: dated when it was created (issue #976) and not
        reached by it."""
        return self.filtered(lambda minute: minute.grade_round and not minute.board_period_from
                             and not minute.sudo().board_student_ids)

    @api.model
    def _ems_create_board_minutes(self, evaluations):
        """One evaluation board minute per evaluation (developer, issue #880),
        written by the group's tutor, with the four difficulty areas. While the evaluation is open
        it is only scheduled (issue #976). Once it reaches the board it gets the students,
        their outcomes and the statistics, and its writer a quiet task; once, so that going back and
        forth loses nothing. sudo: whoever changes its state (the Head of Studies) need not
        be able to create the tutor's minute."""
        board_type = self.env.ref(BOARD_TYPE_XMLID, raise_if_not_found=False)
        # A reinforcement group has none: its students' grades go to the board of their main group (issue #989).
        evaluations = evaluations.sudo().filtered(lambda evaluation: evaluation.group_id.group_type != "reinforcement")
        if not board_type or not evaluations:
            return self.browse()
        Minute = self.sudo()
        defaults = {default.area: default for default in self.env["ems.minute.board.difficulty.default"].sudo().search([])}
        difficulties = [(0, 0, {
            "area": area,
            "tests": defaults[area].tests if area in defaults else False,
            "objectives": defaults[area].objectives if area in defaults else False,
        }) for area, _label in DIFFICULTY_AREAS]
        existing = {(minute.group_id.id, minute.grade_round): minute
                    for minute in evaluations._ems_board_minutes([("type_id", "=", board_type.id)])}
        boards = Minute
        for evaluation in evaluations.sorted(lambda evaluation: evaluation.group_id.name or ""):
            group = evaluation.group_id
            minute = existing.get((group.id, evaluation.round))
            new = not minute
            if new:
                minute = Minute.create({
                    "type_id": board_type.id,
                    "group_id": group.id,
                    "grade_round": evaluation.round,
                    "evaluation_id": evaluation.id,
                    "course_id": self._ems_board_course().id,
                    "redactor_employee_id": group.tutor_id.id or False,
                    "board_difficulty_ids": difficulties,
                })
            if evaluation.state != "open" and minute.state in ("draft", "meeting") and minute._ems_board_unfilled():
                if not new:
                    minute._ems_board_follow_group()
                minute._ems_board_prefill()
                boards |= minute
        boards._ems_sync_board_task()
        return boards

    def _ems_board_follow_group(self):
        """What may have changed since the board was scheduled: the group's tutor, who writes it, and
        the teachers who joined its team, who are convened too (nobody is taken off)."""
        self.ensure_one()
        tutor = self.env["hr.employee.public"].browse(self.group_id.tutor_id.id)
        if tutor and tutor.id != self.redactor_employee_id.id:
            if self.approver_employee_id.id == self.redactor_employee_id.id:
                self.approver_employee_id = tutor.id
            self.redactor_employee_id = tutor.id
        team = self.env["ems.meeting.presence"]._ems_convened_employees(
            self._ems_presence_scope(), self.env.company, self.department_id, self.workgroup_id, self.group_id)
        convened = set((self.attendee_ids | self.absentee_ids).ids)
        new = [employee_id for employee_id in team.ids if employee_id not in convened]
        if new:
            self.write({"attendee_ids": [(4, employee_id) for employee_id in new]})

    @api.model
    def _ems_book_boards(self, evaluations, schedule):
        """Date, room and end of the boards of these evaluations, given as {group id:
        (start, room, end)}, and the call queued of those whose date or room change (issues #958,
        #976, #1015). The user's own reservation of the room is taken over. A board with no minute
        yet gets one. Returns how many changed."""
        evaluations = evaluations.filtered(lambda evaluation: evaluation.group_id.id in schedule)
        if not evaluations:
            return 0
        self._ems_create_board_minutes(evaluations)
        booked = 0
        for minute in evaluations._ems_board_minutes([("state", "=", "draft")]).with_context(self.env.context):
            start, room, end = schedule[minute.group_id.id]
            if not end or end <= start:
                raise ValidationError(_("%(group)s: the end of the board must be after its start.", group=minute.group_id.name))
            hours = self.env["ems.datetime_utils"].hours_between(start, end)
            moved = not minute.call_sent_datetime or (minute.start_datetime, minute.space_id.id) != (start, room.id)
            if not moved and not float_compare(minute.duration, hours, precision_digits=4):
                continue
            vals = {"start_datetime": start, "duration": hours, "absorb_own_reservation": True}
            # An empty room removes the one given before, never one set by hand on a board not dated.
            if room or minute.call_sent_datetime or minute._ems_board_unfilled():
                vals["space_id"] = room.id
            try:
                minute.write(vals)
            except ValidationError as error:
                raise ValidationError(f"{minute.group_id.name}: {error.args[0]}") from error
            if not moved:
                booked += 1
                continue
            # One job each: rendering and queueing the emails takes a moment.
            minute.with_delay(description=_("Send the call of the evaluation board"))._ems_board_send_call()
            booked += 1
        return booked

    def _ems_board_last_course(self):
        """Whether the minute's group is in its study's last course (no group of the study above it):
        its students graduate instead of promoting."""
        self.ensure_one()
        group = self.group_id
        return bool(group) and not self.env["ems.group"].sudo().search_count([
            ("study_id", "=", group.study_id.id), ("course", ">", group.course)], limit=1)

    def _ems_board_subjects(self, students):
        """{student id: (passed subjects, failed subjects)} in the course up to the minute's round,
        by the academic record's own rule (ems.grade_outcome_line._ems_subjects_passed: an outcome
        below 5 or never scored fails the subject); a convalidated subject counts as passed. Two
        searches for every student."""
        self.ensure_one()
        passed = self.env["ems.grade_outcome_line"]._ems_subjects_passed_in([
            ("student_id", "in", students.ids), ("grade_subject_id.round", "<=", self.grade_round)])
        Subject = self.env["ems.subject"]
        subjects = defaultdict(lambda: (Subject, Subject))
        for (student_id, subject_id), is_passed in passed.items():
            ok, ko = subjects[student_id]
            if is_passed:
                subjects[student_id] = (ok | Subject.browse(subject_id), ko)
            else:
                subjects[student_id] = (ok, ko | Subject.browse(subject_id))
        return subjects

    def _ems_board_failed_subjects(self, students):
        """{student id: subjects} failed in the course up to the minute's round (_ems_board_subjects)."""
        Subject = self.env["ems.subject"]
        return defaultdict(lambda: Subject, {student_id: failed for student_id, (__, failed)
                                              in self._ems_board_subjects(students).items()})

    def _ems_board_propose_decisions(self):
        """The board's decision, proposed from the grades (developer, issue #881) every time the
        grades are read (on creation and on request: the tutor's choice is replaced too).
        3rd evaluation: only for the students who passed every module, who finish the course: they
        get the title in the study's last course and promote otherwise; the rest are decided by the
        second sitting. Second sitting: in the last course, gets the title with every module passed
        and repeats otherwise; before it, promotes when the hours of the passed modules reach the
        centre's rate (res.company.ems_board_promotion_rate, 60% by default) and repeats otherwise.
        None for a student with a convalidation still to be resolved (issue #1091): the board decides.
        Three searches for the whole minute."""
        rate = self.env.company.ems_board_promotion_rate
        for minute in self.filtered(lambda minute: minute.grade_round in DECISION_ROUNDS):
            lines = minute.board_student_ids
            if not lines:
                continue
            last_course = minute._ems_board_last_course()
            subjects = minute._ems_board_subjects(lines.student_id)
            requested = self.env["ems.grade_subject_line"].sudo().search([
                ("student_id", "in", lines.student_id.ids), ("convalidation_requested", "=", True)]).student_id
            for line in lines:
                decision = False
                if line.student_id.id in subjects and line.student_id not in requested:
                    passed, failed = subjects[line.student_id.id]
                    hours = sum((passed | failed).mapped("total_hours"))
                    passed_hours = sum(passed.mapped("total_hours"))
                    if not failed:
                        decision = "graduate" if last_course else "promote"
                    elif minute.grade_round == FINAL_ROUND:
                        decision = "repeat" if last_course or not (hours and passed_hours * 100 >= rate * hours) else "promote"
                line.decision = decision

    def _ems_board_students(self):
        """The group's students: those it tutors (tutorship_group_id), the ones the board talks about.
        The second sitting's board only those who reached it, with a grade line in its sessions."""
        self.ensure_one()
        students = self.env["res.partner"].sudo().search([
            ("tutorship_group_id", "=", self.group_id.id), ("contact_type", "=", "student")])
        if self.grade_round == FINAL_ROUND and students:
            students = self.env["ems.grade_subject_line"].sudo().search([
                ("student_id", "in", students.ids), ("grade_subject_id.round", "=", FINAL_ROUND)]).student_id
        return students

    def _ems_board_prefill(self):
        """Fill the students, once, and the statistics (_ems_board_refresh_statistics)."""
        for minute in self.sudo():
            minute.board_student_ids = [(5, 0, 0)] + [
                (0, 0, {"student_id": student.id}) for student in minute._ems_board_students()]
            minute.action_board_refresh_grades()
            period_from, period_to = minute._ems_board_period()
            minute.write({"board_period_from": period_from, "board_period_to": period_to})
        self._ems_board_refresh_statistics()

    def action_board_refresh_grades(self):
        """The outcomes passed and evaluated in the round, per student, from the round's grades of
        every session: filled on creation and again on request while the minute is open (the grades
        can change during the board). Two searches for the whole minute. Only whoever writes the
        minute, even when no count changes."""
        self.check_access("write")
        self._ems_check_board_started()
        # An earlier course's minute keeps its figures: today's grades are another course's.
        for minute in self.filtered("board_is_current"):
            if not minute.board_student_ids or not minute.grade_round:
                continue
            minute.board_student_ids._ems_count_outcomes()
            minute._ems_board_propose_decisions()
        self._ems_board_refresh_statistics()
        return True

    def _ems_board_refresh_statistics(self):
        """The withdrawals and the absences of the term as they are registered now: when the minute
        is filled, when its session starts and finishes, and on request while it is open. The term
        stays the one it was filled with. Not stored computes: an approved minute keeps its figures
        whatever changes later in the roll-calls or the exits. sudo: nobody writes them by hand."""
        for minute in self.sudo().filtered(lambda minute: minute.board_is_current and minute.board_period_from
                                           and minute.state != "approved"):
            withdrawn = minute._ems_board_withdrawn_students()
            absent, unjustified = minute._ems_board_absences(
                minute.board_student_ids.student_id, minute.board_period_from, minute.board_period_to)
            minute.write({
                "board_withdrawals": minute._ems_board_withdrawals(withdrawn) or False,
                "board_withdrawn_student_ids": [(6, 0, withdrawn.ids)],
                "board_absence_count": absent,
                "board_unjustified_count": unjustified,
            })

    def _ems_board_previous(self):
        """The group's previous board minute of the course, if any."""
        self.ensure_one()
        return self.sudo().search([
            ("type_id", "=", self.type_id.id), ("group_id", "=", self.group_id.id),
            ("grade_round", "<", self.grade_round), ("date", "!=", False), ("course_id", "=", self.course_id.id)],
            order="grade_round desc", limit=1)

    def _ems_board_period(self):
        """The term the statistics cover: from the group's previous board minute (or the start of
        the course, 1 September) until today."""
        self.ensure_one()
        today = self.env["ems.datetime_utils"].get_local_today()
        previous = self._ems_board_previous()
        return previous.date if previous else self._ems_board_course_start(), today

    def _ems_board_course_start(self):
        """1 September of the minute's course."""
        self.ensure_one()
        today = self.env["ems.datetime_utils"].get_local_today()
        return date(self.course_id.start or (today.year if today.month >= 9 else today.year - 1), 9, 1)

    def _ems_board_withdrawn_students(self):
        """The group's students who withdrew or were expelled during the course and are in no minute
        yet (issue #1026), whatever the exit date: one registered late, or left out of the previous
        minute, comes out in this one.

        The exit deletes the student's enrollments and detaches them from the group, so the group
        comes from the year record it froze, or from the previous minute's table (a student whose
        tutorship was transferred here). Three searches."""
        self.ensure_one()
        minute = self.sudo()
        listed = minute.search([
            ("course_id", "=", minute.course_id.id), ("id", "!=", minute.id),
            ("board_withdrawn_student_ids", "!=", False)]).board_withdrawn_student_ids
        return minute.env["res.partner"].with_context(active_test=False).search([
            ("exit_type", "in", ("withdrawal", "expulsion")), ("exit_course_id", "=", minute.course_id.id),
            ("exit_date", ">=", minute._ems_board_course_start()), ("id", "not in", listed.ids),
            "|", ("id", "in", minute._ems_board_previous().board_student_ids.student_id.ids),
            ("year_record_ids", "any", [
                ("course_id", "=", minute.course_id.id), ("group_id", "=", minute.group_id.id)]),
        ])

    def _ems_board_withdrawals(self, withdrawn):
        """The text of the withdrawals: the `withdrawn` students, one per line, with the reason
        registered (or the kind of exit, without one), and then those whose withdrawal is expected.
        Stored, so in the centre's language. One search."""
        self.ensure_one()
        centre_env = self.env["res.company"]._ems_centre_env()
        expected = centre_env["res.partner"].sudo().search([
            ("tutorship_group_id", "=", self.group_id.id), ("contact_type", "=", "student"),
            ("withdrawal_expected", "=", True)])
        lines = [f"{student.name}: {' '.join((student.exit_reason or '').split()) or student._ems_exit_label()}"
                 for student in withdrawn.with_env(centre_env).sudo().sorted("name")]
        for student in expected.sorted("name"):
            note = " ".join((student.withdrawal_expected_note or "").split())
            line = centre_env._("%s: withdrawal in process", student.name)
            lines.append(f"{line} ({note})" if note else line)
        return "\n".join(lines)

    def _ems_board_absences(self, students, period_from, period_to):
        """How many students missed more than 25% of their hours in the term, and how many have
        unjustified absences above 5%, from the roll-calls (ems.attendance_session_line). Hours are
        each session's length: one grouped query for the whole group. Raw SQL: the length lives on
        the session header (start_time/end_time), which _read_group cannot sum through the line."""
        if not students:
            return 0, 0
        justified = self.env.ref("ems.attendance_status_justified").id
        self.env["ems.attendance_session_line"].flush_model()
        self.env["ems.attendance_session_header"].flush_model(["start_time", "end_time", "active"])
        self.env.cr.execute("""
            SELECT line.student_id,
                   SUM(header.end_time - header.start_time) AS total,
                   SUM(CASE WHEN status.category = 'absence' THEN header.end_time - header.start_time ELSE 0 END) AS absent,
                   SUM(CASE WHEN status.category = 'absence' AND status.id != %s
                            THEN header.end_time - header.start_time ELSE 0 END) AS unjustified
              FROM ems_attendance_session_line line
              JOIN ems_attendance_session_header header ON header.id = line.attendance_session_id
              JOIN ems_attendance_status status ON status.id = line.status_id
             WHERE line.student_id IN %s AND line.date BETWEEN %s AND %s
               AND line.active AND header.active
             GROUP BY line.student_id
        """, (justified, tuple(students.ids), period_from, period_to))
        absent = unjustified = 0
        for __, total, absent_hours, unjustified_hours in self.env.cr.fetchall():
            if total:
                absent += absent_hours / total > ABSENCE_THRESHOLD
                unjustified += unjustified_hours / total > UNJUSTIFIED_THRESHOLD
        return absent, unjustified

    def _ems_sync_board_task(self):
        """A quiet "Write the evaluation board minute" task for its writer (the group's tutor) while
        it is being written; done once it is sent for approval."""
        activity_type = self.env.ref(WRITE_TASK)
        for minute in self.sudo().filtered("grade_round"):
            writing = minute.state in ("draft", "meeting") and not minute._ems_board_unfilled()
            users = minute.redactor_employee_id.user_id if writing else self.env["res.users"]
            minute._ems_sync_user_tasks(activity_type, users, minute.date or self.env["ems.datetime_utils"].get_local_today(),
                                        done=minute.state in ("to_approve", "approved"))

    @api.model_create_multi
    def create(self, vals_list):
        check_calculated(self, vals_list, CALCULATED_FIELDS)
        return super().create(vals_list)

    def write(self, vals):
        check_calculated(self, [vals], CALCULATED_FIELDS)
        if BOARD_CONTENT_FIELDS & set(vals):
            self._ems_check_board_started()
        boards = self.filtered("grade_round") if vals.get("start_datetime") and "course_id" not in vals else self.browse()
        if boards:
            # The date would move the minute to the calendar's course (issue #947): it keeps its own.
            for course, minutes in boards.grouped("course_id").items():
                minutes.write(dict(vals, course_id=course.id))
            return (self - boards).write(vals) if self - boards else True
        result = super().write(vals)
        if {"state", "redactor_employee_id"} & set(vals):
            self.filtered("grade_round")._ems_sync_board_task()
        return result


class EmsGradeEvaluation(models.Model):
    _inherit = "ems.grade_evaluation"

    def _ems_board_minutes(self, domain=()):
        """The board minutes of these evaluations matching `domain`. One search."""
        evaluations = {(evaluation.group_id.id, evaluation.round) for evaluation in self}
        minutes = self.env["ems.minute"].sudo().search([
            ("group_id", "in", self.group_id.ids), ("grade_round", "in", self.mapped("round")),
            ("board_is_current", "=", True), *domain])
        return minutes.filtered(lambda minute: (minute.group_id.id, minute.grade_round) in evaluations)

    def _ems_uses(self):
        # A board minute would be left behind: the evaluation has already been to the board. One only
        # scheduled goes away with it (issue #976).
        minutes = self._ems_board_minutes()
        minutes -= minutes._ems_board_unfilled().filtered(lambda minute: minute.state == "draft")
        return super()._ems_uses() + [
            (minute.group_id, _("board minute"), self.env["ems.subject"]) for minute in minutes]

    def _ems_state_changed(self, before, new_state):
        super()._ems_state_changed(before, new_state)
        if new_state == "board":
            self.env["ems.minute"]._ems_create_board_minutes(self)


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    @api.model
    def apply_grade_changes(self, outcome_vals, subject_vals, provisional_outcomes=None, loaded=None, board_vals=None):
        """The tutors' view also sends what the tutor types on each student's board line (issue
        #898): written in the same request as the grades, and held back with them if somebody else
        changed one. The grades written also update the outcome counts of their students' board
        minutes still open, never the decision the tutor chose (only "Update the outcomes from the
        grades" proposes it again)."""
        lines = self.env["ems.minute.board.student"]
        if loaded and board_vals:
            conflicts = lines._ems_board_conflicts(board_vals, loaded.get("board") or {})
            if conflicts:
                return {"conflicts": self._ems_grade_conflicts(
                    outcome_vals, subject_vals, provisional_outcomes or {}, loaded) + conflicts}
        result = super().apply_grade_changes(outcome_vals, subject_vals, provisional_outcomes, loaded)
        if result is not True:
            return result
        if board_vals:
            lines._ems_write_from_tutor_view(board_vals)
        if outcome_vals:
            # sudo: whoever grades a line may not read its session.
            graded = self.env["ems.grade_outcome_line"].sudo().browse([int(line_id) for line_id in outcome_vals])
            lines._ems_recount_open_minutes(graded.student_id.ids, list(set(graded.grade_subject_id.mapped("round"))))
        return result


class ResPartner(models.Model):
    _inherit = "res.partner"

    def write(self, vals):
        # Whoever comes back is no longer a withdrawal some minute listed: if they leave again, the
        # next one lists them (issue #1026).
        back = self.filtered("exit_type") if "exit_type" in vals and not vals["exit_type"] else self.browse()
        result = super().write(vals)
        if back:
            self.env["ems.minute"].sudo().search([("board_withdrawn_student_ids", "in", back.ids)]).write(
                {"board_withdrawn_student_ids": [(3, student.id) for student in back]})
        return result

    def _ems_exit_label(self):
        """What the board minute says of an exit registered without a reason."""
        self.ensure_one()
        if self.exit_type == "expulsion":
            return self.env._("Expulsion")
        return {"voluntary": self.env._("Voluntary withdrawal"),
                "ex_officio": self.env._("Ex officio withdrawal")}.get(self.withdrawal_mode, self.env._("Withdrawal"))

    def _ems_portal_board_comments(self):
        """{round: the tutor's comment for the family} from this course's evaluation board minutes
        (issue #880), for the rounds the portal shows. sudo, scoped to this student."""
        self.ensure_one()
        lines = self.env["ems.minute.board.student"].sudo().search([
            ("student_id", "=", self.id), ("family_comment", "!=", False), ("minute_id.grade_round", "!=", False),
            ("minute_id.board_is_current", "=", True)])
        return {line.minute_id.grade_round: line.family_comment for line in lines}
