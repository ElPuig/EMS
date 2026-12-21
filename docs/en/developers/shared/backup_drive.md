# Deploy backups in Drive (issue #962)

`deploy.sh` takes a backup of the database and the filestore before every deploy (`/root/backups`,
30 days). Once the upgrade has gone well it also uploads that file to a folder of a shared drive.

```mermaid
flowchart LR
    A[backup_database: zip in /root/backups] --> B[update.sh + upgrade.sh]
    B -->|fails| R[restore_backup, nothing uploaded]
    B -->|ok| C["upload_backup_to_drive (odoo shell)"]
    C --> D["google.workspace.mixin._gw_upload_backup(path)"]
    D --> E[resumable upload in chunks]
    E --> F[older than 30 days: to the shared drive's bin]
```

## Decisions

- **Setting:** `res.company.backup_drive_folder_url` (Settings > Google Workspace), separate from the
  minutes' folder: the backup holds every personal datum of the centre and needs tighter access.
  The folder id is read with the same `DRIVE_FOLDER_ID` pattern as the minutes.
- **After the upgrade, not before:** until `update.sh` pulls the new code, the code that runs is the
  previous release's, which may not have the method yet.
- **`odoo shell`, not a bash client:** the service account key lives encrypted in the database;
  `_gw_get_drive_service()` already decrypts it. No new credential on the server. (Odoo's own
  Drive/rclone options were ruled out for that reason.)
- **Memory:** the zip (the whole filestore) is streamed with `MediaFileUpload(resumable=True)`, never
  read into memory.
- **Never fatal:** an upload error only prints a warning and `deploy.sh` ends green: the local copy
  exists. A failure while cleaning old backups does not undo the upload either.
- **Retention:** `BACKUP_RETENTION_DAYS` (30, like the local copies). Only files named `ems_v*.zip`
  go to the bin (reversible for 30 days more); anything else in the folder is left alone.
- **Skipped without error:** Google Workspace disabled, folder empty, or dry-run (only logged).
- The service account is a member of the shared drive (a service account has no "My Drive" quota).

## Encryption

When the company has a backup encryption key (`res.company.backup_gpg_public_key`, an OpenPGP public key),
`_gw_upload_backup(path, encrypted=True)` encrypts the file to `<name>.gpg` (`models/shared/backup_crypto.py`,
streamed disk to disk) before uploading it and removes the temporary copy. Without a key the upload still happens
unencrypted, with a WARNING in the log, so a deploy never loses its off-site copy. Backups taken from the
Settings screen are described in [Database backups](../settings/db_backup.md).

## Access

The field carries `groups='base.group_system'` (company and settings): only the Administrator reads or edits
it, through the Settings screen or by RPC (`TestBackupDrive` checks a teacher gets an `AccessError` on both).
The upload itself reads it with `sudo()`.

User manual: [`docs/en/admin/backup-drive.md`](../../admin/backup-drive.md).

## Cost

Once per deploy: one upload (streamed, constant memory whatever the filestore size) and one `files.list`
filtered by folder, name and creation date on Google's side, so it returns only the backups past the
retention (about one per deploy, in 100-file pages). No database query besides reading the company.
