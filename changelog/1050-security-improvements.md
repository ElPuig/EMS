# What's new

## Encrypted database backups from Settings:

- Administrators can take a database backup from Settings, choosing the format (zip or pg_dump) and whether it goes to Drive, to a one-time download, or both. Every backup is encrypted with a public key set in Settings, so the server cannot read it.
- The backups uploaded to Drive after a deploy are encrypted with the same key when it is set.

## Production to development import:

- A script restores a backup into a development machine, anonymises personal data and checks that no original sensitive value is left before swapping it in.

# Changes

## Security hardening:

- The standard database manager of the web client is switched off by the install and update scripts, and a warning is logged when it is on.

# Internal changes

## Tests and tooling:

- New tests for the backup model, its download, the hidden database manager, the anonymisation and the configuration helper (also run by CI), plus a tour of the backups screen.

## System requirement:

- GnuPG (`gnupg` in `apt-requirements.txt`, installed by `install.sh`/`upgrade.sh`) is now required to encrypt backups.

# Related with

- Closes #1050
