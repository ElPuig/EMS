# -*- coding: utf-8 -*-
import io
import os
import shutil
import subprocess
import json
import tempfile
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo.tools.misc import file_path
from odoo.addons.ems.models.settings import db_backup as db_backup_module
from odoo.addons.ems.models.shared import google_workspace_mixin as mixin_module
from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import config

from .common import create_role_user

PLAIN = b'-- fictitious database dump\nINSERT INTO student VALUES (1);\n'


def _fake_dump(db_name, stream, backup_format='zip'):
    stream.write(PLAIN)


class FakeDrive:
    """The backups folder of a shared drive, in memory, behind the Drive methods of the mixin."""

    def __init__(self):
        self.files = {}
        self.down = False
        self.counter = 0

    def _check(self):
        if self.down:
            raise UserError("Drive is down")

    def upload(self, path, name=None):
        self._check()
        self.counter += 1
        with open(path, 'rb') as stream:
            content = stream.read()
        self.files['F%s' % self.counter] = {
            'id': 'F%s' % self.counter, 'name': name or os.path.basename(path), 'size': len(content),
            'created': fields.Datetime.now(), 'content': content}
        return 'F%s' % self.counter

    def list(self):
        self._check()
        return sorted((dict(item) for item in self.files.values()), key=lambda item: item['created'], reverse=True)

    def stream(self, file_id):
        self._check()
        yield self.files[file_id]['content']

    def download(self, file_id, path):
        self._check()
        with open(path, 'wb') as stream:
            stream.write(self.files[file_id]['content'])

    def trash(self, file_id):
        self._check()
        self.files.pop(file_id, None)

    def test(self):
        self._check()
        return True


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
        shutil.rmtree(self.backups_dir)
        os.makedirs(self.backups_dir, mode=0o700)
        folder = patch.object(db_backup_module, 'backup_directory', return_value=self.backups_dir)
        folder.start()
        self.addCleanup(folder.stop)

    def decrypt(self, path):
        gpg = ['gpg', '--batch', '--no-tty', '--homedir', self.gnupg_home, '--decrypt', path]
        return subprocess.run(gpg, check=True, capture_output=True).stdout


@tagged('post_install', '-at_install')
class TestDbBackup(BackupFixtureMixin, TransactionCase):
    """ems.db_backup: encrypted backups, kept on this server or in Drive as the company says."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_backup_fixture()
        cls.admin = create_role_user(cls, 'teacher', 'backup_admin',
                                     groups_id=[(4, cls.env.ref('base.group_system').id)])
        cls.teacher = create_role_user(cls, 'teacher', 'backup_teacher')
        cls.env.company.write({"backup_encrypt": True, "backup_mode": 'local', "backup_mode_target": False,
                               "backup_gpg_public_key": cls.public_key})
        cls.env['ems.db_backup'].sudo().search([])._forget()  # this box's own backups are not the fixture

    def setUp(self):
        super().setUp()
        dump = patch.object(db_backup_module, 'dump_database', side_effect=_fake_dump)
        dump.start()
        self.addCleanup(dump.stop)
        self.drive = FakeDrive()
        mixin = type(self.env['google.workspace.mixin'])
        for name, method in (('upload', '_gw_backup_upload'), ('list', '_gw_backup_list'),
                             ('stream', '_gw_backup_stream'), ('download', '_gw_backup_download'),
                             ('trash', '_gw_backup_trash'), ('test', '_gw_backup_test')):
            patcher = patch.object(mixin, method, lambda _self, *args, _call=getattr(self.drive, name), **kwargs: _call(*args, **kwargs))
            patcher.start()
            self.addCleanup(patcher.stop)

    def _use_drive(self):
        self.env.company.write({'backup_mode': 'drive'})

    def _backup(self, **values):
        return self.env['ems.db_backup'].with_user(self.admin).create(values)

    def _taken(self, **values):
        backup = self._backup(**values)
        backup._run()
        return backup

    def _done(self, days_ago, size, storage='local', **values):
        return self.env['ems.db_backup'].sudo().create(dict({
            'state': 'done', 'storage': storage, 'file_size': size, 'file_name': f'ems_v1_{days_ago}_{size}.zip.gpg',
            'backup_date': fields.Datetime.now() - timedelta(days=days_ago)}, **values))

    # ---- taking a backup ------------------------------------------------------------------------

    def test_backup_is_encrypted_and_only_the_private_key_reads_it(self):
        backup = self._taken()
        self.assertEqual(backup.state, 'done', backup.error)
        self.assertEqual(backup.storage, 'local')
        path = backup._file_path()
        with open(path, 'rb') as stream:
            self.assertNotIn(b'INSERT INTO', stream.read())
        with self.assertRaises(subprocess.CalledProcessError):  # a keyring without the private key
            subprocess.run(['gpg', '--batch', '--no-tty', '--homedir', tempfile.mkdtemp(), '--decrypt', path],
                           check=True, capture_output=True)
        self.assertEqual(self.decrypt(path), PLAIN)
        self.assertFalse(os.path.exists(path[:-len('.gpg')]), "the unencrypted temporary file is removed")

    def test_pg_dump_format_is_asked_to_the_dump(self):
        backup = self._backup(backup_format='dump')
        with patch.object(db_backup_module, 'dump_database', side_effect=_fake_dump) as dump:
            backup._run()
        self.assertEqual(dump.call_args.args[2], 'dump')
        self.assertTrue(backup.file_name.endswith('.dump.gpg'))

    def test_a_private_key_is_refused(self):
        with self.assertRaises(Exception):
            self.env.company.backup_gpg_public_key = self.private_key

    def test_the_size_is_shown_in_megabytes(self):
        self.assertEqual(self._done(0, 3 * 1024 * 1024).file_size_mb, 3.0)

    def test_it_does_not_start_when_the_disk_cannot_hold_it(self):
        with patch.object(db_backup_module.shutil, 'disk_usage', return_value=SimpleNamespace(free=1024)):
            with self.assertRaises(UserError):
                self._backup()

    def test_creating_a_backup_queues_it_at_once(self):
        backup = self._backup()
        self.assertEqual(backup.state, 'pending')
        jobs = self.env['queue.job'].sudo().search([('model_name', '=', 'ems.db_backup'), ('method_name', '=', '_run')])
        self.assertTrue(any(backup.id in job.records.ids for job in jobs))

    def test_it_never_starts_without_a_key(self):
        self.env.company.backup_gpg_public_key = False
        with self.assertRaises(UserError):
            self._backup()

    def test_without_encryption_the_dump_is_kept_as_it_is(self):
        self.env.company.write({'backup_encrypt': False, 'backup_gpg_public_key': False})
        backup = self._taken()
        self.assertEqual((backup.state, backup.storage), ('done', 'local'), backup.error)
        self.assertFalse(backup.file_name.endswith('.gpg'))
        with open(backup._file_path(), 'rb') as stream:
            self.assertEqual(stream.read(), PLAIN)
        self.assertEqual(os.listdir(self.backups_dir), [backup.file_name])

    def test_encrypting_without_a_key_does_not_start_but_not_encrypting_does(self):
        self.env.company.write({'backup_encrypt': True, 'backup_gpg_public_key': False})
        with self.assertRaises(UserError):
            self._backup()
        self.env.company.backup_encrypt = False
        self.assertEqual(self._taken().state, 'done')

    def test_settings_cannot_be_saved_to_encrypt_without_a_key(self):
        Settings = self.env['res.config.settings'].with_user(self.admin)
        self.env.company.backup_gpg_public_key = False
        with self.assertRaises(UserError):
            Settings.create({'backup_encrypt': True}).execute()
        Settings.create({'backup_encrypt': False}).execute()
        self.assertFalse(self.env.company.backup_encrypt)
        Settings.create({'backup_encrypt': True, 'backup_gpg_public_key': self.public_key}).execute()
        self.assertTrue(self.env.company.backup_encrypt)

    def test_drive_mode_uploads_and_frees_the_disk(self):
        self._use_drive()
        backup = self._taken()
        self.assertEqual((backup.state, backup.storage), ('done', 'drive'), backup.error)
        self.assertIn(backup.drive_file_id, self.drive.files)
        self.assertNotIn(b'INSERT INTO', self.drive.files[backup.drive_file_id]['content'])
        self.assertEqual(os.listdir(self.backups_dir), [], "nothing stays on the server once it is in Drive")

    def test_drive_down_keeps_the_backup_and_the_hourly_job_uploads_it(self):
        self._use_drive()
        self.drive.down = True
        backup = self._taken()
        self.assertEqual((backup.state, backup.storage), ('done', 'outbox'))
        self.assertTrue(os.path.exists(backup._file_path()))
        self.env['ems.db_backup']._cron_retry_outbox()
        self.assertEqual((backup.storage, backup.upload_attempts), ('outbox', 2))
        self.drive.down = False
        self.env['ems.db_backup']._cron_retry_outbox()
        self.assertEqual(backup.storage, 'drive')
        self.assertFalse(os.path.exists(backup._file_path()))

    def test_administrators_are_told_when_drive_keeps_refusing(self):
        self._use_drive()
        self.drive.down = True
        backup = self._taken()
        notices = self.env['ems.info_notice'].sudo()
        before = notices.search_count([])
        for _attempt in range(db_backup_module.ALERT_AFTER_ATTEMPTS - 1):
            self.env['ems.db_backup']._cron_retry_outbox()
        self.assertEqual(backup.upload_attempts, db_backup_module.ALERT_AFTER_ATTEMPTS)
        self.assertGreater(notices.search_count([]), before)

    def test_a_failure_is_shown_and_leaves_no_file(self):
        backup = self._backup()
        with patch.object(db_backup_module, 'dump_database', side_effect=RuntimeError("disk full")):
            backup._run()
        self.assertEqual(backup.state, 'failed')
        self.assertIn('disk full', backup.error)
        self.assertEqual(os.listdir(self.backups_dir), [])

    # ---- who can do what ---------------------------------------------------------------------------

    def test_only_administrators_can_use_it(self):
        with self.assertRaises(AccessError):
            self.env['ems.db_backup'].with_user(self.teacher).create({})
        backup = self._backup()
        for method in ('action_download', 'unlink'):
            with self.assertRaises(AccessError):
                getattr(backup.with_user(self.teacher), method)()
        with self.assertRaises(AccessError):
            self.env['ems.db_backup'].with_user(self.teacher).action_open()
        with self.assertRaises(AccessError):
            self.env['ems.db_backup'].with_user(self.teacher)._check_can_start()
        with self.assertRaises(AccessError):
            self.env['ems.db_backup'].with_user(self.teacher)._request_mode('drive')

    def test_what_the_screen_does_not_offer_is_refused_by_rpc_too(self):
        backup = self._backup()
        with self.assertRaises(UserError):
            backup.write({'state': 'done'})
        with self.assertRaises(UserError):
            self._backup(state='done', file_name='../../etc/passwd')
        with self.assertRaises(UserError):
            backup.write({'backup_format': 'dump'})
        with self.assertRaises(UserError):
            backup.unlink()  # still in progress

    def test_stored_name_cannot_point_outside_the_backups_folder(self):
        backup = self._backup()
        backup.sudo().file_name = '../../../etc/passwd'
        self.assertEqual(os.path.dirname(backup._file_path()), db_backup_module.backup_directory())

    # ---- deleting, listing --------------------------------------------------------------------------

    def test_deleting_removes_the_file_where_it_is_kept(self):
        local = self._taken()
        path = local._file_path()
        local.unlink()
        self.assertFalse(os.path.exists(path))
        self._use_drive()
        in_drive = self._taken()
        file_id = in_drive.drive_file_id
        in_drive.unlink()
        self.assertNotIn(file_id, self.drive.files)

    def test_the_list_follows_drive(self):
        self._use_drive()
        mine = self._taken()
        gone = self._done(5, 10, 'drive', drive_file_id='GONE')
        self.drive.files['X1'] = {'id': 'X1', 'name': 'ems_v18.0.0.9.0_2026-12-01_10-00-00.zip.gpg', 'size': 99,
                                  'created': fields.Datetime.now() - timedelta(days=2), 'content': b''}
        self.env['ems.db_backup']._sync_drive()
        self.assertFalse(gone.exists())
        self.assertTrue(mine.exists())
        found = self.env['ems.db_backup'].search([('drive_file_id', '=', 'X1')])
        self.assertEqual((found.origin, found.storage, found.version, found.file_size), ('drive', 'drive', '18.0.0.9.0', 99))
        self.env['ems.db_backup']._sync_drive()
        self.assertEqual(self.env['ems.db_backup'].search_count([('drive_file_id', '=', 'X1')]), 1)

    # ---- rotation ------------------------------------------------------------------------------------

    def test_rotation_by_age_never_touches_the_newest(self):
        company = self.env.company
        company.write({'backup_rotation': 'age', 'backup_retention_days': 10, 'backup_keep_last': 2})
        newest = self._done(1, 5) | self._done(2, 5)
        old = self._done(20, 5) | self._done(30, 5)
        self.env['ems.db_backup']._cron_rotate()
        self.assertTrue(newest.exists())
        self.assertFalse(old.exists())
        company.backup_retention_days = 1
        self.env['ems.db_backup']._cron_rotate()
        self.assertTrue(newest.exists(), "the last ones stay even when all are past the limit")

    def test_rotation_by_space_keeps_the_newest_within_the_limit(self):
        mb = 1024 * 1024
        self.env.company.write({'backup_rotation': 'space', 'backup_max_size_mb': 25, 'backup_keep_last': 1})
        backups = [self._done(day, 10 * mb) for day in (1, 2, 3, 4)]
        self.env['ems.db_backup']._cron_rotate()
        self.assertEqual([backup.exists().id for backup in backups[:2]], [backups[0].id, backups[1].id])
        self.assertFalse(backups[2].exists() or backups[3].exists())

    def test_no_rotation_keeps_everything(self):
        self.env.company.write({'backup_rotation': 'none', 'backup_retention_days': 1})
        old = self._done(400, 5)
        self.env['ems.db_backup']._cron_rotate()
        self.assertTrue(old.exists())

    # ---- Drive test and the mode --------------------------------------------------------------------

    def test_the_drive_test_keeps_the_last_error(self):
        company = self.env.company
        ok, _error = self.env['ems.db_backup']._test_drive()
        self.assertTrue(ok)
        self.assertFalse(company.backup_drive_error)
        self.drive.down = True
        ok, _error = self.env['ems.db_backup']._test_drive()
        self.assertFalse(ok)
        self.assertIn('Drive is down', company.backup_drive_error)

    def test_choosing_drive_tests_it_first(self):
        self.drive.down = True
        with self.assertRaises(UserError):
            self.env['ems.db_backup'].with_user(self.admin)._request_mode('drive')
        self.assertFalse(self.env.company.backup_mode_target)

    def test_moving_to_drive_uploads_everything_then_changes_the_mode(self):
        local = self._taken()
        self.env['ems.db_backup'].with_user(self.admin)._switch_mode('drive')
        self.assertEqual(self.env.company.backup_mode, 'drive')
        self.assertEqual(local.storage, 'drive')
        self.assertEqual(os.listdir(self.backups_dir), [])

    def test_a_failed_move_leaves_the_mode_and_the_backups_as_they_were(self):
        local = self._taken()
        self.drive.down = True
        self.env['ems.db_backup'].with_user(self.admin)._switch_mode('drive')
        self.assertEqual(self.env.company.backup_mode, 'local')
        self.assertEqual(local.storage, 'local')
        self.assertTrue(os.path.exists(local._file_path()))
        self.assertTrue(self.env.company.backup_mode_error)

    def test_moving_to_the_server_downloads_and_empties_drive(self):
        self._use_drive()
        in_drive = self._taken()
        content = self.drive.files[in_drive.drive_file_id]['content']
        self.env['ems.db_backup'].with_user(self.admin)._switch_mode('local')
        self.assertEqual(self.env.company.backup_mode, 'local')
        self.assertEqual(in_drive.storage, 'local')
        self.assertFalse(self.drive.files)
        with open(in_drive._file_path(), 'rb') as stream:
            self.assertEqual(stream.read(), content)

    def test_moving_to_the_server_needs_the_room(self):
        self._use_drive()
        self._done(1, 10 ** 9, 'drive', drive_file_id='HUGE')
        self.drive.files['HUGE'] = {'id': 'HUGE', 'name': 'ems_v1_2026-01-01_00-00-00.zip.gpg', 'size': 10 ** 9,
                                    'created': fields.Datetime.now(), 'content': b''}
        with patch.object(db_backup_module.shutil, 'disk_usage', return_value=MagicMock(free=10 ** 6)), \
                self.assertRaises(UserError):
            self.env['ems.db_backup'].with_user(self.admin)._request_mode('local')

    def test_the_place_cannot_be_written_without_moving_the_backups(self):
        """Read-only on screen, so refused by RPC too, the administrator included."""
        company = self.env.company.with_user(self.admin)
        for values in ({'backup_mode': 'drive'}, {'backup_mode_target': 'drive'}, {'backup_drive_error': False}):
            with self.assertRaises(UserError):
                company.write(values)
        self.assertEqual(self.env.company.backup_mode, 'local')

    def test_the_settings_screen_changes_the_place_through_the_move(self):
        Settings = self.env['res.config.settings'].with_user(self.admin)
        self.drive.down = True
        with self.assertRaises(UserError):  # Drive does not accept the test: nothing changes
            Settings.create({'backup_mode': 'drive'}).execute()
        self.assertFalse(self.env.company.backup_mode_target)
        self.drive.down = False
        Settings.create({'backup_mode': 'drive'}).execute()
        self.assertEqual(self.env.company.backup_mode, 'local', "it changes when the move ends, not before")
        self.assertEqual(self.env.company.backup_mode_target, 'drive')
        with self.assertRaises(UserError):
            self._backup()  # nothing starts while backups are being moved

    # ---- deploy.sh -----------------------------------------------------------------------------------

    def test_deploy_backup_leaves_the_plain_copy_and_registers_afterwards(self):
        plain = os.path.join(self.workdir, 'pre_deploy.zip')
        info = os.path.join(self.workdir, 'info.json')
        self.env['ems.db_backup']._deploy_backup(plain, info)
        with open(plain, 'rb') as stream:
            self.assertEqual(stream.read(), PLAIN, "the rollback copy")
        with open(info, encoding='utf-8') as stream:
            data = json.load(stream)
        self.assertEqual(data['storage'], 'local')
        self.assertEqual(self.decrypt(os.path.join(self.backups_dir, data['file_name'])), PLAIN)
        record = self.env['ems.db_backup']._deploy_register(info)
        self.assertEqual((record.origin, record.state, record.storage), ('deploy', 'done', 'local'))
        self.assertFalse(record.user_id)

    def test_deploy_backup_without_encryption_archives_the_plain_copy(self):
        self.env.company.write({'backup_encrypt': False, 'backup_gpg_public_key': False})
        plain = os.path.join(self.workdir, 'pre_deploy3.zip')
        info = os.path.join(self.workdir, 'info3.json')
        self.env['ems.db_backup']._deploy_backup(plain, info)
        with open(info, encoding='utf-8') as stream:
            data = json.load(stream)
        self.assertFalse(data['file_name'].endswith('.gpg'))
        with open(os.path.join(self.backups_dir, data['file_name']), 'rb') as stream:
            self.assertEqual(stream.read(), PLAIN)

    def test_deploy_backup_without_key_still_gives_the_rollback_copy(self):
        self.env.company.backup_gpg_public_key = False
        plain = os.path.join(self.workdir, 'pre_deploy2.zip')
        info = os.path.join(self.workdir, 'info2.json')
        self.env['ems.db_backup']._deploy_backup(plain, info)
        self.assertTrue(os.path.exists(plain))
        self.assertEqual(os.listdir(self.backups_dir), [])
        record = self.env['ems.db_backup']._deploy_register(info)
        self.assertEqual(record.state, 'failed')
        self.assertIn('encryption key', record.error)

    def test_deploy_backup_works_before_the_database_is_upgraded(self):
        """Issue #1111: a deploy.sh that runs the new code on the old database, where the columns the
        release adds don't exist yet."""
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE res_company RENAME COLUMN course_start_day TO not_upgraded_yet")
        self.env.cr.execute("ALTER TABLE res_users RENAME COLUMN notification_type TO not_upgraded_either")
        self.env.invalidate_all()
        plain = os.path.join(self.workdir, 'pre_deploy4.zip')
        self.env['ems.db_backup']._deploy_backup(plain, os.path.join(self.workdir, 'info4.json'))
        self.assertTrue(os.path.exists(plain))

    def test_deploy_takes_the_backup_with_the_code_still_running(self):
        """Issue #1111: before update.sh replaces it, so code and database match."""
        with open(file_path('ems/deploy.sh'), encoding='utf-8') as stream:
            lines = [line.strip() for line in stream]
        self.assertLess(lines.index('backup_database'), lines.index('./update.sh'))


@tagged('post_install', '-at_install')
class TestDbBackupDownload(BackupFixtureMixin, HttpCase):
    """The download link: administrators only, from this server or from Drive."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_backup_fixture()
        cls.admin = create_role_user(cls, 'teacher', 'backup_http_admin',
                                     groups_id=[(4, cls.env.ref('base.group_system').id)])
        cls.teacher = create_role_user(cls, 'teacher', 'backup_http_teacher')
        cls.env.company.write({"backup_encrypt": True, "backup_gpg_public_key": cls.public_key})

    def _ready_backup(self):
        with patch.object(db_backup_module, 'dump_database', side_effect=_fake_dump):
            backup = self.env['ems.db_backup'].with_user(self.admin).create({})
            backup._run()
        return backup

    def test_download_is_for_administrators_and_can_be_repeated(self):
        backup = self._ready_backup()
        url = f'/ems/db_backup/{backup.id}/download'
        path = backup._file_path()
        self.authenticate('backup_http_teacher', 'backup_http_teacher')
        self.assertNotEqual(self.url_open(url).status_code, 200)
        self.authenticate('backup_http_admin', 'backup_http_admin')
        for _attempt in range(2):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('attachment', response.headers['Content-Disposition'])
            self.assertNotIn(b'INSERT INTO', response.content)
            self.assertEqual(self.decrypt_bytes(response.content), PLAIN)
        self.assertTrue(os.path.exists(path), "the backup stays until it is deleted or rotated out")

    def test_download_from_drive(self):
        backup = self._ready_backup()
        with open(backup._file_path(), 'rb') as stream:
            content = stream.read()
        backup.sudo().write({'storage': 'drive', 'drive_file_id': 'F1'})
        self.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': False,
            'backup_drive_folder_url': 'https://drive.google.com/drive/folders/ABCDEFGHIJKL'})
        mixin = type(self.env['google.workspace.mixin'])

        def downloader(buffer, _request, chunksize):
            parts = [content[10:], content[:10]]

            def next_chunk():
                buffer.write(parts.pop())
                return None, not parts
            return MagicMock(next_chunk=next_chunk)

        # Only Google is faked: EMS's own stream runs, as it has to after the request (issue #1067).
        self.authenticate('backup_http_admin', 'backup_http_admin')
        with patch.object(mixin, '_gw_get_drive_service', return_value=MagicMock()), \
                patch.object(mixin_module, 'MediaIoBaseDownload', downloader):
            response = self.url_open(f'/ems/db_backup/{backup.id}/download')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.decrypt_bytes(response.content), PLAIN)

    def test_a_backup_that_is_not_done_has_nothing_to_download(self):
        pending = self.env['ems.db_backup'].with_user(self.admin).create({})  # still in progress
        self.authenticate('backup_http_admin', 'backup_http_admin')
        self.assertEqual(self.url_open(f'/ems/db_backup/{pending.id}/download').status_code, 404)

    def test_the_unencrypted_deploy_backup_cannot_be_asked_over_rpc(self):
        self.authenticate('backup_http_admin', 'backup_http_admin')
        payload = {'jsonrpc': '2.0', 'method': 'call', 'params': {
            'model': 'ems.db_backup', 'method': '_deploy_backup', 'args': ['/tmp/x.zip', '/tmp/x.json'], 'kwargs': {}}}
        response = self.url_open('/web/dataset/call_kw/ems.db_backup/_deploy_backup', data=json.dumps(payload),
                                 headers={'Content-Type': 'application/json'})
        self.assertIn('error', response.json())
        self.assertFalse(os.path.exists('/tmp/x.zip'))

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
