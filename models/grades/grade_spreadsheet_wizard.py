# -*- coding: utf-8 -*-

import base64
import io
import math
import re

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .grade_analysis import ANALYSIS_FIELDS
from .grade_subject import SECOND_SITTING

# Written in the file's properties, read back on upload: a file of another session is refused.
SESSION_TAG = "ems.grade_subject:"
PDAC_TEXT = "P"
PDAC_INPUTS = {"p", "pdac"}
STUDENT_KEYS = ("idalu", "lastname", "firstname", "email")


def _natural_key(text):
    """RA2 before RA10, as the grid orders its columns (compareAcronyms in grade_input.js)."""
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", text or "")]


def _round_half_up(number):
    """6.49 is a 6 and 6.5 a 7, as the grid rounds what is typed (Math.round in grade_input.js);
    Python's round() would give 6 for 6.5."""
    return math.floor(number + 0.5)


class EmsGradeSpreadsheetWizard(models.TransientModel):
    """Issue #961: a session's grades, comments and evaluation analysis as a spreadsheet. "Download
    template" builds an .xlsx sheet with one row per student, one column per learning outcome (plus the
    work placement when it weighs, and the comments) and, under the students, the four texts of the
    evaluation analysis, filled with what EMS holds; "Upload grades" reads it back, shows what
    would change and, once confirmed, writes the grades in one ems.grade_subject.apply_grade_changes()
    call and the analysis in one write(), under the same rules as the screen.

    The file is kept in the transient record (attachment=False) and downloaded through Odoo's own
    /web/content, as the walkout control sheet does: no controller of its own."""
    _name = "ems.grade_spreadsheet_wizard"
    _description = "Grade session spreadsheet (download and upload grades and comments)"

    grade_subject_id = fields.Many2one(string="Grade session", comodel_name="ems.grade_subject", required=True, ondelete="cascade")
    state = fields.Selection(string="Step", selection=[("upload", "Upload"), ("confirm", "Confirm")], default="upload", required=True)
    file = fields.Binary(string="File", attachment=False)
    file_name = fields.Char(string="File name")
    summary = fields.Text(string="Summary", readonly=True)
    issues_html = fields.Html(string="Issues", readonly=True)
    has_changes = fields.Boolean(string="Has changes", readonly=True)

    # --- Actions ---------------------------------------------------------------------------------

    @api.model
    def action_download_template(self, session):
        session._ems_check_can_edit()
        wizard = self.create({"grade_subject_id": session.id})
        wizard.write({"file": base64.b64encode(wizard._ems_build_template()), "file_name": wizard._ems_file_name()})
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/?model={self._name}&id={wizard.id}&field=file&filename_field=file_name&download=true",
            "target": "download",
        }

    @api.model
    def action_open_upload(self, session):
        session._ems_check_can_edit()
        return self.create({"grade_subject_id": session.id})._ems_reopen(_("Upload grades"))

    def action_check(self):
        """Read the file and show what it would change, without writing anything."""
        self.ensure_one()
        changes = self._ems_read_changes()
        counts = changes["counts"]
        has_changes = self._ems_has_changes(changes)
        if has_changes:
            summary = _("Every grade, comment and analysis text that is not empty in the file will replace the current one. "
                        "%(grades)s grade(s), %(comments)s comment(s) and %(sections)s section(s) of the evaluation "
                        "analysis will change.", **counts)
        else:
            summary = _("The file changes nothing: every grade, comment and analysis text in it is already in EMS.")
        if counts["locked"]:
            summary += " " + _("%(locked)s cell(s) will be ignored because the learning outcome was already "
                               "passed in an earlier evaluation.", locked=counts["locked"])
        if counts["requested"]:
            summary += " " + _("The grades of %(requested)s student(s) will be ignored because the convalidation of the "
                               "subject is requested and still to be resolved.", requested=counts["requested"])
        if counts["others"]:
            summary += " " + _("%(others)s row(s) are ignored because neither their IDALU nor their email matches a "
                               "student of this evaluation session.",
                               others=counts["others"])
        self.write({
            "state": "confirm",
            "summary": summary,
            "issues_html": self.env["ems.base"].build_html_list(changes["issues"]),
            "has_changes": has_changes,
        })
        return self._ems_reopen(_("Confirm the import"))

    def action_import(self):
        """Write what the file changes, read again: the grid may have been saved since the check."""
        self.ensure_one()
        changes = self._ems_read_changes()
        self.env["ems.grade_subject"].apply_grade_changes(changes["outcome_vals"], changes["subject_vals"])
        if changes["analysis_vals"]:
            self.grade_subject_id.write(changes["analysis_vals"])
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("Imported: %(grades)s grade(s), %(comments)s comment(s) and %(sections)s section(s) "
                             "of the evaluation analysis.", **changes["counts"]),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _ems_reopen(self, title):
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _ems_has_changes(self, changes):
        return bool(changes["outcome_vals"] or changes["subject_vals"] or changes["analysis_vals"])

    # --- Layout shared by both directions --------------------------------------------------------

    def _ems_columns(self):
        """[(key, header)] of the grades sheet, in order. key: "idalu", "lastname", "firstname",
        "email", an ems.outcome id, "external" or "notes". The outcomes are the session's, ordered as
        the grid."""
        session = self.grade_subject_id
        outcomes = session.grade_outcome_line_ids.outcome_id.sorted(lambda outcome: _natural_key(outcome.acronym or outcome.code))
        columns = [("idalu", "IDALU"), ("lastname", _("Last name")), ("firstname", _("First name")), ("email", _("Email"))]
        columns += [(outcome.id, outcome.acronym or outcome.code) for outcome in outcomes]
        if self._ems_has_external():
            columns.append(("external", _("External")))
        columns.append(("notes", _("Comments")))
        return columns

    def _ems_sections(self):
        """[(analysis field, its label)], the rows of the analysis block under the students."""
        session = self.grade_subject_id
        return [(name, session._fields[name]._description_string(self.env)) for name in ANALYSIS_FIELDS]

    def _ems_analysis_title(self):
        return _("Evaluation analysis (mandatory)")

    def _ems_has_external(self):
        # The work placement only counts when the planning gives it a weight.
        return any(line.external_ponderation for line in self.grade_subject_id.grade_subject_line_ids)

    def _ems_file_name(self):
        session = self.grade_subject_id
        labels = dict(session._fields["round"]._description_selection(self.env))
        name = f"{session.group_id.name} {session.subject_id.acronym or session.subject_id.name} {labels[session.round]}"
        return re.sub(r'[\\/:*?"<>|]', "-", name) + ".xlsx"

    def _ems_known_labels(self, method):
        """{label in any installed language, casefolded: key}, for `method` (_ems_columns or
        _ems_sections): a file may come from a colleague with another language."""
        known = {}
        for lang, _name in self.env["res.lang"].get_installed():
            for key, title in getattr(self.with_context(lang=lang), method)():
                known.setdefault(str(title).strip().casefold(), key)
        return known

    # --- Download --------------------------------------------------------------------------------

    def _ems_build_template(self):
        """The .xlsx. Grades sheet: a row per student ordered by last name, filled with the current
        grades and comments; the cells of an outcome passed in an earlier evaluation, or of a
        student whose convalidation is requested, are grey (and ignored on upload); a grade cell takes a number from 0 to 10, or P outside the second sitting.
        Under them, the evaluation analysis (see _ems_write_analysis)."""
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        session = self.grade_subject_id
        workbook.set_properties({"title": session.display_name, "comments": f"{SESSION_TAG}{session.id}"})
        formats = {
            "header": workbook.add_format({"bold": True, "bg_color": "#F1EDEE", "border": 1, "valign": "top"}),
            "label": workbook.add_format({"bold": True, "bg_color": "#F1EDEE", "border": 1, "valign": "top", "text_wrap": True}),
            "grade": workbook.add_format({"align": "center"}),
            "locked": workbook.add_format({"align": "center", "bg_color": "#D9D9D9", "font_color": "#595959"}),
            "text": workbook.add_format({"text_wrap": True, "valign": "top"}),
            "locked_text": workbook.add_format({"text_wrap": True, "valign": "top", "bg_color": "#D9D9D9", "font_color": "#595959"}),
        }
        self._ems_build_grades_sheet(workbook, formats)
        workbook.close()
        return output.getvalue()

    def _ems_build_grades_sheet(self, workbook, formats):
        session = self.grade_subject_id
        columns = self._ems_columns()
        outcome_lines = {(line.student_id.id, line.outcome_id.id): line for line in session.grade_outcome_line_ids}
        subject_lines = session.grade_subject_line_ids.sorted(
            lambda line: ((line.student_id.lastname or "").casefold(), (line.student_id.firstname or "").casefold()))
        # Not protected: a teacher may sort it, or add rows and columns of their own (a list with the
        # students who repeat a module, for instance); only this session's students are read back.
        sheet = workbook.add_worksheet(_("Grades"))
        key_note = self._ems_student_key_note()
        for col, (key, title) in enumerate(columns):
            sheet.write(0, col, title, formats["header"])
            if key in ("idalu", "email"):
                sheet.write_comment(0, col, key_note, {"x_scale": 2.5, "y_scale": 1.5})
            sheet.set_column(col, col, {"idalu": 12, "lastname": 24, "firstname": 16, "email": 30, "notes": 60}.get(key, 8))
        for row, line in enumerate(subject_lines, start=1):
            student = line.student_id
            requested = _("VR") if line.convalidation_requested else None
            for col, (key, _title) in enumerate(columns):
                if key in STUDENT_KEYS:
                    value = {"idalu": student.student_id, "lastname": student.lastname, "firstname": student.firstname,
                             "email": student.email}[key]
                    sheet.write_string(row, col, value or "")
                elif key == "notes":
                    sheet.write_string(row, col, line.notes or "", formats["text"])
                elif requested:
                    self._ems_write_grade(sheet, row, col, requested, formats["locked"])
                elif key == "external":
                    self._ems_write_grade(sheet, row, col, line.external_is_scored and line.external_score, formats["grade"])
                else:
                    outcome_line = outcome_lines.get((student.id, key))
                    if not outcome_line:
                        sheet.write_blank(row, col, None, formats["locked"])
                        continue
                    value = outcome_line.is_scored and (PDAC_TEXT if outcome_line.is_pdac else outcome_line.score)
                    self._ems_write_grade(sheet, row, col, value, formats["locked" if outcome_line.is_locked else "grade"])
        if subject_lines:
            allow_pdac = session.round != SECOND_SITTING
            for col, (key, _title) in enumerate(columns):
                if isinstance(key, int) or key == "external":
                    self._ems_validate_grades(sheet, col, len(subject_lines), allow_pdac and key != "external")
        self._ems_write_analysis(sheet, len(subject_lines) + 2, len(columns) - 1, formats)
        # Only the header row: a frozen column would split the analysis texts merged across the columns.
        sheet.freeze_panes(1, 0)

    @api.model
    def _ems_student_key_note(self):
        """What identifies a row's student, shown as a note on the IDALU and Email headers."""
        return _("This column identifies the student: by IDALU or, when it is empty or matches no one of this "
                 "evaluation session, by email. The other columns of the student are for reference only, and rows "
                 "of students who are not in this evaluation session are ignored.")

    def _ems_write_analysis(self, sheet, first_row, last_col, formats):
        """The evaluation analysis under the students, after a blank row: a title, then one row per
        section with its label in the first column and its text across the others. Read back by the
        label, wherever the row ends up (the sheet may be sorted). Grey when the user may not write it."""
        session = self.grade_subject_id
        text = formats["text" if session.can_edit_analysis else "locked_text"]
        sheet.write_string(first_row, 0, self._ems_analysis_title(), formats["header"])
        for row, (name, label) in enumerate(self._ems_sections(), start=first_row + 1):
            sheet.write_string(row, 0, label, formats["label"])
            sheet.merge_range(row, 1, row, max(last_col, 1), session[name] or "", text)
            sheet.set_row(row, 75)

    @api.model
    def _ems_write_grade(self, sheet, row, col, value, cell_format):
        if value is False or value is None:
            sheet.write_blank(row, col, None, cell_format)
        elif isinstance(value, str):
            sheet.write_string(row, col, value, cell_format)
        else:
            sheet.write_number(row, col, value, cell_format)

    @api.model
    def _ems_validate_grades(self, sheet, col, last_row, allow_pdac):
        cell = f"{xl_col_to_name(col)}2"
        number = f"AND(ISNUMBER({cell}),{cell}>=0,{cell}<=10)"
        formula = f'=OR({number},UPPER({cell})="P",UPPER({cell})="PDAC")' if allow_pdac else f"={number}"
        sheet.data_validation(1, col, last_row, col, {
            "validate": "custom",
            "value": formula,
            "ignore_blank": True,
            "error_title": _("Not a grade"),
            "error_message": (_("Type a number from 0 to 10 (decimals are rounded), or P for the loss of the right to continuous assessment.")
                              if allow_pdac else _("Type a number from 0 to 10 (decimals are rounded).")),
        })

    # --- Upload ----------------------------------------------------------------------------------

    def _ems_read_changes(self):
        """What the uploaded file changes: "outcome_vals" and "subject_vals" ({line id: vals}) for
        apply_grade_changes(), "analysis_vals" for the session's write(), "counts" (grades, comments,
        sections, locked, requested) and "issues", one text per row, column or section left out. An empty cell
        changes nothing; a value equal to the current one is no change either, so uploading the
        template as downloaded writes nothing."""
        self.ensure_one()
        session = self.grade_subject_id
        session._ems_check_can_edit()
        if not self.file:
            raise UserError(_("Choose the file to upload."))
        rows = self._ems_read_rows()
        if not rows:
            raise UserError(_("The file has no rows: it must be the template downloaded from this evaluation session."))
        result = {"outcome_vals": {}, "subject_vals": {}, "analysis_vals": {}, "issues": [],
                  "counts": {"grades": 0, "comments": 0, "sections": 0, "locked": 0, "requested": 0, "others": 0}}
        columns = self._ems_match_columns(rows[0], result["issues"])
        if not any(isinstance(key, int) or key in ("external", "notes") for key in columns.values()):
            raise UserError(_("The file has no column of this evaluation session's grades: it must be the template downloaded from it."))
        if "idalu" not in columns.values() and "email" not in columns.values():
            raise UserError(_("The file has no IDALU nor Email column, which tell the students apart."))
        sections = self._ems_known_labels("_ems_sections")
        titles = {self.with_context(lang=lang)._ems_analysis_title().strip().casefold()
                  for lang, _name in self.env["res.lang"].get_installed()}
        student_rows, analysis_rows = [], []
        for number, cells in enumerate(rows[1:], start=2):
            texts = [str(cell).strip().casefold() if cell is not None else "" for cell in cells]
            at = next((index for index, text in enumerate(texts) if text in sections or text in titles), None)
            if at is None:
                student_rows.append((number, cells))
            elif texts[at] in sections:
                analysis_rows.append((sections[texts[at]], cells[at + 1:]))
        self._ems_read_grades(student_rows, columns, result)
        self._ems_read_analysis(analysis_rows, result)
        return result

    def _ems_read_grades(self, rows, columns, result):
        session = self.grade_subject_id
        issues = result["issues"]
        subject_lines = {line.student_id.id: line for line in session.grade_subject_line_ids}
        outcome_lines = {(line.student_id.id, line.outcome_id.id): line for line in session.grade_outcome_line_ids}
        students = session.grade_subject_line_ids.student_id
        by_idalu = {student.student_id.strip().casefold(): student for student in students if student.student_id}
        by_email = {student.email.strip().casefold(): student for student in students if student.email}
        allow_pdac = session.round != SECOND_SITTING
        can_override = session.can_override
        labels = dict(self._ems_columns())
        seen = set()
        for number, cells in rows:
            values = {key: cells[col] if col < len(cells) else None for col, key in columns.items()}
            if all(self._ems_is_empty(value) for value in values.values()):
                continue
            student = self._ems_row_student(values, by_idalu, by_email, number, result)
            if not student:
                continue
            if student.id in seen:
                issues.append(_("Row %(row)s: %(student)s is already in an earlier row; this one is ignored.",
                                row=number, student=student.name))
                continue
            seen.add(student.id)
            if subject_lines[student.id].convalidation_requested:
                # Issue #1091: only the comment is read, whatever is in the grade cells.
                result["counts"]["requested"] += 1
                values = {"notes": values.get("notes")}
            for key, value in values.items():
                if self._ems_is_empty(value) or key in STUDENT_KEYS:
                    continue
                if key == "notes":
                    self._ems_comment_change(subject_lines[student.id], value, result)
                    continue
                grade = self._ems_parse_grade(value, allow_pdac and key != "external")
                reason = grade if isinstance(grade, str) else None
                if not reason and key == "external":
                    self._ems_external_change(subject_lines[student.id], grade, result)
                elif not reason and (student.id, key) in outcome_lines:
                    reason = self._ems_outcome_change(outcome_lines[(student.id, key)], grade, can_override, result)
                if reason:
                    issues.append(_("Row %(row)s, %(column)s: %(reason)s", row=number, column=labels[key], reason=reason))

    def _ems_read_analysis(self, analysis_rows, result):
        """[(analysis field, the cells after its label)]: the text is the first one not empty."""
        session = self.grade_subject_id
        labels = dict(self._ems_sections())
        for name, cells in analysis_rows:
            text = next((self._ems_text(cell) for cell in cells if not self._ems_is_empty(cell)), "")
            if not text or name in result["analysis_vals"] or text == (session[name] or "").strip():
                continue
            if not session.can_edit_analysis:
                result["issues"].append(_("%(section)s: the evaluation analysis cannot be written by you in this state "
                                          "of the evaluation.", section=labels[name]))
                continue
            result["analysis_vals"][name] = text
            result["counts"]["sections"] += 1

    def _ems_read_rows(self):
        """The first sheet's rows as lists of values. A file of another session is refused."""
        try:
            import openpyxl
            workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(self.file)), read_only=True, data_only=True)
        except Exception as error:
            raise UserError(_("The file cannot be read as an .xlsx spreadsheet: %(error)s", error=error)) from error
        tag = (workbook.properties.description or "").strip()
        if tag.startswith(SESSION_TAG) and tag != f"{SESSION_TAG}{self.grade_subject_id.id}":
            raise UserError(_("This file was downloaded from another evaluation session (%(title)s): download the template of this one.",
                              title=workbook.properties.title or "?"))
        rows = [list(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]
        workbook.close()
        return rows

    def _ems_match_columns(self, header, issues):
        """{column index: key} by the header's text, so the columns may come in any order, in any
        installed language."""
        known = self._ems_known_labels("_ems_columns")
        columns, others = {}, []
        for col, title in enumerate(header):
            text = str(title).strip() if title is not None else ""
            if not text:
                continue
            key = known.get(text.casefold())
            if key is None:
                others.append(text)
            elif key in columns.values():
                issues.append(_("Column %(column)s is repeated: only the first one is read.", column=text))
            else:
                columns[col] = key
        if others:
            issues.append(_("Columns that are not part of this evaluation session are ignored: %(columns)s.",
                            columns=", ".join(others)))
        return columns

    @api.model
    def _ems_row_student(self, values, by_idalu, by_email, number, result):
        """The session's student of a row, by IDALU or, when it is empty or matches no one (a typo), by
        email. A student who is not in the session (the file may list more, e.g. those repeating a
        module) is only counted."""
        idalu = "" if self._ems_is_empty(values.get("idalu")) else self._ems_text(values["idalu"])
        email = str(values.get("email") or "").strip()
        if not idalu and not email:
            result["issues"].append(_("Row %(row)s has neither an IDALU nor an email: it is ignored.", row=number))
            return None
        student = (idalu and by_idalu.get(idalu.casefold())) or (email and by_email.get(email.casefold()))
        if not student:
            result["counts"]["others"] += 1
        return student

    @api.model
    def _ems_is_empty(self, value):
        return value is None or (isinstance(value, str) and not value.strip())

    @api.model
    def _ems_text(self, value):
        """A cell as text: a whole number read as a float (an IDALU, a comment "7") without ".0"."""
        return (str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)).strip()

    @api.model
    def _ems_parse_grade(self, value, allow_pdac):
        """{"score", "is_pdac"} for a cell, or the reason it is not a grade. A number from 0 to 10,
        rounded to the nearest whole one (comma or dot), or P."""
        text = str(value).strip().replace(",", ".") if isinstance(value, str) else value
        if isinstance(text, str) and text.casefold() in PDAC_INPUTS:
            if not allow_pdac:
                return _("P (loss of the right to continuous assessment) is not possible here.")
            return {"score": 1, "is_pdac": True}
        try:
            number = float(text)
        except (TypeError, ValueError):
            number = None
        if isinstance(value, bool) or number is None or not 0 <= number <= 10:
            return _("«%(value)s» is not a valid grade (a number from 0 to 10).", value=value)
        return {"score": _round_half_up(number), "is_pdac": False}

    @api.model
    def _ems_outcome_change(self, line, grade, can_override, result):
        """Add an outcome cell's change to `result`; the reason it cannot change, if any."""
        current = (line.is_scored, line.score if line.is_scored else 0, line.is_pdac)
        if current == (True, grade["score"], grade["is_pdac"]):
            return None
        if line.is_locked:
            result["counts"]["locked"] += 1
            return None
        if line.is_pdac_carried and not grade["is_pdac"] and not can_override:
            return _("a loss of the right to continuous assessment from an earlier evaluation can only be removed "
                     "by the Head of Studies until the evaluation is published.")
        result["outcome_vals"][line.id] = {"score": grade["score"], "is_scored": True, "is_pdac": grade["is_pdac"]}
        result["counts"]["grades"] += 1
        return None

    @api.model
    def _ems_external_change(self, line, grade, result):
        if line.external_is_scored and line.external_score == grade["score"]:
            return
        result["subject_vals"].setdefault(line.id, {}).update({"external_score": grade["score"], "external_is_scored": True})
        result["counts"]["grades"] += 1

    @api.model
    def _ems_comment_change(self, line, value, result):
        text = self._ems_text(value)
        if text == (line.notes or "").strip():
            return
        result["subject_vals"].setdefault(line.id, {})["notes"] = text
        result["counts"]["comments"] += 1
