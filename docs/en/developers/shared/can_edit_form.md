# Forms that are plain reading to whoever cannot save them

Record rules are not reflected in a form: without help, Odoo offers fields that the save then
refuses. `ems.quality.can.edit` (`models/shared/can_edit_mixin.py`) gives a model a `can_edit`
field, and the form controller of `static/src/js/backend/can_edit_form.js` shows the record as
plain reading when it is false, deciding again on every record the pager moves to.

```mermaid
flowchart LR
    M["model: ems.quality.can.edit"] -->|can_edit| C["form controller"]
    C -->|false| R[readonly]
    C -->|true or new| E[edit]
```

## Using it on a model

1. Add `'ems.quality.can.edit'` to the model's `_inherit` (keep `_name`).
2. Put `<field name="can_edit" invisible="1"/>` in the form and give it the controller:
   `js_class="ems_can_edit_form"`. A form that already has a controller of its own wraps it with
   `canEditModes()` (contacts: `studentpopup_expand_button`; employees: `ems_hr_employee_form`).
3. Override `_compute_can_edit` when the record rules do not tell the whole story:

| Model | Extra rule |
|---|---|
| `res.partner` | also true for whoever may change a student's private notes, which are written on their own path |
| `ems.enrollment` | only administrators and the secretary's office: `write()` refuses everyone else |

## Parts of a form a role cannot read

A page that shows records the role has no read access to raises an access error when the form is
opened, so it carries `groups=`: the student pages of the contact form (Studies, Schedule,
Secretary, the warnings button), the enrolled students of a group and the subjects of a study.
