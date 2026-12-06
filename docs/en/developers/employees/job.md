# Technical Reference: `hr.job` (EMS extension)

## Overview

`models/employees/job.py` extends Odoo's `hr.job` with two fields: which EMS employee type the position applies to, and an optional security group granted to whoever holds it.

**Module file:** `models/employees/job.py`

---

## Data Model

### Fields

| Field | Type | Required | Stored | Description |
|-------|------|----------|--------|-------------|
| `employee_type` | `Selection` (`asp`/`teacher`) | In the form | Yes | Which employee type the position applies to: `hr.employee.job_id`'s domain, so a position without it is offered to nobody. Required in the view only: Odoo's own archived positions (loaded by `hr`) have none |
| `group_id` | `Many2one → res.groups` | No | Yes | Every employee holding the position is added to this group. `groups="ems.group_academic_admin,base.group_system"`, `copy=False` |

Odoo does not apply a field's `groups` on `create()` (nor to a `default_group_id` in the context), so `create()` re-checks it when a new position ends up with a group.

### Catalog (`data/cat/hr.job.csv`)

`ems.job_secretary` grants `ems.group_secretary`; `ems.job_social_integrator` (the TIS staff) grants `ems.group_orientation`, the guidance team's access. `migrations/18.0.0.55.7/pre-migrate.py` links a position typed by hand ("Integració social" and similar names) to that XML ID before the data loads, and types as `teacher` the untyped positions whose name starts with "Professor".

### Keeping the holders' groups in step

```mermaid
flowchart LR
    W["write() changing group_id, or unlink()"] --> P["_ems_holders_groups(): holders (archived too) and what they get now"]
    P --> S["super(), then holders._sync_security_groups(previous)"]
```

A `write()` repeating the group the position already has syncs nobody: every upgrade rewrites the catalog's positions. Giving or taking the position on one employee is synced from `hr.employee` (see [role hierarchy](role_hierarchy.md)).

---

## Names in Catalan and Spanish

Odoo's own translations call both `hr.job` and `hr.work.location` almost the same ("Llocs de treball" in Catalan), so EMS renames them. The English source terms stay Odoo's.

| Model | English | Catalan | Spanish |
|-------|---------|---------|---------|
| `hr.job` | Job Position | Categoria professional | Categoría profesional |
| `hr.work.location` | Work Location | Ubicació | Ubicación |

The renaming covers EMS's screens and the Employees app's own ones (menus, actions, field labels, search filters, help texts, the unique-name error and the empty field's example, "p. ex. Professor/a" / "p. ej. Profesor/a"). It is done in `i18n/{ca,es}_ES.po` alone: an entry's reference may point at a native record or view (`model:ir.ui.menu,name:hr.menu_view_hr_job`), and EMS's file then provides that translation.

Loading a `.po` file never overwrites a translation that already exists, except with `--i18n-overwrite` (`upgrade.sh`). A fresh install therefore ends its `post_init_hook` by reloading EMS's translations with `overwrite=True`; without it the native records would keep `hr`'s names. A native screen that shows one of these terms and is added later needs its reference in the `.po` entry too (`tests/test_hr_naming_translations.py`).

---

## Access Control

| Role | Create | Read | Write | Delete | Security Group | Where |
|------|:------:|:----:|:-----:|:------:|:--------------:|-------|
| Academic administrator | ✓ | ✓ | ✓ | ✓ | read/write | `security/ir.model.access.csv` |
| HR officer (secretary, Head of Studies, TAC) | ✓ | ✓ | ✓ | ✓ | — | Odoo's `hr.group_hr_user` ACL |
| Teacher | — | ✓ | — | — | — | `security/ir.model.access.csv` |

---

## Views

| View | File | Notes |
|------|------|-------|
| Form | `views/community/job/form.xml` | Inherits `hr.view_hr_job_form` and adds Employee Type and Security Group under the title: Odoo's own fields sit in a hidden "Recruitment" page |
| List | `views/community/job/list.xml` | Adds the Employee Type column |
| Action + Menu | `views/community/job/menu.xml` | `action_job_tree`, under Community → Configuration → Human resources |

The `job_id` dropdowns of the employee and department forms pass `default_employee_type`, so a position created from them is typed.

Tests: `tests/test_job.py`, `tests/test_job_position_tour.py` (secretary creating one, administrator seeing the group, creation from a department's dropdown).
