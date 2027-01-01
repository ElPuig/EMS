# Evaluation board minutes (issues #880 and #881)

The minute of an evaluation board (*junta d'avaluació*) replaces the evaluation tabs of the tutor's
spreadsheet. It is an ordinary `ems.minute` of the type **Acta de junta d'avaluació** (`JA`,
`__import__.minute_type_board`, `data/custom/quality/`), scoped to a group's teaching team, plus three
section kinds of its own and the round it is about (`grade_round`). Attendance of the teaching team,
the follow-up of earlier agreements, the agreements and the signatures are the minutes' own.

```mermaid
sequenceDiagram
    participant HoS as Head of Studies
    participant S as ems.grade_evaluation
    participant M as ems.minute (JA)
    participant T as Tutor
    HoS->>S: create the evaluation, with each board's date and room
    S->>M: _ems_book_boards(): minute only scheduled, areas A-D
    M-->>M: job: call to the teaching team
    HoS->>S: state = board (state wizard)
    S->>M: _ems_create_board_minutes()
    M->>M: students, outcomes passed/evaluated, statistics
    M-->>T: quiet task "Write the evaluation board minute"
    T->>M: difficulties, comments, family comments, send for approval
    M-->>T: task done
```

## Section kinds

| Kind | Data | Notes |
|---|---|---|
| `board_difficulties` | `ems.minute.board.difficulty`: `area` (A prior knowledge and basic competences, B expectations and interests, C study techniques and habits, D behaviour), `tests`, `diagnosis` (P/F/G/VG rating, as in the spreadsheet), `objectives`, `priority` | The four rows are created with the minute, copying `tests` and `objectives` from `ems.minute.board.difficulty.default` (one row per area, `data/custom/quality/`, Catalan, frozen after the first load; the Head of Studies edits them from Evaluation management → Evaluation board default texts). Each minute keeps its own copy. |
| `board_statistics` | On the minute: `board_withdrawals`, `board_absence_count`, `board_unjustified_count`, `board_working_count` (computed from the students' `works`), `board_outcomes_passed/evaluated/passed_rate` (the group's totals of the students' table, always computed from it), `board_period_from/to` | Calculated, and only EMS writes them (issue #1026): `CALCULATED_FIELDS` and, for the students' counts, `CALCULATED_LINE_FIELDS` are read only and refused by `write()`/`create()` outside `env.su`. `_ems_board_refresh_statistics` updates them until the minute is approved. |
| `board_students` | `ems.minute.board.student`: `passed_count`, `evaluated_count`, `works` (**Has a job**: a job outside the studies), `comments` (the teaching team's, stay in the minute), `family_comment` (the tutor's, for the student and the family) | One row per student of the group's tutorship (`tutorship_group_id`). |
| `board_analysis` (issue #917) | `ems.minute.board.analysis`: subject, teachers, what is pending and the four texts of each subject's session | A read-only **copy** (the course transition deletes the sessions), refreshed while the minute is a draft or in the meeting and frozen once sent for approval. |

The form shows each block, and `grade_round`, only when the minute's type has that section
(`section_kinds`, see [quality_overview.md](quality_overview.md)). The PDF (`reports/minute_report.xml`) prints the difficulties, the
statistics and everything recorded per student (outcomes, works, the teaching team's comments and the
family comment): the minute records the whole board (developer, 2026-11-30).

## Creation: scheduled, then filled (issue #976)

There is one minute per group and round (`ems.minute._ems_create_board_minutes(evaluations)`, in sudo),
written by the group's tutor (`redactor_employee_id`), and it goes through two moments:

| Moment | When | What the minute has |
|---|---|---|
| Only scheduled | The evaluation is created ("Create grade sessions"), or dated from "Modify evaluation" while open | Date, room (and its reservation), convened people, agenda, areas A-D. No students, no statistics, no analysis copies, no task |
| Filled | The evaluation moves to `board` (`ems.grade_evaluation._ems_state_changed()`) | Students, outcomes, statistics, analysis copies; the tutor gets a quiet task (`ems.mail_activity_board_minute_write`), done once the minute is sent for approval |

"Only scheduled" is not a stored state: it is a board minute with no `board_period_from` and no
students (`_ems_board_unfilled()`). It does not count as using the evaluation (`_ems_uses`), nor for
the read-only rule of a board not started (`_ems_unstarted_boards`), and its session cannot be started.
Filling happens once, so going back to open and to the board again loses nothing and creates no second
minute; a new course's evaluation gets its own. When it is filled, the group's current tutor becomes
its writer and the teachers who joined the team since are convened, without taking anybody off
(`_ems_board_follow_group`). A minute not scheduled beforehand (an imported evaluation, one created
before this) is created and filled at the board.

**Dating** (`ems.minute._ems_book_boards(evaluations, {group: (start, room, end)})`, used by both wizards):
writes the date, duration and room on the draft minute, creating it if missing, and queues one call
job per board whose date or room changed or that was never called (a new end alone does not call
again); the second call says it replaces the first. The wizard lines (`ems.grade_board_line_mixin`)
keep a hidden `duration`, so that moving the start keeps the board's length. The user's own
reservation of the room overlapping the board is taken over (`absorb_own_reservation`; for a board,
the minute creator's or the acting user's), what is left of it stays theirs. A room taken by anyone
else raises, naming the group.

**The reservation is the plan** (issue #1015): `ems.minute._ems_sync_space_reservation` leaves it
alone from the step that starts the session on, so starting early or late, running long, holding two
boards of a room in the other order or a lesson of the weekly schedule never stop a board. The minute
records the real start and duration, the reservation the planned ones; past the planned end the room
shows as free even if the board goes on. The length of a board not started is part of that plan: read
only in the form and refused by `write()`, like its date and room, for everybody but the
administrator. Once held it can be corrected in the minute. A group with no evaluation in the round (a second sitting nobody sits) has no
board; one whose students are all graded in other groups has it (issue #964).

**Deleting the evaluation** (`_ems_board_cancel`): those already called are emailed that the meeting
is cancelled (`ems.minute_call_cancelled_email`; left in the mail queue and linked to no record, so
that it outlives the minute) and the minute is deleted, which frees the room.

- **Outcomes passed and evaluated**: from the round's outcome lines of each student, in every session
  (also another group's); one search for the whole minute. "Update the outcomes from the grades"
  (`action_board_refresh_grades`) reads them again while the minute is open, since grades can change
  during the board.
- **Term**: from the group's previous board minute's date, or 1 September of the current course,
  until the creation day.
- **Withdrawals** (issue #1026): the group's students who withdrew or were expelled during the course and
  are in no minute yet, whatever the exit date (`_ems_board_withdrawn_students`), so one registered late
  or left out of the previous minute comes out in the next. The exit deletes the enrollments and the
  group, so the group comes from the year record it froze (`ems.student.year_record`).
  `board_withdrawn_student_ids` keeps who is listed; whoever comes back is taken off it
  (`res.partner.write`), so a later exit is listed again.
  `_ems_board_withdrawals` writes one line each with the registered reason (`exit_reason`) or, without one,
  the kind of exit (`_ems_exit_label`), and then the students with an expected withdrawal
  (`withdrawal_expected`), marked "withdrawal in process" with the tutor's note: they stay in the students'
  table and are listed as withdrawn once registered. Stored text, in the centre's
  language. Four searches.
- **Kept up to date** (`_ems_board_refresh_statistics`): the withdrawals and the absences are calculated
  when the minute is filled and again when the session starts and finishes and with "Update the outcomes
  from the grades", until the minute is approved; the term stays the one it was filled with. A mistake is
  corrected where it comes from (roll-call, exit data).
- **Absences**: from the roll-calls (`ems.attendance_session_line`), weighting each session by its
  length (`end_time - start_time` of the header): a student counts when absences exceed 25% of their
  hours, or unjustified ones (any absence but `ems.attendance_status_justified`) exceed 5%. One grouped
  raw SQL query for the whole group, because the length lives on the header, which `_read_group` cannot
  sum through the line.

## The board's decisions (issue #881)

Rounds `1`-`3` are the continuous evaluation (the course's first sitting); round `4` is the **second
sitting** (`SECOND_SITTING` in `grade_subject.py`), which only the students with a module pending reach,
and only for that module (see "Second sitting" below). Each `ems.minute.board.student` line carries a
`decision`, and a separate `dropout` box:

| Minute's round | Decisions offered | Meaning |
|---|---|---|
| 1st | none (the column is hidden) | |
| 2nd (`FORECAST_ROUND`) | `repeat_risk`, `next_course` (or `graduate_expected` in the study's last course) | a forecast |
| 3rd and second sitting (`DECISION_ROUNDS`) | `promote` (or `graduate` in the study's last course), `repeat` | the decision |

The study's last course is the group's course when no group of the same study has a higher one
(`_ems_board_last_course`). `allowed_decisions` (non-stored) gives the line's options to the
`ems_selection_allowed` dropdown, and `_check_decision` refuses any other value on the server.

`dropout` ("Drops out") is the tutor's mark that the student is leaving the studies (developer): it is not
a decision, so the student keeps a decision and still gets an enrollment proposal. It records nothing
else: the tutor processes the withdrawal as usual (developer, 2026-11-30).

The decision is **proposed** by `_ems_board_propose_decisions`, run at the end of
`action_board_refresh_grades` (so on creation and on every refresh, replacing whatever the tutor chose, by
the developer's decision), from `_ems_board_subjects`: the modules passed and failed in the course up to
the minute's round, by the academic record's own rule (`ems.grade_outcome_line._ems_subjects_passed()`: a
module passes when every outcome's latest scored grade is 5 or more; a failed work placement fails it (issue #927); a
convalidated module counts as passed). A student with a module whose convalidation is still to be
resolved gets no proposal (issue #1091). Three searches for the minute.

- **3rd evaluation:** only a student with every module passed gets one: `graduate` in the last course,
  `promote` otherwise. The others get none: the second sitting decides.
- **Second sitting:** in the last course `graduate` with no failed module, `repeat` otherwise; before it
  `promote` when the hours (`ems.subject.total_hours`) of the passed modules reach
  `res.company.ems_board_promotion_rate` percent of the hours of the student's modules, `repeat`
  otherwise. A module not sat keeps its 3rd evaluation grade (the latest scored one), so it stays failed.

A student with no outcome line in the course gets no proposal. The rate (60 by default) is set by the Head
of Studies in `ems.board_settings_wizard` (Evaluation management → Evaluation board settings), a dialog
that writes the company with sudo after `_ems_user_manages_sessions()`, since the general Settings are
the administrators' alone.

### Second sitting

- **Sessions:** `ems.grade_subject._ems_add_students_lines()` skips, in round `4`, the students who passed
  the session's module before it (`_ems_students_passed_before`, same rule, convalidation included), and
  carries over only the passed outcomes: a failed one starts unscored, so a module the student does not sit
  stays unscored (an Esfera "NP" does the same). The creation wizard drops a round `4` session left with
  no student.
- **Minute:** `_ems_board_students()` lists, in round `4`, only the tutored students with a subject line in
  a round `4` session. Its outcome counts (`action_board_refresh_grades`) are the round's scored lines
  except the ones already passed before (`is_locked`), so only what the student sat (developer).

### Where the decision goes

`_ems_final_decisions(students, course)` (one search, sudo) returns, per student, the line of the latest
deciding board of the course: the second sitting's when the student reached it, the 3rd evaluation's
otherwise. Three readers use it:

```mermaid
flowchart LR
    line["ems.minute.board.student<br/>decision<br/>(3rd evaluation or second sitting)"]
    proposal["Enrollment proposal wizard<br/>template + pending modules"]
    button["Board line button<br/>Generate the enrollment proposal"]
    transition["Course transition preview<br/>warning on mismatch"]
    record["ems.student.year_record<br/>board_decision"]
    button --> proposal
    line --> proposal
    line --> transition
    line --> record
```

- **Enrollment proposal** (`ems.enrollment_proposal_wizard`): when no template is chosen by the
  pre-enrollment course, the decision selects it (same course for `repeat`, next one for `promote`) if
  every selected student agrees. On creation, when the template is the course the decision sends the
  student to and the study is the student's own, `_ems_apply_board_recommendation` reads the pending
  modules from the minute (`_ems_board_failed_subjects`): `repeat` drops the template's module lines that
  are not pending (the tutorship and the non-module lines stay), and both decisions add the pending modules
  the template lacks. The teaching team adds whatever else the student can take in the enrollment form.
  `board_decision_info` summarises the decisions in the dialog.
- **Generate the enrollment proposal** (the board line's button, developer): for a `promote`/`repeat`
  line, `action_board_enrollment_proposal` runs that same wizard for the one student with the user's own
  rights (template of the course the decision sends them to) and returns an `ir.actions.act_url` to the
  enrollment form in a new tab. `enrollment_order_id` (non-stored, one search for the minute through
  `ems.enrollment_proposal_wizard._ems_existing_enrollments`) finds the enrollment the student already has
  for the enrollment course; then the button opens it instead of creating another. Whoever reads the
  minute need not be able to enroll its students, so each button is offered per row
  (`_compute_enrollment_access`): generating, to the secretariat, the administrator and the student's
  tutorship chain (the enrollment's own record rules); opening, to whoever can read that enrollment.
- **Course transition** (`_board_mismatches`): a warning listing the students whose incoming-course
  enrollment contradicts the decision (another course or study for one who repeats; the same course for
  one who promotes or gets the title). The enrollment is still what the transition applies.
- **Academic record**: `ems.student.year_record.board_decision`, copied when the record is generated.
  It is independent of `academic_result`, which keeps coming from the destination enrollment and the
  grades.

The minute's PDF prints the decision and "Drops out" in the students' table. The decision is never shown
in the portal.

## The family comment in the portal

`res.partner._ems_portal_board_comments()` gives each round's `family_comment`;
`_ems_portal_grade_rounds()` adds it to the rounds the portal and the grades' PDF show, which are only
the published and final ones: the comment appears with the grades, never before.

While a session of the group's round is ready to publish, only the Head of Studies or an administrator
can change it (issue #921, see [grade_subject.md](../grades/grade_subject.md)).

## The student's line from the tutors' view (issue #898)

The tutors' evaluation view (`static/src/js/backend/grade_tutor_matrix.js`, "Evaluation")
shows, under each student's grid, the student's line of this minute: the outcomes summary
(`evaluated_count`, `passed_count` and their rate, read-only), **Has a job** (`works`: a job outside the
studies, not how they work in class), the board's decision and **Drops out** (only in the rounds that
have them, with the options `allowed_decisions` gives), and the two comments (`comments`, the teaching
team's; `family_comment`, the tutor's for the family). There is no second copy: the view reads and
writes the minute's own `ems.minute.board.student` line, so the minute's form and the view always show
the same values.

- **Which line:** the line of the student in the minute of the selected tutorship group and the view's
  round. One `search_read`, in parallel with the outcome lines; the line mixin's `_search` already
  limits it to the minutes the user reads. While the group's evaluation has not reached the board there
  is no minute, and the view says what will appear there.
- **Who edits it:** `can_edit_line` and `can_edit_family_comment`, non-stored and computed from the
  minute exactly as the form's `readonly=` does: whoever writes the minute (`can_edit_board`) until it is
  approved, and the comment for the family not while the evaluation is ready to publish
  (`board_family_comment_frozen`). Whoever only reads the minute gets everything read-only. The server
  still checks: the line's write follows the minute's rules, refuses the frozen comment for the family
  and a decision the round does not offer (`_check_decision`).
- **Saving:** buffered with the grades and sent in the same `apply_grade_changes()` call, as
  `board_vals` (`{line id: {field: value}}`; only `TUTOR_VIEW_FIELDS` are written). With `loaded`, a
  value changed meanwhile in the minute's form is reported as a conflict next to the grades', in words
  (`_ems_value_text`), and nothing is written (issue #917).
- **The outcome counts follow the grades:** whenever `apply_grade_changes()` writes grades (the tutors'
  view or a session's grid), the counts of those students' lines in the round's board minutes not yet
  approved are recomputed (`_ems_count_outcomes()`, sudo: a subject's teacher does not write the
  tutor's minute), so the summary matches the grades shown. Only the counts: the decision is proposed
  again only by "Update the outcomes from the grades", which replaces the tutor's choice. That button
  checks the write access explicitly, since it may now find nothing to change.

Cost, measured on the dev database (`odoo shell`, a minute of 22 students): reading the 22 lines with
both rights takes 59 ms cold (54 queries) and 12.7 ms warm (15 queries); updating the counts after
applying grades, 6 queries whatever the number of students (6.2 ms cold for one student's 13 grades,
8.1 ms for the group's 290; 2.5-4 ms warm), plus one write per line whose figures changed.

## The evaluation analyses (issue #917)

`models/quality/minute_board_analysis.py`. While some analysis of the board's sessions is missing, the
minute shows an alert listing them (computed live) and **Send for approval** raises that list instead
of sending. The Head of Studies in the tutor's chain and the administrator get **Send anyway**, even if
they do not write the minute; the copy then says what is pending. Refreshing the copy only touches its
own read-only lines, never what the tutor writes. A minute created before this feature gets its copy
the first time an analysis of its group is saved or it is sent, so no migration is needed.

The lines are never written by hand, but whoever may write a session's analysis (`can_edit_analysis`:
the group's tutor and their chain, and the administrator; the subject's teachers only until the
evaluation reaches the board, issue #951) writes it from the
minute (issue #959): the `ems_board_analysis` widget (`board_analysis_field.js`) turns a click on a
line whose `can_edit` is set (non-stored, per user: that right, while the minute is a draft or in the
meeting) into `action_open_analysis`, which opens the session's own analysis dialog
(`view_grade_subject_analysis_form`, with its check against overwriting a co-teacher's text). The
minute is saved first and read again when the dialog closes, so the copy written by the session's
`write()` shows at once. Anybody else gets Odoo's read-only dialog of the line.

## Nothing is written before the session starts

While a current board minute, once filled, is a draft (its session not started), the board and its evaluation are read only for
everybody but an administrator: the tutor and the chain of command above them included. The grades are the
exception for the Head of Studies and the Deputy, who correct any grade not published yet (issue #977). The call (date, place, room,
convened people, guests, items to discuss) stays editable.

- `ems.minute.board_content_locked` (non-stored, per user) drives the views; `_ems_check_board_started()` refuses on
  the server: writes of `BOARD_CONTENT_FIELDS` on the minute, `write()` of the lines flagged `_ems_board_content`
  (students, difficulties, sections, agreement reviews, pending topics) and "Update the outcomes from the grades".
  EMS's own writes run with `sudo` and pass.
- The evaluation follows it: `ems.grade_subject.can_edit` and `can_edit_analysis` are `False` for the tutor scope in a
  `board` session whose minute is a draft (`_ems_unstarted_boards()`, one search per batch), the tutor of a repeater
  edits another group's lines only once the student's own board has started, and `get_evaluation_view` returns the
  students' view read only.
- The board's bar says so next to "Start the session"; starting it reads the screen again.

## The course a board minute belongs to (issue #947)

A group keeps its minutes from one course to the next, while its grade sessions are new each course.
A board minute belongs to the centre's current course at the moment it is created
(`_ems_board_course`; the calendar's only while the centre has set none) and keeps it whatever date
the meeting is moved to: a September board held before the course transition is still the old
course's. `board_is_current` (non-stored, searchable) is what every search of an evaluation's minute
uses: creating it, the sessions' own lookups (`_ems_board_minutes`, `_ems_board_sessions`), the
tutors' view, the comments for the family on the portal and the grades' PDF, the outcome counts and
the term of the statistics. An earlier course's minute has no sessions: nothing recounts, freezes or
asks for analyses on it.

## The board session and the minute following the evaluation (issue #949)

`models/quality/minute_board_session.py`, `static/src/js/backend/board_stepper.js`.

```mermaid
stateDiagram-v2
    direction LR
    board: Evaluation in the board<br/>minute draft / meeting
    ready: Ready to publish<br/>minute to approve
    published: Published<br/>minute approved
    board --> ready: "Finish the session" or "Modify evaluation"<br/>draft emailed
    ready --> published: "Modify evaluation"<br/>approved PDF emailed
    published --> ready: approval taken back, no email
    ready --> board: back to the meeting, no email
```

**Header** (`BoardStepper`, the same on both screens, shown once the evaluation has a minute and is no longer open: `ems_board_session_data` returns False while any subject is, so a reopened evaluation keeps its minute but offers no steps):

| Control | Shown to | Does |
|---|---|---|
| Start the session | whoever writes the minute, while it is a draft | `action_board_start_session`: dates the meeting now and starts it |
| By student / Whole group | anyone who reads the minute | switches screen, saving first; replaces the current action |
| Finish the session | whoever writes the minute, while it is in the meeting and the evaluation in the board | `action_board_finish_session` |

"Whole group" is `view_minute_board_group_form`, a primary view inheriting the minute's form without
the actions, the students, the signatures and the chatter. Reloading the browser there opens the
minute's ordinary form. It saves on
its own like the minute's page (issue #1022): `ems_board_group_form` extends the minute's form
controller, so the same pauses and the same care for the cursor apply (see
[quality_overview.md](quality_overview.md)), and it tells the screen how the save goes through the
`leaveGuard` they share, which draws it in the bar.

**Students seen:** while the session is held, the student shown in the tutors' view is marked
(`ems.minute.board.student.reviewed`, `ems_mark_seen`, whoever writes the minute) and the header counts
them. Only the students the view lists count (those with a subject in the evaluation's sessions).

**Finishing** requires every session of the evaluation in the board, every student seen and no missing
analysis (the Head or Deputy Head of Studies of the tutor's chain and the administrator may force the
last two, `_ems_board_user_may_force`). It stores the real duration (the room's reservation does not follow) and writes the sessions with sudo, after those checks:
`ems.grade_subject.write()` lets a sudo write change the managed fields.

**What the 3rd evaluation lacks** (issue #936): the finish dialog also names the grades missing or orientative,
one line per group with the count and the modules (`closing_gaps` of `ems_board_step_data()`, from the same
`ems.grade_outcome_line._ems_closing_gap_lines()` as "Modify evaluation"). It stops nothing, whoever finishes.
It covers the group's sessions and the modules its students (`tutorship_group_id`) take with another group,
on that group's line, and is read with the user's own record rules: a tutor sees their students' grades there, not
the other group's students. What is pending on screen is saved before asking, so a grade just typed is not
said to be missing. It is only computed when finishing, not on every load of the screen. It offers no link: the list
opens sessions, which a tutor cannot edit from the board on, and the students' view already shows each cell.

**Reinforcement groups** (issue #1019) have no board, so their sessions follow those of their
students' main groups (`ems.grade_subject._ems_reinforcement_follow`, from `write()`): they move to
*Ready to publish* once every main group of their students with a session of that round has, and go
back to *Evaluation board* when one of them is reopened. Only crossing that step counts: "Modify
evaluation", which moves a main group and its reinforcement groups together, is not undone.

**With the tutor away** (issue #957), whoever acts as tutor (`tutor_scope_user_ids`: the Department or
Seminar Chief, the Head or Deputy Head of Studies above them and the Director; plus the administrator)
gets the same students' view and steps: the record rules, `can_edit`, the minute's write rules and the
forced finish all go by that scope. A Head of Studies outside that chain closes a stuck board from
"Modify evaluation", and the minute follows.

**3rd evaluation and second sitting:** the tutors' view offers, under the student's data, "Update the
outcomes from the grades" (the minute's own action, after a confirmation, since it replaces the chosen
decisions) and the line's enrollment proposal button, with the same conditions as the minute's table.

**Following the evaluation** (`ems.grade_subject.write()`, whatever moves the state):

- To ready to publish: `_ems_board_submit()` closes the NFC attendance and sends the minute for
  approval, even one never started; the draft email is a job.
- To published: one job per minute (`_ems_board_approve`), which approves as whoever published. A
  minute that cannot be approved says why in a note; the grades stay published.
- Backwards: `action_reopen` and `action_back_to_meeting`.

Board minutes give no "Approve the minute" task, and while the evaluation is open or in the board the
minute offers neither "Send for approval" nor "Send anyway" (`board_sessions_state`).

Cost (estimated: the development database has no grade sessions): opening the tutors' view adds one
RPC of a constant handful of queries (sessions of one group and round, their minute, its state),
independent of the number of students; a state change adds two queries to find the minutes of every
session moved, plus the work of each minute, whose PDF and emails run in the background.

## Access

The two line models are read and written by teachers, the secretary, the quality administrator and the
academic administrator; only the two administrators create or delete them (developer, 2026-11-30): EMS
fills the four difficulty areas and the group's students when it creates the minute (with sudo), and the
lists offer neither "add" nor "delete". Beyond that, each line follows its minute, as every line of a
minute does (`ems.minute.line.mixin`, see [quality_overview.md](quality_overview.md)): read by whoever
reads the minute, written by whoever may write it.

Whoever reads the minute without writing it (a teacher who only attends the board) gets the board's
sections read-only and no "Update the outcomes from the grades" button (`ems.minute.can_edit_board`,
the minute's own write rules).

## Cost

Measured on the dev database (odoo shell, a group of 14 students): creating the minute takes 0.34 s,
of which the absences query 16 ms; refreshing the outcomes, 8 ms.

The decisions (issue #881), measured cold on the same group's minute set to the extraordinary round: the
failed modules of its 14 students, 17.3 ms; setting a decision on every line, recommended
modules included, 18.3 ms; the options of the 14 lines, 15.7 ms; the final decisions of 14 students,
5.6 ms (one search); the transition's mismatch check over a study scope of 1,153 students, 29.9 ms,
incoming enrollments index included.

## Changes after the draft (issue #958)

`minute_board_changes.py` keeps `board_draft_snapshot` (Json) when the minute is submitted: the round's grades of its students in any group's sessions, what the board wrote on each student, and a fingerprint of the statistics, difficulties, sections, agreements and pending topics. `_ems_changes_since_draft()` compares it with the present, and the approved minute's email (`ems.minute_approved_email`) lists the differences: grades and decisions with the old and new value, comments and the other blocks only as modified. A minute with no snapshot, or with no changes, is sent as before.

## Approval

A board minute is approved by publishing its grades (`_ems_board_approve`). While its evaluation is not published, `can_approve` is false and `action_approve` refuses for everybody but the academic administrator (`_ems_user_may_approve_now`, issue #958). Once published, if it could not be approved by itself, its approver and their chain approve it by hand.

## Moved by its evaluation (issue #958)

For everybody but the academic administrator, a current board minute's call, meeting, sending for approval, draft, way back and deletion are refused (`board_flow_locked`, `_ems_check_board_flow`; the board's own steps pass the `ems_board_flow` context, jobs run as superuser). The flags are compared with `server_flag()`, so a client sending them in its own context lifts nothing; `ems_skip_analysis_check` the same. The same goes for writing its date and room (`start_datetime`, `space_id`: read only in the form, and `write()` refuses them): they are part of the call, so only "Modify evaluation" changes them, besides the session's start stamping its own time. Each board is dated, and its call sent, when the evaluation is created (see [Creation](#creation-scheduled-then-filled-issue-976)). "Modify evaluation" lists the boards not started yet (`ems.grade_evaluation_state_wizard.meeting`, `_ems_boards_to_schedule`): with the target state unchanged, all of them with their date and room, to move them; when moving to the board, only those with no date.
