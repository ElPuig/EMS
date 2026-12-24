# -*- coding: utf-8 -*-
"""Issue #1045 (was #972) - the applicants' addresses of a call, to paste in an email of the team's own.
EMS only shows them: it sends nothing."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .application import NOT_APPLIED, TEAM
from .workflow import staff_wizard


class EmsErasmusCall(models.Model):
    _inherit = 'ems.erasmus.call'

    has_applicants = fields.Boolean(string="Has submitted applications", compute='_compute_has_applicants', groups=TEAM)

    def _compute_has_applicants(self):
        applied = {call for call, in self.env['ems.erasmus.application']._read_group(
            [('call_id', 'in', self.ids), ('state', 'not in', NOT_APPLIED)], ['call_id'])}
        for call in self:
            call.has_applicants = call in applied

    def action_copy_applicant_emails(self):
        self.ensure_one()
        self._ems_check_manager()
        if not self.has_applicants:
            raise UserError(_("Nobody has submitted an application to this call yet."))
        return staff_wizard(self.env, 'ems.erasmus.call.emails_wizard', _("Copy the applicants' emails"),
                            call_id=self.id)


class EmsErasmusCallEmailsWizard(models.TransientModel):
    _name = 'ems.erasmus.call.emails_wizard'
    _description = "Erasmus+ applicants' emails of a call"

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade')
    emails = fields.Text(string="Emails", compute='_compute_emails')
    email_count = fields.Integer(string="Number of addresses", compute='_compute_emails')
    without_email = fields.Char(string="Without an email address", compute='_compute_emails')

    @api.depends('call_id')
    def _compute_emails(self):
        """Everybody who submitted an application, the excluded too; never a draft, nor the families."""
        for wizard in self:
            partners = self.env['ems.erasmus.application'].search(
                [('call_id', '=', wizard.call_id.id), ('state', 'not in', NOT_APPLIED)]).partner_id.sorted('name')
            addresses = {partner: (partner._ems_erasmus_email() or '').strip() for partner in partners}
            emails = {address.lower(): address for address in addresses.values() if address}
            wizard.emails = ", ".join(emails.values())
            wizard.email_count = len(emails)
            wizard.without_email = ", ".join(partner.name for partner, address in addresses.items() if not address)
