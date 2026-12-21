# -*- coding: utf-8 -*-
import os

from werkzeug.wsgi import wrap_file

from odoo import http
from odoo.http import request


class EmsDbBackupController(http.Controller):
    """Download of an encrypted backup (ems.db_backup): one time, for an administrator, and only
    while the link is valid. The file is streamed from disk, never read into memory, and removed
    as soon as it is opened. See docs/en/developers/settings/db_backup.md."""

    @http.route('/ems/db_backup/<int:backup_id>/download', type='http', auth='user', methods=['GET'])
    def download(self, backup_id, **_kwargs):
        backups = request.env['ems.db_backup']
        backups._check_administrator()
        backup = backups.browse(backup_id).exists()
        if not backup or not backup._download_is_open():
            return request.not_found()
        path = backup._file_path()
        if not os.path.isfile(path):
            return request.not_found()
        backup._mark_downloaded()
        # Open, then unlink: the descriptor keeps the bytes readable while the response streams
        # (never loaded in memory) and the file is gone for good even if the connection drops.
        handle = open(path, 'rb')  # noqa: SIM115 - closed by the response (wrap_file)
        size = os.fstat(handle.fileno()).st_size
        os.remove(path)
        return request.make_response(wrap_file(request.httprequest.environ, handle), headers=[
            ('Content-Type', 'application/octet-stream'),
            ('Content-Length', str(size)),
            ('Content-Disposition', http.content_disposition(backup.file_name)),
        ])
