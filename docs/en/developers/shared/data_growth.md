# Tables that grow with every course

Nothing is deleted when a course ends: roll-calls, notices, check-ins and academic records stay. A
screen, a deletion or an upgrade must cost the same with ten courses as with one, so it must never read
a whole history table to find a few rows.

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
  issues. `queue.job` deletes its finished jobs by the thousand.
- **`index='btree_not_null'`** when most rows leave the column empty (a justification, a notification): it only
  holds the rows that have a value.
- **No index where it would not be used**: every one is paid on each write. A column with few distinct values
  (level, status, course) matches too many rows for PostgreSQL to use it.
- **A stored compute that depends on a catalogue record recomputes the whole history when it is written.** Every
  upgrade writes `data/cat/` again; `ems.subject.write()` leaves out a name or an acronym that does not
  change, since `ems.attendance_session_line.subject_label` depends on them.

`tests/test_data_growth.py` (`TestHistoryIndexes`) fails when a new `One2many` or a new column pointing at
`queue.job`/`mail.message` has no index. It reads the declaration, not the database: Odoo creates a declared
index on every install and upgrade but never drops one, so a used database may hold indexes nobody declares.

## Installing and upgrading

`index=` needs no migration: Odoo creates the missing indexes in the same `-i`/`-u` that loads the model. The
table cannot be written to meanwhile, which does not matter with the service stopped. With seven courses of data
(2.7 million roll-call lines) the 54 of issue #1101 take 3.3 s, the largest one 0.9 s, and 78 MB.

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
| `ems_strike`, `ems_student_benefit`, `ems_authorization_response` | `student_id`; `student_id`; `authorization_id` | a student, an authorization |
| `res_partner` | `main_group_id`\* | a group's students |
| `ems_limesurvey_*` | `limesurvey_header_id`, `limesurvey_recipient_id` | a survey's recipients and their enrolments |
| `ems_minute_*`, `ems_minute` | `minute_id`; `presence_id`\* | opening a minute, a meeting's attendance |
| `ems_planning_outcome`, `ems_teaching`, `ems_tracking` | `planning_id`; `teacher_id`; `study_id` | a planning, a teacher, a study |
| `ems_erasmus_*` | the call, project, destination, group mobility and participant of each line | a call's and a project's tabs |

\* `btree_not_null`.

## What is left without one

Times measured on the same copy, with seven courses.

| Columns | Why |
|---|---|
| The inverse of a `One2many` that is a unique constraint's first column (`ems.outcome.subject_id`, `ems.content.subject_id`, `ems.enrollment.student_id`...) | the constraint's own index serves |
| `SMALL_LISTS` in `tests/test_data_growth.py` (sections of a minute type, criteria of an outcome...) | a few dozen rows, and they do not grow with the courses |
| Wizards | Odoo empties them |
| `create_uid`, `write_uid` and the other users of a record | users are archived, not deleted |
| Level, study, subject, status and course of the large tables | too many rows share each value, and those records cannot be deleted while in use |
| `ems_attendance_session_line.date` | paid on every roll-call; the analysis of every course kept reads 2.7 million lines in 140 ms |
| `hr_attendance.overtime_status` | native; 30 ms with 172,000 check-ins |
| `ems_notice_line.source_group_id`, `ems_attendance_session_header.session_teacher_id` | only used when deleting a group or an employee, 25 ms |

## Pivots and graphs: `ems.group_format_mixin`

`models/shared/group_format_mixin.py`. Odoo writes the label, the date range and the domain of every group in
Python, one by one: a graph by employee and week formats each week once per employee. With years of check-ins
that, not the query, is the time of the screen. The mixin overrides `_read_group_format_result()` so each
distinct value is formatted once, by Odoo's own method, and shared by its groups. The result is the same,
which `TestGroupFormat` compares with Odoo's.

It is on `hr.attendance` and `ems.attendance_session_line`, the two models whose pivot and graph group by date
over every course. Inherit it from any other that comes to do so. It is not on every model: a list grouped by
one field has nothing to gain.

The staff attendance screen keeps its native filters: it opens with "last 3 months" and active employees, and
both can be taken off.

## Measured

Synthetic copy with seven courses: 2.7 million roll-call lines, 172,000 check-ins, 358,000 notice lines, 47,000
subjects and 274,000 outcomes in the academic records. Median of several runs, in `odoo shell`.

| | Without | With |
|---|---:|---:|
| Academic history of every student, with its subjects | 48.9 s | 0.15 s |
| Academic history of one student | 288 ms | 2 ms |
| Opening a roll-call | 82 ms | 1 ms |
| A student's roll-call lines | 116 ms | 4 ms |
| Deleting 20 roll-call lines | 978 ms | 2 ms |
| Staff attendance by employee and week, no filters (38,000 groups) | 6.2 s | 0.75 s |
| That graph in the browser, from the click to the chart | 7.9 s | 2.1 s |
| Staff attendance by employee and day (155,000 groups) | 12.4 s | 2.0 s |
| Roll-call analysis by student and week | 17.1 s | 3.5 s |
| Saving a roll-call of 30 students | 30 ms | 31 ms |
| Inserting 20,000 issues | 616 ms | 696 ms |
| Inserting 10,000 notice lines | 300 ms | 334 ms |
