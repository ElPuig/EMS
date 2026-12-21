[Català](../../ca/admin/backup-drive.md) | [Castellano](../../es/admin/backup-drive.md) | [English](backup-drive.md)

---

# Backups folder in Drive

EMS can keep in Drive a copy of the backup taken before every deploy:

- after a deploy that went well, the backup (database and files, in a single `.zip`) is uploaded to a folder of a shared drive;
- the copies older than 30 days are sent to the shared drive's bin; other files in the folder are not touched;
- if the upload fails, the deploy is not affected: the backup stays on the server and the deploy log says so.

**Required role:** Administrator

---

## Access

Navigate to: **Settings → EMS Management → Google Workspace Settings → Backups folder in Drive**

---

## Set it up

1. In Google Drive, create a folder in a shared drive and copy its link. **The backups hold all the centre's personal data**: give the folder restricted access, not the one of the minutes.
2. Add the service account of the Google Workspace integration (the `client_email` of its JSON key) as a member of that shared drive, with the **Content manager** role.
3. In EMS, paste the link in **Backups folder in Drive** and save.

The Google Workspace integration must be enabled (**Enable Google Workspace**). With **Dry-run mode** on, nothing is uploaded: EMS only writes in its log what it would have uploaded.

To stop uploading backups, empty the field. The files already in the folder stay there.

---

[← Back to index](index.md)

## Encryption

If the company has a backup encryption key (**Settings → Backup encryption key**), the copy uploaded to Drive is encrypted with it and its name ends in `.gpg`; only whoever holds the matching private key can open it. See [Database backups](backups.md).
