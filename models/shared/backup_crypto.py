# -*- coding: utf-8 -*-
"""Public-key encryption of database backups with GnuPG.

The server only ever holds the *public* key (Settings > Backups): it can encrypt a backup but never
read one back. The private key stays with the few people who restore backups. Every call uses a
throwaway keyring, so nothing is left in the odoo user's own ~/.gnupg and a key pasted in Settings
never mixes with whatever else is on the machine."""

import re
import shutil
import subprocess
import tempfile

from odoo import _
from odoo.exceptions import UserError

GPG_TIMEOUT_SECONDS = 3600
FINGERPRINT = re.compile(r'^fpr:(?:[^:]*:){8}([0-9A-F]{40,})', re.MULTILINE)


def _gpg(home, *args, input_bytes=None):
    """Runs gpg in the throwaway keyring `home`; returns its stdout. Raises UserError when gpg is
    missing or fails, with gpg's own message (never the key's content)."""
    if not shutil.which('gpg'):
        raise UserError(_("GnuPG is not installed on the server, so backups cannot be encrypted."))
    result = subprocess.run(
        ['gpg', '--batch', '--no-tty', '--homedir', home, *args],
        input=input_bytes, capture_output=True, timeout=GPG_TIMEOUT_SECONDS, check=False)
    if result.returncode:
        raise UserError(_("GnuPG failed: %(error)s", error=result.stderr.decode(errors='replace').strip()))
    return result.stdout


def _import_key(home, armored_key):
    """Imports `armored_key` in `home` and returns its fingerprint. A private key is refused: the
    server must never be able to decrypt what it encrypts."""
    if 'PRIVATE KEY BLOCK' in (armored_key or ''):
        raise UserError(_("This is a private key. Paste the public key only: the server must not be able to read the backups."))
    _gpg(home, '--import', input_bytes=(armored_key or '').encode())
    listing = _gpg(home, '--list-keys', '--with-colons', '--fingerprint').decode()
    fingerprints = FINGERPRINT.findall(listing)
    if not fingerprints:
        raise UserError(_("No usable public key found in the text."))
    return fingerprints[0]


def check_public_key(armored_key):
    """Raises UserError unless `armored_key` is a public key gpg can encrypt to; returns its
    fingerprint."""
    with tempfile.TemporaryDirectory(prefix='ems_gpg_') as home:
        return _import_key(home, armored_key)


def encrypt_file(armored_key, source, destination):
    """Encrypts the file `source` to `destination` (OpenPGP, binary) for the owner of `armored_key`.
    Streamed by gpg from disk to disk: a backup holds the whole filestore and is never read into
    memory. No compression: a backup is a zip or a pg_dump custom archive, already compressed."""
    with tempfile.TemporaryDirectory(prefix='ems_gpg_') as home:
        fingerprint = _import_key(home, armored_key)
        _gpg(home, '--yes', '--trust-model', 'always', '--compress-algo', 'none',
             '--recipient', fingerprint, '--output', destination, '--encrypt', source)
