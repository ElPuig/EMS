# Technical Reference: reception of equipment

The delivery note the equipment arrives with and the registration of each piece by reading its label. The insurance company only accepts equipment whose serial number is in a delivery note.

**Module files:** `models/equipment/{equipment_delivery,label_photo,delivery_wizards}.py`, `controllers/equipment_claim.py`, `views/equipment/delivery.xml`, `static/src/js/backend/equipment_register_list.js`.

```mermaid
erDiagram
    EMS_EQUIPMENT_DELIVERY ||--o{ EMS_EQUIPMENT_DELIVERY_LINE : line_ids
    EMS_EQUIPMENT |o--o{ EMS_EQUIPMENT_DELIVERY_LINE : equipment_id
    RES_PARTNER |o--o{ EMS_EQUIPMENT_DELIVERY : "supplier_id (provider)"
    EMS_EQUIPMENT |o--o{ EMS_EQUIPMENT : replacement_id
```

A line is a serial number of the note. It is `received` until its equipment is registered, which is the only way a laptop gets into EMS from a delivery note.

## Registering

**Reception > Register equipment** lists the lines, the received ones first. `ems_scan(code)` and `ems_scan_photo(codes)` answer its label reader ([how it works](equipment.md#reading-a-label)):

| Code read | Effect |
|-----------|--------|
| A received line's serial number | `_ems_register()`: creates the equipment with the note's data, the MAC address and machine type of the photo, and the photo |
| One already registered | Says so, and keeps the photo if it had none |
| One in no note | Asks: it is the similar one of a note (`ems_scan_pair()`), or it has no note (`ems_scan_new()`) |
| 12 hexadecimal digits (MAC) | Kept on the last equipment this user registered in the last `MAC_WAIT` minutes, which is the same box |
| 13 digits (EAN) | Refused: the product's code |

`ems_scan_pair()` accepts one character of difference: the label's number stays in `serial` and the note's in `printed_serial`. `action_register()` does the same as reading the label, for the ticked rows.

`EmsEquipment.create()` links each new laptop to the lines that list it, and creating a line links it to a laptop already registered (`_ems_link_known()`): the note can come before or after. Deleting a laptop registered by mistake puts its lines back to `received`.

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> partial : some of its lines are registered
    partial --> done : the last one is
    pending --> done : all at once
```

The note's `state`, `line_count` and `pending_count` are computed from its lines.

## What counts as documented

`ems.equipment.documented` (stored): a line of a delivery note with its file.

## Rules kept on the server

- Registering needs the right to create equipment (`_ems_check_registers()`), whatever the client sends: the secretariat uploads notes and cannot register.
- What registering sets (`LINE_FLOW_FIELDS`) is refused on a plain `write()`/`create()`; only `SERVER_FLAG` or the superuser lifts it.
- Once a label of it has been read, a note is not deleted, nor its registered lines; its file can be replaced, not emptied.

## Claim

`ems.equipment.claim_wizard` builds a ZIP (a spreadsheet, each delivery note once, the photos of the labels and each police report once) in a temporary file, and `/ems/equipment/claim/<wizard>` streams it, only to whoever created the assistant. Neither the spreadsheet nor the names of the files have the borrower's name: it leaves the centre.

## Access control

| | Equipment administrators and managers | Secretariat |
|---|---|---|
| Delivery notes and their lines | Read, write, create, delete (unregistered) | The same |
| Register equipment, and its menu | Yes | No |
| Claim | Yes | Yes |

## Cost

Measured with 1,500 laptops and 300 lines to register in 60 notes (synthetic, rolled back, cold): the list to register 4 ms (4 queries), registering the label of a photo 12 ms (17), a label in no note (looking for a similar one) 2 ms (3).

## Tests

`tests/test_equipment_delivery.py`, `tests/test_equipment_delivery_tour.py`, `tests/test_access_matrix.py`.
