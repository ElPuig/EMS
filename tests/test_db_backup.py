# -*- coding: utf-8 -*-
import io
import os
import shutil
import subprocess
import tempfile
from unittest.mock import patch

from odoo.addons.ems.models.settings import db_backup as db_backup_module
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import config

from .common import create_role_user

PLAIN = b'-- fictitious database dump\nINSERT INTO student VALUES (1);\n'


def _fake_dump(db_name, stream, backup_format='zip'):
    stream.write(PLAIN)


class BackupFixtureMixin:
    """A throwaway OpenPGP key pair (generated once per class) and a throwaway backups folder.
    Only the public half is ever given to EMS; the private keyring stays in the test."""

    @classmethod
    def _setup_backup_fixture(cls):
        cls.workdir = tempfile.mkdtemp(prefix='ems_backup_test_')
        cls.addClassCleanup(shutil.rmtree, cls.workdir, ignore_errors=True)
        cls.gnupg_home = os.path.join(cls.workdir, 'gnupg')
        os.makedirs(cls.gnupg_home, mode=0o700)
        gpg = ['gpg', '--batch', '--no-tty', '--homedir', cls.gnupg_home]
        subprocess.run(gpg + ['--passphrase', '', '--quick-generate-key', 'Test Backups <backups@example.com>',
                              'default', 'default', 'never'], check=True, capture_output=True)
        cls.public_key = subprocess.run(gpg + ['--armor', '--export'], check=True, capture_output=True).stdout.decode()
        cls.private_key = subprocess.run(gpg + ['--armor', '--export-secret-keys'], check=True,
                                         capture_output=True).stdout.decode()
        cls.backups_dir = os.path.join(cls.workdir, 'backups')
        os.makedirs(cls.backups_dir, mode=0o700)

    def setUp(self):
        super().setUp()
        folder = patch.object(db_backup_module, 'backup_directory', return_value=self.backups_dir)
        folder.start()
        self.addCleanup(folder.stop)

    def decrypt(self, path):
        gpg = ['gpg', '--batch', '--no-tty', '--homedir', self.gnupg_home, '--decrypt', path]
        return subprocess.run(gpg, check=True, capture_output=True).stdout


@tagged('post_install', '-at_install')
class TestDbBackup(BackupFixtureMixin, TransactionCase):
    """ems.db_backup: encrypted backups launched from Settings by an administrator."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_backup_fixture()
        cls.admin = create_role_user(cls, 'teacher', 'backup_admin',
                                     groups_id=[(4, cls.env.ref('base.group_system').id)])
        cls.teacher = create_role_user(cls, 'teacher', 'backup_teacher')
        cls.env.company.backup_gpg_public_key = cls.public_key

    def setUp(self):
        super().setUp()
        dump = patch.object(db_backup_module.db_service, 'dump_db', side_effect=_fake_dump)
        dump.start()
        self.addCleanup(dump.stop)

    def _backup(self, **values):
        return self.env['ems.db_backup'].with_user(self.admin).create(dict({'to_download': True}, **values))

    def test_backup_is_encrypted_and_only_the_private_key_reads_it(self):
        backup = self._backup()
        backup.action_start()
        backup._run()
        self.assertEqual(backup.state, 'done', backup.error)
        path = backup._file_path()
        self.assertTrue(path.endswith('.zip.gpg'))
        with open(path, 'rb') as encrypted:
            self.assertNotIn(b'INSERT INTO student', encrypted.read())
        self.assertEqual(self.decrypt(path), PLAIN)
        self.assertEqual(os.listdir(os.path.dirname(path)), [os.path.basename(path)], "no plain copy is left behind")
        self.assertTrue(backup.file_available)

    def test_pg_dump_format_is_asked_to_the_dump(self):
        backup = self._backup(backup_format='dump')
        backup.action_start()
        with patch.object(db_backup_module.db_service, 'dump_db', side_effect=_fake_dump) as dump:
            backup._run()
        self.assertEqual(dump.call_args.args[2], 'dump')
        self.assertTrue(backup.file_name.endswith('.dump.gpg'))

    def test_a_private_key_is_refused(self):
        with self.assertRaises(UserError):
            self.env.company.backup_gpg_public_key = self.private_key

    def test_it_never_starts_without_key_or_destination(self):
        self.env.company.backup_gpg_public_key = False
        with self.assertRaises(UserError):
            self._backup().action_start()
        self.env.company.backup_gpg_public_key = self.public_key
        with self.assertRaises(UserError):
            self._backup(to_download=False, to_drive=False).action_start()
        with self.assertRaises(UserError):
            self._backup(to_drive=True).action_start()

    def test_drive_only_keeps_nothing_on_the_server(self):
        self.env.company.write({'google_ws_enabled': True, 'backup_drive_folder_url': 'https://drive.google.com/drive/folders/18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z'})
        backup = self._backup(to_drive=True, to_download=False)
        backup.action_start()
        with patch.object(type(self.env['google.workspace.mixin']), '_gw_upload_backup', return_value='DRIVE1') as upload:
            backup._run()
        self.assertEqual(backup.state, 'done', backup.error)
        self.assertEqual(backup.drive_file_id, 'DRIVE1')
        self.assertTrue(upload.call_args.kwargs['encrypted'])
        self.assertFalse(os.path.exists(os.path.join(db_backup_module.backup_directory(), backup.file_name)))
        self.assertFalse(backup.file_available)

    def test_a_failure_is_shown_and_leaves_no_file(self):
        backup = self._backup()
        backup.action_start()
        with patch.object(db_backup_module.db_service, 'dump_db', side_effect=RuntimeError("disk full")):
            backup._run()
        self.assertEqual(backup.state, 'failed')
        self.assertIn('disk full', backup.error)
        self.assertEqual(os.listdir(db_backup_module.backup_directory()), [])

    def test_upload_without_key_is_not_blocked_but_with_key_it_is_encrypted(self):
        """The deploy's own backup (deploy.sh): encrypted before leaving when a key is set."""
        source = os.path.join(self.workdir, 'ems_v1_x.zip')
        with open(source, 'wb') as backup_file:
            backup_file.write(PLAIN)
        self.env.company.write({'google_ws_enabled': True, 'google_ws_dry_run': False,
                                'backup_drive_folder_url': 'https://drive.google.com/drive/folders/18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z'})
        uploaded = {}

        class Request:
            def next_chunk(self_inner):
                return None, {'id': 'NEW'}

        class Files:
            def create(self_inner, body, media_body, **_kwargs):
                uploaded['name'] = body['name']
                with open(media_body._filename, 'rb') as sent:
                    uploaded['content'] = sent.read()
                return Request()

        class Service:
            def files(self_inner):
                return Files()

        mixin = self.env['google.workspace.mixin']
        with patch.object(type(mixin), '_gw_get_drive_service', return_value=Service()), \
                patch.object(type(mixin), '_gw_trash_old_backups'):
            self.assertEqual(mixin._gw_upload_backup(source), 'NEW')
        self.assertEqual(uploaded['name'], 'ems_v1_x.zip.gpg')
        self.assertNotIn(b'INSERT INTO', uploaded['content'])
        self.assertFalse(os.path.exists(source + '.gpg'), "the encrypted temporary copy is removed")

    def test_only_administrators_can_use_it(self):
        backups = self.env['ems.db_backup']
        with self.assertRaises(AccessError):
            backups.with_user(self.teacher).create({'to_download': True})
        backup = self._backup()
        with self.assertRaises(AccessError):
            backup.with_user(self.teacher).action_start()
        with self.assertRaises(AccessError):
            backup.with_user(self.teacher).action_download()

    def test_what_the_screen_does_not_offer_is_refused_by_rpc_too(self):
        backup = self._backup()
        with self.assertRaises(UserError):
            backup.write({'state': 'done'})
        with self.assertRaises(UserError):
            backups = self.env['ems.db_backup'].with_user(self.admin)
            backups.create({'state': 'done', 'file_name': '../../etc/passwd'})
        backup.action_start()
        with self.assertRaises(UserError):
            backup.write({'to_download': False})

    def test_stored_name_cannot_point_outside_the_backups_folder(self):
        backup = self._backup()
        backup.sudo().file_name = '../../../etc/passwd'
        self.assertEqual(os.path.dirname(backup._file_path()), db_backup_module.backup_directory())

    def test_cron_removes_expired_downloads(self):
        backup = self._backup()
        backup.action_start()
        backup._run()
        path = backup._file_path()
        self.assertTrue(os.path.exists(path))
        backup.sudo().download_expires = '2000-01-01 00:00:00'
        self.env['ems.db_backup']._cron_purge_expired()
        self.assertFalse(os.path.exists(path))
        self.assertFalse(backup.file_available)


@tagged('post_install', '-at_install')
class TestDbBackupDownload(BackupFixtureMixin, HttpCase):
    """The download link: administrators only, one time."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_backup_fixture()
        cls.admin = create_role_user(cls, 'teacher', 'backup_http_admin',
                                     groups_id=[(4, cls.env.ref('base.group_system').id)])
        cls.teacher = create_role_user(cls, 'teacher', 'backup_http_teacher')
        cls.env.company.backup_gpg_public_key = cls.public_key

    def _ready_backup(self):
        with patch.object(db_backup_module.db_service, 'dump_db', side_effect=_fake_dump):
            backup = self.env['ems.db_backup'].with_user(self.admin).create({'to_download': True})
            backup.action_start()
            backup._run()
        return backup

    def test_download_is_for_administrators_and_only_once(self):
        backup = self._ready_backup()
        url = f'/ems/db_backup/{backup.id}/download'
        path = backup._file_path()
        self.authenticate('backup_http_teacher', 'backup_http_teacher')
        self.assertNotEqual(self.url_open(url).status_code, 200)
        self.assertTrue(os.path.exists(path), "a refused download never touches the file")
        self.authenticate('backup_http_admin', 'backup_http_admin')
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response.headers['Content-Disposition'])
        self.assertNotIn(b'INSERT INTO', response.content)
        plain = self.decrypt_bytes(response.content)
        self.assertEqual(plain, PLAIN)
        self.assertEqual(self.url_open(url).status_code, 404)
        self.assertFalse(os.path.exists(path), "the file is removed after its only download")

    def decrypt_bytes(self, content):
        gpg = ['gpg', '--batch', '--no-tty', '--homedir', self.gnupg_home, '--decrypt']
        return subprocess.run(gpg, input=content, check=True, capture_output=True).stdout


@tagged('post_install', '-at_install')
class TestDatabaseManagerHidden(HttpCase):
    """odoo.conf's list_db = False (scripts/odoo_conf.sh) closes the web database manager, whatever
    the master password: backups are taken from Settings > Backups instead."""

    MASTER = 'a-test-master-password'

    def _web_backup(self, list_db):
        config_patch = patch.dict(config.options, {'list_db': list_db})
        verify = patch.object(config, 'verify_admin_password', side_effect=lambda password: password == self.MASTER)
        dump = patch('odoo.service.db.dump_db', side_effect=lambda name, stream, fmt: io.BytesIO(PLAIN))
        with config_patch, verify, dump:
            return self.url_open('/web/database/backup', data={'master_pwd': self.MASTER, 'name': self.env.cr.dbname})

    def test_the_web_backup_works_only_while_list_db_is_on(self):
        opened = self._web_backup(True)
        self.assertEqual(opened.content, PLAIN, "control: with list_db on, the master password is enough")
        closed = self._web_backup(False)
        self.assertNotEqual(closed.content, PLAIN)
        self.assertNotIn('attachment', closed.headers.get('Content-Disposition', ''))

    def test_the_other_database_routes_refuse_too(self):
        """Names that do not exist: should a route get through, there is nothing to drop or copy."""
        with patch.dict(config.options, {'list_db': False}), \
                patch.object(config, 'verify_admin_password', side_effect=lambda password: password == self.MASTER):
            for route, data in (('/web/database/drop', {'master_pwd': self.MASTER, 'name': 'ems_missing_x'}),
                                ('/web/database/duplicate', {'master_pwd': self.MASTER, 'name': 'ems_missing_x',
                                                             'new_name': 'ems_missing_y'})):
                with self.assertLogs('odoo.service.db', 'ERROR') as logs:
                    self.url_open(route, data=data)
                self.assertIn('Database management functions blocked', logs.output[0], route)
