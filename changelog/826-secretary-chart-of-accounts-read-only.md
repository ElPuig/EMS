# Fixes

## Chart of Accounts read only for the Secretary:
- The Secretary can consult Odoo's Chart of Accounts but not change it, and the list still offered New, Duplicate and Delete, which failed on save. Those buttons are now shown only to whoever can use them; accounting users keep them. The same applies to the list opened from "Review Chart of Accounts" in the first steps of the Invoicing dashboard.
- Done by removing the `create="1" delete="1"` of the two native lists, so Odoo works the buttons out from each user's access rights (no role is named anywhere). The server already refused the changes; a test now covers it.
- The second finding of the issue (help of `ems.erasmus.resolution.call_audience` without Catalan and Spanish) was already fixed in v18.0.0.59.0: checked in both `.po` files and in the database.
