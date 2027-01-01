# -*- coding: utf-8 -*-

import calendar
import json
import logging
from datetime import date, timedelta

import psycopg2
from markupsafe import Markup
from psycopg2 import sql
from pytz import UTC

from odoo.tools import config, email_normalize, file_open, format_datetime, mute_logger
from odoo import _, api, fields, models
from odoo.addons.base.models.res_partner import _lang_get
from odoo.exceptions import UserError, ValidationError
from cryptography.fernet import Fernet

from ..shared import backup_crypto, base
from .mail_guard import DEV_SERVER_ROLE

_logger = logging.getLogger(__name__)

# The centre's language when nobody has chosen another one (issue #746).
DEFAULT_CENTRE_LANG = 'ca_ES'

MONTHS = [
    ('1', 'January'), ('2', 'February'), ('3', 'March'), ('4', 'April'), ('5', 'May'), ('6', 'June'),
    ('7', 'July'), ('8', 'August'), ('9', 'September'), ('10', 'October'), ('11', 'November'),
    ('12', 'December'),
]

# Issue #597: the style sheet that comes with EMS, used while a company has none of its own.
CUSTOM_STYLE_SHEET = 'ems/static/src/custom_style/institute.css'


class ems_company(models.Model):
    _inherit = 'res.company'

	# NOTE: If created within settings, setting up a zero value erases the entry and the default value is used. 
    #		Using this approach, the delay can be zero (useful for testing purposes on a devel environment).
    #       Also, string and help values are only defined within the settings form. 
    attendance_issue_status_delay = fields.Integer(default=15)
    attendance_issue_tutor_default = fields.Float(default=21.0)
    # Off: only a tutor's justification (ems.attendance_justification) marks a line as justified,
    # the roll-call can't (issue #587). Read through ems.attendance_status.roll_call_selectable.
    attendance_manual_justified = fields.Boolean(default=False)
    strike_escalation_threshold = fields.Integer(default=3)
    # Issue #800: a student walkout call's calendar. Issue #839: the delegate chooses how long the group
    # votes between these two limits, and the joining gets the rest, at least its own minimum; the Head of
    # Studies gets the minute this long before the walkout. Each call keeps the notice, the count and the
    # dates it was opened with.
    # Issue #828: how all those hours are counted (ems.student_walkout._ems_plan). The defaults of the
    # count keep the count of an installation upgrading into this version (real hours from when the
    # group receives the email, days without class not counted); a new installation counts from the
    # proposal, set by post_init_hook (see __init__.py).
    walkout_vote_min_hours = fields.Integer(string="Student walkout group vote, at least (hours)", default=1)
    walkout_vote_max_hours = fields.Integer(string="Student walkout group vote, at most (hours)", default=24)
    walkout_join_min_hours = fields.Integer(string="Student walkout joining, at least (hours)", default=24)
    walkout_notice_hours = fields.Integer(string="Student walkout notice (hours)", default=48)
    walkout_max_advance_days = fields.Integer(string="Student walkout maximum advance (school days)", default=10)
    walkout_hours_kind = fields.Selection(string="Student walkout kind of hours", selection=[
        ('real', "Real hours"),
        ('school', "School hours"),
    ], default='real', required=True)
    walkout_count_from = fields.Selection(string="Student walkout count starts", selection=[
        ('proposal', "From the moment of the proposal"),
        ('email', "When the group receives the email within its schedule"),
    ], default='email', required=True)
    walkout_count_days_off = fields.Boolean(string="Student walkout counts the days without class", default=False)
    # Issue #463: the levels whose students store their phones in the phone closet. Empty = nobody does.
    # Everything about phone storage (the roll-call button, the "does not bring a phone" declaration)
    # follows this one list.
    phone_storage_level_ids = fields.Many2many(
        string="Levels that store their phones", comodel_name='ems.level',
        relation='res_company_phone_storage_level_rel', column1='company_id', column2='level_id',
        help="The students of these levels store their phones in the phone closet at the start of the day, "
             "and are asked for the declaration of not bringing a phone. Leave it empty to turn it off.")
    # Minutes; 0 disables the possible-duplicate warning (ems.strike.get_duplicate_warning).
    strike_duplicate_window = fields.Integer(default=1)
    # NOTE: defaults to 'all' so an installation upgrading into this version keeps today's
    # always-notify-the-family behaviour unchanged. A brand-new installation starts on the
    # stricter 'kicked_out' instead, set by post_init_hook (see __init__.py).
    strike_family_notification_mode = fields.Selection(
        selection=[
            ('all', 'All strikes'),
            ('kicked_out', 'Kicked out only'),
        ],
        default='all', required=True,
    )
    auto_checkin_mode = fields.Selection(
        selection=[
            ('disabled', 'Disabled'),
            ('first',    'First (first scheduled working hour)'),
            ('start',    'Start (start of the current attendance scheduled session)'),
            ('current',  'Current (current time)'),
        ],
        default='disabled',
    )
    auto_checkout_mode = fields.Selection(
        selection=[('native', 'Native (after maximum hours)'), ('ems', 'EMS (at last scheduled hour)')],
        default='native',
    )
    auto_checkout_time = fields.Float(default=1.0)
    auto_checkout_retry_until = fields.Float(default=6.0)
    # Issue #543: off, a Head of Studies only sees the attendance of their own branch. Some
    # centres need them all to know at any time who is in: on, they read everybody's (they still
    # only correct their own branch's). Drives a record rule - see _sync_hos_all_attendances_rule.
    ems_hos_all_attendances = fields.Boolean(string="Heads of Studies see everybody's attendance", default=False)

    limesurvey_api = fields.Char()
    limesurvey_usr = fields.Char()    
    limesurvey_pwd = fields.Char(compute='_compute_limesurvey_pwd', inverse='_inverse_limesurvey_pwd', store=False)
    limesurvey_pwd_encrypted = fields.Char(copy=False)
    limesurvey_gid = fields.Integer(default=1)

    ems_full_day_hours = fields.Float(default=7.5)
    ems_health_allowance_hours = fields.Float(default=15.0)
    ems_absence_document_reminder_days = fields.Integer(
        string="Absence reminder (days)", default=1)
    ems_absence_document_escalation_days = fields.Integer(
        string="Absence report (days)", default=3)
    # Issue #819: how long before an absence starts the Department Chief and the Seminar Chief of
    # the employee's department are warned. Zero switches the warning off.
    ems_absence_warning_hours = fields.Float(
        string="Absence warning (hours)", default=2.0)
    # Issue #696: the areas (top-level departments) whose teachers go through the detected
    # absences circuit: missing check-ins become detected absences, and every detected absence
    # (also the ones entered by hand) reminds the teacher to request it. Empty, the circuit is off.
    ems_absence_circuit_area_ids = fields.Many2many(
        string="Detected absences: areas", comodel_name="hr.department",
        relation="ems_company_absence_circuit_area_rel", column1="company_id", column2="department_id",
        domain=[('parent_id', '=', False)])
    # Issue #679: which timetable changes the guard duty board may propose when a teacher is away
    # (see ems.course._enabled_absence_changes). All off unless the centre opts in.
    ems_absence_change_late_entry = fields.Boolean(string="Groups may come in later", default=False)
    ems_absence_change_early_leave = fields.Boolean(string="Groups may leave earlier", default=False)
    ems_absence_change_long_break = fields.Boolean(string="Groups may have a longer break", default=False)
    # Issue #718: coming in later and leaving earlier only for the groups of these levels (the
    # level decides whether the education is compulsory: those students cannot go home early). An
    # allowlist on purpose: empty, no group may.
    ems_absence_change_level_ids = fields.Many2many(
        string="Levels that may come in later or leave earlier", comodel_name="ems.level",
        relation="ems_company_absence_change_level_rel", column1="company_id", column2="level_id")

    schedule_import_first_entry_time = fields.Float(default=8.0)
    schedule_import_last_entry_time  = fields.Float(default=21.0)

    # Issue #276 - yearly period (no year: it repeats every year) during which students and
    # families can file convalidation requests from the portal, in the centre's local time. Staff
    # handle requests at any time. See docs/en/developers/grades/convalidation.md.
    convalidation_start_day = fields.Integer(default=1)
    convalidation_start_month = fields.Selection(selection=MONTHS, default='10', required=True)
    convalidation_start_time = fields.Float(default=8.0)
    convalidation_end_day = fields.Integer(default=31)
    convalidation_end_month = fields.Selection(selection=MONTHS, default='3', required=True)
    convalidation_end_time = fields.Float(default=23 + 59 / 60)
    # Issue #654 - yearly pre-enrollment period, same shape as the convalidation one: outside it
    # only the staff who see every student see Academic management > Enrollment
    # (ir.ui.menu._visible_menu_ids) and can open the enrollment proposals.
    preenrollment_start_day = fields.Integer(default=1)
    preenrollment_start_month = fields.Selection(selection=MONTHS, default='5', required=True)
    preenrollment_start_time = fields.Float(default=8.0)
    preenrollment_end_day = fields.Integer(default=31)
    preenrollment_end_month = fields.Selection(selection=MONTHS, default='7', required=True)
    preenrollment_end_time = fields.Float(default=23 + 59 / 60)
    # The convalidation resolution's configurable texts (issue #529): the grounds of law of each
    # basis and the appeal footer. Empty means the standard text (ems.convalidation
    # _ems_resolution_legal_grounds / _ems_resolution_appeal_text), issued in Catalan.
    convalidation_legal_prior_studies = fields.Text()
    convalidation_legal_certificate = fields.Text()
    convalidation_legal_other = fields.Text()
    convalidation_appeal_text = fields.Text()
    convalidation_sign_by_delegation = fields.Boolean()
    # Issue #644: the attendance notice an applicant accepts when filing a request from the portal.
    # Translatable, since families read it in their own language; empty means the standard text
    # (_ems_convalidation_attendance_notice).
    convalidation_attendance_notice = fields.Html(translate=True, sanitize=True)

    ems_custom_style_enabled = fields.Boolean(string="Custom style", default=True)
    ems_custom_style_css = fields.Text(string="Style sheet (CSS)")
    current_course_id = fields.Many2one(comodel_name="ems.course")
    # Issue #881: the share of a course's hours a student must pass for the second sitting's
    # board to propose that they promote; below it, they repeat. The Head of Studies sets it
    # (Evaluation management > Evaluation board settings).
    ems_board_promotion_rate = fields.Integer(string="Hours passed to promote (%)", default=60)
    enrollment_course_id = fields.Many2one(
        comodel_name="ems.course", string="Enrollment course",
        help="The course new enrollments are created for. Keeps ems.course.is_enrollment_default "
             "in sync, the same way current_course_id keeps is_current.")
    default_schedule_framework_id = fields.Many2one(
        comodel_name="resource.calendar", domain="[('is_framework', '=', True), ('is_asp_schedule', '=', False)]", required=True,
        default=lambda self: self.env.ref('ems.schedule_framework_default', raise_if_not_found=False))

    director_id = fields.Many2one(
        comodel_name="hr.employee", string="Director",
        help="The person acting as the center's Director. Every top-level department's Manager "
             "(Head of Studies/Deputy) will have their own Manager set to this employee automatically.")

    secretariat_email = fields.Char()
    # Issue #697: where applicants' replies go when an Erasmus+ email has nobody of the team behind it.
    # A default, like google_ws_domain's, so an upgrading installation gets it too.
    erasmus_contact_email = fields.Char(
        string="Erasmus+ contact email", default='erasmus@elpuig.xeill.net',
        help="The Erasmus+ coordination's mailbox: the reply-to of the Erasmus+ emails sent without anyone of the "
             "team behind them (application receipts, reminders), for every call.")

    # Issue #746: one language for everything EMS writes itself, whoever triggers it.
    ems_lang = fields.Selection(
        selection=_lang_get, string="Centre language", required=True,
        default=lambda self: DEFAULT_CENTRE_LANG if self.env['res.lang']._lang_get(DEFAULT_CENTRE_LANG) else 'en_US',
        help="The language EMS writes in, whatever the language of whoever uses it: the codes of minutes and "
             "agreements, the minutes and their calls, the convalidation resolutions, the public group schedules "
             "and the texts EMS adds by itself. It is also the language new contacts and users get.")

    notice_email_signature = fields.Html(
        string="Notice email signature", translate=True,
        help="Default sign-off appended to every Notice email. Copied onto each new notice "
             "as its own editable signature - editing it here only affects notices created "
             "afterward.")

    # Official Departament d'Educació center code (e.g. '8028047'). Used by the GEDAC
    # applicant import to keep only the rows assigned to this center.
    center_code = fields.Char(string="Center code")

    # The centre's stamp, printed on every student card (issue #524). Without one the card leaves
    # an empty box to stamp by hand.
    ems_card_stamp = fields.Image(string="Student card stamp", max_width=512, max_height=512)

    # --- Google Workspace (creación automática de cuentas de alumno) ---
    # Enfoque: rol de administrador personalizado asignado a la cuenta de servicio,
    # restringido a la OU /alumnos (NO domain-wide delegation, sin suplantación).
    google_ws_enabled       = fields.Boolean(string="Google Workspace enabled", default=False)
    google_ws_domain        = fields.Char(string="Google Workspace domain", default='elpuig.xeill.net')
    google_ws_ou_minor      = fields.Char(string="OU (minors)", default='/alumnos')
    google_ws_ou_adult      = fields.Char(string="OU (adults 18+)", default='/alumnos/+18')
    google_ws_ou_suspended  = fields.Char(string="OU (suspended)", default='/alumnos/bajas',
        help="OU where suspended (former) students are moved.")
    # --- Staff accounts (teachers and ASP) ---
    google_ws_ou_teacher    = fields.Char(string="OU (teachers)", default='/claustro/doble-factor-autenticación',
        help="OU where teacher accounts are created.")
    google_ws_ou_asp        = fields.Char(string="OU (ASP)", default='/pas',
        help="OU where Administrative and Services Personnel accounts are created.")
    google_ws_ou_staff_suspended = fields.Char(string="OU (staff suspended)", default='/claustro/bajas',
        help="OU where suspended (former) staff accounts are moved.")
    google_ws_dry_run       = fields.Boolean(
        string="Google Workspace dry-run", default=True,
        help="If enabled, the account creation is logged without calling the real Google API.")
    # Service Account JSON, stored encrypted (same Fernet pattern as limesurvey_pwd)
    minute_drive_folder_url = fields.Char(
        string="Minutes folder in Drive",
        help="Shared drive folder where every minute's PDF is kept up to date, one file per minute named after its code.")
    backup_drive_folder_url = fields.Char(
        string="Backups folder in Drive", groups='base.group_system',
        help="Shared drive folder where the backups are kept when the backup mode is Drive.")
    backup_mode = fields.Selection(
        [('local', "On this server"), ('drive', "In Drive")], string="Where backups are kept",
        default='local', required=True, groups='base.group_system', copy=False, readonly=True,
        help="Changed only through the Settings screen, which moves the existing backups first.")
    backup_mode_target = fields.Selection(
        [('local', "On this server"), ('drive', "In Drive")], groups='base.group_system', copy=False, readonly=True,
        help="Set while the existing backups are being moved to the other place.")
    backup_mode_error = fields.Text(groups='base.group_system', copy=False, readonly=True)
    backup_drive_error = fields.Text(groups='base.group_system', copy=False, readonly=True)
    backup_rotation = fields.Selection(
        [('none', "Keep everything"), ('age', "By age"), ('space', "By space used")],
        string="Backup rotation", default='age', required=True, groups='base.group_system')
    backup_retention_days = fields.Integer(string="Keep backups for (days)", default=30, groups='base.group_system')
    backup_max_size_mb = fields.Integer(string="Space for backups (MB)", default=10240, groups='base.group_system')
    backup_keep_last = fields.Integer(
        string="Always keep the last", default=3, groups='base.group_system',
        help="The newest backups are never removed by the rotation, whatever the limit.")
    backup_outbox_max_mb = fields.Integer(
        string="Pending uploads: warn above (MB)", default=5120, groups='base.group_system',
        help="Backups waiting for Drive to answer are kept on the server; an administrator is warned above this size.")
    backup_encrypt = fields.Boolean(
        string="Encrypt the backups", default=True, groups='base.group_system', copy=False,
        help="Backups hold all the centre's personal data. Without encryption, whoever can read the "
             "backup folder on this server or in Drive reads them all.")
    backup_gpg_public_key = fields.Text(
        string="Backup encryption key", groups='base.group_system', copy=False,
        help="OpenPGP public key (armored text) every backup is encrypted to. Only whoever holds the matching private key can read a backup.")
    google_ws_sa_json           = fields.Text(compute='_compute_google_ws_sa_json',
                                              inverse='_inverse_google_ws_sa_json', store=False)
    google_ws_sa_json_encrypted = fields.Char(copy=False)
    google_ws_sa_json_set = fields.Boolean(string="Key stored", compute='_compute_google_ws_sa_json_info')
    google_ws_sa_json_email = fields.Char(string="Service account email", compute='_compute_google_ws_sa_json_info')

    @api.constrains('backup_retention_days', 'backup_max_size_mb', 'backup_keep_last', 'backup_outbox_max_mb')
    def _check_backup_limits(self):
        for company in self.sudo():
            if min(company.backup_retention_days, company.backup_max_size_mb,
                   company.backup_keep_last, company.backup_outbox_max_mb) < 1:
                raise ValidationError(_("The backup limits must be at least 1."))

    @api.constrains('backup_gpg_public_key')
    def _check_backup_gpg_public_key(self):
        for company in self.filtered(lambda c: c.sudo().backup_gpg_public_key):
            backup_crypto.check_public_key(company.sudo().backup_gpg_public_key)

    @api.constrains('secretariat_email', 'erasmus_contact_email')
    def _check_secretariat_email_format(self):
        for company in self:
            for email in (company.secretariat_email, company.erasmus_contact_email):
                if email and not email_normalize(email):
                    raise ValidationError(_("%(email)s is not a valid email address.", email=email))

    @api.model
    def _ems_walkout_calendar_valid(self, vote_min, vote_max, join_min, notice, advance):
        """Whether these values of a student walkout's calendar make sense (also asked by the sample
        of the settings, before they are saved)."""
        return min(vote_min, join_min, advance) >= 1 and vote_max >= vote_min and notice >= 0

    @api.constrains('walkout_vote_min_hours', 'walkout_vote_max_hours', 'walkout_join_min_hours',
                    'walkout_notice_hours', 'walkout_max_advance_days')
    def _check_walkout_calendar(self):
        for company in self:
            if not self._ems_walkout_calendar_valid(
                    company.walkout_vote_min_hours, company.walkout_vote_max_hours, company.walkout_join_min_hours,
                    company.walkout_notice_hours, company.walkout_max_advance_days):
                raise ValidationError(_("Each phase of a student walkout lasts at least one hour, the most the group vote "
                                        "may last cannot be less than its least, the notice cannot be negative and the "
                                        "maximum advance is at least one school day."))

    @api.constrains('convalidation_start_day', 'convalidation_start_month', 'convalidation_start_time',
                    'convalidation_end_day', 'convalidation_end_month', 'convalidation_end_time')
    def _check_convalidation_period(self):
        self._ems_check_yearly_period('convalidation', _("convalidation request period"))

    @api.constrains('preenrollment_start_day', 'preenrollment_start_month', 'preenrollment_start_time',
                    'preenrollment_end_day', 'preenrollment_end_month', 'preenrollment_end_time')
    def _check_preenrollment_period(self):
        self._ems_check_yearly_period('preenrollment', _("pre-enrollment period"))

    def _ems_check_yearly_period(self, prefix, period):
        """Validates the yearly period whose fields start with `prefix` ('<prefix>_start_day',
        ...); `period` names it in the error, lowercase."""
        month_names = dict(self._fields[f'{prefix}_start_month']._description_selection(self.env))
        for company in self:
            start, end = company._ems_yearly_period_keys(prefix)
            for month, day, minute in (start, end):
                # A non-leap year: the period has to be the same every year, so no 29 February.
                if not 1 <= day <= calendar.monthrange(2001, month)[1]:
                    raise ValidationError(_(
                        "The %(period)s uses a day that does not exist: %(day)s %(month)s.",
                        period=period, day=day, month=month_names[str(month)]))
                if not 0 <= minute < 24 * 60:
                    raise ValidationError(_(
                        "The times of the %(period)s must be between 00:00 and 23:59.", period=period))
            if start == end:
                raise ValidationError(_(
                    "The %(period)s must open and close at different moments.", period=period))

    def get_current_course_or_raise(self):
        """The configured "Current course" (current_course_id), or a friendly ValidationError
        instead of the raw crash a caller would otherwise hit trying to use an empty course
        (e.g. 'ensure_one()'s "Expected singleton" on an empty recordset) — the setting is
        required by several features (the guard duty board, the working-schedule import
        wizard...) but nothing guarantees an admin has already set it on a freshly installed
        instance, or in a test DB that never configured one."""
        self.ensure_one()
        if not self.current_course_id:
            raise ValidationError(_(
                "No 'current course' has been setup. Please, select or create the current "
                "course within the EMS settings section."))
        return self.current_course_id

    def _sync_current_course_flag(self):
        """Keep ems.course.is_current in sync with the configured current course
        (the "Current course" setting, current_course_id). Selecting the course in the
        settings marks it as the operational one and clears the flag on any other course,
        so all the code that relies on is_current stays consistent with the setting."""
        Course = self.env['ems.course']
        for company in self:
            course = company.current_course_id
            (Course.search([('is_current', '=', True)]) - course).write({'is_current': False})
            if course and not course.is_current:
                course.is_current = True

    def _sync_enrollment_course_flag(self):
        """Keep ems.course.is_enrollment_default in sync with the configured enrollment
        course, exactly as _sync_current_course_flag does for is_current.

        The clear-then-set order is mandatory: ems.course guards uniqueness with a Python
        @api.constrains, so marking the new course while the old one is still marked
        raises. Doing it here is also what makes moving the mark a single action for the
        operator instead of an untick-then-tick dance."""
        Course = self.env['ems.course']
        for company in self:
            course = company.enrollment_course_id
            (Course.search([('is_enrollment_default', '=', True)]) - course).write(
                {'is_enrollment_default': False})
            if course and not course.is_enrollment_default:
                course.is_enrollment_default = True

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._sync_current_course_flag()
        companies._sync_enrollment_course_flag()
        return companies

    @api.model
    def _ems_centre_env(self):
        """An environment in the centre language (ems_lang), for everything EMS writes or prints
        itself whoever triggers it: stored texts, codes, the centre's documents (issue #746). The
        language alone is env.company.ems_lang."""
        return self.env(context=dict(self.env.context, lang=self.env.company.sudo().ems_lang))

    def _ems_apply_centre_lang(self):
        """Make the centre language the default one of new contacts, and so of new users, with
        Odoo's own default values (the same 'Set default' of developer mode); and reprint the
        public group schedules, which are in that language."""
        lang = self[:1].ems_lang
        if lang:
            self.env['ir.default'].sudo().set('res.partner', 'lang', lang)
            self.env['ems.group'].sudo().search([])._mark_public_schedule_dirty()

    @api.model
    def _ems_seed_phone_storage_levels(self):
        """Issue #463: a new installation, and the upgrade that brings the feature, start with the levels
        that store their phones at the centre (ESO and the middle-grade cycles); from then on the centre
        sets them in Settings."""
        levels = self.env.ref('ems.level_eso', raise_if_not_found=False) | self.env.ref('ems.level_cfgm', raise_if_not_found=False)
        self.search([]).write({'phone_storage_level_ids': [(6, 0, levels.ids)]})

    @api.model
    def _ems_seed_centre_lang(self):
        """Catalan as the centre language of an installation that does not have one yet, installing
        it if needed (issue #746). Run once, on install and on the upgrade that adds the setting."""
        catalan = self.env['res.lang'].with_context(active_test=False).search([('code', '=', DEFAULT_CENTRE_LANG)])
        if catalan and not catalan.active:
            self.env['base.language.install'].create({'lang_ids': [(6, 0, catalan.ids)]}).lang_install()
        if not catalan:
            return
        # Written only where it changes: the column already took Catalan as its default where it
        # was installed, and rewriting it would reprint every public schedule for nothing.
        self.sudo().search([('ems_lang', '!=', DEFAULT_CENTRE_LANG)]).ems_lang = DEFAULT_CENTRE_LANG
        self.env['ir.default'].sudo().set('res.partner', 'lang', DEFAULT_CENTRE_LANG)

    def _sync_hos_all_attendances_rule(self):
        """Switches the record rule that lets the Heads of Studies read every employee's
        attendance on or off, as 'ems_hos_all_attendances' says. A rule cannot read a setting,
        and it is global (there is one centre): on as soon as any company asks for it."""
        rule = self.env.ref('ems.rule_hr_attendance_hos_read_all', raise_if_not_found=False)
        if rule:
            wanted = bool(self.sudo().search_count([('ems_hos_all_attendances', '=', True)]))
            if rule.sudo().active != wanted:
                rule.sudo().active = wanted

    def write(self, vals):
        # Where the backups are kept only changes by moving them (ems.db_backup._request_mode), and
        # what that move and Drive's test say is the server's to record.
        if not self.env.su and {'backup_mode', 'backup_mode_target', 'backup_mode_error', 'backup_drive_error'} & set(vals):
            raise UserError(_("Where the backups are kept is changed from Settings, which moves them first."))
        old_directors = {company: company.director_id for company in self}
        res = super().write(vals)
        if 'ems_hos_all_attendances' in vals:
            self._sync_hos_all_attendances_rule()
        if 'ems_lang' in vals:
            self._ems_apply_centre_lang()
        if 'current_course_id' in vals:
            self._sync_current_course_flag()
            # Issue #453 - the current course is printed in every group's public schedule PDF title.
            self.env['ems.group'].sudo().search([])._mark_public_schedule_dirty()
        if 'enrollment_course_id' in vals:
            self._sync_enrollment_course_flag()
        if any(key.startswith('preenrollment_') for key in vals):
            for company in self:
                company._ems_sync_preenrollment_period()
        if 'director_id' in vals:
            for company in self:
                old_director = old_directors[company]
                self.env['hr.department'].search([
                    ('is_top_level', '=', True), ('company_id', '=', company.id),
                ]).manager_id._compute_parent_id()
                # _compute_parent_id() only depends on department_id, so changing who the
                # Director is doesn't automatically re-trigger it for the (old|new) director
                # employee's own parent_id, even though the Director-immunity rule it applies
                # depends on director_id too - force it explicitly, same reasoning as the
                # is_top_level managers' recompute just above.
                (old_director | company.director_id)._compute_parent_id()
                (old_director | company.director_id).update_director_role()
        return res

    @api.model
    def _ems_reassert_native_data(self):
        """Issue #902: every upgrade reloads the native modules (-u all), which puts their own data
        back. What EMS needs differently is set again here, run on every install and upgrade
        (data/main/reassert_native_data.xml), after those modules."""
        self._ems_sync_auto_checkout_cron()
        self._ems_archive_unused_standard_calendar()

    @api.model
    def _ems_sync_auto_checkout_cron(self):
        """With the EMS auto check-out, hr_attendance's cron runs hourly (its own data says every 4
        hours). Returns the cron it set, if any."""
        cron = self.env.ref('hr_attendance.hr_attendance_check_out_cron', raise_if_not_found=False)
        if not cron or self.env.company.auto_checkout_mode != 'ems':
            return None
        cron.sudo().write({'active': True, 'interval_number': 1, 'interval_type': 'hours'})
        return cron.sudo()

    @api.model
    def _ems_archive_unused_standard_calendar(self):
        """Odoo recreates its generic working calendar when it was deleted. Archived while nobody
        uses it; a new installation's company does, so it stays there."""
        calendar = self.env.ref('resource.resource_calendar_std', raise_if_not_found=False)
        if not calendar:
            return
        domain = [('resource_calendar_id', '=', calendar.id)]
        if self.env['res.company'].sudo().search_count(domain, limit=1) \
                or self.env['resource.resource'].sudo().with_context(active_test=False).search_count(
                    [('calendar_id', '=', calendar.id)], limit=1):
            return
        calendar.sudo().active = False

    def _ems_custom_style_sheet(self):
        """The style sheet in use: the company's own or, without one, the one that comes with EMS."""
        self.ensure_one()
        if self.ems_custom_style_css:
            return self.ems_custom_style_css
        with file_open(CUSTOM_STYLE_SHEET) as sheet:
            return sheet.read()

    def _ems_set_custom_style_sheet(self, css):
        """The sheet that comes with EMS is never copied to the company, so that its improvements keep
        arriving with each deploy: only a sheet that differs from it is stored."""
        self.ensure_one()
        with file_open(CUSTOM_STYLE_SHEET) as sheet:
            default = sheet.read()
        normalized = (css or '').replace('\r\n', '\n').strip()
        self.ems_custom_style_css = False if normalized in ('', default.strip()) else css

    def _register_hook(self):
        """Freezes the centre's own data, turns PostgreSQL's JIT off and, outside automated test
        runs (a throwaway test database never runs install.sh/devel.sh/deploy.sh and never needs
        to), checks this environment's declaration once per server start."""
        super()._register_hook()
        self._ems_freeze_living_custom_data()
        self._ems_turn_jit_off()
        if config['test_enable']:
            return
        self._ems_check_environment_declaration()
        self._ems_check_database_manager_hidden()

    @api.model
    def _ems_check_database_manager_hidden(self):
        """Warns once per server start when odoo.conf leaves the database manager reachable
        (list_db). update.sh and install.sh set list_db = False; a hand-made conf may not."""
        if config['list_db']:
            _logger.warning(
                "EMS: odoo.conf has list_db enabled, so the database manager is reachable from the web. "
                "Set list_db = False (update.sh does it on every deploy); administrators take backups "
                "from Settings > Backups.")

    @api.model
    def _ems_check_environment_declaration(self):
        """Warns if this database has never declared whether it's a development or a production
        environment ('ems.environment_type', set by install.sh/devel.sh/deploy.sh - CLAUDE.md's
        own 'Development vs. production environment declaration' section has the full picture),
        or if it is a development one but this machine's odoo.conf lacks the role that turns on
        the development mail guard (issue #691: devel.sh only sets it since #590)."""
        environment_type = self.env['ir.config_parameter'].sudo().get_param('ems.environment_type')
        if not environment_type:
            _logger.warning(
                "EMS: 'ems.environment_type' is not set on this database - neither install.sh, "
                "devel.sh nor deploy.sh has declared this environment yet. If this is a local "
                "development box, run devel.sh before interacting with any real data restored "
                "onto it (it redirects every stored email to your own inbox, avoiding accidental "
                "sends to real people); if this is a real deployment, run deploy.sh, or set "
                "ir.config_parameter 'ems.environment_type' to 'production' directly."
            )
        elif environment_type == 'dev' and config.get('ems_server_role') != DEV_SERVER_ROLE:
            _logger.warning(
                "EMS: this is a development database but odoo.conf has no "
                "'ems_server_role = dev', so this machine's development mail guard is off: "
                "emails are not checked against the developer's redirect and allowlist, and a "
                "restored production copy could send real ones. Run devel.sh again to set it up."
            )

    @api.model
    def _ems_turn_jit_off(self):
        """Turns PostgreSQL's JIT off for this database (issue #1097): it compiles a query when its
        estimated cost is high, which grows with the history kept, and with several courses of data
        the compilation takes several times longer than EMS's short queries.

        On every server start, not in a migration: the setting belongs to the PostgreSQL server and
        travels neither in a dump nor in a copy of the database, so a restored one would lose it.
        A `jit` already set on the database, on or off, is the administrator's choice and stays.
        New connections get it. Details: docs/en/developers/shared/database_jit.md."""
        cr = self.env.cr
        cr.execute("""
            SELECT 1
              FROM pg_db_role_setting
              JOIN pg_database ON pg_database.oid = setdatabase, unnest(setconfig) AS setting
             WHERE datname = %s AND setrole = 0 AND setting LIKE 'jit=%%'
        """, (cr.dbname,))
        if cr.rowcount:
            return
        statement = sql.SQL("ALTER DATABASE {} SET jit = off").format(sql.Identifier(cr.dbname))
        try:
            with cr.savepoint(flush=False), mute_logger('odoo.sql_db'):
                cr.execute(statement)
        except psycopg2.Error as error:
            _logger.warning(
                "EMS: PostgreSQL's JIT could not be turned off for the database %s (%s). EMS works, but "
                "some screens get slower as the history grows. Run this as the database's owner or as a "
                "PostgreSQL superuser, and restart Odoo: %s;",
                cr.dbname, str(error).strip(), statement.as_string(cr._cnx))
        else:
            _logger.info("EMS: PostgreSQL's JIT turned off for the database %s.", cr.dbname)

    def _ems_freeze_living_custom_data(self):
        """Freezes (ir.model.data.noupdate=True) every '__import__'-owned record, right after
        every module (re)load: a 'data/custom/' CSV seeds its records once and the centre then
        maintains them through the running app (renaming a group or a classroom, rebalancing a
        planning's weights, editing a subject of its own), so no upgrade may push the file's
        values back. Started per model (ems.group, then ems.planning/ems.planning_outcome and
        ems.space, each after an upgrade reverted real edits); every model since issue #573.
        Records imported through the UI are '__import__' too and get frozen as well, harmlessly:
        an import from the UI updates a record whatever its noupdate flag.

        CSV loaded via the manifest's plain 'data' key cannot itself carry noupdate=True in this
        Odoo build (odoo/modules/loading.py silently discards init_xml/update_xml - see
        docs/en/developers/shared/data_loading.md) - the only way to freeze such a record is to
        flip its own stored ir.model.data.noupdate flag directly, here. Doing it in
        '_register_hook()' (called once per server start, after all module data has already
        loaded - install and upgrade alike) rather than in a version-pinned migration means a
        brand-new row added to one of these CSVs in a future version still gets created normally
        (noupdate only blocks *updates* to an already-existing row) and is then frozen in turn
        the very next time the server starts - no per-PR migration bookkeeping needed.

        Deliberately NOT skipped under config['test_enable'] (unlike the environment_type check
        above): the test suite relies on this having already run so it can assert on it, and the
        query is cheap and idempotent either way.
        """
        self.env['ir.model.data'].sudo().search([
            ('module', '=', '__import__'),
            ('noupdate', '=', False),
        ]).write({'noupdate': True})

    def _ems_yearly_period_keys(self, prefix):
        """(month, day, minute of the day) of the opening and closing of the yearly period whose
        fields start with `prefix`: tuples in calendar order, whatever the year."""
        self.ensure_one()
        return tuple(
            (int(self[f'{prefix}_{end}_month']), self[f'{prefix}_{end}_day'],
             round(self[f'{prefix}_{end}_time'] * 60))
            for end in ('start', 'end'))

    def _ems_company_datetime_utils(self):
        """ems.datetime_utils in the centre's own time zone, whoever is asking."""
        return self.env['ems.datetime_utils'].with_context(tz=self.partner_id.tz)

    def _ems_period_now_key(self, now):
        local = self._ems_company_datetime_utils().utc_datetime_to_local(
            (now or fields.Datetime.now()).replace(tzinfo=UTC))
        return local.year, (local.month, local.day, local.hour * 60 + local.minute)

    def _ems_yearly_period_open(self, prefix, now=None):
        """Whether the yearly period whose fields start with `prefix` is open at `now` (naive UTC,
        defaults to the current moment). The closing minute is still inside; a period whose
        opening comes after its closing in the calendar spans the new year."""
        self.ensure_one()
        start, end = self._ems_yearly_period_keys(prefix)
        now_key = self._ems_period_now_key(now)[1]
        if start < end:
            return start <= now_key <= end
        return now_key >= start or now_key <= end

    def _ems_yearly_period_next_change(self, prefix, now=None):
        """The next time the period opens (while closed) or closes (while open), as naive UTC."""
        self.ensure_one()
        start, end = self._ems_yearly_period_keys(prefix)
        year, now_key = self._ems_period_now_key(now)
        month, day, minute = end if self._ems_yearly_period_open(prefix, now) else start
        if (month, day, minute) < now_key:
            year += 1
        utils = self._ems_company_datetime_utils()
        return utils.datetime_to_odoo(utils.time_float_to_utc_datetime(date(year, month, day), minute / 60))

    def _ems_convalidation_attendance_notice(self):
        """The attendance notice shown when requesting a convalidation (issue #644): the centre's
        own text, or the standard one, in the reader's language."""
        self.ensure_one()
        return self.convalidation_attendance_notice or Markup("<p>{}</p>").format(_(
            "Attendance is compulsory until your request is resolved. For each subject you can choose not "
            "to attend it meanwhile, but if it is not convalidated those absences will count, and you could "
            "lose the right to continuous assessment (see the centre's organisation and operation rules, NOFC, "
            "and the subject's planning)."))

    def _ems_convalidation_period_open(self, now=None):
        """Whether students and families can file convalidation requests from the portal."""
        return self._ems_yearly_period_open('convalidation', now)

    def _ems_convalidation_period_next_change(self, now=None):
        return self._ems_yearly_period_next_change('convalidation', now)

    def _ems_preenrollment_period_open(self, now=None):
        return self._ems_yearly_period_open('preenrollment', now)

    def _ems_preenrollment_closed_for_user(self):
        """Whether the current user is kept out of the enrollment proposals right now: the
        pre-enrollment period is closed and they are not among the staff who see every student
        (academic admin, secretary, Head of Studies/Deputy and Director) or a system admin."""
        if self.env.user._ems_is_top_admin() or base.EmsBase.get_user_sees_every_student(self):
            return False
        return not self._ems_preenrollment_period_open()

    def _ems_check_preenrollment_access(self):
        """Refuses the enrollment proposals to a user _ems_preenrollment_closed_for_user() keeps
        out: the menu is hidden, but a bookmarked URL still reaches the action."""
        if self._ems_preenrollment_closed_for_user():
            opening = self._ems_yearly_period_next_change('preenrollment')
            raise UserError(_(
                "Enrollment proposals are only available during the pre-enrollment period. "
                "It opens on %(date)s.",
                date=format_datetime(self.env, opening, tz=self.partner_id.tz,
                                     dt_format="d MMMM yyyy, HH:mm")))

    @api.model
    def _cron_ems_preenrollment_period(self):
        self.env.company._ems_sync_preenrollment_period()

    def _ems_sync_preenrollment_period(self):
        """Makes the pre-enrollment period's opening and closing show in the menus. Menu visibility
        is ormcached (ir.ui.menu._visible_menu_ids by groups, load_menus by user), so a change of
        state needs the registry cache cleared; only on a real change, i.e. twice a year, against
        the last state seen ('ems.preenrollment_period_open'). Then wakes the cron up again a minute
        after the next change (the closing minute is still inside the period): run daily, it is
        only the safety net."""
        self.ensure_one()
        is_open = str(self._ems_preenrollment_period_open())
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('ems.preenrollment_period_open') != is_open:
            params.set_param('ems.preenrollment_period_open', is_open)
            self.env.registry.clear_cache()
        cron = self.env.ref('ems.ir_cron_preenrollment_period', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(
                at=self._ems_yearly_period_next_change('preenrollment') + timedelta(minutes=1))

    @api.model
    def _get_fernet_key(self):
        key = config.get('secret') 
        if not key:
            raise ValueError("Unable to locate a 'secret' value within odoo.conf")
        return key

    def _ems_full_day_hours(self):
        """Hours a whole-day absence is worth. Falls back to the field default rather than
        returning 0.0, which would make every absence worth nothing and, worse, divide by zero
        in 'hr.leave._get_durations'."""
        return self.ems_full_day_hours or self._fields['ems_full_day_hours'].default(self)

    def _ems_health_allowance_hours(self):
        """Yearly self-declared health absence allowance. Same fallback rationale as above,
        except a zero here would flag every single request as over the allowance."""
        return self.ems_health_allowance_hours or self._fields['ems_health_allowance_hours'].default(self)

    def _ems_absence_document_reminder_days(self):
        """Days between two reminders of a missing supporting document. Same fallback rationale:
        a zero would remind the employee on every run of the scheduled action."""
        return (self.ems_absence_document_reminder_days
                or self._fields['ems_absence_document_reminder_days'].default(self))

    def _ems_absence_document_escalation_days(self):
        """Days after the absence before a missing supporting document is reported to the Head.
        Same fallback rationale as above."""
        return (self.ems_absence_document_escalation_days
                or self._fields['ems_absence_document_escalation_days'].default(self))

    def _ems_absence_warning_hours(self):
        """Hours before an absence starts at which the chiefs of the employee's department are
        warned (issue #819). Unlike the other intervals, zero is meaningful here: no warning."""
        return max(self.ems_absence_warning_hours, 0.0)

    def _ems_absence_circuit_domain(self):
        """Domain on hr.employee of the teachers in the detected absences circuit (issue #696):
        those whose department hangs from one of its areas. None while no area is chosen."""
        self.ensure_one()
        if not self.ems_absence_circuit_area_ids:
            return None
        return [('employee_type', '=', 'teacher')] + self.env['hr.employee']._ems_area_domain(
            self.ems_absence_circuit_area_ids)

    def _ems_is_corporate_email(self, email):
        """True if `email` belongs to the centre's own Google Workspace domain (or a subdomain
        of it), i.e. it is a corporate account and can't be stored as someone's personal email
        (issue #514). Never true without a configured domain, nor on a development database
        ('ems.environment_type' = 'dev'): devel.sh rewrites every stored address onto that very
        same domain, so the check would reject the whole redirected dataset."""
        self.ensure_one()
        domain = (self.google_ws_domain or '').strip().lstrip('@').lower()
        normalized = email_normalize(email or '')
        if not domain or not normalized:
            return False
        if self.env['ir.config_parameter'].sudo().get_param('ems.environment_type') == 'dev':
            return False
        email_domain = normalized.rpartition('@')[2]
        return email_domain == domain or email_domain.endswith(f'.{domain}')

    def _ems_check_personal_email(self, email):
        """Raise if `email` is a corporate address (see _ems_is_corporate_email)."""
        if self._ems_is_corporate_email(email):
            raise ValidationError(_(
                "%(email)s can't be used as a personal email: it belongs to the centre's own "
                "domain (%(domain)s). Enter a personal address instead; the corporate account "
                "is managed by EMS itself.",
                email=email, domain=self.google_ws_domain,
            ))

    def _ems_drop_corporate_email(self, email, name, warnings):
        """Import helper: return `email` unchanged, or False (plus a line appended to
        `warnings`) when it is a corporate address, so a bulk import keeps the rest of the
        row instead of failing it whole on _ems_check_personal_email."""
        if not self._ems_is_corporate_email(email):
            return email
        warnings.append(_(
            "%(name)s: personal email %(email)s ignored, it belongs to the centre's own "
            "domain (%(domain)s).",
            name=name, email=email, domain=self.google_ws_domain,
        ))
        return False

    @api.depends('limesurvey_pwd_encrypted')
    def _compute_limesurvey_pwd(self):        
        key = self._get_fernet_key()
        f = Fernet(key)
        
        for company in self:
            if company.limesurvey_pwd_encrypted:
                try:
                    company.limesurvey_pwd = f.decrypt(company.limesurvey_pwd_encrypted.encode()).decode()
                except Exception:
                    company.limesurvey_pwd = False
            else:
                company.limesurvey_pwd = False

    def _inverse_limesurvey_pwd(self):
        key = self._get_fernet_key()
        f = Fernet(key)

        for company in self:
            if company.limesurvey_pwd:
                company.limesurvey_pwd_encrypted = f.encrypt(company.limesurvey_pwd.encode()).decode()
            else:
                company.limesurvey_pwd_encrypted = False

    @api.depends('google_ws_sa_json_encrypted')
    def _compute_google_ws_sa_json(self):
        key = self._get_fernet_key()
        f = Fernet(key)

        for company in self:
            if company.google_ws_sa_json_encrypted:
                try:
                    company.google_ws_sa_json = f.decrypt(company.google_ws_sa_json_encrypted.encode()).decode()
                except Exception:
                    company.google_ws_sa_json = False
            else:
                company.google_ws_sa_json = False

    @api.depends('google_ws_sa_json_encrypted')
    def _compute_google_ws_sa_json_info(self):
        """Whether a key is stored and its service account, so the screen never has to show the key."""
        for company in self:
            company.google_ws_sa_json_set = bool(company.google_ws_sa_json_encrypted)
            try:
                company.google_ws_sa_json_email = json.loads(company.sudo().google_ws_sa_json or '{}').get('client_email')
            except ValueError:
                company.google_ws_sa_json_email = False

    @api.model
    def _ems_check_sa_json(self, raw):
        """The pasted key, stripped, once it is known to be a service account key."""
        try:
            info = json.loads(raw)
        except ValueError:
            info = None
        if not isinstance(info, dict) or info.get('type') != 'service_account' or not info.get('client_email'):
            raise UserError(self.env._("The Service Account JSON is not a Google service account key."))
        return raw.strip()

    def _inverse_google_ws_sa_json(self):
        key = self._get_fernet_key()
        f = Fernet(key)

        for company in self:
            if company.google_ws_sa_json:
                company.google_ws_sa_json_encrypted = f.encrypt(company.google_ws_sa_json.encode()).decode()
            else:
                company.google_ws_sa_json_encrypted = False
