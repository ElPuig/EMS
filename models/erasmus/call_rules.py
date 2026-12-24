# -*- coding: utf-8 -*-
"""Issue #1045 - correcting the rules or the information of a call that is already published, with a
reason, keeping the ones it had: the only way in, every other write is refused
(ems.erasmus.call._ems_check_config_open)."""

import base64

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty

from .records import check_upload
from .workflow import staff_wizard


class EmsErasmusCall(models.Model):
    _inherit = 'ems.erasmus.call'

    def action_replace_rules(self):
        self.ensure_one()
        self._ems_check_can_replace_rules()
        return staff_wizard(self.env, 'ems.erasmus.call.rules_wizard', _("Replace the rules"), call_id=self.id)

    def _ems_check_can_replace_rules(self):
        self._ems_check_manager()
        if self.state == 'draft':
            raise UserError(_("The rules of a draft are changed on the call itself."))

    def _ems_replace_rules(self, reason, pdf, filename, description):
        """The new PDF (None: the same one) and the new information, and a note in the call's history
        with the reason and what they replace."""
        self.ensure_one()
        self._ems_check_can_replace_rules()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_("Write why the rules change: it stays in the call's history."))
        call = self.sudo().with_context(bin_size=False)
        vals, kept, changed = {}, [], []
        previous_pdf = base64.b64decode(call.rules_document or b'')
        if pdf and pdf != previous_pdf:
            filename = check_upload(filename)
            if not pdf.startswith(b'%PDF') or not filename.lower().endswith('.pdf'):
                raise UserError(_("%s: upload it as a PDF file.", _("Call rules (PDF)")))
            vals.update(rules_document=base64.b64encode(pdf), rules_filename=filename)
            changed.append(_("Call rules (PDF)"))
            if previous_pdf:
                kept.append((call.rules_filename or 'rules.pdf', previous_pdf))
        previous_text = '' if is_html_empty(call.description) else call.description
        text = '' if is_html_empty(description) else description
        if text != previous_text:
            vals['description'] = text
            changed.append(_("Information for applicants"))
            if previous_text:
                kept.append((f"{_('Information for applicants')}.html", str(previous_text).encode()))
        if not vals:
            raise UserError(_("Nothing changes: upload another PDF or change the information for applicants."))
        call.write(vals)
        body = Markup("<p><b>%s</b> %s</p><p><b>%s</b> %s</p>") % (
            _("Replaced:"), ", ".join(changed), _("Reason:"), reason)
        if kept:
            body += Markup("<p>%s</p>") % _("What applicants read until now is attached.")
        call.message_post(body=body, message_type='notification', subtype_xmlid='mail.mt_note', attachments=kept)


class EmsErasmusCallRulesWizard(models.TransientModel):
    _name = 'ems.erasmus.call.rules_wizard'
    _description = 'Erasmus+ replacement of the rules of a published call'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade')
    current_filename = fields.Char(string="Current rules", related='call_id.rules_filename')
    rules_document = fields.Binary(string="New rules (PDF)", help="Leave it empty to keep the current PDF.")
    rules_filename = fields.Char(string="New rules file name")
    description = fields.Html(string="Information for applicants", compute='_compute_description', store=True,
                              readonly=False)
    reason = fields.Text(string="Reason", required=True)

    @api.depends('call_id')
    def _compute_description(self):
        for wizard in self:
            wizard.description = wizard.call_id.description

    def action_replace(self):
        self.ensure_one()
        wizard = self.with_context(bin_size=False)
        pdf = base64.b64decode(wizard.rules_document) if wizard.rules_document else None
        self.call_id._ems_replace_rules(self.reason, pdf, self.rules_filename, self.description)
        return {'type': 'ir.actions.act_window_close'}
