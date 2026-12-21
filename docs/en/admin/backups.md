[Català](../../ca/admin/backups.md) | [Castellano](../../es/admin/backups.md) | [English](backups.md)

---

# Database backups

Administrators take a backup of the whole database from EMS itself, without access to the server:

- choose the **format**: a `.zip` with the database and the files (documents, photos, attachments), or a `pg_dump` archive with the database only;
- choose **where it goes**: uploaded to the backups folder in Drive, downloaded to your computer, or both;
- the backup is **always encrypted** with the centre's public key: only whoever holds the matching private key can open it, not even EMS or an administrator.

**Required role:** Administrator

![A finished backup](../../assets/admin/db_backup_form.png)

---

## Before the first backup: the encryption key

Navigate to: **Settings → EMS Management → Google Workspace Settings → Backup encryption key**

Paste the **public** key (the text between `-----BEGIN PGP PUBLIC KEY BLOCK-----` and `-----END PGP PUBLIC KEY BLOCK-----`) and save. A private key is refused: the server must never be able to read the backups it makes. EMS does not start any backup until this key is set.

The same key encrypts the backup of every deploy that is uploaded to Drive (see [Backups folder in Drive](backup-drive.md)).

---

## Take a backup

Navigate to: **Settings → Backups**

1. Click **New**.
2. Choose the **format**:
   - **Zip: database and files**: everything, to restore a complete copy of EMS. It is the heaviest.
   - **pg_dump: database only**: lighter and faster; it has no documents or photos.
3. Choose **where**: **Upload to Drive** (needs the Google Workspace integration and the backups folder), **Download here**, or both.
4. In the **Actions** menu, click **Start backup** and confirm.

The backup runs in the background and can take several minutes: you can leave the page and come back to the list. Its state goes from **In progress** to **Done**, or **Failed** with the reason written on the form. Do it outside class hours when you can: it loads the server.

---

## Download it

When the backup is **Done** and you chose to download it, open it and click **Actions → Download**.

- The link works **once** and for **24 hours**: after the first download, or after that time, the file is removed from the server.
- The file ends in `.gpg`: it is encrypted. Whoever holds the private key opens it with `gpg --decrypt <file>.gpg > <file>`.
- Only administrators can download it.

If it goes to Drive, the file is uploaded to the backups folder with the same name and kept for 30 days.

---

## Good to know

- The list keeps who took each backup and when; deleting an entry also deletes its file on the server.
- If no backup starts, the message tells what is missing: the encryption key, a destination, or the Drive setup.
- The old web page to manage databases is switched off for everyone: this screen replaces it.

---

[← Back to index](index.md)
