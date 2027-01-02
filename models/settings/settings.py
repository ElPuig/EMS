# -*- coding: utf-8 -*-

import logging

import requests
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import config

_logger = logging.getLogger(__name__)

# Every EMS release is published as a pre-release (0.y.z), so GitHub's /releases/latest never
# finds one: the newest entry of the list is the latest release.
EMS_RELEASES_URL = "https://api.github.com/repos/ElPuig/EMS/releases?per_page=5"
# Checked every time the settings open, so it must never hold the page up for long.
LATEST_VERSION_TIMEOUT = 2
# The "Check again" button reopens the settings with 'ems_check_version_again' in the context:
# an explicit request, so a slow GitHub gets more room.
LATEST_VERSION_RETRY_TIMEOUT = 10

class ems_settings(models.TransientModel):
   _inherit = "res.config.settings"

   # NOTE: check within company why this filed has been created as a related one, and also where is the string property defined.
   ems_custom_style_enabled = fields.Boolean(related="company_id.ems_custom_style_enabled", readonly=False)
   # Shows the sheet in use, the one that comes with EMS included, so it can be edited right there.
   ems_custom_style_css = fields.Text(string="Style sheet (CSS)", compute="_compute_ems_custom_style_css",
                                      inverse="_inverse_ems_custom_style_css", readonly=False)
   attendance_issue_status_delay = fields.Integer(related="company_id.attendance_issue_status_delay", readonly=False)
   attendance_issue_tutor_default = fields.Float(related="company_id.attendance_issue_tutor_default", readonly=False)
   attendance_manual_justified = fields.Boolean(related="company_id.attendance_manual_justified", readonly=False)
   strike_escalation_threshold = fields.Integer(related="company_id.strike_escalation_threshold", readonly=False)
   walkout_vote_min_hours = fields.Integer(related="company_id.walkout_vote_min_hours", readonly=False)
   walkout_vote_max_hours = fields.Integer(related="company_id.walkout_vote_max_hours", readonly=False)
   walkout_join_min_hours = fields.Integer(related="company_id.walkout_join_min_hours", readonly=False)
   walkout_notice_hours = fields.Integer(related="company_id.walkout_notice_hours", readonly=False)
   walkout_max_advance_days = fields.Integer(related="company_id.walkout_max_advance_days", readonly=False)
   walkout_hours_kind = fields.Selection(related="company_id.walkout_hours_kind", readonly=False)
   walkout_count_from = fields.Selection(related="company_id.walkout_count_from", readonly=False)
   walkout_count_days_off = fields.Boolean(related="company_id.walkout_count_days_off", readonly=False)
   # Issue #828: a sample call with the values on screen, computed with the real calendar's functions.
   # Built from escaped text and fixed markup only (ems.student_walkout._ems_sample_html).
   walkout_calendar_example = fields.Html(string="Student walkout calendar example",
                                          compute="_compute_walkout_calendar_example", sanitize=False)
   walkout_level_count = fields.Integer(compute="_compute_walkout_level_count")
   phone_storage_level_ids = fields.Many2many(related="company_id.phone_storage_level_ids", readonly=False)
   strike_duplicate_window = fields.Integer(related="company_id.strike_duplicate_window", readonly=False)
   strike_family_notification_mode = fields.Selection(related="company_id.strike_family_notification_mode", readonly=False)
   auto_checkin_mode = fields.Selection(related="company_id.auto_checkin_mode", readonly=False)
   ems_hos_all_attendances = fields.Boolean(related="company_id.ems_hos_all_attendances", readonly=False)
   auto_checkout_mode = fields.Selection(related="company_id.auto_checkout_mode", readonly=False)
   auto_checkout_time = fields.Float(related="company_id.auto_checkout_time", readonly=False)
   auto_checkout_retry_until = fields.Float(related="company_id.auto_checkout_retry_until", readonly=False)
   ems_full_day_hours = fields.Float(related="company_id.ems_full_day_hours", readonly=False)
   ems_health_allowance_hours = fields.Float(related="company_id.ems_health_allowance_hours", readonly=False)
   ems_absence_document_reminder_days = fields.Integer(related="company_id.ems_absence_document_reminder_days", readonly=False)
   ems_absence_document_escalation_days = fields.Integer(related="company_id.ems_absence_document_escalation_days", readonly=False)
   ems_absence_warning_hours = fields.Float(related="company_id.ems_absence_warning_hours", readonly=False)
   ems_absence_circuit_area_ids = fields.Many2many(related="company_id.ems_absence_circuit_area_ids", readonly=False)
   ems_absence_change_late_entry = fields.Boolean(related="company_id.ems_absence_change_late_entry", readonly=False)
   ems_absence_change_early_leave = fields.Boolean(related="company_id.ems_absence_change_early_leave", readonly=False)
   ems_absence_change_long_break = fields.Boolean(related="company_id.ems_absence_change_long_break", readonly=False)
   ems_absence_change_level_ids = fields.Many2many(related="company_id.ems_absence_change_level_ids", readonly=False)
   schedule_import_first_entry_time = fields.Float(related="company_id.schedule_import_first_entry_time", readonly=False)
   schedule_import_last_entry_time  = fields.Float(related="company_id.schedule_import_last_entry_time",  readonly=False)

   convalidation_start_day = fields.Integer(related="company_id.convalidation_start_day", readonly=False)
   convalidation_start_month = fields.Selection(related="company_id.convalidation_start_month", readonly=False)
   convalidation_start_time = fields.Float(related="company_id.convalidation_start_time", readonly=False)
   convalidation_end_day = fields.Integer(related="company_id.convalidation_end_day", readonly=False)
   convalidation_end_month = fields.Selection(related="company_id.convalidation_end_month", readonly=False)
   convalidation_end_time = fields.Float(related="company_id.convalidation_end_time", readonly=False)
   preenrollment_start_day = fields.Integer(related="company_id.preenrollment_start_day", readonly=False)
   preenrollment_start_month = fields.Selection(related="company_id.preenrollment_start_month", readonly=False)
   preenrollment_start_time = fields.Float(related="company_id.preenrollment_start_time", readonly=False)
   preenrollment_end_day = fields.Integer(related="company_id.preenrollment_end_day", readonly=False)
   preenrollment_end_month = fields.Selection(related="company_id.preenrollment_end_month", readonly=False)
   preenrollment_end_time = fields.Float(related="company_id.preenrollment_end_time", readonly=False)
   convalidation_legal_prior_studies = fields.Text(related="company_id.convalidation_legal_prior_studies", readonly=False)
   convalidation_legal_certificate = fields.Text(related="company_id.convalidation_legal_certificate", readonly=False)
   convalidation_legal_other = fields.Text(related="company_id.convalidation_legal_other", readonly=False)
   convalidation_appeal_text = fields.Text(related="company_id.convalidation_appeal_text", readonly=False)
   convalidation_attendance_notice = fields.Html(related="company_id.convalidation_attendance_notice", readonly=False)
   convalidation_sign_by_delegation = fields.Boolean(related="company_id.convalidation_sign_by_delegation", readonly=False)

   course_start_day = fields.Integer(related="company_id.course_start_day", readonly=False)
   course_start_month = fields.Selection(related="company_id.course_start_month", readonly=False)
   course_end_day = fields.Integer(related="company_id.course_end_day", readonly=False)
   course_end_month = fields.Selection(related="company_id.course_end_month", readonly=False)
   current_course_id = fields.Many2one(comodel_name="ems.course", related="company_id.current_course_id", readonly=False)
   enrollment_course_id = fields.Many2one(comodel_name="ems.course", related="company_id.enrollment_course_id", readonly=False)
   # NOTE: cannot be named 'default_*' here — res.config.settings treats that prefix as a special
   # ir.default-setting field (requires a 'default_model' attribute), not a plain related field.
   schedule_framework_id = fields.Many2one(comodel_name="resource.calendar", related="company_id.default_schedule_framework_id", readonly=False, domain="[('is_framework', '=', True), ('is_asp_schedule', '=', False)]")

   director_id = fields.Many2one(comodel_name="hr.employee", related="company_id.director_id", readonly=False)

   secretariat_email = fields.Char(related="company_id.secretariat_email", readonly=False)
   erasmus_contact_email = fields.Char(related="company_id.erasmus_contact_email", readonly=False)
   ems_lang = fields.Selection(related="company_id.ems_lang", readonly=False)
   center_code = fields.Char(related="company_id.center_code", readonly=False)
   ems_card_stamp = fields.Image(related="company_id.ems_card_stamp", readonly=False)
   notice_email_signature = fields.Html(related="company_id.notice_email_signature", readonly=False)

   limesurvey_api = fields.Char(related="company_id.limesurvey_api", readonly=False)
   limesurvey_usr = fields.Char(related="company_id.limesurvey_usr", readonly=False)
   limesurvey_pwd = fields.Char(related="company_id.limesurvey_pwd", readonly=False)
   limesurvey_gid = fields.Integer(related="company_id.limesurvey_gid", readonly=False)

   google_ws_enabled  = fields.Boolean(related="company_id.google_ws_enabled", readonly=False)
   google_ws_domain   = fields.Char(related="company_id.google_ws_domain", readonly=False)
   google_ws_ou_minor = fields.Char(related="company_id.google_ws_ou_minor", readonly=False)
   google_ws_ou_adult = fields.Char(related="company_id.google_ws_ou_adult", readonly=False)
   google_ws_ou_suspended = fields.Char(related="company_id.google_ws_ou_suspended", readonly=False)
   google_ws_ou_teacher = fields.Char(related="company_id.google_ws_ou_teacher", readonly=False)
   google_ws_ou_asp = fields.Char(related="company_id.google_ws_ou_asp", readonly=False)
   google_ws_ou_staff_suspended = fields.Char(related="company_id.google_ws_ou_staff_suspended", readonly=False)
   google_ws_dry_run  = fields.Boolean(related="company_id.google_ws_dry_run", readonly=False)
   # The stored key is never shown again: the field only receives a new one, and the screen says
   # whether one is set and for which service account (client_email).
   google_ws_sa_json  = fields.Text()
   google_ws_sa_json_change = fields.Boolean(string="Replace the key")
   google_ws_sa_json_set = fields.Boolean(related="company_id.google_ws_sa_json_set")
   google_ws_sa_json_email = fields.Char(related="company_id.google_ws_sa_json_email")
   minute_drive_folder_url = fields.Char(related="company_id.minute_drive_folder_url", readonly=False)
   backup_drive_folder_url = fields.Char(related="company_id.backup_drive_folder_url", readonly=False, groups='base.group_system')
   backup_encrypt = fields.Boolean(related="company_id.backup_encrypt", readonly=False, groups='base.group_system')
   backup_gpg_public_key = fields.Text(related="company_id.backup_gpg_public_key", readonly=False, groups='base.group_system')
   # Not related: choosing another place starts moving the existing backups (ems.db_backup._request_mode),
   # the company's own backup_mode only changes once they all moved.
   backup_mode = fields.Selection(
      [('local', "On this server"), ('drive', "In Drive")], string="Where backups are kept",
      default='local', groups='base.group_system')
   backup_mode_target = fields.Selection(related="company_id.backup_mode_target", groups='base.group_system')
   backup_mode_error = fields.Text(related="company_id.backup_mode_error", groups='base.group_system')
   backup_drive_error = fields.Text(related="company_id.backup_drive_error", groups='base.group_system')
   backup_rotation = fields.Selection(related="company_id.backup_rotation", readonly=False, groups='base.group_system')
   backup_retention_days = fields.Integer(related="company_id.backup_retention_days", readonly=False, groups='base.group_system')
   backup_max_size_mb = fields.Integer(related="company_id.backup_max_size_mb", readonly=False, groups='base.group_system')
   backup_keep_last = fields.Integer(related="company_id.backup_keep_last", readonly=False, groups='base.group_system')
   backup_outbox_max_mb = fields.Integer(related="company_id.backup_outbox_max_mb", readonly=False, groups='base.group_system')

   # A default, not a compute: the settings form gets its values from onchange(), which never
   # computes a field with no dependencies. latest_version is the version the database was last
   # installed/upgraded to, i.e. the one actually running, whatever the code on disk says.
   ems_version = fields.Char(
      string="Installed version",
      readonly=True,
      default=lambda self: self.env['ir.module.module'].sudo().search([('name', '=', 'ems')], limit=1).latest_version,
   )
   # Filled by default_get() with a single GitHub request for both.
   ems_latest_version = fields.Char(string="Latest version", readonly=True)
   ems_latest_version_url = fields.Char(string="Latest version URL", readonly=True)
   ems_version_status = fields.Selection(
      selection=[
         ('latest', "Up to date"),
         ('outdated', "Newer version available"),
         ('unknown', "Not checked"),
      ],
      string="Version status",
      compute="_compute_ems_version_status",
   )
   # Built here from escaped text and fixed markup only, so it needs no sanitizing (which would
   # also wrap it in a <p> and push it out of line).
   ems_version_message = fields.Html(string="Version check", compute="_compute_ems_version_status", sanitize=False)

   @api.depends('walkout_vote_min_hours', 'walkout_vote_max_hours', 'walkout_join_min_hours', 'walkout_notice_hours',
                'walkout_max_advance_days', 'walkout_hours_kind', 'walkout_count_from', 'walkout_count_days_off')
   def _compute_walkout_calendar_example(self):
      Walkout = self.env['ems.student_walkout']
      for settings in self:
         settings.walkout_calendar_example = Walkout._ems_sample_html({
            'hours_kind': settings.walkout_hours_kind, 'count_from': settings.walkout_count_from,
            'count_days_off': settings.walkout_count_days_off,
         }, (settings.walkout_vote_min_hours, settings.walkout_vote_max_hours, settings.walkout_join_min_hours),
            settings.walkout_notice_hours, settings.walkout_max_advance_days)

   # Like base_setup's language_count: a compute with no dependency is never computed for the new
   # record the settings form opens (onchange), so the count showed 0 whatever the levels said.
   @api.depends('company_id')
   def _compute_ems_custom_style_css(self):
      for settings in self:
         settings.ems_custom_style_css = settings.company_id._ems_custom_style_sheet()

   def _inverse_ems_custom_style_css(self):
      for settings in self:
         settings.company_id._ems_set_custom_style_sheet(settings.ems_custom_style_css)

   def action_ems_reset_custom_style(self):
      self.company_id.ems_custom_style_css = False
      return {'type': 'ir.actions.client', 'tag': 'reload'}

   @api.depends('company_id')
   def _compute_walkout_level_count(self):
      count = self.env['ems.level'].search_count([('walkout_allowed', '=', True)])
      for settings in self:
         settings.walkout_level_count = count

   @api.depends('ems_version', 'ems_latest_version', 'ems_latest_version_url')
   def _compute_ems_version_status(self):
      icons = {
         'latest': Markup('<i class="fa fa-check-circle text-success me-1"></i>'),
         'outdated': Markup('<i class="fa fa-arrow-circle-up text-warning me-1"></i>'),
         'unknown': Markup('<i class="fa fa-exclamation-circle text-muted me-1"></i>'),
      }
      for settings in self:
         if not settings.ems_latest_version:
            status = 'unknown'
            message = escape(_("The latest version could not be checked."))
         elif self._version_key(settings.ems_version) >= self._version_key(settings.ems_latest_version):
            # Installed ahead of the latest release too (a development branch with the next
            # version already in its manifest): there is nothing newer to install.
            status = 'latest'
            message = escape(_("You are on the latest version."))
         else:
            status = 'outdated'
            link = Markup('<a href="%s" target="_blank">%s</a>') % (
               settings.ems_latest_version_url, settings.ems_latest_version,
            )
            message = escape(_("A newer version is available: %(version)s")) % {'version': link}
         settings.ems_version_status = status
         settings.ems_version_message = icons[status] + message

   @api.model
   def default_get(self, fields_list):
      values = super().default_get(fields_list)
      if 'ems_latest_version' in fields_list:
         again = self.env.context.get('ems_check_version_again')
         values.update(self._get_latest_ems_release(LATEST_VERSION_RETRY_TIMEOUT if again else LATEST_VERSION_TIMEOUT))
      return values

   # The levels whose students may request convalidations: each level's own flag
   # (ems.level.allows_convalidation, read by the convalidation code), edited here as one list.
   convalidation_level_ids = fields.Many2many(
      string="Levels that allow convalidations", comodel_name='ems.level',
      relation='res_config_settings_convalidation_level_rel')

   @api.model
   def get_values(self):
      values = super().get_values()
      values['convalidation_level_ids'] = [(6, 0, self.env['ems.level'].search(
         [('allows_convalidation', '=', True)]).ids)]
      if self.env.user.has_group('base.group_system'):
         values['backup_mode'] = self.env.company.sudo().backup_mode
      return values

   def set_values(self):
      if self.env.user.has_group('base.group_system') and self.backup_encrypt and not (self.backup_gpg_public_key or '').strip():
         raise UserError(self.env._("Set the backup encryption key, or untick \"Encrypt the backups\": the settings cannot be saved without one of the two."))
      super().set_values()
      if self.google_ws_sa_json and self.env.user.has_group('base.group_system'):
         self.env.company.sudo().google_ws_sa_json = self.env['res.company']._ems_check_sa_json(self.google_ws_sa_json)
      if self.env.user.has_group('base.group_system') and self.backup_mode != self.env.company.sudo().backup_mode:
         self.env['ems.db_backup']._request_mode(self.backup_mode)
      Level = self.env['ems.level'].sudo()
      allowed = self.convalidation_level_ids.sudo()
      Level.search([('allows_convalidation', '=', True), ('id', 'not in', allowed.ids)]).allows_convalidation = False
      allowed.filtered(lambda level: not level.allows_convalidation).allows_convalidation = True
      cron = self.env['res.company']._ems_sync_auto_checkout_cron()
      if cron:
         cron.nextcall = self.env['ems.datetime_utils'].next_occurrence_utc(self.auto_checkout_time)

   @api.model
   def _get_latest_ems_release(self, timeout):
      """Field values for the newest EMS release on GitHub, both empty when it can't be read."""
      release = self._fetch_latest_ems_release(timeout)
      return {
         'ems_latest_version': release and release['version'],
         'ems_latest_version_url': release and release['url'],
      }

   @api.model
   def _fetch_latest_ems_release(self, timeout):
      """{'version', 'url'} of the newest published EMS release, or None if GitHub can't be
      reached in time. Never called during tests (no network there): they patch this method."""
      if config['test_enable']:
         return None
      try:
         response = requests.get(EMS_RELEASES_URL, timeout=timeout, headers={'Accept': 'application/vnd.github+json'})
         response.raise_for_status()
         release = next(release for release in response.json() if not release.get('draft'))
         return {'version': release['tag_name'].lstrip('v'), 'url': release['html_url']}
      except Exception as error:
         _logger.info("Could not check the latest EMS release: %s", error)
         return None

   @staticmethod
   def _version_key(version):
      return tuple(int(part) for part in (version or '').split('.') if part.isdigit())
