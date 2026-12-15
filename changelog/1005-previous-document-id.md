# What's new

## Previous DNI/NIE (the NIE kept after getting a DNI):

- New `res.partner.previous_document_id` ("Previous DNI/NIE", Char, `copy=False`) for students and family contacts: the identity document a person had before the current one, typically the NIE of someone who later got Spanish nationality and a DNI, still found on old requests, certificates and records (issue #1005).
- Filled in by itself once: when `document_id` goes from a valid NIE to a valid DNI (check letters included, so a typo fix archives nothing) on a student-like or family contact whose previous field is still empty, `write()` copies the old NIE there, whatever the way in (form, approved DNI/NIE document, family contact data request, Esfera import). Once it has a value, or when a write carries both fields, nothing is automatic.
- Changed by hand only by the secretary's office, the Head of Studies (Deputy and Director included) and academic or system administration, on the form and on the server (`_ems_check_previous_document()`, with the record number's role check renamed to `_ems_user_manages_identifiers()`); a tutor sees it read only, yet a DNI they type still keeps the NIE (the system's own write). Guidance can't change it, nor the DNI/NIE, already refused by #465's field guard (now covered by a test).
- Student form (Identification column, below the DNI/NIE), applicant page and an optional contacts list column (hidden by default).
- The Students search bar's main Student field also matches the previous DNI/NIE.
- Certificates made out to the previous document are accepted as the student's (`ems.base._get_certificate_document_id_problem()`), and an existing family contact is recognised by it in the Esfera import, the contact data request and the portal's sibling match.
- Esfera student import: a row carrying both a DNI and a NIE puts the NIE in the previous field (it was dropped before).
- Secretary and teacher manuals (ca/es/en) with the student form header screenshot refreshed, developer docs (including why OCA's `partner_identification` was not used) and ca/es translations.
