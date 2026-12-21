# -*- coding: utf-8 -*-
import os

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request


class EmsDbBackupController(http.Controller):
    """Download of an encrypted backup (ems.db_backup): one time, for an administrator, and only
    while the link is valid. The file is streamed from disk, never read into memory, and removed
    once the response is closed. See docs/en/developers/settings/db_backup.md."""

    @http.route('/ems/db_backup/<int:backup_id>/download', type='http', auth='user', methods=['GET'])
    def download(self, backup_id, **_kwargs):
        if not request.env.user.has_group('base.group_system'):
            raise AccessError(request.env._("Only administrators can manage database backups."))
        backup = request.env['ems.db_backup'].browse(backup_id).exists()
        if not backup or not backup._download_is_open():
            return request.not_found()
        path = backup._file_path()
        if not os.path.isfile(path):
            return request.not_found()
        stream = http.Stream(
            type='path', path=path, mimetype='application/octet-stream', download_name=backup.file_name,
            size=os.path.getsize(path), etag=False, conditional=False)
        backup._mark_downloaded()
        response = stream.get_response(as_attachment=True)
        response.call_on_close(lambda: os.path.exists(path) and os.remove(path))
        return response
