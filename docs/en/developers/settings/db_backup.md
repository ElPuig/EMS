# Database backups from Settings (issue #1050)

Administrators take a backup of the database from **Settings → Backups** without shell access to the server. The
standard database manager of the web client is switched off (`list_db = False`, enforced by `install.sh` and
`update.sh` through `scripts/odoo_conf.sh`), so this screen is the only web way to obtain a dump.

```mermaid
flowchart LR
    A[Administrator: Backups form] -->|Start backup| B[ems.db_backup state=pending]
    B -->|queue_job| C[dump_db zip or pg_dump]
    C --> D[gpg encrypt to company public key]
    D -->|to Drive| E[Drive upload]
    D -->|to download| F[kept 24 h in a 0700 folder]
    F -->|one-time link| G[/ems/db_backup/id/download/]
    F -->|cron hourly| H[purge expired]
```

## Rules

- Every backup is encrypted to the OpenPGP **public** key in `res.company.backup_gpg_public_key`
  (**Settings → Backup encryption key**). The server never holds the private key; a private key is refused.
  Without a key a backup cannot start.
- Format: `zip` (database and filestore) or `dump` (`pg_dump`, database only). Destination: Drive, download, or both.
- A download is encrypted too, available once and for 24 hours, streamed, and the file is removed from disk as soon as the download starts (the open descriptor keeps it readable), so even an interrupted transfer leaves nothing behind.
- Only `base.group_system`. The checks are server side too (create/write/unlink guards, `action_start`, the download
  controller), so a hidden button or a forged RPC gets the same refusal (`TestDbBackup`).
- The file path is derived from `os.path.basename(file_name)` inside `<data_dir>/ems_backups` (mode 0700).

| Role | Read | Create | Write | Delete | Start / download |
|------|------|--------|-------|--------|------------------|
| Administrator | yes | yes | guarded | yes | yes |
| Everybody else | no | no | no | no | no |

## Requirement

`gpg` (package `gnupg`, listed in `apt-requirements.txt`) must be installed: `install.sh`, `upgrade.sh` and the CI install it from that file, so every deploy brings it. Without it the screen refuses to start a backup and says so.

## "Odoo way"

Odoo has no per-user backup screen: its database manager is public by design (master password only) and cannot be
limited to a group. `odoo.service.db.dump_db()` is the same function the manager calls; it is not guarded by
`list_db`, so it can be reused behind the group check. Background work uses `queue_job`, already in the stack.

## Cost

One backup is one dump streamed to disk, then `gpg` disk to disk: constant memory whatever the size, time dominated
by the dump. The purge cron is one indexed query per hour. Measured on the dev database (456 MB): the whole
production import (see below) takes about 3 min.

## Production to development import

`scripts/dev/import_production.sh <backup> [<google_account> [<domain>]]` restores a backup (`.zip`, `.dump`, `.sql`,
or `.gpg` of those) into a throwaway database locked away from the service, anonymises it (`scripts/dev/anonymize.sql`),
scans the whole copy for any original sensitive value (`scripts/dev/leak_scan.py`: it reports table, column and kind,
never the value), swaps it in as `ems` and runs `devel.sh`. It refuses to run unless the machine declares
`ems_server_role = dev`. `--no-swap` leaves the anonymised copy aside; `--allow-leaks` continues past a scan finding.
The filestore is not restored and every attachment row with a file is deleted. Logins are kept only for administrators;
the development password is `EMS_DEV_PASSWORD` (default `ems-dev`). Tests: `TestAnonymizeProduction`.
Measured on the dev database: restore + anonymise + scan about 3 min 18 s (scan about 2 min 20 s).
