# Technical Reference: `ems.study`

## Overview

`ems.study` is a configuration model in the EMS curriculum hierarchy, one level below `ems.level`. It represents a concrete study programme (e.g., DAM, DAW, ASIX) offered under a given educational level, and links it to the subjects that make it up.

**Module file:** `models/curriculum/study.py`

---

## Data Model

### Fields

| Field | Type | Required | Stored | Description |
|-------|------|----------|--------|-------------|
| `code` | `Char` | Yes | Yes | Official code, unique (e.g., `CFGS_ICB0`) |
| `acronym` | `Char` | Yes | Yes | Short code (e.g., `DAM`) |
| `name` | `Char` | Yes | Yes | Full descriptive name |
| `date` | `Date` | Yes | Yes | Release/curriculum publication date |
| `deprecated` | `Boolean` | Yes | Yes | Marks a study as no longer offered, without deleting historical data |
| `level_id` | `Many2one → ems.level` | No | Yes | The level this study belongs to |
| `managing_department_id` | `Many2one → hr.department` | No | Yes | Issue #622. The department this study's students belong to: its chiefs can organise the absences of its groups' classes, besides the absent teacher's own chain of command. Blank = only that chain. See "Who can manage" in [`guard_duty_board.md`](../attendance/guard_duty_board.md) |
| `subject_ids` | `Many2many → ems.subject` | No | Yes | Subjects that make up this study — see "Editing `subject_ids` from here" below |
| `follow_ids` | `One2many → ems.tracking` | No | No | Follow-up/tracking records for this study |
| `attachment_ids` | `Many2many → ir.attachment` | No | Yes | Curriculum documents (BOE/DOGC references, guidance docs) |
| `notes` | `Text` | No | Yes | Free-form administrative notes |
| `display_name` | `Char` (computed) | — | No | Format: `ACRONYM (Year): Name` |
| `uses_enrollment_flow` | `Boolean` (computed, searchable) | — | No | Whether the study has at least one active `sale.order.template` |
| `public_schedule_slug` | `Char` (computed, stored) | No | Yes | URL slug derived from `acronym` (`models/curriculum/study_schedule.py`) |
| `public_schedule_url` | `Char` (computed) | — | No | Public link to the study's merged schedule PDF; `False` while no active group has a rendered PDF yet. Full mechanism (merging groups' own pre-rendered PDFs, no rendering or storage of its own) in [`group_schedule.md`](../contacts/group_schedule.md#study-schedule-link-every-group-of-a-study-in-one-pdf) |

### Curriculum Hierarchy

```mermaid
graph TD
    L["ems.level (e.g. CFGS)"]
    S["ems.study (e.g. DAM)"]
    SU["ems.subject (e.g. Programming)"]
    G["ems.group (e.g. DAM-1)"]
    ST["Students (res.partner)"]

    L --> S
    S -->|subject_ids| SU
    S -->|study_id, via contacts/enrollment| G
    G --> ST
```

### Editing `subject_ids` from here

The **Subjects** tab on this model's own form (`views/community/study/form.xml`) lets an admin
add/remove subjects directly, writing the same many2many relation as `ems.subject.study_ids`
from its other side. `ems.subject`'s own code-reuse rule (see `ems.subject`'s technical
reference, "Code uniqueness: per-study, not global") must still hold after such an edit, but
Odoo does not automatically re-run `ems.subject`'s constrains just because the relation changed
from this side (confirmed empirically 2026-09-06). `_check_subject_codes_unique_per_study`
(`@api.constrains('subject_ids')`) exists purely to close that gap — it delegates to
`ems.subject._check_code_unique_per_study()` on the subjects that just changed, rather than
duplicating the check.

### `display_name` Computation

Triggered by `@api.depends('acronym', 'name')`. Note `date` is read but not declared as a dependency — the year only changes when a new record is created with a different `date`, so this is intentional (matches the model's original design; not a bug worth fixing without a behaviour change).

```mermaid
flowchart LR
    A["acronym"] --> D["display_name = 'acronym (year): name'"]
    B["name"] --> D
    C["date (year, or current year if unset)"] --> D
```

### `uses_enrollment_flow` Computation

Single source of truth for whether a study manages admissions through the matrícula (`sale.order`) flow. Derived — not a manual flag — from whether the study has at least one active [enrollment template](../enrollment/enrollment_template.md) (`sale.order.template`) pointing at it via `ems_study_id`. Consumed by the "no destination" report, the transition-status computation, and the transition wizard preview.

```mermaid
flowchart TD
    A[ems.study] --> B{Any active sale.order.template<br/>with ems_study_id = this study?}
    B -- Yes --> C[uses_enrollment_flow = True]
    B -- No --> D[uses_enrollment_flow = False]
```

---

## CRUD Operations

### Create

```mermaid
flowchart TD
    A([Admin user]) --> B[Community → Config → Curriculum → Studies]
    B --> C[Click New]
    C --> D[Fill code + acronym + name + date]
    D --> E[Save]
    E --> F{ORM / DB validation}
    F -- missing required field --> G[Error: required field constraint]
    F -- duplicate code --> H[Error: unique_code constraint]
    F -- valid --> I[(INSERT INTO ems_study)]
    I --> J([Record created])
```

### Read

```mermaid
flowchart TD
    A([Any user with read access]) --> B[Community → Config → Curriculum → Studies]
    B --> C[List view: sorted by code ASC]
    C --> D[Click record]
    D --> E[Form view: main data · administrative data · Subjects tab · Attached files tab · Notes tab]
```

### Attached files

The official curricula (BOE/DOGC references, guidance documents) ship as `ir.attachment` records
in `data/cat/attachments/`, attached to each study by `data/cat/ems.study.csv`; an admin can
upload more from the "Attached files" tab. The tab uses the shared `ems.attachment_mixin` +
`ems_attachments` widget (see [`attachments.md`](../shared/attachments.md)): every file is tied to
its study, so every teacher, the secretary's office and the academic administration can open it
(issue #553), and a removed file is deleted on save unless another study still holds it.

### Update

```mermaid
flowchart TD
    A([Admin user]) --> B[Open study record]
    B --> C[Edit fields]
    C --> D[Save]
    D --> E{Validation}
    E -- required field cleared --> F[Error: required field constraint]
    E -- valid --> G[(UPDATE ems_study SET ...)]
    G --> H([display_name / uses_enrollment_flow recomputed])
```

### Archive and delete

A study can be archived (**Action ⚙ → Archive**, back with **Unarchive**): it leaves searches and selectors, and every record pointing at it keeps showing it. The list's **Archived** filter finds it again. Deleting is refused while anything points at it, archived records included, and only the administrators see **Delete** — see [the in-use guard](../shared/in_use_guard.md).

`deprecated` is a different thing: the curriculum is no longer in force (it comes from `data/cat/ems.study.csv`), but the study stays visible and in use for the students still finishing it; `find_by_code_token()` skips deprecated studies. Archiving hides the study altogether.

---

## Access Control

Defined in `security/ir.model.access.csv` (lines 46–48, 229).

| Role | Create | Read | Write | Delete | Group XML ID |
|------|:------:|:----:|:-----:|:------:|--------------|
| Administrator | ✓ | ✓ | ✓ | ✓ | `ems.group_academic_admin` |
| Teacher | — | ✓ | — | — | `ems.group_teacher` |
| Secretary | — | ✓ | — | — | `ems.group_secretary` |
| Portal | — | ✓ | — | — | `base.group_portal` |

No record-level rules exist for this model. Teacher/Secretary/Portal read access exists so studies can be displayed (selectors, tags, filters) in other screens — none of these roles has a dedicated "Studies" menu entry of their own.

---

## Integration Map

`ems.study` is referenced by the following models:

| Model | Field | Relation | Description |
|-------|-------|----------|--------------|
| `ems.level` | `study_ids` | One2many | Inverse of `study.level_id` |
| `ems.subject` | `study_ids` | Many2many | Subjects can belong to multiple studies |
| `ems.group` | `study_id` | Many2one | Each class group belongs to one study |
| `ems.contact` (`res.partner`) | `study_id` / `preinscription_study_id` | Many2one | Student's current and pre-registration study |
| `ems.planning` | `study_id` | Many2one (required) | Planning is scoped to a study |
| `ems.tracking` | `study_id` | Many2one | Follow-up records scoped to a study |
| `ems.enrollment` | `ems_study_id` | Many2one | Enrolment header targets a study; derives `ems_level_id` |
| `ems.authorization` / `ems.authorization.template` | `ems_study_id` / `ems_study_ids` | Many2one / Many2many | Authorization scope |
| [Enrollment template](../enrollment/enrollment_template.md) (`sale.order.template`) | `ems_study_id` | Many2one | Drives `uses_enrollment_flow` |
| `ems.attendance_template` | `study_ids` | Many2many | Attendance scheduling; can span several studies (co-teaching) |
| `ems.attendance_session_header` / `_line` | `study_ids` | Related (`store=True`) | Inherited from the attendance template |
| `ems.student.year_record` | `study_id` | Many2one | Historical academic record |
| `ems.em_grading_wizard` | `study_id` | Many2one | Work-placement grading scope |
| `ems.grade_evaluation_state_wizard` | `study_ids` | Many2many | Bulk grade-session state changes |
| `ems.limesurvey_header` | `study_ids` | Many2many | Survey targeting by study |

---

## Views

| View | File | Notes |
|------|------|-------|
| List | `views/community/study/list.xml` | Sorted by `code` |
| Form | `views/community/study/form.xml` | Main + administrative data groups; Subjects / Attached files / Notes tabs |
| Search | `views/community/study/search.xml` | — |
| Action + Menu | `views/community/study/menu.xml` | `action_study_tree`, under Community → Configuration → Curriculum (sequence 2) |

`study_ids`/`study_id` are also rendered as `many2many_tags` on `ems.authorization.template`, `ems.enrollment.authorization`, `ems.minute` and the grading wizard forms — these are simple tag pickers, not custom widgets, so they don't require dedicated tour coverage beyond the model's own CRUD screen.

The form also shows `public_schedule_url` (with a copy-to-clipboard button) when set — see [`group_schedule.md`](../contacts/group_schedule.md#study-schedule-link-every-group-of-a-study-in-one-pdf) for the public controller route and `TestStudyPublicSchedule`/`TestStudyPublicScheduleRoute` (`tests/test_group_public_schedule.py`) for its test coverage.

---

## Data Files

| File | Purpose |
|------|---------|
| `data/cat/ems.study.csv` | Production catalog: Catalan VET/Baccalaureate studies |
| `data/cat/ems.subject.csv`, `data/custom/{eso,btx,ccff}/ems.subject.csv` | Each subject's `study_ids`: the study's subject list is declared on the subject's side, so an upgrade never unlinks a subject the centre added from the app |
