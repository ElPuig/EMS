# -*- coding: utf-8 -*-
import json
import logging
import os
import re
import shutil
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import config, html_escape

from ..shared import backup_crypto
from ..shared.backup_dump import dump_database
from ..shared.google_workspace_mixin import HttpError

_logger = logging.getLogger(__name__)

BACKUP_GROUP = 'base.group_system'
# The only field an administrator sets, and only before the backup starts; the rest is the job's.
USER_FIELDS = {'backup_format'}
# A backup waiting for Drive is reported to the administrators after this many failed uploads.
ALERT_AFTER_ATTEMPTS = 3
VERSION_IN_NAME = re.compile(r'^ems_v(.+?)_\d{4}-\d{2}-\d{2}_')
# A restored copy needs about the size of the backups again, plus room to work: refuse a move to
# this server that would leave less free space than this share of what is going to be written.
DISK_MARGIN = 1.2
BACKUP_DISK_FACTOR = 2  # free space asked, in database sizes, before a backup starts


def backup_directory():
    """Where encrypted backups wait on this server (the kept ones in local mode, the ones not yet
    uploaded in Drive mode): a folder only the odoo user can enter."""
    path = os.path.join(config['data_dir'], 'ems_backups')
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


class EmsDbBackup(models.Model):
    """A database backup, encrypted to the company's backup key (res.company.backup_gpg_public_key)
    unless the administrator chose not to encrypt (res.company.backup_encrypt; the key is then
    required to save the settings, so an encrypting installation always has one). Where the finished backups live is one setting of the company
    (backup_mode): on this server, or in the Drive folder; never both, so there is one place to
    list, download, rotate and delete from. Drive being down never loses a backup: it waits on the
    server ("outbox") until the upload works. A backup is taken from Settings by an administrator,
    or by deploy.sh before every upgrade.

    Every entry point checks the administrator group itself, whatever the view shows: a user who
    cannot see the screen cannot reach this by RPC either. The unencrypted copy deploy.sh needs
    for a rollback is only produced by a private method (_deploy_backup), which no RPC can call."""
    _name = 'ems.db_backup'
    _description = "Database backup"
    _order = 'backup_date desc, id desc'

    backup_format = fields.Selection(
        [('zip', "Zip: database and files"), ('dump', "pg_dump: database only")],
        string="Format", default='zip', required=True)
    state = fields.Selection(
        [('pending', "In progress"), ('done', "Done"), ('failed', "Failed")],
        default='pending', readonly=True, copy=False)
    origin = fields.Selection(
        [('manual', "Settings"), ('deploy', "Deploy"), ('drive', "Found in Drive")],
        default='manual', readonly=True, copy=False)
    backup_date = fields.Datetime(string="Date", default=fields.Datetime.now, readonly=True, copy=False)
    version = fields.Char(string="EMS version", readonly=True, copy=False)
    user_id = fields.Many2one('res.users', string="Requested by", default=lambda self: self.env.user,
                              readonly=True, copy=False)
    file_name = fields.Char(readonly=True, copy=False)
    # A float because a backup can pass the 2 GB an integer column holds.
    file_size = fields.Float(string="Size (bytes)", digits=(20, 0), readonly=True, copy=False)
    file_size_mb = fields.Float(string="Size (MB)", digits=(12, 1), compute='_compute_file_size_mb')
    storage = fields.Selection(
        [('local', "On this server"), ('outbox', "Waiting for Drive"), ('drive', "In Drive")],
        string="Kept", readonly=True, copy=False)
    drive_file_id = fields.Char(string="Drive file", readonly=True, copy=False, index=True)
    upload_attempts = fields.Integer(readonly=True, copy=False)
    error = fields.Text(readonly=True, copy=False)

    # ---- guards -------------------------------------------------------------------------------

    def _check_administrator(self):
        if not (self.env.su or self.env.user.has_group(BACKUP_GROUP)):
            raise AccessError(_("Only administrators can manage database backups."))

    @api.depends('file_name')
    def _compute_display_name(self):
        for backup in self:
            backup.display_name = backup.file_name or _("New backup")

    @api.depends('file_size')
    def _compute_file_size_mb(self):
        for backup in self:
            backup.file_size_mb = backup.file_size / (1024 * 1024)

    def _file_path(self):
        """Path of the encrypted file on this server: built from the stored name's last component
        only, so no value written to the record can point outside the backups folder."""
        self.ensure_one()
        return os.path.join(backup_directory(), os.path.basename(self.file_name)) if self.file_name else False

    @api.model_create_multi
    def create(self, vals_list):
        self._check_administrator()
        if not self.env.su and any(set(vals) - USER_FIELDS for vals in vals_list):
            raise UserError(_("Only the format is chosen; the rest is filled in by the backup itself."))
        if self.env.su:  # the deploy's and Drive's own records: already finished, nothing to start
            return super().create(vals_list)
        self._check_can_start()
        backups = super().create(vals_list)
        for backup in backups:  # creating a backup is taking it: there is no draft
            backup.with_delay(description=f"Database backup #{backup.id}")._run()
        return backups

    def write(self, vals):
        if not self.env.su:
            self._check_administrator()
            raise UserError(_("A backup cannot be edited."))
        return super().write(vals)

    def unlink(self):
        """Deleting a backup deletes it where it is kept: the file on this server, or Drive's copy
        (sent to Drive's bin, recoverable for 30 days)."""
        self._check_administrator()
        if not self.env.su and any(backup.state == 'pending' for backup in self):
            raise UserError(_("A backup in progress cannot be deleted."))
        for backup in self:
            backup._remove_stored()
        return super().unlink()

    def _forget(self):
        """Drop the records of backups whose file is already gone (Drive's list no longer has it)."""
        return super(EmsDbBackup, self.sudo()).unlink()

    def _remove_stored(self):
        self.ensure_one()
        path = self._file_path()
        if path and os.path.exists(path):
            os.remove(path)
        if self.drive_file_id:
            try:
                self.env['google.workspace.mixin']._gw_backup_trash(self.drive_file_id)
            except HttpError as error:
                if (getattr(error, 'status_code', None) or getattr(error.resp, 'status', None)) != 404:
                    raise UserError(_("Drive did not let the backup go to the bin: %(error)s", error=error)) from error

    # ---- starting a backup ----------------------------------------------------------------------

    @api.model
    def _check_encryption_key(self, company):
        if company.backup_encrypt and not company.backup_gpg_public_key:
            raise UserError(_("Set the backup encryption key in Settings first, or choose not to encrypt the backups."))

    @api.model
    def _check_can_start(self):
        """Checked before the record exists, so a missing key or a destination that cannot work is
        told at once instead of ending as a failed job."""
        self._check_administrator()
        company = self.env.company.sudo()
        self._check_encryption_key(company)
        if company.backup_mode_target:
            raise UserError(_("The backups are being moved to another place: wait until it ends."))
        # The dump, the zip and the encrypted file can exist at the same time: refuse to start when
        # the disk could not hold twice the size of the database.
        self.env.cr.execute("SELECT pg_database_size(current_database())")
        needed = self.env.cr.fetchone()[0] * BACKUP_DISK_FACTOR
        free = shutil.disk_usage(backup_directory()).free
        if free < needed:
            raise UserError(_(
                "There is not enough free space on this server to take a backup (%(needed)s MB needed, %(free)s MB free).",
                needed=int(needed) // (1024 * 1024), free=free // (1024 * 1024)))

    def _run(self):
        """The job: dump, encrypt, keep it where the company says. A failure is stored on the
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
            backup.write({'state': 'failed', 'error': str(error)})
        return True

    def _produce(self):
        self._name_the_file()
        encrypted = self._file_path()
        plain = encrypted[:-len('.gpg')] if encrypted.endswith('.gpg') else encrypted
        try:
            self._dump_and_encrypt(plain, encrypted)
        finally:
            if plain != encrypted and os.path.exists(plain):
                os.remove(plain)
        values = {'file_size': os.path.getsize(encrypted), 'state': 'done', 'error': False}
        values.update(self._store(encrypted))
        self.write(values)
        _logger.info("Database backup #%s (%s) done, kept: %s, requested by user %s",
                     self.id, self.file_name, self.storage, self.user_id.id)

    def _name_the_file(self):
        version = self.env['ir.module.module'].sudo().search([('name', '=', 'ems')], limit=1).latest_version
        stamp = fields.Datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        suffix = '.gpg' if self.env.company.sudo().backup_encrypt else ''
        self.write({'file_name': f"ems_v{version}_{stamp}.{self.backup_format}{suffix}", 'version': version})

    def _dump_and_encrypt(self, plain, encrypted):
        """The dump in `plain` (kept: the caller decides) and, when the backups are encrypted, its
        encrypted copy in `encrypted` (removed again if encrypting fails, so no half file stays on
        the server). Without encryption `plain` and `encrypted` are the same file."""
        company = self.env.company.sudo()
        self._check_encryption_key(company)
        try:
            with open(plain, 'wb') as stream:
                dump_database(self.env.cr.dbname, stream, self.backup_format)
            if company.backup_encrypt:
                backup_crypto.encrypt_file(company.backup_gpg_public_key, plain, encrypted)
        except Exception:
            if os.path.exists(encrypted):
                os.remove(encrypted)
            raise

    def _store(self, encrypted):
        """Where the encrypted file ends up, as the values to write. Drive mode uploads it and
        frees the disk; if Drive does not answer the file stays on the server as a pending upload,
        which the hourly job retries: a backup is never lost to Drive being down."""
        if self.env.company.sudo().backup_mode != 'drive':
            return {'storage': 'local', 'error': False}
        try:
            file_id = self.env['google.workspace.mixin']._gw_backup_upload(encrypted)
        except Exception as error:  # noqa: BLE001 - any failure leaves the file waiting
            _logger.warning("Backup %s could not be uploaded to Drive, it waits on the server: %s",
                            os.path.basename(encrypted), error)
            return {'storage': 'outbox', 'upload_attempts': 1, 'error': str(error)}
        os.remove(encrypted)
        return {'storage': 'drive', 'drive_file_id': file_id, 'upload_attempts': 0, 'error': False}

    # ---- deploy.sh --------------------------------------------------------------------------------

    @api.model
    def _deploy_backup(self, plain_zip, info_path):
        """Called by deploy.sh through 'odoo shell' before the upgrade (private on purpose: it
        writes the one unencrypted copy of the database, which only whoever has a shell on the
        server may ask for). `plain_zip` is the deploy's own temporary file, used for the rollback and
        removed by the deploy; the encrypted copy is kept like any other backup. It reads only
        what already existed before this release (the database is not upgraded yet) and creates
        no record: `_deploy_register` does that after the upgrade, from `info_path`.

        A problem with the encrypted copy (no key, Drive down) never stops the deploy: the plain
        copy is what the rollback needs, and the problem is stored in the record."""
        # Issue #1111: Odoo reads a record's columns all at once, and a deploy.sh that still calls this
        # with the new code would ask for those the release adds. Only the ones asked for, then.
        self = self.with_context(prefetch_fields=False)
        backup = self.new({'backup_format': 'zip'})
        backup._name_the_file()
        encrypted = backup._file_path()
        info = {'file_name': backup.file_name, 'version': backup.version, 'backup_date': str(fields.Datetime.now())}
        company = self.env.company.sudo()
        with open(plain_zip, 'wb') as stream:
            dump_database(self.env.cr.dbname, stream, 'zip')
        try:
            self._check_encryption_key(company)
            if company.backup_encrypt:
                backup_crypto.encrypt_file(company.backup_gpg_public_key, plain_zip, encrypted)
            else:
                shutil.copyfile(plain_zip, encrypted)
            info['file_size'] = os.path.getsize(encrypted)
            info.update(backup._store(encrypted))
        except Exception as error:  # noqa: BLE001 - the rollback copy exists; this only costs the archive
            _logger.warning("The deploy backup could not be archived: %s", error)
            if os.path.exists(encrypted):
                os.remove(encrypted)
            info.update(state='failed', error=str(error))
        with open(info_path, 'w', encoding='utf-8') as stream:
            json.dump(info, stream)
        return True

    @api.model
    def _deploy_register(self, info_path):
        """After the upgrade: the deploy's backup appears in the list like any other."""
        with open(info_path, encoding='utf-8') as stream:
            values = dict(json.load(stream), origin='deploy', user_id=False)
        values.setdefault('state', 'done')
        return self.sudo().create([values])

    # ---- the list and the downloads -----------------------------------------------------------------

    @api.model
    def action_open(self):
        """The menu entry: brings the list up to date with Drive (when that is where backups are
        kept), then opens it. Drive not answering only means the list is as it was last time."""
        self._check_administrator()
        try:
            self._sync_drive()
        except Exception:  # noqa: BLE001 - the screen must open even when Drive does not answer
            _logger.warning("The backups list could not be refreshed from Drive.", exc_info=True)
        return self.env['ir.actions.act_window']._for_xml_id('ems.action_ems_db_backup')

    @api.model
    def _sync_drive(self):
        """Drive is the truth in Drive mode: a file it has and the list lacks (a deploy's, a copy put
        there by hand) is added, and a record whose file is gone is dropped."""
        if self.env.company.sudo().backup_mode != 'drive':
            return
        found = {item['id']: item for item in self.env['google.workspace.mixin']._gw_backup_list()}
        known = self.sudo().search([('drive_file_id', '!=', False)])
        gone = known.filtered(lambda backup: backup.drive_file_id not in found)
        gone._forget()
        have = set((known - gone).mapped('drive_file_id'))
        self.sudo().create([{
            'origin': 'drive', 'state': 'done', 'storage': 'drive', 'drive_file_id': item['id'],
            'file_name': item['name'], 'file_size': item['size'], 'backup_date': item['created'],
            'version': (VERSION_IN_NAME.match(item['name']) or [None, False])[1],
            'backup_format': 'dump' if '.dump' in item['name'] else 'zip', 'user_id': False,
        } for item_id, item in found.items() if item_id not in have])

    def action_download(self):
        self._check_administrator()
        self.ensure_one()
        if self.state != 'done' or not self.storage:
            raise UserError(_("This backup is not available for download."))
        return {'type': 'ir.actions.act_url', 'url': f'/ems/db_backup/{self.id}/download', 'target': 'self'}

    def _download_chunks(self):
        """The stored bytes (encrypted unless the backup was taken without encryption), a chunk at a time, from wherever the backup is kept."""
        self.ensure_one()
        if self.storage == 'drive':
            return self.env['google.workspace.mixin']._gw_backup_stream(self.drive_file_id)
        path = self._file_path()
        if not (path and os.path.isfile(path)):
            raise UserError(_("The backup file is not on this server any more."))
        return _read_chunks(path)

    # ---- scheduled jobs ----------------------------------------------------------------------------------

    @api.model
    def _cron_retry_outbox(self):
        """Backups waiting for Drive: try again, and tell the administrators when it keeps failing
        or the waiting backups take more space than allowed."""
        company = self.env.company.sudo()
        waiting = self.sudo().search([('storage', '=', 'outbox')])
        for backup in waiting:
            backup._upload_waiting()
        waiting = waiting.filtered(lambda backup: backup.storage == 'outbox')
        if not waiting:
            return
        # Told when it reaches the limit, then once a day (the job runs hourly): not every hour.
        if any(attempts == ALERT_AFTER_ATTEMPTS or (attempts > ALERT_AFTER_ATTEMPTS and attempts % 24 == 0)
               for attempts in waiting.mapped('upload_attempts')):
            self._alert_administrators(lambda env: env._(
                "%(count)s backup(s) are waiting on the server because Drive does not accept them: %(error)s",
                count=len(waiting), error=waiting[0].error))
        size = int(sum(waiting.mapped('file_size')))
        if size > company.backup_outbox_max_mb * 1024 * 1024:
            self._alert_administrators(lambda env: env._(
                "The backups waiting for Drive take %(size)s MB on the server.", size=size // (1024 * 1024)))

    def _upload_waiting(self):
        self.ensure_one()
        path = self._file_path()
        try:
            if not (path and os.path.isfile(path)):
                raise UserError(_("The backup file is not on this server any more."))
            file_id = self.env['google.workspace.mixin']._gw_backup_upload(path)
        except Exception as error:  # noqa: BLE001
            self.write({'upload_attempts': self.upload_attempts + 1, 'error': str(error)})
            return
        os.remove(path)
        self.write({'storage': 'drive', 'drive_file_id': file_id, 'upload_attempts': 0, 'error': False})

    @api.model
    def _cron_rotate(self):
        """Removes the backups the rotation says are no longer needed. The newest ones are never
        touched, whatever the limit: a limit set too low must not leave the centre with no backup."""
        company = self.env.company.sudo()
        if company.backup_rotation == 'none' or company.backup_mode_target:
            return
        try:
            self._sync_drive()
        except Exception:  # noqa: BLE001 - rotate what is known; the next run will sync again
            _logger.warning("Backup rotation could not refresh the list from Drive.", exc_info=True)
        kept = self.sudo().search([('state', '=', 'done'), ('storage', 'in', ('local', 'drive'))],
                                  order='backup_date desc, id desc')
        older = kept[company.backup_keep_last:]
        if company.backup_rotation == 'age':
            cutoff = fields.Datetime.now() - timedelta(days=company.backup_retention_days)
            expired = older.filtered(lambda backup: backup.backup_date < cutoff)
        else:
            total = sum(kept[:company.backup_keep_last].mapped('file_size'))
            limit = company.backup_max_size_mb * 1024 * 1024
            expired = self.browse()
            for backup in older:
                total += backup.file_size
                if total > limit:
                    expired |= backup
        for backup in expired:
            try:
                backup.unlink()
            except UserError as error:
                _logger.warning("Backup %s was not removed by the rotation: %s", backup.file_name, error)

    @api.model
    def _cron_test_drive(self):
        """Once a day, in Drive mode: proves the path still works, so an expired credential is
        found before a backup needs it."""
        if self.env.company.sudo().backup_mode == 'drive':
            ok, error = self._test_drive()
            if not ok:
                self._alert_administrators(lambda env: env._("Drive stopped accepting backups: %(error)s", error=error))

    @api.model
    def _test_drive(self):
        """The connection test (when Drive is chosen as the place, and the daily job): returns
        (ok, error) and keeps the last error on the company for Settings to show."""
        company = self.env.company.sudo()
        try:
            self.env['google.workspace.mixin']._gw_backup_test()
        except Exception as error:  # noqa: BLE001 - whatever failed is shown as the reason
            company.write({'backup_drive_error': str(error)})
            return False, str(error)
        company.write({'backup_drive_error': False})
        return True, False

    @api.model
    def _alert_administrators(self, compose):
        """A notice in the daily summary of every administrator (nothing here is urgent enough for
        a loose email: a backup problem is something to fix that day, not that minute)."""
        admins = self.env.ref(BACKUP_GROUP).sudo().users
        self.env['ems.info_notice']._ems_queue(admins, self.env.company, lambda user: html_escape(
            compose(self.with_context(lang=user.lang).env)))

    # ---- changing where backups are kept ----------------------------------------------------------------

    @api.model
    def _request_mode(self, target):
        """Settings asks for another place. The existing backups move first (a job), and the mode
        only changes once every one of them has moved."""
        self._check_administrator()
        company = self.env.company.sudo()
        if target == company.backup_mode:
            return
        if company.backup_mode_target:
            raise UserError(_("The backups are already being moved: wait until it ends."))
        if target == 'drive':
            ok, error = self._test_drive()
            if not ok:
                raise UserError(_("Drive did not accept the test, so the backups stay where they are: %(error)s", error=error))
        if target == 'local':
            self._sync_drive()
            needed = int(sum(self.sudo().search([('storage', '=', 'drive')]).mapped('file_size')))
            free = shutil.disk_usage(backup_directory()).free
            if free < needed * DISK_MARGIN:
                raise UserError(_(
                    "There is not enough free space on this server to bring the backups from Drive "
                    "(%(needed)s MB needed, %(free)s MB free).", needed=needed // (1024 * 1024), free=free // (1024 * 1024)))
        company.write({'backup_mode_target': target, 'backup_mode_error': False})
        self.with_delay(description=f"Move the backups to {target}")._switch_mode(target)

    @api.model
    def _switch_mode(self, target):
        """The job: every backup moves to the other place (verified before the old copy goes), and
        only if all did the company's mode changes. A failure leaves the mode as it was."""
        self._check_administrator()
        company = self.env.company.sudo()
        try:
            for backup in self.sudo().search([('state', '=', 'done'), ('storage', '!=', False)]):
                if target == 'drive':
                    backup._move_to_drive()
                else:
                    backup._move_to_local()
            company.write({'backup_mode': target, 'backup_mode_target': False, 'backup_mode_error': False})
        except Exception as error:  # noqa: BLE001 - shown in Settings, the mode did not change
            _logger.exception("Moving the backups to %s failed", target)
            company.write({'backup_mode_target': False, 'backup_mode_error': str(error)})
        return True

    def _move_to_drive(self):
        self.ensure_one()
        if self.storage == 'drive':
            return
        self._upload_waiting()  # also the ones that were kept on the server
        if self.storage != 'drive':
            raise UserError(_("%(name)s could not be uploaded to Drive: %(error)s", name=self.file_name, error=self.error))

    def _move_to_local(self):
        self.ensure_one()
        if self.storage != 'drive':
            self.write({'storage': 'local', 'upload_attempts': 0, 'error': False})
            return
        path = self._file_path()
        self.env['google.workspace.mixin']._gw_backup_download(self.drive_file_id, path)
        if os.path.getsize(path) != self.file_size:
            os.remove(path)
            raise UserError(_("%(name)s was not downloaded completely.", name=self.file_name))
        self.env['google.workspace.mixin']._gw_backup_trash(self.drive_file_id)
        self.write({'storage': 'local', 'drive_file_id': False})


def _read_chunks(path, size=8 * 1024 * 1024):
    with open(path, 'rb') as stream:
        while chunk := stream.read(size):
            yield chunk
