# Changes

## Simpler student and family portal menu (one line, grouped, works on phones):
- The portal header had up to 11 entries plus the child selector, wrapped onto two lines, and on a phone (under 768 px) it showed nothing at all, not even the child selector.
- Home, Attendance, Grades and Communications stay in the open; the rest are grouped in two dropdowns: Paperwork (Enrollment and authorizations, Documentation, Convalidations, Certificates) and Participation (Erasmus+, Student walkouts). Only the entries that apply to the user and the selected child appear: a group with one entry shows as that entry, an empty group disappears.
- Profile moved to the user menu at the top right, where it replaces the native "My Account" link for portal users (it led to the home page, like Home). The child selector is now a pill at the right of the header.
- Below 992 px the menu folds into a ☰ dropdown with the groups as headings; the child selector and the user menu (as an icon) stay in view.
- One helper decides which entries a user sees (`res.partner._ems_portal_menu_keys()`), shared by the header, the home cards and the header's cache key, so the conditions are no longer repeated in two templates; `_ems_portal_menu(path)` builds the menu and marks the active entry on the server, replacing the inline script that did it in the browser. Same cost as before (measured on the dev database: ~38 ms and 34 queries per request for a family with several children, ~4 ms and 8 queries for a student, as with the previous cache key).
- New tests: who sees what, the grouping rule, the active entry, every entry opening exactly when it is shown, desktop and mobile showing the same entries; tours for a family switching child, a phone, and a minor student's own account.
- Family manuals (portal, enrollment, contact data, Erasmus+) updated in Catalan, Spanish and English, with new screenshots of the menu on a computer and on a phone.
