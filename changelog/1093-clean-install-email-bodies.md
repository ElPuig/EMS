# Fixes

## English text of five email templates on a clean installation:
- Installing with `--load-language=ca_ES,es_ES` leaves English inactive, and Odoo then stores whatever is written in any language as the English value too. Five templates (enrolment, authorizations, contact data request, convalidation resolved and convalidation information request) carried their translations as extra records in their own XML, so their English subject and body ended up in Spanish.
- Their translations now live in the `.po` files, like every other template's. Existing installations keep the same texts, and one already affected gets its English back on the next upgrade.
- New test: loading every email template with English inactive must not change any English text.
- The Spanish enrolment email said "conceptes" (Catalan) instead of "conceptos"; corrected, with a migration for existing installations.
