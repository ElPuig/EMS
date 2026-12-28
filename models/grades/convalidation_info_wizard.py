# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .convalidation import REVIEW_STATES


class EmsConvalidationInfoWizard(models.TransientModel):
    _name = 'ems.convalidation.info_wizard'
    _description = "Ask the applicant of a convalidation request for documents."

    convalidation_id = fields.Many2one(string="Request", comodel_name='ems.convalidation', required=True,
                                       ondelete='cascade')
    student_id = fields.Many2one(string="Student", related='convalidation_id.student_id')
    line_ids = fields.One2many(string="Documents", comodel_name='ems.convalidation.info_wizard.line',
                               inverse_name='wizard_id', default=lambda self: self._default_line_ids())

    @api.model
    def _default_line_ids(self):
        """The most usual document, ready to send or to replace."""
        reason = self.env['ems.convalidation.info_reason'].default_reason()
        return [(0, 0, {'reason_id': reason.id, 'requires_verification': reason.requires_verification})] \
            if reason else []

    def action_send(self):
        """Email the list of documents and record it on the request, which then waits: for the
        secretariat to verify the originals, for the applicant to attach the rest, or for both."""
        self.ensure_one()
        convalidation = self.convalidation_id
        convalidation._ems_check_state(REVIEW_STATES)
        if not self.line_ids:
            raise UserError(_("Add at least one document."))
        # A document that could not be verified and is asked for again leaves its old result behind.
        convalidation.sudo().document_ids.filtered(
            lambda document: document.state in ('not_verified', 'missing')
            and document.reason_id in self.line_ids.reason_id).is_superseded = True
        documents = self.env['ems.convalidation.document'].sudo().create([{
            'convalidation_id': convalidation.id,
            'reason_id': line.reason_id.id,
            'details': (line.details or '').strip() or False,
            'requires_verification': line.requires_verification,
        } for line in self.line_ids])
        template = self.env.ref('ems.email_template_convalidation_info_request', raise_if_not_found=False)
        recipients = convalidation.student_id._ems_informed_recipients().filtered('email')
        for recipient in recipients:
            lang = recipient.lang or convalidation.student_id.lang
            to_attach, originals = documents._ems_labels_by_delivery(lang)
            template.with_context(
                lang=lang, ems_documents_to_attach=to_attach, ems_original_documents=originals,
            ).sudo().send_mail(convalidation.id, force_send=False, email_values={'email_to': recipient.email})
        convalidation.sudo().info_request_date = fields.Date.context_today(self)
        convalidation._ems_sync_documentation_state()
        convalidation._ems_post_communication(_("Documentation requested"), self._ems_communication_body(documents))
        if recipients:
            note = _("Information requested from %s.") % ", ".join(recipients.mapped('email'))
        else:
            note = _("The request for information could not be emailed: nobody to notify has an email address.")
        convalidation._ems_post_note(note)
        return {'type': 'ir.actions.act_window_close'}

    def _ems_communication_body(self, documents):
        to_attach, originals = documents._ems_labels_by_delivery(self.env.lang)
        build_list = self.env['ems.base'].build_html_list
        body = Markup("")
        if to_attach:
            body += Markup("<p>{}</p>{}").format(_("To attach on the portal:"), build_list(to_attach))
        if originals:
            body += Markup("<p>{}</p>{}").format(
                _("Originals to take to the secretariat, which will check and scan them:"), build_list(originals))
        return body


class EmsConvalidationInfoWizardLine(models.TransientModel):
    _name = 'ems.convalidation.info_wizard.line'
    _description = "A document to ask the applicant of a convalidation request for."

    wizard_id = fields.Many2one(comodel_name='ems.convalidation.info_wizard', required=True, ondelete='cascade')
    reason_id = fields.Many2one(string="Document", comodel_name='ems.convalidation.info_reason', required=True,
                                ondelete='cascade')
    details = fields.Text(string="Details", help="Sent to the applicant after the document's name.")
    requires_verification = fields.Boolean(
        string="Verified by the secretariat", compute='_compute_requires_verification', store=True,
        readonly=False, precompute=True,
        help="The applicant takes the original to the secretariat, which checks it and scans it. "
             "Otherwise the applicant attaches the document on the portal.")

    @api.depends('reason_id')
    def _compute_requires_verification(self):
        for line in self:
            line.requires_verification = line.reason_id.requires_verification
