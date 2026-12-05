# Changes

## Upgrades now reload every Odoo module:

- Upgrades and deploys also reload Odoo's own modules, so their access rights, views, translations and fixes reach the database instead of staying as first installed. A deploy takes about a minute longer.
- What that reload would put back is set again by EMS on every upgrade: the hourly automatic check-out, the name of the attendance menu and Odoo's generic calendar (archived while unused).
- Changes made by hand in the app to Odoo's own menus or scheduled actions are lost on the next upgrade.

# Fixes

## Enrollment email in Catalan:

- A line of the enrollment proposal email showed words without accents.
