# -*- coding: utf-8 -*-

"""Issue #1102: the grades a student who has left consults on the portal.

Leaving deletes the student's live grade lines, and the academic history keeps one result per subject,
with no trace of what had been published. So the evaluations of the course being closed are kept as the
portal showed them, one row per subject and round, each with its session: while it is not published, its
row stays hidden. See docs/en/developers/contacts/former_student_access.md."""

from collections import defaultdict

from odoo import _, fields, models

from .grade_portal import PORTAL_GRADE_STATES
from .grade_subject import STATE_ORDER

# What only makes sense in a live evaluation: nothing is claimed or graded any more.
LIVE_ONLY = {"claim_from": False, "claim_to": False, "published": False, "locked": False}


class EmsStudentYearRecordEvaluation(models.Model):
    _name = "ems.student.year_record.evaluation"
    _description = "Student academic year record: a subject as the portal showed it in one evaluation."
    _order = "subject_record_id, round"
    _sql_constraints = [
        ("unique_subject_round", "unique (subject_record_id, round)", "A subject has one record per evaluation!"),
    ]

    subject_record_id = fields.Many2one(string="Subject record", comodel_name="ems.student.year_record.subject",
                                        required=True, ondelete="cascade", index=True)
    round = fields.Char(string="Evaluation", required=True)
    session_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_subject", ondelete="set null",
                                 index="btree_not_null")
    # Only set when the session is deleted (the course transition does): until then, its state says it.
    is_published = fields.Boolean(string="Published", default=False)
    # The subject's entry of res.partner._ems_grade_rounds(), and "frozen": what the history said then.
    content = fields.Json(string="Grades", required=True)

    def _ems_is_visible(self):
        self.ensure_one()
        return self.is_published or self.session_id.state in PORTAL_GRADE_STATES


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    def unlink(self):
        """Former students keep seeing what was published, and never what was not."""
        self.env["ems.student.year_record.evaluation"].sudo().search([
            ("session_id", "in", self.filtered(lambda session: session.state in PORTAL_GRADE_STATES).ids),
        ]).is_published = True
        return super().unlink()


class EmsStudentYearRecord(models.Model):
    _inherit = "ems.student.year_record"

    def _ems_freeze_evaluations(self):
        """Keep the evaluations of the course this record has just closed, published or not. Before the
        student's grade lines are deleted."""
        self.ensure_one()
        student = self.student_id
        subject_records = {subject_record.subject_id.id: subject_record for subject_record in self.subject_record_ids}
        sessions = self.env["ems.grade_subject"]
        vals_list = []
        seen = set()
        for grade_round in student.with_context(lang=student.lang or self.env.lang)._ems_grade_rounds(STATE_ORDER):
            for entry in grade_round["subjects"]:
                subject_record = subject_records.get(entry["subject_id"])
                session = sessions.browse(entry["session_id"])
                if not subject_record or (entry["subject_id"], grade_round["round"]) in seen:
                    continue
                seen.add((entry["subject_id"], grade_round["round"]))
                # Not graded when they left: once published it would only say "Pending", for ever.
                graded = entry["status"] != "pending" or any(
                    outcome["score"] is not None for outcome in entry["outcomes"])
                if not graded and session.state not in PORTAL_GRADE_STATES:
                    continue
                vals_list.append({
                    "subject_record_id": subject_record.id,
                    "round": grade_round["round"],
                    "session_id": session.id,
                    "content": dict(entry, **LIVE_ONLY, frozen=subject_record._ems_portal_signature(),
                                    outcomes=[dict(outcome, locked=False) for outcome in entry["outcomes"]]),
                })
        self.env["ems.student.year_record.evaluation"].sudo().create(vals_list)

    def _ems_link_to_sessions(self, course):
        """For a student who left during `course`, still running, before the evaluations were kept: one
        row per graded subject, with what the history holds of it, under the session of its last graded
        round. Without one nothing says whether it was published, and it stays hidden."""
        vals_list = []
        for record in self.filtered(lambda record: record.course_id == course and not record.knows_publication
                                    and not record.is_provisional):
            sessions = {}
            for session in self.env["ems.grade_subject"].search([
                    ("subject_id", "in", record.subject_record_ids.subject_id.ids),
                    ("group_id.name", "in", record.subject_record_ids.mapped("group_name"))]):
                sessions[session.subject_id, session.group_id.name, session.round] = session
            for subject_record in record.subject_record_ids:
                rounds = [number for number in "1234"
                          if any(subject_record.outcome_record_ids.mapped(f"round{number}_is_scored"))]
                last_round = max(rounds, default="1")
                session = sessions.get((subject_record.subject_id, subject_record.group_name, last_round))
                if subject_record._ems_fully_convalidated():
                    continue
                if session:
                    vals_list.append({
                        "subject_record_id": subject_record.id, "round": last_round, "session_id": session.id,
                        "content": dict(subject_record._ems_portal_entry(),
                                        frozen=subject_record._ems_portal_signature()),
                    })
                else:
                    subject_record.grades_unpublished = True
            record.knows_publication = True
        self.env["ems.student.year_record.evaluation"].create(vals_list)

    def _ems_portal_rounds(self, labels):
        """The evaluations of this course a former student sees, newest first, as the entries
        ems.student_grades_round draws. A subject corrected after they left (a grade review, a
        convalidation, the work placement) shows, in its last evaluation, what the history says now.
        What has no evaluation of its own (older records, a convalidated module) goes in a last one."""
        self.ensure_one()
        rounds = defaultdict(list)
        for subject_record in self.subject_record_ids:
            evaluations = subject_record.evaluation_ids.sorted("round")
            for evaluation in evaluations.filtered(lambda evaluation: evaluation._ems_is_visible()):
                entry = evaluation.content
                if evaluation == evaluations[-1:] and entry["frozen"] != subject_record._ems_portal_signature():
                    entry = subject_record._ems_portal_entry()
                rounds[evaluation.round].append(entry)
            if not evaluations and not subject_record.grades_unpublished:
                rounds[""].append(subject_record._ems_portal_entry())
        return [{
            "round": key,
            "label": labels.get(key, _("Course grades")),
            "subjects": sorted(rounds[key], key=lambda entry: (entry["code"] or "", entry["name"] or "")),
            "outcome_columns": max(len(entry["outcomes"]) for entry in rounds[key]),
        } for key in sorted(rounds, reverse=True)]


class EmsStudentYearRecordSubjectEvaluations(models.Model):
    _inherit = "ems.student.year_record.subject"

    evaluation_ids = fields.One2many(string="Evaluations", comodel_name="ems.student.year_record.evaluation",
                                     inverse_name="subject_record_id", groups="ems.group_academic_admin")

    def _ems_portal_entry(self):
        """This subject as an entry of res.partner._ems_grade_rounds(), from what the history holds."""
        self.ensure_one()
        score, passed = None, self.final_grade >= 5
        if self._ems_fully_convalidated() or (self.is_convalidated and self.has_final and passed):
            status = "convalidated"
            score = self.final_grade if self.convalidated_without_em else self.convalidation_grade or None
        elif self.is_convalidated and not self.has_final:
            status = "placement_pending"
        elif self.is_not_sat:
            status = "not_sat"
        elif self.has_final:
            status, score = "pass" if passed else "fail", self.final_grade
        elif self.has_internal_grade:
            status, score = "provisional", self.internal_grade
        else:
            status = "pending"
        flags = dict.fromkeys(("provisional", "pdac", "not_sat", "carried", "previous", "locked"), False)
        return {
            "code": self.subject_id.code or "",
            "name": self.subject_id.name or self.subject_name,
            "score": score,
            "status": status,
            "asterisk": False,
            "notes": self.notes,
            "pdac_note": "",
            "outcomes": [] if self._ems_fully_convalidated() else [{
                "acronym": outcome.outcome_id.acronym or outcome.outcome_name,
                "name": outcome.outcome_id.name or outcome.outcome_name,
                "score": outcome.final_score if outcome.final_is_scored else None,
                **flags,
            } for outcome in self.outcome_record_ids],
            **LIVE_ONLY,
        }

    def _ems_portal_signature(self):
        """What a correction of the history changes: compared with the one frozen in the evaluation."""
        entry = self._ems_portal_entry()
        return [entry["status"], entry["score"], [outcome["score"] for outcome in entry["outcomes"]]]


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _ems_prepare_former_grades(self):
        """Before giving access to whoever left earlier: see _ems_link_to_sessions()."""
        self.sudo().year_record_ids._ems_link_to_sessions(self.env.company.sudo().current_course_id)

    def _ems_former_grade_courses(self):
        """Every course whose grades this former student consults, newest first: {'name', 'study', 'group',
        'rounds'}. Only what this centre graded and published: not the records of other centres, nor a
        course frozen before its publication was recorded while it runs.

        sudo: a portal user has no access to the history. The caller resolves the student with
        _ems_portal_former_students(), the only thing that says whether they may be consulted."""
        self.ensure_one()
        running = self.env.company.sudo().current_course_id
        labels = dict(self.env["ems.grade_subject"]._fields["round"]._description_selection(self.env))
        courses = []
        records = self.env["ems.student.year_record"].sudo().search([
            ("student_id", "=", self.id), ("is_external", "=", False), ("is_document_only", "=", False),
            ("is_provisional", "=", False),
        ]).filtered(lambda record: record.knows_publication or record.course_id != running)
        for record in records.sorted(lambda record: (record.course_id.start, record.id), reverse=True):
            rounds = record._ems_portal_rounds(labels)
            if rounds:
                courses.append({"name": record.course_id.name, "study": record.study_name,
                                "group": record.group_name, "rounds": rounds})
        return courses
