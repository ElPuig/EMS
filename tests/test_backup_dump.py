# -*- coding: utf-8 -*-
import io
import os
import shutil
import zipfile
from unittest.mock import patch

from odoo.addons.ems.models.shared.backup_dump import dump_database
from odoo.sql_db import close_db, db_connect
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import config

DATABASE = 'ems_dump_test'


@tagged('post_install', '-at_install')
class TestBackupDump(TransactionCase):
    """The dump behind every backup, run against a real throwaway database: the unit tests of
    ems.db_backup replace it, so this is the one that proves it works, with the database manager
    closed (list_db = False), which is what Odoo's own dump_db refuses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with db_connect('postgres').cursor() as cr:
            cr._cnx.autocommit = True
            cr.execute(f'DROP DATABASE IF EXISTS {DATABASE}')
            cr.execute(f'CREATE DATABASE {DATABASE}')
        cls.addClassCleanup(cls._drop)
        with db_connect(DATABASE).cursor() as cr:
            cr.execute("CREATE TABLE ir_module_module (name varchar, latest_version varchar, state varchar)")
            cr.execute("INSERT INTO ir_module_module VALUES ('ems', '18.0.1.0.0', 'installed')")
            cr.execute("CREATE TABLE student (name varchar)")
            cr.execute("INSERT INTO student VALUES ('Fictitious Student')")
        cls.filestore = config.filestore(DATABASE)
        os.makedirs(os.path.join(cls.filestore, 'ab'), exist_ok=True)
        with open(os.path.join(cls.filestore, 'ab', 'abcdef'), 'wb') as stored:
            stored.write(b'file body')

    @classmethod
    def _drop(cls):
        close_db(DATABASE)
        with db_connect('postgres').cursor() as cr:
            cr._cnx.autocommit = True
            cr.execute(f'DROP DATABASE IF EXISTS {DATABASE}')
        shutil.rmtree(cls.filestore, ignore_errors=True)

    def test_zip_has_the_database_the_manifest_and_the_files(self):
        stream = io.BytesIO()
        with patch.dict(config.options, {'list_db': False}):
            dump_database(DATABASE, stream, 'zip')
        with zipfile.ZipFile(stream) as archive:
            names = archive.namelist()
            self.assertEqual(names[0], 'dump.sql')
            self.assertIn('manifest.json', names)
            self.assertEqual(archive.read('filestore/ab/abcdef'), b'file body')
            self.assertIn(b'Fictitious Student', archive.read('dump.sql'))
            self.assertIn(b'"ems": "18.0.1.0.0"', archive.read('manifest.json'))

    def test_pg_dump_format(self):
        stream = io.BytesIO()
        with patch.dict(config.options, {'list_db': False}):
            dump_database(DATABASE, stream, 'dump')
        self.assertTrue(stream.getvalue().startswith(b'PGDMP'))
