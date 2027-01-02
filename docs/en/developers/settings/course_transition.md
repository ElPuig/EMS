# Technical Reference: `ems.course_transition` and `ems.course_data_mixin`

## Overview

The [course transition wizard](course_transition_wizard.md) decides **what** the transition does: it previews it, checks it and holds the steps that apply it. This page is about **how** an approved preview is run (issue #1100): in the background, as a chain of queue jobs, and with last year's records hidden at once and deleted afterwards.

It exists because of the limits of a request. Production runs Odoo with workers and no `limit_*` line, so the defaults apply: 60 s of processor and 120 s in all per request, queue jobs included, since `queue_job` launches each one as a request to the same workers. A whole-centre transition took between four minutes and over an hour and a half.

**Module files:** `models/settings/course_transition.py`, `models/shared/course_data_mixin.py`, `models/settings/course_transition_wizard.py`, `views/settings/course_transition_wizard.xml`, `static/src/js/backend/course_transition_form.js`, `data/main/ir.cron-course_transition.csv`, `tests/test_course_transition_run.py`

```mermaid
erDiagram
    EMS_COURSE_TRANSITION }o--|| EMS_COURSE : "source_course_id / target_course_id"
    EMS_COURSE_TRANSITION }o--o{ EMS_STUDY : "study_ids"
    EMS_COURSE_TRANSITION }o--|| RES_USERS : "user_id (who launched it)"
    COURSE_DATA }o--|| EMS_COURSE : "course_id"
    COURSE_DATA }o--o| EMS_COURSE_TRANSITION : "pending_deletion_id"
```

## The steps of a run

```mermaid
stateDiagram-v2
    [*] --> preparing : wizard.action_apply() launches it
    preparing --> preparing : a batch more marked
    preparing --> applying : everything marked
    applying --> cleaning : one transaction, the new course has started
    preparing --> failed
    applying --> failed : nothing has been changed
    cleaning --> cleaning : a batch more
    cleaning --> done
```

| State | What a job does | Seen by the centre |
|---|---|---|
| `preparing` | `_mark_batch()` sets `pending_deletion_id` on what the run will delete, 4 s per job | Nothing: a mark means nothing until its run is applied |
| `applying` | `_apply()` checks the preview again and runs `wizard._apply_transition()`, all in **one transaction** | At the commit: the new course, with last year's records gone for everybody |
| `cleaning` | First `_retire_batch()` (portal access and archiving of the graduates who leave), then `_delete_batch()`, 10 s per job | Nothing: those records do not exist for anybody |

- **The jobs of a run chain themselves**: each one enqueues the next (`_schedule()`, priority 50, so notices keep going out between them). `SELECT ... FOR UPDATE NOWAIT` on the run keeps two jobs of the same run from working at once.
- **Everything runs as whoever launched it** (`_in_launcher_env()`), with their rights and language.
- **Only one at a time.** `action_apply()` refuses a second launch while one is `preparing` or `applying`, "Set up the next course" opens the run in progress instead of the wizard, and a partial unique index (`ems_course_transition_one_starting`) backs both. While one is `cleaning` another group of studies can be launched.
- **Checked twice.** The wizard's four checks (see "Only the preview that is on screen is applied" in the wizard's page) run on launching and again at the start of `_apply()`, where the lock of the studies is also taken. `preview` keeps the approved lines and counters, because the wizard, a transient record, may have been vacuumed by then.
- **Notices only to whoever launched it** (`_notify()`), immediately, as they are waiting for it: applied, not applied, graduates to review or a deletion that keeps failing. Nobody else gets anything. `notify_author` is needed because the run works as that same user, and Odoo does not notify users of their own actions.

### Interruptions

| What happens | Result |
|---|---|
| A deploy, a restart or a killed worker during a job | Its transaction is rolled back; the queue's runner launches the job again and the run goes on with the same batch |
| `_apply()` refuses or fails | The savepoint is undone, the run ends as `failed` with the reason and its launcher is told. Its marks are worth nothing and the next run takes them over |
| Somebody is writing the same records | PostgreSQL's concurrency error goes up and the queue tries the job again |
| The job is no longer in the queue (failed for good, cancelled) | `_cron_resume()`, every 10 minutes: a run still `preparing` or `cleaning` goes on, one left in `applying` ends as `failed`. None stays "running" for ever |
| The queue is busy or nothing runs it | The job waits. After a minute its screen says so, and since when (`_waiting_since()`), instead of a counter that does not move |

## `ems.course_data_mixin`: the records the transition deletes

For those models **only**. Any other deletion (a withdrawal, a button, an archived teacher) is a plain `unlink()`, as ever.

| Model | Deleted because of (`_ems_transition_scope`) | Course taken from (`_ems_course_from`) |
|---|---|---|
| `ems.enrollment` | its student or its group is in scope | its student or its group |
| `ems.enrollment.slot` | goes with its enrollment | the enrollment |
| `ems.grade_evaluation` | left without sessions (`_ems_sync()`) | its group |
| `ems.grade_subject` | its group is in scope | its group |
| `ems.grade_subject_line`, `ems.grade_outcome_line` | the student is in scope, or goes with its session | the session |
| `ems.grade_claim`, `ems.grade_change_request` and its lines | go with what they hang from | the session, the request |
| `ems.attendance_session_line` | its student is in scope | its student |
| `ems.attendance_issue_student` | its student is in scope | its student |
| `ems.attendance_issue_status` | goes with the roll-call line or the student's issue | the roll-call line |
| `ems.attendance_issue_tutor` | no student left in it (`_ems_mark_left_empty()`) | its tutor |
| `ems.ex_officio_withdrawal.review` | goes with its roll-call line | the roll-call line |

Where the model has an `active` field only the active records are deleted, as before: an archived roll-call line (a student taken off the list) stays.

What hangs from a marked record by a cascading `Many2one` is marked too, whatever its own scope (`_parents()`).

### The course

`course_id` is required, set by the server on `create()` and not writable by users. It is **part of every unique constraint** of these models, so next course's record never clashes with the one still waiting to be deleted:

- `ems.enrollment`: student, group, subject and course.
- `ems.grade_subject`: group, subject, round and course.
- `ems.grade_evaluation`: group, round and course.
- The rest hang from one of those.

While the centre moves by groups of studies, a record of an already transitioned study belongs to the **incoming** course although the centre's current course is still the outgoing one (`_ems_courses_of()`). On upgrading, `_init_column()` gives the existing rows their course as the default of the new column, which PostgreSQL does without rewriting the table.

### The mark

A record is gone once its `pending_deletion_id` points at an **applied** run. That single condition (`_ems_not_deleted_sql()`) is added in:

- `_where_calc()`, which every search, count, group, relation, domain across a relation and field read of Odoo goes through, `sudo()` and administrators included;
- `exists()`, which is SQL of its own.

So reading a hidden record raises Odoo's "record does not exist or has been deleted", and so does writing or deleting it. It is not the `active` field: the "Archived" filter shows those, and on a roll-call line it means that the student was taken off the list.

**SQL written by hand has to add `_ems_not_deleted_sql(alias)` itself.** The places that do: `ems.ex_officio_withdrawal._ems_absence_runs()` and `ems.minute`'s `_ems_board_absences()`.

In the same transaction `_detach()` empties what would keep pointing at a hidden record from outside (the `set null` `Many2one`s and the `Many2many` tables) and removes its tasks and unread notices, and `_ems_unlink_or_mark()` marks a parent that somebody deletes while it still has hidden children, since the database would refuse.

### Adding a model the transition deletes

1. `_inherit` the mixin and declare `_ems_transition_scope` (only if it is not deleted with its parent) and `_ems_course_from`.
2. Put `course_id` in its unique constraints, or hang it from a model that has it.
3. Give an index to every `Many2one` that points at it (issue #1099).

`tests/test_course_transition_run.py` goes through every model of the mixin: nothing marked can be reached by any route, and a unique constraint without the course fails. `test_nothing_is_seen_by_any_role_while_it_is_being_deleted` stops the deletion half way and checks screens, reports, the portal, counts and RPC as each role.

## Access control

| Group | Runs | Notes |
|---|---|---|
| `ems.group_academic_admin` | Read | Settings → EMS Management → "Course transitions launched" lists them; launching is the wizard's |
| Everybody else | None | |

Nobody creates, edits or deletes a run by RPC: only the server does. `preview`, `cursor`, `job_uuid`, `graduates_to_retire` and the mark are `NO_ACCESS` fields.

## Measured cost

The whole centre in one run (12 studies, 1,145 students, some 100 teachers), on copies of a real installation at the two scales of [`data_growth.md`](../shared/data_growth.md), one job at a time:

| | Realistic (383,000 roll-call lines) | Pessimistic (2.7 million) |
|---|---:|---:|
| Before issue #1099, one request | over 1 h 30 min | - |
| Before issue #1100, one request: total / processor | 220 / 119 s | 622 / 251 s |
| Launching | 0.15 s | 0.15 s |
| `preparing` | 4 jobs, the longest 4.1 s | 23 jobs, the longest 4.3 s |
| `applying`, one job: total / processor | **35.7 / 21.3 s** | **52.9 / 27.5 s** |
| `cleaning` | 8 jobs, the longest 11.8 s | 23 jobs, the longest 11.6 s |
| Records deleted | 561,000 | 3.4 million |
| Peak memory | 303 MB | 320 MB |

(The pessimistic copy has every last-year student, 409, graduating and leaving.) Production is some 15% slower than the machine measured. Against 120 s and 60 s, `applying` keeps twice what it needs in the pessimistic case. It grows with the students, teachers and enrollments in scope and not with the courses stored, so if it ever came close, running the transition by groups of studies divides it. Going over a limit does no harm: the transaction is undone and the run ends as "Not applied".

Hiding the records costs the rest of EMS nothing that can be noticed. A roll-call of some 23 students, taken by its teacher over the pessimistic copy (median of 45, before / with the mixin): opening the list of classes 853 / 851 ms, starting the roll-call 722 / 690 ms, marking a student 90 / 90 ms, reading its lines 4 / 4 ms. Starting it would have been 50% slower, because looking for the previous period of the same class read every line of the history of its students: `_previous_period()` now looks at the students only in that day's few sessions.

Interruptions were checked end to end on a copy with the scale of the whole centre (561,000 records), launched from the screen, with an Odoo process like production's (6 workers, no limits set, the real runner and cron). Every run ended with the same data as an uninterrupted one (128 s) and one notice:

| Interruption | Goes on by itself |
|---|---|
| The job's worker killed (`kill -9`) while `preparing` / `applying` / `cleaning` | 58 / 45 / 57 s later: the runner looks for dead jobs once a minute at most |
| Odoo stopped and started, as a deploy does, in each step | 5 s after it is up. The stop waits for the job under way (3 / 22 / 10 s), which is then finished and not repeated; systemd allows 90 s |
| Every process killed at once while `applying` / `cleaning` | 5 s after it is up |
| The runner stopped for 150 s | As soon as it is back |
| The job cancelled while `preparing` / `cleaning` | `_cron_resume()`, within its 10 minutes |
| The job cancelled while `applying` | Ends as `failed` within those 10 minutes, with nothing changed and its launcher told |
