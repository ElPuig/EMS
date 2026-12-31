# Technical Reference: Uncovered Classes and Guard Duties

## Overview

When a teacher is away and nobody covers one of their classes, or a guard duty that needs somebody
(WC, break...), EMS tells the people their area chose (issue #1030). Whether a class or duty still
needs somebody is the [guard duty board](guard_duty_board.md)'s own answer; this feature adds only who
is told, when, and that it happens once.

**Module files:** `models/attendance/uncovered_duty.py` (the warning model, the settings fields of
`hr.department` and the recipients of an `hr.employee`), `ems.course._get_uncovered_duties()` and
`_is_board_row_resolved()` (`models/attendance/guard_duty_board.py`),
`models/shared/guard_board_notifier.py` (the trigger), `models/settings/uncovered_duty_settings.py` +
`views/settings/uncovered_duty_settings.xml` (the settings dialog),
`data/main/ir.cron-uncovered_duty.csv`.

```mermaid
flowchart TD
    A["A change the board shows: absence, detected absence,<br/>cover, timetable change told to the families"] -->|"ems.guard_board_notifier"| B["_ems_schedule_check()<br/>one ir.cron.trigger, 5 minutes later"]
    C["Every 15 minutes"] --> D
    B --> D["_cron_ems_uncovered_duties()"]
    D --> E["_get_uncovered_duties(today)<br/>_get_uncovered_duties(next school day)"]
    E --> F{"Already told,<br/>or over?"}
    F -->|yes| G[Nothing]
    F -->|"no, today"| H["_ems_warn_now()<br/>one message per person, at once"]
    F -->|"no, next school day"| I["ems.info_notice<br/>in their daily summary"]
    E --> J["Warnings no longer uncovered are deleted,<br/>with their notice if not sent yet"]
```

## Which duties

`ems.course._get_uncovered_duties(day)` returns the rows of the absences table of both shifts whose
`resolved` is false. `resolved` (`_is_board_row_resolved()`) is the one rule for "nobody else is
needed": a co-teacher is in the class, guards cover all of it, the families were told the students can
stay at home, or an internal arrangement is in effect. The screen and the PDF strike a row out with the
same value.

- A partly covered class is reported with the part still missing (`periods`).
- An arrangement waiting for its notice resolves nothing yet, as on the board.
- An absence requested but not approved, and a detected one, count: the board plans around them too.
- **A teacher who has just not checked in does not count** (`known_only=True`). The board shows them,
  but on five ordinary days of the development data 20 to 31 lessons a day started without the
  teacher's check-in, against a handful of real absences: nearly all were in class and forgot. A missed
  check-in that becomes a detected absence does count.
- `known_only` also leaves out the board's pending actions and arrangement plans, which nobody would
  read.
- Weekends and public holidays have none. Today's stop counting once their time has passed.

## Who is told

`hr.employee._ems_uncovered_duty_users()`, on the teacher whose absence the row comes from (for a lesson
an arrangement moved away, the original one: `_original_absent()`). Their area is `_ems_area()`, so
the area their management is transferred to counts, and it says who is told:

| Field on the area (`hr.department`) | Who | Default |
|---|---|---|
| `ems_uncovered_warn_manager` | The area's manager (Head of Studies or Deputy Head of Studies) | On when the area's manager holds either position |
| `ems_uncovered_warn_chiefs` | The Department Chief and the Seminar Chief of the teacher's own department | On only when the area's manager is a Deputy Head of Studies |

- The defaults are a stored, editable compute on `is_top_level` and `top_level_role`, so they reach both a
  new installation and an upgraded one without a migration. Changing the position sets both again.
- Both off: nobody is told in that area.
- The absent teacher is never told about their own absence. If that leaves nobody (the Head of Studies
  is the one away), the Director is told instead.
- Only active internal users with `ems.group_teacher`, who can open the board.

## When

- **Today:** at once (`_ems_warn_now`), all of a person's duties in one `message_notify()`, by email or in
  their EMS inbox as they prefer. Not in the daily summary on purpose: it would arrive too late to send
  somebody. Never before 7:00 (`FIRST_WARNING_HOUR`). It lists the soonest 30 (`MAX_LISTED`) and counts the rest,
  which are on the board: with dozens of teachers away a Head of Studies may have more than two hundred.
- **The next school day** (`_ems_next_school_day()`, skipping weekends and holidays): the
  [daily summary](../shared/daily_summary.md), one notice per absent teacher with all their duties not covered yet (`hr.employee.public`: the summary
  links it, and the web client cannot open `hr.employee` for a chief who is no HR user). It is rewritten when one
  of them is covered or added. If the day comes before the summary took it, the notice is
  withdrawn and the person is told at once.
- Further ahead: nothing yet.

The scheduled action (`ems.ir_cron_uncovered_duties`) runs every 15 minutes, for whatever changes
without passing through the notifier (a timetable, a holiday). Every model that uses
`ems.guard_board_notifier` also asks for a check 5 minutes after a change (`CHECK_DELAY`), one for any number
of changes, so the planner has time to send the guards first. `_guard_board_affects_cover = False` opts
a model out (`hr.attendance`: a check-in leaves nothing uncovered here).

## `ems.uncovered_duty_warning`

One row per person and uncovered duty, kept only while it is still uncovered: it is what stops a second
warning. Once the duty is covered or over, or the person is no longer one to tell, the row is deleted,
with its notice if the summary had not taken it and no other uncovered duty is in it. If the guard is then released, they are told again.

| Field | Description |
|---|---|
| `user_id` | Who is told |
| `date`, `hour_from`, `hour_to` | The board row's day and period |
| `absent_employee_id`, `group_id` / `duty_id` | The absent teacher, and the class or guard duty |
| `notice_id` | The `ems.info_notice` of the daily summary, shared by that teacher's duties of the day; empty when told at once |

Neither native mechanism fits: a `mail.activity` needs a record to hang from (a duty is a computed board
row, not a record) and would leave a pending task with every chief when any one of them solves it; an
`ir.cron` with no memory would tell them again on every run.

A failure while telling one person is logged, rolled back alone and tried again on the next run.

## Cost

Two board days (four shifts) per run. **The number of queries does not depend on how many teachers are away, how many
of their duties are covered, nor on the history kept**; only on how many different people are told (about 15 queries
each, on the run that tells them). `test_queries_do_not_grow_with_the_absences` fails if that stops being true.
Measured on the development data (108 teachers with lessons both days), with every absence covering both days and up to
the whole staff away:

| Teachers away | Uncovered duties | First run (tells them) | Nothing new | All covered by guards | Peak memory (nothing new) |
|---|---|---|---|---|---|
| 6 | 31 | 0.83 s, 282 queries | 0.23 s, 193 | 0.24 s, 198 | 3.5 MB |
| 30 | 184 | 0.41 s, 315 | 0.32 s, 197 | 0.30 s, 198 | 4.3 MB |
| 60 | 409 | 0.57 s, 349 | 0.28 s, 197 | 0.39 s, 198 | 4.9 MB |
| 108 (everybody) | 776 | 0.60 s, 351 | 0.40 s, 199 | 0.53 s, 204 | 7.1 MB |

Ten more courses of absences, covers and unresolved detected absences change nothing: each is read by its date. What
keeps it so:

- The board looks each cell and row up in the day's covers by group and by absent teacher (`by_group`, `by_absent`,
  `moves`), and checks which covers are no longer needed with data read once (`_load_covers_needed()`). Without
  `actions` (`known_only`) that check is not made at all.
- Only the detected absences of the day are read, however many nobody resolved. `hr.attendance.check_in` has an index.
- Recipients are worked out for all the absent teachers together, and warnings and notices created together.
- The table of warnings never holds more than what is uncovered on those two days, and `notice_id` is indexed: the
  daily summary deletes old notices.
- Runs never overlap: Odoo locks the scheduled action's row while it runs, and any number of changes on the board ask
  for a single run (`_ems_schedule_check()`).

## Access control

| Who | What |
|---|---|
| Administrators (`base.group_system`, who enter Settings) | Choose who is told in each area: **Settings > EMS > Guard Duty Board Settings > Who is warned in each area** (`ems.uncovered_duty_settings`, a dialog that writes only these two fields). The fields carry the same group, so no other role can read or write them on the department |
| `base.group_system` | Read `ems.uncovered_duty_warning` |
| Everybody else | Nothing; whoever is told reads the board with their own rights |

## Related docs

- [Guard Duty Schedule Board](guard_duty_board.md)
- [Daily summary](../shared/daily_summary.md)
- [Staff absences](../employees/absence.md): the warning before an absence starts (issue #819) is another one, sent
  whether or not its classes are covered
