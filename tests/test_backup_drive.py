# -*- coding: utf-8 -*-
import os
import tempfile
from unittest.mock import MagicMock, patch

from odoo.addons.ems.models.shared import google_workspace_mixin as mixin_module
from odoo.addons.ems.models.shared.google_workspace_mixin import HttpError
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user

FOLDER = 'https://drive.google.com/drive/folders/18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z?usp=drive_link'


@tagged('post_install', '-at_install')
class TestBackupDrive(TransactionCase):
    """Issues #962 and #1050: the Drive side of the backups (upload, list, download, bin, test)."""

    def setUp(self):
        super().setUp()
        self.mixin = self.env['google.workspace.mixin']
        with tempfile.NamedTemporaryFile(prefix='ems_v18.0.0.1.0_', suffix='.zip', delete=False) as backup:
            backup.write(b'zip')
        self.path = backup.name
        self.addCleanup(os.remove, self.path)

    def _setup(self, dry_run=False, folder=FOLDER, enabled=True):
        self.env.company.write({
            'google_ws_enabled': enabled, 'google_ws_dry_run': dry_run, 'backup_drive_folder_url': folder})

    def _service(self, listing=()):
        files = MagicMock()
        files.create.return_value.next_chunk.side_effect = [(MagicMock(), None), (None, {'id': 'NEW'})]
        files.list.return_value.execute.return_value = {'files': list(listing)}
        service = MagicMock()
        service.files.return_value = files
        patcher = patch.object(type(self.mixin), '_gw_get_drive_service', return_value=service)
        patcher.start()
        self.addCleanup(patcher.stop)
        return files

    def test_backup_goes_to_the_folder_in_chunks(self):
        self._setup()
        files = self._service()
        self.assertEqual(self.mixin._gw_backup_upload(self.path), 'NEW')
        body = files.create.call_args.kwargs['body']
        self.assertEqual(body['name'], os.path.basename(self.path))
        self.assertEqual(body['parents'], ['18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z'])
        self.assertTrue(files.create.call_args.kwargs['media_body'].resumable())
        self.assertEqual(files.create.return_value.next_chunk.call_count, 2)

    def test_nothing_is_done_when_not_configured(self):
        for kwargs in ({'folder': False}, {'enabled': False}, {'dry_run': True}):
            self._setup(**kwargs)
            files = self._service()
            with self.assertRaises(UserError):
                self.mixin._gw_backup_upload(self.path)
            files.create.assert_not_called()

    def test_the_list_only_has_backups_named_like_one(self):
        self._setup()
        self._service(listing=[
            {'id': 'A', 'name': 'ems_v18.0.0.50.0_2026-10-01_10-00-00.zip.gpg', 'size': '42',
             'createdTime': '2026-10-01T10:00:05.123Z'},
            {'id': 'B', 'name': 'ems_notes.txt', 'size': '1', 'createdTime': '2026-10-01T10:00:05.123Z'}])
        found = self.mixin._gw_backup_list()
        self.assertEqual([(item['id'], item['size']) for item in found], [('A', 42)])
        self.assertEqual(found[0]['created'].year, 2026)

    def test_trash_sends_the_file_to_the_bin(self):
        self._setup()
        files = self._service()
        self.mixin._gw_backup_trash('OLD')
        files.update.assert_called_once_with(fileId='OLD', body={'trashed': True}, supportsAllDrives=True)

    def test_the_test_uploads_finds_and_bins_a_probe(self):
        """Issue #1067: a Content manager may only bin a file of a shared drive, never delete it."""
        self._setup()
        files = self._service()
        self.assertTrue(self.mixin._gw_backup_test())
        files.get.assert_called_once()
        files.update.assert_called_once_with(fileId='NEW', body={'trashed': True}, supportsAllDrives=True)
        files.delete.assert_not_called()

    def test_the_stream_reaches_drive_before_it_is_read(self):
        """Issue #1067: a download is read after the request's cursor is closed, so everything that
        needs the database has to happen when the stream is asked for, not on its first chunk."""
        self._setup()
        files = self._service()
        stream = self.mixin._gw_backup_stream('F1')
        files.get_media.assert_called_once_with(fileId='F1', supportsAllDrives=True)

        def downloader(buffer, _request, chunksize):
            parts = [b'last', b'first ']

            def next_chunk():
                buffer.write(parts.pop())
                return None, not parts
            return MagicMock(next_chunk=next_chunk)

        with patch.object(mixin_module, 'MediaIoBaseDownload', downloader):
            self.assertEqual(list(stream), [b'first ', b'last'])

    def test_the_test_says_why_drive_refused(self):
        self._setup()
        files = self._service()
        files.create.return_value.next_chunk.side_effect = HttpError(MagicMock(status=403), b'no access')
        with self.assertRaises(UserError):
            self.mixin._gw_backup_test()

    def test_only_the_administrator_sees_the_backups_folder(self):
        self._setup()
        teacher = create_role_user(type(self), 'teacher', login='backup_drive_teacher')
        company = self.env.company.with_user(teacher)
        with self.assertRaises(AccessError):
            company.read(['backup_drive_folder_url'])
        with self.assertRaises(AccessError):
            company.write({'backup_drive_folder_url': 'https://drive.google.com/drive/folders/ABCDEFGHIJKL'})
