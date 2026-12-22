# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class EmsDbBackupController(http.Controller):
    """Download of an encrypted backup (ems.db_backup) for an administrator, from wherever it is
    kept (this server or Drive). Streamed a chunk at a time, never read into memory. See
    docs/en/developers/settings/db_backup.md."""

    @http.route('/ems/db_backup/<int:backup_id>/download', type='http', auth='user', methods=['GET'])
    def download(self, backup_id, **_kwargs):
        backups = request.env['ems.db_backup']
        backups._check_administrator()
        backup = backups.browse(backup_id).exists()
        if not backup or backup.state != 'done' or not backup.storage:
            return request.not_found()
        return request.make_response(backup._download_chunks(), headers=[
            ('Content-Type', 'application/octet-stream'),
            ('Content-Length', str(backup.file_size)),
            ('Content-Disposition', http.content_disposition(backup.file_name)),
        ])
