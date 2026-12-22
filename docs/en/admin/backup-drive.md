[Català](../../ca/admin/backup-drive.md) | [Castellano](../../es/admin/backup-drive.md) | [English](backup-drive.md)

---

# Backups folder in Drive

EMS can keep its database backups in a Drive folder instead of on the server (see [Database backups](backups.md), where the place is chosen):

- every backup, encrypted, is uploaded to a folder of a shared drive and removed from the server's disk;
- the backup EMS takes before every deploy goes there too, and appears in the backups list;
- the rotation chosen in Settings (by age or by space) sends the oldest ones to the shared drive's bin; other files in the folder are not touched;
- if Drive does not answer, the backup waits on the server and is uploaded later: nothing is lost.

**Required role:** Administrator

---

## Access

Navigate to: **Settings → EMS Management → Google Workspace Settings → Backups folder in Drive**

---

## Set it up

1. In Google Drive, create a folder in a shared drive and copy its link. **The backups hold all the centre's personal data**: give the folder restricted access, not the one of the minutes.
2. Add the service account of the Google Workspace integration (the `client_email` of its JSON key) as a member of that shared drive, with the **Content manager** role.
3. In EMS, paste the link in **Backups folder in Drive**, save, and click **Test Drive**. Only after the test works can **In Drive** be chosen as the place for the backups.

The Google Workspace integration must be enabled (**Enable Google Workspace**) and **Dry-run mode** off: with it on nothing is sent to Drive and the test fails.

To stop using Drive, choose **On this server** in **Where backups are kept**: the backups come back to the server first.

## Encryption

Every backup is encrypted before it leaves the server, with the key in **Settings → Backup encryption key**; only whoever holds the matching private key can open it. See [Database backups](backups.md).

---

[← Back to index](index.md)
