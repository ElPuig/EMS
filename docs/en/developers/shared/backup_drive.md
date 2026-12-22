# Backups in Drive (issues #962, #1050)

Drive is one of the two places the database backups can be kept (`res.company.backup_mode`); the model, the modes, the outbox for a Drive that does not answer, the rotation and `deploy.sh`'s part are in [Database backups](../settings/db_backup.md). This page is the Drive side.

`google.workspace.mixin` (`models/shared/google_workspace_mixin.py`) has the only Drive calls for backups, all through the integration's service account, which must be a member of the shared drive (Content manager; a service account has no "My Drive" quota):

| Method | What it does |
|--------|--------------|
| `_gw_backup_drive()` | The Drive client and the folder id taken from `backup_drive_folder_url`; `UserError` if the integration is off, dry-run, or the folder is missing |
| `_gw_backup_upload(path, name)` | Resumable upload in chunks (never the whole file in memory); returns the file id |
| `_gw_backup_list()` | Files of the folder named like a backup (`ems_v...zip|dump[.gpg]`), newest first, in 100-file pages; anything else in the folder is ignored |
| `_gw_backup_stream(file_id)` | Generator over the file's bytes, 8 MB at a time. The Drive request is built before returning it, because a download is read after the request's cursor is closed |
| `_gw_backup_download(file_id, path)` | The same, written to a file |
| `_gw_backup_trash(file_id)` | Sends the file to Drive's bin (recoverable 30 days) |
| `_gw_backup_test()` | Uploads a probe file, finds it and sends it to the bin (Content manager is enough; only a Manager can delete for good): proves the whole path |

Every method raises instead of returning "nothing done", so a caller never mistakes a skipped upload for a successful one. The backups are encrypted by `ems.db_backup` before anything is uploaded.

## Access

The folder field carries `groups='base.group_system'` (company and settings): only the Administrator reads or edits it, through the Settings screen or by RPC (`TestBackupDrive` checks a teacher gets an `AccessError` on both). The Drive calls read it with `sudo()`.

User manual: [`docs/en/admin/backup-drive.md`](../../admin/backup-drive.md).

## Cost

An upload or download streams in chunks: constant memory whatever the size. A listing is one `files.list` filtered by folder and name, paged by 100.
