# -*- coding: utf-8 -*-
"""The database dump behind every backup (issue #1050).

Odoo's own `odoo.service.db.dump_db` cannot be used: it is part of the database manager and refuses
to run when `list_db` is False, which is exactly how EMS keeps the web manager closed. This is the
same dump (the zip is a restorable Odoo backup: `dump.sql`, `manifest.json` and `filestore/`; the
other format is `pg_dump --format=custom`) written without the manager's switch, and without the
copy of the whole filestore that Odoo makes into a temporary folder first: the files are added to
the zip straight from where they are.
"""
import json
import os
import shutil
import subprocess
import tempfile
import zipfile

from odoo import release
from odoo.sql_db import db_connect
from odoo.tools import config
from odoo.tools.misc import exec_pg_environ, find_pg_tool


def _manifest(cr):
    pg_version = "%d.%d" % divmod(cr._obj.connection.server_version / 100, 100)
    cr.execute("SELECT name, latest_version FROM ir_module_module WHERE state = 'installed'")
    return {
        'odoo_dump': '1',
        'db_name': cr.dbname,
        'version': release.version,
        'version_info': release.version_info,
        'major_version': release.major_version,
        'pg_version': pg_version,
        'modules': dict(cr.fetchall()),
    }


def dump_database(db_name, stream, backup_format='zip'):
    """Write a backup of `db_name` to the binary file object `stream`: 'zip' (database and
    filestore) or 'dump' (database only, pg_dump's custom format)."""
    command = [find_pg_tool('pg_dump'), '--no-owner', db_name]
    environment = exec_pg_environ()
    if backup_format != 'zip':
        process = subprocess.Popen(command[:-1] + ['--format=custom', db_name], env=environment,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        shutil.copyfileobj(process.stdout, stream)
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, command)
        return
    with tempfile.TemporaryDirectory() as folder:
        sql = os.path.join(folder, 'dump.sql')
        subprocess.run(command[:-1] + ['--file=' + sql, db_name], env=environment,
                       stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=True)
        with db_connect(db_name).cursor() as cr:
            manifest = json.dumps(_manifest(cr), indent=4)
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            archive.write(sql, 'dump.sql')
            archive.writestr('manifest.json', manifest)
            filestore = config.filestore(db_name)
            for root, _folders, names in os.walk(filestore):
                for name in names:
                    path = os.path.join(root, name)
                    archive.write(path, os.path.join('filestore', os.path.relpath(path, filestore)))
