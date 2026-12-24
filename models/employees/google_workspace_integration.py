# -*- coding: utf-8 -*-
import base64
import logging

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..shared.google_workspace_mixin import (
    GW_DEACTIVATION_DELAY_DAYS,
    HttpError,
)
from .google_workspace_groups import GW_GROUP_SYNC_DELAY

_logger = logging.getLogger(__name__)

# What the screens only show, and only EMS's own code (sudo) writes (issue #1025).
GW_EMS_ONLY_FIELDS = (
    'google_ws_suspended', 'google_ws_deactivation_date', 'google_ws_missing_notice_sent',
    'google_ws_groups_managed', 'google_ws_group_ids', 'google_ws_removed_group_ids',
    'google_ws_taught_department_ids', 'google_credentials_pdf', 'google_credentials_filename')


class HrEmployeeGoogleWorkspace(models.Model):
    # NOTE: we do NOT add 'google.workspace.mixin' to _inherit here. hr.employee
    # (via ems.employee.base) declares role_ids as a Many2many with a manual
    # relation table shared with hr.employee.public; mixing an extra abstract
    # model into hr.employee's inheritance re-triggers that shared-table check
    # and Odoo refuses to load. Instead we reach the shared helpers through
    # self.env['google.workspace.mixin'] (see _gw()).
    _inherit = 'hr.employee'

    # groups=: every field below lives on hr.employee and not on hr.employee.public, so it
    # must be group-restricted or the ORM prefetches it for users who only reach the employee
    # through the public profile (no hr.group_hr_user, e.g. a secretary), and
    # hr.employee.fetch() then raises AccessError over it wherever any employee field is read
    # in Python - see the rule in Odoo's own hr.employee docstring and issue #492. The trio
    # matches employee.py's own fields: base.group_system holds a read ACL on hr.employee, so
    # it never goes through the public profile in the first place.
    google_ws_login = fields.Char(
        string="Suggested Google username", copy=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Preferred username (the part before @domain) tried first when creating the "
             "corporate account. If it is already taken in Google, an alternative is "
             "generated automatically from the name.")
    google_ws_suspended = fields.Boolean(
        string="Google account suspended", default=False, copy=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="True when the employee's Google Workspace account is suspended (former staff).")
    google_ws_manual_email = fields.Boolean(
        string="Assign corporate email manually", copy=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Tick to edit the Work Email by hand instead of letting EMS generate it "
             "when creating the Google account. For exceptional cases only.")
    google_ws_domain = fields.Char(
        related='company_id.google_ws_domain', readonly=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        string="Google Workspace domain")
    google_ws_deactivation_date = fields.Date(
        string="Scheduled Google deactivation", copy=False, readonly=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Date the corporate account is due to be suspended, set when the employee is "
             "archived. Until then the account keeps working; unarchiving cancels it.")
    google_ws_missing_notice_sent = fields.Boolean(
        copy=False, default=False,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Internal flag: a chatter note about missing required data was already "
             "posted, to avoid repeating it on every write.")
    google_ws_state = fields.Selection(
        selection=[
            ('none', 'No Google account'),
            ('manual_pending', 'Waiting for the manual corporate email'),
            ('pending_user', 'Google account without EMS user'),
            ('active', 'Google account active'),
            ('suspended', 'Google account suspended'),
        ],
        string="Google account status", compute='_compute_google_ws_state', store=True,
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="Single source of truth for the header buttons: which Google Workspace "
             "/ EMS user action, if any, applies to this employee right now.")
    google_ws_creation_pending = fields.Boolean(
        string="Google account being created", compute='_compute_google_ws_creation_pending',
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="True while the account-creation job waits in the queue or runs: the "
             "\"Create Google account\" button stays hidden meanwhile.")
    google_signin_missing = fields.Boolean(
        string="Google sign-in not linked", compute='_compute_google_signin_missing',
        groups="base.group_system,hr.group_hr_user,ems.group_teacher",
        help="True when the employee has an active account and an EMS user, but that "
             "user has lost its OAuth data and can no longer sign in with Google.")
    # Issue #595: holds the temporary password, so only the roles that manage the account read
    # it - the field's groups also guard its ir.attachment (res_field) on /web/content.
    google_credentials_pdf = fields.Binary(
        string="Google credentials", attachment=True, copy=False, readonly=True,
        groups="base.group_system,ems.group_academic_admin,hr.group_hr_user",
        help="Latest Google credentials PDF (account creation or password reset).")
    google_credentials_filename = fields.Char(
        copy=False, groups="base.group_system,ems.group_academic_admin,hr.group_hr_user")

    # ------------------------------------------------------------------
    # Compute
    # ------------------------------------------------------------------
    @api.depends('employee_type', 'work_email', 'user_id', 'google_ws_suspended', 'google_ws_manual_email')
    def _compute_google_ws_state(self):
        for employee in self:
            if employee.employee_type not in ('teacher', 'asp'):
                employee.google_ws_state = 'none'
            elif not employee.work_email:
                employee.google_ws_state = 'manual_pending' if employee.google_ws_manual_email else 'none'
            elif employee.google_ws_suspended:
                employee.google_ws_state = 'suspended'
            elif not employee.user_id:
                employee.google_ws_state = 'pending_user'
            else:
                employee.google_ws_state = 'active'

    def _compute_google_ws_creation_pending(self):
        gw = self._gw()
        for employee in self:
            employee.google_ws_creation_pending = bool(employee.id) and gw._gw_creation_job_running(
                employee._gw_create_job_key())

    @api.depends('google_ws_state', 'user_id', 'user_id.oauth_uid')
    def _compute_google_signin_missing(self):
        for employee in self:
            # sudo(): an hr.group_hr_user who is not an Odoo administrator cannot read
            # res.users' OAuth fields, and the header button must still render for them.
            user = employee.user_id.sudo()
            employee.google_signin_missing = bool(
                employee.google_ws_state == 'active' and user and not user.oauth_uid)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _gw(self):
        """Shared Google Workspace helpers (normalize / service / password / phone)."""
        return self.env['google.workspace.mixin']

    def _gw_split_name(self):
        """Split the single ``name`` field into (given name, family names).

        Best-effort heuristic: first token is the given name, the rest are the
        surnames. The suggested login (``google_ws_login``) is the intended
        primary path, so this only feeds the fallback and the Google name.
        """
        self.ensure_one()
        parts = (self.name or '').strip().split()
        if not parts:
            return '', ''
        return parts[0], ' '.join(parts[1:])

    def _gw_login_candidates(self):
        """Ordered list of login prefixes (without domain).

        The suggested login goes first; the rest are generated from the name
        (initial + surnames) with numeric differentiators, since employees have
        no birth date or IDALU to disambiguate.
        """
        self.ensure_one()
        gw = self._gw()
        candidates = []

        # Accept the suggested username with or without domain (keep the local part).
        raw_login = self.google_ws_login or ''
        if '@' in raw_login:
            raw_login = raw_login.split('@', 1)[0]
        suggested = gw._gw_normalize(raw_login)
        if suggested:
            candidates.append(suggested)

        given, family = self._gw_split_name()
        first = gw._gw_normalize(given)
        fam_parts = family.split()
        apellido1 = gw._gw_normalize(fam_parts[0]) if fam_parts else ''
        apellido2 = gw._gw_normalize(fam_parts[1]) if len(fam_parts) > 1 else ''
        ini_nombre = first[0] if first else ''
        ini_ape2 = apellido2[0] if apellido2 else ''

        base1 = '%s%s' % (ini_nombre, apellido1)          # jmorote
        base2 = '%s%s' % (base1, ini_ape2)                # jmorotep
        num_base = base2 if ini_ape2 else base1

        if base1:
            candidates.append(base1)
        if base2 and base2 != base1:
            candidates.append(base2)
        if num_base:
            for i in range(1, 6):
                candidates.append('%s%02d' % (num_base, i))
            nif = ''.join(c for c in (self.sudo().identification_id or '') if c.isdigit())
            if nif:
                candidates.append('%s%s' % (num_base, nif[-2:]))
                candidates.append('%s%s' % (num_base, nif[-4:]))

        # Dedup preserving order
        seen, result = set(), []
        for c in candidates:
            if c and c not in seen:
                seen.add(c)
                result.append(c)
        return result

    def _gw_email_used_in_ems(self, email):
        """True if the email is already assigned to another employee or a student."""
        emp = self.sudo().search_count([
            ('work_email', '=', email), ('id', '!=', self.id),
        ])
        student = self.env['res.partner'].sudo().search_count([
            ('student_email', '=', email),
        ])
        return bool(emp or student)

    def _gw_email_full_candidates(self):
        """Full corporate email candidates (with domain) not yet used in EMS."""
        domain = self._gw()._gw_domain()
        candidates = ['%s@%s' % (p, domain) for p in self._gw_login_candidates()]
        return [e for e in candidates if not self._gw_email_used_in_ems(e)]

    # ------------------------------------------------------------------
    # Readiness checks
    # ------------------------------------------------------------------
    def _gw_missing_fields(self):
        """Return the labels of the required fields that are still empty."""
        self.ensure_one()
        emp = self.sudo()
        required = [
            ('name',          _("Name")),
            ('private_email', _("Personal email")),
        ]
        return [label for fname, label in required if not emp[fname]]

    def _gw_ready(self):
        """True if the employee has all the data required to create the account. Never for a
        vacancy pending identification (issue #584): nobody fills it yet, whatever data it has."""
        self.ensure_one()
        emp = self.sudo()
        return (
            emp.employee_type in ('teacher', 'asp')
            and not emp.work_email
            and not emp.google_ws_manual_email
            and not emp.schedule_import_code
            and not self._gw_missing_fields()
        )

    def _gw_enqueue_if_ready(self):
        """Enqueue the async account creation for staff that are ready.

        Deduplicated via identity_key so repeated writes (autosave) do not
        enqueue several jobs for the same employee.
        """
        if not self.env.company.google_ws_enabled:
            return
        for employee in self:
            if employee._gw_ready():
                employee._gw_enqueue_create()
            else:
                employee._gw_notify_missing_fields()

    def _gw_create_job_key(self):
        """identity_key of the account-creation job, shared by every path that queues it."""
        self.ensure_one()
        return 'gw_emp_create_%s' % self.id

    def _gw_enqueue_create(self):
        """Queue the account creation. The automatic path and the header button both go
        through it, so the same job is never queued twice for one employee (#582)."""
        self.ensure_one()
        self.with_delay(
            identity_key=self._gw_create_job_key(),
            description="Create Google Workspace account: %s" % self.name,
        )._gw_create_account()

    def _gw_notify_missing_fields(self):
        """Post a one-off chatter note when the account cannot be created yet
        because required data is missing, so the reason is not silently lost.

        Deduplicated via ``google_ws_missing_notice_sent``: once posted, it is
        not repeated on further writes while the data is still missing.
        """
        self.ensure_one()
        emp = self.sudo()
        if (emp.employee_type not in ('teacher', 'asp') or emp.work_email
                or emp.google_ws_manual_email or emp.schedule_import_code):
            return
        if emp.google_ws_missing_notice_sent:
            return
        missing = self._gw_missing_fields()
        if not missing:
            return
        self.message_post(body=_(
            "Google Workspace: the corporate account was not created automatically. "
            "Missing required data: %s."
        ) % ", ".join(missing))
        emp.google_ws_missing_notice_sent = True

    def _gw_schedule_deactivation(self):
        """Open the grace period instead of suspending the account right away.

        Called when staff are archived. Sets the due date, warns the employee and posts a
        chatter note; the daily cron does the actual suspension once the date arrives, so
        an employee who comes back within the month never loses anything. An employee
        whose deactivation is already scheduled keeps the original date - re-archiving an
        already-archived record must not push the deadline back.
        """
        if not self.env.company.google_ws_enabled:
            return
        for employee in self.sudo().filtered(
            lambda e: e.employee_type in ('teacher', 'asp') and e.work_email
            and not e.google_ws_suspended and not e.google_ws_deactivation_date
        ):
            due = self._gw()._gw_schedule_date(GW_DEACTIVATION_DELAY_DAYS)
            employee.google_ws_deactivation_date = due
            self._gw()._gw_send_lifecycle_warning(
                employee, 'ems.mail_template_google_deactivation_employee',
                employee._gw_lifecycle_recipients())
            employee.message_post(body=_(
                "Google Workspace: the corporate account %(email)s will be suspended on "
                "%(date)s. Unarchiving this employee before that date cancels it.") % {
                    'email': employee.work_email, 'date': due})

    def _gw_lifecycle_recipients(self):
        """Addresses every account lifecycle email goes to: the personal one and the corporate
        one, which still works during the grace period and is the one read day to day."""
        self.ensure_one()
        employee = self.sudo()
        return [employee.private_email, employee.work_email]

    def _gw_cancel_scheduled_deactivation(self):
        """Call off a pending deactivation (the employee is back before the deadline) and tell
        the employee, who was warned when it was scheduled (issue #728). The email goes out
        before the date is cleared, since it shows the date that no longer applies."""
        for employee in self.sudo().filtered('google_ws_deactivation_date'):
            if self.env.company.google_ws_enabled:
                self._gw()._gw_send_lifecycle_warning(
                    employee, 'ems.mail_template_google_deactivation_cancelled_employee',
                    employee._gw_lifecycle_recipients())
            employee.google_ws_deactivation_date = False
            employee.message_post(body=_(
                "Google Workspace: the scheduled suspension of %s has been cancelled.")
                % employee.work_email)

    def action_cancel_scheduled_deactivation(self):
        """Header button: keep the account even though the employee stays archived."""
        self._gw_check_account_manager()
        self._gw_cancel_scheduled_deactivation()

    @api.model
    def _gw_cron_process_lifecycle(self):
        """Daily cron: suspend the accounts whose grace period has run out.

        Only enqueues the existing suspension job, so a slow or failing Directory API
        call never blocks the cron. Every candidate is archived by definition, hence
        active_test=False.
        """
        if not self.env.company.google_ws_enabled:
            return
        due = self.with_context(active_test=False).search([
            ('active', '=', False),
            ('google_ws_deactivation_date', '<=', fields.Date.context_today(self)),
            ('google_ws_suspended', '=', False),
            ('work_email', '!=', False),
        ])
        due._gw_enqueue_suspend()

    def _gw_enqueue_suspend(self):
        """Enqueue account suspension for staff with a corporate email (deduplicated)."""
        if not self.env.company.google_ws_enabled:
            return
        for employee in self.sudo().filtered(
            lambda e: e.employee_type in ('teacher', 'asp') and e.work_email and not e.google_ws_suspended
        ):
            employee.with_delay(
                identity_key='gw_emp_suspend_%s' % employee.id,
                description="Suspend Google Workspace account: %s" % employee.name,
            )._gw_suspend_account()

    def _gw_enqueue_reactivate(self):
        """Enqueue account reactivation for staff with a corporate email (deduplicated)."""
        if not self.env.company.google_ws_enabled:
            return
        for employee in self.sudo().filtered(
            lambda e: e.employee_type in ('teacher', 'asp') and e.work_email
        ):
            employee.with_delay(
                identity_key='gw_emp_reactivate_%s' % employee.id,
                description="Reactivate Google Workspace account: %s" % employee.name,
            )._gw_reactivate_account()

    def _gw_enqueue_rename(self):
        """Enqueue the Google account name sync for staff with a corporate email
        (deduplicated), so fixing a name in EMS also fixes it in Google (issue #542)."""
        company = self.env.company
        if not company.google_ws_enabled:
            return
        for employee in self.sudo().filtered(
            lambda e: e.employee_type in ('teacher', 'asp') and e.work_email
            and e.work_email.endswith('@%s' % company.google_ws_domain)
        ):
            employee.with_delay(
                identity_key='gw_emp_rename_%s' % employee.id,
                description="Rename Google Workspace account: %s" % employee.name,
            )._gw_rename_account()

    # ------------------------------------------------------------------
    # Main action (manual button) and the creation itself (queue_job target)
    # ------------------------------------------------------------------
    def _gw_request_account(self):
        """"Create Google account" header button.

        An employee ready for it gets the same queued job as the automatic creation instead
        of a direct call: both used to run side by side and create two accounts (#582).
        Anything else (missing data, an existing corporate or non-corporate email) keeps
        the direct call, which explains itself or adopts the address without calling Google.
        """
        self.ensure_one()
        if self.env.company.google_ws_enabled and self._gw_ready():
            self._gw_enqueue_create()
            return self._gw()._gw_creation_queued_notification()
        self._gw_create_account()

    def _gw_create_account(self):
        """Create the employee's Google Workspace account and deliver credentials.

        Idempotent: does nothing if the employee already has a corporate email.
        """
        self.ensure_one()
        company = self.env.company
        if not company.google_ws_enabled:
            return
        if self.employee_type not in ('teacher', 'asp'):
            return

        self._gw()._gw_lock_for_creation(self)
        emp = self.sudo()
        domain = self._gw()._gw_domain()

        # Already has a work email: adopt if corporate, warn otherwise.
        if emp.work_email:
            if emp.work_email.endswith('@%s' % domain):
                # Corporate account already exists / is managed (manual email,
                # pre-integration staff): make sure the EMS user exists too.
                emp._gw_link_ems_user()
                return
            self.message_post(body=_(
                "Google Workspace: the employee already has a non-corporate work email "
                "(%s); the corporate account was NOT created to avoid overwriting it.")
                % emp.work_email)
            return

        if emp.schedule_import_code:
            raise UserError(_(
                "%s is a vacancy pending identification. Switch it to a named teacher, with their "
                "personal email, and the Google account will be created.") % self.name)

        missing = self._gw_missing_fields()
        if missing:
            raise UserError(_(
                "Cannot create the Google Workspace account for %(name)s.\n"
                "The following required data is missing: %(fields)s."
            ) % {'name': self.name, 'fields': ", ".join(missing)})

        gw = self._gw()
        dry_run = company.google_ws_dry_run
        service = None if dry_run else gw._gw_get_service()

        candidates = self._gw_email_full_candidates()
        if not candidates:
            self.message_post(body=_("Google Workspace: could not generate a free email address."))
            return

        password = gw._gw_random_password()
        ou = company.google_ws_ou_asp if emp.employee_type == 'asp' else company.google_ws_ou_teacher

        given, family = self._gw_split_name()
        base_body = {
            'name': {'givenName': given or '', 'familyName': family or ''},
            'password': password,
            'changePasswordAtNextLogin': True,
            'orgUnitPath': ou,
        }
        recovery_email = emp.private_email or False
        if recovery_email:
            base_body['recoveryEmail'] = recovery_email
        recovery_phone = gw._gw_format_phone(emp.mobile_phone or emp.private_phone)
        if recovery_phone:
            base_body['recoveryPhone'] = recovery_phone

        email, google_id, recovered = None, False, False
        if dry_run:
            email = candidates[0]
            _logger.info("[GW dry-run] users().insert payload: %s",
                         dict(base_body, primaryEmail=email, password='***'))
        else:
            email, google_id, recovered = self._gw_insert_account(service, base_body, candidates)
            if not email:
                self.message_post(body=_(
                    "Google Workspace: all candidate emails already exist in Google."))
                self.env.user._ems_reload_request(self)
                return

        # Someone has already signed in to it: they have a password that works.
        in_use = bool(recovered) and not recovered.get('lastLoginTime', '').startswith('1970-')
        if recovered and not in_use:
            # Nobody got (or kept) the password of the attempt that created it.
            password = gw._gw_reset_password(email)

        # Save the corporate email on the employee
        # A brand-new account: EMS keeps its Google groups from now on (issue #708).
        emp.write({'work_email': email, 'google_ws_missing_notice_sent': False,
                   'google_ws_groups_managed': not in_use, 'google_ws_group_ids': [(5, 0, 0)],
                   'google_ws_removed_group_ids': [(5, 0, 0)]})

        # Create the EMS user (login = corporate email, Google sign-in pre-linked)
        self._ems_create_user(google_id=google_id)

        if in_use:
            self.message_post(body=_(
                "Google Workspace: the account %s already existed for this person and has been "
                "linked to them. Its password was not changed.") % email)
        else:
            # Deliver credentials: PDF attachment (always) + email (if personal email exists)
            pdf_saved, emailed = self._gw_deliver_credentials(email, password)
            action_msg = (_("Google Workspace account recovered from an earlier attempt: "
                            "%(email)s (OU %(ou)s)%(dry)s. %(pdf)s%(mail)s.") if recovered
                          else _("Google Workspace account created: %(email)s (OU %(ou)s)%(dry)s. "
                                 "%(pdf)s%(mail)s."))
            self.message_post(body=action_msg % {
                'email': email,
                'ou': ou,
                'dry': _(" [dry-run]") if dry_run else '',
                **self._gw_delivery_note(pdf_saved, emailed),
            })
        emp._gw_enqueue_groups(GW_GROUP_SYNC_DELAY)
        # Created in the background: an open form would not show the new address (issue #876).
        self.env.user._ems_reload_request(self)

    def _gw_insert_account(self, service, base_body, candidates):
        """Create the Google account on the first candidate address that is free, or find this
        employee's own account on a taken one (issue #876).

        Existence is resolved on insert() via the 409 conflict (the suggested login falls back
        to the generated candidates when it is already taken). Returns (email, Google id,
        recovered account data or False); the email is None when every candidate is someone else's.
        """
        self.ensure_one()
        ou = base_body['orgUnitPath']
        for candidate in candidates:
            try:
                created = service.users().insert(body=dict(base_body, primaryEmail=candidate)).execute()
                return candidate, created.get('id'), False
            except HttpError as e:
                status = self._gw()._gw_http_status(e)
                if status == 409:
                    account = self._gw_own_account(service, candidate, ou)
                    if account:
                        return candidate, account.get('id'), account
                    continue
                _logger.exception("Google Workspace account creation failed for %s", self.name)
                if status == 403:
                    raise UserError(_(
                        "Google Workspace: not authorized to create accounts in OU "
                        "%(ou)s. The service account's custom admin role must be "
                        "granted access to this Organizational Unit in Google Admin."
                    ) % {'ou': ou}) from e
                raise
        return None, False, False

    def _gw_own_account(self, service, email, ou):
        """The Google account `email` when it is this employee's, else False.

        Google keeps an account even when the transaction that created it is rolled back (a
        failed or retried job), leaving EMS without the address (issue #876). It is theirs when
        it sits in the organizational unit EMS creates them in and recovers through their own
        personal email. An account outside the managed units answers 403.
        """
        self.ensure_one()
        try:
            account = service.users().get(userKey=email).execute()
        except HttpError as e:
            if self._gw()._gw_http_status(e) in (403, 404):
                return False
            raise
        personal_email = (self.sudo().private_email or '').strip().lower()
        if (personal_email
                and (account.get('recoveryEmail') or '').lower() == personal_email
                and account.get('orgUnitPath') == ou
                and account.get('primaryEmail') == email):
            return account
        return False

    def _gw_delivery_note(self, pdf_saved, emailed):
        """The 'pdf'/'mail' parts of the chatter note that follows a credentials delivery."""
        return {
            'pdf': _("Credentials PDF saved on the employee form")
                   if pdf_saved else _("Credentials PDF could NOT be generated (see logs)"),
            'mail': _("; sent by email to %s") % self.sudo().private_email
                    if emailed else _("; no personal email on file"),
        }

    def action_reset_google_password(self):
        """Give the employee's Google account a new random password and deliver it like a new
        account's (issue #595). Same groups as every other Google action on the form: the
        button's groups only hide it, so they are re-checked here."""
        self.ensure_one()
        if not self._gw()._gw_user_manages_staff_accounts():
            raise AccessError(_("You are not allowed to reset Google passwords of the staff."))
        if self.sudo().google_ws_state not in ('active', 'pending_user'):
            raise UserError(_("%s has no active Google account.") % self.name)
        company = self.env.company
        if not company.google_ws_enabled:
            raise UserError(_("The Google Workspace integration is not enabled."))

        email = self.sudo().work_email
        password = self._gw()._gw_reset_password(email)
        pdf_saved, emailed = self._gw_deliver_credentials(email, password, reset=True)
        self.sudo().message_post(body=_(
            "Google Workspace password reset: %(email)s%(dry)s. %(pdf)s%(mail)s.") % {
                'email': email,
                'dry': _(" [dry-run]") if company.google_ws_dry_run else '',
                **self._gw_delivery_note(pdf_saved, emailed),
        })

    def _gw_deliver_credentials(self, email, password, reset=False):
        """Generate the credentials PDF (always) and email the credentials (if any address).

        The email is the welcome one for a new account, or the password reset one when
        `reset` is set (issue #728).

        The PDF replaces the previous one in google_credentials_pdf: an older one holds a
        password that no longer works. Returns (pdf_saved, emailed).
        """
        self.ensure_one()
        pdf_saved = False
        # 1) PDF -> google_credentials_pdf on the employee record
        try:
            pdf, _ct = self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                'ems.report_google_credentials_employee', [self.id],
                data={'gw_email': email, 'gw_password': password},
            )
            self.sudo().write({
                'google_credentials_pdf': base64.b64encode(pdf),
                'google_credentials_filename': f'Credencials_Google_{self.id}.pdf',
            })
            pdf_saved = True
        except Exception:
            _logger.exception("Could not generate Google credentials PDF for %s", self.name)

        # 2) Credentials email to the personal address (if any)
        emailed = False
        recovery_email = self.sudo().private_email
        if recovery_email:
            template = self.env.ref(
                'ems.mail_template_google_password_reset_employee' if reset
                else 'ems.mail_template_google_welcome_employee', raise_if_not_found=False)
            if template:
                template.sudo().with_context(
                    gw_email=email, gw_password=password,
                ).send_mail(self.id, force_send=True)
                emailed = True
        return pdf_saved, emailed

    @api.model
    def _ems_adopt_loose_credentials_pdfs(self):
        """Issue #595 migration: before google_credentials_pdf existed, each credentials PDF was a
        loose ir.attachment on the employee, shown nowhere and readable by anyone reading the
        employee. Moves each employee's latest one into the field and deletes them all."""
        Attachment = self.env['ir.attachment'].sudo()
        loose = Attachment.search([
            ('res_model', '=', 'hr.employee'), ('res_field', '=', False),
            ('name', '=like', 'Credencials_Google_%.pdf'),
        ], order='create_date desc, id desc')
        employees = self.sudo().with_context(active_test=False).browse(set(loose.mapped('res_id'))).exists()
        adopted = 0
        for employee in employees:
            latest = loose.filtered(lambda attachment: attachment.res_id == employee.id)[:1]
            # A file missing from the filestore (a database restored without it) has nothing to move.
            if latest.datas:
                employee.write({'google_credentials_pdf': latest.datas, 'google_credentials_filename': latest.name})
                adopted += 1
        loose.unlink()
        _logger.info("Issue #595: moved the credentials PDF of %d employees into the protected field.", adopted)

    # ------------------------------------------------------------------
    # EMS user (res.users)
    # ------------------------------------------------------------------
    def _gw_link_ems_user(self):
        """Link (or create) the EMS user for an employee whose corporate Google
        account already exists but has no ``res.users`` linked yet (state
        ``pending_user``: data adopted from before the integration, or an
        incomplete migration). Does not touch the Google Workspace account -
        no Google API call. Idempotent.
        """
        self.ensure_one()
        if self.employee_type not in ('teacher', 'asp') or not self.work_email:
            return
        self._ems_create_user(google_id=self._gw_google_user_id())

    def _gw_relink_signin(self):
        """Repair "Sign in with Google" for a user that lost its OAuth data.

        auth_oauth matches an incoming login only by (oauth_uid,
        oauth_provider_id), and its signup fallback fails on an existing login,
        so a user whose OAuth fields were emptied gets a plain "Access Denied"
        with no way back through the UI. This resolves the Google id again and
        hands it to the same res.users._ems_link_google_signin() the creation paths use.

        Never overwrites an existing link (the button is hidden then) and never
        touches the Google Workspace account itself.
        """
        self.ensure_one()
        if not self.google_signin_missing:
            return False
        user = self.sudo().user_id
        google_id = self._gw_google_user_id(raise_on_error=True)
        if not user._ems_link_google_signin(google_id):
            provider = self.env.ref('auth_oauth.provider_google', raise_if_not_found=False)
            owner = self.env['res.users'].sudo().with_context(active_test=False).search([
                ('oauth_provider_id', '=', provider.id),
                ('oauth_uid', '=', str(google_id)),
            ], limit=1) if provider else False
            if owner:
                raise UserError(_(
                    "The Google account of %(employee)s is already linked to the EMS "
                    "user %(login)s. Clear the Google sign-in on that user first, then "
                    "try again."
                ) % {'employee': self.name, 'login': owner.login})
            raise UserError(_(
                "Google sign-in could not be linked. Check that the "
                "\"Google OAuth2\" provider exists and is enabled."))
        self.message_post(body=_(
            "Sign in with Google re-linked for %s.") % user.login)
        return False

    def _gw_google_user_id(self, raise_on_error=False):
        """Numeric Google user id of ``work_email`` via the Directory API.

        Returns False when it cannot be resolved (dry-run, API error, libs
        missing): the EMS user is then created without the OAuth pre-link.
        Note that the OU-scoped admin role answers 403 - not 404 - for unknown
        users, so errors are swallowed here, never re-raised.

        ``raise_on_error`` flips that for the callers a person is waiting on
        (action_relink_google_signin): a button that reports nothing when it
        fails is worse than an error message. The automatic paths (account
        creation, queue jobs) keep the silent default.
        """
        self.ensure_one()
        emp = self.sudo()
        if not emp.work_email or self.env.company.google_ws_dry_run:
            if raise_on_error:
                raise UserError(_(
                    "The Google user id cannot be resolved: this environment runs the "
                    "Google Workspace integration in dry-run mode (Settings > Company)."
                ) if self.env.company.google_ws_dry_run else _(
                    "This employee has no corporate email address."))
            return False
        try:
            service = self._gw()._gw_get_service()
            info = service.users().get(userKey=emp.work_email).execute()
            google_id = info.get('id') or False
        except Exception:
            _logger.warning(
                "Google Workspace: could not resolve the Google user id for %s",
                emp.work_email, exc_info=True)
            if raise_on_error:
                # 403, not 404, is what an out-of-scope account answers, so "missing"
                # and "outside the managed OUs" cannot be told apart from the response.
                raise UserError(_(
                    "Google did not return a user id for %s. The account may not exist, "
                    "or it may live outside the organizational units this service "
                    "account is allowed to read. Check the server log for the exact "
                    "Google error."
                ) % emp.work_email)
            return False
        if not google_id and raise_on_error:
            raise UserError(_("Google returned no user id for %s.") % emp.work_email)
        return google_id

    def _ems_user_groups(self):
        """Security groups granted to the auto-created EMS user.

        ems.group_teacher does not imply base.group_user, so the internal-user
        group is always granted explicitly. ASP staff only become internal
        users; their department groups arrive later via roles/job
        (_sync_security_groups).
        """
        self.ensure_one()
        groups = self.env.ref('base.group_user')
        if self.sudo().employee_type == 'teacher':
            groups |= self.env.ref('ems.group_teacher')
        return groups

    def _ems_create_user(self, google_id=False):
        """Create (or re-link) the employee's EMS user for the corporate account.

        Called right after the Google Workspace account exists so staff can log
        into EMS with "Sign in with Google" (no password/invitation email is
        sent). Idempotent. Returns the linked res.users record (empty recordset
        when not applicable).
        """
        self.ensure_one()
        emp = self.sudo()
        Users = self.env['res.users'].sudo()
        domain = self._gw()._gw_domain()
        if (emp.employee_type not in ('teacher', 'asp') or not emp.work_email
                or not emp.work_email.endswith('@%s' % domain)):
            return Users

        if emp.user_id:
            # Already linked: only backfill the Google sign-in if missing.
            emp.user_id._ems_link_google_signin(google_id)
            return emp.user_id

        login = emp.work_email.lower()
        user = Users.with_context(active_test=False).search(
            [('login', 'in', [emp.work_email, login])], limit=1)
        if user:
            if self.sudo().with_context(active_test=False).search_count(
                    [('user_id', '=', user.id), ('id', '!=', emp.id)]):
                self.message_post(body=_(
                    "EMS user not linked: %s already belongs to another employee.")
                    % user.login)
                return Users
            vals = {}
            if not user.active:
                vals['active'] = True
            # Keep login/email aligned with the corporate address so the
            # work_email stored compute (work_contact_id.email) survives the link.
            if user.login != login:
                vals['login'] = login
            if user.email != emp.work_email:
                vals['email'] = emp.work_email
            missing_groups = self._ems_user_groups() - user.groups_id
            if missing_groups:
                vals['groups_id'] = [(4, group.id) for group in missing_groups]
            if vals:
                user.write(vals)
            created = False
        else:
            given, family = self._gw_split_name()
            user = Users.with_context(no_reset_password=True).create({
                'login': login,
                # email is load-bearing: linking user_id swaps work_contact_id
                # to the user's partner and work_email recomputes from its email.
                'email': emp.work_email,
                'firstname': given or emp.name,
                'lastname': family or False,
                'mobile': emp.mobile_phone or emp.private_phone or False,
                'tz': emp.tz or self.env.user.tz or False,
                'company_id': emp.company_id.id,
                'company_ids': [(4, emp.company_id.id)],
                'groups_id': [(6, 0, self._ems_user_groups().ids)],
                'image_1920': emp.image_1920,
            })
            created = True

        signin_linked = user._ems_link_google_signin(google_id)
        # Linking the user also grants what the employee's roles and job position carry.
        emp.write({'user_id': user.id})
        action_msg = (_("EMS user created: %s.") if created
                      else _("EMS user re-linked: %s.")) % user.login
        signin_msg = (_("Sign in with Google is pre-linked.") if signin_linked
                      else _("Sign in with Google is not pre-linked (Google user id unavailable)."))
        self.message_post(body=f"{action_msg} {signin_msg}")
        self._ems_confirm_identity()
        return user

    def _ems_sync_user_active(self, active):
        """Mirror the employee's active flag on the linked EMS user.

        Synchronous and independent of google_ws_enabled: a former employee
        must lose EMS access immediately even when the Google integration is
        disabled or the job queue is down.
        """
        for employee in self.sudo():
            user = employee.user_id
            if (employee.employee_type not in ('teacher', 'asp') or not user
                    or user.id == SUPERUSER_ID or user == self.env.user
                    or user.active == active):
                continue
            user.sudo().write({'active': active})

    # ------------------------------------------------------------------
    # Deactivation / reactivation (former staff)
    # ------------------------------------------------------------------
    def _gw_suspend_account(self):
        """Suspend the employee's Google account and move it to the suspended OU.

        Triggered when an employee is archived. Idempotent.
        """
        self.ensure_one()
        company = self.env.company
        if not company.google_ws_enabled:
            return
        emp = self.sudo()
        if emp.employee_type not in ('teacher', 'asp') or not emp.work_email:
            return
        if emp.google_ws_suspended:
            return

        ou = company.google_ws_ou_staff_suspended or '/claustro/bajas'
        if company.google_ws_dry_run:
            _logger.info("[GW dry-run] suspend %s -> suspended=True, OU=%s", emp.work_email, ou)
        else:
            service = self._gw()._gw_get_service()
            try:
                service.users().patch(
                    userKey=emp.work_email,
                    body={'suspended': True, 'orgUnitPath': ou},
                ).execute()
            except HttpError as e:
                status = self._gw()._gw_http_status(e)
                if status in (404, 403):
                    # Account no longer exists in Google: nothing to suspend.
                    emp.write({'google_ws_suspended': True,
                               'google_ws_deactivation_date': False})
                    emp._gw_enqueue_groups()
                    self.message_post(body=_(
                        "Google Workspace: account %s no longer exists; marked as suspended.")
                        % emp.work_email)
                    return
                _logger.exception("Could not suspend Google account for %s", self.name)
                self.message_post(body=_(
                    "Google Workspace: could not suspend %(email)s. Check that the OU "
                    "%(ou)s exists in Admin. Error: %(err)s") % {
                        'email': emp.work_email, 'ou': ou, 'err': str(e)[:200]})
                raise

        emp.write({'google_ws_suspended': True, 'google_ws_deactivation_date': False})
        self.message_post(body=_(
            "Google Workspace account suspended: %(email)s (moved to OU %(ou)s)%(dry)s.") % {
                'email': emp.work_email, 'ou': ou,
                'dry': _(" [dry-run]") if company.google_ws_dry_run else ''})
        emp._gw_enqueue_groups()

    def _gw_reactivate_account(self):
        """Reactivate a suspended account; if it was deleted in Admin, recreate it.

        Triggered when a former employee is unarchived. Idempotent. Only an account that was
        really suspended gets the reactivation email: one still in its grace period was never
        touched, and its employee already got the cancellation email.
        """
        self.ensure_one()
        company = self.env.company
        if not company.google_ws_enabled:
            return
        emp = self.sudo()
        if emp.employee_type not in ('teacher', 'asp') or not emp.work_email:
            return

        ou = company.google_ws_ou_asp if emp.employee_type == 'asp' else company.google_ws_ou_teacher
        if company.google_ws_dry_run:
            _logger.info("[GW dry-run] reactivate %s -> suspended=False, OU=%s", emp.work_email, ou)
            was_suspended = emp.google_ws_suspended
            emp.google_ws_suspended = False
            self.message_post(body=_(
                "Google Workspace account reactivated: %s [dry-run].") % emp.work_email)
            self._gw_notify_reactivated(was_suspended)
            emp._gw_enqueue_groups()
            return

        service = self._gw()._gw_get_service()
        try:
            service.users().patch(
                userKey=emp.work_email,
                body={'suspended': False, 'orgUnitPath': ou},
            ).execute()
        except HttpError as e:
            status = self._gw()._gw_http_status(e)
            if status in (404, 403):
                # The account was deleted in Admin: recreate it from scratch.
                self.message_post(body=_(
                    "Google Workspace: account %s no longer exists; recreating it.")
                    % emp.work_email)
                emp.write({'work_email': False, 'google_ws_suspended': False})
                self._gw_create_account()
                return
            _logger.exception("Could not reactivate Google account for %s", self.name)
            raise

        was_suspended = emp.google_ws_suspended
        emp.write({'google_ws_suspended': False, 'google_ws_deactivation_date': False})
        self.message_post(body=_(
            "Google Workspace account reactivated: %(email)s (moved to OU %(ou)s).") % {
                'email': emp.work_email, 'ou': ou})
        self._gw_notify_reactivated(was_suspended)
        emp._gw_enqueue_groups()

    def _gw_notify_reactivated(self, was_suspended):
        """Tell the employee their suspended account works again (issue #728)."""
        if was_suspended:
            self._gw()._gw_send_lifecycle_warning(
                self.sudo(), 'ems.mail_template_google_reactivated_employee',
                self._gw_lifecycle_recipients())

    def _gw_rename_account(self):
        """Copy the employee's current name onto their Google account.

        Triggered when the name changes. Suspended accounts are renamed too, so a
        reactivated account comes back with the right name.
        """
        self.ensure_one()
        if not self.env.company.google_ws_enabled:
            return
        emp = self.sudo()
        if emp.employee_type not in ('teacher', 'asp') or not emp.work_email:
            return
        self._gw()._gw_sync_account_name(emp, emp.work_email, *self._gw_split_name())

    # ------------------------------------------------------------------
    # Actions (public: the buttons' groups only hide them, so each one re-checks the caller;
    # EMS's own code calls the private methods)
    # ------------------------------------------------------------------
    def action_create_google_account(self):
        """"Create Google account" button."""
        self._gw_check_account_manager()
        return self._gw_request_account()

    def action_create_ems_user(self):
        """"Create EMS User" button."""
        self._gw_check_account_manager()
        return self._gw_link_ems_user()

    def action_relink_google_signin(self):
        """"Re-link Google sign-in" button."""
        self._gw_check_account_manager()
        return self._gw_relink_signin()

    def action_suspend_google_account(self):
        """"Suspend Google account" button."""
        self._gw_check_account_manager()
        return self._gw_suspend_account()

    def action_reactivate_google_account(self):
        """"Reactivate Google account" button."""
        self._gw_check_account_manager()
        return self._gw_reactivate_account()

    def action_sync_google_account_name(self):
        """Copy the employee's name onto their Google account now."""
        self._gw_check_account_manager()
        return self._gw_rename_account()

    # ------------------------------------------------------------------
    # Guard
    # ------------------------------------------------------------------
    def _gw_check_account_manager(self):
        if not (self.env.su or self._gw()._gw_user_manages_staff_accounts()):
            raise AccessError(_("You are not allowed to manage the Google accounts of the staff."))

    def _gw_check_ems_only_fields(self, vals):
        """Refuses a change of GW_EMS_ONLY_FIELDS, or of the computed account status, by anything
        but sudo code. Writing back what a plain field already holds changes nothing."""
        if self.env.su:
            return
        for name in GW_EMS_ONLY_FIELDS + ('google_ws_state',):
            if name not in vals:
                continue
            field = self._fields[name]
            if not self:  # create: nothing is stored yet, only an empty value is harmless
                if not vals[name]:
                    continue
            elif field.type != 'many2many' and all(
                    field.convert_to_cache(employee[name], employee) == field.convert_to_cache(vals[name], employee)
                    for employee in self.sudo()):
                continue
            self._gw_refuse_ems_only_change()

    def _gw_refuse_ems_only_change(self):
        raise AccessError(_("The state of an employee's Google account is only changed by EMS itself."))

    # ------------------------------------------------------------------
    # CRUD overrides (triggers)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self.browse()._gw_check_ems_only_fields(vals)
        employees = super().create(vals_list)
        # Checked on the created records, so a `default_*` context key cannot slip a value in.
        # Not the notice flag: creating an employee can raise it on its own.
        if not self.env.su and any(employee[name] for employee in employees.sudo()
                                   for name in GW_EMS_ONLY_FIELDS if name != 'google_ws_missing_notice_sent'):
            self._gw_refuse_ems_only_change()
        employees._gw_enqueue_if_ready()
        return employees

    def write(self, vals):
        self._gw_check_ems_only_fields(vals)
        res = super().write(vals)
        self._gw_enqueue_if_ready()
        if 'name' in vals:
            self._gw_enqueue_rename()
        if 'active' in vals:
            if vals.get('active'):
                # Back before the deadline: nothing was ever changed in Google, so the
                # pending schedule is simply called off. An account already suspended
                # (the cron got there first) still needs reactivating.
                self._gw_cancel_scheduled_deactivation()
                self._gw_enqueue_reactivate()
            else:
                self._gw_schedule_deactivation()
            self._ems_sync_user_active(bool(vals.get('active')))
        return res

    def unlink(self):
        # Hard deletion bypasses write() (no 'active' flip), so the Google account
        # would otherwise stay active forever. Suspend synchronously (not queued)
        # since the employee record - and its work_email - won't exist anymore
        # once this method returns.
        if self.env.company.google_ws_enabled:
            for employee in self.filtered(
                lambda e: e.employee_type in ('teacher', 'asp')
                and e.work_email and not e.google_ws_suspended
            ):
                try:
                    employee._gw_suspend_account()
                    # Now, not queued, for the same reason (issue #708).
                    employee._gw_apply_groups()
                except Exception:
                    _logger.exception(
                        "Could not suspend Google Workspace account for %s before deletion",
                        employee.name)
        # The linked EMS user must not stay active once its employee is gone.
        self._ems_sync_user_active(False)
        return super().unlink()
