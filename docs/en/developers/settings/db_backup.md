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
- **Changing the place** (`_request_mode` from Settings) is a `queue_job` that moves every backup (upload and delete the local file, or check free space, download, compare the size and send the Drive copy to the bin) and only then writes the new `backup_mode`; a failure leaves mode and backups as they were and shows the reason (`backup_mode_error`). Choosing Drive runs `_test_drive` first (upload a probe, find it, bin it) and refuses the change with the reason if it fails; the last error is kept in `backup_drive_error`, and `_cron_test_drive` repeats the test daily in drive mode.
- **Disk space**: `_check_can_start` also refuses to create a backup when the free space in the backups folder is below `BACKUP_DISK_FACTOR` (2) times the database size, because the dump, the zip and the encrypted file can exist together. Moving backups from Drive to the server has its own check (`DISK_MARGIN`).
- **Rotation** (`_cron_rotate`, daily): `none`, `age` (days) or `space` (MB), always keeping the newest `backup_keep_last`. In Drive it sends files to Drive's bin (recoverable 30 days). Deleting a record deletes the file where it is kept (`unlink`).
- **Download**: `/ems/db_backup/<id>/download` streams the encrypted file a chunk at a time from the server's disk or from Drive (never the whole file in memory), as often as needed while it exists.

## deploy.sh

`deploy.sh` runs `backup_database` **before** `update.sh`, so the code still running takes the backup from its own database: `ems.db_backup._deploy_backup(plain_zip, info_path)` writes the dump to the deploy's temporary `plain_zip` (the rollback copy, unzipped into `WORK_DIR`, removed when the script ends) and the encrypted copy as above. It creates no record; `_deploy_register(info_path)` adds it after the upgrade. A problem with the encrypted copy (no key, Drive down) never stops the deploy: the rollback copy exists and the problem is stored on the record. If EMS cannot take the backup at all, `deploy.sh` falls back to the plain `pg_dump` + filestore zip in `/root/backups` (`legacy_backup_database`).

The `deploy.sh` that runs a release is the one of the previous release (`update.sh` replaces the file while bash keeps reading the old one), and an older one runs the **new** code on the old database. So `_deploy_backup` also works there: it turns `prefetch_fields` off, and only asks for columns that already existed (issue #1111). Keep it reading nothing a release adds.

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

`scripts/restore_backup.sh` restores a `.gpg`, `.zip` or `.dump` backup without Odoo's web interface (it needs the private key in the user's gpg keyring). It only restores: nothing is changed in the data.

| Machine / target | Locked away from the Odoo service | Attachments of a `.zip` |
|------------------|-----------------------------------|-------------------------|
| any, a database other than `ems` (default `ems_restored`) | yes | restored unless it is a development machine |
| production, `--db ems --replace` | no; then `./upgrade.sh` | restored |
| development (`ems_server_role = dev`), `--db ems --replace` | yes, until `devel.sh` | not restored |

The lock is set while the database is still empty, and the dump is loaded by the `postgres` superuser as the `odoo` role. A backup does not contain `odoo.conf`: keep its `secret` separately. User manual: [`docs/en/admin/backups.md`](../../admin/backups.md).

## A development database from production

```mermaid
flowchart TD
    A["restore_backup.sh backup --db ems --replace"] --> B["devel.sh"]
    B --> C{"ems_server_role = production?"}
    C -->|yes| X[stops: nothing changed]
    C -->|no| D["lock ems, cancel pending jobs and emails"]
    D --> E["scripts/dev/anonymize.sh: collect values, anonymize.sql, leak_scan.py"]
    E -->|a value is left| Y["stops: service stopped, ems locked"]
    E --> F["delete the filestore, redirect emails, neutralise integrations"]
    F --> G["upgrade.sh"]
```

- Before anonymising, `devel.sh` asks to write `ANONIMIZAR`. It never runs where `odoo.conf` says `ems_server_role = production` (`install.sh` writes it on a production installation, `deploy.sh` on every deploy).
- It anonymises once per restored backup (`ems.anonymised` system parameter): a second run would take the made up values for the original ones.
- `scripts/dev/leak_scan.py` collects the original values first and then searches the whole database for them. It reports table, column and kind, never the value. `--allow-leaks` goes on anyway.
- `--keep-real-data` skips the anonymisation, only to investigate an incident that needs the real data.
- Messages, attachments and the credentials of the integrations and of the incoming mail server are removed. The outgoing mail servers are kept, so a real delivery can be tried out: the development mail guard only lets it reach the developer and the allowed addresses. Logins are kept only for administrators; every password becomes `EMS_DEV_PASSWORD` (default `ems-dev`).

Tests: `TestAnonymizeProduction`. Measured with a production dump of 34 MB: restore 52 s, anonymisation and scan 2 min 28 s.
