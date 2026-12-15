# What's new

## Student record number (número d'expedient):

- New `res.partner.record_number` (Integer, `copy=False`): the correlative number the centre has given each new student since it opened. For now the secretariat types it in; whether EMS generates it later is still to be decided (issue #1004).
- Unique among every contact when set, archived ones included: `_ems_check_record_number()` runs from `create()`/`write()` before the INSERT/UPDATE and names the contact that already holds it (holder lookup shared with the IDALU check, `_ems_identifier_holder()`), backed by a partial unique index `res_partner_record_number_unique` (`WHERE record_number > 0`) built in `ResPartner.init()`, since every contact without a number shares 0. Negative numbers and one number for several contacts at once are refused.
- Only the secretary's office, the Head of Studies and academic administration change it, on the form and on the server (a tutor can otherwise write their tutorands by RPC). Every role that reads students sees it read only on the form, like the IDALU.
- Student form (Identification column, below the Student ID), Students list column (empty instead of 0, no thousands separator), search by number and a **Without record number** filter.
- The Students search bar's main Student field (what Enter searches) now also matches the IDALU, the DNI/NIE and the record number, not only the name and corporate email (the number as text: `=` on an integer fails on any typed name).
- The "Update students from CSV" wizard maps a Record number column, so the current students' numbers can be loaded matched by IDALU: a blank cell leaves the number untouched, a non-numeric one is reported for that row only.
- Merging duplicate contacts hands the record number over to the destination, like the IDALU (`partner_merge_wizard.py`, now generic over both identifiers).
- Secretary and teacher manuals (ca/es/en) with refreshed screenshots (student form header, CSV update wizard, teachers' student list), developer docs and ca/es translations.
