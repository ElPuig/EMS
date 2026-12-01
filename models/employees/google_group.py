# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import email_normalize


class EmsGoogleGroup(models.Model):
    """A Google group EMS may add staff to or remove them from (issue #708). EMS creates a group
    in Google when asked to, and never renames or deletes one there."""
    _name = 'ems.google_group'
    _description = 'Google group'
    _inherit = ['ems.in_use_guard.mixin']
    _order = 'name, email'
    _sql_constraints = [
        ('email_uniq', 'unique(email)', "There is already a Google group with this address."),
    ]

    active = fields.Boolean(default=True)
    name = fields.Char(string="Name", required=True)
    email = fields.Char(string="Group address", required=True, copy=False)
    department_ids = fields.Many2many(
        string="Departments", comodel_name="hr.department", relation="hr_department_ems_google_group_rel",
        column1="group_id", column2="department_id", readonly=True,
        help="The departments whose staff belong to this group. Set on each department's form.")
    google_state = fields.Selection(
        string="Status in Google", default='unchecked', required=True, readonly=True, copy=False,
        selection=[
            ('unchecked', 'Not checked'),
            ('found', 'Exists in Google'),
            ('missing', 'Not found in Google'),
            ('error', 'Could not be checked'),
        ])
    google_state_message = fields.Char(string="Detail", readonly=True, copy=False)

    @api.constrains('email')
    def _check_email_format(self):
        for group in self:
            if email_normalize(group.email) != group.email:
                raise ValidationError(_("%s is not a valid email address.", group.email))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._sanitize_email_vals(vals)
        groups = super().create(vals_list)
        groups._gw_enqueue_check()
        return groups

    def write(self, vals):
        self._sanitize_email_vals(vals)
        renamed = self.filtered(lambda group: 'email' in vals and group.email != vals['email'])
        # Memberships are recorded against this record: pointed at another address, EMS would
        # believe staff belong to a group they were never added to.
        if renamed and renamed._ems_referencing_models():
            raise UserError(_(
                "The address of a Google group in use cannot be changed. Create a new group instead."))
        result = super().write(vals)
        if renamed:
            super(EmsGoogleGroup, renamed).write({'google_state': 'unchecked', 'google_state_message': False})
            renamed._gw_enqueue_check()
        return result

    def _sanitize_email_vals(self, vals):
        if vals.get('email'):
            vals['email'] = vals['email'].strip().lower()

    def action_check_in_google(self):
        self._gw_check_manage_rights()
        self._gw_check_in_google()

    def action_create_in_google(self):
        self.ensure_one()
        self._gw_check_manage_rights()
        if not self.env.company.google_ws_enabled:
            raise UserError(_("The Google Workspace integration is not enabled."))
        gw = self.env['google.workspace.mixin']
        _created, error = gw._gw_group_create(self.email, self.name)
        if error:
            raise UserError(_("Google could not create the group %(email)s: %(error)s",
                              email=self.email, error=error))
        self.sudo().write({
            'google_state': 'found',
            'google_state_message': _("Simulated: nothing was created in Google.")
                                    if gw._gw_groups_mode() == 'simulated' else False,
        })

    def _gw_check_manage_rights(self):
        """The buttons' groups only hide them, so the roles are checked here too."""
        user = self.env.user
        if not (user.has_group('ems.group_academic_admin') or user.has_group('hr.group_hr_user')):
            raise AccessError(_("You are not allowed to manage Google groups."))

    def _gw_enqueue_check(self):
        if not self.env.company.google_ws_enabled:
            return
        for group in self:
            group.with_delay(
                identity_key='gw_group_check_%s' % group.id,
                description="Check Google group: %s" % group.email,
            )._gw_check_in_google()

    def _gw_check_in_google(self):
        gw = self.env['google.workspace.mixin']
        for group in self.exists():
            state, detail = gw._gw_group_lookup(group.email)
            if not state:
                state, detail = 'unchecked', _("Not checked: Google is only simulated here.")
            group.sudo().write({'google_state': state, 'google_state_message': detail})
