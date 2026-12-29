# What's new:
## Laptop inventory:
- New "Equipment" app: the centre's laptops with their serial number, model, SACE code, place, VPN and WiFi addresses, and whether they are for students or for teachers.
- Labels are read with a barcode reader or the phone's camera: a registered laptop opens, an unknown one can be registered on the spot. The different codes a laptop carries (with an S in front, Lenovo's long code, the QR) lead to the same one.
- Counting a place: reading what is there says what is missing, what belongs somewhere else and what nobody had registered.
- Retiring a laptop (stolen, lost, broken, returned to the Generalitat) keeps its record; its VPN address is not given to another one until it is released.
- VPN ranges for students and for teachers: an address repeated or out of range is refused.
- The laptops the centre already has can be imported from a file, with a template.

## Equipment roles:
- TAC coordination and administrators manage everything; Direction and both Heads of Studies register, count and retire; the secretariat reads.

# Internal changes:
## A model of its own instead of Odoo's maintenance app:
- Odoo's app only assigns equipment to employees and makes every HR user its manager; the reasons are in the developer documentation.
- The label reader is a widget any form can reuse, and other kinds of equipment (keys, chargers) only need a new category.
