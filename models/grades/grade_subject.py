# -*- coding: utf-8 -*-

from collections import defaultdict

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression
from ..shared import base
from ..shared.server_flag import SERVER_FLAG
from .grade_outcome_line import STUDENT_MARK_FLAG
from psycopg2 import IntegrityError

# The students a subject's evaluation has nothing to ask about: convalidated, or waiting for it (issue #1091).
NOT_EVALUATED_DOMAIN = ["|", ("is_convalidated", "=", True), ("convalidation_requested", "=", True)]
EVALUATED_DOMAIN = [("is_convalidated", "=", False), ("convalidation_requested", "=", False)]

# The three evaluations of the continuous evaluation (the course's first sitting) and the second
# sitting, the last round (issue #878): only the modules a student has not passed by then, with the
# outcomes passed kept (issue #881).
SECOND_SITTING = "4"
grade_round_selection = [("1", "1a"), ("2", "2a"), ("3", "3a"), (SECOND_SITTING, "Second sitting")]
# "ready" (issue #921): after the board and before publishing, when only the Head of Studies (and the
# administrator) may still correct anything.
grade_state_selection = [("open", "Open"), ("board", "Board"), ("ready", "Ready to publish"),
                         ("published", "Published"), ("final", "Finalised")]
STATE_ORDER = [state for state, _label in grade_state_selection]
# Fields only the Head of Studies (or an administrator) may change on a session: its place in the
# evaluation calendar and what teachers may do in it (issue #878).
MANAGED_FIELDS = {"state", "claim_date_from", "claim_date_to", "allow_provisional"}
# What makes a session the one it is (issue #1069): set when it is created, the screens never change
# it afterwards (the administrator may).
SESSION_FIXED_FIELDS = {"group_id", "subject_id", "round", "teacher_id", "planning_id", "has_planning"}
# Those that are the same for every subject of a group's evaluation, changed all at once.
EVALUATION_FIELDS = MANAGED_FIELDS - {"state"}
# What the students and families have already seen: its weights no longer follow the planning.
FROZEN_WEIGHT_STATES = ("published", "final")
# The Head of Studies and the Deputy change any grade until it is published.
UNPUBLISHED_STATES = tuple(state for state in STATE_ORDER if state not in FROZEN_WEIGHT_STATES)
# What a grade grid's cell is made of, per line model: the fields that change together (issue #917).
OUTCOME_CELLS = {"outcome": ("score", "is_scored", "is_pdac")}
SUBJECT_CELLS = {"external": ("external_score", "external_is_scored"),
                 "internal": ("is_overridden", "internal_score"),
                 "notes": ("notes",)}

class EmsGradeSubject(models.Model):
    _name = "ems.grade_subject"
    _description = "Grade session: student grading per learning outcome for a group, subject and round."
    _inherit = ['ems.base']
    _sql_constraints = [
        (
            'grade_subject_is_duped',
            'UNIQUE(group_id, subject_id, round)',
            'A grade session already exists for this group, subject and round.' # Translated within 'create'.
        )
    ]

    group_id = fields.Many2one(string="Group", comodel_name="ems.group", required=True)
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", required=True)
    allowed_subject_ids = fields.Many2many(related="group_id.study_id.subject_ids", store=False)
    round = fields.Selection(string="Round", selection=grade_round_selection, default="1", required=True)
    state = fields.Selection(string="State", selection=grade_state_selection, default="open", required=True, tracking=True)
    claim_date_from = fields.Datetime(string="Claims from", help="Moment from which students may claim a grade of this session once it is published.")
    claim_date_to = fields.Datetime(string="Claims until", help="Last moment students may claim a grade of this session.")
    allow_provisional = fields.Boolean(string="Orientative grades allowed", default=True, help="Teachers may mark a learning outcome's grade as orientative.")
    provisional_outcome_ids = fields.Many2many(string="Orientative outcomes", comodel_name="ems.outcome",
                                               relation="ems_grade_subject_provisional_outcome_rel",
                                               help="Outcomes whose grades are all orientative: every grade entered in them is marked as orientative.")
    teacher_id = fields.Many2one(string="Teacher", comodel_name="hr.employee", domain="[('employee_type', '=', 'teacher')]", default=lambda self: self._default_teacher_id())

    # Issue #917: every teacher of the subject in the group shares the session. Not stored: it
    # follows ems.teaching and the substitutions as they change.
    teaching_teacher_ids = fields.Many2many(string="Teachers", comodel_name="hr.employee",
                                            compute="_compute_teaching_teacher_ids", search="_search_teaching_teacher_ids", compute_sudo=True)
    teaching_user_ids = fields.Many2many(string="Users teaching the session", comodel_name="res.users",
                                         compute="_compute_teaching_user_ids", search="_search_teaching_user_ids", compute_sudo=True)
    # Issue #1014: their names, for screens shown to users who cannot read employees (the tutors' view).
    teacher_names = fields.Char(string="Teachers' names", compute="_compute_teacher_names", compute_sudo=True)

    planning_id = fields.Many2one(string="Planning", comodel_name="ems.planning", compute="_compute_planning_id", store=True)
    has_planning = fields.Boolean(string="Has planning", compute="_compute_has_planning", store=True)
    can_edit = fields.Boolean(string="Can edit", compute="_compute_can_edit", store=False, help="Whether the current user may edit the grades at the session's current state.")
    can_override = fields.Boolean(string="Can override the centre grade", compute="_compute_can_override",
                                  help="Whether the current user may type the centre grade over the one the outcomes give.")

    grade_outcome_line_ids = fields.One2many(string="Grades per outcome", comodel_name="ems.grade_outcome_line", inverse_name="grade_subject_id")
    grade_subject_line_ids = fields.One2many(string="Subject grades", comodel_name="ems.grade_subject_line", inverse_name="grade_subject_id")

    @api.depends("group_id", "subject_id", "teacher_id")
    def _compute_teaching_teacher_ids(self):
        """The session's own teacher plus whoever teaches its subject to its group. One search for
        every session."""
        by_pair = defaultdict(lambda: self.env["hr.employee"])
        for teaching in self.env["ems.teaching"].sudo().search([
                ("group_id", "in", self.group_id.ids), ("subject_id", "in", self.subject_id.ids)]):
            by_pair[(teaching.group_id.id, teaching.subject_id.id)] |= teaching.teacher_id
        for session in self:
            session.teaching_teacher_ids = session.teacher_id | by_pair[(session.group_id.id, session.subject_id.id)]

    # Apart from the teachers: their users (substitutes included) are found employee by employee, a
    # cost the teachers' names do not need (issue #1014).
    @api.depends("teaching_teacher_ids")
    def _compute_teaching_user_ids(self):
        for session in self:
            session.teaching_user_ids = session.teaching_teacher_ids.acting_user_ids

    @api.depends("teaching_teacher_ids.name")
    def _compute_teacher_names(self):
        for session in self:
            session.teacher_names = ", ".join(session.teaching_teacher_ids.sorted("name").mapped("name"))

    def _search_teaching_teacher_ids(self, operator, value):
        return self._ems_domain_of_teachers([("name" if isinstance(value, str) else "id", operator, value)])

    def _search_teaching_user_ids(self, operator, value):
        return self._ems_domain_of_teachers([("acting_user_ids", operator, value)])

    @api.model
    def _ems_domain_of_teachers(self, employee_domain):
        """The sessions of the employees matching `employee_domain`: those that carry one of them
        and those of a group and subject one of them teaches. Used by the record rules."""
        employees = self.env["hr.employee"].sudo().search(employee_domain)
        subjects_by_group = defaultdict(set)
        for teaching in self.env["ems.teaching"].sudo().search([("teacher_id", "in", employees.ids)]):
            subjects_by_group[teaching.group_id.id].add(teaching.subject_id.id)
        return expression.OR([[("teacher_id", "in", employees.ids)]] + [
            [("group_id", "=", group_id), ("subject_id", "in", sorted(subject_ids))]
            for group_id, subject_ids in subjects_by_group.items()])

    @api.depends("group_id.study_id", "group_id.parent_group_ids.study_id", "subject_id")
    def _compute_planning_id(self):
        for session in self:
            session.planning_id = False
            # A reinforcement group has no study: its subject is planned in the study of its main groups (issue #989).
            studies = session.group_id.study_id or session.group_id.parent_group_ids.study_id
            if studies and session.subject_id:
                # Live grade sessions only ever target the current course (issue #503) - once
                # ems.planning is course-scoped, an unscoped search could pick up a different
                # year's ponderations for the same study+subject.
                session.planning_id = self.env["ems.planning"].search([
                    ("study_id", "in", studies.ids),
                    ("subject_id", "=", session.subject_id.id),
                    ("course_id", "=", session.env.company.current_course_id.id),
                ], limit=1) or False

    def _ems_refresh_weights(self):
        """Copy the planning's weights again into the grade lines of these sessions, except the
        published and finalised ones, so their centre and final grades follow (issue #926). Marked
        for recompute rather than written: no grade is edited, so write()'s state guard does not apply."""
        sessions = self.sudo().filtered(lambda session: session.state not in FROZEN_WEIGHT_STATES)
        for lines, names in ((sessions.grade_outcome_line_ids, ["ponderation"]),
                             (sessions.grade_subject_line_ids, ["internal_ponderation", "external_ponderation"])):
            for name in names:
                self.env.add_to_compute(lines._fields[name], lines)
            lines.modified(names)

    @api.depends("planning_id")
    def _compute_has_planning(self):
        for session in self:
            session.has_planning = bool(session.planning_id)

    @api.depends_context("uid")
    @api.depends("state", "group_id")
    def _compute_can_edit(self):
        # open: the subject's teachers (issue #973); board: only the group's tutor; published and final: only
        # admin (issue #879 lets an accepted claim correct a published grade). The Head of Studies and the
        # Deputy correct any grade not published yet, and admin. While open: the teachers of the session
        # (or whoever created it). Whoever only reads every session (the secretariat) must not be offered a
        # grid it cannot save.
        user = self.env.user
        is_admin = user.has_group("ems.group_academic_admin")
        # Nothing is written in a board before its session is started.
        unstarted = self.sudo().filtered(lambda session: session.state == "board")._ems_unstarted()
        manages = self._ems_user_manages_sessions()
        for session in self:
            # sudo: the tutor of a repeater edits their grades in a session of a group they cannot read.
            record = session.sudo()
            is_tutor = base.EmsBase.user_acts_as_tutor(self, record.group_id.tutor_id)
            if is_admin or (manages and record.state in UNPUBLISHED_STATES):
                session.can_edit = True
            elif record.state == "open":
                session.can_edit = record.create_uid == user or user in record.teaching_user_ids
            elif record.state == "board":
                session.can_edit = is_tutor and (record.group_id.id, record.round) not in unstarted
            else:
                session.can_edit = False

    @api.depends_context("uid")
    @api.depends("state", "group_id", "teacher_id")
    def _compute_can_override(self):
        # An emergency tool (issue #928): the administrator, and the Head of Studies or Deputy above
        # the session's teachers (or the Director) while they can edit the grades, i.e. not published.
        user = self.env.user
        is_admin = user.has_group("ems.group_academic_admin")
        is_head = user.has_group("ems.group_head_of_studies")
        for session in self:
            session.can_override = is_admin or (
                is_head and session.state in UNPUBLISHED_STATES and user in session._ems_heads_of_studies())

    def _ems_check_pdac_allowed(self):
        # Issue #934: in the second sitting an outcome is left blank (not sat) or gets its grade.
        if any(session.round == SECOND_SITTING for session in self):
            raise UserError(_("There is no loss of the right to continuous assessment in the second sitting: leave "
                              "the cell blank if the student did not sit, or type the grade."))

    def _ems_heads_of_studies(self):
        """The users who head the studies of this session's teachers (the group's tutor without any):
        whoever holds that role up their chain of command, themselves included, and the Director."""
        self.ensure_one()
        session = self.sudo()
        users = self.env.company.sudo().director_id.user_id
        for teacher in session.teaching_teacher_ids or session.group_id.tutor_id:
            head = teacher.find_head_of_studies()
            while head and head.user_id not in users:
                users |= head.user_id
                head = head.parent_id and head.parent_id.find_head_of_studies()
        return users

    def _ems_ready_error(self):
        return UserError(_("This evaluation session is ready to publish; only the Head of Studies (or an administrator) can edit the grades."))

    def _ems_check_can_edit(self, student=None):
        """Raise the reason the current user may not edit this session's grades (see can_edit).
        Shared by the outcome and subject lines' write(), which pass the line's student: once the
        student's own evaluation is at the board, the tutor who follows them may edit their grades
        too, whatever group the session is and whether it is still open there (issue #878: a 2nd-year
        student's 1st-year module). Never before their board (issue #973)."""
        for session in self:
            if session.can_edit:
                continue
            record = session.sudo()
            if (student and record.state in ("open", "board")
                    and base.EmsBase.user_acts_as_tutor(self, student.tutor_id)
                    and session._ems_at_board_for(student)):
                continue
            if record.state == "final":
                raise UserError(_("This evaluation session is final; only administrators can edit the grades."))
            if record.state == "ready":
                raise self._ems_ready_error()
            if record.state == "published":
                raise UserError(_("The grades of this evaluation session are published; only administrators can edit them."))
            # At the board, but its session (the group's, or the student's own) is not started yet.
            at_board = record.state == "board" or (student and session._ems_student_at_board(student))
            if at_board and base.EmsBase.user_acts_as_tutor(
                    self, student.tutor_id if student else record.group_id.tutor_id):
                raise UserError(self.env["ems.minute"]._ems_board_not_started_message())
            if record.state == "open":
                raise UserError(_("While the evaluation is open, only the teachers of the subject, the Head of Studies or an administrator can edit the grades."))
            raise UserError(_("This evaluation session is in the board stage; only the group's tutor, the Head of Studies or an administrator can edit the grades."))

    def _ems_unstarted(self):
        """{(group id, round)} of these sessions whose board session is not started."""
        return self.env["ems.minute"]._ems_unstarted_boards(self.group_id.ids, self.mapped("round")) if self else set()

    def _ems_student_at_board(self, student):
        """Whether the student is at the board in this round: this session is, or the evaluation of
        the group that tutors them (a module taken with another group)."""
        self.ensure_one()
        return self.sudo().state == "board" or bool(self.env["ems.grade_evaluation"].sudo().search_count([
            ("group_id", "=", student.sudo().tutorship_group_id.id), ("round", "=", self.sudo().round),
            ("state", "=", "board")], limit=1))

    def _ems_at_board_for(self, student):
        """Whether the student is at a board already started in this round, so their tutor may edit."""
        self.ensure_one()
        if not self._ems_student_at_board(student):
            return False
        group = student.sudo().tutorship_group_id
        grade_round = self.sudo().round
        return (group.id, grade_round) not in self.env["ems.minute"]._ems_unstarted_boards(group.ids, [grade_round])

    @api.depends("group_id", "subject_id", "round")
    def _compute_display_name(self):
        labels = dict(self._fields["round"]._description_selection(self.env))
        for session in self:
            session.display_name = f"{session.group_id.name or ''} {session.subject_id.display_name or ''} ({labels.get(session.round, '')})"

    @api.constrains("claim_date_from", "claim_date_to")
    def _check_claim_dates(self):
        for session in self:
            if session.claim_date_from and session.claim_date_to and session.claim_date_from > session.claim_date_to:
                raise ValidationError(_("The claims period cannot end before it starts."))

    @api.onchange("group_id", "subject_id", "round")
    def _onchange_fill_students(self):
        for session in self:
            session.fill_students()

    def _default_teacher_id(self):
        return self.env["hr.employee"].search([("user_id", "=", self.env.uid), ("employee_type", "=", "teacher")]) or False

    @api.model
    def _derive_teacher(self, group, subject):
        # The canonical teacher for a (group, subject) is the active ems.teaching entry; if there is
        # none, the group's tutor evaluates it; otherwise it is left empty to be assigned later.
        teaching = self.env["ems.teaching"].search([
            ("group_id", "=", group.id),
            ("subject_id", "=", subject.id),
            ("active", "=", True),
        ], limit=1)
        # Always return an hr.employee recordset (possibly empty) so callers can use `.id` safely.
        return teaching.teacher_id or group.tutor_id

    @api.model
    def _ems_create_group_sessions(self, group, subjects, round_number, allow_provisional):
        """The sessions of one group's evaluation: one per subject, with its students. In the second
        sitting a subject nobody sits (every student passed it) gets none. Shared by the creation
        wizard and the migration of the evaluations opened before reinforcement groups had theirs
        (issue #989)."""
        created = self.browse()
        for subject in sorted(subjects, key=lambda subject: subject.id):
            session = self.create({
                "group_id": group.id,
                "subject_id": subject.id,
                "round": round_number,
                "teacher_id": self._derive_teacher(group, subject).id,
                "allow_provisional": allow_provisional,
            })
            session.fill_students()
            if round_number == SECOND_SITTING and not session.grade_subject_line_ids:
                session.unlink()
                continue
            created += session
        return created

    def fill_students(self):
        for session in self:
            students = self.env["ems.enrollment"].search([
                ("group_id", "=", session.group_id.id),
                ("subject_id", "=", session.subject_id.id)
            ]).mapped("student_id")
            session.grade_outcome_line_ids = [(5, 0, 0)]
            session.grade_subject_line_ids = [(5, 0, 0)]
            session._ems_add_students_lines(students)
            # A claim deferred in an earlier evaluation waits for this one (issue #1041).
            self.env["ems.grade_claim"]._ems_reactivate_deferred(session)

    def _ems_add_students_lines(self, students):
        """Add the grade lines (subject + per-outcome) of 'students' to this session, carrying
        over passed-outcome scores from earlier rounds. Idempotent (a student who already has
        lines here is skipped) and leaves every other student's lines untouched, so it is safe
        to call incrementally (e.g. when a new ems.enrollment is created for this group+subject)
        without wiping grades other students already have. Every line is written in one go:
        one student at a time made each write recompute the whole session (issue #878)."""
        self.ensure_one()
        students = students - self.grade_subject_line_ids.student_id
        if self.round == SECOND_SITTING:
            students -= self._ems_students_passed_before(students)
        if not students:
            return

        outcomes = self._ems_outcomes_to_grade()

        carried = self._ems_carried_grades(students)[self.id]
        if self.allow_provisional and not self.grade_outcome_line_ids:
            # A new evaluation starts with the columns that were still provisional ticked (issue #931).
            # sudo and past write(): whoever creates the sessions does not grade them.
            super(EmsGradeSubject, self.sudo()).write({"provisional_outcome_ids": [
                Command.link(outcome_id) for outcome_id in {
                    outcome_id for (_student, outcome_id), (_score, provisional, _pdac, _marked) in carried.items() if provisional}]})
        placements = self._ems_carried_placements(students)[self.id]

        outcome_cmds = self._ems_outcome_line_cmds([(student, outcome) for student in students for outcome in outcomes], carried)
        subject_cmds = []
        convalidation = self.env["ems.convalidation.line"]
        requested = convalidation._ems_requested_pairs(students, self.subject_id)
        for student in students:
            placement = placements.get(student.id)
            mirror = convalidation._ems_convalidation_line(student, self.subject_id)._ems_grade_mirror()
            subject_cmds.append((0, 0, {
                "student_id": student.id,
                "external_score": placement or 0,
                "external_is_scored": placement is not None,
                "convalidation_requested": not mirror["is_convalidated"] and (student.id, self.subject_id.id) in requested,
                **mirror,
            }))
        # The carried per-student orientative marks go in with the lines (issue #1041).
        self.with_context(**{STUDENT_MARK_FLAG: SERVER_FLAG}).write(
            {"grade_subject_line_ids": subject_cmds, "grade_outcome_line_ids": outcome_cmds})

    def _ems_outcomes_to_grade(self):
        """The outcomes this session is graded on: the planning's; if there is no planning yet, the subject's."""
        self.ensure_one()
        return self.planning_id.planning_outcome_ids.mapped("outcome_id") or self.subject_id.outcome_ids

    def _ems_outcome_line_cmds(self, pairs, carried):
        """Create commands for the outcome lines of (student, outcome) 'pairs', each starting from the
        grade carried over from an earlier round."""
        cmds = []
        for student, outcome in pairs:
            vals = {"student_id": student.id, "outcome_id": outcome.id, "is_auto_generated": True}
            if (student.id, outcome.id) in carried:
                vals["score"], _provisional, vals["is_pdac"], vals["is_provisional_student"] = carried[(student.id, outcome.id)]
                vals["is_scored"] = True
            cmds.append((0, 0, vals))
        return cmds

    @api.model
    def _ems_sync_subject_outcome_lines(self, subjects):
        """_ems_sync_outcome_lines() over every unfrozen session of `subjects`."""
        self.sudo().search([
            ("subject_id", "in", subjects.ids), ("state", "not in", FROZEN_WEIGHT_STATES),
        ])._ems_sync_outcome_lines()

    def _ems_sync_outcome_lines(self):
        """Add to these sessions, unless published or finalised, the outcome lines they lack (issue
        #997): a session built before its subject had outcomes or a planning has none, and creating
        them later reaches nothing else. Only adds: no grade is touched or removed, so it is safe to
        call whenever the outcomes or a planning change. sudo and past write()'s guards: whoever
        maintains the curriculum does not grade the session."""
        for session in self.sudo().filtered(lambda session: session.state not in FROZEN_WEIGHT_STATES):
            students = session.grade_subject_line_ids.student_id
            outcomes = session._ems_outcomes_to_grade()
            if not (students and outcomes):
                continue
            existing = {(line.student_id.id, line.outcome_id.id) for line in session.grade_outcome_line_ids}
            missing = [(student, outcome) for student in students for outcome in outcomes
                       if (student.id, outcome.id) not in existing]
            if missing:
                carried = session._ems_carried_grades(students)[session.id]
                session.with_context(**{STUDENT_MARK_FLAG: SERVER_FLAG}).write(
                    {"grade_outcome_line_ids": session._ems_outcome_line_cmds(missing, carried)})

    def _ems_carried_grades(self, students):
        """{session id: {(student id, outcome id): (score, provisional, PDAC)}}, what a new grade line of
        each of these sessions starts from: every evaluated outcome from an earlier round of the same
        group and subject, with the grade of the most recent one. Definitive passed outcomes stay
        locked (see grade_outcome_line.is_locked); the others are editable and keep their previous
        score, and their provisional mark, as a starting point. One search for every session."""
        OutcomeLine = self.env["ems.grade_outcome_line"]
        earlier = OutcomeLine.search([
            ("student_id", "in", students.ids),
            ("grade_subject_id.group_id", "in", self.group_id.ids),
            ("grade_subject_id.subject_id", "in", self.subject_id.ids),
            ("grade_subject_id.round", "<", max(self.mapped("round"), default="1")),
            ("is_scored", "=", True),
        ])
        by_pair = defaultdict(list)
        for line in earlier:
            session = line.grade_subject_id
            by_pair[(session.group_id.id, session.subject_id.id)].append(line.id)
        result = {}
        for session in self:
            lines = OutcomeLine.browse(by_pair.get((session.group_id.id, session.subject_id.id), [])).with_prefetch(
                earlier._prefetch_ids).filtered(lambda line: line.grade_subject_id.round < session.round)
            # The column's mark (what ticks the next column) apart from the student's own (issue #1041).
            carried = {(student_id, outcome_id): (line.score, line.is_provisional and line.outcome_id in line.grade_subject_id.provisional_outcome_ids,
                                                  line.is_pdac, line.is_provisional_student)
                       for (student_id, __, outcome_id), line in lines._ems_latest_grades().items()}
            if session.round == SECOND_SITTING:
                # A failed outcome is graded again from scratch: one the student does not sit stays
                # unscored, and the board counts only what was sat (developer, issue #881).
                carried = {key: grade for key, grade in carried.items() if grade[0] >= 5}
            result[session.id] = carried
        return result

    def _ems_carried_placements(self, students):
        """{session id: {student id: work placement grade}} informed in an earlier round of the same
        group and subject, the latest one: what a new round starts from (issue #927). One search
        for every session."""
        earlier = self.env["ems.grade_subject_line"].sudo().search([
            ("student_id", "in", students.ids),
            ("grade_subject_id.group_id", "in", self.group_id.ids),
            ("grade_subject_id.subject_id", "in", self.subject_id.ids),
            ("grade_subject_id.round", "<", max(self.mapped("round"), default="1")),
            ("external_is_scored", "=", True),
        ]).sorted(lambda line: line.grade_subject_id.round)
        by_pair = defaultdict(list)
        for line in earlier:
            session = line.grade_subject_id
            by_pair[(session.group_id.id, session.subject_id.id)].append(line)
        return {
            session.id: {line.student_id.id: line.external_score
                         for line in by_pair.get((session.group_id.id, session.subject_id.id), ())
                         if line.grade_subject_id.round < session.round}
            for session in self
        }

    def _ems_is_unused(self):
        """Whether nothing has been done yet in the evaluation these sessions are. Such an
        evaluation may be deleted, which is how a wrongly created one is reverted."""
        return bool(self) and not self._ems_uses()

    def _ems_uses(self):
        """[(group, what has been done, subject or an empty recordset)] in these sessions' evaluation:
        a state past open, a claim, or a grade or comment other than what was carried over. The
        analysis and the board minute add their own."""
        sessions = self.sudo()
        no_subject = self.env["ems.subject"]
        labels = dict(self._fields["state"]._description_selection(self.env))
        moved = sessions.filtered(lambda session: session.state != "open")
        uses = [(session.group_id, _("it is in the %(state)s state", state=labels[session.state]), no_subject)
                for session in moved]
        claimed = self.env["ems.grade_claim"].sudo().search([("grade_subject_id", "in", sessions.ids)]).grade_subject_id
        uses += [(session.group_id, _("grade claims"), session.subject_id) for session in claimed]
        # A group already past open is used anyway: its grades are not read.
        untouched = sessions.filtered(lambda session: session.group_id not in moved.group_id)
        carried = untouched._ems_carried_grades(untouched.grade_outcome_line_ids.student_id)
        placements = untouched._ems_carried_placements(untouched.grade_subject_line_ids.student_id)
        for session in untouched:
            if session._ems_has_new_grades(carried[session.id], placements[session.id]):
                uses.append((session.group_id, _("grades or comments"), session.subject_id))
        return uses

    def _ems_has_new_grades(self, carried, placements):
        """Whether this session has a grade or comment other than the carried ones."""
        self.ensure_one()
        if self.provisional_outcome_ids or any(
                line.is_overridden or (line.notes or "").strip() for line in self.grade_subject_line_ids):
            return True
        return self._ems_has_new_scores(carried, placements)

    def _ems_has_new_scores(self, carried, placements):
        """Whether a grade (an outcome's or the work placement's) was entered or changed in this round."""
        self.ensure_one()
        if any(line.external_is_scored and line.external_score != placements.get(line.student_id.id)
               for line in self.grade_subject_line_ids):
            return True
        for line in self.grade_outcome_line_ids:
            start = carried.get((line.student_id.id, line.outcome_id.id))
            if ((line.score, line.is_pdac) if line.is_scored else None) != (start and (start[0], start[2])):
                return True
        return False

    def _ems_with_board_grades(self):
        """Those of these subjects with the grades the board asks for. How many depends on the round:
        in the 1st and 2nd one entered or changed is enough (a student may be missing for good
        reasons); in the 3rd every outcome of every student neither convalidated nor waiting for it; in the second sitting
        none, since nobody may sit."""
        subjects = self
        by_round = subjects.grouped("round")
        ready = by_round.get(SECOND_SITTING, self.browse())
        OutcomeLine, SubjectLine = self.env["ems.grade_outcome_line"], self.env["ems.grade_subject_line"]
        # The 1st round carries nothing over: any grade is new. One grouped query for each kind.
        first = by_round.get("1", self.browse())
        for model, scored in ((OutcomeLine, "is_scored"), (SubjectLine, "external_is_scored")):
            for [subject] in model._read_group([("grade_subject_id", "in", first.ids), (scored, "=", True)], ["grade_subject_id"]):
                ready |= subject
        second = by_round.get("2", self.browse())
        if second:
            carried = second._ems_carried_grades(second.grade_outcome_line_ids.student_id)
            placements = second._ems_carried_placements(second.grade_subject_line_ids.student_id)
            ready |= second.filtered(lambda subject: subject._ems_has_new_scores(carried[subject.id], placements[subject.id]))
        third = by_round.get("3", self.browse())
        if third:
            not_evaluated = {(line.grade_subject_id.id, line.student_id.id) for line in SubjectLine.search(
                [("grade_subject_id", "in", third.ids), *NOT_EVALUATED_DOMAIN])}
            missing = {line.grade_subject_id.id for line in OutcomeLine.search(
                [("grade_subject_id", "in", third.ids), ("is_scored", "=", False)])
                if (line.grade_subject_id.id, line.student_id.id) not in not_evaluated}
            ready |= third.filtered(lambda subject: subject.id not in missing)
        return ready

    def _ems_students_passed_before(self, students):
        """Those of `students` who definitively passed this session's subject before its round (a
        convalidated subject counts as passed), by the academic record's rule: they do not sit the
        second sitting of it. One whose latest grade of any outcome is provisional does sit it
        (issue #917). Four searches for every student."""
        self.ensure_one()
        domain = [("student_id", "in", students.ids), ("grade_subject_id.subject_id", "=", self.subject_id.id),
                  ("grade_subject_id.round", "<", self.round)]
        OutcomeLine = self.env["ems.grade_outcome_line"]
        # Outcomes alone: a failed work placement has nothing to sit in the second sitting.
        passed = OutcomeLine._ems_subjects_passed_in(domain, placement=False)
        latest = OutcomeLine.sudo().search(domain)._ems_latest_grades()
        provisional = {key[0] for key, line in latest.items() if line.is_provisional}
        convalidated = self.env["ems.grade_subject_line"].sudo().search(domain + [("is_convalidated", "=", True)])
        provisional -= set(convalidated.student_id.ids)
        return students.filtered(lambda student: passed.get((student.id, self.subject_id.id))
                                 and student.id not in provisional)

    @api.model
    def _ems_has_scored_grades(self, student_id, group_id, subject_id):
        """Whether 'student_id' already has any grade informed (a scored outcome, or an external
        grade) in a grade session for 'group_id'+'subject_id', in any round or state. Used to
        block deleting the underlying ems.enrollment once evaluation has actually started."""
        domain = [
            ("student_id", "=", student_id),
            ("grade_subject_id.group_id", "=", group_id),
            ("grade_subject_id.subject_id", "=", subject_id),
        ]
        # sudo() (issue #435): this is a safety guard, so it must see every grade line, not only
        # the ones its caller happens to be allowed to read - a teacher only sees their own
        # sessions (rule_grade_subject_teacher_own, security/rules/grading.xml), which would let
        # a secretary-who-also-teaches delete an enrollment already carrying another teacher's
        # grades. Same reasoning as ems.enrollment._ems_attended_lines().
        if self.env["ems.grade_outcome_line"].sudo().search_count(domain + [("is_scored", "=", True)]):
            return True
        return bool(self.env["ems.grade_subject_line"].sudo().search_count(domain + [("external_is_scored", "=", True)]))

    def reload_students(self):
        self.fill_students()

    def action_download_grade_template(self):
        """The session's grades and comments as an .xlsx to fill in (issue #961)."""
        self.ensure_one()
        return self.env["ems.grade_spreadsheet_wizard"].action_download_template(self)

    def action_upload_grades(self):
        """Read back a filled-in template (issue #961)."""
        self.ensure_one()
        return self.env["ems.grade_spreadsheet_wizard"].action_open_upload(self)

    @api.model
    def apply_grade_changes(self, outcome_vals, subject_vals, provisional_outcomes=None, loaded=None):
        # Batch-write the buffered edits from the grade views in a single request. Each line carries its
        # own values: the lines receiving the same ones are written in one go (one write per line took
        # seconds for a whole session's grid, with the rules checked line by line). Outcome lines are
        # written before subject lines so the subject grades recompute from the new outcome scores. The
        # lines' write() overrides still enforce the locking and state rules. Computed fields recompute
        # once at flush.
        # With `loaded` (the values the screen had when it was read), nothing is written if somebody
        # else changed one of them meanwhile: the conflicts are returned for the user to decide
        # (issue #917).
        # The session's "Provisional" outcome ticks first, so the grades written next follow them.
        if loaded:
            conflicts = self._ems_grade_conflicts(outcome_vals, subject_vals, provisional_outcomes or {}, loaded)
            if conflicts:
                return {"conflicts": conflicts}
        for grade_subject_id, outcome_ids in (provisional_outcomes or {}).items():
            self.browse(int(grade_subject_id)).write({"provisional_outcome_ids": [Command.set(outcome_ids)]})
        for model, line_vals in (("ems.grade_outcome_line", outcome_vals), ("ems.grade_subject_line", subject_vals)):
            ids_by_vals = defaultdict(list)
            for line_id, vals in line_vals.items():
                ids_by_vals[tuple(sorted(vals.items()))].append(int(line_id))
            for vals, line_ids in ids_by_vals.items():
                self.env[model].browse(line_ids).write(dict(vals))
        return True

    @api.model
    def _ems_cell_text(self, cell, data):
        """A cell's value as the grids show it, which is also what two values are compared by: a
        computed internal grade (not overridden) is nobody's typing."""
        if cell == "notes":
            return data["notes"] or ""
        if cell == "internal":
            return str(data["internal_score"]) if data["is_overridden"] else "-"
        if cell == "external":
            return str(data["external_score"]) if data["external_is_scored"] else "-"
        if data.get("is_pdac"):
            return "PDAC"
        return str(data["score"]) if data["is_scored"] else "-"

    @api.model
    def _ems_grade_conflicts(self, outcome_vals, subject_vals, provisional_outcomes, loaded):
        """The cells about to be written whose value is no longer the loaded one nor the new one."""
        labels = {"external": _("External"), "internal": _("Internal"), "notes": _("Comments")}
        conflicts = []

        def compare(student, column, before, now, mine):
            if now not in (before, mine):
                conflicts.append({"student": student, "column": column, "theirs": now, "yours": mine})

        for model, line_vals, key, cells in (("ems.grade_outcome_line", outcome_vals, "outcomes", OUTCOME_CELLS),
                                             ("ems.grade_subject_line", subject_vals, "subjects", SUBJECT_CELLS)):
            lines = self.env[model].browse([int(line_id) for line_id in line_vals])
            for line in lines:
                vals = line_vals.get(str(line.id)) or line_vals.get(line.id)
                before = (loaded.get(key) or {}).get(str(line.id))
                if before is None:
                    continue
                for cell, names in cells.items():
                    changed = {name: vals[name] for name in names if name in vals}
                    if not changed:
                        continue
                    old = {name: before.get(name, False) for name in names}
                    current = {name: line[name] for name in names}
                    column = line.outcome_id.acronym if cell == "outcome" else labels[cell]
                    # sudo: only the subject's name, of a session the student's tutor may not read
                    # (a module taken with another group, issue #1021); write() checks who writes.
                    subject = line.grade_subject_id.sudo().subject_id
                    compare(line.student_id.name, f"{subject.acronym} {column}",
                            self._ems_cell_text(cell, old), self._ems_cell_text(cell, current),
                            self._ems_cell_text(cell, {**old, **changed}))
        for grade_subject_id, outcome_ids in provisional_outcomes.items():
            before = (loaded.get("provisional") or {}).get(str(grade_subject_id))
            if before is None:
                continue
            session = self.browse(int(grade_subject_id))
            texts = [", ".join(self.env["ems.outcome"].browse(ids).sorted("code").mapped("acronym")) or "-"
                     for ids in (before, session.provisional_outcome_ids.ids, outcome_ids)]
            compare(session.subject_id.name, _("Orientative outcomes"), *texts)
        return conflicts

    @api.model_create_multi
    def create(self, vals_list):
        try:
            return super().create(vals_list)
        except IntegrityError as e:
            raise e if "grade_subject_is_duped" not in str(e) else ValidationError(_('A grade session already exists for this group, subject and round. Please edit the existing one.'))

    @api.model
    def _ems_user_manages_sessions(self):
        return self.env.user.has_group("ems.group_academic_admin") or self.env.user.has_group("ems.group_head_of_studies")

    def _ems_check_whole_group(self, new_state):
        """The state of an evaluation moves for the whole group at once (issue #916): no session
        may leave another one of its group and round behind in the state they share. One session
        created after the others moved on is alone in its state, so it can catch up. One search."""
        moving = {(session.group_id.id, session.round, session.state) for session in self if session.state != new_state}
        if not moving:
            return
        others = self.search([("group_id", "in", self.group_id.ids), ("round", "in", self.mapped("round"))]) - self
        left = others.filtered(lambda session: (session.group_id.id, session.round, session.state) in moving)
        if left:
            raise UserError(_("The state of an evaluation changes for the whole group at once: %(groups)s would keep other subjects behind. Use \"Modify evaluation\".",
                              groups=", ".join(sorted(set(left.mapped("group_id.name"))))))

    def _ems_check_whole_evaluation(self):
        """The claims period and the provisional grades belong to a group's evaluation, never to one
        of its subjects. One search."""
        evaluations = {(session.group_id.id, session.round) for session in self}
        others = self.search([("group_id", "in", self.group_id.ids), ("round", "in", self.mapped("round"))]) - self
        left = others.filtered(lambda session: (session.group_id.id, session.round) in evaluations)
        if left:
            raise UserError(_("The claims period and the orientative grades are the same for the whole evaluation of a group: %(groups)s would keep other subjects different. Use \"Modify evaluation\".",
                              groups=", ".join(sorted(set(left.mapped("group_id.name"))))))

    def _ems_check_state_change(self, new_state):
        """A session moves one step at a time, forwards or backwards (issue #878): open, board,
        ready to publish, published, final. Publishing needs the claims period, which is when students may claim, and
        not an ended one (going back from final does not: it would force the claims open again)."""
        order = STATE_ORDER
        labels = dict(self._fields["state"]._description_selection(self.env))
        now = fields.Datetime.now()
        for session in self:
            if session.state == new_state:
                continue
            if abs(order.index(new_state) - order.index(session.state)) != 1:
                raise UserError(_("%(session)s is %(state)s: it can only move to the previous or the next state, not to %(new)s.",
                                  session=session.display_name, state=labels[session.state], new=labels[new_state]))
            if new_state == "published" and not (session.claim_date_from and session.claim_date_to):
                raise UserError(_("%(session)s has no claims period: set it before publishing the grades.",
                                  session=session.display_name))
            if new_state == "published" and order.index(session.state) < order.index(new_state) and session.claim_date_to < now:
                raise UserError(_("The claims period of %(session)s has already ended: it must end later than now to publish the grades.",
                                  session=session.display_name))
        if new_state == "final":
            # Grade claims are answered while the grades are published (issue #879).
            # Also those deferred from an earlier evaluation that wait for this one (issue #1041).
            pending = self.env["ems.grade_claim"].sudo().search_count([
                ("state", "in", self.env["ems.grade_claim"]._ems_pending_states()),
                "|", ("grade_subject_id", "in", self.ids), ("target_session_id", "in", self.ids)])
            if pending:
                raise UserError(_("%(count)s grade claim(s) of these sessions are still unanswered: answer them before finalising.",
                                  count=pending))
            requests = self.env["ems.grade_change_request"].sudo().search_count([
                ("state", "=", "pending"), ("grade_subject_id", "in", self.ids)])
            if requests:
                raise UserError(_("%(count)s grade change request(s) of these sessions are still unanswered: answer them before finalising.",
                                  count=requests))

    def _ems_empty_grades_summary(self):
        """One line per session with no outcome grade at all, for the warning shown before
        publishing: a whole subject forgotten. Not one with only some outcomes graded, which is
        the usual state of a term (developer, issue #878). Publishing is not blocked. A
        convalidated subject's outcomes are never graded (nor one's whose convalidation is requested),
        so a session with nobody else has nothing to grade. Two queries for every session together."""
        not_evaluated = {
            (line.grade_subject_id.id, line.student_id.id)
            for line in self.env["ems.grade_subject_line"].sudo().search([
                ("grade_subject_id", "in", self.ids), *NOT_EVALUATED_DOMAIN])
        }
        gradable, graded = set(), set()
        for session, student, is_scored, _count in self.env["ems.grade_outcome_line"].sudo()._read_group([
            ("grade_subject_id", "in", self.ids),
        ], groupby=["grade_subject_id", "student_id", "is_scored"], aggregates=["__count"]):
            if (session.id, student.id) not in not_evaluated:
                gradable.add(session.id)
                if is_scored:
                    graded.add(session.id)
        return [
            _("%(session)s: no outcome has been graded", session=session.display_name)
            for session in self if session.id in gradable and session.id not in graded
        ]

    def write(self, vals):
        # sudo: the board's tutor finishes the session, which moves the evaluation (issue #949).
        if MANAGED_FIELDS & set(vals) and not (self.env.su or self._ems_user_manages_sessions()):
            raise UserError(_("Only the Head of Studies or an administrator can change the evaluation state, claims period or orientative grades."))
        if SESSION_FIXED_FIELDS & set(vals) and not (self.env.su or self.env.user.has_group("ems.group_academic_admin")):
            raise UserError(_("Only an administrator can change the group, subject, evaluation or teacher of an evaluation session."))
        # The superuser (data migrations, tests building fixtures) may set any state directly.
        if "state" in vals and not self.env.su:
            self._ems_check_whole_group(vals["state"])
            self._ems_check_state_change(vals["state"])
        if EVALUATION_FIELDS & set(vals) and not self.env.su:
            self._ems_check_whole_evaluation()
        if "provisional_outcome_ids" in vals:
            # A grading tick, not a management one: whoever may grade the session sets it.
            self._ems_check_can_edit()
        if not self.env.user.has_group("ems.group_academic_admin"):
            # Archiving / unarchiving (active) is a write; only administrators may archive or restore sessions.
            if "active" in vals:
                raise UserError(_("Only administrators can archive or delete evaluation sessions."))
        result = super().write(vals)
        if "provisional_outcome_ids" in vals and any(s.provisional_outcome_ids and not s.allow_provisional for s in self):
            raise UserError(_("This evaluation session does not allow orientative grades."))
        if "allow_provisional" in vals and not vals["allow_provisional"]:
            self._ems_make_grades_definitive()
        elif "provisional_outcome_ids" in vals:
            self.sudo().grade_outcome_line_ids._ems_apply_column_mark()
        if "state" in vals and vals["state"] not in FROZEN_WEIGHT_STATES:
            self._ems_refresh_weights()  # the planning may have changed while it was published
        return result

    def _ems_make_grades_definitive(self):
        """Provisional grades are no longer allowed: those given become definitive. They stay editable
        in this evaluation and, once passed, lock in the next one like any other. sudo and past this
        model's and the line's write(): whoever manages the evaluation does not grade it."""
        sessions = self.sudo()
        super(EmsGradeSubject, sessions).write({"provisional_outcome_ids": [(5, 0, 0)]})
        sessions.grade_outcome_line_ids._ems_apply_column_mark()
