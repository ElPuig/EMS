# Technical Reference: `ems.grade_spreadsheet_wizard` (grades and comments as a spreadsheet)

Issue #961. A grade session's grades, comments and evaluation analysis downloaded as an `.xlsx`, filled in with a
spreadsheet program and uploaded back: the whole session at once, comments included (the grid only
takes pasted grades). The session itself is described in [`grade_subject.md`](grade_subject.md).

## Overview

```mermaid
flowchart LR
    A["Session form<br/>Actions dropdown"] -->|Download template| B["action_download_grade_template()<br/>-> wizard._ems_build_template()"]
    B --> C[".xlsx via /web/content<br/>(transient record, attachment=False)"]
    C -->|filled in| D["Upload grades<br/>action_upload_grades()"]
    D --> E["action_check()<br/>_ems_read_changes(): counts + issues"]
    E -->|Import| F["action_import()<br/>_ems_read_changes() again<br/>-> apply_grade_changes()"]
    F --> G["dialog closes,<br/>form (and grid) reloaded"]
```

- **Entry points:** `action_download_grade_template` and `action_upload_grades` on `ems.grade_subject`, offered
  only with `can_edit` and both re-checking it server-side (`_ems_check_can_edit()`), in two places: the "Actions"
  dropdown of the evaluation screen's bar (`static/src/xml/backend/grade_evaluation.xml`, for the subject on
  screen) and the session form's own "Actions" (`views/planning_grading/grading/form.xml`) when the form is opened
  outside that screen, where its header is hidden. The screen's bar saves the grid's and the analysis' pending
  changes first and reloads the form when the dialog closes (`runSessionAction`).
- **Pending grid changes first:** `GradeSubjectFormController.beforeExecuteActionButton`
  (`static/src/js/backend/grade_subject_form.js`) runs the grid's leave check (`gradeMatrixLeaveGuard.check`)
  before any form action: the automatic save is flushed, and only a save that failed asks whether to discard.
- **One transient model** holds both directions: the download stores the file in `file` and returns an
  `ir.actions.act_url` to `/web/content/?model=ems.grade_spreadsheet_wizard&id=..&field=file` (the same pattern
  as the walkout control sheet: no controller, the file leaves with the record when Odoo vacuums it); the upload
  is the same model's form in a dialog, in two steps (`state`: `upload`, `confirm`).

## The file

| Column | Source | Upload |
|---|---|---|
| IDALU | `res.partner.student_id` | Identifies the student |
| Last name, First name | `lastname`, `firstname` | Ignored (for the reader) |
| Email | `res.partner.email` | Identifies the student when the row's IDALU is empty or matches no one of the session (a typo) |
| One per learning outcome (its acronym) | `ems.grade_outcome_line`: the score, `P` for a PDAC, empty if not graded | Grade |
| External (only when a subject line has `external_ponderation`) | `external_score` if `external_is_scored` | Grade, no `P` |
| Comments | `ems.grade_subject_line.notes` | Text |

- Rows ordered by last name; outcome columns in the grid's natural order (RA2 before RA10).
- The IDALU and Email headers carry an Excel note (`_ems_student_key_note`) saying how the student is found; the
  wizard's upload step says it too, and the confirmation counts the rows whose IDALU and email match no student.
- Headers are written in the downloading user's language; on upload they are matched against the labels in
  **every installed language**, so a file may come from a colleague with another one, and columns may be in any
  order (`_ems_match_columns`).
- The grades sheet is not protected: a teacher may sort it and add rows and columns of their own (a list with
  the students who repeat a module, for instance); only this session's students and columns are read back. Only
  the header row is frozen: a frozen column would split the analysis texts merged across the columns. An outcome
  passed in an earlier evaluation (`is_locked`) is grey, and ignored on upload. Grade cells carry a data
  validation (a number from 0 to 10, or `P`/`PDAC` outside the second sitting).
- Under the students, after a blank row, the evaluation analysis: a title row, then one row per section (the
  field's label in the first column, its text merged across the others). On upload a section is found by its
  label in any cell of a row (any installed language), wherever the row ended up, and its text is the first
  non-empty cell after it; the title row is skipped. The rows of the block never count as students. They are
  written by the rules of the analysis itself (`can_edit_analysis`, see
  [`grade_subject.md`](grade_subject.md)): while the evaluation is open, the subject's teachers, each with their
  grades; in the board only the tutor's chain; nobody but an administrator while ready to publish. When the user
  may not write them, the text cells are grey.
- The workbook's properties carry `ems.grade_subject:<id>` (description): a file downloaded from another session
  is refused on upload. A file without it (built by hand) is read normally.

## Upload rules (`_ems_read_changes`)

- An empty cell changes nothing. A value equal to the current one is no change either, so uploading the template
  untouched writes nothing ("The file changes nothing").
- Grades: a number from 0 to 10, comma or dot, rounded half up to a whole one as the grid does (`6,49` is 6,
  `6,5` is 7), or `P`/`PDAC` (case-insensitive). Out of range (`11`) or not a number is reported as an issue.
  Whether a grade is provisional is not typed, in the file or the grid: it is the outcome column's mark on the
  session (issue #931), so `6*` is not a grade.
- An outcome cell of a locked line that differs from its grade is counted ("N cells will be ignored") and left.
- A PDAC carried from an earlier evaluation (`is_pdac_carried`) is only replaced by whoever has `can_override`,
  as in the grid; otherwise the cell is reported.
- Rows of students who are not in the session are only counted in the summary ("N rows ... are ignored"), and the
  columns that are not the session's are named in one line: the file may hold more than the session.
- Reported, not imported: a repeated column, a row with neither IDALU nor email, a student repeated (the first
  row wins), an invalid value, `P` in the second sitting or the external column.
- Analysis: a non-empty text different from the current one replaces it; one the user may not write is reported.
- **Confirm step:** the summary counts the grades (outcomes and external), comments and analysis sections that will
  change, the locked cells ignored, and lists the issues. "Import" is only offered when something changes.
- **Import** reads the file again (the grid may have been saved meanwhile) and writes everything in one
  `ems.grade_subject.apply_grade_changes(outcome_vals, subject_vals)` call, without `loaded`: the lines' own
  `write()` enforces the state, lock and PDAC rules, as for the grid; then the analysis in one `write()` of the
  session, whose own check (`can_edit_analysis`) applies too. The dialog closes with a notification and
  the form reloads its record (the dialog's `onClose`), so the grid shows the new values.

## Access control

| Role | Download / upload |
|---|---|
| Teacher of the session (while open), the group's tutor scope (in the board), Head of Studies (ready to publish), administrator | Whenever the session's `can_edit` is true |
| Anyone else (secretariat, a teacher of another subject) | No: the actions are hidden and refused server-side |

`ir.model.access`: every internal user (`base.group_user`), read/write/create (no unlink: transient records are
vacuumed). The gate is the session's `can_edit`, re-checked by every action, not a group: whoever the session lets
edit (its teacher, whatever their role) can use the file too. Odoo does not limit transient records to their
creator by itself, so the record rule `rule_grade_spreadsheet_wizard_own` does: each user only reaches their own
records, which also guards the `/web/content` download.

## Why not a built-in mechanism

- Odoo's own import (`base_import`) loads one record per row with a fixed column set: here a row is a student,
  its columns are that session's outcomes (different per session), and each cell is a grade line with the grid's
  rules (lock, PDAC, rounding). Writing through `apply_grade_changes()` keeps one code path with the grid.
- `spreadsheet_oca` was evaluated for grade capture in issue #303 and ruled out (an in-browser spreadsheet, not a
  file a teacher keeps and fills offline).
- `xlsxwriter` (writing) and `openpyxl` (reading) are the libraries EMS already uses for its other spreadsheets
  (walkout control sheet, Erasmus+, Esfera/GEDAC imports).

## Cost

One read of the session's lines to build or read the file, and one batched write on import, the same as the
grid's automatic save: linear in the session's cells, with a fixed number of queries. Measured on the largest
session of this box's development data (29 students, 261 outcome lines, 232 grades changed), `odoo shell`,
rolled back: download 0.107 s / 37 queries cold, 0.048 s / 19 warm (an 11 KB file); check 0.596 s / 23 queries
cold (mostly loading `openpyxl` the first time), 0.054 s / 19 warm; import 0.093 s / 45 queries cold, 0.089 s /
41 warm. The file is read in `read_only` mode and is a few KB, kept in the transient record until it is vacuumed.

## Not covered

The tutors' view (several subjects at once), overriding the centre grade and ODS files (plan in issue #961).

## Tests

- `tests/test_grade_spreadsheet.py`: layout and values, external column only with a weight, locked cells, edit
  rights, untouched upload, replacing grades/comments/external, empty cells, locked and invalid cells, PDAC in the
  second sitting, carried PDAC, decimals rounded, the analysis under the students (written, read by its label
  when moved, left when it cannot be), the notes on the key headers, matching by IDALU or email (empty or
  mistyped IDALU) with reordered columns and a Catalan header, a row with neither, files that cannot be used, a
  file of another session, the state re-checked on import.
- `tests/test_grade_spreadsheet_tour.py` + `static/tests/tours/grade_spreadsheet_tour.js`: as the session's
  teacher, from the evaluation screen, the two actions offered, upload of a filled-in file, confirmation and the
  grid showing the imported grade.
