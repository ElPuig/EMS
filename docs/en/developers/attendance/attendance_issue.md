# Technical Reference: `ems.attendance_issue_tutor` / `_student` / `_status`

## Overview

**Not dead code** — despite `attendance_status.md`'s note that the "Issue" *status value*
(`ems.attendance_status_issue`) was conceptually superseded by [`ems.strike`](../coexistence/strike.md),
this three-model group is a completely different, very much live thing: the
notification-tracking backend written to by
[`ems.attendance_session_line._update_notification()`](attendance_session.md#notification-pipeline-create--emsattendance_session_linewrite)
every time a line's status becomes `notifiable` (e.g. `miss`). Confirmed not dead code by
this pass — checked explicitly per the roadmap's own open question, since it has real
list/form views under Attendance → "Daily issues" and Attendance → Configuration →
"Notifications" (both registered in `__manifest__.py`).

Three-level hierarchy, one row per level per (day, tutor, student, notifiable session line):

```mermaid
erDiagram
    ems_attendance_issue_tutor ||--o{ ems_attendance_issue_student : "attendance_issue_student_ids"
    ems_attendance_issue_student ||--o{ ems_attendance_issue_status : "attendance_issue_status_ids"
    ems_attendance_issue_status }o--|| ems_attendance_session_line : "attendance_session_line_id"
```

- **`ems.attendance_issue_tutor`** — one per (tutor, day): groups that day's issues for the
  tutor's daily summary, which reports every day not reported yet (see below).
- **`ems.attendance_issue_student`** — one per (tutor-day, student): purely a grouping
  level, no notification of its own.
- **`ems.attendance_issue_status`** — one per notifiable session line: the unit the
  **family/student** email is built around, and what actually stores
  `notification_id` (a `queue.job`) for that specific notification. `tutor_notified` records
  whether it has already gone out in the tutor's daily summary.

**Module file:** `models/attendance/attendance_issue.py` (`EmsAttendanceIssueTutor`, `EmsAttendanceIssueStudent`, `EmsAttendanceIssueStatus`)

---

## `send_notification()` — two independent notification tracks

- **The tutor's report**: a section of their daily summary, see
  [The tutor's report](#the-tutors-report-a-section-of-their-daily-summary) below.
- **`EmsAttendanceIssueStatus.send_notification()`**: one email **per recipient**, sent
  individually (no BCC field on `mail.template`, and personal addresses must stay
  separated) — the student themselves (`mail_attendance_issue_status_student`) and each
  family contact (`mail_attendance_issue_status_family`), or
  `mail_attendance_issue_rectification` for everyone if `self.rectification` is set
  (status changed *after* the family was already notified once — see
  `attendance_session.py`'s scenario table). Scheduled via
  `_schedule_family_assistance_notification`, after a configurable delay
  (`res.company.attendance_issue_status_delay`, default 15 min) — enough time for a
  same-period status correction to happen before anyone gets emailed.

### Whether the student and family were already told: `family_notified` (issue #1053)

`queue_job` deletes finished jobs after the channel's `removal_interval` (30 days), and
`notification_id` is `ondelete='set null'`: a month after a notification went out, its status no
longer points at any job. The job therefore can't be the record of what was sent. Before #1053 two
things went wrong once it was gone:

- `_schedule_family_assistance_notification()` skipped a status only while it had a job, so the
  next edit of a roll-call of that tutor and day queued the old notification again (on a dev copy of
  production, 252 notifications of absences one to three months old reached 52 students and
  families on two days).
- `pending` read the job's state, so an absence notified long ago looked unsent: justifying it
  deleted the issue silently instead of sending the family a rectification.

`family_notified` (stored, read-only) is set by `send_notification()` once the emails have gone
out, and it stays set. `_schedule_family_assistance_notification()` skips a status with a job **or**
`family_notified`, and `pending` is `not family_notified` and the job missing or still
`pending`/`enqueued`.

`create_notification_entries()` queues the notifications of the statuses it has just created or
found for the lines it was given, not every status of the tutor's day: the rest are not its
business (a status recorded without a family notification on purpose, such as the absences
restored by reverting an expected withdrawal, `ems_skip_family_notification`, stays that way). The
records are handled with `sudo()`: whoever takes the roll-call is usually not the student's tutor,
whose issues the record rules keep to the tutor's chain. Cost, measured on the dev database
(`odoo shell`, a line set to *Miss* on the busiest tutor-day, 112 issues): 102 ms and 55 queries
cold, 18 ms and 17 queries warm; queuing every status of the day, as before, took 268 ms and 395
queries cold.

**Upgrade:** `migrations/18.0.0.59.0/post-migrate.py` sets `family_notified` on every status with
recipients whose job finished (`done`) or whose job is gone and that is older than the removal
interval (a job only disappears once finished). A status with recipients and no job that is newer
than that was never queued (the withdrawal case above) and stays unset.

---

## The tutor's report: a section of their daily summary

Since issue #644 the tutor's attendance issues are no longer an email of their own: they are the
**"Your students' attendance issues"** section of the tutor's [daily summary](../shared/daily_summary.md),
sent at the moment the tutor chose in **My Profile → Preferences → Daily summary**
(`res.users.ems_digest_moment`), together with their pending tasks and the notices for their
information. Whatever the moment, **every summary carries every issue not reported yet**
(`ems.attendance_issue_status.tutor_notified = False`), so no moment loses data: it only decides when
the tutor reads it and how complete the day is by then. The moments, and how the due moment is
worked out (end-of-day moments on the issues' day, the fallback to the end of the centre's day,
"always after now" so a roll-call never sends one email per click, issue #588), are described in
[When the summary is due](../shared/daily_summary.md#when-the-summary-is-due).

```mermaid
flowchart TD
    A["Notifiable status recorded\n(create_notification_entries)"] --> B["_schedule_tutor_report():\nthe tutor's summary is due no later than\nthat day's moment (res.users._ems_digest_schedule_for)"]
    B --> C["Daily summary cron, every 15 min:\nems_digest_next <= now?"]
    C -- yes --> D{"Statuses with tutor_notified = False?"}
    D -- yes --> E["Section grouped by day and student,\nconsecutive classes joined (_tutor_report_days);\nmark them tutor_notified,\nissue_tutor.summary_message_id = the summary"]
    D -- no --> F["Section left out"]
```

- **One summary for every day it covers**, so a summary sent the next morning or at a fixed time
  that spans two days reports both. An issue recorded after a summary went out stays
  `tutor_notified = False` and goes in the next one.
- **An issue brings the summary forward, never back**: `_ems_digest_schedule_for(issue_date)` keeps
  the earlier of the summary already due and that day's moment. A tutor whose next summary was due
  on Friday (pending tasks) gets Thursday's issues at Thursday's fallback (end of the centre's day),
  as the report did before.
- **How a student's day is shown (issue #768).** `_tutor_report_days()` reads every roll-call line of
  the reported students on the reported days in one search, and `_tutor_report_student()` turns each
  student's issues of a day into:
  - `lines`: one per **run of consecutive classes** of the same subject with the same status,
    e.g. *MP 0226: Seguretat informàtica (SMX2D) | from 15:00 to 17:00 | 2 h | Miss*. Two issues are
    consecutive when no other roll-call line of the student that day lies between them (a class the
    student attended keeps two misses of the same subject apart; a break does not); they must also
    share the class (attendance template), the status, the off-the-roll-call reason and whether they
    were rectified (`_tutor_report_key()`). Times span the run, `hours` adds up its classes
    (`"2 h"`, `"1 h 30 min"`) and the notes are joined.
  - `whole_day`: set, and then shown alone as *All day | Miss | MP 0226, MP 1713, ...* (the
    subjects' acronyms in class order), when the student has the same status in every class of
    their day: at least two issues, one same attendance status, none rectified or with notes,
    every active roll-call line of that day among them, and every period of the student's own
    schedule that day (`res.partner._ems_teaching_attendances_on(day)`, the same periods
    `hr.employee._ems_students_day_end` reads) overlapped by one of them. The last condition stops a
    summary sent at noon from calling half a day the whole day.

  Cost, measured on the dev database (`odoo shell`, the 5 tutors with most issues, a week of them
  each: 107-225 issues, 55-102 student-days): 130-310 ms cold, 65-250 ms warm, 130-290 queries,
  most of them `_ems_teaching_attendances()`'s searches for the whole-day candidates only. It runs
  once per tutor per summary.
- **Tracking on "Daily issues"** (`ems.attendance_issue_tutor`): `status` is computed - *Pending*
  while any status of the day is not reported yet, then *Sent*, or *Failed* when the summary's
  notification failed (`mail.notification` in `exception`/`bounce`, its reason in `exception`);
  `schedule_date` is the tutor's `ems_digest_next` while pending; `sent_date` is the summary
  message's date. There is no queue job per tutor any more.
- `remove_if_empty()` only removes the empty tracking rows; there is no job to cancel.
- A student without a tutor, or a tutor without a user, gets nothing (nobody to send it to).

**Upgrade:** `migrations/18.0.0.32.0/post-migrate.py` marks every existing status as reported,
except those whose day's job had not run yet, so the first report after the upgrade does not
list the whole course again.

---

## Phone-not-stored issues

Issue #463. When a teacher marks a student's phone as *not stored* (see [student_phone_check.md](student_phone_check.md)), the tutor, the student and the family are told through this same pipeline, so the delay, the cancellation and the rectification behave exactly as for an absence.

`ems.attendance_issue_status` gets `issue_kind` (`attendance` by default, or `phone`). A phone issue has **no `attendance_status_id`** (a student can be present and not have stored the phone), the same way `not_expected_reason` already allows an issue without a status (#844). It stays anchored to the roll-call line where the phone was marked, because the model requires one.

**One line, two kinds of issue.** The pipeline looked an issue up by the line alone (`get_issue_status()`, the "already exists" test in `_get_or_create_issue_status()` and the `must_rectify` search), so a student with a severe delay *and* a phone not stored on the same line would have had one issue swallow the other. Every one of those lookups now also filters by `issue_kind`, and rectifying a phone issue never marks an attendance issue as rectified, nor the other way round.

| Piece | Phone issue |
|-------|-------------|
| Recipients (`send_to`) | Built like an attendance issue's: the student's email plus the family's when the student is a minor or has `auth_share`. One shared builder, not a copy (`collect_issue_status_data()` is split so both kinds use it) |
| Student / family emails | `mail_phone_not_stored_student`, `mail_phone_not_stored_family` (chosen by `issue_kind` in `send_notification()`) |
| Correction | `mail_phone_not_stored_rectification`: says the phone is now recorded as stored. Sent only if the first email already went out; before that the issue is deleted and its queued job cancelled by `unlink()` |
| Tutor's summary | Its own line ("phone not stored in the closet"). `_tutor_report_key()` includes `issue_kind`, so a phone issue is never joined to consecutive classes of an attendance issue, the phone issues are sorted after the attendance ones so they never cut a run of consecutive classes, and `_tutor_report_whole_day()` returns nothing for a day that has one (a day with a phone issue is listed line by line, never as "whole-day absent") |
| Daily issues list | Same list and views; the kind shows in the status column |

A phone issue is never created for a student with `auth_phone`, nor for an absent one (checked in `ems.student_phone_check.set_state()`).

---

## Two real bugs found and fixed in this pass

Both were only ever exercised by `with_delay()`'s queued job actually running — since
nothing in the existing test suite (there was none before this pass) ever forced that,
**neither had ever been caught**. Both are the kind of failure a queue-job system hides
well: the job just sits in a `failed` state in the "Notifications" list
(`queue.job` records, `Attendance → Configuration → Notifications`) rather than surfacing
anywhere a developer would normally look.

### 1. Crash bug — stale `ca_ES`/`es_ES` translations referenced a renamed field

`mail_attendance_issue_status_student`/`_family`'s "Status:" row used
`t-field="object.attendance_status_id"` in the English source — correct, matching the
`status` → `status_id` field rename from the migration documented in
[`attendance_status.md`](attendance_status.md#field-rename-status--status_id). But
`i18n/ca_ES.po`/`i18n/es_ES.po`'s translation blocks for these two templates' `body_html`
were never updated during that migration — both `msgid` *and* `msgstr` still referenced the
old, now-nonexistent `object.attendance_status` (no `_id`). Odoo applies a `.po` `msgstr` to
a record field by matching the `#:` **reference** (module/model/field/xmlid), not by
diffing `msgid` against the live source — so this stale translation kept being applied on
every `./upgrade.sh`, silently overwriting the (correct) English content with broken markup
for any `ca_ES`/`es_ES` recipient.

**Impact:** confirmed via direct DB query (`SELECT body_html->>'ca_ES' FROM mail_template
...`) that the live stored translation had the broken reference. Since `ca_ES` is this
deployment's default language, **every family/student attendance notification email was
failing** — `send_notification()` raised `QWebException`/`KeyError: 'attendance_status'`
the moment the queued job tried to render it. Confirmed reproducible by a direct test
(`test_status_send_notification_does_not_raise`) before the fix. Fixed by correcting both
`msgid` and `msgstr` in both `.po` files to `object.attendance_status_id`.

**Lesson for future field renames:** the "All literals must be translatable" workflow (see
CLAUDE.md) covers `ir.model.fields`/plain `_()`-wrapped strings via the reused-label/`#:`
reference check, but a **translatable `Html`/`Text` field's `msgid` is the entire block of
markup** — renaming a field referenced *inside* that markup (a `t-field`/`t-out` expression)
is a content change to the msgid itself, not just a code change, and needs the exact same
`.po` msgid/msgstr update as any other renamed-placeholder case (same pattern as the
exit-wizards `%(name)s` renames elsewhere in this rollout) — easy to miss precisely because
it's *inside* a large HTML blob, not a short user-facing string.

### 2. Wrong-content bug — rectification email's "Status:" row showed the wrong field

`mail_attendance_issue_rectification`'s "Status:" row used
`t-field="object.attendance_session_line_id"` (a Many2one to
`ems.attendance_session_line`, rendering as `"{session display_name} | {student
display_name}"`) instead of `object.attendance_status_id` — a copy-paste mistake in the
**English source itself** (not a translation issue), so it affected every language. Didn't
crash (a valid field, just the wrong one) — the rectification email's status line silently
echoed session/student info that's already shown two rows above, instead of the corrected
attendance status. Fixed in `mails/attendance/attendance_issue_rectification.xml` and both
`.po` files' `msgid`/`msgstr` for that block.

---

## The same crash again, on the tutor template (2026-09-09)

> Since issue #644 that template no longer exists: the tutor's issues are a section of the
> [daily summary](../shared/daily_summary.md), a QWeb view translated term by term, so a renamed
> field can no longer hide behind a stale translated copy of the whole body.

The "lesson for future field renames" above was written on 2026-07-28 and did not prevent a
recurrence: `18.0.0.22.0` renamed `ems.attendance_issue_status.attendance_status` (Selection)
to `attendance_status_id` (Many2one), updated `mails/attendance/attendance_issue_tutor.xml`,
and again left both `.po` blocks untouched — so `mail_attendance_issue_tutor`'s `ca_ES`/`es_ES`
`body_html` kept rendering `t-field="status.attendance_status"` and raising
`KeyError: 'attendance_status'`.

Diagnosed against a production dump (2026-09-09): job `1855` failed with that error, and no
`queue.job` for `ems.attendance_issue_tutor` had ever reached `done`. Unlike the 2026-07-28
occurrence, this one affected **every** recipient rather than only the non-English ones:
`hr_employee.lang` is empty for all 129 employees, so the template's `{{object.tutor_id.lang}}`
never resolves and the render falls back to the executing user's language — and all 688 active
users are `ca_ES`. The correct `en_US` body is unreachable in that deployment.

Two things were needed, because the `.po` correction alone does not repair an existing database:

- `i18n/ca_ES.po`/`i18n/es_ES.po` corrected (`msgid` and `msgstr`), which repairs development —
  `upgrade.sh` runs with `--i18n-overwrite`, and in that mode the imported value wins.
- `migrations/18.0.0.24.0/pre-migrate.py`, which repairs production — `deploy.sh` runs *without*
  that flag, and the importer's no-overwrite branch puts the existing database value last in the
  jsonb merge, so a broken translation already stored there survives every subsequent deploy.

**Why a documented lesson was not enough, and what replaces it:** matching for a whole
translatable field's `.po` block is done on its `#:` xmlid reference alone — the `msgid` is
discarded (`odoo/tools/translate.py`, `TranslationImporter.load`) — so a stale `msgid` produces
no warning, no import error and no failing test; the only symptom is a queued job failing in a
language nobody develops in. `tests/test_mail_template_translations.py` now asserts, for every
EMS mail template, that no translated value uses a QWeb expression or `{{ }}` placeholder absent
from its English source. That is a mechanical check of the whole class, and it fails in CI on the
next rename that forgets a `.po`.

## `_compute_pending`: another real bug — multi-record crash

```python
@api.depends('notification_status')
def _compute_pending(self):
    for issue_status in self:
        issue_status.pending = self.notification_status is False or ...  # BUG: self, not issue_status
```

Used `self.notification_status` (the whole recordset) instead of `issue_status
.notification_status` (the current loop record) inside the per-record loop. Accessing a
scalar field on a multi-record recordset raises `ValueError: Expected singleton` in Odoo —
so this compute **crashed outright** whenever evaluated for more than one record at once,
e.g. the Daily Issues list view showing several rows, or simply reading `.pending` on 2+
statuses together (exactly what
`test_compute_pending_does_not_crash_on_multiple_records` does). Fixed by using the loop
variable consistently.

---

## `remove_if_empty()`: cleanup cascade

Called from two places: `ems.attendance_session_header.unlink()` (session deleted — clean
up that day's now-orphaned issue tracking) and `ems.attendance_session_line._update_notification()`
(a line's status flips back to non-notifiable *before* its notification was ever sent —
clean up immediately rather than leaving a dead tracking row). Cascades bottom-up: drops
any `attendance_issue_student` with no remaining `attendance_issue_status_ids`, then drops
the `attendance_issue_tutor` itself if it has no remaining students — cancelling each status's
family `notification_id` job via `unlink()`'s own override.
It takes several `attendance_issue_tutor` records at once, as `res.partner._ems_clear_operational_records()`
calls it for a batch of students.

### Statuses removed by the database cascade

`unlink()`'s cancelling only runs when a status is deleted through the ORM. A status is also
removed by the database's own `ON DELETE CASCADE` when its session line (so, when its session is
deleted), its student row or the status it rectifies goes, and that path never reaches `unlink()`:
the queued family notification stays pending. `send_notification()` therefore starts with
`if not self.exists(): return True`, so such a job ends quietly instead of failing with
`MissingError` (issue #816).

## Views

| View | File | Notes |
|------|------|-------|
| List/Form (tutor digest) | `views/attendance/attendance_issue/{list,form}.xml` | "Daily issues" menu, `action_attendance_issue_tree` on `ems.attendance_issue_tutor` — this is the tutor-facing screen. |
| Notifications (queue.job) | `views/attendance/attendance_notification/menu.xml` | Admin-only by default (see the file's own NOTE); a filtered native `queue.job` list (`domain: [('model_name', 'like', '%attendance_issue%')]`), not a dedicated EMS view. |
| Embedded | `views/planning_grading/grading/year_record/form.xml` | `attendance_issue_count` (a computed field on `ems.student.year_record`, not covered by this file) shown read-only on the student's year record. |

**No tour added in this pass** — every screen here is read-only/system-generated (rows are
only ever created by the notification pipeline, never by a user filling in a form), so a
tour would mostly exercise static list/form rendering rather than any real interactive
logic; `TransactionCase` coverage of the actual business logic (this doc's two bugs, the
cleanup cascade) is the higher-value use of testing effort here, matching this rollout's
established "not every model needs a tour" judgment call (see e.g. `hr.job`'s DTON pass).

## Fixed in this pass (2026-07-28)

Classes renamed `ems_attendance_issue_tutor`/`_student`/`_status` →
`EmsAttendanceIssueTutor`/`_Student`/`_Status`. Loop variable `rec` → `issue_tutor`/
`issue_student`/`issue_status` throughout. `open_exception_popup`'s `'Error details'`
action title wrapped in `_()` (reused an existing translated label — added this file's own
`#:` reference to that block rather than duplicating it). The two mail-template bugs and
the `_compute_pending` crash above (all real, all fixed). New `tests/test_attendance_issue.py`
(10 tests, all with `IrMailServer.send_email` mocked per CLAUDE.md's email-safety rule) —
zero coverage existed before this pass.
