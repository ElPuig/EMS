# -*- coding: utf-8 -*-

"""The analysis a department's chiefs write of each study's evaluation (issue #924): the pass rates of
their subjects next to what the subjects' teachers wrote, and their own two texts."""

from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .grade_analysis import ANALYSIS_FIELDS
from .grade_subject import grade_round_selection

DEPARTMENT_ANALYSIS_TASK = "ems.mail_activity_grade_department_analysis"
# The evaluation of a group is still to be decided: nothing to analyse yet.
UNDECIDED_STATES = ("open", "board")
TEXT_FIELDS = ("results_analysis", "improvement_proposals")
COUNTS = ("passed", "failed", "pending", "convalidated")


def pass_rate(passed, failed):
    """Whole percentage over the evaluated students, rounded as the grade grid's foot does; None
    with nobody evaluated."""
    return int(passed * 100 / (passed + failed) + 0.5) if passed + failed else None


class EmsGradeDepartmentAnalysis(models.Model):
    _name = "ems.grade_department_analysis"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Analysis of a study's evaluation results by a Department Chief and Seminar Chief."
    _order = "course_id desc, round desc, study_id, department_id"
    _mail_post_access = "read"

    _sql_constraints = [
        ("unique_analysis", "unique (course_id, study_id, round, department_id)",
         "The department already has an analysis of this evaluation of the study."),
    ]

    course_id = fields.Many2one(string="Course", comodel_name="ems.course", required=True, readonly=True, ondelete="restrict")
    study_id = fields.Many2one(string="Study", comodel_name="ems.study", required=True, readonly=True, index=True, ondelete="restrict")
    round = fields.Selection(string="Round", selection=grade_round_selection, required=True, readonly=True)
    department_id = fields.Many2one(string="Department", comodel_name="hr.department", required=True, readonly=True, ondelete="restrict")
    results_analysis = fields.Text(string="Data analysis")
    improvement_proposals = fields.Text(string="Improvement proposals")
    is_pending = fields.Boolean(string="Pending", compute="_compute_is_pending", store=True)
    # The figures once the course transition deletes the sessions they are counted from.
    figures_archive = fields.Json(string="Archived figures", readonly=True)
    passed_rate = fields.Integer(string="Passed (%)", compute="_compute_passed_rate", aggregator=None)
    results_html = fields.Html(string="Results", compute="_compute_results_html", sanitize=False)
    teacher_texts_html = fields.Html(string="Teachers' analyses", compute="_compute_results_html", sanitize=False)
    chief_user_ids = fields.Many2many(string="Department and Seminar Chiefs", comodel_name="res.users", compute="_compute_chief_user_ids",
                                      search="_search_chief_user_ids", compute_sudo=True)
    can_edit = fields.Boolean(string="Can edit", compute="_compute_can_edit")

    @api.depends("study_id", "round", "department_id", "course_id")
    def _compute_display_name(self):
        labels = dict(self._fields["round"]._description_selection(self.env))
        for analysis in self:
            analysis.display_name = (f"{analysis.study_id.acronym or ''} - {analysis.department_id.name or ''} "
                                     f"({labels.get(analysis.round, '')}, {analysis.course_id.name or ''})")

    @api.depends(*TEXT_FIELDS)
    def _compute_is_pending(self):
        for analysis in self:
            analysis.is_pending = not all((analysis[name] or "").strip() for name in TEXT_FIELDS)

    # --- who writes it ----------------------------------------------------------------------------

    @api.depends("department_id")
    def _compute_chief_user_ids(self):
        director = self.env.company.director_id.user_id
        for analysis in self:
            analysis.chief_user_ids = analysis.department_id._chief_users() | director

    def _search_chief_user_ids(self, operator, value):
        """The mirror of the compute, for the record rules."""
        users = self.env["res.users"].browse(self.env["hr.employee"]._ems_user_ids_operand(operator, value))
        if self.env.company.sudo().director_id.user_id & users:
            return [(1, "=", 1)]
        return [("department_id", "child_of", self.env["hr.department"]._headed_by(users).ids)]

    @api.depends_context("uid")
    @api.depends("course_id", "department_id")
    def _compute_can_edit(self):
        is_admin = self.env.user.has_group("ems.group_academic_admin")
        for analysis in self:
            analysis.can_edit = is_admin or (
                analysis.course_id == self.env.company.current_course_id and self.env.user in analysis.chief_user_ids)

    def write(self, vals):
        if not self.env.su:
            if {"course_id", "study_id", "round", "department_id", "figures_archive"} & set(vals):
                raise UserError(_("Only the two texts of the analysis can be changed."))
            if set(TEXT_FIELDS) & set(vals) and not all(analysis.can_edit for analysis in self):
                raise UserError(_("The analysis is written by the Department Chief, the Seminar Chief and whoever is above them, during its course."))
        result = super().write(vals)
        if set(TEXT_FIELDS) & set(vals):
            self._ems_sync_task()
        return result

    # --- the figures ------------------------------------------------------------------------------

    @api.model
    def _ems_study_sessions(self, studies, rounds=None):
        """{(study, round): grade sessions} of these studies' groups; a reinforcement group's belong
        to its main groups' studies."""
        domain = ["|", ("group_id.study_id", "in", studies.ids), ("group_id.parent_group_ids.study_id", "in", studies.ids)]
        if rounds:
            domain.append(("round", "in", list(rounds)))
        sessions = defaultdict(lambda: self.env["ems.grade_subject"].sudo())
        for session in self.env["ems.grade_subject"].sudo().search(domain):
            for study in (session.group_id.study_id or session.group_id.parent_group_ids.study_id) & studies:
                sessions[(study, session.round)] |= session
        return sessions

    @api.model
    def _ems_count_grades(self, sessions):
        """{session id: {passed, failed, pending, convalidated}} by the centre grade: the final one
        waits for the work placement. Every student is in exactly one of the four. Two queries."""
        Line = self.env["ems.grade_subject_line"].sudo()
        counts = defaultdict(lambda: dict.fromkeys(COUNTS, 0))
        for session, convalidated, not_sat, scored, count in Line._read_group(
                [("grade_subject_id", "in", sessions.ids)],
                ["grade_subject_id", "is_convalidated", "is_not_sat", "internal_is_scored"], ["__count"]):
            key = "convalidated" if convalidated else "failed" if scored and not not_sat else "pending"
            counts[session.id][key] += count
        for session, count in Line._read_group(
                [("grade_subject_id", "in", sessions.ids), ("is_convalidated", "=", False), ("is_not_sat", "=", False),
                 ("internal_is_scored", "=", True), ("internal_score", ">=", 5)], ["grade_subject_id"], ["__count"]):
            counts[session.id]["passed"] = count
            counts[session.id]["failed"] -= count
        return counts

    @api.model
    def _ems_previous_rates(self, course, studies):
        """{(study id, subject id, group name or None for all of them): pass rate} in the academic
        history of the course before `course`."""
        previous = self.env["ems.course"].sudo().search([("start", "<", course.start)], order="start desc", limit=1)
        graded = self.env["ems.student.year_record.subject"].sudo().search_fetch([
            ("record_id.course_id", "=", previous.id), ("record_id.study_id", "in", studies.ids),
            ("record_id.is_external", "=", False), ("is_convalidated", "=", False), ("is_recognized", "=", False),
            "|", "|", ("internal_grade", ">", 0), ("is_overridden", "=", True),
            ("outcome_record_ids.final_is_scored", "=", True),
        ], ["record_id", "subject_id", "group_name", "internal_grade"]) if previous else []
        counts = defaultdict(lambda: [0, 0])
        for line in graded:
            for group_name in (None, line.group_name or line.record_id.group_name):
                counts[(line.record_id.study_id.id, line.subject_id.id, group_name)][line.internal_grade < 5] += 1
        return {key: pass_rate(*count) for key, count in counts.items()}

    def _ems_figures(self, with_details=True):
        """{analysis id: one dict per subject and group}, from the live sessions or, for a study
        whose course is over, from the archive. JSON-ready. Without details, only the counts."""
        archived = self.filtered("figures_archive")
        figures = {analysis.id: analysis.figures_archive for analysis in archived}
        live = (self - archived).filtered(lambda analysis: analysis.course_id == self.env.company.current_course_id)
        by_study = self._ems_study_sessions(live.study_id, None if with_details else set(live.mapped("round")))
        counts = self._ems_count_grades(self.env["ems.grade_subject"].union(*by_study.values()))
        previous = self._ems_previous_rates(live.course_id, live.study_id) if with_details and live else {}
        for analysis in self - archived:
            study = analysis.study_id
            rates = {(session.subject_id, session.group_id, grade_round): pass_rate(counts[session.id]["passed"], counts[session.id]["failed"])
                     for (session_study, grade_round), sessions in by_study.items() if session_study == study and grade_round < analysis.round
                     for session in sessions} if with_details else {}
            sessions = by_study.get((study, analysis.round), self.env["ems.grade_subject"]) if analysis in live else []
            rows = figures[analysis.id] = []
            for session in sessions:
                if session.subject_id._ems_analysis_department(study) != analysis.department_id or session.id not in counts:
                    continue
                row = dict(counts[session.id])
                if with_details:
                    subject, group = session.subject_id, session.group_id
                    row.update({
                        "subject_id": subject.id, "subject": f"{subject.acronym}: {subject.name}", "code": subject.code,
                        "group": group.name, "teachers": session.teacher_names or "",
                        "rounds": {grade_round: rates[(subject, group, grade_round)] for grade_round in ("1", "2", "3")
                                   if (subject, group, grade_round) in rates},
                        "previous": previous.get((study.id, subject.id, group.name)),
                        "previous_subject": previous.get((study.id, subject.id, None)),
                        "texts": {name: session[name] for name in ANALYSIS_FIELDS if (session[name] or "").strip()},
                    })
                rows.append(row)
            if with_details:
                rows.sort(key=lambda row: (self._ems_subject_order(row["code"]), row["group"]))
        return figures

    @staticmethod
    def _ems_subject_order(code):
        """By code, the optional subjects (OPTn) after the study's own (0xxx) and before the common
        ones (1xxx), as the departments' report lists them."""
        return f"0{code}" if code.startswith("OPT") else code

    @staticmethod
    def _ems_add_up(rows):
        total = {key: sum(row[key] for row in rows) for key in COUNTS}
        return dict(total, total=sum(total.values()), rate=pass_rate(total["passed"], total["failed"]))

    def _compute_passed_rate(self):
        figures = self._ems_figures(with_details=False)
        for analysis in self:
            analysis.passed_rate = self._ems_add_up(figures.get(analysis.id, []))["rate"] or 0

    @api.depends_context("lang")
    def _compute_results_html(self):
        figures = self._ems_figures()
        qweb = self.env["ir.qweb"]
        round_labels = dict(self._fields["round"]._description_selection(self.env))
        text_labels = {name: self.env["ems.grade_subject"]._fields[name]._description_string(self.env) for name in ANALYSIS_FIELDS}
        for analysis in self:
            rows = [dict(row, **self._ems_add_up([row])) for row in figures.get(analysis.id, [])]
            subjects = []
            for row in rows:
                if not subjects or subjects[-1]["id"] != row["subject_id"]:
                    subjects.append({"id": row["subject_id"], "name": row["subject"], "previous": row["previous_subject"], "rows": []})
                subjects[-1]["rows"].append(row)
            values = {
                "subjects": [dict(subject, total=self._ems_add_up(subject["rows"])) for subject in subjects],
                "total": self._ems_add_up(rows),
                "rounds": [(key, round_labels[key]) for key in sorted({key for row in rows for key in row["rounds"]})],
                "text_labels": text_labels,
            }
            analysis.results_html = qweb._render("ems.grade_department_analysis_results", values)
            analysis.teacher_texts_html = qweb._render("ems.grade_department_analysis_texts", values)

    # --- when it is asked for ---------------------------------------------------------------------

    @api.model
    def _ems_sync(self, sessions):
        """Once every group of a study is past its board, each department with subjects in it has an
        analysis to write; if one goes back, it is no longer asked for."""
        course = self.env.company.current_course_id
        studies = sessions.group_id.study_id | sessions.group_id.parent_group_ids.study_id
        if not course or not studies:
            return
        Analysis = self.sudo()
        rounds = set(sessions.mapped("round"))
        existing = Analysis.search([("course_id", "=", course.id), ("study_id", "in", studies.ids), ("round", "in", list(rounds))])
        for (study, grade_round), study_sessions in self._ems_study_sessions(studies, rounds).items():
            analyses = existing.filtered(lambda analysis: analysis.study_id == study and analysis.round == grade_round)
            if any(session.state in UNDECIDED_STATES for session in study_sessions):
                written = analyses.filtered(lambda analysis: any(analysis[name] for name in TEXT_FIELDS))
                (analyses - written).unlink()
                written.activity_ids.filtered(
                    lambda task: task.activity_type_id == self.env.ref(DEPARTMENT_ANALYSIS_TASK)).unlink()
                continue
            departments = self.env["hr.department"].union(*(
                session.subject_id._ems_analysis_department(study) for session in study_sessions if session.grade_subject_line_ids))
            analyses |= Analysis.create([{
                "course_id": course.id, "study_id": study.id, "round": grade_round, "department_id": department.id,
            } for department in departments - analyses.department_id])
            analyses._ems_sync_task()

    def _ems_sync_task(self):
        """A quiet task (daily summary) for the Department Chief and the Seminar Chief, done for both
        once the two texts are written."""
        task_type = self.env.ref(DEPARTMENT_ANALYSIS_TASK)
        today = self.env["ems.datetime_utils"].get_local_today()
        for analysis in self.sudo():
            chiefs = analysis.department_id.manager_id.user_id | analysis.department_id.seminar_chief_id.user_id
            analysis._ems_sync_user_tasks(task_type, chiefs, today, done=not analysis.is_pending)


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    def write(self, vals):
        result = super().write(vals)
        if "state" in vals:
            self.env["ems.grade_department_analysis"]._ems_sync(self.sudo())
        return result

    def _ems_archive_analysis(self, course):
        super()._ems_archive_analysis(course)
        analyses = self.env["ems.grade_department_analysis"].sudo().search([
            ("course_id", "=", course.id), ("figures_archive", "=", False),
            ("study_id", "in", (self.group_id.study_id | self.group_id.parent_group_ids.study_id).ids)])
        for analysis_id, figures in analyses._ems_figures().items():
            analyses.browse(analysis_id).figures_archive = figures
