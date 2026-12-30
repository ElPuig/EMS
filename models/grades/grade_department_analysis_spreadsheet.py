# -*- coding: utf-8 -*-

"""Issue #924: the department analyses as a spreadsheet, laid out as the departments' own yearly report
so its blocks can be pasted there."""

import io
from itertools import groupby

import xlsxwriter

from odoo import models, _

from ..employees.staff_walkout_control_sheet import _sheet_name
from .grade_analysis import ANALYSIS_FIELDS
from .grade_department_analysis import TEXT_FIELDS

EXCEL_CELL_LIMIT = 32767
TEXT_COLUMNS = len(ANALYSIS_FIELDS) + len(TEXT_FIELDS)
FIRST_TEXT_COLUMN = 4  # After the code, the name and the two percentages.


class EmsGradeDepartmentAnalysis(models.Model):
    _inherit = "ems.grade_department_analysis"

    def action_download_spreadsheet(self):
        return {
            "type": "ir.actions.act_url",
            "url": f"/ems/department_analysis/spreadsheet?analysis_ids={','.join(map(str, self.ids))}",
            "target": "download",
        }

    def _ems_whole_course(self):
        """Every evaluation of the course the user can read, of these analyses' studies and
        departments: the report holds a whole course side by side."""
        keys = {(analysis.course_id, analysis.study_id, analysis.department_id) for analysis in self}
        return self.search([
            ("course_id", "in", self.course_id.ids), ("study_id", "in", self.study_id.ids), ("department_id", "in", self.department_id.ids),
        ]).filtered(lambda analysis: (analysis.course_id, analysis.study_id, analysis.department_id) in keys)

    def _ems_spreadsheet(self):
        """The .xlsx: two sheets per study, department and course. A list export was ruled out: it
        gives one row per record, and the report wants one per subject."""
        self.check_access("read")
        analyses = self._ems_whole_course()
        figures = analyses._ems_figures()
        stream = io.BytesIO()
        workbook = xlsxwriter.Workbook(stream, {"in_memory": True})
        formats = {
            "head": workbook.add_format({"bold": True, "text_wrap": True, "valign": "vcenter", "align": "center", "border": 1, "bg_color": "#F1EDEE"}),
            "group": workbook.add_format({"bold": True, "bg_color": "#FDEEDC"}),
            "text": workbook.add_format({"text_wrap": True, "valign": "top", "border": 1}),
            "number": workbook.add_format({"valign": "top", "border": 1}),
            "rate": workbook.add_format({"num_format": "0%", "valign": "top", "border": 1}),
        }
        names = set()

        def add_sheet(*parts):
            name = _sheet_name(*parts)
            number = 2
            while name.casefold() in names:
                name = f"{_sheet_name(*parts)[:27]} ({number})"
                number += 1
            names.add(name.casefold())
            return workbook.add_worksheet(name)

        by_report = lambda analysis: (-analysis.course_id.start, analysis.study_id.acronym or "", analysis.study_id.id, analysis.department_id.id)
        for _key, report in groupby(analyses.sorted(by_report), key=by_report):
            rounds = self.browse().union(*report).sorted("round")
            acronym = rounds.study_id.acronym or ""
            rounds._ems_write_texts(add_sheet(_("Analysis"), acronym), figures, formats)
            rounds._ems_write_counts(add_sheet(_("Data"), acronym), figures, formats)
        workbook.close()
        return stream.getvalue()

    def _ems_figures_by_group(self, figures):
        """{group: {subject code: {round: row}}} of one report, in the screen's order."""
        groups = {}
        rows = [(row, analysis.round) for analysis in self for row in figures[analysis.id]]
        for row, grade_round in sorted(rows, key=lambda item: (item[0]["group"], self._ems_subject_order(item[0]["code"]))):
            groups.setdefault(row["group"], {}).setdefault(row["code"], {})[grade_round] = dict(row, **self._ems_add_up([row]))
        return groups

    def _ems_write_texts(self, sheet, figures, formats):
        """One row per group and subject: the percentages and, per evaluation, the teachers' four
        texts and the department's two, these merged over the first group's rows."""
        round_labels = dict(self._fields["round"]._description_selection(self.env))
        session_fields = self.env["ems.grade_subject"]._fields
        text_labels = [session_fields[name]._description_string(self.env) for name in ANALYSIS_FIELDS] + [
            _("%s (department)", self._fields[name]._description_string(self.env)) for name in TEXT_FIELDS]
        for column, label in enumerate((_("Code"), _("Subject"), _("Previous course (%)"), _("Passed (%)"))):
            sheet.merge_range(0, column, 1, column, label, formats["head"])
        for index, analysis in enumerate(self):
            start = FIRST_TEXT_COLUMN + index * TEXT_COLUMNS
            sheet.merge_range(0, start, 0, start + TEXT_COLUMNS - 1, round_labels[analysis.round], formats["head"])
            sheet.write_row(1, start, text_labels, formats["head"])
        sheet.set_column(0, 0, 8)
        sheet.set_column(1, 1, 38)
        sheet.set_column(2, 3, 12)
        sheet.set_column(FIRST_TEXT_COLUMN, FIRST_TEXT_COLUMN + len(self) * TEXT_COLUMNS - 1, 40)
        sheet.freeze_panes(2, 2)
        line = 2
        for number, (group, subjects) in enumerate(self._ems_figures_by_group(figures).items()):
            sheet.write_string(line, 0, group, formats["group"])
            line += 1
            for index, analysis in enumerate(self if not number else ()):
                for offset, name in enumerate(TEXT_FIELDS, start=len(ANALYSIS_FIELDS)):
                    column = FIRST_TEXT_COLUMN + index * TEXT_COLUMNS + offset
                    if len(subjects) > 1:
                        sheet.merge_range(line, column, line + len(subjects) - 1, column, "", formats["text"])
                    # write_string: a text starting with "=" is never a formula.
                    sheet.write_string(line, column, (analysis[name] or "")[:EXCEL_CELL_LIMIT], formats["text"])
            for code, rows in subjects.items():
                last = rows[max(rows)]
                sheet.write_string(line, 0, code, formats["text"])
                sheet.write_string(line, 1, last["subject"].partition(": ")[2], formats["text"])
                for column, rate in ((2, last["previous"]), (3, last["rate"])):
                    if rate is not None:
                        sheet.write_number(line, column, rate / 100, formats["rate"])
                for index, analysis in enumerate(self):
                    texts = rows.get(analysis.round, {}).get("texts", {})
                    for offset, name in enumerate(ANALYSIS_FIELDS):
                        sheet.write_string(line, FIRST_TEXT_COLUMN + index * TEXT_COLUMNS + offset,
                                           (texts.get(name) or "")[:EXCEL_CELL_LIMIT], formats["text"])
                line += 1

    def _ems_write_counts(self, sheet, figures, formats):
        """One block per group with four columns per subject, one for each evaluation."""
        round_labels = self._fields["round"]._description_selection(self.env)
        labels = [_("Students failed"), _("Students passed"), _("Total"), _("Passed (%)")]
        sheet.set_column(0, 0, 22)
        for number, (group, subjects) in enumerate(self._ems_figures_by_group(figures).items()):
            top = number * 9
            sheet.merge_range(top, 0, top + 1, 0, group, formats["group"])
            for offset, label in enumerate(labels, start=4):
                sheet.write_string(top + offset, 0, label, formats["head"])
            for index, (code, rows) in enumerate(subjects.items()):
                start = 1 + index * len(round_labels)
                end = start + len(round_labels) - 1
                sheet.merge_range(top, start, top, end, code, formats["head"])
                sheet.merge_range(top + 1, start, top + 2, end, rows[max(rows)]["subject"].partition(": ")[2], formats["head"])
                for column, (grade_round, label) in enumerate(round_labels, start=start):
                    sheet.write_string(top + 3, column, label, formats["head"])
                    row = rows.get(grade_round)
                    if row:
                        evaluated = row["passed"] + row["failed"]
                        for offset, count in enumerate((row["failed"], row["passed"], evaluated), start=4):
                            sheet.write_number(top + offset, column, count, formats["number"])
                        if row["rate"] is not None:
                            sheet.write_number(top + 7, column, row["passed"] / evaluated, formats["rate"])
