# Technical Reference: equipment inventory

The centre's laptops (and, by adding a category, anything else kept track of one by one: keys, chargers...): what there is, where it is, what its network addresses are and whether it is still there.

**Module files:** `models/equipment/`, `views/equipment/`, `security/groups.xml` (Equipment), `static/src/js/backend/equipment_scan.js`.

## Why a model of its own and not `maintenance`

Odoo's `maintenance` brings an equipment record, but `hr_maintenance` installs itself with it, and:

- it assigns equipment to an employee or a department only; students borrow laptops too;
- it makes every `hr.group_hr_user` an equipment manager with full rights, which in EMS includes the TAC, the management team and the secretariat's administrator;
- none of what the centre needs is there: audience, VPN and WiFi addresses, label reading, counts, loans with a custody authorization.

## Data model

```mermaid
erDiagram
    EQUIPMENT_CATEGORY ||--o{ EQUIPMENT : classifies
    SPACE |o--o{ EQUIPMENT : keeps
    SPACE ||--o{ EQUIPMENT_COUNT : "is counted in"
    EQUIPMENT_COUNT ||--o{ EQUIPMENT_COUNT_LINE : "labels read"
    EQUIPMENT |o--o{ EQUIPMENT_COUNT_LINE : "is recognised as"
    VPN_RANGE }o..o{ EQUIPMENT : "limits the VPN address of"
```

| Model | What it is |
|-------|------------|
| `ems.equipment.category` | Kind of equipment. `serial_required` off means it is identified by a `code` of the centre's own. "Laptop" is seeded (`data/main/ems.equipment.category.xml`, `noupdate`) |
| `ems.equipment` | One laptop. `serial`, `code`, `sace`, `mac`, `lan_ip` and `vpn_ip` are unique, retired equipment included |
| `ems.equipment.vpn_range` | First and last VPN address of an audience (`student`/`staff`); an audience may have several, and no two overlap. While an audience has none, any address is accepted |
| `ems.equipment.count` / `.line` | A count of a place and each label read in it |

### Identifiers

`ems.equipment._ems_normalize()` stores every identifier in one form (capitals, no spaces, a MAC with colons), so the unique constraints compare like with like.

A label rarely holds the bare serial number. `_ems_label_candidates()` lists the serials a code may stand for, the code itself first:

| Code read | Serial |
|-----------|--------|
| `AB12CD34` | itself |
| `SAB12CD34` | without the `S`, unless a serial with it is registered |
| `1S` + 10 characters of machine type + serial (Lenovo) | its last 8 characters |
| serial + 12 characters of manufacturing order (QR) | its first 8 characters |

`_ems_find_by_label()` finds the equipment; `_ems_suggested_serial()` proposes the serial of one nobody registered, which the user sees before saving.

### State

```mermaid
stateDiagram-v2
    [*] --> in_centre : registered
    in_centre --> lent : a loan is delivered
    lent --> in_centre : a loan is returned
    in_centre --> retired : action_retire (wizard: reason, date, details)
    lent --> retired : action_retire, only stolen or lost
    retired --> in_centre : action_undo_retire
```

`state` and the retirement fields only change through EMS's own flows: `create()`/`write()` refuse them unless `_ems_flow()` (a `SERVER_FLAG`, not a plain context key) or `env.su`. Retiring a lent laptop as stolen or lost closes its loan (`_ems_set_lost()`) and undoing it reopens the loan; any other reason needs the return first. There is no `active` field: a retired laptop has to be found by whoever reads its label.

A retired laptop **keeps its addresses**: a stolen one's VPN key may still be valid. `action_release_addresses()` frees them once the key has been revoked.

`last_check_date` is the last day somebody read its label. Imported equipment has none, and the form says so.

### Counts

`ems_scan(code)` adds one line and returns the message the scanner shows. The result is `found`, `moved` (registered elsewhere), `lent` (its place and state don't change: its return is registered on the loan), `retired` or `unknown`; an unknown one is registered from its line, and `_ems_link_count_lines()` turns that line into a found one. `action_finish()` moves what was read to the place counted, stamps `last_check_date` and lists what was expected and not read as `missing`; it retires nothing.

## Scanner widget

`<widget name="ems_equipment_scan"/>` (view widget) works on any form whose model has `ems_scan(code)`, returning `{type, message}` or an action. It takes what is typed, a barcode reader (which types and presses Enter) and the camera (Odoo's own `BarcodeVideoScanner`, which needs HTTPS).

## Access control

| Role | Equipment and counts | Categories and VPN ranges |
|------|----------------------|---------------------------|
| Equipment administrator (`group_equipment_admin`: TAC coordination, administrator) | all | all |
| Equipment manager (`group_equipment`: Direction, Head of Studies, Deputy Head of Studies) | read, write, create | read |
| Secretariat (`group_secretary`) | read | read (categories) |
| Anyone else | none (their own loan: [equipment_loan.md](equipment_loan.md)) | none |

Record level: none, every manager works on the whole centre.

## Cost

Measured on 1,500 laptops in one place (synthetic, rolled back): finding a label 2 ms (2 queries, indexed), a page of the list 4 ms, reading one label in a count 6 ms, opening the count 17 ms, finishing it 0.2 s. The only query that grows is the count's own list of what is still to be read, bounded by the place (`space_id` is indexed).

## Tests

`tests/test_equipment.py`, `tests/test_equipment_tour.py`, rows in `tests/test_access_matrix.py`; screenshots in `tests/test_docs_screenshots_equipment.py`.
