# Upgrades reload every module (`-u all`)

`upgrade.sh` refreshes the code of every native Odoo module (apt) and `update.sh` the OCA ones
(git), so the upgrade runs `odoo -u all`: `ems_modules_to_upgrade` (`scripts/odoo_modules.sh`),
also used by `/deploy-check`. `deploy.sh`'s rollback sources the restored release's own copy of
the helper first.

```mermaid
flowchart LR
    A[apt / git: new code] --> B["odoo -u all"]
    B --> C[native and OCA data reloaded]
    C --> D[EMS data and .po files]
    D --> E["res.company._ems_reassert_native_data()"]
```

## What a native reload puts back

A native record without `noupdate` goes back to its module's values on every upgrade, and a native
`noupdate` record that was deleted is created again. Whatever EMS needs differently has to be set
again each time:

| Native data | What EMS does |
|---|---|
| `hr_attendance.hr_attendance_check_out_cron` (every 4 hours) | `_ems_sync_auto_checkout_cron()`: hourly with the EMS auto check-out; its next run is left alone |
| `resource.resource_calendar_std` (recreated if deleted) | `_ems_archive_unused_standard_calendar()`: archived while no company or resource uses it |
| `hr_attendance.menu_hr_attendance_root` and `hr_attendance_action` translations | EMS's own entry in `i18n/{ca_ES,es_ES}.po` |
| XML records EMS overrides | Reloaded with EMS's data, after the native modules |

A change made by hand in the app to a native record without `noupdate` (a renamed menu, a cron
interval) is lost on the next upgrade.

`res.company._ems_reassert_native_data()` runs from `data/main/reassert_native_data.xml`, on every
install and upgrade.
