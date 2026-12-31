# Technical Reference: `ems.attendance_session_header` / `ems.attendance_session_line`

## Overview

The two models behind the daily roll-call: **`ems.attendance_session_header`** is one
concrete occurrence of an [`ems.attendance_schedule`](attendance_schedule.md) slot on a
given date (e.g. "Maths, group A, Monday 9:00–10:00, on 2026-03-02"); **`ems.attendance_session_line`**
is one row per student within that session, holding their `status_id`
([`ems.attendance_status`](attendance_status.md)) for that day.

**Module file:** `models/attendance/attendance_session.py` (`EmsAttendanceSessionHeader`, `EmsAttendanceSessionLine`)

---

## Session header: fields

Almost every field is derived from `attendance_schedule_id` → its `attendance_template_id`:

| Field | Source |
|-------|--------|
| `weekday` | `attendance_schedule_id`'s own field |
| `start_time`/`end_time`/`time_range` | When the class was held: the schedule line's own hours, or those an internal arrangement gave it that day (`_compute_hours()`, see [Classes an arrangement moved](#classes-an-arrangement-moved-issue-661)) |
| `start_date`/`end_date` | `date` (this session's actual day) combined with the hours above, timezone-converted |
| `moved_from` | The line's usual `time_range` when the class was held at another time, else `False` (non-stored) |
| `class_label` | The schedule line's label at the time the class was held (non-stored); `display_name` starts with it |
| `group_ids`/`subject_id`/`space_id`/`study_ids`/`template_teacher_ids` | plain `related=` fields (e.g. `related="attendance_schedule_id.attendance_template_id.study_ids"`), `store=True` — genuine ORM `related` fields, not hand-written compute methods, so they need no `sudo()` of their own (Odoo's `related` resolution already runs with the necessary access) |
| `level_id` | **Not related to the template** — computed straight from `group_ids[:1].level_id` (`@api.depends("group_ids.level_id")`), since `ems.attendance_template` no longer has its own `level_id` (removed 2026-08-05, see [`attendance_template.md`](attendance_template.md)) |
| `session_teacher_id` | **Not derived** — who actually ran *this* session, defaults to the acting user's own `hr.employee`, but stays independent of the template's teacher set (covers substitution/guard-duty sessions) |
| `mode` | `scheduled` (normal roll-call) / `guard` (a substitute covering someone else's slot) / `manual` (ad-hoc, no schedule tie) |

`study_ids` (like `group_ids`/`template_teacher_ids` below) is a `Many2many`, so its `related`
field needs an explicit `relation`/`column1`/`column2` — Odoo doesn't auto-derive one for a
`related` M2M the way it would for a compute-based one (see the session-line note below).
`ems.attendance_session_line.study_ids` in turn is `related="attendance_session_id.study_ids"`,
one hop further down.

`_sql_constraints`: `UNIQUE(date, attendance_schedule_id)` — the actual concurrency guard
against two teachers creating the same day's session twice; `create()` catches the resulting
`IntegrityError` and re-raises as a friendly `ValidationError`.

`_check_class_taken_once` (`@api.constrains('date', 'attendance_schedule_id')`) — one roll-call per
class and day, whichever schedule line it hangs from. A line that already has sessions is never
edited when its room changes: the sync archives it and creates a copy with the same template,
weekday and hours (`ems.attendance_mixin._write_or_new_version`), which the `UNIQUE` above can't
tell apart from the original. Without this check, a teacher consulting a day taken before the
change could start a second session of the same class, counting it twice in every student's
attendance and absence rate (issue #699). A session is rejected when another session of the same
date and template overlaps its hours (consecutive hours of the same template are different
classes, a continuation). It checks every session of the day, under `sudo()` and with
`active_test=False` (the other session may be another teacher's, on an archived line), through
`_taken_time_slots(date)` + `_is_slot_taken(taken, schedule)`, shared with the selector below.
The hours compared are the schedule lines' own, never the session's: a class is told apart by its
place in the timetable, whatever time an arrangement gave it that day.

---

## `_auto_populate_lines`: continuation vs. fresh roll-call

```mermaid
flowchart TD
    A["create() with no lines yet\n(ORM creation — onchange never fires outside a form)"] --> B["_auto_populate_lines()"]
    B --> C["_previous_period(): the last OTHER session today\nending by this one's start, same subject + topic,\nsharing a template teacher and a student\n(any template)"]
    C --> D{"found?"}
    D -- yes --> E["CONTINUATION: one line per\nprevious session's line\n_setup_next_session_line_data()"]
    D -- no --> F["FRESH: one line per\ntemplate.student_ids\n_setup_new_line_data() — default 'attended'"]
    E --> G["justified -> miss\ndelayed -> attended\nelse -> carried as-is"]
    F --> H
    G --> H["for each line: check active\nprevisions/justifications\n(get_current_justification_by_student)\n— a matching prevision overrides the default"]
    H --> I["ems.attendance_session_line.create(...)"]
```

The continuation logic exists because a subject often spans two consecutive periods on the
same day (e.g. two back-to-back 55-minute slots) — a student marked `delayed` in the first
period is presumed to have arrived by the second (`attended`), while a `justified` absence
in the first carries forward as an unconfirmed `miss` in the second (not automatically
re-justified — the justification's own date range decides that, via the prevision check
below).

The previous period is looked up by class, not by template (`_previous_period()`, issue #908): the
same subject and topic, taught by at least one of this slot's template teachers, to at least one of
its students (removed lines included, `active_test=False`). A template's teachers are part of its
identity, so a first period co-taught by A and B and a second one taught by A alone are two
templates, yet the same class for the students. Requiring a shared student rather than a shared
group keeps a split into a reinforcement group continuous, while two different groups of the same
subject and teacher never continue each other. Only sessions ending by this one's start count, so a
later period taken first is skipped. Only sessions the user may read count; whether they teach the
class does not, so a guard who takes both hours of a double period continues it too.
`create_scheduled_session()` uses the same method for the
`is_continuation` banner. One indexed query per session created (~5 ms measured on this box's
5,893 sessions).

**`ems.attendance_justification.get_current_justification_by_student(start_date, end_date)`**
returns the justification covering each student over the session's period, as a dict keyed by
student id: built once per session, then looked up per line (a justification can cover many
students, issue #795). It searches with `sudo()`: the teacher taking the roll-call usually can't
read the tutor's justification yet.
See [`attendance_justification.md`](attendance_justification.md).

---

## Notification pipeline (`create()` / `ems.attendance_session_line.write()`)

Every session `create()`, and every line `write()` (via `_update_notification()`), re-evaluates
whether the tutor/family need notifying:

```mermaid
flowchart TD
    A["line.status_id becomes notifiable\n(status_id.notifiable = True, e.g. 'miss')"] --> B["collect_issue_status_data()\nbuild {tutor: [{line, student, send_to}]}"]
    B --> C["create_notification_entries()"]
    C --> D["_get_or_create_issue_tutor (per day+tutor)\n-> _get_or_create_issue_student\n-> _get_or_create_issue_status"]
    D --> E["issue_tutor._schedule_tutor_report()\n(one pending job per tutor, with_delay/queue_job)"]
    D --> F["_schedule_family_assistance_notification\n(per issue_status, with_delay/queue_job)"]
    E --> G["ems.attendance_issue_tutor/_student/_status\n— models/attendance/attendance_issue.py"]
    F --> G
```

The `ems.attendance_issue*` data models this pipeline writes to are documented separately —
see [`attendance_issue.md`](attendance_issue.md) for `send_notification()`'s actual email
templates and the rectification flow.

`ems.attendance_session_line.write()` unconditionally calls `_update_notification()` after
every write, regardless of which fields changed — it re-derives the previous/new
notification state from `get_issue_tutor`/`get_issue_student`/`get_issue_status` each time,
so a write to an unrelated field (e.g. `notes`) is a cheap no-op there rather than a bug.

### Real bug found and fixed in this pass

`collect_issue_status_data()` built `send_to = [student_id.student_email]`
**unconditionally** — if a student has no `student_email` set (a real, unremarkable state:
e.g. a newly admitted student without a corporate email yet), that list contains `False`,
and the later `separator.join(send_to)` raised `TypeError: sequence item 0: expected str
instance, bool found`. This didn't just skip the notification — it crashed the *entire*
enclosing `write()`/`create()` call, meaning marking **any** such student's line as `miss`
(or creating a session that auto-populates one via the continuation logic) would fail
outright. Confirmed by a direct test before the fix (`test_continuation_session_justified_becomes_miss`,
which needs a `miss`-status line, failed with exactly this `TypeError`). Fixed by only
including `student_email` when it's actually set: `send_to = [student_id.student_email] if
student_id.student_email else []`.

---

## Automatic check-in of the session's teacher (`_auto_checkin_teacher()`)

`create()` also checks the session's teacher in (`hr.attendance` with `in_mode='auto_check_in'`)
as a side effect of taking attendance, driven by `res.company.auto_checkin_mode`:

| Mode | Check-in time |
|------|---------------|
| `disabled` (default) | No automatic check-in |
| `first` | The teacher's first working hour that weekday |
| `start` | The session's own start time |
| `current` | Now |

It only happens when all of these hold:

- the session's teacher is the user taking the roll-call (an admin starting a colleague's slot on
  their behalf never checks that colleague in);
- the session is for today, and the teacher has no attendance yet today;
- "now" falls inside one of the teacher's expected working intervals for today
  (`hr.attendance._is_within_working_hours()`, `models/employees/employee_autocheckout.py`, built on
  the same `_get_expected_intervals()` the auto-checkout uses, so approved absences are already
  subtracted). A teacher with no working schedule has none, so is never checked in automatically.
  Guard duty is inside the teacher's own schedule, and a substitute works on a copy of the absent
  teacher's schedule, so neither needs special-casing.

The check-in is capped at `fields.Datetime.now()` (naive UTC, no microseconds), never later.
Native `hr.employee.last_attendance_id` is a **stored** compute searching `check_in <= now` and
depending only on `attendance_ids`: a check-in even a fraction of a second in the future is left
out of it and never picked up afterwards, so the kiosk sees the teacher as checked out and tries a
second check-in instead of the check-out, which `hr.attendance._check_validity()` rejects
("hasn't checked out since..."). This is what `current` mode's microsecond-precision timestamps
used to cause, and what `start` mode could cause for a roll-call opened before the session starts.

Any failure creating the attendance is isolated in a savepoint and reported to academic admins
through an activity (`_notify_auto_checkin_failure()`): the roll-call itself is never blocked.

---

## `copy()` / `unlink()`

`copy()` is blocked outright (`UserError`) — a session is a historical record of a specific
day's roll-call, duplicating it makes no sense. `unlink()` cascades (native `ondelete` on the
lines/issue tables) and additionally calls `remove_if_empty()` on any `ems.attendance_issue_tutor`
for that date, cleaning up now-orphaned notification-tracking rows.

## Enlarged student photo on hover (`useAvatarZoom`, issue #538)

The roll-call row's 44px thumbnail (`image_128`) opens an enlarged, 132px copy (`image_512`, sharp
on HiDPI screens) with the student's name as a caption, after a 150ms hover delay (so sweeping the
mouse down the list doesn't flash one per row), and closes on mouse leave. A click/tap toggles it,
for touch screens with no hover. It is a reusable hook, `useAvatarZoom()`
(`static/src/js/backend/avatar_zoom.js`), not roll-call specific: it takes the partner as the
`[id, display_name]` many2one pair the widget already has.

It is rendered through Odoo's popover service (`usePopover`), not a CSS `transform: scale()` on the
thumbnail: the roll-call table lives inside `.ems-av-body { overflow-y: auto }` under a sticky
header (`z-index: 9`), which would clip the scaled image and hide it under the header on the first
rows. The popover is mounted in the webclient's overlay container, outside both. Odoo's own
popover animation is disabled; `avatar_zoom.css` animates the photo growing out of the thumbnail
(disabled under `prefers-reduced-motion`). Covered by the `ems_attendance_session_avatar_zoom`
tour (hover, leave, tap, tap again; teacher login).

## Order number and link to the student's form (issue #1042)

Each row of the roll-call starts with its position in the list (`.ems-av-order`), computed in the
template from the loop index: no field and no extra request. Only the students on the roll-call are
numbered. `_sortedLines()` always puts the removed (archived) ones last, so the numbers have no gaps
and the last one is the number of students expected in class; changing the sort, removing or restoring
someone renumbers the list.

The student's name links to their form in the students' action, in a new tab, through the helper shared
with the grade matrices (`static/src/js/backend/student_link.js`, issue #1012). The photo keeps its own
click, which enlarges it. Every teacher can read a student's form, so the link also works for a guard
teacher on a class that is not theirs. Covered by the `ems_attendance_session_continuation` (sorting),
`ems_attendance_session_remove_line` (removing and restoring) and `ems_attendance_session_guard` (link,
as a guard teacher) tours.

## Removing a student from the roll-call (`active`, issue #537)

A line can be removed from a session's roll-call when the student isn't required to attend it
(e.g. an exam only part of the group sits): it counts neither as attended nor as absent. This is
the line's own `active` field, not a status and not an `unlink()`, so it can be undone from the
same screen.

| Where | What removing a line (`active=False`) does |
|-------|--------------------------------------------|
| Reports | `search`/`read_group` skip archived records, so the line is out of every count and of `absence_rate`'s average with no extra code. |
| Notifications | `status_is_notificable()` returns `False` for an archived line, so `_update_notification()` handles removal like a switch to a non-notifiable status: a pending `ems.attendance_issue_status` is deleted (and its queue job cancelled), an already-sent one gets a rectification. Restoring the line with a notifiable status notifies again. |
| Rectification | `_get_or_create_issue_status()` reads the line with `browse()` (a `search()` would skip it) and leaves `attendance_status_id` empty for an archived line; `mail_attendance_issue_rectification` and the tutor's section of the [daily summary](../shared/daily_summary.md) render an empty status as "Not required to attend (removed from the roll-call)". |
| Continuation | `_auto_populate_lines()` reads the previous period's lines with `active_test=False` and copies each line's `active`, so a student removed from the first period of a double period stays removed (and restorable) in the second. A line the system removed for a reason (`not_expected_reason`, below) only carries over while the reason still applies. |
| Removed by the system (issue #644) | `not_expected_reason` (`withdrawal` today) says EMS removed the line itself, for a reason found by `res.partner._ems_not_expected_reasons()` when the session's lines are created (an [expected withdrawal](../contacts/withdrawal_expected.md)). `roll_call_label` then reads "Not required to attend: expected withdrawal", also shown under the name in the roll-call widget. A teacher restoring the line clears the reason (`write()`), so undoing the reason later never touches it. |
| Strikes | `write()` refuses to archive a line with `strike_ids` (`UserError`): a student with a strike was in class. |
| Roll-call widget | `_loadLines()` reads with `active_test: false`; archived rows sort last, greyed out (`ems-av-line--removed`) with their status/notes/strike buttons disabled, and a remove/restore button per row. The write goes through `_writeSessionLine()`, i.e. `write_guard_session_line()` in Guard mode, like any other line edit. |
| History form | Uses `all_attendance_session_line_ids`, a second One2many over the same lines declared with `context={'active_test': False}`, so archived lines are listed: last (`default_order="active desc, student_id asc"`), muted, the name struck through, and with `roll_call_label` ("Not required to attend", non-stored compute on `active`) in place of the status radio, hidden for them (issue #713): the status is kept only for a restore and counts nowhere. A view-level `context` isn't enough: the header's own read of `attendance_session_line_ids` already filters archived lines out before the sub-read. `attendance_session_line_ids` keeps Odoo's default filtering for every other caller. |

```mermaid
flowchart TD
    A["Teacher clicks remove\n(write active=False)"] --> B{"line has strikes?"}
    B -- yes --> X["UserError"]
    B -- no --> C["_update_notification()\nstatus_is_notificable() = False"]
    C --> D{"previous issue_status?"}
    D -- none --> E["nothing to do"]
    D -- pending --> F["delete issue_status\n(cancel queue job)\nremove_if_empty()"]
    D -- already sent --> G["rectification issue_status\nattendance_status_id = empty"]
```

---

## Guard mode (`get_guard_sessions`/`get_guard_planned`/`get_normal_sessions_and_planned`/`create_scheduled_session`/`write_guard_session_line`)

`@api.model` RPC endpoints backing the pass-list OWL component
(`static/src/js/backend/attendance_session_view.js`), all gated by `ems.group_teacher`/
`ems.group_academic_admin` membership and running under `sudo()` internally (a guard teacher
needs to see/edit sessions they don't personally own). `get_guard_sessions` returns today's
sessions **excluding** the caller's own (already shown in normal mode); `get_guard_planned`
returns not-yet-created schedules for **other** teachers today. Both `get_guard_planned` and
`get_normal_sessions_and_planned` build their planned slots through `_read_planned`, which leaves
out any line whose class already has a session that day (`_is_slot_taken`: same template,
overlapping hours, any line, archived or not), so a line replaced after a room change is never
offered again on the days taken with the original. Planned slots are labelled with the line's
`display_name` (weekday in the reader's language), like the sessions. `get_normal_sessions_and_planned` also returns the classes a guard teacher was sent to (issue #856):
`_covered_class_domain` turns the caller's still-assigned `ems.absence_cover` of the day (`guard`
and `support` types, not `arrangement`, whose teacher teaches their own class) into session and
schedule domains (the cover's group, lessons overlapping its hours, never the caller's own
lessons), read under `sudo()` like the guard mode. Every entry carries `is_cover`; it stays `True`
after the guard starts the session, and the client then writes through `write_guard_session_line`
/ `change_justified_status(guard=True)` and hides Delete session (`isGuardSelection`). Cost: one
indexed search of covers per load (by date), plus the session and schedule searches only when it
finds any; nothing is looped per record.
`create_scheduled_session`
is the click-to-start-a-session entry point (when the caller has no teaching employee, e.g. an
admin, who sees every slot, the session's teacher is the slot's own first template teacher instead
of the caller - `teacher_ids` is required on the template, so there always is one), returning whether the new session is a
same-day continuation (mirroring `_auto_populate_lines`' own check, so the client can decide
whether to show a "continuing from period 1" hint before the roll-call even loads).
The client then reloads its lists and selects the new session in one go (`_loadAll(startedSessionId)`),
loading its lines once and before the list is shown: a second load with the list already on screen
would undo on screen a status marked meanwhile.

### Classes an arrangement moved (issue #661)

An internal arrangement of the [guard duty board](guard_duty_board.md#internal-arrangements-605-645)
(`ems.absence_cover`, `swap` or `move`) changes the time of some classes for one day. The roll-call
resolves it when it reads that day; the teacher's calendar, the templates and the schedule lines are
never touched. `ems.absence_cover._get_day_lessons(day)` is the single source: it returns, by schedule
line, only what the arrangements **in effect** (`is_effective`) change.

| Class | `hours[line.id]` |
|-------|------------------|
| The lesson of the teacher who comes to the gap | The gap's hours |
| The absent teacher's lesson, in a swap | The other lesson's hours |
| The lesson a move took the place of | `False`: not held. If a guard is sent to the hour that the chain of moves leaves free, it is held there, with the guard |
| Another class of a co-teacher left on guard | `False` |
| A class shared with a group the arrangement does not touch | Not listed: held as usual |

`stayed[line.id]` has the co-teachers who could not follow a moved lesson (#678): it is not offered to
them. Manual arrangements are free text and change nothing here.

```mermaid
flowchart TD
    COV["ems.absence_cover of the day\n(swap/move in effect)"] --> L["_get_day_lessons(day)\n{hours, stayed}"]
    L --> P["_read_planned(): new hours + moved_from,\nlines not held left out"]
    L --> D["_covered_class_domain(): what a guard\nwas sent to, at the hours it is held"]
    L --> H["_compute_hours(): the session's own hours"]
    L --> C["_ems_check_roll_call_offered(): a class not\nheld that day cannot be started"]
    COV -- "create/write/unlink, or its notice sent" --> F["_ems_follow_arrangements(days, groups)"] --> H
```

- **The session keeps the time it was held at.** Everything that reads a session's hours follows:
  justifications, the continuation of a double period, the automatic check-in's `start` mode, the
  issues told to tutors and families, the reports.
- **Arrangements changed later.** `_ems_follow_arrangements()` recomputes the sessions of those days
  and groups whose class is still to come (a roll-call started ahead of time); the other groups'
  sessions are not read, since an arrangement never changes their classes. A class already begun keeps its
  time, also when the arrangement is withdrawn afterwards, and is not offered again. The statuses
  already in a session that moves this way are not recalculated.
- **The room** (`space_id`) is still the schedule line's own.
- **Client.** `sessionLabel()`/`scheduleLabel()` add "(moved from 11:00 - 12:00)" from `moved_from`; the
  History form shows "Held at" when the class was moved.
- **Cost**: one indexed query per load on a day without arrangements, and about 7 on any other,
  however many arrangements it has: `_get_day_lessons()` only goes through the covers of the group it is
  working out, so its time grows in step with them. Measured in `odoo shell`, cold, with a teacher's own
  load / the guard mode / starting a roll-call: 17 / 37 / 61 ms with 8 classes moved, 34 / 49 / 75 ms with
  80, 151 / 99 / 160 ms with 776; with 10 more courses of history (155,000 sessions), at most 20 ms more.
- **The record rules are left out of the day's reads.** The rule that lets a teacher read the schedule
  lines of the sessions they gave (`rule_attendance_schedule_teacher_session_read`) goes through every
  session ever taken, which PostgreSQL also compiles (JIT) once its estimated cost is high enough: more
  than half a second per query with 10 courses. `_read_planned()` therefore reads as superuser, its domain
  being what decides the classes offered, and `_previous_period()` applies the user's rules to the
  sessions of the day only.

### What the guard path may write (issues #884, #940)

Both writes from the screen on a class the user does not teach go through
`ems.attendance_session_line._roll_call_line(line_id, guard)`:

- `write_guard_session_line` only accepts the fields the screen changes (`ROLL_CALL_FIELDS`:
  `status_id`, `notes`, `active`, checked by `_ems_check_roll_call_write()`); anything else raises
  `AccessError`. Administrators and system code have no limit.
- `change_justified_status(..., guard=True)` is limited to the justified override's own statuses.

| Who | Which lines |
|-----|-------------|
| Administrator | Any |
| Whoever the record rules already let write it (session's teacher, student's tutor and chiefs above) | Any date, checked with their own rights, then written with `sudo()` |
| Any other teacher | Only lines of a class open to guard duty (`_ems_open_to_guard()`: today's, company's day, or one they were sent to cover), with `sudo()` |
| Anyone else | `AccessError` |

Not done with an `ir.rule`: a rule cannot limit which fields are written, so letting every teacher
write today's lines would also open `student_id` or the session through a plain ORM `write()`.

The second row matters for a covered class the guard started: it is theirs from then on, although
the client still writes it through the guard path.

### Creating sessions and lines (issue #938)

| Action | Teacher of the slot (`acting_user_ids`) and their chiefs and Director (`tutor_scope_user_ids`) | Any other teacher | Administrator |
|--------|-----------------------------------------|-------------------|---------------|
| Take the roll-call on a day the screen offers it (today's on guard duty, or a class they cover) | Yes | Yes | Yes |
| Take it on another day (a session is never edited afterwards: teachers have no write right on it) | Yes | No (`_check_may_take_class`) | Yes |
| Add a line to a session | Never: lines come with their session | Never | Yes |

- `_check_may_take_class` is a constraint on `date`/`attendance_schedule_id`, so it covers
  `create_scheduled_session()`, a plain `create()` and `write()`. It is not an `ir.rule`: on a new
  record `create_uid` already satisfies the sessions' own rule.
- Lines are only created by the server when a session is opened: teachers have no create right on
  them (ACL). `write()` of a line never lets a teacher move it to another session
  (`ROLL_CALL_FIELDS` does not include the session).
- The chiefs of the slot's teacher (Department/Seminar Chief, Head of Studies or Deputy up the
  `parent_id` chain, and the Director) take the past class as their own session. Over the sessions
  the teacher already took, the record rules give them nothing new.

---

## Justified Miss picked by hand (`_check_manual_justified`, issue #587)

A line becomes Justified Miss through a tutor's justification or prevision:
`ems.attendance_justification.perform_justification()` sets `status_id` and links
`attendance_justification_id`/`attendance_prevision_id` in the same write. Picking that status by
hand in the roll-call is only allowed when the company's `attendance_manual_justified` setting is
on (off by default). `ems.attendance_status.roll_call_selectable` carries that decision to the
client, which keeps the status column visible but its buttons disabled (class
`ems-av-status-btn--locked`, with an explanatory tooltip on the button and its cell), so a row
looks the same whether it is justified or not. The `@api.constrains('status_id')` check is the
server-side guard (also covering Guard mode's `write_guard_session_line`, which writes under
`sudo()`): a Justified Miss status with neither link raises `ValidationError`. It only fires when
`status_id` is written, so lines marked by hand while the setting was on keep their status after
it is turned off.

---

## What a teacher may write (issue #940)

The server allows by RPC only what the screens offer. Administrators and system code (`sudo()`)
have none of these limits (`_ems_unlimited_roll_call()`).

| Operation | Teacher | Enforced by |
|-----------|---------|-------------|
| Create a session | In their own name, never in the future (`_ems_check_roll_call_offered()` in `create()`); whose class and which day is `_check_may_take_class()`: their own class (or as their chief) on any date, any class of today (guard duty), a class they were sent to cover | `create()` + constraint |
| Change a session | Never | ACL |
| Delete a session | Their own, with the roll-call's "Delete session" button; the History offers Delete to the administrator only | ACL + record rule |
| Create or delete a line | Never: lines come and go with their session | ACL |
| Change a line | Only a teacher of the session, only `status_id`, `notes`, `active`; status and notes are locked once justified or removed | `write()`, `_ems_check_roll_call_write()` |
| Change a line on guard duty or cover | Same fields and locks, sessions of today or covered by them | `write_guard_session_line()` |
| Justify, or undo a justification | Whoever may justify the student | `_ems_write_checked()`: the line's record rules, then `sudo()` |
| A justified student came to class | See "A justified student comes to class" | `change_justified_status()` |

The guard limit is the day, not the current slot, on purpose: the screen filters the slot only when it
loads, and a guard must still be able to note a late arrival after the bell.

Field-level `groups=` was not used to lock the other line fields: it also hides them from reading.

The tutor record rule on lines still grants write: justifications and `change_justified_status()`
check it. A direct `write()` additionally requires being a teacher of the session.

---

## Session line: fields worth noting

Lines are only born with their session (`_auto_populate_lines`, with `sudo()`), which is also what
generates their notices: teachers have no create access on `ems.attendance_session_line` (issue #940),
so none can be added afterwards. Only the administrator can.

| Field | Notes |
|-------|-------|
| `active` | `False` = removed from this roll-call (not required to attend) — see "Removing a student from the roll-call" above. |
| `absence_rate` | `0`/`100`, not a boolean — lets the "Attendance reports" pivot/graph's default `avg` measure resolve directly to a percentage. |
| `group_ids`/`study_ids` | `related` (from the header's own `group_ids`/`study_ids`), each with an explicit custom `relation`/`column1`/`column2` — a `related` M2M field doesn't auto-derive a relation table the way a compute-based one does; the explicit names here also keep them under PostgreSQL's 63-character identifier limit. |
| `strike_count` | Stored so it works as a pivot/graph measure; a strike is created separately (`ems.strike`, see [`strike.md`](../coexistence/strike.md)) and merely links back via `attendance_session_line_id`. |

## Fixed in this pass (2026-07-28)

Classes renamed `ems_attendance_session_header`/`ems_attendance_session_line` →
`EmsAttendanceSessionHeader`/`EmsAttendanceSessionLine`. Whole file was tab-indented —
normalized to spaces. Loop variable `rec` → `session`/`line` throughout.
`super(ems_attendance_session_line, self).write(vals)` simplified to `super().write(vals)`.
**Dead code removed:** `_compute_attendance_session_display_name` (on
`EmsAttendanceSessionLine`) was never wired to any field — no `attendance_session_display_name`
field was ever declared on this model, so the method could never actually run (nothing in
Odoo's compute-dispatch graph referenced it). Leftover from an abandoned field addition;
removing it changes no behavior. The `collect_issue_status_data` crash above (real bug,
fixed). New `tests/test_attendance_session.py` (18 tests across both classes) — zero
coverage existed before this pass on either model.

## Changed in this pass (2026-08-05)

`level_id` no longer mirrors the template (which no longer has one) — recomputed from
`group_ids[:1].level_id` instead. `study_id` (`Many2one`) → `study_ids` (`Many2many`) on both
`ems.attendance_session_header` and `ems.attendance_session_line`, following the same rename
on `ems.attendance_template`. `group_ids`/`subject_id`/`space_id`/`template_teacher_ids`
converted from `sudo()`-laden compute methods to genuine `related=` fields (see
[`attendance_template.md`](attendance_template.md) for the full identity-field-locking
context this is part of).

## Fixed in this pass (2026-09-04): Guard mode blank screen after starting a covered session

Clicking "Start session" on a colleague's not-yet-started slot in Guard mode created the session
and loaded its student lines correctly, but the OWL component (`attendance_session_view.js`)
rendered "No sessions or scheduled timetables for this day" instead of the roll-call table.
Cause: the instant a guard-covered session is created, its `session_teacher_id` becomes the
covering teacher's own employee (see "Guard mode" above) — exactly the condition
`get_guard_sessions()` uses to exclude it, since it now belongs under Normal/Manual mode's own
view instead (avoiding showing it twice). `onStartSession()` calls `_loadAll()` — which wipes
`state.sessions`/`state.planned` via that same exclusion — *before* re-selecting the new session
and loading its lines directly by id, and the template's own "nothing at all" empty-state check
only looked at those (now guard-mode-empty) lists, never at whether `state.lines` had actually
loaded. Fixed in `attendance_session_view.xml`: the empty-state condition now also checks
`!state.lines.length`. First browser tour coverage for Guard mode
(`static/tests/tours/attendance_session_tour.js` → `ems_attendance_session_guard`,
`tests/test_attendance_session_tour.py`) is what caught this — `get_guard_planned` also had zero
backend test coverage before this pass. The same tour file's other entry
(`ems_attendance_session_continuation`) covers the same-day continuation banner/auto-copy
described above, likewise previously untested in a real browser.

## Search view: "Archived" filter added, `session_teacher_id` made searchable (2026-08-06, phase 8 of `plans/course_transition_teacher_schedule_archival.md`)

`views/attendance/attendance_session/search.xml` had no `<filter name="inactive">` at all — an
archived session (e.g. one belonging to a schedule line archived by the course transition
wizard, see `course_transition_wizard.md`) was simply unreachable from the "History" list's own
search bar, since Odoo does **not** auto-add this filter for models with an `active` field (it
has to be declared explicitly — confirmed empirically, see the sibling note in
`attendance_template.md`). Also added a plain `<field name="session_teacher_id" string="Teacher">`
so free-text search can find a session by teacher name at all, not just via the (already
existing) "Show only mine" filter.

## A justified student comes to class (issue #811)

A line with a justification (or prevision) is locked in the roll-call, but the student may come to
class anyway. `ems.attendance_session_line.change_justified_status(line_id, status_id, guard)`
switches such a line between `justified`, `attended`, `delayed` and `delayed_severe`; only the
ordinary `miss` stays locked. The line **keeps** its justification link and notes, so going back
to `justified` is the undo (there is no separate undo method), and
`came_despite_justification` is simply "the status is not `justified`".

```mermaid
flowchart LR
    J["justified<br/>(justification linked)"] <-->|"change_justified_status(status)"| A["attended / delayed / delayed_severe<br/>came_despite_justification = True"]
    A <-->|"any of them, no undo needed"| A
    A -->|"remove_justification()"| K["same status, link and flag cleared"]
    A -. "tutor notice (ems.info_notice)" .-> T["tutor's daily summary"]
```

| Who | Allowed |
|-----|---------|
| Session's teacher | Yes, through their own record rules (`check_access('write')`) |
| Guard teacher (`guard=True`) | Any teacher, on today's sessions only (`_roll_call_line`, see "What the guard path may write") |
| Student's tutor and the chiefs above them | Yes, whoever owns the session: the line's own record rules (`tutor_scope_user_ids`, issue #483) let them write it |
| Administrator | Yes |
| Anyone else | `AccessError` |

- The line needs a justification or prevision link, and must be `justified` or already marked
  `came_despite_justification`; a justified severe delay (stored as a minor delay with no flag)
  stays locked, since that status is itself the justified state. Any other target raises `UserError`.
- `get_justified_override_statuses()` tells the web client which statuses it may offer (the
  constant `JUSTIFIED_OVERRIDE_TARGETS`).
- Severe delay is notifiable: the usual `_update_notification` pipeline applies, exactly as if a
  teacher had picked it on any line. Attended and minor delay are not notifiable.
- The tutor notice goes through `ems.info_notice._ems_queue` (daily summary, never an email on
  the spot), written in the tutor's language, on every change; no tutor, no notice.
- `ems.attendance_justification.remove_justification()` / `unlink()` clear the flag and keep the
  attendance status instead of turning the line back into a miss.
- The web client asks for confirmation (`ConfirmationDialog`) when leaving `justified`, not when
  going back to it, and reloads the session's lines afterwards.
- Why not a new status or `mail.thread` on the line: a status of its own would lose the original
  one, and the line has no chatter; the daily summary already is the non-urgent staff channel.
