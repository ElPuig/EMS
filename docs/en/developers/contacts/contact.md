# Technical Reference: `res.partner` (EMS contact) / `ems.student.benefit` / `ems.contact.relation.wizard`

## Overview

EMS does not define its own "contact" model: every student, family member, applicant, alumnus, withdrawal and external provider is a `res.partner` record, distinguished by `contact_type`. `models/contacts/contact.py` extends `res.partner` (`_inherit`) with the whole EMS-specific surface: lifecycle, academic placement, benefits/exemptions, authorizations, portal-access side effects and Google Workspace triggers. The same file also defines `ems.student.benefit`, a satellite one2many owned by a student.

**Module files:**
- `models/contacts/contact.py` — `ResPartner` (`_inherit = 'res.partner'`), `EmsStudentBenefit`
- `models/contacts/coming_of_age.py` — `ResPartnerComingOfAge`, the daily check and hook for students turning 18 (`ADULT_AGE`, shared with `is_adult`; see [Students coming of age](coming_of_age.md))
- `models/contacts/contact_relation.py` — `EmsContactRelationWizard`, `ResPartnerRelationAll` (`_inherit = 'res.partner.relation.all'`, from the `partner_multi_relation` OCA module)
- `models/contacts/google_workspace_integration.py` — `ResPartnerGoogleWorkspace`, the corporate-account side of the lifecycle (not covered here — see [Google Workspace student integration](google_workspace_student.md))

Related docs: [`ems.group`](group.md) (`main_group_id`), [Enrollment benefits](../enrollment/enrollment_benefits.md) (`ems.student.benefit` vs `sale.order`/invoice interaction), [Graduation & withdrawal wizards](exit_wizards.md) (deferred graduation mark vs immediate withdrawal cascade).

---

## Contact lifecycle

```mermaid
stateDiagram-v2
    [*] --> applicant: preinscription (GEDAC import)
    applicant --> student: admission (sale.order confirmed)
    student --> alumni: graduation (has_graduated=True)
    student --> withdrawal: withdrawal wizard, exit_kind='withdrawal'
    student --> expelled: withdrawal wizard, exit_kind='expulsion'
    alumni --> student: re-enrolment (_ems_convert_to_student)
    withdrawal --> student: re-enrolment (_ems_convert_to_student)
    expelled --> student: re-enrolment (_ems_convert_to_student)
    [*] --> family: parent_id of a student
    [*] --> provider: parent_id of a provider
```

`contact_type` also has three lifecycle-independent values not shown above: `family`, `provider` and `company` (a collaborating company where students do their workplace training, issue #835, see [`certificate.md`](../certificates/certificate.md)), auto-assigned in `create()` from the parent contact's own `contact_type` whenever `parent_id` is set (a child contact of a student becomes `family`; of a provider or a company, the same type as its parent — see `create()`'s inline note on why this can't rely on the value arriving from the popup form). A company shows the same company fields as a provider, both with their VAT number (`vat`, on the company itself, not on its contact people); the VET coordinator edits it (`can_edit_company`, `rule_contact_vet_coordinator_company`).

`has_graduated` is a **permanent** mark, set once by the graduation wizard and never cleared — it is what `_ems_convert_to_ex_student()` uses to decide `alumni` vs `withdrawal` on exit, even after a later re-enrolment. **`expelled` (added 2026-08-01) overrides this entirely**: `_ems_convert_to_ex_student(kind='expulsion')`, called only by the withdrawal wizard when the admin picks "Expulsion", always produces `contact_type = 'expelled'` regardless of `has_graduated` — see [Graduation & withdrawal wizards](exit_wizards.md#exit_kind--withdrawal-vs-expulsion-added-2026-08-01) for the full `exit_kind` design (and why it required a full audit of every place `contact_type` was filtered/branched on before adding the new value).

### `_sync_category()`

Every lifecycle transition re-tags `category_id` via a fixed map (`contact_type` → `res.partner.category` XML ID). `student`, `applicant`, `alumni`, `withdrawal` and `expelled` all additionally carry the shared `ems.partner_category_student` marker — this is what keeps family-relation domains (which pin the right-hand side to `partner_category_student`) valid across the whole lifecycle, not just while `contact_type == 'student'`. `_ems_resync_lifecycle_categories()` is a `@api.model` idempotent heal, invoked from a data `<function>` on upgrade, for partners created before this shared marker existed.

### `archived_reason_label` / `archived_reason_color`

Feed the shared `ems_archived_reason_ribbon` field widget (`static/src/js/backend/archived_reason_ribbon_field.js`, also used by `hr.employee` — see [`employee.md`](../employees/employee.md)) on both `views/community/contact/{form,kanban}.xml`: `_compute_archived_reason()` (`@api.depends('contact_type')`) returns `(_("Alumni"), '#4C7A5D')` / `(_("Withdrawal"), '#C97B3D')` / `(_("Expelled"), False)` for the three lifecycle-exit values, `(False, False)` for anything else (`student`/`family`/`provider`/`applicant`) — the native "Archived" ribbon (`base.view_partner_form`) is adjusted, not replaced, to only show for that last group (`invisible="active or archived_reason_label"`).

This **must be a real compute, not a plain `related=`**, unlike `hr.employee`'s equivalent (see [`employee.md`](../employees/employee.md)): `contact_type` has six possible values and only three are ribbon-worthy, so something has to decide which — a `related=` field always mirrors its target 1:1, with no way to express "but only for these values, otherwise nothing." `expelled`'s color is deliberately `False` (falls back to the widget's own default red, `#dc3545`) — same reasoning as leaving `hr.departure.reason`'s "Fired" record uncolored: severity that's already self-evident doesn't need a bespoke color to make the point.

---

## `ems.student.benefit`

| Field | Type | Notes |
|-------|------|-------|
| `student_id` | `Many2one → res.partner` | required, `ondelete='cascade'` |
| `benefit_type` | `Selection` (7 values) | required |
| `category` | `Selection` (`bonification`/`exemption`), computed, stored | `@api.depends('benefit_type')` — see mapping in `_compute_category` |
| `document` | `Binary` | required (supporting document) |
| `renewal_date` | `Date` | defaulted by `_onchange_benefit_type` (9 months for `scholarship`, 2 years otherwise) — a one-time UI convenience, not a stored compute, so it stays user-editable afterwards |

`res.partner.stored_benefit_status` aggregates a student's `benefit_ids` into `none`/`bonification`/`exemption` (exemption wins if both are present). **The interaction between a benefit and an already-confirmed enrollment's invoice — draft orders react live, confirmed orders freeze — is documented in full in [Enrollment benefits](../enrollment/enrollment_benefits.md); `tests/test_enrollment_benefit.py` is the authoritative test coverage for that interaction**, not `tests/test_contact.py`.

---

## Student notes: public and private (issue #511)

A student's form shows two notes tabs instead of the native "Internal Notes" one (which every other contact type keeps as is):

| Tab | Field | Who reads it | Who writes it |
|-----|-------|--------------|---------------|
| Public notes (teachers) | `comment` (native `res.partner` field) | Every teacher (`rule_contact_teacher`) | Whoever may write the partner and is not `read_only_user` (academic admin, secretary, Head of Studies, the student's tutor scope) |
| Private notes (tutoring) | `private_notes` (non-stored compute) | The student's tutor, every chief above them (`hr.employee.tutor_scope_user_ids`: Seminar/Department Chief, their Head of Studies, the Director), guidance (`group_orientation`), coexistence (`group_coexistence`), academic admin | The same people |

```mermaid
flowchart LR
    Form["Student form<br/>private_notes"] -->|"read: _compute_private_notes"| Check{"_ems_can_access_private_notes()"}
    Form -->|"create()/write() pop the value"| Store["_ems_store_private_notes()"]
    Store --> Check
    Check -->|"yes, as sudo"| Note[("ems.student.private_note<br/>one per student")]
    Check -->|"no"| Empty["read: empty<br/>write: AccessError"]
```

- **Storage** is `ems.student.private_note` (`partner_id` unique, `ondelete='cascade'`; `notes` Html), not a column on `res.partner`: every teacher reads every student, so a plain partner field would leak to all of them. Only the academic admin has access rights on the model; everyone else reaches it only through `res.partner.private_notes`, read and written as superuser once `_ems_can_access_private_notes()` has accepted the current user for *that* student.
- **`_ems_can_access_private_notes()`** is the single source of truth: `PRIVATE_NOTES_GROUPS` (`group_academic_admin`, `group_orientation`, `group_coexistence`) or `ems.base.user_acts_as_tutor(self, self.tutor_id)`, so the tutor side follows the real chain of command (see "Tutor scope" in [role_hierarchy.md](../employees/role_hierarchy.md)) — another Department Chief or Head of Studies outside the tutor's branch is rejected even though their group can write the partner. The scope follows the student's *current* tutor: when the group's tutor changes, the new tutor takes over and the old one loses access.
- **Writes bypass `res.partner.write()`'s own access check on purpose**: `write()` pops `private_notes` first and stores it through `_ems_store_private_notes()`, calling `super()` only if other values remain. That is what lets guidance and coexistence write the private notes of a student whose partner record they cannot write (`rule_contact_tutor` only covers their own tutorands). `create()` does the same after the partner exists. Since the value lives outside `res.partner`, `_ems_store_private_notes()` invalidates the compute's cache itself.
- **`comment` is restricted to internal users** (`groups='base.group_user'`, redefined on `res.partner`): a portal student or family can read their own partner record (native portal rule), so without it they could read their own public notes over RPC. Nothing on the portal renders it. Each tab carries a short muted line above the editor stating who can see those notes, which is what this restriction backs up.
- `can_access_private_notes` (same compute) hides the tab for everyone else; the field is also empty for them, so neither `read()` nor an export exposes it. Neither field is tracked, so nothing reaches the chatter.

Tests: `tests/test_student_private_note.py` (access matrix, create/write, direct model access denied, tutor change) and `tests/test_student_private_note_tour.py` (tutor edits the private tab; a plain teacher reads the public tab and never gets the private one).

---

## Tutorship transfer (issue #807)

A student enrolled in 2nd year with 1st-year subjects pending may drop every 2nd-year subject
and attend only 1st. In Esfer@ they stay in their 2nd-year group, with its tutor, who still
grades them there; but the follow-up (family, absences, strikes, student walkouts, the daily
summary) belongs to the 1st-year tutor. `res.partner.transferred_group_id` ("Tutorship
transferred to") records it:

```mermaid
flowchart LR
    S["res.partner (student)"] -->|"main_group_id<br/>(Esfer@: enrollment, grades,<br/>year record, schedule declaration)"| M["ems.group 2nd A"]
    S -->|"transferred_group_id"| T["ems.group 1st A"]
    S -->|"tutorship_group_id =<br/>transferred_group_id or main_group_id"| T
    T -->|"tutor_id"| NT["hr.employee<br/>(student's tutor_id)"]
    M -->|"tutor_id"| OT["hr.employee<br/>(official_tutor_id)"]
```

| Field | Kind | Notes |
|-------|------|-------|
| `transferred_group_id` | Many2one `ems.group`, indexed | Empty = no transfer. A main group of the student's own study other than `main_group_id` (`_check_transferred_group`; e.g. SMX2A to SMX1C, never to DAW2A). A change of main group that no longer fits (no group, the transferred one, another study) ends it before the write (`_ems_end_stale_tutorship_transfers`). Only academic administration, the secretary's office and Heads of Studies/Deputies/Director write it (`_ems_user_can_transfer_tutorship()`, checked in `write()`, mirrored by `can_transfer_tutorship` on the form). |
| `tutorship_group_id` | stored compute | `transferred_group_id or main_group_id`: the group the student attends with. |
| `tutor_id` | stored related `tutorship_group_id.tutor_id` | The student's tutor for everything a tutor does. Stored so the record rules matching on `tutor_id.tutor_scope_user_ids` resolve it in SQL, and recomputed when either group's tutor changes. `write()` drops it: a tutor is changed on the group. |
| `official_tutor_id` | related `main_group_id.tutor_id` | Shown on the form, under the tutor, only while a transfer is set ("Official tutor (Esfer@)"). |

**Why one field and no co-tutors.** Every tutor rule (about 40 record rules), every
`user_acts_as_tutor(self, student.tutor_id)` check and every tutor notice already went through
`res.partner.tutor_id`, so pointing it at the transferred group's tutor moves all of them with no
other change. The official tutor keeps what goes by group, not by student: grade sessions, the
evaluation matrix and the year record read `group.tutor_id`. Co-tutors (two tutors with the same
rights) were considered and left out: there is no such case today, and if one comes it will be
per group, not per student.

**What follows `tutorship_group_id` instead of `main_group_id`:** the "My students" facet
(`_ems_my_students_domain`), the students a walkout proposal gathers and the school hours its
emails wait for (`ems.student_walkout`), and the tutorship survey's group and tutor in LimeSurvey.
The places that used to read `main_group_id.tutor_id` directly (justifications, attendance notices,
expected withdrawals, the ex officio withdrawal case file, Erasmus+ notices and appeals, the
portal profile) now read `tutor_id`. Everything else keeps the main group: enrollment placement,
the schedule declaration, the shift and break period.

**Schedule.** Nothing specific: the student's schedule comes from their subject enrollments, so
dropping the 2nd-year tutorship and enrolling the 1st-year one (in the 1st-year group) is what
makes only the latter show.

**End of a transfer.** Cleared by `_ems_clear_operational_records()` (a withdrawal, and the
course transition for every student in its scope: a transfer belongs to one year), and when the
student's main group changes to the transferred group, to another study's or to none. Covered by
`tests/test_student_tutorship_transfer.py` and `tests/test_student_tutorship_transfer_tour.py`.

## Birth date of a student (issue #640)

Without a `birth_date` EMS takes a student for a minor (`is_adult` is `False`): the family keeps managing the portal, receives the notices meant for a minor, and the Google account stays in the minors' OU. So:

- **Enrollment confirmation** (`sale.order.action_confirm()`): an enrollment (`ems_study_id` set) whose `partner_id` has no `birth_date` is refused with a `ValidationError` naming the students. It is the step that turns an applicant (or a returning ex-student) into a student, and it covers the backend and the portal alike. The GEDAC import cannot provide the date: its export has no birth date column.
- **Portal** (`controllers/portal_enrollment.py`, `portal_enrollment_confirm`): when the student has no birth date, the confirmation form shows a required date input (`views/portal/portal_enrollment_draft.xml`, `.o_ems_portal_birth_date`; required only for the confirm button, not for sending comments). The value is checked by `res.partner._ems_portal_birth_date()` (a past day, at most 100 years ago) and written before `action_confirm()`; a missing or implausible one redirects with `?error=missing_birth_date`, which the page shows.
- **Student form**: `birth_date` is required on a **new** student only (`not id`, like the IDALU). On an existing one it would block every header button, since the web client validates required fields before running any button, even with no change. An existing student without it shows a warning at the top of the form instead (secretariat and administration), and the **Without birth date** search filter lists them.
- Other paths that write `contact_type = 'student'` (course transition, undoing a withdrawal, the Esfera import) are not blocked: a single student without a date must not stop a bulk process.

## Key computed/derived fields on `res.partner`

| Field | Depends on | Notes |
|-------|-----------|-------|
| `is_adult` | `birth_date` | `>= 18` years via `relativedelta`; `False` if no birth date. That is why nobody becomes a student without one (issue #640, see below) |
| `strike_count` | `strike_ids` | `len()` of `ems.strike` records |
| `transition_status` | `contact_type`, `exit_type`, next-course `sale_order_ids` | `enrolled` / `unplaced` / `graduated` / `former` / `missing`; computed in batch (one read of the next-course enrollments for all the rows); searchable via `_search_transition_status`, which returns the same rules as a domain (`_ems_transition_status_domain()`: `any`/`not any` on the live next-course `sale_order_ids`), so the database resolves it in one query. The "next course" is the enrollment-default one (`_ems_transition_course()`). Only students and ex-students are found by status. `tests/test_exit_management.py` checks that search and compute agree on every status and operator, with and without a next course. |
| `is_my_student` | (not stored) | `True` when the student belongs to one of the current user's own groups. Searchable via `_search_is_my_student`; backs the "My students" search filter that the Students action applies by default. See below. |
| `auth_image` / `auth_trip` / `auth_healt` / `auth_share` / `auth_leave` / `auth_phone` | current-course `sale_order_ids.ems_authorization_ids` | One `ems.authorization` per template per order; `True` only if `status == 'yes'` for that `auth_type` in the **current** course |
| `ems_authorization_ids` | (not stored) | Current-course authorizations across the student's `sale.order`s — feeds the badges above |
| `ems_current_enrollment_id` | (not stored) | The student's `sale.order` for the enrollment-default (or else current) course, in `draft/sent/sale` state |
| `stored_benefit_status` | `benefit_ids`, `benefit_ids.category` | Stored. See `ems.student.benefit` above; a value sent by the client is ignored, like `tutor_id` (`STORED_CALCULATED_FIELDS`) |
| `benefit_status` / `special_needs` | `stored_benefit_status` / `stored_special_needs`, the user | Not stored: what the current user may see of each. See "Details only some users see" below |
| `has_special_needs` | `stored_special_needs` | All a teacher outside the student's tutor scope gets of the support needs |
| `archived_reason_label` / `archived_reason_color` | `contact_type` | Feeds the `ems_archived_reason_ribbon` field widget (form + kanban) — see "Contact lifecycle" above |

> `ems_authorization_ids`/`ems_current_enrollment_id`/`auth_*` sit at the boundary with [`ems.authorization*`](../enrollment/authorization.md) (`models/enrollment/authorization.py`). `_compute_ems_authorization_ids` was missing its `@api.depends` entirely (a real bug — a non-stored compute field with no dependencies never gets invalidated by later writes in the same transaction) — found and fixed during that model group's own DTON pass, not this one; see that doc's "res.partner auth booleans" section.

### `is_my_student` / `_search_is_my_student` — the teacher's own students (issue #421)

The Students action (`ems.action_student_kanban`) used to open on every student in the centre.
It now applies a second default facet, `search_default_my_students`, so a teacher lands on the
students of the groups they actually work with.

**What counts as "one of my groups"** is the union of two sources, resolved by
`hr.employee._get_own_groups()` (`models/employees/employee.py`) so the compute and the search
cannot drift apart:

```mermaid
flowchart LR
    U["res.users<br/>(current user)"] --> E["hr.employee"]
    E -->|"teaching_ids.group_id"| G["ems.group"]
    E -->|"tutorship_ids"| G
    G -->|"tutorship_group_id<br/>(main group, or the transferred one)"| S["res.partner<br/>(student)"]
    G -->|"ems.enrollment<br/>(group + subject)"| S
```

- `teaching_ids.group_id` — every group the employee teaches, main **or** reinforcement.
  A tutoring assignment is normally already in here, as an ordinary `ems.teaching` row on the
  group's tutorship subject (`ems.subject.is_tutorship`).
- `tutorship_ids` — the already-existing `One2many` inverse of `ems.group.tutor_id`. Needed on
  top of the above because a tutor set **by hand** on the group form has no matching
  `ems.teaching` row. Not hypothetical: 6 groups were in exactly that state when this was
  written, 2 of them with students.

**The two student-membership branches are deliberately of different width.**

`main_group_id` covers the groups themselves: everyone whose main group is one of mine,
whatever they happen to be enrolled in there. It is a plain many2one, pushed straight into the
domain.

`ems.enrollment` covers the students who reach one of my groups **without** it being their main
one — a **reinforcement** group (nobody's main group is a reinforcement one, and its students
are attached through `ems.enrollment` only: 17 students in this centre's only such group at the
time of writing, 0 via `main_group_id`) and a **repeater** carrying a failed subject down into a
lower course's group. This branch matches the exact `(group_id, subject_id)` pairs the employee
teaches — the ternary `ems.enrollment` mirrors from `ems.teaching` — and resolves the student
ids in Python.

> Matching that second branch on the **group alone** was the shipped behaviour for about an
> hour, and it was too wide: a teacher of SMX1A/SMX1B was shown 19 students of SMX2A/SMX2B whose
> only link to them was some *other* teacher's subject taught in SMX1A/SMX1B. Only 4 of those 19
> survive the pair match, and they are exactly the repeaters sitting in one of this teacher's
> own classes. Nobody is lost to the tightening: an SMX1A student enrolled in none of that
> teacher's subjects is still matched by `main_group_id`.

The pairs come from `teaching_ids` alone, not from `_get_own_groups()`: a group that is only in
scope because the employee **tutors** it contributes no subject of theirs, and its tutorands are
already covered by the `main_group_id` branch.

Reading enrolments needs `active_test=False`, since the action itself runs with
`active_test: False` so archived alumni/withdrawals stay reachable once the `students_only`
facet is removed.

**A user with no groups at all is not filtered.** `_search_is_my_student` returns an **empty
domain** (not `[('id', 'in', [])]`) when the employee teaches and tutors nothing, so
administration and secretariat keep seeing every student even though the default facet is
applied to them too. This is deliberate: an `ir.actions.act_window`'s `context` is a string
evaluated **client-side** and has no ORM access, so it cannot decide per user whether to add
`search_default_my_students`. Making the *search* inert for those users is what keeps the action
a plain `act_window` — the alternative (an `ir.actions.server` building the context in Python)
would have had to be threaded through both menu items and would diverge from the
`/odoo/action-ems.action_student_kanban` URL that nine browser tours navigate to.

Accepted trade-off: those users do see an inert "My students" facet in the search bar. Head of
studies and Orientation get no exemption either — if they also teach, they open on their own
groups and clear the facet when they need the whole cohort.

**The filter must sit in its own group in the search view** (wrapped in `<separator/>`).
Adjacent `<filter>` elements are ORed together, so placing it next to `students_only` /
`former_students` would have widened the result set instead of narrowing it.

Rejected alternative: filtering **only** through `ems.enrollment`. Enrolment coverage is uneven
— FP has rows, ESO/BTX/PFI largely do not — so ESO/BTX teachers would have seen nothing. As the
*second* branch of an `OR` it is safe: it only ever adds students on top of the `main_group_id`
one, never takes any away.

### `_compute_group_data(values)`

Not a `@api.depends` compute — a **vals-mutation helper** called from both `create()` and `write()` before the actual `super()` call: if `main_group_id` is present in the incoming vals, it derives and injects `level_id`/`study_id` from that group; if only `study_id` is present, it derives `level_id`. Keeps the three fields from ever disagreeing regardless of which one the caller set. The client-side `_onchange_level_id`/`_onchange_study_id` mirror this in the form (clearing the now-stale child field the moment a parent field changes) but are pure UI convenience — `_compute_group_data` is what makes the guarantee hold for any programmatic write (RPC, import, wizard).

```mermaid
flowchart LR
    A["create()/write() vals"] --> B{"main_group_id in vals?"}
    B -- yes --> C["vals.level_id = group.level_id\nvals.study_id = group.study_id"]
    B -- no --> D{"study_id in vals?"}
    D -- yes --> E["vals.level_id = study.level_id"]
```

### `_migrate_enrollments_on_group_change(old_main_groups)` — a tutor moving a student between groups (issue #395)

A tutor's own tutorands' `main_group_id` field is no longer locked by `is_tutor_readonly` on the form (see "Access Control" below) — a tutor can move a student from one group to another (e.g. group A to group B, within the same study/level; `study_id` stays tutor-locked so the study itself can never change this way). `write()` reacts to that change: **before** calling `super().write()` it captures `{partner.id: partner.main_group_id}` for every partner about to have `main_group_id` written (skipped entirely if `env.su`, see below); **after** the write, `_migrate_enrollments_on_group_change()` compares each partner's captured old value against its new one and, for every real A→B change, calls [`ems.enrollment._ems_move_group(partner, old_group, new_group)`](enrollment.md#_ems_move_groupstudent-old_group-new_group--following-a-students-group-change-issue-395) — which repoints that student's subject enrollments (and, through its own reused `create()`/`unlink()`, their attendance-schedule rosters and open grade-session lines) from the old group to the new one. A partner with no previous group (a first placement) or whose group ends up unchanged is skipped — see `_ems_refresh_enrollments_from_template()` below for what happens instead when `study_id` is also being set on that same first placement.

**`env.su` is what keeps this from firing on `sale.order._ems_apply_destination_placement()`** (course transition / enrollment-placement confirmation), which also writes `main_group_id` but deliberately does *not* want the outgoing group's enrollments touched (they are the ending year's history) — that flow always writes via `sudo()`. See `_ems_move_group`'s own doc for the full reasoning and the mirrored `env.su` check `ems.enrollment.default_get()` already uses for the same purpose.

Applies to **any** interactive change of `main_group_id`, not only when a tutor does it — admin/secretary editing the same field, or a bulk student CSV re-import updating an existing student's group, are the same real-world event ("this student's group changed") and get the same cascade; this is what closes a pre-existing gap where changing `main_group_id` never used to move a student's subject enrollments at all, regardless of who changed it.

**`main_group_pending_change` — pre-save warning (issue #395).** A `compute='_compute_main_group_pending_change'`, `@api.depends('main_group_id')` boolean, `store=False`, feeding a yellow `alert alert-warning` banner at the top of the Studies tab's "Enrollment Data" section (`views/community/contact/form.xml`). Compares `partner.main_group_id` (the live, possibly-unsaved on-screen value) against `partner._origin.main_group_id` (the actually-persisted one): `_origin` is what keeps this reactive to an in-progress form edit *before* Save, rather than only reflecting the outcome after the fact like `_migrate_enrollments_on_group_change` itself does — the same distinction `docs/en/developers/enrollment/enrollment.md`'s `NewId(origin=...)` note describes for onchange-time virtual records. `False` whenever there is no real old group (first placement) or the edited value matches the persisted one (including "changed then changed back" within the same edit session). Covered by `tests/test_contact.py`'s `test_main_group_pending_change_*` (built via `self.env['res.partner'].new({}, origin=student)`, the lower-level equivalent of editing the field in a `Form()`/browser without saving) and exercised visually by `tests/test_contact_group_change_tour.py`.

### `_ems_refresh_enrollments_from_template()` — regenerating subject enrollments on a study change (also fires at creation time)

Secretary report: changing a student's `study_id` left `ems.enrollment` untouched — the student kept the old study's subject rows (or none at all) instead of picking up the new study's curriculum. `write()` reacts to an interactive `study_id` change the same way it already reacts to a `main_group_id` change above, but resolves the destination itself instead of only migrating what already exists:

```mermaid
flowchart TD
    A["write(values)"] --> B{"'study_id' in values,\nnot env.su,\nstudy_id actually changes,\neffective contact_type == 'student'?"}
    B -- no --> Z["unchanged: derive level_id only\n(_compute_group_data)"]
    B -- yes --> C{"main_group_id given\nAND partner already\nhad a group?"}
    C -- yes --> Y["excluded here - handled by\n_migrate_enrollments_on_group_change\ninstead (repoints OLD enrollments)"]
    C -- no --> D{"main_group_id\ngiven explicitly?"}
    D -- yes --> F
    D -- no --> E["values['main_group_id'] =\n_ems_auto_group_for_study(study_id).id"]
    E --> F["super().write(values)"]
    F --> G["candidate._ems_refresh_enrollments_from_template()"]
```

- **Group resolution:** if the caller didn't give `main_group_id` explicitly, the first `ems.group` alphabetically for the new study is auto-picked (`_ems_auto_group_for_study(study_id)`, shared with `create()` below) — no course filter needed, since a main group's own `name` is built as `study.acronym + course + acronym` (see [`group.md`](group.md)), so ordering by `name` within the study already lands on its lowest course first. Resolved explicitly either way (a found group, or `False`) rather than left as whatever it already was: a direct `write()` bypassing the form's own `_onchange_study_id` (client-side only) would otherwise leave `main_group_id` stuck on a group belonging to the *old* study — the same "incongruence between main_group, level and studies" `_compute_group_data` already guards against for every other path. If the caller *did* give `main_group_id` explicitly, it's used as-is — see the next point for when that still triggers a template refresh.
- **Template lookup:** [`sale.order.template._ems_find_for(study, course)`](../enrollment/enrollment_template.md#_ems_find_forstudy-course) — an exact `(ems_study_id, study_year)` match, unlike `enrollment_proposal_wizard._ems_templates_for()`'s multi-student/course-floor candidate list for a human to pick from in a dropdown. Nothing enforces a single template per study+course; the first one found is used if more than one matches.
- **Subject/group resolution mirrors `sale.order._ems_apply_destination_placement()`** ([`../enrollment/enrollment.md`](../enrollment/enrollment.md)): each template line's product is resolved back to its `ems.subject`, and `ems.study._ems_subject_course()` + `ems.group._ems_equivalent_for_course()` place a subject taught in a different course into that course's equivalent group instead of the main one. Idempotent — an existing `(student, group, subject)` triple already matching the template is left untouched.
- **Stale enrollments:** any of the student's existing rows not part of the new template's set are removed, *unless* the student already has scored grades on that row (`ems.grade_subject._ems_has_scored_grades`), in which case it is left alone and a chatter note lists which subjects were kept as-is.
- **Scoped narrowly, on purpose:**
  - *An explicit `main_group_id` in the same write is excluded only when the partner already had a group before this write* — a genuine group change (not a first placement). That case goes through the pre-existing `_migrate_enrollments_on_group_change` cascade above instead, which repoints the *old* (same-study) enrollments into the new group; mixing that with a template-driven refresh for a different study would create rows for subjects belonging to neither curriculum. **A partner with no previous group has nothing to migrate FROM, so the template refresh still runs, using the explicitly given group instead of auto-picking one.** Bug fixed 2026-09-13 (issue #455 follow-up): filling **Studies** then **Main Group** before the very first save is the normal way to place a new/unplaced student — the original version of this feature treated *any* explicit `main_group_id` as reason to skip the refresh, which silently produced zero enrollments for exactly that everyday case.
  - *`not env.su`* — excludes system flows resolving their own group/subjects on the student's behalf, chiefly `_ems_apply_destination_placement()` (which always writes `main_group_id` and `study_id` together anyway — but see above, this alone is no longer sufficient to exclude it; it stays excluded because it always runs under `sudo()`). Same signal `_migrate_enrollments_on_group_change`/`ems.enrollment.default_get()` already use.
  - *Effective `contact_type == 'student'`* — excludes applicants (`applicant_import_wizard`, the course transition wizard's pending graduates), which also write `study_id` without a group on purpose: they are not placed yet, so there is nothing to enroll them into.

Covered by `tests/test_contact.py::TestContactStudyChange` (auto-pick, template-driven creation, stale-row removal with/without scored grades, the empty-destination-study case, the existing-placement group-change exclusion, the first-placement explicit-group case, the `env.su` exclusion, the non-student exclusion, and the translated chatter note).

**Same mechanism also runs from `create()` (bug fix: a brand-new student created with `study_id` already set never got placed or enrolled at all).** `create()` never has a "previous study" *or* a "previous group" to compare against — every `study_id` given at create time is by definition a first placement — so its own gate is a per-entry version of `write()`'s, without the "study actually changing" condition, and **without the group-change exclusion either**: there is never a previous group for a brand-new record to migrate enrollments away from, so an explicit `main_group_id` given alongside `study_id` at create time never skips the refresh, unlike a `write()` on an already-placed student.

```mermaid
flowchart TD
    A["create(values) - one dict per new record"] --> B{"'study_id' in entry,\nnot env.su,\neffective contact_type == 'student'?"}
    B -- no --> Z["entry unchanged\n(_compute_group_data still runs)"]
    B -- yes --> C{"main_group_id\ngiven explicitly?"}
    C -- yes --> E
    C -- no --> D["entry['main_group_id'] =\n_ems_auto_group_for_study(study_id).id"]
    D --> E["_compute_group_data(entry)"]
    E --> F["super().create(values)"]
    F --> G["zip(contact, flags) ->\nstudy_refresh_candidates"]
    G --> H["_ems_refresh_enrollments_from_template()"]
```

The group lookup itself (`_ems_auto_group_for_study(study_id)`) is a small shared helper used by both `create()` and `write()` — see its own docstring next to `_compute_group_data` below.

One thing this reuses **unchanged**, worth calling out explicitly since it's pre-existing behaviour rather than something introduced for `create()`: **a later-confirmed `sale.order` with different subjects than the template guessed never removes the stale template-provisioned rows** (`_ems_apply_destination_placement()` in `../enrollment/enrollment.md` only adds from the order's own lines, it has no cleanup step). This divergence risk already existed for the `write()` path; reaching it from `create()` too does not make it worse, just reachable from one more entry point.

Covered by `tests/test_contact.py::TestContactCreateWithStudy` (auto-pick, template-driven creation, the explicit-group-given parity no-op, the applicant/bulk-import exclusions, the `env.su` exclusion, and the no-group/no-template no-op cases).

**`tutor_id` is never written from a student.** It is `readonly=True` and `res.partner.write()` drops it: without `readonly`, Odoo used to build a write-through inverse on the related field, so editing "Tutor" on a student's form reassigned the tutor of the student's whole group (bug found 2026-09-06). A tutor is changed on the `ems.group`. Covered by `tests/test_contact.py::test_tutor_id_write_does_not_reassign_the_group_tutor`.

### `_check_nuss` (`@api.constrains('nuss')`)

The Spanish Social Security number (NUSS) must be exactly 12 numeric digits (`re.fullmatch(r'\d{12}', nuss)`) when set.

### `_check_email_format` (`@api.constrains('email', 'student_email')`, issue #467)

Both `email` (the native `res.partner` field, used as the personal/family address) and
`student_email` (the corporate one) must be a single well-formed address when set, validated
with Odoo's own `odoo.tools.mail.email_normalize()` (returns `False` for anything that isn't a
single valid address) rather than a hand-rolled regex. Empty/`False` is allowed on both — this
is a format check, not a "required" one.

Added after an Amazon SES delivery got flagged as suspected spam, traced back to a phone number
stored in an email field. The same `email_normalize()`-based check is also applied, independently,
to `ems.notice.line.email` and `ems.limesurvey_recipient.email` (both manually editable in their
own screens before a send — see `docs/en/developers/communications/notice.md` and
`limesurvey.md`) and to `res.company.secretariat_email`. Validating on `res.partner` itself also
covers every CSV import wizard that creates/updates a contact (`student_import_wizard.py`,
`applicant_import_wizard.py`, `student_update_wizard.py`) and the "Add family contact" wizard
(`ems.contact.relation.wizard`), since they all funnel into `res.partner.create()`/`write()` and
`@api.constrains` runs regardless of `sudo()`. A malformed value in an import source row now
fails just that row (already caught and logged per-row by the wizard's own
try/except) instead of being silently imported.

### Student ID (IDALU): unique, and required for new students (issue #460)

`student_id` is what identifies a student-lifecycle contact (`STUDENT_LIFECYCLE_TYPES` in
`contact.py`: student, applicant, alumni, withdrawal, expelled), and the key the Esfer@
(`student_import_wizard`) and GEDAC (`applicant_import_wizard`) importers match rows on. While it
was optional, returning former students got registered again as brand-new contacts, producing
duplicates that had to be merged by hand.

```mermaid
flowchart TD
    A["create() / write()"] --> N["_ems_normalize_student_id: strip, blank -> False"]
    N --> U{"IDALU given and held by<br/>another contact?<br/>(archived included)"}
    U -- yes --> E1["ValidationError naming the holder"]
    U -- no --> R{"Result has no IDALU and<br/>is a student-lifecycle type?"}
    R -- no --> OK["saved"]
    R -- "create()" --> E2["ValidationError: IDALU required"]
    R -- "write(): had an IDALU" --> E3["ValidationError: cannot be removed"]
    R -- "write(): was not a student type" --> E2
    R -- "write(): student without IDALU from before the rule" --> OK
```

- **Unique, across every contact, archived ones included.** `_ems_check_student_id_available()`
  runs from `create()`/`write()` *before* the INSERT/UPDATE (as `sudo()`, `active_test=False`) and
  raises a message naming the contact that already holds it, so a returning former student is
  reopened instead of duplicated. `student_id_unique` (`UNIQUE(student_id)`) is the database
  backstop; NULLs never collide, so families, providers and legacy students without an IDALU are
  unaffected. It is not an `@api.constrains` because that runs after the INSERT, when the database
  constraint has already refused the row with a message that cannot name the holder.
- **Required, going forward only.** Production still had students without an IDALU when the rule
  shipped, so it is enforced on the operations that would create a new one, not retroactively:

  | Operation | Result without an IDALU |
  |---|---|
  | `create()` with a student-lifecycle type (explicit, or `default_contact_type` from context) | refused |
  | `write()` turning a non-student contact (family, provider, none) into a student-lifecycle type | refused |
  | `write()` clearing the IDALU of a student-lifecycle contact | refused |
  | any other `write()` on a student-lifecycle contact created without one (course transition, withdrawal, graduation...) | allowed |

  A contact created under a student (the "Contacts & Addresses" tab) keeps the Students action's
  `default_contact_type='student'` in context, but `create()` turns it into `family` first, so it
  needs no IDALU.
- **Normalization:** `_ems_normalize_student_id()` strips the value and stores a blank one as
  `False`, in both `create()` and `write()`.
- **View:** the "Student data" page marks it `required="not id and contact_type == 'student'"`
  (new records only, matching the server rule); the "Applicant data" page already required it.
- **`copy=False`**, so duplicating a contact never duplicates its IDALU.
- **Merging a duplicate** (`models/contacts/partner_merge_wizard.py`): the base
  `base.partner.merge.automatic.wizard._update_values()` writes the source's IDALU onto the
  destination while the source still holds it, which `student_id_unique` refuses. The override
  releases the sources' IDALU with plain SQL first (they are deleted right after; an ORM write
  would be refused as a removal) and then writes it onto the destination if it has none.

### Record number (número d'expedient, issue #1004)

`record_number` (`Integer`, `copy=False`) is the correlative number the centre has given each new
student since it opened. For now the secretariat types it in (one by one on the form, or for every
current student at once with the [CSV update wizard](student_update_wizard.md)); whether EMS
should generate it is still open. `0` (and `NULL`, the value of a contact never given one) means
"not assigned yet".

```mermaid
flowchart TD
    A["create() / write() with record_number"] --> G{"Value changes and user is not<br/>secretary, Head of Studies,<br/>academic admin or system?"}
    G -- yes --> X["AccessError"]
    G -- no --> P{"number < 0?"}
    P -- yes --> E1["ValidationError: positive whole number"]
    P -- no --> Z{"number == 0?"}
    Z -- yes --> OK["saved"]
    Z -- no --> M{"written on several<br/>contacts at once?"}
    M -- yes --> E2["ValidationError"]
    M -- no --> U{"held by another contact?<br/>(archived included)"}
    U -- yes --> E3["ValidationError naming the holder"]
    U -- no --> OK
```

- **Unique when set, archived contacts included.** `_ems_check_record_number()` runs from
  `create()`/`write()` before the INSERT/UPDATE, for the same reason as the IDALU: the message names
  the contact holding the number. The holder lookup is shared with the IDALU check
  (`_ems_identifier_holder()`). The database backstop is the partial unique index
  `res_partner_record_number_unique` (`WHERE record_number > 0`), built in `ResPartner.init()`:
  it can't be a `_sql_constraints` entry because every contact without a number shares `0`, which
  the ORM writes for an empty integer.
- **Who changes it:** the form makes it read only for anyone but the secretary's office, the Head
  of Studies and academic administration (`read_only_user or is_tutor_readonly`, like the IDALU).
  `_ems_user_manages_identifiers()` enforces the same on the server, since a tutor can write
  their tutorands' contacts by RPC (`rule_contact_tutor`); a write that keeps the current value
  passes.
- **Who sees it:** every role that reads students, like the IDALU (read only), on the form even
  while it's `0`; the Students list hides `0` in the cell.
- **Views:** `options="{'enable_formatting': false}"` on the form and the list column, so it shows
  as `12345`, not `12.345`. The student search view's main **Student** field (the option Enter
  picks) matches the name, the corporate email, the IDALU, the DNI/NIE and the record number, all
  with `ilike`: `=` on the integer raises `ValueError` as soon as the typed text isn't a number
  (a name, the field's usual input), so the number is matched as text and `0` is excluded (else
  typing "0" would list every student without one). There's also the plain **Record number**
  option (exact match) and a **Without record number** filter (`= False` or `= 0`).
- **Merging a duplicate:** the merge wizard override hands it over to the destination exactly like
  the IDALU (`UNIQUE_IDENTIFIERS` in `partner_merge_wizard.py`).
- **Cost:** the uniqueness check is one indexed lookup (`record_number = N`, served by the partial
  index) per create/write that sets a non-zero number; nothing runs otherwise.

Covered by `tests/test_contact.py::TestContactStudentId`. Test fixtures get a unique IDALU from
`tests/common.py::next_student_id()` (`TEST000001`...), which can never match a real, digits-only
IDALU in the development database the test shards are cloned from.


### Previous DNI/NIE (issue #1005)

`previous_document_id` (`Char`, `copy=False`, "Previous DNI/NIE") keeps the identity document a
student or family contact had before their current one: typically the NIE of someone who later
got Spanish nationality and a DNI. The old number stays on requests, certificates and records
made while it was current, so EMS still has to find the person by it.

```mermaid
flowchart TD
    A["create() / write()"] --> P{"previous_document_id<br/>in the values?"}
    P -- yes --> G{"Value changes and user is not<br/>secretary, Head of Studies,<br/>academic admin or system?"}
    G -- yes --> X["AccessError"]
    G -- no --> OK["saved as written<br/>(both fields edited together: nothing automatic)"]
    P -- no --> D{"document_id changes from a valid NIE<br/>to a valid DNI, on a student or family<br/>contact whose previous_document_id is empty?"}
    D -- yes --> ARC["the old NIE is copied to previous_document_id"]
    D -- no --> OK2["saved, previous_document_id untouched"]
```

- **Filled in by itself only once.** `write()` copies the old `document_id` into
  `previous_document_id` when the contact is a student-like or family contact
  (`PERSON_NAME_CONTACT_TYPES`), the previous field is empty, the old value is a valid NIE and the
  new one a valid DNI (check letters included, `ems.contact.data.request._ems_valid_dni_nie()`),
  so fixing a typo archives nothing. It applies whatever the way in: the form, a "DNI / NIE"
  document approved from the Documentation tab, a family's contact data request, the Esfera
  import. The copy is the system's own (a plain `super().write()`), so it happens even when the
  user changing the DNI can't edit the previous field (a tutor).
- **Free afterwards.** Once the field has a value, or when a write carries both fields, nothing
  is automatic: the secretariat sets both to whatever they need.
- **Who changes it by hand:** the secretary's office, the Head of Studies (Deputy and Director
  included, `group_director` implies `group_head_of_studies`) and academic or system
  administration, the same roles as the record number (`_ems_user_manages_identifiers()`). The
  form makes it read only for anyone else (`read_only_user or is_tutor_readonly`); the server
  refuses it too. Guidance can't change it either: `_ems_check_orientation_write()` (issue #465)
  only lets it write the specific educational support needs.
- **Who sees it:** whoever sees the DNI/NIE (`invisible="read_only_user"` on the student form; the
  applicant page; an optional column, hidden by default, in the contacts list). Family contacts have
  no DNI/NIE on the backend form, so theirs is only filled in by itself and used to match them.
  Like the DNI/NIE, any role that reads the contact can read it by RPC: only changing it is
  guarded on the server (developer's decision, 2026-12-15).
- **Where it's used:** the student search view's main **Student** field matches it (`ilike`, like
  the DNI/NIE); the certificate check (`ems.base._get_certificate_document_id_problem()`) accepts a
  certificate made out to either document; finding an existing family contact by document
  (`res.partner._ems_find_family()`, used by the Esfera import and the contact data request) and the
  portal's sibling match (`_ems_sibling_contact_match()`) look at both. The Esfera student import
  puts the NIE there when a student's row carries both a DNI and a NIE.
- **Why not OCA's `partner_identification`:** it keeps any number of documents per contact (category,
  validity dates), and its repository is already in `OCA_REPOS`, but `document_id` is read in some
  300 places across EMS and moving it there would be a large refactor; using it only for the old
  number would keep the document in two places, and its computed per-category field refuses a
  contact with two numbers of the same category. A NIE becomes a DNI once in a lifetime, so one
  plain field is enough.
- **Cost:** the automatic copy is one extra `UPDATE` per contact whose DNI/NIE changes from a NIE
  to a DNI (a once-in-a-lifetime event), with no query otherwise: the old values are already in
  the records being written. Searching by it adds one `ILIKE` term to queries that already run one
  on `document_id`; finding a family contact adds one `OR` term to the same single search.

Covered by `tests/test_contact.py::TestContactPreviousDocument` and the
`ems_contact_previous_document` tour.

---

## Name normalization (issue #472)

Students (`STUDENT_LIFECYCLE_TYPES`) and families get capital initials on the way in:
`create()` and `write()` pass `name`/`firstname`/`lastname` through
`_ems_normalize_person_name_values()`, whatever writes them (the form, the family contact wizard,
the importers, an approved contact data request). Providers and staff are left alone.

- `_ems_normalize_person_name()` only touches a value typed all in capitals or all in lower case
  ("ASHLEY BUENO", "laila"); one with mixed case was written that way on purpose ("McKenzie",
  "DiMaria") and is kept. Each word gets a capital initial, and another one after a hyphen or an
  apostrophe ("Pérez-Luna", "D'Amico"); `NAME_PARTICLES` ("de", "la", "i", "y"...) stay in lower
  case unless they start the value. "el" is not a particle: here it mostly starts an Arabic surname
  ("El Maazouzi").
- A complete `name` is normalized as partner_firstname splits it with the centre's `first_last`
  order (first word, then the last names), so "MARIA DE LA FUENTE" gives "Maria" + "De la Fuente",
  the same last names as typed on their own.
- A contact data request normalizes the family's names before comparing them with the ones on file
  (`_ems_submit()`), so a name typed in capitals is not a change to review.
- `migrations/18.0.0.40.0/post-migrate.py` runs `_ems_normalize_stored_person_names()` once over the
  names stored before: through the ORM, so the complete name follows and a student's Google account
  is renamed too (`_gw_enqueue_rename()`, #542). A clean install has no such names.

## Portal email change

Saving a new `email` on a student, applicant or family contact form asks what to do with the portal access (`get_portal_email_question`, answered through the form controller's `onWillSaveRecord`; see [Portal access wizard](portal_access_wizard.md#changing-a-main-email)). `write()` captures, **before** calling `super()`, the partners whose `email` really changes, takes the answer from the non-stored `portal_email_decision` field and, **after** the write, either calls `_apply_portal_email_change()` for those holding active portal access (revokes it at the old email and re-grants it at the new one via `ems.portal.access.wizard`, sudo, since tutors lack `res.users` rights, and posts a portal-visible message on the related student(s)) or gives access to those without it (`_ems_grant_portal_after_email_change`). Without an answer (imports, other code) an active access still moves by itself. A student's email can never equal a linked family contact's (`_check_email_not_shared_with_family`, checked only for emails that really change).

---

## `toggle_active()` — archiving is the withdrawal flow

Archiving one or more **active students** does not flip `active` directly: it opens the withdrawal wizard instead (mirroring `hr.employee`'s departure-reason flow), because withdrawal changes more state atomically (`contact_type`, operational-record cleanup, portal) than a bare `active` flip — none of it may run before a reason is captured, and nothing should happen if the wizard is cancelled. Non-student contacts in the same recordset are archived directly; reactivating never opens the wizard. See [Graduation & withdrawal wizards](exit_wizards.md) for the full withdrawal cascade this triggers. Full coverage (including the generic Archive action from list/form, mixed recordsets, and the "still shows under Former students" edge case the tour catches) lives in `tests/test_exit_management.py` and `tests/test_withdrawal_tour.py`.

---

## `ems.contact.relation.wizard` — adding a family contact

`res.partner.relation.all` (from the third-party `partner_multi_relation` module) is extended (`ResPartnerRelationAll`) with read-only related columns (`other_partner_phone/mobile/email`, relation labels) purely for display in the student/family form's relation list — no new logic.

`ems.contact.relation.wizard` (`action_open_relation_wizard`, opened from the student's "Contacts & Addresses" tab) either links an **existing** `family`-typed partner or creates a **new** one, then relates it to the student (`res.partner._ems_link_family()`, which skips a relation that already exists). A "new" contact that is already on file - same document, or same mobile under a compatible first name, as for a sibling - is linked instead of duplicated (`res.partner._ems_find_family()`, issue #507, see [contact data requests](contact_data_request.md#recognising-a-family-contact)):

```mermaid
flowchart TD
    A["action_save()"] --> B{"type_selection_id set?"}
    B -- no --> X1["ValidationError"]
    B -- yes --> C{"partner_id (existing) set?"}
    C -- yes --> F["_ems_link_family(partner, relation type)"]
    C -- no --> D{"firstname or lastname?"}
    D -- no --> X2["ValidationError"]
    D -- yes --> E{"phone/mobile/email present?"}
    E -- no --> X3["ValidationError"]
    E -- yes --> H{"_ems_find_family(document, mobile, firstname)<br/>finds it?"}
    H -- yes --> F
    H -- no --> G["_ems_create_family_contact(vals, relation type)<br/>(sudo: create + relation)"]
```

The three roles `action_save()`'s own guard clears (`_get_read_only_user()`: academic admin, secretary, or a tutor of that student) must each hold create rights on the wizard model too — the guard runs *inside* the wizard, so a role missing from `ir.model.access.csv` fails earlier, on opening it. That mismatch was issue #423: secretary cleared the guard and saw the "Add contact" button, but the wizard granted access to academic admin and teacher only, so only the one secretary who also happens to be a teacher could use it.

`_onchange_student_id` pre-fills the address fields from the student (client-side convenience only — `action_open_relation_wizard` already seeds them server-side when the wizard is created, since it's opened with `target: 'new'` on an already-saved record, not a blank `new()` form).

---

## Deleting a family contact (issue #470)

The trash button on the student's "Contacts & Addresses" list calls `unlink()` on the
`res.partner.relation.all` line, which `partner_multi_relation` delegates to the underlying
`res.partner.relation` **with the user's own rights** - no `sudo()`, unlike the "Add contact"
wizard. So deleting needs real access on `res.partner.relation`, which the OCA module only grants
to `base.group_partner_manager` (secretary and Head of Studies imply it; tutors do not).

| Piece | What it does |
|-------|--------------|
| `access_res_partner_relation_teacher` (`ir.model.access.csv`) | Write/create/unlink on `res.partner.relation` for `ems.group_teacher`; read was already granted to every internal user. |
| `rule_partner_relation_tutor` (`security/rules/contacts.xml`) | Narrows that to relations where either side is a student the user tutors (`left_partner_id`/`right_partner_id.tutor_id.user_id`). `perm_read` off, so reading stays unrestricted. |
| `rule_partner_relation_contact_manager` | `[]` for `base.group_partner_manager`. Needed because Head of Studies and academic admin are also in `ems.group_teacher`: record rules of a user's groups are OR-ed, so without it the tutor rule alone would narrow them to their own tutees. |
| `EmsPartnerRelation.unlink()` (`models/contacts/contact_relation.py`) | With `ems_remove_orphan_family` in the context (set only by that trash button), after deleting the relation it removes, as superuser, every `family` contact left with no relation and no user. If the contact cannot be deleted (something else still references it), it is archived instead. Any other deletion of a relation (a merge, an import, code) leaves the contact alone. |

Giving tutors `base.group_partner_manager` instead was ruled out: no teacher record rule
restricts `unlink` on `res.partner`, so it would let every tutor delete any contact in the centre.

## Google Workspace

`models/contacts/google_workspace_integration.py` (`ResPartnerGoogleWorkspace`) manages the student corporate-account lifecycle (creation eligibility, OU relocation on adult/minor transition, suspend/reactivate) via `with_delay()`-queued jobs, invoked from `ResPartner.create()`/`write()`/`_ems_convert_to_ex_student()`. Fully DTON'd separately — see [Google Workspace student integration](google_workspace_student.md) for the full technical reference, and [Google Workspace staff](../employees/google_workspace_staff.md) for the equivalent pattern on the employee side.

---

## Access Control

### `ir.model.access.csv`

| Model | Role | Create | Read | Write | Delete |
|-------|------|:------:|:----:|:-----:|:------:|
| `res.partner` | Academic admin | ✓ | ✓ | ✓ | ✓ |
| `res.partner` | Secretary | ✓ | ✓ | ✓ | ✓ |
| `res.partner` | Teacher | — | ✓ | — | — |
| `ems.student.benefit` | Academic admin | ✓ | ✓ | ✓ | ✓ |
| `ems.student.benefit` | Secretary | ✓ | ✓ | ✓ | ✓ |
| `ems.student.benefit` | Teacher | — | ✓ (narrowed by rules, see below) | — | — |
| `ems.student.private_note` | Academic admin | ✓ | ✓ | ✓ | ✓ |
| `ems.contact.relation.wizard` | Academic admin | ✓ | ✓ | ✓ | ✓ |
| `ems.contact.relation.wizard` | Secretary | ✓ | ✓ | ✓ | ✓ |
| `ems.contact.relation.wizard` | Teacher | ✓ | ✓ | ✓ | ✓ |

### `security/rules/contacts.xml` (record rules, `res.partner`)

| Rule | Groups | Domain | Write |
|------|--------|--------|:-----:|
| `rule_contact_admin` | Academic admin | `[]` (unrestricted) | ✓ |
| `rule_contact_secretary` | Secretary | `[]` (unrestricted) | ✓ |
| `rule_contact_head_of_studies` | Head of Studies (and the Director, who implies it) | `[('contact_type', '!=', 'provider')]`: every contact but the providers (issues #448, #988) | ✓ |
| `rule_contact_director_provider` | Director | `[('contact_type', '=', 'provider')]` (issue #988) | ✓ |
| `rule_contact_teacher` | Teacher | `[]` (read-only, no write/create/unlink) | — |
| `rule_contact_tutor` | Teacher (tutor subset) | Own tutorands **or** their family (`relation_all_ids.other_partner_id.tutor_id`) | ✓ (no create/unlink) |

**`ems.student.benefit` record rules (issue #511 follow-up)** - bonifications and exemptions are family economic data: `rule_student_benefit_manager` (academic admin, secretary: every student, full), `rule_student_benefit_reader` (Head of Studies, `group_student_data_reader` - guidance and coexistence: every student, read) and `rule_student_benefit_tutor` (every teacher: only `student_id.tutor_id.tutor_scope_user_ids`, read). Any other teacher reads none, badge included (see "Details only some users see" below). `res.partner.can_see_benefits` mirrors these rules to hide the Secretary tab's section, and `can_see_documents` does the same for the Documentation section (admin, secretary, TAC, the student's tutor scope), so nobody gets an empty list that looks as if there were none.

**Details only some users see (issue #544)** - the benefits and the type of the specific educational support needs. An ORM `groups` can't tell a tutor's own students from the rest, so each one is two fields:

| Field | Who has it | Use |
|-------|-----------|-----|
| `stored_benefit_status` | secretary, `group_student_data_reader` (Head of Studies, guidance, coexistence), academic admin | The real value, for the server's own code (enrollment prices) and for sorting and grouping |
| `benefit_status` | the same, plus `group_tutor` | Computed per user; empty for a student outside the tutor scope |
| `stored_special_needs` | secretary, Head of Studies, guidance, academic admin | The real value, as above |
| `special_needs` | the same, plus `group_tutor` | Computed per user, empty outside the tutor scope; its inverse refuses the write there too |
| `has_special_needs` | teachers and secretary | Yes/No for any student |

- `_ems_sees_student_detail(groups)` is the one check: the centre-wide groups or the student's tutor scope (`tutor_scope_user_ids`). It uses the **saved** tutor (`_origin`), since `onchange()` computes on values sent by the client. `can_see_benefits`, `can_see_special_needs`, `can_see_documents` and the private notes go through it.
- **Searching** by the computed fields returns what reading would (`_ems_search_student_detail()`): a hidden value counts as empty, whatever the operator. Code that needs the real value uses the stored field with `sudo()`, never `sudo().benefit_status`, which still depends on the user.
- **Searching by `benefit_ids`** (`= False`, `!= False`, `in ids`) makes Odoo query the lines past their record rules, also from models that join the contacts' table (`res.users`, relations). `ems.student.benefit._where_calc()` and `_as_query()` apply the rules there.
- **Enrollment invoices** spell out the bonification or exemption in their lines, so `rule_account_move_teacher` and `rule_account_move_line_teacher` narrow a teacher to their tutor scope, and `rule_account_move_student_data_reader` (and its line counterpart) keeps the readers of every enrollment reading its invoice, which the enrollment form needs.

Tests: `tests/test_student_benefit_access.py` (every role, by read, search, group, sort, `onchange`, write and invoices) and `tests/test_student_detail_tour.py`.

**Providers (issue #988)** are managed by the secretary's office (its staff and the Secretary, `group_secretary`) and the Director, with the administrator above them: they alone see the **Providers** menu (`menu_providers`, `groups="ems.group_secretary,ems.group_director"`) and create, edit or delete a provider. Everyone else, the Head of Studies included, only reads them. The Erasmus team's host entities are providers too (`is_erasmus_host`); the team keeps creating and editing them through its own rule (`rule_contact_erasmus_host`, `security/rules/erasmus.xml`), from the Erasmus screens. Tests: `tests/test_contact_provider.py`.

The **field-level** editing surface for tutors is narrower than the record rule allows: `read_only_user`/`is_tutor_readonly` (computed on load, not stored) drive `readonly=`/`invisible=` attributes across the view, so a tutor's ORM write access to their own tutorands is real but the form only exposes a subset of fields as actually editable (`_get_read_only_user`/`_get_is_tutor_readonly`, `_user_is_tutor_of_record`). **`main_group_id` is the one exception (issue #395):** every other tutor-locked field on the "Studies"/"Secretary" pages stays behind `is_tutor_readonly`, but `main_group_id` deliberately excludes it — a tutor can move their own tutorand to another group of the same study (`study_id`'s own domain still scopes the choice, and `study_id` itself stays locked) — see `_migrate_enrollments_on_group_change` above for what happens to the student's subject enrollments when they do.

---

## Views

| View | File | Notes |
|------|------|-------|
| List | `views/community/contact/list.xml` | `js_class="student_list"`; columns conditional on `default_contact_type` context |
| Students list | `views/community/contact/list.xml` (`view_student_list`) | Primary child of `base.view_partner_tree` bound to `action_student_kanban`'s list mode only (`ir.actions.act_window.view`, after the kanban): `firstname` and `lastname` columns, `complete_name` `optional="hide"`, `default_order="lastname, firstname"`, the same order as the roll-call (issue #655). Families and Providers keep the shared list |
| Kanban | `views/community/contact/kanban.xml` | Default view for the Students menu |
| Form | `views/community/contact/form.xml` | Inherits `base.view_partner_form`; `js_class="studentpopup_expand_button"`; conditional pages per `contact_type` - see "Student form pages" below |
| Search | `views/community/contact/search.xml` | `view_student_search` carries the `students_only` default facet and the `my_students` one (issue #421, see above). `view_company_search` is shared by Providers and Collaborating companies: name, email or VAT number, a **Companies** / **Contact people** filter pair (`is_company`) and a side panel by company. Providers open on **Companies** (`search_default_companies` in `action_provider_kanban`'s context, issue #988), so the list shows the companies without their contact people |
| Relation wizard | `views/community/contact/relation_wizard.xml` | `action_contact_relation_wizard` |
| Menu | `views/community/contact/menu.xml` + `views/community/menu.xml` + `views/community/contact/company.xml` | `action_student_kanban` (top-level "Educational Community" entry), `action_family_list`, `action_provider_kanban`, `action_company_kanban` (Collaborating companies) |

### Student form button box

Next to the native smart buttons, a student's form adds **Strikes** (`action_view_strikes`, only when there is at least one), **Convalidations** (`action_view_convalidations`) and **Attendance** (`action_view_attendance_reports`, teacher/secretary/secretary admin, always shown for a student). The last one opens the attendance **Reports** pivot filtered on the student, with the menu's own role-based scope - see "Student form entry point" in `docs/en/developers/attendance/attendance_reports.md`.

### Student form pages

A student's form has its own header instead of the native contact block (hidden for students), laid out to fit above the tabs:

| Band | Contents | Notes |
|------|----------|-------|
| Name row (`ems_name_row`, `view_contact_form_firstname`) | First name + personal email · Last name + corporate email | Two columns inside the title area (left of the avatar), so the name and email rows line up. `partner_firstname`'s own group is hidden and its fields are moved (`position="move"`) into the columns, since an inner group always lays out one field per row whatever its `col`. First/last name are hidden for `read_only_user` (they can't edit them, and the full name is the form's title) - for every non-company contact. The emails only show for students: read-only for `read_only_user`, and the corporate one also for the tutor. The native `<label for="email">` gets an explicit `string`: Odoo 18's form compiler binds a label to the first field compiled with that name (even one with its own `id`), which is now the student's personal email, so every other contact's email row would otherwise read "Personal email" |
| `student_header` (3 columns) | **Contact** (address, phone, mobile, language) · **Identification** (DNI/NIE, passport, Student ID, medical ID, NUSS, car plate) · **Personal data** (birth date, adult Yes/No badge, birth country, citizenship, benefits badge, specific educational support needs: the type, or a Yes/No badge) | Contact is hidden for `read_only_user`, like the native block (the family phones are in the Contacts & Addresses tab); so are the personal identifiers and the birth date (the adult badge is enough); `class="justify-content-start"` because Odoo's `.o_group` spreads its columns (`space-between`), which would otherwise leave a gap in the middle for them |
| `student_authorizations` (4 columns) | Yes/No summary of image rights, school trips, health data, sharing with family | Scoped to the academic year in force; the list itself is in the Secretary tab |

The contact fields therefore appear twice in the combined arch (native block + header), which Odoo 18 supports. A teacher who is not the tutor (`read_only_user`) sees both emails, the Student ID, the adult badge, whether there are specific educational support needs (Yes/No) and the authorizations, all read-only. The benefits are not shown to them.

Below it, six pages grouped by task so related data never needs a tab switch. A student's file opens on **Schedule**; `schedule` and `studies` are inserted before the native `contact_addresses` page, and since they are invisible for every other contact type, those keep their usual tab order:

| Page (`name`) | Contents | Visible to |
|---------------|----------|------------|
| Schedule (`schedule`) | Read-only weekly timetable | Every teacher |
| Studies (`studies`) | Group data and subject enrollments (active students only) + **Academic history** (`year_record_ids`) | Every teacher; also shown to alumni/withdrawals/expelled, with only the history section |
| Contacts & Addresses (`contact_addresses`, native) | Family relations | Every teacher |
| Secretary (`secretary`) | Authorizations list · Bonifications & Exemptions · **Documentation** (`document_ids`) · **Bank Accounts** (`bank_ids`) | Every teacher for the first two sections; each of the other two keeps the `groups=` its old tab had (documentation: admin, secretary, tutor, TAC; bank accounts: admin, secretary, accounting) |
| Public notes (teachers) (`public_notes`) | `comment` | Every teacher |
| Private notes (tutoring) (`private_notes`) | `private_notes` | Tutoring team only (see above) |

Student data, Documentation, Academic history and the native Invoicing tab used to be separate pages. The native `accounting` page is still there for every other contact type; for a student it is hidden (`view_partner_billing_tab_cleanup`) because `bank_ids` is shown again inside Secretary - the same field twice in the combined arch, which Odoo 18 supports. The former-student page (`former_student`) now follows `secretary`.

Other student-related popups — [portal access](portal_access_wizard.md), [documents](student_document.md), [graduation/withdrawal](exit_wizards.md) — live in the same `views/community/contact/` folder but are documented separately. The import wizards (`student_import`, `student_update`, `applicant_import`) are not yet DTON'd (see the roadmap). The Form's own `schedule` page (a student's read-only weekly timetable) is likewise documented separately — see [Student schedule](student_schedule.md).

### Student form actions: Actions dropdown, cog menu or smart button

Where an action goes on a student's form depends on what it acts on:

| Placement | Use it for | Current entries |
|-----------|------------|-----------------|
| **Actions** dropdown in the header (`<div name="ems_actions">`, see [Form "Actions" dropdown](../shared/actions_dropdown.md)) | Every action on this student. Each entry is a `type="object"` button with its own `invisible=`/`groups=`/`confirm=`, so the dropdown only lists what applies to this student and this user, and isn't shown when nothing does. No action is left loose in the header | The Google account lifecycle (create, suspend, reset password, reactivate, cancel scheduled deactivation, delete) and download of its credentials (`can_download_google_credentials`: only when there is a credentials PDF the user may read), plus Portal access (students/families), Send authorizations and Request contact data (the students list's bulk methods, run on this student alone), each offered only on a student the user may act on, with the same rule its assistant applies: `can_manage_portal_access` (the portal wizard's `_user_can_manage`: admin, secretary, the student's tutor scope) and `can_send_student_requests` (`ems.student.scope.mixin._scope_acts_on_student`: admin, secretary, Head of Studies, the student's tutor scope). A tutor opening another group's student is offered none of them |
| ⚙ cog menu: `binding_model_id` = `res.partner` actions | On the **students list**, the bulk actions on the selection (`binding_view_types` = `list`: on the form the same methods are in the Actions dropdown, so a `form` binding would duplicate them). On the form, only Odoo's native entries remain (archive, duplicate, export, print, and native/OCA bindings) | Portal access, Send authorizations, Request contact data, Download Google credentials (list only) |
| Smart button (`button_box`, `oe_stat_button`) | A count or status of related records, opening them | Strikes, Convalidations, Contact data |
| Button inside a page | An action tied to the data shown on that page | "Add contact" in Contacts & Addresses |

**Archive/Unarchive** (native cog entries) are only offered to users who can actually archive: the web client shows them whenever `active` isn't readonly in `fields_get()`, without checking write access, so `res.partner` and `hr.employee` override `fields_get()` to report `active` readonly for anyone whose write access to the model comes only from `ems.group_teacher` (record-rule-scoped to a tutor's own students/families, and archiving a student is a withdrawal, secretary/Head of Studies/admin only) or who has none - see `EmsBase.fields_get_active_readonly_for_teachers()`. TAC keeps it on employees (it implies `hr.group_hr_user`).

Graduation and withdrawal are not on the student form: they are header buttons of the tutor's enrollment list (`views/academic_management/enrollment/list_tutor.xml`), acting on the students selected there.

### List view columns (2026-09-03)

`views/community/contact/list.xml`'s student-only columns (`document_id`, `birth_date`, `is_adult`, `nuss`, `citizenship_id`, `street`, `zip`, `city`, `main_group_id`, `tutor_id`, `stored_special_needs`, `auth_image`/`auth_trip`/`auth_healt`/`auth_share`/`auth_leave`) were chosen to mirror, as closely as EMS's data model allows, the centre's own official Esfera student data export ("DADES ALUMNAT" CSV) — the fields that don't have a stored equivalent (a split second surname, sex, age as a column) were deliberately left out rather than added as new fields. `exit_type`/`exit_course_id` stay fully removed for students (`column_invisible="1"`) since they aren't part of that reference sheet. The Students list's own view adds `firstname`/`lastname` and hides `complete_name` by default (see the Views table). All other optional columns default to `optional="show"` (visible unless a user hides them via the column selector) except `state_id`/`vat`/`invoice_sending_method`/`invoice_edi_format`/`category_id`, forced `column_invisible="True"` — not useful on a student record.

**Gotcha: `<field name="priority">99</field>` is load-bearing.** `invoice_sending_method`/`invoice_edi_format` aren't part of `base.view_partner_tree` itself — a separate `account` module view (`account.res_partner_view_tree`) adds them via its own inherit of the same parent. Odoo composes every view inheriting the same parent in priority order (default 16), applying each one's xpath modifications to the accumulating arch in turn; at default priority, this view's own xpaths run *before* `account`'s addition lands, so `//field[@name='invoice_sending_method']` can't be located and the whole view fails to load (`ParseError`). Raising this view's `priority` to 99 forces it to compose after `account`'s (and any other default-priority) inherit — remove it and the view breaks again the moment any xpath here targets a field added by another module's same-parent inherit, not one from `base.view_partner_tree` directly.

Deferred to a future iteration: **family contact** (phone/email) has no ready field on `res.partner` — the data lives on the related `family`-typed partner(s) via `relation_all_ids`, and a student can have more than one. Adding it as a list column would need a new non-stored compute field aggregating across them (see "Key computed/derived fields" above for the `auth_*`/`is_adult` pattern to follow) — not done here.
