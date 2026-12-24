# -*- coding: utf-8 -*-
import io
import json
import logging
import os
import re
import secrets
import string
import tempfile
import unicodedata

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL, config

from ..settings.mail_guard import DEV_SERVER_ROLE

_logger = logging.getLogger(__name__)

# Google client libraries are optional at import time so the module always loads.
# They are required only when actually creating accounts (non dry-run).
try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload, MediaIoBaseUpload
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    service_account = None
    build = None
    HttpError = Exception
    MediaFileUpload = None
    MediaIoBaseDownload = None
    MediaIoBaseUpload = None
    GOOGLE_LIBS_AVAILABLE = False

try:
    import phonenumbers
except ImportError:
    phonenumbers = None

# A Drive folder link (https://drive.google.com/drive/folders/<id>?usp=...) or the bare id.
DRIVE_FOLDER_ID = re.compile(r'(?:/folders/|^)([\w-]{10,})')

# Backups kept in Drive (issues #962, #1050).
BACKUP_NAME = re.compile(r'^ems_v.+\.(zip|dump)(\.gpg)?$')

GW_SCOPES = ['https://www.googleapis.com/auth/admin.directory.user']
# Drive, for filing PDFs in a shared drive the service account is a member of (issue #769).
# The service account acts as itself: no domain-wide delegation, so this scope needs no
# approval in the Admin console, only the account added to the shared drive.
GW_DRIVE_SCOPES = ['https://www.googleapis.com/auth/drive']
# Google Groups and their members (issue #708). Needs the "Groups" admin privilege on the
# service account's role, which Google cannot limit to an organizational unit: it covers every
# group of the domain, hence the guard below.
GW_GROUP_SCOPES = ['https://www.googleapis.com/auth/admin.directory.group']

# Outside production no real group is ever touched (issue #708). Real calls have to be switched
# on with GW_DEV_LIVE_PARAM, and even then only reach groups whose address starts with
# GW_TEST_GROUP_PREFIX and accounts listed in GW_DEV_ACCOUNTS_PARAM. devel.sh applies the same
# prefix to the groups of a restored production database.
GW_TEST_GROUP_PREFIX = 'ems-test-'
GW_DEV_LIVE_PARAM = 'ems.dev_google_groups_live'
GW_DEV_ACCOUNTS_PARAM = 'ems.dev_google_account_allowlist'

# Grace periods, in days, between archiving someone and the Google account actually
# changing (issue #388). Archiving warns and schedules; a daily cron does the work once
# the date arrives. Deliberately fixed constants rather than company settings: the centre
# states a single policy, and a per-centre knob would only add a way to get it wrong.
GW_DEACTIVATION_DELAY_DAYS = 30  # archive -> suspension (staff and students)
GW_DELETION_DELAY_DAYS = 30      # suspension -> deletion (students only)


class GoogleWorkspaceMixin(models.AbstractModel):
    """Model-agnostic helpers shared by the Google Workspace integrations.

    Both the student integration (``res.partner``) and the staff integration
    (``hr.employee``) inherit this mixin so the Directory API client, password
    policy and text/phone normalisation live in a single place.
    """
    _name = 'google.workspace.mixin'
    _description = 'Google Workspace integration helpers'

    @api.model
    def _gw_normalize(self, text):
        """Lowercase, strip accents (ñ→n, ç→c, ü→u...) and keep only alphanumerics."""
        if not text:
            return ''
        text = text.strip().lower()
        nfkd = unicodedata.normalize('NFKD', text)
        text = ''.join(c for c in nfkd if not unicodedata.combining(c))
        return ''.join(c for c in text if c.isalnum())

    @api.model
    def _gw_random_password(self, length=12):
        alphabet = string.ascii_letters + string.digits
        while True:
            pwd = ''.join(secrets.choice(alphabet) for _ in range(length))
            if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                    and any(c.isdigit() for c in pwd)):
                return pwd

    def _gw_get_service(self):
        """Build the Directory API client from the service account JSON.

        Uses a custom admin role scoped to the managed OUs (no domain-wide
        delegation, so NO .with_subject() impersonation).
        """
        return build('admin', 'directory_v1', credentials=self._gw_credentials(GW_SCOPES), cache_discovery=False)

    def _gw_get_drive_service(self):
        """Build the Drive API client from the same service account (issue #769)."""
        return build('drive', 'v3', credentials=self._gw_credentials(GW_DRIVE_SCOPES), cache_discovery=False)

    # ------------------------------------------------------------------
    # Database backups in the shared drive (issues #962, #1050). The catalogue, the modes and the
    # rotation live in ems.db_backup; this is only the Drive side. Every method raises UserError
    # when the integration or the folder is not usable, so a caller never mistakes "nothing done"
    # for success.
    # ------------------------------------------------------------------
    @api.model
    def _gw_backup_drive(self):
        """The Drive client and the id of the backups folder, or a UserError saying what is missing."""
        company = self.env.company.sudo()
        match = company.google_ws_enabled and DRIVE_FOLDER_ID.search((company.backup_drive_folder_url or '').strip())
        if not match:
            raise UserError(_("The Google Workspace integration or the backups folder in Drive is not set up."))
        if company.google_ws_dry_run:
            raise UserError(_("Google Workspace is in dry-run mode: nothing is sent to Drive."))
        return self._gw_get_drive_service(), match.group(1)

    @api.model
    def _gw_backup_upload(self, path, name=None):
        """Upload a file to the backups folder, in resumable chunks (never held in memory), and
        return the Drive file id."""
        service, folder_id = self._gw_backup_drive()
        media = MediaFileUpload(path, mimetype='application/octet-stream', resumable=True)
        request = service.files().create(
            body={'name': name or os.path.basename(path), 'parents': [folder_id]}, media_body=media,
            fields='id', supportsAllDrives=True)
        result = None
        while result is None:
            _status, result = request.next_chunk()
        return result['id']

    @api.model
    def _gw_backup_list(self):
        """The backups in the folder (only files named like one), newest first, as dicts with
        id, name, size (bytes) and created (naive UTC datetime)."""
        service, folder_id = self._gw_backup_drive()
        query = f"'{folder_id}' in parents and trashed=false and name contains 'ems_v'"
        found, page_token = [], None
        while True:
            page = service.files().list(
                q=query, fields='nextPageToken, files(id, name, size, createdTime)', pageToken=page_token,
                pageSize=100, orderBy='createdTime desc', corpora='allDrives', includeItemsFromAllDrives=True,
                supportsAllDrives=True).execute()
            for item in page.get('files', []):
                if BACKUP_NAME.match(item['name']):
                    found.append({
                        'id': item['id'], 'name': item['name'], 'size': int(item.get('size') or 0),
                        'created': fields.Datetime.to_datetime(item['createdTime'][:19].replace('T', ' '))})
            page_token = page.get('nextPageToken')
            if not page_token:
                return found

    @api.model
    def _gw_backup_stream(self, file_id, chunk_size=8 * 1024 * 1024):
        """Generator over a Drive file's bytes, one chunk at a time (never the whole file in memory).
        The request is built here, not in the generator: a download is read once the HTTP request has
        closed its cursor, when the settings can no longer be read."""
        service, _folder_id = self._gw_backup_drive()
        return self._gw_read_chunks(service.files().get_media(fileId=file_id, supportsAllDrives=True), chunk_size)

    @staticmethod
    def _gw_read_chunks(request, chunk_size):
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request, chunksize=chunk_size)
        done = False
        while not done:
            _status, done = downloader.next_chunk()
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()

    @api.model
    def _gw_backup_download(self, file_id, path):
        """Write a Drive file to `path`, chunk by chunk."""
        with open(path, 'wb') as stream:
            for chunk in self._gw_backup_stream(file_id):
                stream.write(chunk)

    @api.model
    def _gw_backup_trash(self, file_id):
        """Send a file of the folder to Drive's bin (recoverable for 30 days)."""
        service, _folder_id = self._gw_backup_drive()
        service.files().update(fileId=file_id, body={'trashed': True}, supportsAllDrives=True).execute()

    @api.model
    def _gw_backup_test(self):
        """Prove the whole path works: upload a tiny file, find it and send it to the bin (deleting it
        for good is only allowed to a Manager of the shared drive). Raises UserError with the reason
        when something does not."""
        service, _folder_id = self._gw_backup_drive()
        with tempfile.NamedTemporaryFile(suffix='.txt') as probe:
            probe.write(b'EMS backups folder test')
            probe.flush()
            try:
                file_id = self._gw_backup_upload(probe.name, name='ems_test_backups_folder.txt')
                service.files().get(fileId=file_id, fields='id', supportsAllDrives=True).execute()
                self._gw_backup_trash(file_id)
            except HttpError as error:
                raise UserError(_("Google Drive refused the test: %(error)s", error=error)) from error
        return True

    def _gw_credentials(self, scopes):
        if not GOOGLE_LIBS_AVAILABLE:
            raise UserError(_(
                "Google API libraries are not installed on the server "
                "(google-api-python-client, google-auth)."))
        raw = self.env.company.sudo().google_ws_sa_json
        if not raw:
            raise UserError(_("The Google Workspace Service Account JSON is not configured."))
        try:
            info = json.loads(raw)
        except Exception:
            raise UserError(_("The Google Workspace Service Account JSON is not valid."))
        return service_account.Credentials.from_service_account_info(info, scopes=scopes)

    # ------------------------------------------------------------------
    # Google Groups (issue #708). Every call to Google about groups goes through
    # '_gw_group_call', the one place the non-production guard lives.
    # ------------------------------------------------------------------
    def _gw_get_group_service(self):
        return build('admin', 'directory_v1', credentials=self._gw_credentials(GW_GROUP_SCOPES), cache_discovery=False)

    @api.model
    def _gw_groups_mode(self):
        """How group calls behave here: 'live' (production), 'test' (outside production, real
        calls limited to test groups and test accounts) or 'simulated' (only logged).

        Production needs both signals: the database declares itself so and the machine is not a
        development one, so a restored production copy is harmless even before devel.sh runs.
        The test mode ignores the integration's dry-run, which on a development database must
        stay on so no real account is ever created or suspended."""
        params = self.env['ir.config_parameter'].sudo()
        production = (params.get_param('ems.environment_type') == 'production'
                      and config.get('ems_server_role') != DEV_SERVER_ROLE)
        if production:
            return 'simulated' if self.env.company.google_ws_dry_run else 'live'
        return 'test' if params.get_param(GW_DEV_LIVE_PARAM) == 'True' else 'simulated'

    @api.model
    def _gw_group_test_refusal(self, group_email, account=None):
        """Why the test mode refuses a call on this group (and account), or False."""
        if not group_email.lower().startswith(GW_TEST_GROUP_PREFIX):
            return _("not a test group: outside production only groups starting with %s are touched",
                     GW_TEST_GROUP_PREFIX)
        if account:
            allowed = self.env['ir.config_parameter'].sudo().get_param(GW_DEV_ACCOUNTS_PARAM) or ''
            if account.lower() not in {address.strip().lower() for address in allowed.split(',')}:
                return _("%s is not in the list of test accounts", account)
        return False

    @api.model
    def _gw_group_call(self, description, group_email, account, request, accepted_statuses=()):
        """Run `request(service)` on one group, honouring the mode. Returns (changed, error):
        `changed` is True when Google made the change (or it is only simulated), False when there
        was nothing to do (`accepted_statuses`) or this group could not be changed, in which case
        `error` says why.

        A refusal about this one group (unknown, not allowed, invalid) is returned so the others
        still go through; any other error is raised, so the job shows as failed."""
        mode = self._gw_groups_mode()
        if mode == 'simulated':
            _logger.info("[GW simulated] %s", description)
            return True, False
        if mode == 'test':
            refusal = self._gw_group_test_refusal(group_email, account)
            if refusal:
                return False, refusal
        try:
            request(self._gw_get_group_service()).execute()
        except HttpError as e:
            status = self._gw_http_status(e)
            if status in accepted_statuses:
                return False, False
            if status in (400, 403, 404):
                _logger.warning("Google Workspace: %s failed: %s", description, e)
                return False, str(e)[:200]
            _logger.exception("Google Workspace: %s failed", description)
            raise
        return True, False

    @api.model
    def _gw_group_add_member(self, group_email, account):
        # 409: already a member.
        return self._gw_group_call(
            f"add {account} to {group_email}", group_email, account,
            lambda service: service.members().insert(
                groupKey=group_email, body={'email': account, 'role': 'MEMBER'}),
            accepted_statuses=(409,))

    @api.model
    def _gw_group_remove_member(self, group_email, account):
        # 404: not a member (an unknown group answers 403).
        return self._gw_group_call(
            f"remove {account} from {group_email}", group_email, account,
            lambda service: service.members().delete(groupKey=group_email, memberKey=account),
            accepted_statuses=(404,))

    @api.model
    def _gw_group_create(self, group_email, name):
        # 409: it exists already, which is what was wanted.
        return self._gw_group_call(
            f"create the group {group_email}", group_email, None,
            lambda service: service.groups().insert(body={'email': group_email, 'name': name}),
            accepted_statuses=(409,))

    @api.model
    def _gw_group_lookup(self, group_email):
        """(state, detail) of a group in Google: 'found', 'missing', 'error', or False when the
        mode is 'simulated' and nothing can be known.

        For a group that does not exist Google answers 403 "Not Authorized", not 404 (checked
        against the real API), so it cannot be told apart from a group this account may not
        manage; creating one that does exist is harmless (409)."""
        mode = self._gw_groups_mode()
        if mode == 'simulated':
            return False, False
        if mode == 'test':
            refusal = self._gw_group_test_refusal(group_email)
            if refusal:
                return 'error', refusal
        try:
            self._gw_get_group_service().groups().get(groupKey=group_email).execute()
        except HttpError as e:
            if self._gw_http_status(e) in (403, 404):
                return 'missing', _("Google answers the same for a group that does not exist and for one "
                                    "this account may not manage.")
            _logger.warning("Google Workspace: could not look up the group %s: %s", group_email, e)
            return 'error', str(e)[:200]
        return 'found', False

    @api.model
    def _gw_user_manages_staff_accounts(self):
        """Whether the current user may act on the staff's Google accounts and groups: the
        buttons' groups only hide them, so each action re-checks it."""
        user = self.env.user
        return (self.env['ems.base'].get_user_is_top_admin()
                or user.has_group('hr.group_hr_user'))

    @api.model
    def _gw_domain(self):
        """The centre's configured Google Workspace domain (res.company.google_ws_domain),
        raising if it hasn't been set - every account/email flow needs a real domain, so
        there's no sensible literal to silently fall back to (data/main ships EMS-generic
        content, not any one centre's own domain)."""
        domain = self.env.company.google_ws_domain
        if not domain:
            raise UserError(_("Google Workspace domain is not configured (Settings > Company)."))
        return domain

    @api.model
    def _gw_schedule_date(self, days):
        """The date, `days` days from today, a scheduled lifecycle step falls due on."""
        return fields.Date.context_today(self) + relativedelta(days=days)

    @api.model
    def _gw_creation_job_running(self, identity_key):
        """True while the account-creation job with this key waits in the queue or runs.

        queue_job's identity_key only deduplicates jobs that are still waiting, not one
        already started, so the "Create Google account" button reads this to stay hidden
        until the job is over (issue #582).
        """
        return bool(self.env['queue.job'].sudo().search_count([
            ('identity_key', '=', identity_key),
            ('state', 'in', ('wait_dependencies', 'pending', 'enqueued', 'started')),
        ], limit=1))

    @api.model
    def _gw_creation_queued_notification(self):
        """What the "Create Google account" button answers once the creation is queued."""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'info',
                'message': _("The Google account is being created. The result will appear "
                             "in the record's history in a few moments."),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model
    def _gw_lock_for_creation(self, record):
        """Lock `record`'s row before any Google call that creates its account (issue #582).

        Two creations for the same person (the header button and the automatic job) used
        to run side by side: both saw no corporate email, the loser got a 409 from Google,
        created the next candidate address and then rolled back on the database, leaving
        an orphan account in Google. With the row locked first, the second one fails here,
        before touching Google, with an error queue_job and Odoo's HTTP layer both retry,
        and the retry finds the address the first one saved. NOWAIT so a retry never sits
        blocked; under REPEATABLE READ a row changed since the snapshot also fails here.
        """
        self.env.cr.execute(SQL(
            "SELECT 1 FROM %s WHERE id = %s FOR UPDATE NOWAIT",
            SQL.identifier(record._table), record.id))
        record.invalidate_recordset()

    @api.model
    def _gw_send_lifecycle_warning(self, record, template_xmlid, recipients,
                                   extra_context=None):
        """Warn `record`'s known addresses that its Google account is about to change.

        Sent to every address given (personal *and* corporate): the corporate mailbox is
        still alive during the grace period and is the one actually read day to day.
        Returns whether an email was actually sent - a record with no address at all only
        gets the chatter note its caller posts.
        """
        addresses = [address for address in recipients if address]
        if not addresses:
            return False
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            _logger.warning("Google Workspace: mail template %s not found", template_xmlid)
            return False
        template.sudo().with_context(
            gw_recipients=','.join(addresses), **(extra_context or {}),
        ).send_mail(record.id, force_send=True)
        return True

    @api.model
    def _gw_reset_password(self, email):
        """Give the Google account `email` a new random password, to be changed at next login,
        and return it. Shared by students (#478) and staff (#595). A refusal from Google is
        raised as a UserError before the caller delivers anything, so the previous credentials
        stay in place."""
        password = self._gw_random_password()
        if self.env.company.google_ws_dry_run:
            _logger.info("[GW dry-run] reset password of %s", email)
            return password
        service = self._gw_get_service()
        try:
            service.users().patch(
                userKey=email,
                body={'password': password, 'changePasswordAtNextLogin': True},
            ).execute()
        except HttpError as e:
            _logger.exception("Could not reset the Google password of %s", email)
            raise UserError(_(
                "Google refused to reset the password of %(email)s. Check that the service "
                "account's admin role has the \"Reset password\" privilege. Error: %(err)s") % {
                    'email': email, 'err': str(e)[:200]}) from e
        return password

    @api.model
    def _gw_sync_account_name(self, record, email, given, family):
        """Copy a name onto the Google account `email` belongs to (issue #542).

        Shared by staff (``hr.employee``) and students (``res.partner``); `record` gets
        the chatter note. Idempotent: patching the same name again is a no-op on
        Google's side. A 403/404 (account deleted, or outside the managed OUs - the
        OU-scoped role answers 403 for both) is reported instead of raised, since a
        retry could never succeed; any other error is raised so the job shows as failed.
        """
        body = {'name': {'givenName': given or '', 'familyName': family or ''}}
        if self._gw_patch_account(record, email, body, _(
                "Google Workspace: the account %s could not be renamed because it "
                "no longer exists or is outside the managed organizational units.") % email):
            record.sudo().message_post(body=_(
                "Google Workspace account %(email)s renamed to %(name)s.") % {
                    'email': email, 'name': record.name})

    @api.model
    def _gw_patch_account(self, record, email, body, unreachable_note):
        """Patch the Google account `email` with `body`; True once Google has it.

        Dry-run only logs it. A 403/404 (account deleted, or outside the managed OUs - the
        OU-scoped role answers 403 for both) posts `unreachable_note` on `record` instead of
        raising, since a retry could never succeed; any other error is raised so the job
        shows as failed.
        """
        if self.env.company.google_ws_dry_run:
            _logger.info("[GW dry-run] patch %s -> %s", email, body)
            return False
        service = self._gw_get_service()
        try:
            service.users().patch(userKey=email, body=body).execute()
        except HttpError as e:
            if self._gw_http_status(e) in (404, 403):
                record.sudo().message_post(body=unreachable_note)
                return False
            _logger.exception("Could not patch Google account %s", email)
            raise
        return True

    @api.model
    def _gw_http_status(self, error):
        """The HTTP status of a Google API error (404, 403...), or None for any other error."""
        return getattr(getattr(error, 'resp', None), 'status', None)

    @api.model
    def _gw_format_phone(self, raw):
        """Return the given phone number in E.164 (+34...) or False."""
        if not raw:
            return False
        if phonenumbers:
            try:
                num = phonenumbers.parse(raw, 'ES')
                if phonenumbers.is_valid_number(num):
                    return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
            except Exception:
                return False
            return False
        return raw
