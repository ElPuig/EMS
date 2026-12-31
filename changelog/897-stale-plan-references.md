# Fixes

## Broken links in the manuals and developer docs:
- 45 links in `docs/` (33 of them in the Catalan and Spanish manuals) pointed to a section that does not exist, most of them because the anchor had lost its accents (`#organitzar-una-absencia` for `#organitzar-una-absència`) or because the section had been renamed or moved (`#posposar-una-tasca` in the daily summary manual). All of them now reach their section. Checked with the anchors as the published site builds them: accents are kept, punctuation (the `·` of "sol·licitud" included) is dropped.

# Internal changes

## Code and docs no longer cite plan files that do not exist (issue #897):
- Comments, docstrings, developer docs, views, tours and tests cited 17 files of the former `plans/` folder (160 lines in 56 files), plus indirect mentions of them ("the plan", "phase 6 of the same plan", "point 3"). The explanation stays where it was; the path is replaced by the issue that holds the design when there is one, and removed otherwise, with the missing reason added when the comment needed it.
- Only comments, docstrings and documentation change: the Python AST without docstrings, and the XML and JavaScript without comments, are identical before and after.
- Two paragraphs of `working_schedule.md` and one of `attendance_template.md` said the import's room reassignment was still to be built; they describe it as it works now.
- `working_schedule.md` no longer describes `ems.attendance_template.space_id`, a field removed long ago: the room lives on each schedule line. A test comment that still gave the course transition wizard's switch to the calendar hook as deferred is corrected too.
- What each file became:

| Former plan | Now cited as | Why |
|---|---|---|
| `calendar_driven_attendance_templates` | #372 | The plan names the issue, whose body holds the same design |
| `course_transition_stale_teacher_assignments` | #384 | Written on that issue's branch, from the problem it reports (archived teachers still in the guards) |
| `student_import_wizard_esfera_gaps` | #367 | The issue's body cites the plan and holds its analysis of the real export |
| `current_course_auto_seed` | (#427) | The issue cites the plan; no reference was left in the code |
| `calendar_pipeline_simplification` | removed | A later simplification done on the branch of #384, in no issue |
| `course_transition_teacher_schedule_archival` | removed | Written during v18.0.0.22.0, in no issue |
| `working_schedule_import_redesign` | removed | Written on the branch of #353, whose body does not cover the import |
| `ems_planning_outcome_ponderation_over_100` | removed | Found while working on #503, whose body does not mention it |
| `attendance_template_multi_study` | removed | Never committed, in no issue |
| `enrollment_header_tutor_guard_gap`, `enrollment_header_unique_race_condition`, `enrollment_junction_duplicate_constraint`, `grade_session_remove_missing_still_enrolled_guard` (also cited as `grade_subject_...`), `limesurvey_block_special_mutual_exclusion_asymmetry`, `missing_tour_coverage_audit`, `student_document_iban_renewal_allow_out_payment`, `student_import_wizard_data_quality_gaps` | removed | Gaps found and fixed during the DTON clean-up (v18.0.0.22.0), in no issue |
