# Technical Reference: equipment inventory

The centre's laptops (and, by adding a category, anything else kept track of one by one: keys, chargers...): what there is, where it is, what its network addresses are and whether it is still there.

**Module files:** `models/equipment/`, `views/equipment/`, `security/groups.xml` (Equipment), `static/src/js/backend/{equipment_scan,equipment_register_list,label_photo}.js`.

The menus follow the life cycle: **Reception** (delivery notes and what has arrived: [equipment_delivery.md](equipment_delivery.md)), **Configuration** (what the technician has to do), **Loans** ([equipment_loan.md](equipment_loan.md)), **Inventory** and **Parameters**.

## Why a model of its own and not `maintenance`

Odoo's `maintenance` brings an equipment record, but `hr_maintenance` installs itself with it, and:

- it assigns equipment to an employee or a department only; students borrow laptops too;
- it makes every `hr.group_hr_user` an equipment manager with full rights, which in EMS includes the TAC, the management team and the secretariat's administrator;
- none of what the centre needs is there: audience, VPN and WiFi addresses, label reading, counts, loans that the borrower has to accept.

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
| `ems.equipment.category` | Kind of equipment. `serial_required` off means it is identified by a `code` of the centre's own; `network_required`, that it is not available until it has its VPN and WiFi addresses. "Laptop" is seeded (`data/main/ems.equipment.category.xml`, `noupdate`) |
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

`state` and `config_step` are stored computes: nothing writes them, so they cannot disagree with the loan, the addresses or the retirement they come from.

| `state` | When |
|---------|------|
| `registered` | Free, with something to configure (`config_step`) |
| `available` | Free, with nothing to configure: the only one that can be lent |
| `assigned` | Its loan is assigned or prepared |
| `lent` | Its loan is delivered |
| `retired` | It has a `retire_reason` |

"Received", the state before all these, belongs to the delivery note's line: the equipment does not exist until its label is read.

```mermaid
stateDiagram-v2
    [*] --> registered : its label is read
    registered --> available : addresses written, checked, or the guest user prepared
    available --> assigned : a loan is created
    assigned --> lent : it is delivered
    lent --> registered : it is returned ("Configure it again")
    lent --> available : it is returned ready to be lent
    assigned --> available : the loan is cancelled
    available --> registered : action_configure_again
    available --> retired : action_retire
    lent --> retired : action_retire, only stolen or lost
    retired --> available : action_undo_retire
```

`_ems_config_step()` is the list of **Configuration > Equipment to configure**:

| `config_step` | What is missing | How it is done |
|---------------|-----------------|----------------|
| `network` | VPN or WiFi address (`network_required`) | On the form, or `action_give_addresses()` for several |
| `check` | `to_configure`: it was returned or sent back | `action_configured()` |
| `guest` | `guest_user` without that user installed | [Ansible](ansible_file.md), then `action_configured()` |
| `ansible` | Its loan is assigned and not prepared | Ansible, then `action_configured()` (prepares the loan) |
| `password` | Its loan has a password to be changed | Ansible, then `action_configured()` |

`action_configured()` always opens `ems.equipment.configured_wizard`, which shows what each laptop becomes (`next_state`) and which ones have no file for Ansible; confirming it calls `_ems_configured()` and answers with where each one went (`_ems_state_notification()`), since they leave the list. The list is not editable in place: a click opens the form.

`ansible_state` (stored) says whether the laptop is in a file for Ansible: `missing` or `ready`, empty when it does not need one. Downloading the file keeps in `ansible_key` what it said (`_ems_ansible_key()`: user, addresses, audience and last password); another key means that the file is out of date.

`kea_state` (stored) does the same with the address reservation: see [File for Kea](kea_file.md).

`ems.equipment.address_wizard` gives addresses to several laptops: from the first one written, the next nobody has (`_ems_free()`, in batches of 64), skipping `.0`, `.255` and those of retired equipment. The VPN ones stop at the end of the range the first belongs to. Laptops that already have them keep them.

The retirement fields only change through EMS's own flows: `create()`/`write()` refuse them unless `_ems_flow()` (a `SERVER_FLAG`, not a plain context key) or `env.su`. Retiring a lent laptop as stolen or lost closes its loan (`_ems_set_lost()`) and undoing it reopens the loan; any other reason needs the return first. There is no `active` field: a retired laptop has to be found by whoever reads its label.

`retire_report` is the police report of a stolen or lost one, written when retiring it, on the form or for several at once (`ems.equipment.report_wizard`); undoing the retirement removes it.

A retired laptop **keeps its addresses**: a stolen one's VPN key may still be valid. `action_release_addresses()` frees them once the key has been revoked.

`last_check_date` is the last day somebody read its label. Imported equipment has none, and the form says so.

`label_photo` is the photo it was registered from, reduced to 1,600 pixels. Reading its label again never replaces it (`ems_store_label_photo()`); only the form does.

### Counts

`ems_scan(code)` adds one line and returns the message the scanner shows. The result is `found`, `moved` (registered elsewhere), `lent` (its place and state don't change: its return is registered on the loan), `retired` or `unknown`; an unknown one is registered from its line, and `_ems_link_count_lines()` turns that line into a found one. `action_finish()` moves what was read to the place counted, stamps `last_check_date` and lists what was expected and not read as `missing`; it retires nothing.

## Reading a label

`EquipmentScan` (`equipment_scan.js`) takes what is typed, a barcode reader (which types and presses Enter), the camera (Odoo's own `BarcodeVideoScanner`, which needs HTTPS) and a photo. `<widget name="ems_equipment_scan"/>` puts it on a form, saving it before each reading; with `options="{'fill': true}"` it writes the answer's `values` on the form instead, saved or not; the `ems_equipment_register_list` list has it above its rows.

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Model (ems.equipment.scan_mixin)
    B->>B: label_photo.js takes every code out of the photo (ZXing, turned and enlarged)
    B->>S: ems_scan_photo(codes)
    S->>S: _ems_photo_labels(): which codes are serial numbers, MAC addresses or machine types
    S-->>B: answers
    B->>S: ems_store_label_photo(photo), when an answer has photo_for
```

- The photo is read in the browser: nothing is sent to other services, and it is only uploaded once a laptop is found or registered.
- An answer is an action, or `{type, message}` with, optionally, `options` to choose from (`{label, method, args}`), `photo_for`, the equipment the photo is kept with, and `values`, for a form with `fill`.
- Any model with `ems_scan(code)` can use it by inheriting `ems.equipment.scan_mixin`. `_ems_one_label` refuses a photo with several laptops; `_ems_known_labels()` says which codes the screen expects.
- `_ems_photo_labels()` only guesses with codes that say what they are (Lenovo's `1S`, `S` + 8, serial + order). Otherwise it uses those the screen expects, or lets the user choose.
- With several boxes in a photo no MAC address is kept: there is no telling which one it belongs to.

## Access control

| Role | Equipment, configuration and counts | Parameters (categories, VPN ranges) |
|------|----------------------|---------------------------|
| Equipment administrator (`group_equipment_admin`: TAC coordination, administrator) | all | all |
| Equipment manager (`group_equipment`: Direction, Head of Studies, Deputy Head of Studies) | read, write, create | read |
| Secretariat (`group_secretary`) | read | read (categories) |
| Anyone else | none (their own loan: [equipment_loan.md](equipment_loan.md)) | none |

Record level: none, every manager works on the whole centre.

## Cost

Measured on 1,500 laptops in one place (synthetic, rolled back): finding a label 2 ms (2 queries, indexed), a page of the list 4 ms, reading one label in a count 6 ms, opening the count 17 ms, finishing it 0.2 s; the list of what has to be configured 3 ms (2 queries), giving addresses to 200 laptops with 800 already in use, 0.1 s to propose them (58 queries) and 0.3 s to write them; a file for Ansible of 200, 40 ms to mark them.  A photo takes 0.7 to 4 s to read, in the browser, and 200 to 350 KB in the filestore. The only query that grows is the count's own list of what is still to be read, bounded by the place (`space_id` is indexed).

## Tests

`tests/test_equipment.py`, `tests/test_equipment_tour.py`, rows in `tests/test_access_matrix.py`; screenshots in `tests/test_docs_screenshots_equipment.py`.
