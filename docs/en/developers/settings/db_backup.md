# Database backups (issue #1050)

Administrators take, list, download and delete backups of the database from **Settings → Backups**, with no shell access to the server. The standard database manager of the web client is switched off (`list_db = False`, enforced by `install.sh` and `update.sh` through `scripts/odoo_conf.sh`), so this screen is the only web way to obtain a dump. `deploy.sh` takes its pre-upgrade backup through the same code.

## Model

`ems.db_backup` is the catalogue: format, state (`pending` / `done` / `failed`), origin (`manual`, `deploy`, `drive`), date, EMS version, size, where it is kept (`storage`: `local`, `outbox`, `drive`), the Drive file id and the last error.

Where finished backups live is one company setting (`res.company.backup_mode`): **local** (the `ems_backups` folder in Odoo's data dir, mode 0700) or **drive** (the backups folder of the shared drive). One place, never both, so list, download, rotation and delete always look at the same files and nothing has to be kept in sync. In drive mode the list is brought up to date from Drive when the menu opens (`action_open` → `_sync_drive`): files Drive has and the catalogue lacks (a deploy's, one put there by hand) are added, records whose file is gone are dropped. `backup_mode`, its target and both error fields are only written by that move and by the Drive test: `res.company.write` refuses them to any user, the administrator included.

```mermaid
flowchart TD
    A[Administrator: save a new backup / deploy.sh] --> B[dump_db zip or pg_dump]
    B --> C[gpg encrypt to company public key, in ems_backups]
    C -->|mode local| K[(kept on the server)]
    C -->|mode drive| U{upload}
    U -->|ok| D[(Drive; local file removed)]
    U -->|Drive down| O[(outbox: stays on the server, state 'Waiting for Drive')]
    O -->|hourly job| U
    O -->|3rd failed attempt, then daily| N[notice in the administrators' daily summary]
```

- **Encrypted by default** to the OpenPGP **public** key in `res.company.backup_gpg_public_key` (a private key is refused). `res.company.backup_encrypt` (default on) can turn it off: the dump is then kept as it is, with no `.gpg` ending, in the same places. With it on, no backup starts without a key and the Settings screen refuses to save without a key or without unticking the option (`set_values`, the same pattern as the Drive test); it is checked there and not as a constraint so a clean install, which has no key yet, still loads. The server cannot read what it makes.
- **Drive never loses a backup**: the encrypted file is written on the server first; the upload only deletes it after it succeeded. A failure leaves it as `outbox` and `_cron_retry_outbox` (hourly) uploads it later. Pending uploads above `backup_outbox_max_mb` warn the administrators.
- **Changing the place** (`_request_mode` from Settings) is a `queue_job` that moves every backup (upload and delete the local file, or check free space, download, compare the size and send the Drive copy to the bin) and only then writes the new `backup_mode`; a failure leaves mode and backups as they were and shows the reason (`backup_mode_error`). Choosing Drive runs `_test_drive` first (upload a probe, find it, delete it) and refuses the change with the reason if it fails; the last error is kept in `backup_drive_error`, and `_cron_test_drive` repeats the test daily in drive mode.
- **Disk space**: `_check_can_start` also refuses to create a backup when the free space in the backups folder is below `BACKUP_DISK_FACTOR` (2) times the database size, because the dump, the zip and the encrypted file can exist together. Moving backups from Drive to the server has its own check (`DISK_MARGIN`).
- **Rotation** (`_cron_rotate`, daily): `none`, `age` (days) or `space` (MB), always keeping the newest `backup_keep_last`. In Drive it sends files to Drive's bin (recoverable 30 days). Deleting a record deletes the file where it is kept (`unlink`).
- **Download**: `/ems/db_backup/<id>/download` streams the encrypted file a chunk at a time from the server's disk or from Drive (never the whole file in memory), as often as needed while it exists.

## deploy.sh

`deploy.sh` runs `update.sh` first and then `backup_database`, so the **new code** takes the backup against the not yet upgraded database: `ems.db_backup._deploy_backup(plain_zip, info_path)` writes the dump to the deploy's temporary `plain_zip` (the rollback copy, unzipped into `WORK_DIR`, removed when the script ends) and the encrypted copy as above. It creates no record (the table may not exist yet) and reads only fields that predate the release; `_deploy_register(info_path)` adds the record after the upgrade. A problem with the encrypted copy (no key, Drive down) never stops the deploy: the rollback copy exists and the problem is stored on the record. The release that first carries this finds the old code and schema in production: there `_deploy_backup` fails and `deploy.sh` falls back to the plain `pg_dump` + filestore zip in `/root/backups` it always made (`legacy_backup_database`), to be removed once every installation has gone through one deploy with this.

The only unencrypted copy of the database is that temporary one. It is produced by a **private** method (`_deploy_backup`), which no RPC can call (`TestDbBackupDownload` checks it), so only whoever has a shell on the server can ask for it.

## Access

| Role | Read | Create | Write | Delete | Start / download / change place |
|------|------|--------|-------|--------|---------------------------------|
| Administrator (`base.group_system`) | yes | yes | only `backup_format`, only when creating (creating a backup queues it: there is no draft) | yes (not while in progress) | yes |
| Everybody else | no | no | no | no | no |

Every entry point checks the group itself (`_check_administrator`), whatever the view shows: create/write/unlink guards, `_check_can_start` (before the record is created), `action_download`, `action_open`, `_request_mode`, the controller. The file path is derived from `os.path.basename(file_name)` inside the 0700 folder. A permission audit with one user per EMS role (menu, ACL, RPC create/search) found only `settings_admin` and `base.group_system` able to reach it.

## "Odoo way"

Odoo has no per-user backup screen: its database manager is public by design (master password only) and cannot be limited to a group. Its `odoo.service.db.dump_db()` cannot be reused either: it is decorated with the manager's `list_db` switch and refuses to run once the manager is closed (found by running a deploy backup against the real database, which the unit tests, that replace the dump, did not show). `models/shared/backup_dump.py` is the same dump without that switch (`TestBackupDump` runs it on a throwaway database with `list_db = False`), and it adds the filestore to the zip straight from where it is instead of copying it into a temporary folder first. Background work is `queue_job` and `ir.cron`, already in the stack; notices go through `ems.info_notice` (the daily summary). Drive uses the Google Workspace integration's service account and the Drive API client already in `google.workspace.mixin`; rclone would add a FUSE service, its own credentials and hang-prone mounts for no gain.

## Cost

A backup is one dump (the filestore goes into the zip file by file, no temporary copy of it), then `gpg` disk to disk: constant memory, time dominated by the dump (the production import below, which includes a full restore, takes about 3 min on 456 MB). Drive uploads and downloads go in 8 MB chunks. The hourly job is one indexed search (`storage = 'outbox'`), the daily ones a search over the catalogue (one row per backup, tens at most) and one Drive `files.list`; opening the menu in drive mode costs one `files.list` (about a second, and it is skipped silently if Drive does not answer).

## Restoring

`scripts/restore_backup.sh` restores a `.gpg`, `.zip` or `.dump` backup without Odoo's web interface (it needs the private key in the user's gpg keyring). By default into a new database, locked away from the Odoo service from the moment it is created, before loading it; `--db ems --replace` for production, followed by `./upgrade.sh`. Tested with both formats on throwaway databases. A backup does not contain `odoo.conf`: keep its `secret` separately. User manual: [`docs/en/admin/backups.md`](../../admin/backups.md).

## Production to development import

`scripts/dev/import_production.sh <backup> [<google_account> [<domain>]]` restores a backup (`.zip`, `.dump`, `.sql`, or `.gpg` of those) into a throwaway database locked away from the service, anonymises it (`scripts/dev/anonymize.sql`), scans the whole copy for any original sensitive value (`scripts/dev/leak_scan.py`: it reports table, column and kind, never the value), swaps it in as `ems` and runs `devel.sh`. It refuses to run unless the machine declares `ems_server_role = dev`. `--no-swap` leaves the anonymised copy aside; `--allow-leaks` continues past a scan finding. The filestore is not restored and every attachment row with a file is deleted. Logins are kept only for administrators; the development password is `EMS_DEV_PASSWORD` (default `ems-dev`). Tests: `TestAnonymizeProduction`. Measured on the dev database: restore + anonymise + scan about 3 min 18 s (scan about 2 min 20 s).
