# -*- coding: utf-8 -*-

from odoo import fields, models, _

from .minute_board import TUTOR_VIEW_FIELDS

# The parts of the board minute that are only said to have changed: its statistics and, for each of
# these relations, what its lines say.
STATISTICS_FIELDS = ("board_withdrawals", "board_absence_count", "board_unjustified_count")
LINE_BLOCKS = (
    ("board_difficulty_ids", ("tests", "diagnosis", "objectives", "priority")),
    ("section_value_ids", ("content",)),
    ("agreement_ids", ("name",)),
    ("pending_topic_ids", ("name",)),
)


class EmsMinute(models.Model):
    """What changes in an evaluation board's minute once its draft is out (issue #958): a snapshot
    taken when it is submitted, compared when the approved one is sent. Not Odoo's field tracking:
    the grades live in another model, per line, and only the net difference is of interest."""
    _inherit = "ems.minute"

    board_draft_snapshot = fields.Json(string="Board draft snapshot", copy=False, groups="base.group_system")

    def _ems_board_submit(self):
        super()._ems_board_submit()
        for minute in self.sudo():
            minute.board_draft_snapshot = minute._ems_board_snapshot()

    def _ems_board_snapshot(self):
        """{key: value} of what the draft says: the grades of its students in the round (in any
        group's sessions), what the board wrote on each of them, and its other blocks. Two searches."""
        self.ensure_one()
        minute = self.sudo()
        domain = [("student_id", "in", minute.board_student_ids.student_id.ids),
                  ("grade_subject_id.round", "=", minute.grade_round)]
        cell = self.env["ems.grade_subject"]._ems_cell_text
        snapshot = {}
        for line in self.env["ems.grade_outcome_line"].sudo().search(domain):
            snapshot[f"outcome:{line.id}"] = cell("score", {
                "score": line.score, "is_scored": line.is_scored, "is_pdac": line.is_pdac})
        for line in self.env["ems.grade_subject_line"].sudo().search(domain):
            snapshot[f"external:{line.id}"] = str(line.external_score) if line.external_is_scored else "-"
            snapshot[f"final:{line.id}"] = str(line.final_score) if line.has_final else "-"
            snapshot[f"notes:{line.id}"] = line.notes or ""
        for line in minute.board_student_ids:
            for name in TUTOR_VIEW_FIELDS:
                snapshot[f"{name}:{line.id}"] = line[name] or False
        for name, field_names in LINE_BLOCKS:
            snapshot[name] = str([[str(line[field] or "") for field in field_names] for line in minute[name].sorted("id")])
        snapshot["statistics"] = str([minute[name] or "" for name in STATISTICS_FIELDS])
        return snapshot

    def _ems_changes_since_draft(self):
        """One line of text per change since the draft, in the reader's language. The comments and the
        longer texts are only said to have changed."""
        self.ensure_one()
        before = self.sudo().board_draft_snapshot
        if not self.grade_round or not before:
            return super()._ems_changes_since_draft()
        now = self._ems_board_snapshot()
        changed = [key for key, value in now.items() if value != before.get(key, "-" if ":" in key else value)]
        blocks = {
            "board_difficulty_ids": _("Group difficulties"), "section_value_ids": _("Sections of the minute"),
            "agreement_ids": _("Agreements"), "pending_topic_ids": _("Pending topics"), "statistics": _("Statistics"),
        }
        labels = {"external": _("External"), "final": _("Final"), "notes": _("Comments")}
        Line = self.env["ems.minute.board.student"]
        decisions = Line._ems_decision_labels()
        yes_no = (_("No"), _("Yes"))
        changes = []
        for key in changed:
            kind, _separator, res_id = key.partition(":")
            if not res_id:
                changes.append(_("%s: modified", blocks[kind]))
                continue
            old, new = before.get(key, "-"), now[key]
            if kind in ("outcome", "external", "final", "notes"):
                model = "ems.grade_outcome_line" if kind == "outcome" else "ems.grade_subject_line"
                line = self.env[model].sudo().browse(int(res_id))
                column = line.outcome_id.acronym if kind == "outcome" else labels[kind]
                subject = f"{line.student_id.name} - {line.subject_id.display_name}, {column}"
            else:
                line = Line.sudo().browse(int(res_id))
                subject = f"{line.student_id.name} - {Line.fields_get([kind])[kind]['string']}"
                if kind in ("works", "dropout"):
                    old, new = (yes_no[bool(value)] for value in (old, new))
                elif kind == "decision":
                    old, new = (decisions.get(value, "-") for value in (old, new))
            if kind in ("notes", "comments", "family_comment"):
                changes.append(_("%s: modified", subject))
            else:
                changes.append(f"{subject}: {old or '-'} \u2192 {new or '-'}")
        return sorted(changes)
