# Technical Reference: `ems.course_transition_wizard`

## Overview

`ems.course_transition_wizard` is the **end-of-year transition**: the single operation that closes the outgoing course and opens the incoming one. It freezes the academic history, turns graduates into archived alumni, places the returning students into their destination groups from their confirmed enrollments, and wipes the operational records of the year that just ended.

It is deliberately **scoped by study** (`study_ids`), because studies do not finish at the same time: a CFGS may be closed in June while an ESO level is still evaluating. Each run transitions the studies it is given and marks them `transitioned`; the **global course flip** (which course is "current") only happens on the run that leaves no `active` study behind.

The wizard is **preview-first**: nothing is written until a dry-run has listed the blockers, the warnings and the exact record counts, and the operator has ticked the backup checkbox. Step 8 is irreversible.

**Applying runs in the background** ([`ems.course_transition`](course_transition.md)): `action_apply()` checks the preview and launches a run, whose queue job calls `_apply_transition()`, with every step below in a single transaction.

**Module files:** `models/settings/course_transition_wizard.py`, `models/curriculum/study.py` (`transition_state`), `models/enrollment/enrollment.py` (`_ems_admit_student` latecomer branch), `views/settings/course_transition_wizard.xml`, `views/settings/form.xml`, `security/ir.model.access.csv`, `tests/test_course_transition.py`, `static/tests/tours/course_transition_tour.js`

## Hierarchy and relations

```mermaid
erDiagram
    EMS_COURSE_TRANSITION_WIZARD ||--o{ EMS_COURSE_TRANSITION_WIZARD_LINE : "line_ids (preview)"
    EMS_COURSE ||--o| EMS_COURSE_TRANSITION_WIZARD : "source_course_id / target_course_id"
    EMS_STUDY }o--o{ EMS_COURSE_TRANSITION_WIZARD : "study_ids (scope)"
    EMS_COURSE_TRANSITION_WIZARD_LINE }o--|| RES_PARTNER : "student_id"
    EMS_COURSE_TRANSITION_WIZARD_LINE }o--o| EMS_GROUP : "destination_group_id"
    RES_COMPANY ||--o| EMS_COURSE : "current_course_id (flipped)"
    EMS_STUDY ||--o| EMS_STUDY : "transition_state active/transitioned"
```

Both models are `TransientModel`: the preview is a throwaway projection, never a stored plan.

## `ems.study.transition_state`

```python
transition_state = fields.Selection(
    [('active', 'Active'), ('transitioned', 'Transitioned')],
    default='active', copy=False)
```

A new field, so **no migration script** is needed (no XML ID is renamed). It is the switch that makes a *latecomer* work: `sale.order._ems_admit_student()` places a student immediately (group + subject enrollments) when the destination study is already `transitioned`, and leaves the placement to the bulk wizard while the study is still `active`. That branch already exists in `enrollment.py`, guarded by a `getattr` because the field did not exist yet; creating the field and dropping the `getattr` activates it.

Step 5 resets every study back to `active` when the flip happens, so the next course starts clean.

## Preview (dry-run — writes nothing)

### Blockers

| Blocker | Rule |
|---------|------|
| The window is out of date | `source_course_id` is no longer the current course, or a study of `study_ids` has already been transitioned (`_outdated_reasons()`, issue #1106) |
| Target course | It exists and is different from `source_course_id` |
| Evaluation not closed | Every `ems.grade_subject` of the **last round** (max existing `round` per group·subject) of the groups in scope is in state `final`, linking the offenders to `ems.action_grade_evaluation_state_wizard` |
| Confirmed enrollment with no group | No `sale.order` of `_incoming_orders()` lacks `ems_group_id` (D13) |
| Student with no enrollment | No `missing` line whose `study_id.uses_enrollment_flow` is true (D17) |
| Origin study still evaluating | No study this run pulls a student **out of** — outside the scope and not yet `transitioned` — has an unfinalised last round (D11) |

### Warnings (informative, never blocking)

| Warning | Note |
|---------|------|
| Graduates continuing at the centre | `action = 'graduate_continue'`, **listed one by one**: they keep the graduation but are neither converted nor archived (D10) |
| Students with no destination | `transition_status = 'missing'`, **listed one by one** (D8), split by `study.uses_enrollment_flow` |
| Draft / sent enrollments in the target course | **NOT cancelled** — step 6 only touches the outgoing course. They stay open for a September confirmation |
| Incomplete evaluation | See the rule below (D9) |
| Students with no group at all | `_orphan_students()`, **listed one by one** (D18) |
| Attendance templates to archive | Including templates whose `group_ids` span studies both in and out of scope |
| Records to delete | Counts per model for step 8, grade sessions included |
| Enrollments contradicting the board | `_board_mismatches(order_index)`: students whose incoming-course enrollment contradicts the evaluation board's decision (issue #881, see [evaluation board minutes](../quality/evaluation_board_minute.md)); the enrollment is still what is applied |

### Incomplete-evaluation rule (D9)

The criterion depends on whether the group is in the **last course of its study**:

- **Not the last course** (e.g. 1st of a CFGM/CFGS): `internal_is_complete` on `ems.grade_subject_line`. Promotion to the next course is decided by the *internal* grade — the 90% awarded by the centre.
- **Last course**: `has_final`, which also demands the external (work placement) part.

The reason is that the **work placement (EM) only exists in the final course**, when students actually go to a company. Since the centre's `ems.planning` gives a 10% `external_ponderation` to first-course subjects as well, `_final_from_parts()` returns `(0, False)` for them — no final grade at all, not even a failing one. Using `has_final` everywhere would therefore report *every* first-course student as incompletely evaluated.

This mirrors the semantics already frozen in the academic history, where `ems.student.year_record.subject.state` is binary and determined by the RAs and the work placement: a failed placement fails the subject, a pending one does not.

## Apply

```mermaid
flowchart TD
    LOCK["Lock: one transition at a time<br/>_lock_transitions()"] --> SAME{"Still what the preview showed?<br/>_check_preview_still_matches()"}
    SAME -- no --> REFUSE["Refuse, nothing written"]
    SAME -- yes --> S0["0 · Academic history<br/>generate_for_students(scope, source)"] --> GUARD{"Step 0 OK?"}
    GUARD -- no --> ABORT["Nothing is applied"]
    GUARD -- yes --> S0B["0b · Planning rollover<br/>_apply_planning_rollover()"]
    S0B --> S8["8 · Last year's records are gone for everybody<br/>_apply_deletion() · IRREVERSIBLE"]
    S8 --> S1["1 · Graduates → alumni<br/>_ems_convert_to_ex_student()"]
    S1 --> S7["7 · Attendance templates, calendars,<br/>teachings · _apply_schedules()"]
    S7 --> S3["3 · Placement (group)"]
    S3 --> S4["4 · Subject enrollments"]
    S4 --> S4B["4b · Detach the unplaced<br/>main_group_id = False"]
    S4B --> S5["5 · Mark transitioned<br/>+ conditional global flip"]
    S5 --> S6["6 · Outgoing enrollments<br/>lock confirmed / cancel draft"]
    S6 --> S9["9 · Audit: message_post + CSV"]
    S9 -. "afterwards, by batches" .-> S2["2 · Graduates: portal revoked,<br/>then archived"] -.-> DEL["Hidden records deleted"]
```

Steps 3 and 4 are a single bulk call to `sale.order._ems_apply_destination_placement()`, which is already idempotent and already ordered (group before subject enrollments). Every step is scoped to `study_ids` except the flip.

### Only the preview that is on screen is applied (issue #1106)

The transition deletes the grades and the roll-calls the year records were copied from, so running it twice over the same studies would write their history again from nothing. Hiding the button once `state` is `done` does not prevent it: a second tab, a double click or an RPC call keep a preview of their own. The server checks it twice, on launching and again when the background run applies it, before anything is written:

1. **`_lock_transitions()`** takes a row lock on every `ems.study` (`FOR NO KEY UPDATE NOWAIT`, which does not hold up whoever is only referring to a study) and keeps it until the commit. Every study, not only the ones in scope, because two partial runs would still race on the flip. While another transition is running, the click is refused at once. If the other one finished after this request had started, PostgreSQL answers with a serialization error, Odoo's `retrying()` runs the request again with fresh data, and the checks below refuse it.
2. **`_outdated_reasons()`**: the outgoing course must still be the current one (after the flip every study is `active` again, so only the course tells an old window) and no study in scope may be `transitioned` (which is what tells it before the flip). It is also the first blocker of the preview.
3. **`_changed_since_preview()`** rebuilds the lines and compares student, study, group, action and destination with the ones shown. Any difference asks for a new preview: what the operator approved is that list.
4. **`_collect_blockers()`** again, since an evaluation may have been reopened meanwhile.

A preview of other studies that are still pending remains valid after a partial run. Changing the courses or the studies of the window sends it back to `draft` (`_onchange_scope()` and `write()`).

### Step 0b: planning rollover (issue #503)

`_apply_planning_rollover()` copies every [`ems.planning`](../planning/planning.md) of the
studies in scope from `source_course_id` to `target_course_id`, including its
`planning_outcome_ids` (which `copy()` does NOT duplicate on its own — a plain `one2many`
defaults to `copy=False` in this Odoo version, confirmed empirically while implementing this).
Idempotent: skips any study+subject that already has a target-course planning, so relaunching a
transition never duplicates one. Scoped to `study_ids` like every other step here, since studies
transition at different times — a study still pending never gets its planning rolled forward
until its own run.

### Why the deletion runs before everything else

The steps are numbered by the phase they belong to, not by the order they execute in: **8 runs right after the history, and before 1, 7, 3 and 4**.

- The placement creates the same kind of records for the next course: `ems.enrollment`, and with them evaluations and lines. The deletion is by student and by group, without looking at the course, so it has to come first (`test_apply_keeps_the_new_enrollments_after_the_cleanup`).
- Converting a graduate, archiving a template or placing a student all look at the student's grades and roll-calls to keep them in step. With those already hidden there is nothing to keep in step.

`_apply_deletion()` also keeps, before hiding the grades, the figures of each evaluation analysis (`ems.grade_subject._ems_archive_analysis()`, which the department analyses read afterwards, issue #917/#924), takes the students out of the rosters (`res.partner._ems_leave_rosters()`) and ends their tutorship transfers.

### Archiving attendance templates cascades to their schedule lines (step 7)

`_templates_to_archive()` (the scope minus any template whose `group_ids` span a study still out
of scope) is archived via `action_archive()`, not a bare `write({'active': False})` — the
distinction matters: `EmsAttendanceTemplate.action_archive()` is overridden to also archive
`attendance_schedule_ids`, while a plain `write()` bypasses that override entirely. An earlier
version of this method used `write()` directly, which left every archived template's schedule
lines `active=True` forever - invisible in the template's own (now-archived) form, but still
matched by `classify_external_conflicts`/`find_self_conflicts` (`ems.attendance_template`, used by
the working-schedule import wizard's own conflict screens), silently contradicting those methods'
own docstring assumption that a transitioned study has nothing active left to reconcile against.
`test_apply_archives_the_schedule_lines_of_an_archived_template` pins this down - the two older
template tests never caught it because their own `_template()` fixture creates a template with no
schedule lines at all.

### Teachers' calendars, templates and teachings (step 7)

`_migrating_calendar_blocks()` finds every active `resource.calendar.attendance` of a teacher's own calendar (never a framework) whose `group_ids` belong to a study in scope; the preview counts them (`calendar_block_count`). `_apply_schedules()` then:

1. archives the templates in scope (`_templates_to_archive()`);
2. archives those calendar blocks (`_apply_calendar_archival()`, which returns their teachers);
3. rolls those teachers onto next course's calendar (`_apply_calendar_rollover()`, below);
4. synchronises what hangs from the calendars (`_apply_schedule_sync()`);
5. archives the justifications and issues left without a live roll-call (below).

A calendar that changes synchronises its teacher at once (the automatic hook of `models/employees/working_schedule.py`). Here each calendar changes several times, so 2 and 3 run with `EMS_SKIP_AUTO_SCHEDULE_SYNC` and the synchronisation runs **once per teacher** at the end, through the same method the hook calls (`hr.employee._ems_sync_schedule_from_calendar_unless_suppressed()`): teachings, attendance templates and their schedules. A template nobody supports any more is archived and a shared one only loses the teachers who leave it, as after any other calendar change (see [`attendance_template.md`](../attendance/attendance_template.md)).

The synchronisation never touches sessions, so `_apply_schedule_sync()` archives the active sessions of every archived schedule. That is deliberately **not** limited to these teachers: a calendar archived by an earlier run brings no teacher here, and an archived schedule never has a reason to keep an active session.

### Attendance justifications and "daily issues"

The issues of the students in scope are deleted with their roll-calls. A student already out of every group (detached by an earlier run, or in a reinforcement group only) is in nobody's scope, so `_apply_attendance_records_archival()` looks at the session's own archived state instead:

- `ems.attendance_justification`: archived once its `end_date` has passed and no line of an active
  session uses it, neither in its own `attendance_session_line_ids` nor through the line's
  `attendance_justification_id`/`attendance_prevision_id`.
- `ems.attendance_issue_status`: archived directly by a domain on
  `attendance_session_line_id.attendance_session_id.active = False`. Its parent
  `attendance_issue_student`/`attendance_issue_tutor` are then archived too, once each is left with
  no active children — read via the model's own default active-filtered relation (no extra
  bookkeeping needed: "no active children left" and "the field reads empty" are the same
  observable state once the children are archived).

**Archives, never deletes** — unlike the deletion of step 8, whose records are already frozen in
the year record. These records have no such freezing step, so archiving (keeping
them findable via the "Archived" filter, matching every other attendance model in this system) is
the safer default.

### A teacher's calendar rolls onto the next course once teaching empties out

`_apply_calendar_rollover(teachers)` (step 7b, right after `_apply_calendar_archival()` — which
returns exactly the teacher set this needs, captured *before* their migrating blocks were
archived) is what actually makes a teacher's `resource_calendar_id` track the current course over
time, closing the loop `resource.calendar`'s own `employee_id`/`course_id` fields
(`working_schedule.md`) were added for:

```mermaid
flowchart TD
    T["for each teacher _apply_calendar_archival()\njust touched"] --> E{"calendar has zero\nactive TEACHING blocks left?\n(non-teaching doesn't count)"}
    E -- no, teaching remains --> Z["leave completely untouched -\ne.g. another study hasn't\ntransitioned yet"]
    E -- yes --> R{"a calendar for\n(teacher, target_course)\nalready exists?"}
    R -- yes --> U["reactivate it\n(a previous transition cycle\nalready made + archived it)"]
    R -- no --> N["create a fresh one,\nseeded from the outgoing\ncalendar's own framework"]
    U --> A["archive the outgoing calendar,\nreassign resource_calendar_id"]
    N --> A
```

- **The emptying check** (`calendar.attendance_ids.filtered(lambda a: a.active and not
  a.non_teaching)`) deliberately ignores non-teaching entries (a guard duty, a coordination
  meeting…) — a teacher who's done teaching but still has a leftover fixed commitment on their old
  calendar still rolls over; only *real teaching left* blocks it. This is what lets phases 5 and 6
  cooperate automatically without a manual trigger: a teacher only spanning studies that all
  transition together empties out and rolls immediately; one who also teaches a still-pending
  study keeps their current calendar untouched, exactly as before.
- **Reactivate before create**: searched with `active_test=False` on `(employee_id, course_id)` —
  a calendar for that exact pair can already exist, archived, from an *earlier* transition cycle
  (a teacher who left and came back, or a centre re-running a transition). Reusing it instead of
  minting a duplicate is what "one-per-(teacher, course), archived, never orphaned" (decision 5)
  actually requires in practice, not just at first creation.
- **Seeding**: a freshly *created* (not reactivated) calendar is seeded from the outgoing
  calendar's own `source_framework_id` — not unconditionally the company's default — so a teacher
  who's been following e.g. the CFGS framework keeps following it across the transition; the
  company default is only a fallback for a calendar that was never seeded from one to begin with.
- **Framework calendars are never touched** — `_migrating_calendar_blocks()` already excludes
  their attendance rows from ever counting as "migrating" in the first place (see above), but the
  `is_framework` guard here is kept anyway since this method's own precondition (being in
  `_apply_calendar_archival()`'s returned teacher set) is the only thing that would otherwise stop
  it from ever reaching a framework calendar by accident.

### What the synchronisation and the detachment take with them

- **The non-teaching rows of the calendar left behind.** `ems_working_schedule.action_archive()` archives its `attendance_ids` too: a guard duty does not count as teaching left, so it would stay active on an archived calendar and show up in every screen that reads `resource.calendar.attendance` directly. The guard duty board also filters by `calendar_id.active`.
- **The teachings and the tutorship.** `ems.teaching._sync_from_schedule()` removes the (subject, group) links the new calendar no longer has. A group's tutorship is one more `ems.teaching`, on its tutorship subject, and `ems.teaching.unlink()` clears the group's `tutor_id` when it is still that teacher's. Groups are never archived: they are reused every course.
- **The delegate and the sub-delegate** of every group in scope.

### Browsing archived templates, sessions and calendars afterwards

All three models this section's own steps archive can be found again afterwards via the search
bar's **Filters → Archived** toggle: `ems.attendance_template`/`ems.attendance_session_header`
needed the filter added by hand (see their own dev docs — Odoo does not auto-add it), while
`resource.calendar` already had it natively. A new **Course** group-by option on the "Working
Schedules" list (`working_schedule.md`) shows who taught in each course.

### Archiving the graduates (D4, step 2)

Graduates are **archived**, not just converted, consistent with issue #357 (withdrawals and alumni are both archived, mirroring how archiving an `hr.employee` asks for a departure reason).

The transition turns them into alumni, and the run revokes their portal and archives them afterwards, by batches (`ems.course_transition._retire_batch()`): it takes a while for each and the new course does not wait for it. One brought back in the meantime is left alone.

The archive goes **after** the revoke, both in `res.partner._ems_retire_graduate()`: `res.partner.write()` refuses to archive a contact still linked to an active portal user. A graduate whose revoke failed is left active and told to whoever launched the transition, and does not stop the rest. One with an open Erasmus+ mobility keeps the portal until it is closed (issue #687).

### Graduating and continuing at the centre (D10, step 2c)

Finishing a study and enrolling into another one are **independent facts, not a contradiction**. A CFGM graduate moving up to a CFGS, or a CFGS graduate starting a second one — even in another family — is both at once, and the case is high volume: the 25-26 data has 28 SMX leavers enrolled into ASIX/DAM/DAW.

Earlier versions treated it as a blocker ("a student cannot leave and come back in the same run"), which refused the whole transition. It is now derived and split:

```mermaid
flowchart TD
    G{"exit_type == 'graduation'<br/>and exit_course_id == source"} -- no --> OTHER["place / unplaced / missing"]
    G -- yes --> E{"non-cancelled sale.order<br/>in the target course?"}
    E -- no --> LEAVE["_leaving_graduates()<br/>step 2: alumni + portal revoke + archive"]
    E -- "yes, confirmed" --> STAY["_continuing_graduates()<br/>step 2c: keep student, clear exit metadata"]
    E -- "yes, draft/sent" --> PEND["_pending_graduates()<br/>step 2d: applicant, portal kept, not archived"]
```

**Nobody marks `graduate_continue`.** It is a computed preview label: the tutor only knows about the graduation, and the enrollment arrives on its own through the GEDAC assignment, so the wizard is the only place where the two facts meet.

### Why an unconfirmed offer becomes an applicant (D12, step 2d)

The three cases are not two. A graduate holding an offer **nobody has confirmed yet** can be neither placed (there is nothing to place) nor turned into alumni, and the reason is a hard constraint rather than a preference:

> #357 archives every alumnus, and `res.partner.write()` refuses to archive a contact with an active portal user. An alumnus is therefore, by construction, someone **without portal** — and `/my/gestion-matriculas` is `auth="user"`, so without portal the offer could never be confirmed. `_ems_revoke_student_portal()` makes it worse: it revokes the family's user too unless another child is still enrolled, cutting off both routes.

`applicant` is the state that already models this exact situation, and reusing it means no new machinery:

| Need | Already provided by `applicant` |
|------|--------------------------------|
| Portal access | `ems.portal.access.wizard` domain is `('contact_type', 'in', ('student', 'applicant'))`, and an applicant gets **its own** login rather than the family's |
| Sees the offer | `get_portal_enrollment()` filters by partner, state and course under `sudo()` — no `contact_type` check |
| Return path | `sale.order._ems_admit_student()` has always converted `applicant` → student on confirmation |
| Not archived | Applicants are never archived by the transition |

Conceptually it is not a workaround: an internal SMX graduate holding an ASIX offer is in the very same position as an outsider who preinscribed to ASIX. `study_id`/`level_id` follow the destination on the order so they read as an applicant of the study they are heading to; the exit metadata is cleared (they have not left, they are waiting to come in); `has_graduated` stays, which is what makes a later manual withdrawal land on alumni.

**D3 reversed:** the wizard used to offer an "archive applicants without a confirmed enrollment" checkbox. It never archived anything — the flag only ever reached a warning, no apply step consumed it — and the intent was wrong anyway: applicants with no enrollment in July are precisely the ones who may turn up in September, and now that a graduate holding an unconfirmed offer becomes an applicant itself, the sweep would have caught them too. Checkbox, counter, warning and `_declined_applicants()` are gone; summer clean-up stays manual.

**Order is load-bearing:** step 2c runs *after* `_apply_history()`, because `year_record._generate_one()` stamps how the student left the outgoing course by reading `exit_course_id` — which `_ems_convert_to_student()` clears. `has_graduated` is never touched: it is permanent (D2).

`_ems_convert_to_student()` also sets `active = True`, and `sale.order._ems_admit_student()` converts `alumni`/`withdrawal` as well as `applicant`, so the individual September path matches what the bulk `_apply_placement()` already did.

### Freezing the history on the way out of the group (D11)

`year_record._generate_one()` reads `student.main_group_id` to stamp the group, study, level and tutor of the year that ends. Step 0 therefore only reaches the students the run still sees in its own groups — and `_incoming_orders()` reaches **further than** `_scope_students()`, so a run can place a student whose origin study it is not transitioning.

Run order does not solve it. The 25-26 data has students finishing SMX to start ASIX/DAM/DAW; the symmetric case (finish ASIX start DAM, finish DAM start ASIX in the same year) makes the dependency **cyclic**, so whichever study runs first strands the other:

```mermaid
sequenceDiagram
    participant R1 as Run 1 (DAW)
    participant S as Student (SMX2A)
    participant R2 as Run 2 (SMX)
    R1->>S: _incoming_orders() reaches it, places it
    Note over S: main_group_id: SMX2A → DAW1A
    R2->>S: _scope_students() no longer sees it
    Note over S: no year record, and step 8 deletes<br/>the SMX grade sessions by group
```

So the freeze moved to `sale.order._ems_apply_destination_placement()` — the single choke point every placement goes through, bulk and individual — right **before** `main_group_id` is overwritten, passing the origin group explicitly through the new `group=` argument of `generate_for_students()`/`_generate_one()`.

`freeze_on_leaving()` is a no-op when a record for `(student, current_course)` already exists (the normal case: step 0 got there first) and when the origin study is already `transitioned` (its own run froze everybody, and the current course may already be the incoming one).

Two consequences elsewhere:

- **A blocker**, not a warning: freezing a history half-way is worse than refusing to run, so `_unclosed_origin_studies()` checks the last round of every out-of-scope origin study this run would pull someone out of. `_last_round_sessions()` now takes an optional `groups` argument so both blockers share it.
- **Step 8 takes `ems.enrollment` by group as well as by student**, for exactly the reason grade sessions already did: a student pulled out by another study's run is no longer in `_scope_students()`, and its enrollments in the outgoing groups would linger forever.

### Detaching whoever nobody placed (step 4b)

`ems.group` carries the course number but **not the academic year**, so groups are reused: a student left pointing at the outgoing group turns up next September as a member of the new cohort. Nothing used to clear it — leaving graduates lose it in step 1 and placed students have it overwritten in step 3, but everybody else kept it. On the 25-26 data that is ~107 students with no enrollment plus ~161 enrolled without a destination group.

The criterion is **who was actually placed**, not "who is still sitting in a group of the scope":

```python
stranded = (students - placed).filtered(lambda student: student.main_group_id)
```

`_apply_placement()` therefore returns the placed `res.partner` recordset instead of a count. Keying on the scope groups would detach a student promoted from 1st to 2nd year of the same study, since its destination group is in the scope too — `test_apply_keeps_the_group_of_a_student_promoted_within_the_same_study` pins that down.

`study_id` and `level_id` are deliberately **kept**: they record what the student was doing, which is what the "no destination" report and a late enrollment both read. Only the group goes.

### An unplaced student was a dead end (D13)

A `sale.order` confirmed **without** `ems_group_id` used to be a warning: *"they will be skipped"*. It was skipped indeed — and then there was no way back:

```python
# the probe that settled it
tras apply            -> no group
tras escribir el grupo -> no group          # write() had no side effect
tras action_confirm    -> UserError: "Some orders are not in a state requiring confirmation"
```

`_ems_apply_destination_placement()` only ran from `action_confirm()` and from the wizard's bulk pass, so filling the group in afterwards did nothing and the order could not be confirmed twice. The student was left with no group, no subject enrollments and no evaluation sessions, recoverable only by editing `main_group_id` by hand and creating every `ems.enrollment` one by one. On the 25-26 data that was **161 enrollments against 129 placeable ones**.

Two changes, because one alone is not enough:

- **A blocker**, not a warning. A warning is the right shape when the consequence is recoverable; this one was not.
- **`_ems_place_on_group_assignment()`**, called from `write()` when `ems_group_id` is filled in. It is deliberately narrow — `state == 'sale'`, placement is individual (below), and the student has **no** group yet. That last guard matters: `_ems_apply_destination_placement()` creates the new group's enrollments but does not remove the old ones, so re-pointing an already-placed student would leave it enrolled in two groups at once.

### The destination course of a re-enrolment (D15)

`_ems_suggest_group()` reads the destination course from `sale_order_template_id.study_year`. A **repeater** never goes through a template: they re-enrol only in what they failed, so the field is empty and the suggestion gave up before looking at a single group. On the 25-26 data that was 10 of the 51 confirmed enrollments with no destination group.

Matching their lines against a template as a whole does not work either — no template is ever a superset of them:

```
Zakariae Boukraa (SMX2D)
   Seguretat informàtica
   Muntatge i manteniment d'equips     <- module pending from an earlier course
   Matrícula El Puig Castellar         <- economic item
   Quota AMPA                          <- economic item
   Tutoria 2n SMX                      <- the one reliable handle
```

`_ems_course_from_tutorship()` uses the tutorship instead: there is exactly one per enrollment and it is course-specific (`Tutoria 2n SMX`, `T2_CFGS_ICB0_DAM`), so whichever templates sell that product pin the year down. It resolves all 10.

Ambiguity returns nothing and the group stays empty — no tutorship line, more than one, or templates disagreeing on the year. If the centre ever stopped making tutorships course-specific, the rule would simply find no answer instead of guessing wrong.

It does **not** touch the other 41: those fail because no group exists at all in the destination study/course/shift (GA1B afternoon promoting to a 2nd year that only exists in the morning, AD with no 2nd-year group at all). That is missing data, not a rule the code can improve.

### A pending subject was placed in the wrong group, not just the wrong course (D20)

D15 fixed **which group the order itself resolves to** — `Zakariae Boukraa`'s own destination is correctly `SMX2D`. It did not fix where each individual subject on that order is actually taught. `_ems_apply_destination_placement()` stamped `ems_group_id` onto **every** subject found among the order's line products, including `Muntatge i manteniment d'equips` — the module pending from an earlier course in that same worked example — which needs to be taught in a 1st-course group, not `SMX2D`.

Confirmed on this dev DB before the fix: **194 active `ems.enrollment` rows across 103 students** had a subject placed in a group of the wrong course. Independent evidence it is real, not a template-data artifact: several of the rows were for a subject literally named `Tutoria 1r AD` (1st-course tutoring), enrolled under `AD2A` (2nd course).

`ems.study._ems_subject_course(product)` generalizes the lookup `_ems_course_from_tutorship()` already did for the tutorship product to any subject: which single course's template (if exactly one) sells it. `_ems_apply_destination_placement()` now calls it per subject and, when it disagrees with the order's own group, redirects that one subject's `ems.enrollment` to `ems.group._ems_equivalent_for_course()` — an exact `acronym`+`shift` match in the target course, falling back to the first group of that study+course by the model's own order (`_order = "name"`) so a pending subject is never left unplaced (deliberately looser than D15's own "no exact match → leave empty" rule: this only decides where a student attends one class, not their home group).

A subject sold by templates of **both** courses stays on the order's own group — genuinely ambiguous, and a real case in this data (AIF's `Recursos humans i responsabilitat social corporativa` / `Sostenibilitat aplicada al sistema productiu` are sold by both `AIF-1` and `AIF-2`), so the rule declines to guess rather than pick one course over the other.

A one-time migration (`migrations/18.0.0.23.1/post-migrate.py::_reassign_misplaced_subject_enrollments`) reuses the same two methods to backfill every already-existing misplaced row, so it can never drift from the live logic. It reassigned exactly the 194 rows found during triage.

### Newcomers stop being applicants at the worst moment (D16)

`_ems_suggest_group()` picked its strategy with `contact_type == 'applicant'`. The question it means to ask is *"is there an origin group to copy the letter from?"*, and the contact type looked equivalent — but it stops being true at exactly the wrong moment: confirming the enrollment runs `_ems_admit_student()`, which turns the applicant into a student. From then on a newcomer awaiting the bulk placement matched neither branch and got no suggestion at all.

The condition is now the absence of `main_group_id`, which is what the two strategies actually differ on. It surfaced on a single student — a GEDAC applicant admitted straight into 2nd year whose destination group did not exist when she enrolled — but 150 students were one manual step away from the same hole: `student`, no group, confirmed enrollment, waiting for the transition.

### Placement is individual after the flip too (D14)

`_ems_admit_student()` keyed the individual placement on `ems_study_id.transition_state == 'transitioned'`. But step 5 puts **every** study back to `active` once nothing is pending, so in the normal end state — the whole centre transitioned — the branch was true for nobody and confirming an enrollment in September placed no one:

```
flip=True | transition_state after the flip='active' | group after confirming=NONE
```

`_ems_placement_is_individual()` now answers the real question, "has the bulk pass already happened for this enrollment?", with two ways of being true:

| Condition | Situation |
|-----------|-----------|
| `transition_state == 'transitioned'` | Partial transition: that study is done, the centre still runs the outgoing course |
| `ems_course_id == company.current_course_id` | The course has already started, so the wizard is long past |

An enrollment for a course that has not started yet is still left to the wizard.

### Nobody who confirms an enrollment is an admin (2026-09-01, in production)

Making the placement individual after the flip immediately exposed a second, older
problem: from that moment every pending confirmation actually created `ems.enrollment`
rows, and `ems.enrollment.default_get()` refuses creation to anyone outside
`ems.group_academic_admin`. Confirming a pending 26-27 enrollment answered *"Only admins
can create manual enrollments"* and placed nobody.

The placement had run under `sudo()` since it was written, precisely to get past that
guard — but `sudo()` only sets `env.su`, it does **not** make `env.user` the superuser, so
the guard kept reading the real user: the student confirming on the portal, or the
secretary confirming in the backend. The guard now lets `env.su` through, which is the
only signal that separates a form opened by hand from a placement running on somebody's
behalf. See [`contacts/enrollment.md`](../contacts/enrollment.md#default_get--admin-only-manual-creation).

### A student with no enrollment blocks, but only where enrolling is the flow (D17)

D8 originally said the opposite: list them, never block, *"in July there is no way to tell a student moving to another school from one who enrolls late"*. That reasoning still holds for **withdrawing them automatically**, which the wizard still refuses to do. It does not hold for letting the run pass without anybody looking, because two things turned out to be irreversible:

- **Graduating them afterwards is impossible.** `graduation_wizard._is_last_course()` needs `main_group_id` to tell whether the student is in the last course, and step 4b has just taken it away.
- **Withdrawing them afterwards destroys the year record** (see the withdrawal note below).

Scoping is what makes it workable. `study.uses_enrollment_flow` — computed from the study having an active `sale.order.template` — separates the two worlds, and the 25-26 data shows why a blanket blocker would be unusable:

| Study | Uses the flow | Students | With no enrollment |
|-------|---------------|----------|--------------------|
| ESO | no | 493 | **478** |
| BTX | no | 112 | **107** |
| ASIX | yes | 55 | 28 |
| SMX | yes | 130 | 9 |

ESO and BTX do not enroll through `sale.order` at all; their continuity arrives with the September Esfer@ re-import, so a missing enrollment there is the expected state and stays a warning. In a vocational cycle it is a blocker.

**A draft or sent proposal is enough** to clear it: those students are `pending`, not `missing`. The blocker only fires when there is nothing at all.

### A frozen record is never rewritten from an empty group (D18)

`year_record.generate_for_students()` is idempotent on `(student_id, course_id)`: an existing record has its content **replaced**, subject lines unlinked and all. That is what makes it safe to call repeatedly — until the student has nothing left to read.

After a run, a student the transition did not place has no `main_group_id` (step 4b) and no live grade lines (step 8 deleted them, precisely because the record replaces them). Regenerating then rewrites the record from blanks:

```
before  group=CTWS2A  study="CTWS (2026)"  1 subject
after   group=False   study=False          0 subjects
```

And the record is the **only** surviving trace of that year — the grades it copied are gone. Only a backup restores it.

It is not hypothetical: `ems.withdrawal_wizard.action_apply()` regenerates on every exit, `_current_course()` stays on the outgoing course until the global flip, and the manual tells the operator to register the leavers **after** applying the transition. The window is exactly the summer.

The guard lives in `_generate_one()` rather than in the withdrawal wizard: three callers reach it (the transition, the withdrawal wizard and `freeze_on_leaving`), and a fourth would reintroduce the bug. An explicit `group=` argument still refreshes normally, which is what `freeze_on_leaving()` relies on.

A student the transition **did** place has a group, but next course's: the record is protected there by `_ems_is_closed()` (see [`year_record.md`](../grades/year_record.md#a-closed-year-is-never-regenerated-issue-1106)).

### The preview only promises what THIS run will do (D19)

`_incoming_orders()` filters by `study_ids`, so a run places into its own studies and nothing else. A CFGM graduate moving up to a CFGS the centre has not transitioned yet is therefore **not** placed by the CFGM run — their destination study's run will do it — and step 4b detaches them in the meantime.

The preview showed the destination group anyway. On the first real SMX run all 22 `graduate_continue` lines promised ASIX1A / DAM1A / DAW1A / GA1C, and afterwards those 22 students had no group and no subject enrollments: correct behaviour, wrongly announced, on screen and in the audit CSV alike.

`_destination_of(order)` now returns the group only when the order's study is in scope **and** the order is confirmed; otherwise the column stays empty, which is what it already means for `graduate` and `missing`. A warning names them so the information is not lost:

> *N student(s) are heading to a study this run is not transitioning, so they are not placed here: they keep their enrollment and join their group when that study transitions. Meanwhile they are left with no group.*

Same defect class as `place_count` announcing 138 and moving 122 (D-pending): the preview is a promise, and every number in it has to be one the apply keeps.

#### Students with no group are reported, not hidden (D18)

`_scope_students()` captures through `main_group_id`, so an active student without one belongs
to **no run at all**, whatever studies are picked: step 0 freezes no year record for them and
step 8 cleans nothing. It is pre-existing data quality — an Esfer@ import that found no group, a
manual edit — but the transition is where it stops being recoverable: afterwards they sit among
the hundreds of students a run legitimately leaves group-less.

`study_id` is the discriminator. `_apply_detach_unplaced()` keeps it on purpose when detaching,
so **no group and no study** means nobody ever placed them. Measured on the rehearsal database
right after the full transition:

| | Students | Attendance lines | Year records |
|---|---|---|---|
| No group, with a study (detached by a run) | 646 | 0 | 653 |
| **No group and no study** | **8** | **197** | **0** |

Warning, not blocker: the run is not unsafe, and fixing the data is the operator's call. Giving
them a group or registering their withdrawal before applying is what the message asks for.

#### `place_later`, so the label matches the promise too (D17)

Withholding the destination group was only half of it: the line kept the `place` action, whose
label reads "Joins its group for the next course" — which this run does not do. The audit CSV
inherits that word, and the CSV is the reference for undoing a case by hand, so it has to be
literally true.

Confirmed enrollments heading outside `study_ids` are now a distinct action, **`place_later`**
("Joins when its own study transitions"), with its own counter. `graduate_continue` keeps its
label — those students *do* graduate, only the placement is deferred — and is still recognised
by its empty destination group.

Reproduced twice during the first full rehearsal: transitioning ESO/BTX/AO first listed 17
students as `place`, and all 17 ended the run with no group (their own studies placed them in
the second run, which is the intended flow).

### Cost of the apply (issues #1099 and #1100)

What the apply does must cost what is in scope, never (scope x everything the centre has):

- **Deleting needs an index on whatever points at the deleted rows**, or PostgreSQL reads the whole referencing table once per deleted row. `test_what_the_transition_deletes_is_looked_up_by_an_index` covers every model of `ems.course_data_mixin`.
- **`_apply_attendance_records_archival()` works on all the justifications at once**, not with one search over the roll-call lines for each.
- **The academic history reads each batch of students once** (`_ems_year_sources()`) and writes their records together (`_ems_save_years()`): an `unlink()` empties the ORM cache, so writing student by student read everything again for each.

The measured times, and how they fit in the limits of a request, are in [`course_transition.md`](course_transition.md#measured-cost).

### Conditional flip (step 5)

```mermaid
flowchart LR
    MARK["Mark study_ids as transitioned"] --> CHECK{"Any study left active?"}
    CHECK -- yes --> PARTIAL["Partial transition:<br/>no flip, list pending studies"]
    CHECK -- no --> FLIP["source.is_current = False<br/>target.is_current = True<br/>company.current_course_id = target<br/>every study back to active"]
```

`ems.course` enforces "only one current" and "only one enrollment default" through Python `@api.constrains`, not SQL, so the outgoing flag must be **cleared before** the incoming one is set.

#### The flip does not touch `is_enrollment_default` (D16)

It used to clear it on the incoming course, on the reasoning that the running course is
nobody's "next course" any more. That was wrong: enrollments keep being processed all
through September for the course that has just started, and the field is not only a
default value — it is how the module answers "which course do new enrollments belong
to". `enrollment.py`, `enrollment_proposal_wizard`, `graduation_wizard._next_course()`,
`res.partner._compute_transition_status()` and `year_record._academic_result()` all
resolve it with the same `search([('is_enrollment_default', '=', True)], limit=1)`.

Clearing it left **no course flagged at all**, so every one of those returned an empty
recordset and the "students without destination" report stopped working — with no UI to
put the flag back (`ems.course` had no view until this same issue added one).

So the incoming course now stays both `is_current` and `is_enrollment_default`. Opening
the following year's campaign is a deliberate act, not a side effect of the transition:
whoever starts it moves the flag from the course form.

### Latecomers

Students with no confirmed enrollment when their study transitions do **not** block. Step 0 archives their history, step 8 cleans their operational records and steps 3-4 skip them, so they end up as `student` with no group and `transition_status = 'missing'`. If they enroll later, `action_confirm()` → `_ems_admit_student()` → the now-active `transitioned` branch places them on their own.

Marking a genuine leaver as withdrawn stays **manual** (`ems.withdrawal_wizard`), by design: in July there is no way to tell a student moving to another school from one who simply enrolls late. The D8 listing exists precisely so that list is on screen when the transition finishes.

## Access control

| Group | Preview | Apply | Notes |
|-------|---------|-------|-------|
| `ems.group_academic_admin` | ✅ | ✅ | Sole owner of the wizard and of the Settings button (D1); already owns the grade-session state wizard the preview links to |
| `ems.group_secretary` | ❌ | ❌ | Manages enrollments, not the academic calendar |
| `ems.group_tutor` / teachers | ❌ | ❌ | — |
| Portal / families | ❌ | ❌ | — |

The wizard writes through `sudo()` where the reused helpers already do (`_ems_apply_destination_placement`, `_apply_deletion`): the operator is an academic admin, not necessarily a grades or attendance manager.

## Safeguards

- **Backup checkbox** — a single mandatory confirmation ("I have taken a backup") enables Apply.
- **Step 0 gates step 8** — the operational records are only deleted once the history has been frozen.
- **One transaction** — an interrupted transition leaves nothing behind (only the portal of the graduates and the deletion of records nobody sees go afterwards), and one that finished cannot be applied again (see "Only the preview that is on screen is applied").
- **Second line of defence** — the year record generator never rewrites a closed year, whoever calls it.
- **Next course's records never clash** with the hidden ones still to be deleted: the course is part of their unique constraints.
- **`has_graduated` is permanent** — never reset, and readonly on the contact form (D2).

### The blocking overlay is shared with the grade wizards

`static/src/js/backend/blocking_action_form.js` exposes `blockingActionFormView(messages)`, a
form-view factory that blocks the UI on the named buttons and unblocks in
`afterExecuteActionButton` (which Odoo calls even when the action raised, so a failure cannot
leave the screen stuck — proven by the import wizard's error-dialog tour). It backs grade session creation, grade session state change, the Esfer@ grade import, the
working schedules import and the contact data request assistant.

The transition does not need it: it runs in the background and its own screen (`course_transition_form.js`) reads the progress again every 3 seconds while it lasts.
