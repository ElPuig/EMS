# Changes

## Academic history records imported from a file can be deleted too:

- The secretariat, the Head of Studies and the Director can now delete a record of the academic history imported from a file (e.g. the 2024-2025 history imported in August 2026), with the same confirmation and chatter note as a record added by hand. Some of those records hold grades that were really from 2025-2026 (pending first-year modules taken in second year), and until now only the administrator could remove them.
- A record EMS generated from the grade sessions still cannot be deleted this way: it is corrected with the grade review.
- New read-only flag on the year record, set only when Odoo's importer creates it and never changeable afterwards; a migration flags the records already imported.

# Related with

- Closes #998
