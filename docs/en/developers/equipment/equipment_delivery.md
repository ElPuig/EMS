# Technical Reference: delivery documents

The document equipment arrives with, the roll call of what is in the boxes and its bulk registration. The insurance company only accepts equipment whose serial number is in a delivery note or invoice.

**Module files:** `models/equipment/equipment_delivery.py`, `models/equipment/delivery_wizards.py`, `controllers/equipment_claim.py`, `views/equipment/delivery.xml`.

```mermaid
erDiagram
    EMS_EQUIPMENT_DELIVERY ||--o{ EMS_EQUIPMENT_DELIVERY_LINE : line_ids
    EMS_EQUIPMENT |o--o{ EMS_EQUIPMENT_DELIVERY_LINE : equipment_id
    RES_PARTNER |o--o{ EMS_EQUIPMENT_DELIVERY : "supplier_id (provider)"
    EMS_EQUIPMENT |o--o{ EMS_EQUIPMENT : replacement_id
```

One laptop may be in several documents (delivery note and invoice), so the link is on the line.

## The roll call

`ems_scan(code)` answers the shared scanner widget (`static/src/js/backend/equipment_scan.js`):

| Code read | Effect |
|-----------|--------|
| A serial number of the document | Its line is `received` |
| Another serial number | A line with `listed = False`, result `unlisted` |
| 12 hexadecimal digits (MAC) | Kept on the last line read, which is on the same box |
| 13 digits (EAN) | Refused: the product's code |

`suggestion_id` is the only missing serial number that differs in one character. `action_pair()` keeps the one of the label in `serial` and the one of the document in `printed_serial`.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> incomplete : action_confirm(), something missing
    draft --> complete : action_confirm()
    incomplete --> complete : the rest is received
```

`action_confirm()` creates what was received and is not registered yet, and completes the empty brand, model, SACE and MAC of what already was. `EmsEquipment.create()` links each new laptop to the lines that list it, and creating a line links it to a laptop already registered: the document can come before or after.

## What counts as documented

`ems.equipment.documented` (stored): a listed line of a document of type `INSURANCE_DOCUMENTS` (delivery note, invoice) with its file. A line that is not in the document never counts, registered or not.

## Rules kept on the server

- What the roll call sets (`LINE_FLOW_FIELDS`, `confirm_date`) is refused on a plain `write()`/`create()`; only `SERVER_FLAG` or the superuser lifts it.
- A confirmed document is not deleted, nor its registered lines; its file can be replaced, not emptied.

## Claim

`ems.equipment.claim_wizard` builds a ZIP (a spreadsheet and each document once) in a temporary file, and `/ems/equipment/claim/<wizard>` streams it, only to whoever created the assistant. It has no borrower's name: it leaves the centre.

## Access control

| | Equipment administrators and managers | Secretariat |
|---|---|---|
| Documents and their lines | Read, write, create, delete (unregistered) | The same |
| Register equipment | Yes | No |
| Claim | Yes | Yes |

## Tests

`tests/test_equipment_delivery.py`, `tests/test_equipment_delivery_tour.py`, `tests/test_access_matrix.py`.
