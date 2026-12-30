# Department analyses (`ems.grade_department_analysis`)

What a department's chiefs write about each study's evaluation (issue #924): the pass rates of their subjects, what the subjects' teachers wrote ([evaluation analysis](grade_subject.md#evaluation-analysis-issue-917)) and their own two texts, **Data analysis** and **Improvement proposals**.

```mermaid
flowchart TD
    A["ems.grade_department_analysis<br/>(course, study, round, department)"] --> ST["ems.study.managing_department_id"]
    A --> D["hr.department<br/>Department Chief + Seminar Chief"]
    A -. "counts, live" .-> SL["ems.grade_subject_line"]
    A -. "previous course" .-> YR["ems.student.year_record.subject"]
    SU["ems.subject.analysis_department_id<br/>(transversal subjects)"] -. "whose subject it is" .-> A
```

## Whose subjects

`ems.subject._ems_analysis_department(study)`: the subject's own `analysis_department_id`, or the study's `managing_department_id` when blank. Only transversal subjects (languages, training and labour guidance) carry one. `_backfill_analysis_department()` (post_init_hook and migration) seeds it once: a subject mostly taught by a department that manages no study. From then on it is set on the subject's form. A subject taught by another *managing* department's teachers stays with the study's.

A reinforcement group has no study: its sessions count in its main groups' studies.

## Life cycle

`_ems_sync()` runs on every state change of a grade session, for its studies and rounds:

| Situation | Effect |
|---|---|
| Every session of the study in the round is past the board (`ready`, `published`, `final`) | One analysis per department with subjects graded in it, and a quiet task for its Department Chief and Seminar Chief (daily summary) |
| One goes back to `open` or `board` | Tasks removed; analyses with no text deleted, the written ones kept |
| Both texts written | Tasks done for both chiefs |
| Course transition (`_ems_archive_analysis()`) | The figures are frozen in `figures_archive` before the sessions are deleted |

It blocks nothing: no evaluation waits for it.

## Figures

- By the **centre grade**: the final one waits for the work placement.
- Every student is in exactly one of passed, failed, not evaluated, convalidated and convalidation requested (issue #1091; its column only shows when the analysis has any). A second sitting not sat (`is_not_sat`) is not evaluated.
- The percentage is passed / (passed + failed), rounded as the grade grid's foot. **Convalidated students, and those with the convalidation requested, are out of it, here and in the grid's Centre and Final columns** (`CONVALIDATED` in `grade_matrix_field.js`), so both screens give the same number.
- Earlier rounds of the course come from the live sessions; the previous course from the academic history, by group name and for all groups. No older course is shown.

They are not stored while the sessions live, so a grade claim accepted later is counted. A native pivot was ruled out: the counts, the earlier rounds, the previous course and the teachers' texts come from four models, and a pivot over the grade lines would open every student's grade to the chiefs. The table is a QWeb template in a computed Html field; each group's row unfolds what its teachers wrote (`ems_unfoldable_html`, `unfoldable_html_field.js`), with the department's two texts right below.

## Spreadsheet

**Actions > Download spreadsheet** (form) and the list's Actions menu give an `.xlsx` with the layout of the departments' own yearly report, so its blocks can be pasted there while that report exists. `action_download_spreadsheet()` opens `/ems/department_analysis/spreadsheet`, which checks read access and builds the file on the fly (`_ems_spreadsheet()`, never stored).

Whatever evaluation it is asked from, it holds the whole course so far of that study and department, in two sheets:

| Sheet | Content |
|---|---|
| Analysis | One row per group and subject: the previous course's percentage, the latest evaluation's and, per evaluation, six columns (the teachers' four texts and the department's two, merged over the first group's rows) |
| Data | One block per group, four columns per subject (one per evaluation): failed, passed, total evaluated and percentage |

Subjects go by code, the optional ones (`OPTn`) between the `0xxx` and the `1xxx`, as in the report. No student or teacher is named. The texts are written as strings: one starting with `=` is not a formula.

## Access

| Role | Read | Write the two texts |
|---|---|---|
| Department Chief, Seminar Chief | Their departments' | Theirs, during the course |
| Heads above the department (`hr.department._chief_users()`), Director | All | Those below them, during the course |
| Other Heads of Studies, quality committee | All | - |
| Administrator | All | All |

Nobody creates one by hand, and `write()` refuses every other field to anybody but the superuser.
