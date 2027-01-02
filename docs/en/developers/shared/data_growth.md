# Tables that grow with every course

A screen, a deletion or an upgrade must cost the same with ten courses as with one, so it must never read a
whole history table to find a few rows.

## What the course transition cleans

| Data | At the course transition |
|---|---|
| Roll-call lines, and the attendance issues of each student | deleted once the year is in the academic record (see [the course transition](../settings/course_transition.md)) |
| Subject enrolments, grading sessions and their lines | deleted |
| Roll-call sessions, staff check-ins | archived: they accumulate |
| Academic records, notices, minutes, absences, enrolment orders | kept: they accumulate |

So a centre holds one course of roll-call lines, some 350,000, and not one per course. EMS is still built to hold
several (2 million are six courses without a transition): a transition can be late, or not run. The transition
itself deletes them in the background, by batches, so their number never makes it exceed the time of a request.

```mermaid
flowchart LR
    A["Many2one on a table that grows"] --> B{"Inverse of a One2many, or searched by?"}
    B -->|yes| C["index=True, or 'btree_not_null' if mostly empty"]
    B -->|no| D{"Are the rows it points at deleted often?"}
    D -->|yes| C
    D -->|no| E["No index"]
```

## Rules

- **The inverse of every `One2many` has an index**, unless it is a small list written by hand. Opening the
  parent reads its lines by that column, and Odoo does not index a `Many2one` on its own.
- **A column pointing at rows that get deleted has one too.** PostgreSQL looks in every referencing table for
  the rows pointing at each deleted one: without an index, deleting one roll-call line reads the whole table of
  issues. `queue.job` deletes its finished jobs by the thousand, and the course transition every roll-call line.
- **`index='btree_not_null'`** when most rows leave the column empty (a justification, a notification): it only
  holds the rows that have a value.
- **No index where it would not be used**: every one is paid on each write. A column with few distinct values
  (level, status, course) matches too many rows for PostgreSQL to use it.
- **A stored compute must not hang from data that every upgrade writes again**, see
  [below](#stored-fields-that-depend-on-the-catalogue).

`tests/test_data_growth.py` (`TestHistoryIndexes`) fails when a new `One2many`, or a new column pointing at a
model of its `PURGED_MODELS`, has no index. It reads the declaration, not the database: Odoo creates a declared
index on every install and upgrade but never drops one, so a used database may hold indexes nobody declares.

## Installing and upgrading

`index=` needs no migration: Odoo creates the missing indexes in the same `-i`/`-u` that loads the model. The
table cannot be written to meanwhile, which does not matter with the service stopped. Those of issue #1101 take
1.5 s and 28 MB in the realistic case below, 3.3 s and 78 MB in the pessimistic one.

## What is indexed

| Table | Columns | Read or deleted by |
|---|---|---|
| `ems_attendance_session_header` | `attendance_schedule_id` | a schedule's sessions |
| `ems_attendance_session_line` | `attendance_session_id`, `student_id`, `attendance_justification_id`\*, `attendance_prevision_id`\* | opening a roll-call, a student's attendance, a justification |
| `ems_attendance_issue_tutor` | `issue_date`, `summary_message_id`\* | the day's issues, deleting messages |
| `ems_attendance_issue_student` | `attendance_issue_tutor_id`, `student_id` | the tutor's issues, a student |
| `ems_attendance_issue_status` | `attendance_issue_student_id`, `attendance_session_line_id`, `notification_id`\*, `rectified_by`\* | a student's issues, correcting a roll-call, purging jobs |
| `ems_attendance_schedule`, `resource_calendar_attendance` | `attendance_template_id`; `attendance_schedule_id`\* | a template's slots, a slot's calendar lines |
| `hr_attendance` | `check_in` | the day's check-ins: guard duty board and absence detection |
| `ems_attendance_correction`, `ems_absence_pending` | `attendance_id`, `absence_pending_id`\*; `leave_id`\* | a check-in, a pending absence, an absence |
| `ems_notice_line` | `notice_id`, `partner_id`, `student_id`\*, `notification_id`\* | opening a notice, a contact's notices, purging jobs |
| `ems_student_year_record_subject`, `ems_student_year_record_outcome` | `record_id`; `subject_record_id` | the academic history |
| `ems_grade_subject_line`, `ems_grade_outcome_line` | `grade_subject_id`, `student_id` | a grading session, a student |
| `ems_grade_claim`, `ems_grade_change_request_line`, `ems_ex_officio_withdrawal_review`, `ems_student_phone_check` | `outcome_line_id`\*, `subject_line_id`; `outcome_line_id`; `line_id`; `attendance_session_line_id`\* | the course transition deleting grade and roll-call lines |
| `ems_strike`, `ems_student_benefit`, `ems_authorization_response` | `student_id`; `student_id`; `authorization_id` | a student, an authorization |
| `res_partner` | `main_group_id`\* | a group's students |
| `ems_limesurvey_*` | `limesurvey_header_id`, `limesurvey_recipient_id` | a survey's recipients and their enrolments |
| `ems_minute_*`, `ems_minute` | `minute_id`; `presence_id`\* | opening a minute, a meeting's attendance |
| `ems_planning_outcome`, `ems_teaching`, `ems_tracking` | `planning_id`; `teacher_id`; `study_id` | a planning, a teacher, a study |
| `ems_erasmus_*` | the call, project, destination, group mobility and participant of each line | a call's and a project's tabs |

\* `btree_not_null`.

## What is left without one

Times of the pessimistic case below.

| Columns | Why |
|---|---|
| The inverse of a `One2many` that is a unique constraint's first column (`ems.outcome.subject_id`, `ems.content.subject_id`, `ems.enrollment.student_id`...) | the constraint's own index serves |
| `SMALL_LISTS` in `tests/test_data_growth.py` (sections of a minute type, criteria of an outcome...) | a few dozen rows, and they do not grow with the courses |
| Wizards | Odoo empties them |
| `create_uid`, `write_uid` and the other users of a record | users are archived, not deleted |
| Level, study, subject, status and course of the large tables | too many rows share each value, and those records cannot be deleted while in use |
| `ems_attendance_session_line.date` | paid on every roll-call; the analysis reads 2.7 million lines in 140 ms |
| `hr_attendance.overtime_status` | native; 30 ms with 172,000 check-ins |
| `ems_notice_line.source_group_id`, `ems_attendance_session_header.session_teacher_id` | only used when deleting a group or an employee, 25 ms |

## Pivots and graphs: `ems.group_format_mixin`

`models/shared/group_format_mixin.py`. Odoo writes the label, the date range and the domain of every group in
Python, one by one: a graph by employee and week formats each week once per employee. With years of check-ins
that, not the query, is the time of the screen. The mixin overrides `_read_group_format_result()` so each
distinct value is formatted once, by Odoo's own method, and shared by its groups. The result is the same,
which `TestGroupFormat` compares with Odoo's.

It is on `hr.attendance` and `ems.attendance_session_line`, the two large tables whose pivot and graph group by
date. Inherit it from any other that comes to do so. It is not on every model: a list grouped by
one field has nothing to gain.

The staff attendance screen keeps its native filters: it opens with "last 3 months" and active employees, and
both can be taken off.

## Stored fields that depend on the catalogue

Every upgrade writes `data/cat/` and `data/main/` again. Odoo recomputes the stored fields that depend on a written
field even when its value does not change, and loads every row it recomputes in memory.

| Written by every upgrade | Recomputed | What EMS does |
|---|---|---|
| `ems.subject` name and acronym | `ems.attendance_session_line.subject_label` | does not depend on them: `ems.subject.write()` relabels the lines of a subject whose label did change, in one query (`_ems_relabel_subjects()`) |
| `hr.leave.type` unit and health allowance | days and hours of every `hr.leave` | `ems.reloaded_data_mixin` |
| `product.template` type | `is_service` of every `sale.order.line`, fees of every `sale.order` | `ems.reloaded_data_mixin` |
| `ems.study` level and acronym | `sale.order.ems_level_id`, names of groups and walkouts | nothing: 0.3 s with seven courses |
| `ems.non_teaching_type` | two flags of `resource.calendar.attendance` | nothing: 0.1 s |
| Levels, outcomes, contents, attendance statuses, space types, reasons, roles, jobs, certificate types, activity types | no stored field of a table that grows | - |

`ems.reloaded_data_mixin` (`models/shared/reloaded_data_mixin.py`) leaves out of a `write()` the values that are
already there, only while a data file is loaded (`install_mode`). Inherit it from any other catalogue model that a
growing table comes to depend on. Absences of past courses keep the hours they had when an upgrade runs.

## Measured

Synthetic copies. What accumulates is the same in both, seven courses of it: 156,000 sessions, 172,000 check-ins,
358,000 notice lines, 47,000 subjects and 274,000 outcomes in the academic records, 2,900 absences.

- **Realistic:** one course of roll-call lines, 350,000, since the transition deletes the previous ones.
- **Pessimistic:** seven courses of them, 2.7 million.

Median of several runs, in `odoo shell`, without and with issue #1101:

| | Realistic | Pessimistic |
|---|---:|---:|
| Academic history of every student, with its subjects | 49 s → 0.12 s | 49 s → 0.15 s |
| Academic history of one student | 309 → 2 ms | 288 → 2 ms |
| Opening a roll-call | 32 → 1 ms | 82 → 1 ms |
| A student's roll-call lines | 36 → 1 ms | 116 → 4 ms |
| Deleting 20 roll-call lines | 106 → 1 ms | 978 → 2 ms |
| Staff attendance by employee and week, no filters (38,000 groups) | 6.1 → 0.7 s | 6.2 → 0.75 s |
| That graph in the browser, until the chart | - | 7.9 → 2.1 s |
| Staff attendance by employee and day (155,000 groups) | 12.2 → 2.1 s | 12.4 → 2.0 s |
| Roll-call analysis by student and week | 2.3 → 0.5 s | 17.1 → 3.5 s |
| Saving a roll-call of 30 students | 30 → 33 ms | 30 → 31 ms |
| Inserting 20,000 roll-call lines | 0.95 → 1.06 s | 0.87 → 1.0-1.3 s |

Upgrading (`-u ems`), time and peak memory of the process, 2.5 GB being Odoo's default limit:

| | Realistic | Pessimistic |
|---|---:|---:|
| Nothing renamed | 54 s, 610 MB → 29 s, 604 MB | 54 s, 608 MB → 30 s, 604 MB |
| Every official subject renamed | 68 s, 920 MB → 44 s, 607 MB | out of memory → 131 s, 601 MB |

Renaming the most used subject from its form: 1.1-1.4 s with 18,600 lines (realistic), 2.5-8.4 s with 142,000
(pessimistic).
