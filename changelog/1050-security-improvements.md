# What's new

## Encrypted database backups from Settings:

- Administrators take, list, download and delete database backups from Settings, choosing the format (zip or pg_dump). Creating a backup starts it (there is no draft) and sizes are shown in MB.
- Backups are encrypted with a public key set in Settings, so the server cannot read them. The administrator can choose not to encrypt; while encryption is on, Settings cannot be saved without the key.
- Backups are kept in one place chosen in Settings: on the server or in Drive (changing it moves the existing ones). Choosing Drive tests the folder first (nothing changes if it fails), the test is repeated daily, and a backup Drive does not accept waits on the server and is uploaded later, so none is lost. Administrators are told in their daily summary when Drive keeps failing.
- Rotation by age or by space used, never removing the newest backups.
- The backup taken before every deploy is made by the same system and appears in the same list; the only unencrypted copy is a temporary one used for the rollback.
- A script restores a backup without the web interface.

## Service account key hidden in Settings:

- The Google service account key is no longer shown again in Settings: the screen says it is configured and for which account, and a new key is pasted only when it is replaced.

## Production to development import:

- A script restores a backup into a development machine, anonymises personal data and checks that no original sensitive value is left before swapping it in.

# Changes

## Deploy backup:

- The deploy now updates the code first and then takes its backup through the same system as the Settings screen, so it is encrypted, kept as the rotation says and listed with the others; the unencrypted copy needed for a rollback is temporary and is removed when the deploy ends.

## Security hardening:

- The standard database manager of the web client is switched off by the install and update scripts, and a warning is logged when it is on.

# Internal changes

## Tests and tooling:

- New tests for the backup model, its download, the hidden database manager, the anonymisation and the configuration helper (also run by CI), plus a tour of the backups screen.

## System requirement:

- GnuPG (`gnupg` in `apt-requirements.txt`, installed by `install.sh`/`upgrade.sh`) is now required to encrypt backups.

# Related with

- Closes #1050
