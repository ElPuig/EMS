[Català](../../ca/admin/backups.md) | [Castellano](../../es/admin/backups.md) | [English](backups.md)

---

# Database backups

Administrators take, list, download and delete backups of the whole database from EMS itself, without access to the server:

- the backup is **encrypted by default** with the centre's public key: only whoever holds the matching private key can open it, not even EMS or an administrator. Encryption can be turned off (see below), but then anyone who can read the backup folder, in Drive or on the server, or gets a downloaded copy, reads all the centre's personal data;
- it is kept in **one place**, the one chosen in Settings: **on this server** or **in Drive**;
- the backup EMS takes before every deploy appears in the same list.

**Required role:** Administrator

---

## Set it up

Navigate to: **Settings → EMS Management → Backups Settings**

1. **Encrypt the backups** (ticked by default, recommended). While it is ticked, **Backup encryption key** is required: Settings cannot be saved without the key, or without unticking the option. If you untick it, backups are stored as they are, without the `.gpg` ending.
2. **Backup encryption key**: paste the **public** key (the text between `-----BEGIN PGP PUBLIC KEY BLOCK-----` and `-----END PGP PUBLIC KEY BLOCK-----`) and save. A private key is refused: the server must never be able to read the backups it makes. No backup starts until this key is set.
3. **Where backups are kept**: **On this server** (the default) or **In Drive**.
4. **Backup rotation**: see below.

![Backup settings](../../assets/admin/admin-backups-settings.png)

### Keeping them in Drive

1. Choose **In Drive**: the **Backups folder in Drive** setting appears (it needs the Google Workspace integration enabled). Fill it in (a folder of a shared drive with restricted access, with the service account of the Google Workspace integration as **Content manager**; see [Backups folder in Drive](backup-drive.md)).
2. Save. EMS first **tests the folder**: it uploads a tiny file, finds it and sends it to the bin. If Drive does not accept it, the reason is shown and nothing changes. The test is also repeated every day while Drive is in use: if Drive stops accepting files (an expired credential, a folder moved) the administrators are told in their daily summary.

Changing the place **moves every existing backup** to the new one in the background: from the server to Drive they are uploaded and then removed from the disk; from Drive to the server they are downloaded (EMS first checks there is room) and then sent to Drive's bin. The place only changes when all of them moved; if one fails, the reason is shown in Settings and everything stays where it was. If you change the Drive folder, it is tested again when you save.

If Drive does not answer when a backup is taken, the backup **waits on the server** (the list shows *Waiting for Drive*) and is uploaded later, every hour. Nothing is lost. After several failed attempts, and if the waiting backups take too much space, the administrators are told in their daily summary.

---

## Take a backup

Navigate to: **Settings → Backups**

1. Click **New**.
2. Choose the **format**:
   - **Zip: database and files**: everything, to restore a complete copy of EMS. It is the heaviest.
   - **pg_dump: database only**: lighter and faster; it has no documents or photos.
3. Click **Start backup** (saving the form does the same): the backup starts at once, there is no draft.

The backup runs in the background and can take several minutes: you can leave the page and come back. Its state goes from **In progress** to **Done**, or **Failed** with the reason written on the form. Do it outside class hours when you can: it loads the server.

---

## The list

Opening **Settings → Backups** brings the list up to date with Drive (when that is where they are kept). Each line shows the date, the origin (**Settings**, **Deploy**, or **Found in Drive** for a file somebody put in the folder), the EMS version, who asked for it, the format, the size and where it is kept.

![List of backups](../../assets/admin/admin-backups-list.png)

- **Download**: open the backup and click **Actions → Download**. If the backup is encrypted, the file ends in `.gpg`: whoever holds the private key opens it with `gpg --decrypt <file>.gpg > <file>`. It can be downloaded as many times as needed while it exists.
- **Delete**: select it in the list and delete it. It is removed from the server, or sent to Drive's bin (recoverable for 30 days).

---

## Rotation

So the backups do not pile up, in **Backup rotation** choose:

- **Keep everything**: nothing is removed.
- **By age**: backups older than the days you set are removed.
- **By space used**: when the backups together take more than the megabytes you set, the oldest are removed.

Either way the **last N backups are never removed** (3 by default), so a limit set too low cannot leave the centre without a backup. The rotation runs once a day.

---

## Restoring a backup when EMS is not available

If the server is lost and the web interface is not available, a backup is restored from the command line with `scripts/restore_backup.sh` (in the EMS folder of any machine installed with `install.sh`). You need:

- the **backup file**: download it from the Drive folder in the browser (you do not need EMS for that), or copy it from `ems_backups` in Odoo's data folder if it is kept on the server;
- the **private key** of the backups, imported in the gpg keyring of the user who runs the script (`gpg --import private.asc`).

```
scripts/restore_backup.sh ems_v18.0.0.59.0_2026-12-22_09-00-00.zip.gpg --db ems_restored
```

By default the backup is restored into a **new** database called `ems_restored`, locked away from the Odoo service: you can look at it with `sudo -u postgres psql -d ems_restored` without any job or email running. To put it in production, stop the service and run the script with `--db ems --replace`, then run `./upgrade.sh` to bring the database up to date with the installed code, and start the service.

**Keep the `odoo.conf` of the server apart, somewhere safe** (at least its `secret` value): a backup does not contain it, and without it the integration passwords stored in the database cannot be decrypted.

---

## Good to know

- If a backup does not start, the message tells what is missing: the encryption key (or choosing not to encrypt), too little free disk space (twice the size of the database is asked) or a move of backups in progress.
- A backup in progress cannot be deleted.
- The old web page to manage databases is switched off for everyone: this screen replaces it.

---

[← Back to index](index.md)
