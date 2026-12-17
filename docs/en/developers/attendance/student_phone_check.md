# Technical Reference: `ems.student_phone_check`

Plan: issue #463 (it also absorbs #359). This page is the specification the tests of that issue are written against; once the work is merged it describes what the code does.

## Overview

Students who bring a phone must store it in the phone closet when the day starts. The first teacher with the group handles it from the roll-call screen: for every student present, they mark the phone as **stored** or **not stored**. A student whose family signed the "does not bring a phone" declaration (`res.partner.auth_phone`) has nothing to store, so there is nothing to handle for them.

The rule only applies to some levels, chosen in the company settings (`res.company.phone_storage_level_ids`; ESO and CFGM at the centre, CFGS and the rest are not asked to store phones nor to sign anything). For a student of any other level the roll-call shows no phone button at all.

The mark belongs to the **student and the day**, not to a class: every later teacher of that day sees what was done and what is still pending, so only the first teacher normally has to do it.

- **Not stored creates no strike.** It creates an *issue* (see [attendance_issue.md](attendance_issue.md)) that tells the tutor, the student and the family that the phone was not stored in the closet because the student states they do not bring one.
- **A strike is issued only when the student is caught using the phone**, with the existing reason *Improper use of a mobile device or electronic equipment*, through the usual strike button (see [strike.md](../coexistence/strike.md)). That reason notifies the family at once.

**Module files:** `models/attendance/student_phone_check.py`, `models/attendance/attendance_issue.py`, `models/attendance/attendance_session.py` (line field), `static/src/js/backend/attendance_session_view.js`

---

## Data Model

```mermaid
erDiagram
    res_partner ||--o{ ems_student_phone_check : "student_id"
    ems_student_phone_check }o--o| ems_attendance_session_line : "attendance_session_line_id (where it was marked)"
    ems_student_phone_check }o--|| hr_employee : "teacher_id"
    ems_attendance_session_line ||--o{ ems_attendance_issue_status : "kind = phone"
```

### `ems.student_phone_check` (plain `models.Model`: no chatter, one light row per student and day)

| Field | Type | Description |
|-------|------|-------------|
| `student_id` | `Many2one(res.partner)` | The student (`contact_type = 'student'`), `ondelete='cascade'`, indexed |
| `date` | `Date` | The company's local day (`get_local_today()`, never the server's UTC day) |
| `state` | `Selection` | `stored` / `not_stored`. A student with nothing marked yet simply has no row (pending) |
| `teacher_id` | `Many2one(hr.employee)` | Who made the last mark |
| `marked_at` | `Datetime` | When the last mark was made (shown in the icon's tooltip, in the company's timezone) |
| `attendance_session_line_id` | `Many2one(ems.attendance_session_line)` | The roll-call line where it was marked; anchors the issue. `ondelete='set null'` |
| `_sql_constraints` | | `unique(student_id, date)`: one mark per student and day |

### `ems.attendance_session_line.phone_state` (non-stored computed)

What the roll-call screen draws, resolved in one batch for every line it loads:

| Value | When |
|-------|------|
| `not_applicable` | The line's group is of a level outside `phone_storage_level_ids`: no icon, not counted in the summary |
| `authorized` | The student has `auth_phone`: icon disabled |
| `pending` | No mark for the line's date |
| `stored` / `not_stored` | The mark of the day |

The compute makes **one** search of `ems.student_phone_check` for all the lines of the recordset (`student_id in ... and date in ...`) and indexes it by `(student, date)`; it never queries per line.

### `res.company.phone_storage_level_ids`

`Many2many(ems.level)`, shown in **Settings → EMS Management → "Student's Attendance Settings"** (`res.config.settings` related field, like the other attendance settings). The levels whose students store their phones; empty means nobody does (the feature is off). A clean install seeds it with ESO and CFGM (`post_init_hook`) and an upgrade does the same once (`migrations/<version>/post-migrate.py`), as both paths are needed. The line's level is `student_group_id.study_id.level_id`, the group the student was in when the roll-call was taken, read in the same batch as the rest of the line.

### `res.partner.auth_phone`

Stored computed boolean, next to `auth_leave` in `_compute_auth_booleans()` (`models/contacts/contact.py`): `True` when the student has an accepted authorization of the course in force whose template has `auth_type = 'phone'` (see [authorization.md](../enrollment/authorization.md)). Badge in the student's form. The new column is filled by Odoo's own compute when the module is upgraded; no student can have such an authorization before this version, so no data migration is needed.

---

## CRUD Flow

The record is never written from the client with `create`/`write`: the screen calls one method, which applies every check.

```mermaid
flowchart TD
    A["Teacher taps the phone icon\nand chooses stored / not stored"] --> B["ems.student_phone_check\nset_state(line_id, state)"]
    B --> C{"Checks, server side"}
    C -->|fails| X["AccessError / UserError:\nnothing is written"]
    C -->|ok| D{"Mark already there\nfor this student and day?"}
    D -->|no| E["create the mark"]
    D -->|yes, same state| N["nothing changes"]
    D -->|yes, other state| F["write the mark\n(teacher and time of the last mark)"]
    E --> G{"state"}
    F --> G
    G -->|not_stored| H["create the issue (kind phone):\ntutor summary + student and family\nafter the usual delay"]
    G -->|stored, issue not sent yet| I["delete the issue:\nthe queued emails are cancelled"]
    G -->|stored, issue already sent| J["rectification issue:\ncorrection email, as the attendance statuses do"]
```

**Checks of `set_state()`** (what the interface hides, the server refuses; see "What a user cannot do through the interface" in the project rules):

1. The user has write access to the roll-call lines (a teacher; a secretary only reads them) and may take the roll-call of that line's session: a teacher of the class (or their substitute), a chief above them (`tutor_scope_user_ids`), any teacher on today's class (guard duty), a class they were sent to cover, or an administrator. `ems.attendance_session._check_may_take_class()` already encodes exactly this rule but as a creation constraint, so its test is extracted into one method (`_ems_user_may_take_class()`) that both it and `set_state()` call: the rule lives once. It judges `env.user`, never a context key.
2. The line is on the roll-call (`active`) and the student **was present**: a `miss`, `justified` or off-roll-call line is refused. A student who arrives late is marked by whoever teaches the class they arrive to.
3. The line's date is today (the company's day); a past day is never edited from here.
4. The line's level is one of `phone_storage_level_ids` (otherwise nothing is handled for it, same as for any other student the rule does not cover).
5. The student has no `auth_phone`: a student with the declaration signed never has a phone mark nor its issue, neither "stored" nor "not stored".
6. `state` is one of the two values.

A context key never lifts any of these: they are checked against `env.user`, and the issue is created with `sudo()` inside the method only after the checks.

---

## Notifications

"Not stored" travels through the attendance issue pipeline, so the tutor, the student and the family are told the same way as for an absence. Details of each piece in [attendance_issue.md](attendance_issue.md#phone-not-stored-issues).

| Who | When | Rule |
|-----|------|------|
| Tutor | In their daily summary, at the moment they chose | The teacher acting as the tutor now (a substitute, #748). No immediate email |
| Student | After the usual delay (`_get_notification_status_eta()`, 15 minutes by default) | Student's own email |
| Family | Same delay | Only if the student is a minor or has `auth_share`, as for every attendance notice |

A correction made before the delay ends cancels the emails; made after, a rectification is sent to the same people.

---

## Access Control

| Role | Reads | Marks |
|------|-------|-------|
| Teacher, Tutor, Department Chief, Secretary, Head of Studies / Deputy / Director | Yes (ACL read; the mark is what every teacher of the student's day sees on the roll-call anyway) | Only teachers (and above them in the hierarchy), through `set_state()`, for a class they may take (check 1); a secretary is refused |
| Administrator | Yes, plus create/write/unlink to repair data | Always |

`ir.model.access` gives read access only to the roles above; creation and changes go through the method (`sudo()` after the checks). `phone_state` on the line is computed with `sudo()`, so a user who can see the line never depends on this ACL. The model's row goes in `ACCESS_MATRIX` (`tests/test_access_matrix.py`).

---

## Frontend

- The roll-call screen (`attendance_session_view.js` and its template) adds a phone button next to the strike button of every line.
- `phone_state` decides its look: **pending** highlighted, **stored** green, **not stored** amber, **authorized** translucent and disabled. Its tooltip says who marked it and when, or, for an authorized student, that their family signed the declaration of not bringing a phone.
- Touching a pending or marked button opens two floating buttons, *stored* and *not stored*. A disabled button opens nothing. The marked one, if any, shows as chosen.
- Above the table, a summary: *Phones: N of M handled*, counting present students without `auth_phone` whose level is in the setting; if none of the session's students is, neither the summary nor any button is drawn.
- While a call is running the buttons of that line are disabled, so a double tap sends it once.
- Dates and clocks follow [timezones.md](../shared/timezones.md): the screen uses `serverNow()`, never the browser's clock.

---

## Efficiency

- Opening the roll-call: **one** extra search (`ems.student_phone_check` by student and date) for the whole session, plus the stored `auth_phone` that comes with the student's read. No query per line.
- Marking: one write and, for "not stored", the issue creation (the same cost as marking an absence).
- Volume: one row per student and day with a phone to handle, at most ~1,000 students x ~180 school days a year; indexed by `(student_id, date)` through the unique constraint, so the batch search is an index lookup.

---

## Testing

- `tests/test_student_phone_check.py` (`TransactionCase`): every check above, as the role (`with_user`) and with a forged context; the issue created, cancelled and rectified; `phone_state` of every case; the batch (query count does not grow with the number of lines).
- `tests/test_access_matrix.py`: the model's row.
- `tests/test_authorization_phone.py`: `auth_phone` follows an accepted / rejected / other-course authorization, and the phone form is only asked of students of the configured levels. `tests/test_strike.py`: the strike reason flag.
- `static/tests/tours/student_phone_check_tour.js` + `tests/test_student_phone_check_tour.py`: logged in as a teacher (least-privileged role): marks stored and not stored, sees an authorized student's disabled button, a second session of the day showing the mark.
- Time-dependent fixtures use `shift_ems_clock()`.

---

## Decisions

- The floating buttons are two round buttons beside the main one (green *stored*, amber *not stored*); the project had no ready-made pattern to reuse.
- `notify_family_now` on the phone strike reason is seeded once (`post_init_hook` and the `18.0.0.58.0` migration), never from the reasons' data file, which is re-applied on every upgrade: the centre may switch it off for that reason from the strike reason form.
- A day with a phone issue is listed in the tutor's summary on its own line, after the day's attendance issues, and never as a whole-day absence.
