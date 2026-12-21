# -*- coding: utf-8 -*-
import logging
import os
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.service import db as db_service
from odoo.tools import config

from ..shared import backup_crypto

_logger = logging.getLogger(__name__)

BACKUP_GROUP = 'base.group_system'
DOWNLOAD_VALID_HOURS = 24
FORMAT_EXTENSION = {'zip': 'zip', 'dump': 'dump'}
# The only fields an administrator sets, and only before the backup starts; the rest is the job's.
USER_FIELDS = {'backup_format', 'to_drive', 'to_download'}


def backup_directory():
    """Where the encrypted backups wait to be downloaded: a folder only the odoo user can enter."""
    path = os.path.join(config['data_dir'], 'ems_backups')
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


class EmsDbBackup(models.Model):
    """A database backup launched by an administrator from Settings, with no shell access to the
    server. Always encrypted to the company's backup key (res.company.backup_gpg_public_key),
    then uploaded to Drive, kept for a single download, or both. The register of who took which
    backup and when is the model itself.

    Every entry point checks the administrator group itself, whatever the view shows: a user who
    cannot see the screen cannot reach this by RPC either."""
    _name = 'ems.db_backup'
    _description = "Database backup"
    _order = 'id desc'

    backup_format = fields.Selection(
        [('zip', "Zip: database and files"), ('dump', "pg_dump: database only")],
        string="Format", default='zip', required=True)
    to_drive = fields.Boolean(string="Upload to Drive")
    to_download = fields.Boolean(string="Download here", default=True)
    state = fields.Selection(
        [('draft', "Draft"), ('pending', "In progress"), ('done', "Done"), ('failed', "Failed")],
        default='draft', readonly=True, copy=False)
    user_id = fields.Many2one('res.users', string="Requested by", default=lambda self: self.env.user,
                              readonly=True, copy=False)
    file_name = fields.Char(readonly=True, copy=False)
    file_size = fields.Integer(string="Size (bytes)", readonly=True, copy=False)
    file_available = fields.Boolean(readonly=True, copy=False)
    download_expires = fields.Datetime(readonly=True, copy=False)
    drive_file_id = fields.Char(string="Drive file", readonly=True, copy=False)
    error = fields.Text(readonly=True, copy=False)

    def _check_administrator(self):
        if not (self.env.su or self.env.user.has_group(BACKUP_GROUP)):
            raise AccessError(_("Only administrators can manage database backups."))

    @api.depends('file_name')
    def _compute_display_name(self):
        for backup in self:
            backup.display_name = backup.file_name or _("New backup")

    def _file_path(self):
        """Path of the encrypted file: built from the stored name's last component only, so no
        value written to the record can point anywhere outside the backups folder."""
        self.ensure_one()
        return os.path.join(backup_directory(), os.path.basename(self.file_name)) if self.file_name else False

    @api.model_create_multi
    def create(self, vals_list):
        self._check_administrator()
        if not self.env.su and any(set(vals) - USER_FIELDS for vals in vals_list):
            raise UserError(_("Only the format and the destination are chosen; the rest is filled in by the backup itself."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            self._check_administrator()
            if set(vals) - USER_FIELDS or any(backup.state != 'draft' for backup in self):
                raise UserError(_("A backup cannot be edited once it has started."))
        return super().write(vals)

    def unlink(self):
        self._check_administrator()
        for backup in self:
            backup._remove_file()
        return super().unlink()

    def _remove_file(self):
        path = self._file_path()
        if path and os.path.exists(path):
            os.remove(path)

    # ---- actions ------------------------------------------------------------------------------

    def action_start(self):
        """Queues the backup. Checked here, before anything is queued, so a missing key or a
        destination that cannot work is told at once instead of ending as a failed job."""
        self._check_administrator()
        company = self.env.company.sudo()
        for backup in self:
            if backup.state != 'draft':
                raise UserError(_("This backup has already been started."))
            if not (backup.to_drive or backup.to_download):
                raise UserError(_("Choose where the backup goes: Drive, a download, or both."))
            if not company.backup_gpg_public_key:
                raise UserError(_("Set the backup encryption key in Settings first: backups are never produced unencrypted."))
            if backup.to_drive and not (company.google_ws_enabled and company.backup_drive_folder_url):
                raise UserError(_("The Google Workspace integration or the backups folder in Drive is not set up."))
            backup.sudo().state = 'pending'  # the group was checked above
            backup.with_delay(description=f"Database backup #{backup.id}")._run()
        return True

    def action_download(self):
        self._check_administrator()
        self.ensure_one()
        if not self._download_is_open():
            raise UserError(_("This backup is no longer available for download."))
        return {'type': 'ir.actions.act_url', 'url': f'/ems/db_backup/{self.id}/download', 'target': 'self'}

    def _download_is_open(self):
        self.ensure_one()
        return bool(self.file_available and self.download_expires and self.download_expires > fields.Datetime.now())

    def _run(self):
        """The job: dump, encrypt, then upload and/or keep for download. A failure is stored on the
        record and never re-raised: the job ends and the administrator reads the reason on the
        screen. The work runs inside a savepoint so a failure leaves nothing half written."""
        self._check_administrator()
        self.ensure_one()
        backup = self.sudo()  # the job's own bookkeeping, after the group check above
        try:
            with backup.env.cr.savepoint():
                backup._produce()
        except Exception as error:  # noqa: BLE001 - whatever failed is shown to the administrator
            _logger.exception("Database backup #%s failed", backup.id)
            backup.write({'state': 'failed', 'error': str(error), 'file_available': False})
        return True

    def _produce(self):
        company = self.env.company.sudo()
        version = self.env['ir.module.module'].sudo().search([('name', '=', 'ems')], limit=1).latest_version
        stamp = fields.Datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        name = f"ems_v{version}_{stamp}.{FORMAT_EXTENSION[self.backup_format]}.gpg"
        self.file_name = name
        encrypted = self._file_path()
        plain = encrypted[:-len('.gpg')]
        try:
            with open(plain, 'wb') as stream:
                db_service.dump_db(self.env.cr.dbname, stream, self.backup_format)
            backup_crypto.encrypt_file(company.backup_gpg_public_key, plain, encrypted)
            values = {'file_size': os.path.getsize(encrypted), 'error': False}
            if self.to_drive:
                file_id = self.env['google.workspace.mixin']._gw_upload_backup(encrypted, encrypted=True)
                if not file_id:
                    raise UserError(_("Nothing was uploaded to Drive: the integration is in dry-run mode or not set up."))
                values['drive_file_id'] = file_id
            if self.to_download:
                values.update(file_available=True,
                              download_expires=fields.Datetime.now() + timedelta(hours=DOWNLOAD_VALID_HOURS))
        except Exception:
            if os.path.exists(encrypted):
                os.remove(encrypted)
            raise
        finally:
            if os.path.exists(plain):
                os.remove(plain)
        if not self.to_download:
            os.remove(encrypted)
        self.write(dict(values, state='done'))
        _logger.info("Database backup #%s (%s) done, requested by user %s", self.id, name, self.user_id.id)

    def _mark_downloaded(self):
        """One download only: the file is removed once the response has been sent."""
        self.ensure_one()
        path = self._file_path()
        self.sudo().write({'file_available': False, 'download_expires': False})
        return path

    @api.model
    def _cron_purge_expired(self):
        """Removes the files nobody downloaded in time: they hold the whole database."""
        expired = self.search([('file_available', '=', True), ('download_expires', '<', fields.Datetime.now())])
        for backup in expired:
            backup._remove_file()
        expired.write({'file_available': False, 'download_expires': False})
