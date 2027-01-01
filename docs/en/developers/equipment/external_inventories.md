# Technical Reference: INDIC and GLPI

Two other inventories know about the centre's laptops: INDIC, the Generalitat's, and GLPI, what has been seen on the network. EMS keeps what they say apart and lists where they disagree. Neither ever changes a loan or a retirement.

**Module files:** `models/equipment/equipment_external.py`, `models/equipment/external_import_wizard.py`, `views/equipment/external.xml`.

```mermaid
erDiagram
    EMS_EQUIPMENT |o--o{ EMS_EQUIPMENT_EXTERNAL : "external_ids (one per source)"
    EMS_EQUIPMENT_EXTERNAL }o--o| EMS_EQUIPMENT_EXTERNAL_STATE : state_id
    EMS_EQUIPMENT_EXTERNAL }o--o| EMS_EQUIPMENT_EXTERNAL_TYPE : type_id
    EMS_EQUIPMENT_WARNING }o--o| EMS_EQUIPMENT : equipment_id
    EMS_EQUIPMENT_WARNING }o--o| EMS_EQUIPMENT_EXTERNAL : external_id
    EMS_EQUIPMENT_WARNING }o--o| EMS_EQUIPMENT_LOAN : loan_id
```

## Reading a file

- INDIC's export has names, identity documents and BitLocker keys. `file` is a non-stored field: the onchange reads the titles, and `create()` extracts the chosen columns into `rows` and drops the rest, so nothing else reaches the database or the filestore. `rows` is emptied once imported.
- The file is read with `base_import`'s own readers (CSV, Excel). The header is the first of the widest rows at the top.
- Each column's meaning is guessed from its title and remembered in `ems.equipment_import_columns.<source>`.
- Rows are matched by serial number, with the same candidates as a label (`_ems_label_candidates()`: with and without INDIC's `S`), never by SACE.
- INDIC's file is the whole list: what is not in it gets `listed = False`. GLPI's age is told by `last_seen`, which never goes back.
- Both inventories also have computers EMS does not keep (desktops, projectors, servers). Their types are kept in `ems.equipment.external_type` with their first file, and `followed` is guessed from the name. States and types share the abstract `ems.equipment.external_word`.
- A missing SACE code is copied to the equipment unless another one already has it.
- Registering equipment later, or changing its serial number, links it to what was already imported.

## Warnings

`ems.equipment.warning` is an SQL view, so a warning goes away with its cause. Ids are `record id * 16 + position of the kind`.

| Kind | Condition |
|------|-----------|
| `stolen_seen` | Retired as stolen or lost, `last_seen` after the retirement |
| `retired_active` | Retired, in INDIC's last file with a state that is not `gone` |
| `gone_seen` | In INDIC's last file with a state that is `gone`, and seen on the network up to `GLPI_RECENT` days before the last data of GLPI. Not for retired equipment |
| `sace` | INDIC's code is not the one in EMS |
| `indic_pending` | In a delivery note of the Generalitat received more than `INDIC_WAIT` days before the last INDIC file, and not in it |
| `replacement` | Retired as replaced, without `replacement_id` |
| `not_installed` | Prepared more than `GLPI_INSTALL_WAIT` days before the last data of GLPI, and never in it |
| `unseen` | Delivered, and not seen for more than `GLPI_UNSEEN` days |
| `unregistered_indic`, `unregistered_glpi` | Not in EMS, and of a type with `followed` or without a type |

Days are counted up to the last data received, not up to today: an old file must not make everything look unseen.

A new sighting of a stolen laptop is also sent at once (`_ems_warn_stolen()`), to whoever gets the laptops back (`_ems_recover_users()`): it cannot wait for the daily summary.

## Access control

| | Equipment administrators and managers | Secretariat |
|---|---|---|
| Warnings, what INDIC and GLPI say | Read; "Do not warn about it" | Read |
| Upload a file | Yes | No |
| States of INDIC, types | Edit `gone`, `followed` | Read |

What the other inventories say is only written by the import (`sudo`), and `ignored` by its own actions, which check the right to write equipment.

## Tests

`tests/test_equipment_external.py`, `tests/test_equipment_external_tour.py`, `tests/test_access_matrix.py`.
