# Changes

## Tutor writes the evaluation analysis from the board:

- In the board minute's "Evaluation analyses" block (minute form and the board's "Whole group" step), clicking a subject's line opens its grade session's analysis dialog (`view_grade_session_analysis_form`, with its co-teacher overwrite check) for whoever may write it (`can_edit_analysis`: the subject's teachers, the group's tutor and their chain, the administrator), while the minute is a draft or in the meeting. Before, the tutor had to go to the evaluation session to fill in an analysis a teacher had left.
- New `ems_board_analysis` x2many widget: saves the minute first, opens the dialog through the line's `action_open_analysis`, and reloads the minute when it closes so the refreshed copy shows at once. Other users keep Odoo's read-only line dialog.
- New non-stored `can_edit` on `ems.minute.board.analysis`; `ems.grade_session.action_open_analysis` takes an optional dialog title.
- Backend test and the tutor's minute tour extended; tutor manual (ca/es/en, with a screenshot of the dialog) and developer doc updated. Permission audit over every role: 0 mismatches.
