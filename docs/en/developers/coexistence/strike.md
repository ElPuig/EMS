# Technical Reference: `ems.strike`

## Overview

`ems.strike` lets a teacher flag a disciplinary incident ("strike") against a student, either from the roll-call/attendance-taking view (a button to the left of the notes pencil) or, for an incident outside class (a corridor, the playground), from the **New strike** button of Coexistence → Strikes. Each strike is independent of the attendance session — just student, issuing teacher, date, reason, optional notes, and whether the incident ended with the student being kicked out of the classroom (`kicked_out`, defaults to unmarked).

Every strike notifies the student's own email always, and the group tutor always. Whether the family is also notified (subject to the same minor/`auth_share` rule used for attendance-issue notifications) depends on a configurable setting, `strike_family_notification_mode` (`res.company`): `'all'` notifies the family on every strike, `'kicked_out'` only when that strike's `kicked_out` is `True`. A reason flagged `notify_family_now` notifies the family regardless of that setting and of `kicked_out`. Every time the student's cumulative strike count is a multiple of a configurable threshold (`ems.strike_escalation_threshold`, default 3), the coexistence coordinator(s) in charge of the student are also notified (see Escalation below).

**Module files:** `models/coexistence/strike.py`, `models/coexistence/strike_reason.py`

---

## Data Model

### `ems.strike.reason`

| Field | Type | Description |
|-------|------|--------------|
| `name` | `Char` (translate) | Reason label shown in the roll-call dropdown |
| `sequence` | `Integer` | Ordering; `ems.strike_reason_other` (sequence 1) is the default, generic reason |
| `active` | `Boolean` | Archivable without deleting historical references |
| `notify_family_now` | `Boolean` | The family is notified of every strike with this reason at once, whatever `strike_family_notification_mode` says. The minor / `auth_share` rule still applies to who is notified. Shipped on for `ems.strike_reason_device_misuse` (a student caught using a phone, issue #463) |

### `ems.strike` (`_inherit = ['ems.base']` — gives `mail.thread`/chatter for free)

| Field | Type | Required | Description |
|-------|------|:--------:|--------------|
| `student_id` | `Many2one → res.partner` | Yes | Domain `contact_type = student`, `ondelete='cascade'` |
| `teacher_id` | `Many2one → hr.employee` | Yes | Issuer; defaults to the current user's employee |
| `reason_id` | `Many2one → ems.strike.reason` | Yes | Defaults to the first active reason by `sequence, name` (`_default_reason_id()`), the same one the roll-call dialog preselects; the seeded `ems.strike_reason_other` comes first |
| `date` | `Datetime` | Yes | Defaults to now (date and time of the incident); never in the future (`_check_date_not_in_future`, compared in UTC against `fields.Datetime.now()`, both naive UTC) |
| `notes` | `Text` | No | Free-text details |
| `kicked_out` | `Boolean` | No | Defaults to `False`; set by the issuing teacher in the roll-call strike dialog when the incident ended with the student being sent out of the classroom. Shown on the Coexistence form and reported in all three notification emails |
| `send_to` | `Char` (readonly) | — | Resolved recipient addresses, semicolon-separated (bookkeeping) |
| `strike_count` | `Integer` (computed, not stored) | — | Student's cumulative strike count up to and including this one, counting every strike of the student whoever issued it (computed with `sudo()`: a teacher only reads the strikes they issued, issue #1011); not shown in any view (redundant with the list itself) — used internally by `_check_escalation()` and by the escalation email's "Total strikes" line |
| `attendance_session_line_id` | `Many2one → ems.attendance_session_line` | No | Optional; set only when issued from the roll-call view, `ondelete='set null'` — the strike record is never deleted just because its session/line is |
| `group_id` | `Many2one → ems.group` (computed, stored) | — | The student's group when the strike was issued: the session line's `student_group_id` (same as the attendance reports), or the student's `main_group_id` for a strike issued outside class |
| `subject_id` | `Many2one → ems.subject` (computed, stored) | — | The session line's subject; empty for a strike issued outside class |
| `space_id` | `Many2one → ems.space` (computed, stored, "Classroom") | — | The session's classroom (`attendance_session_id.space_id`); empty for a strike issued outside class |

`group_id`/`subject_id`/`space_id` (issues #546, #570) share one compute, `_compute_session_data()`, which only depends on `student_id` and `attendance_session_line_id`: they are frozen when the strike is issued, so a later group change or session edit never rewrites an old strike. They are shown in the Coexistence → Strikes list (subject and classroom as optional columns) and on the strike's form (subject and classroom only when set). Existing strikes got them computed when the stored columns were created on upgrade; for a strike issued outside class that means the student's main group at upgrade time.

`display_name` is computed as `"{student} | {date} | {reason}"`.

**Per-session strike count (UI only):** `ems.attendance_session_line` carries the inverse `strike_ids` (`One2many`, inverse of `attendance_session_line_id`) purely so the roll-call view can show, per student row, how many strikes were issued during *that specific session* — the strike button turns solid red and displays the count instead of the icon once `strike_ids.length > 0` (`static/src/xml/backend/attendance_session_view.xml`, `.ems-av-strike-btn--has-strikes` in the matching CSS). Date/time-window matching was deliberately rejected for this: the school runs parallel sessions (e.g. a scheduled class and a guard-duty session covering the same room/time), so only an explicit link captured at creation time is unambiguous. `ems.strike`'s core identity and independence from the attendance model are otherwise unchanged — the field is optional and a strike created outside the roll-call flow (e.g. directly in the backend) is still perfectly valid with no session line at all.

The same `strike_ids` inverse also backs a computed `strike_count` (`Integer`, not stored) on `ems.attendance_session_line`, plus an `action_view_strikes()` method (same pattern as `res.partner.action_view_strikes()` below) — used by a count column + object button on the "Statuses" list of the session's own read-only form (`views/attendance/attendance_session/form.xml`, reachable from Attendance → History). Before this, a session's detail form showed no trace of any strike issued during it; the button opens `ems.action_strike_list` filtered to `attendance_session_line_id = <line>`. The button's `<i>` icon needs an explicit `vertical-align: middle` (`.o_field_widget[name="all_attendance_session_line_ids"] td.o_data_cell:has(button[name="action_view_strikes"])` in `static/src/css/backend/ems.css`) — Odoo's list rendering leaves button-column cells top-aligned by default, which looks off next to the taller `image_1920` avatar column in the same row.

**Unrelated pre-existing access-rule gap this surfaced:** opening some sessions from History raised an `AccessError` on `ems.attendance_schedule` ("Horari d'assistència"), for a teacher who could otherwise open the session fine. Cause: `rule_attendance_session_teacher_own` grants read on `ems.attendance_session_header` via `create_uid`/`template_teacher_ids`/`session_teacher_id`, but `rule_attendance_schedule_teacher_own` on the *schedule* the session points to only checked `create_uid`/`teacher_ids` (a related pass-through from `attendance_template_id.teacher_ids`) — so a teacher covering a `mode='guard'` session for a schedule whose template doesn't list them as a teacher could see the session but not the `attendance_schedule_id` field on its own form. Fixed with an additional, read-only `ir.rule` (`rule_attendance_schedule_teacher_session_read` in `security/rules/attendance.xml`) mirroring the session rule's own domain one hop out via `attendance_schedule.attendance_session_ids` — additive only (Odoo ORs same-group rules), so it widens read access without touching write/create/unlink. Covered by `tests/test_attendance_schedule.py` (new file; not a full DTON pass on `ems.attendance_schedule`, scoped to this access-rule behaviour only).

---

## CRUD Flow

```mermaid
flowchart TD
    A[Teacher clicks the strike button in the roll-call view] --> B[Dialog: reason dropdown defaults to 'Other', optional notes]
    A2[Teacher clicks New strike in Coexistence → Strikes] --> B2["action_strike_issue dialog: student, reason, kicked out, date, notes"]
    B --> W{"get_duplicate_warning(): same teacher + student + session line within strike_duplicate_window?"}
    B2 --> W
    W -- yes --> X{Teacher confirms?}
    X -- no --> B
    X -- no --> B2
    X -- yes --> C
    W -- no --> C["orm.create (roll-call) / Send = special save (dialog)"]
    C --> D[ems.strike.create override]
    D --> E[strike_count computed on read via search_count]
    D --> F["_notify(): one template per recipient kind (student / family if minor-auth_share / tutor)"]
    D --> G{"count % threshold == 0 ?"}
    G -- yes --> H["_check_escalation(): notify matching coexistence coordinator(s)"]
    G -- no --> I[Done]
```

- **Create**: two entry points, both ending in the same `create()`:
  - the roll-call button (`orm.create`), which also sets `attendance_session_line_id`;
  - the **New strike** header button of the Coexistence → Strikes list (`display="always"`, `groups="ems.group_teacher"`, so secretary never sees it), which opens `ems.action_strike_issue` (`target="new"`) on `ems.view_strike_form_issue`: student, reason, kicked out, date (defaults to now, editable for an incident noticed a bit earlier; `max_date: 'today'` greys out later days in the picker) and notes, with **Send** (`special="save"`) and **Cancel** in the footer. `teacher_id` is declared twice with complementary `groups`: editable for `ems.group_academic_admin`, `readonly="1"` for everyone else, who is the issuer through the field's default (a readonly field isn't sent on save, so the server-side default fills it) — and `rule_strike_teacher_own` rejects any other value anyway. No session line is set. The same list opened from a student's own **Strikes** button (`res.partner.action_view_strikes()`, always shown on a student's form, even at 0) carries `strike_student_id` in its context: `student_id`'s default reads it and the dialog's `student_id` is `readonly="context.get('strike_student_id')"` (`force_save`), so the dialog opens locked to that student. A custom key rather than `default_student_id` because the web client strips `default_*` keys from the list's context before running a header button (`doActionButton` in `action_service.js`).

  The list keeps `create="0"` on purpose: saving a strike emails the student, the tutor and maybe the family immediately, and Odoo's full-page form autosaves when the user navigates away, so a half-filled strike would be sent by accident. The dialog discards on close, and the list reloads itself when it closes (the list controller's `reload` option of `useViewButtons`).
- **Possible duplicate warning** (issue #554): the same strike used to be sent twice a few seconds apart, from a double click on the roll-call dialog's Send (`create()` emails everyone synchronously, so it takes a few seconds, and the button had no in-flight guard). Two layers:
  - `onStrikeSend` ignores clicks while `state.strikeSending` is set and disables the button meanwhile — this is what actually prevents the double submit (two concurrent requests would both pass the check below, since neither sees the other's uncommitted strike).
  - `ems.strike.get_duplicate_warning(student_id, teacher_id=False, line_id=False)` returns a translated warning (previous strike's local time and reason) when that teacher — the current user's employee by default — already issued a strike to that student on the same `attendance_session_line_id` (`False` for the New strike dialog, so a roll-call strike and a dialog one are never each other's duplicate, nor two strikes from different sessions) within the last `strike_duplicate_window` minutes, `False` otherwise or when the setting is `0`. It compares `create_date` (not `date`, which can be backdated) against `cr.now()`, which is what `create_date` is set from. Both entry points ask for confirmation with it: the roll-call calls it before `orm.create` and, if there is a warning, shows a `ConfirmationDialog` (closing the native `<dialog>` first, since it sits in the browser's top layer above Odoo's dialogs, and reopening it with what was typed if the teacher declines); the New strike dialog shows the non-stored `duplicate_warning` compute (new records only, recomputed on the student/teacher/line onchange) as an alert, and swaps its Send button for an identical one with `confirm=`. `create()` itself never blocks: a strike created from code, or a second one confirmed by the teacher, is legitimate.
- **Notification** (`_notify`): `_collect_recipients_by_kind()` reuses the exact minor/`auth_share` authorization rule already used by `ems.attendance_issue_status`/`ems.notice`, but keeps the three recipient kinds separate instead of flattening them — student email always; family emails from `student.relation_all_ids` filtered to `contact_type == 'family'`, only if `not student.is_adult or student.auth_share` **and** `strike_family_notification_mode` allows it (`'all'`, or `'kicked_out'` with this strike's `kicked_out = True`); the group tutor's email (`student.tutor_id.email`, via the existing `res.partner.tutor_id` related field) — student and tutor are never gated by `strike_family_notification_mode`. Each kind gets its own `mail.template` (`ems.mail_strike_notification_student` / `_family` / `_tutor`, all three defined in `mails/coexistence/strike_notification.xml`) so the wording matches who's actually reading it (e.g. the student's own copy skips the redundant "Student:" row, the tutor's copy points to the Convivencia list instead of "reply to the teacher"). All three always render a "Kicked out of class: Yes/No" line (`object.kicked_out`), regardless of the value, so the recipient knows either way. One `send_mail(force_send=True, email_values={'email_to': ...})` call per recipient address, in that recipient's own language — same pattern as `ems_attendance_issue_status.send_notification()`.
- **Escalation** (`_check_escalation`): fires every time `strike_count % strike_escalation_threshold == 0` (repeating, not one-time — e.g. at 3, 6, 9... strikes with the default threshold). Recipients come from the student, never from the teacher who issued the strike (`_escalation_coordinators()`, issue #1011; a teacher of another area found nobody): the coordinators (`ems.role_coexistence.employee_ids`, bridged from `hr.employee.public` to `hr.employee`) whose `find_head_of_studies()` is the Head of Studies / Deputy of the departments that manage the strike's group (`ems.group.managing_department_ids`, each one's `_effective_manager().find_head_of_studies()`); when no department manages the group or none of those heads has a coordinator, the ones under the student's tutor's Head of Studies (`hr.employee._ems_coexistence_coordinators()`, also used by the ex officio withdrawals); and when that finds nobody either, every coordinator, so that an escalation is never lost.
- **Read**: see Access Control below.
- **Update**: only Administrators (`ems.group_academic_admin`).
- **Delete** (issue #464): Administrators, Head of Studies / Deputy Head of Studies / Director, and Coexistence coordinators can each delete any strike centre-wide — see Access Control below.

---

## Access Control

| Role | Create | Read | Write | Delete | Group/Rule |
|------|:------:|:----:|:-----:|:------:|-------------|
| Administrator | ✓ | ✓ (all) | ✓ | ✓ | `ems.group_academic_admin` |
| Head of Studies / Deputy Head of Studies / Director | ✓ (own issued + tutees, via the teacher/tutor chain) | ✓ (all, centre-wide) | — | ✓ (all, centre-wide) | `ems.group_head_of_studies` (`group_director`/`group_academic_admin` both imply it) |
| Coexistence Manager/Administrator | — | ✓ (all, centre-wide) | — | ✓ (all, centre-wide) | `ems.group_coexistence` / `ems.group_coexistence_admin` |
| Tutor | ✓ | ✓ (own issued + tutees) | — | ✓ (own issued + tutees, issue #864) | `ems.group_tutor` (implies `group_teacher`) |
| Teacher | ✓ | ✓ (own issued only) | — | ✓ (own issued only, issue #864) | `ems.group_teacher` |

Record rules: `security/rules/coexistence.xml`. `ems.group_coexistence` is a **new, independent security group family** (its own `ir.module.category`, `category_coexistence`), not nested under the teacher/tutor/HoS hierarchy — coexistence coordinators can read and delete every strike centre-wide regardless of branch (the HoS/DHoS branch matching logic is only used to route the *escalation email*, not to gate read/delete access). `ems.role_coexistence.group_id` is wired to `ems.group_coexistence`, and `ems.role_coexistence.unipersonal` is `false` — multiple coexistence coordinators (one per HoS/DHoS branch) are expected; each gets the escalations of the students whose group's managing department hangs from their branch.

Issue #864: a teacher deletes the strikes they issued (a mistake), through `rule_strike_teacher_own` (`perm_unlink`) and the unlink right of `access_ems_strike_teacher`; a tutor, who is also a teacher, deletes those plus any strike of a tutee, whoever issued it (`rule_strike_tutor`, `perm_unlink`), and so does everybody above them in the chain (`tutor_scope_user_ids`: Department/Seminar Chief, Head of Studies, Director). Nobody else's strikes are deletable, so the list's **Delete** action never fails on a row. `ems.strike` has no `unlink` override: the email already sent to the family and the escalation are not undone.

Head of Studies' centre-wide **read** actually comes from `group_student_data_reader` (implied by `group_head_of_studies`, see `security/rules/student_data_reader.xml`'s `rule_ems_strike_student_data_reader`), not from a strike-specific rule — the same technical group that gives HoS/DHoS/Director centre-wide read access to every student's data in general (issue #448). `rule_strike_head_of_studies` (`security/rules/coexistence.xml`) only adds the **delete** permission on top, mirroring `rule_contact_head_of_studies` (`security/rules/contacts.xml`).

---

## Settings

- `strike_escalation_threshold` (`res.company`, default `3`) — "Strikes Settings" block in Settings, same pattern as `attendance_issue_status_delay`.
- `strike_duplicate_window` (`res.company`, minutes, default `1`, `0` disables) — same block; the window used by `get_duplicate_warning()` above. No migration: Odoo fills the field default into existing companies when it creates the column.
- `strike_family_notification_mode` (`res.company`, `Selection`, `'all'`/`'kicked_out'`) — same block, `widget="radio"`. Defaults to `'all'` at the field level so an installation upgrading into this version keeps its existing always-notify-the-family behaviour unchanged (no migration script needed — the plain field default is enough, via the normal schema-backfill mechanism). A brand-new installation has no prior behaviour to preserve, so `post_init_hook` (`__init__.py::_default_strike_family_notification_kicked_out`) sets it to the stricter `'kicked_out'` instead, right after data files load.

---

## Frontend

- `static/src/js/backend/attendance_session_view.js`: loads active `ems.strike.reason` records on `onWillStart`; `onStrikeClick`/`onStrikeCancel`/`onStrikeSend` mirror the existing notes-dialog handlers (`onNotesClick`/`onNotesCancel`/`onNotesSave`); `onStrikeSend` checks `get_duplicate_warning` (see CRUD Flow) and then calls `orm.create("ems.strike", [...])`, including the `kicked_out` checkbox state, guarded by `state.strikeSending` against double clicks.
- `static/src/xml/backend/attendance_session_view.xml`: `<td class="ems-av-td-strike">` (button, `fa-exclamation-triangle`) placed immediately before the notes `<td>`; `<dialog t-ref="strikeDialog">` with a reason `<select>` + optional `<textarea>` + a "Kicked out of class" checkbox (unchecked by default, reset on every open) + Send/Cancel, structurally identical to the notes dialog.
- `static/src/css/backend/attendance_session_view.css`: `.ems-av-strike-*` classes mirroring `.ems-av-notes-*`.

---

## Views

| View | File |
|------|------|
| List/Form (strikes) | `views/coexistence/strike/{list,form}.xml` |
| New strike dialog (form + `action_strike_issue`) | `views/coexistence/strike/issue.xml` (loaded before `list.xml`, whose header button references the action) |
| Menu (top-level "Convivencia") | `views/coexistence/strike/menu.xml` |
| List/Form (reasons, admin config) | `views/coexistence/strike_reason/{list,form}.xml` |
| Menu (Convivencia → Configuration → Strikes → Reasons) | `views/coexistence/strike_reason/menu.xml` |
| Student form smart button | `views/community/contact/form.xml` (`button_box`, `strike_count` → `action_view_strikes()`) |
| Session History form (per-line strike count/button) | `views/attendance/attendance_session/form.xml` (`ems.attendance_session_line.strike_count` → `action_view_strikes()`) |

---

## Mail Templates

| Template | File | Purpose |
|----------|------|---------|
| `ems.mail_strike_notification_student` | `mails/coexistence/strike_notification.xml` | Sent to the student, on every strike |
| `ems.mail_strike_notification_family` | `mails/coexistence/strike_notification.xml` | Sent to the family (if minor or `auth_share`), on every strike |
| `ems.mail_strike_notification_tutor` | `mails/coexistence/strike_notification.xml` | Sent to the group tutor, on every strike |
| `ems.mail_strike_escalation` | `mails/coexistence/strike_escalation.xml` | Coexistence coordinator escalation, sent every time the threshold multiple is reached |

All three notification templates live in the same file since they're the same underlying notification, just addressed and worded differently per recipient (not three unrelated features) — `ems.strike._notify()` picks the matching template per recipient kind returned by `_collect_recipients_by_kind()`.

---

## Data Files

| File | Purpose |
|------|---------|
| `data/main/ems.strike.reason.csv` | Seeds `ems.strike_reason_other` (default) plus a few sample reasons |

---

## Testing note

`ems.strike._notify()`/`_check_escalation()` send email synchronously (`force_send=True`) on every `create()`. Any test that creates a strike **must** patch `odoo.addons.base.models.ir_mail_server.IrMailServer.send_email` (see `tests/test_strike.py`/`tests/test_strike_tour.py`), since this environment's `ir.mail_server` records point to real, credentialed outgoing servers — Odoo's test runner does not suppress real SMTP delivery on its own.

## Follow-ups (out of scope for v1)

- No per-course-year scoping of the strike count (cumulative for the student's entire history).
- No configurable per-branch escalation recipient override beyond the HoS/DHoS-matching algorithm.

## `ems.strike.reason` DTON pass (2026-07-28)

Class renamed `ems_strike_reason` → `EmsStrikeReason` (had its own `_name`, not an
`_inherit`-only extension). New `tests/test_strike_reason.py` (5 tests: required `name`,
default `active`, `sequence`/`name` ordering, archiving doesn't disturb a strike already
referencing it, the seeded `ems.strike_reason_other` default) — no dedicated test file
existed before, only incidental use via `env.ref` in `test_strike.py`. No dev-doc changes
needed — the fields table and views table above already covered this model; no tour needed
either, since `static/tests/tours/strike_tour.js`'s reason-select step already exercises the
one place this model's data is rendered outside its own admin config screen. No bugs found.
