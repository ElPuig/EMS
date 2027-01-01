# -*- coding: utf-8 -*-

import re
from collections import defaultdict

from odoo import models

from .grade_subject import SECOND_SITTING

# Session states whose grades the student sees (issue #878): published (claims period) and final.
PORTAL_GRADE_STATES = ("published", "final")


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _ems_grades_portal_url(self):
        return self._ems_portal_url("/my/calificaciones")

    def _ems_portal_current_round(self):
        """The student's current evaluation on the portal (issue #879): the latest round with a
        published or final session. The only one that can be claimed; the earlier ones are history.
        One search (a student has a few dozen lines). sudo: scoped to this student."""
        self.ensure_one()
        lines = self.env["ems.grade_subject_line"].sudo().search(
            [("student_id", "=", self.id), ("evaluation_state", "in", PORTAL_GRADE_STATES)])
        return max(lines.grade_subject_id.mapped("round"), default=False)

    def _ems_portal_grade_claims(self):
        """The student's grade claims (issue #879), for the portal and the grades' PDF, which show
        them under their evaluation. sudo: scoped to this student."""
        self.ensure_one()
        return self.env["ems.grade_claim"].sudo().search([("student_id", "=", self.id)])

    def _ems_portal_grade_rounds(self):
        """The student's grades shown on the portal and in the non-official PDF (issue #878): the
        rounds of _ems_grade_rounds() already published, each with the tutor's comment for the
        family, from its evaluation board minute (issue #880)."""
        self.ensure_one()
        rounds = self._ems_grade_rounds(PORTAL_GRADE_STATES)
        if rounds:
            comments = self._ems_portal_board_comments()
            for grade_round in rounds:
                grade_round["tutor_comment"] = comments.get(grade_round["round"])
        return rounds

    def _ems_grade_rounds(self, states):
        """The student's grades in the sessions in any of `states`, as the portal shows them: one
        entry per round, newest first, each with its subjects
        (final grade, or the internal one as provisional while some outcome is pending) and their
        outcomes' scores.

        sudo: a portal user has no access to the grade models; the caller resolves the student
        (get_portal_student()), so it only ever reads that student's lines. Two searches in all."""
        self.ensure_one()
        datetime_utils = self.env["ems.datetime_utils"]
        subject_lines = self.env["ems.grade_subject_line"].sudo().search([
            ("student_id", "=", self.id),
            ("evaluation_state", "in", states),
        ])
        if not subject_lines:
            return []
        outcome_lines = self.env["ems.grade_outcome_line"].sudo().search([
            ("student_id", "=", self.id),
            ("grade_subject_id", "in", subject_lines.grade_subject_id.ids),
        ])
        unchanged = set(outcome_lines._ems_unchanged_from_earlier_round().ids)
        # Issue #921: in a finalised evaluation, a definitive pass will not change any more.
        locked = set(outcome_lines.filtered(
            lambda line: line.grade_subject_id.state == "final" and line.is_scored and line.score >= 5
            and not line.is_provisional).ids)
        outcomes_by_session = defaultdict(list)
        lines_by_session = defaultdict(outcome_lines.browse)
        # Natural order (RA2 before RA10): the table puts each subject's outcomes in columns.
        for line in outcome_lines.sorted(lambda line: [int(part) if part.isdigit() else part
                                                       for part in re.split(r"(\d+)", line.outcome_id.acronym or "")]):
            lines_by_session[line.grade_subject_id.id] |= line
            outcomes_by_session[line.grade_subject_id.id].append({
                "acronym": line.outcome_id.acronym,
                "name": line.outcome_id.name,
                "score": line.score if line.is_scored else None,
                "provisional": line.is_provisional,
                "pdac": line.is_pdac,
                "not_sat": not line.is_scored and line.grade_subject_id.round == SECOND_SITTING,
                # Passed in an earlier round of the same subject: carried over, not re-evaluated.
                "carried": line.is_locked,
                # Failed in an earlier round and not evaluated again: the same grade (issue #879).
                "previous": not line.is_locked and line.id in unchanged,
                "locked": line.id in locked,
            })

        labels = dict(self.env["ems.grade_subject"]._fields["round"]._description_selection(self.env))
        rounds = defaultdict(list)
        for line in subject_lines.sorted(lambda line: (line.subject_id.code or "", line.id)):
            session = line.grade_subject_id
            outcomes = [] if line.is_convalidated or line.convalidation_requested else outcomes_by_session[session.id]
            if line.convalidated_without_em:
                # Issue #1079: the grades of the resolution, not the ones given in the evaluation.
                outcomes = [dict.fromkeys(("provisional", "pdac", "not_sat", "carried", "previous", "locked"), False)
                            | {"acronym": outcome.acronym, "name": outcome.name,
                               "score": line.convalidated_outcomes[str(outcome.id)]}
                            for outcome in lines_by_session[session.id].outcome_id
                            if str(outcome.id) in line.convalidated_outcomes]
            # A final grade only exists once every outcome is evaluated; until then the grids show
            # the internal grade as provisional, and so does the portal.
            score = line.final_score
            if line.is_convalidated and not line.convalidated_without_em:
                status = "convalidated"
            elif line.is_convalidated and not line.has_final:
                status, score = "placement_pending", None
            elif line.is_convalidated and line.final_score >= 5:
                status = "convalidated"
            elif line.convalidation_requested:
                status, score = "convalidation_requested", None
            elif line.has_final:
                status = "pass" if line.final_score >= 5 else "fail"
            elif line.is_not_sat:
                status, score = "not_sat", None
            elif line.internal_is_scored:
                status, score = "provisional", line.internal_score
            else:
                status, score = "pending", None
            rounds[session.round].append({
                "session_id": session.id,
                "subject_id": line.subject_id.id,
                "code": line.subject_id.code,
                "name": line.subject_id.name,
                "score": score,
                "status": status,
                # A convalidated or definitively passed module of a finalised evaluation.
                "locked": session.state == "final" and (
                    status == "convalidated" or (status == "pass" and not line.internal_is_provisional)),
                # The same asterisk as the grids' final grade (issue #929).
                "asterisk": line.internal_is_provisional and not line.convalidation_requested,
                "notes": line.notes,
                "pdac_note": "" if line.is_convalidated or line.convalidation_requested else lines_by_session[session.id]._ems_pdac_note(),
                "outcomes": outcomes,
                "claim_from": datetime_utils.format_local_datetime(session.claim_date_from),
                "claim_to": datetime_utils.format_local_datetime(session.claim_date_to),
                "published": session.state == "published",
            })
        return [{
            "round": round_key,
            "label": labels.get(round_key, round_key),
            "subjects": rounds[round_key],
            # One column per outcome, as many as the subject with the most (as the tutors' view).
            "outcome_columns": max(len(subject["outcomes"]) for subject in rounds[round_key]),
        } for round_key in sorted(rounds, reverse=True)]


class EmsGradeSubject(models.Model):
    _inherit = "ems.grade_subject"

    def _ems_announce_publication(self):
        """Email every student of these sessions that their grades are in the portal (issue #878):
        one email per student and round, whatever the number of their subjects, to the student and
        whoever is kept informed about them (_ems_informed_recipients: the family while a minor).
        No grades in it, only the link and the claims period. Queued, not sent on the spot."""
        template = self.env.ref("ems.email_template_grades_published").sudo()
        datetime_utils = self.env["ems.datetime_utils"]
        labels_by_lang = {}
        lines = self.sudo().grade_subject_line_ids.filtered("student_id")
        sessions_by_student_round = defaultdict(lambda: self.browse())
        for line in lines:
            sessions_by_student_round[(line.student_id, line.grade_subject_id.round)] |= line.grade_subject_id
        for (student, round_key), sessions in sessions_by_student_round.items():
            claim_from = min(sessions.filtered("claim_date_from").mapped("claim_date_from"), default=None)
            claim_to = max(sessions.filtered("claim_date_to").mapped("claim_date_to"), default=None)
            for recipient in student._ems_informed_recipients().filtered("email"):
                lang = recipient.lang or student.lang or self.env.lang
                if lang not in labels_by_lang:
                    labels_by_lang[lang] = dict(self.with_context(lang=lang)._fields["round"]._description_selection(
                        self.with_context(lang=lang).env))
                template.with_context(
                    lang=lang,
                    ems_round_label=labels_by_lang[lang].get(round_key, round_key),
                    ems_claim_from=datetime_utils.format_local_datetime(claim_from),
                    ems_claim_to=datetime_utils.format_local_datetime(claim_to),
                ).send_mail(student.id, force_send=False, email_values={"email_to": recipient.email})
