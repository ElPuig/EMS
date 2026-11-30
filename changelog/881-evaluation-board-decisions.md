# What's new

## Evaluation board decisions per student (issue #881):

- Rounds 1-3 are the continuous evaluation (the course's first sitting) and round 4, renamed "Second sitting" (Segona convocatòria, was "Extraordinary evaluation"), is only for what each student has pending (developer, 2026-11-30).
- The students' table of the evaluation board minute has a "Board decision" column. In the 2nd evaluation it is a forecast (Possible repeater, Moves up to the 2nd year or, in the study's last course, Can graduate); in the 3rd evaluation and in the second sitting it is the decision (Promotes or, in the last course, Gets the title; Repeats). The dropdown only offers the round's options (`ems_selection_allowed` widget, `allowed_decisions`), and the server refuses any other value.
- The decision is proposed from the grades, on creation and every time the grades are read again. 3rd evaluation: only for the students who passed every module (gets the title in the last course, promotes otherwise); the rest are decided in the second sitting. Second sitting: in the last course, gets the title with everything passed and repeats otherwise; before it, promotes when the passed modules' hours reach a percentage the Head of Studies sets (Evaluation management > Evaluation board settings, 60% by default) and repeats otherwise. "Failed" is the academic record's rule (an outcome below 5 or never scored; the work placement never fails a module; convalidated ones pass), now one shared helper, `ems.grade_outcome_line._ems_subjects_passed()`, used by both.
- "Drops out" is a box apart, not a decision: the student keeps a decision and an enrollment proposal. It records nothing else: the tutor processes the withdrawal as usual.
- A student who promotes or repeats has a "Generate the enrollment proposal" button on the row (an icon, so the table fits the screen): it runs the enrollment proposal wizard for that student (same course with only the modules pending when they repeat; the next course plus the modules pending when they promote) and opens the enrollment in a new tab, where the teaching team adds whatever else the student can take. Once it exists, the button opens it instead.
- The minute's PDF adds the decision and "Drops out" to the students' table, each in its own column. The decision is not shown in the portal.

## Second sitting only for what is pending (issue #881):

- Second sitting sessions only include, per module, the students who have not passed it in the continuous evaluation; their passed outcomes are carried over (locked) and the failed ones start empty, so a module the student does not sit stays unscored. A module nobody has pending gets no session.
- The second sitting's board minute only lists the students who sit it, and its outcome counts include only what was sat; for the decision and the enrollment, a module not sat keeps its 3rd evaluation grade and stays pending.

## The board's decision feeds the enrollment, the transition and the academic record (issue #881):

- The decision read afterwards is the student's latest deciding board of the course: the second sitting's, or the 3rd evaluation's when they did not reach it.
- Enrollment proposal: when the pre-enrollment course picks no template, it preselects the same course's template for students who repeat and the next one for students who promote, when they all agree; the dialog sums the decisions up. On creation, a student who repeats keeps only the modules pending (plus the tutorship and the non-module lines), and both decisions add the modules pending the template lacks.
- Course transition: a new preview warning lists the students whose incoming-course enrollment contradicts the decision (another course for one who repeats, the same course for one who promotes or gets the title). The confirmed enrollment is still what the transition applies.
- Academic record: `ems.student.year_record.board_decision` keeps the decision, copied when the record is generated, independent of the academic result.

# Internal changes

## Grades: one rule for "module passed":

- The academic record, the evaluation board and the second sitting's sessions read the same helpers (`ems.grade_outcome_line._ems_subjects_passed()` and `_ems_subjects_passed_in()`, convalidations included), built on the shared scores-by-round helper.

# Related with

- Closes #881
