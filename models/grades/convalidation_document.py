# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .convalidation import REVIEW_STATES


class EmsConvalidationDocument(models.Model):
    """Issue #1080. Every role only reads these records (ir.model.access): what was asked for, the
    files and the secretariat's result change through the actions below, which check who acts and
    write with sudo."""
    _name = 'ems.convalidation.document'
    _description = "A document asked for on a convalidation request."
    _order = 'convalidation_id, id'

    convalidation_id = fields.Many2one(string="Request", comodel_name='ems.convalidation', required=True,
                                       ondelete='cascade', index=True)
    request_state = fields.Selection(related='convalidation_id.state', string="Request state")
    reason_id = fields.Many2one(string="Document", comodel_name='ems.convalidation.info_reason', required=True,
                                ondelete='restrict')
    details = fields.Text(string="Details")
    requires_verification = fields.Boolean(
        string="Verified by the secretariat",
        help="The applicant takes the original to the secretariat, which checks it and scans it. "
             "Otherwise the applicant attaches the document on the portal.")
    provided_by = fields.Selection(string="Provided by", compute='_compute_provided_by', selection=[
        ('applicant', 'Applicant'),
        ('secretariat', 'Secretariat'),
    ])
    state = fields.Selection(string="State", required=True, default='pending', selection=[
        ('pending', 'Pending'),
        ('received', 'Received'),
        ('missing', 'Not provided'),
        ('verified', 'Verified'),
        ('not_verified', 'Could not be verified'),
    ])
    # The applicant's file for a document asked for on the portal, or the secretariat's scan for one
    # it verifies: `requires_verification` tells whose they are.
    attachment_ids = fields.Many2many(string="Files", comodel_name='ir.attachment',
                                      relation='ems_convalidation_document_attachment_rel',
                                      column1='document_id', column2='attachment_id')
    verification_notes = fields.Text(string="Remarks")
    verification_date = fields.Date(string="Checked on")
    verified_by_id = fields.Many2one(string="Checked by", comodel_name='res.users')
    # Asked for again after it could not be verified: the new request replaces this result.
    is_superseded = fields.Boolean(string="Asked for again")

    @api.depends('requires_verification')
    def _compute_provided_by(self):
        """Whose the files are: the applicant's own, or the secretariat's scan of the original."""
        for document in self:
            document.provided_by = 'secretariat' if document.requires_verification else 'applicant'

    @api.depends('reason_id', 'details')
    @api.depends_context('lang')
    def _compute_display_name(self):
        """What is asked for, as the applicant reads it: the document and its details, if any."""
        for document in self:
            details = (document.details or '').strip()
            name = document.reason_id.name or ''
            document.display_name = f"{name}: {details}" if details else name

    def _ems_labels_by_delivery(self, lang):
        """The labels, in `lang`, of the documents to attach on the portal and of the originals to
        take to the secretariat."""
        documents = self.with_context(lang=lang)
        originals = documents.filtered('requires_verification')
        return (documents - originals).mapped('display_name'), originals.mapped('display_name')

    def _ems_portal_state(self):
        """How the applicant reads the state: that the original could not be verified is the
        centre's to explain, not a result to publish."""
        self.ensure_one()
        if self.state == 'not_verified':
            return self.env._("Under review by the centre")
        return dict(self._fields['state']._description_selection(self.env))[self.state]

    # --- the secretariat's check ---------------------------------------------

    def _ems_check_can_verify(self):
        self.convalidation_id._ems_check_secretary()
        self.convalidation_id._ems_check_state(REVIEW_STATES)
        if self.filtered(lambda document: not document.requires_verification):
            raise UserError(_("The applicant attaches this document on the portal: there is no original to verify."))
        if self.filtered('is_superseded'):
            raise UserError(_("This document has been asked for again: record the result on the new request."))

    def action_open_verification(self):
        """The dialog where the secretariat uploads the scan and says whether the original is right.
        Correcting a result starts from what was recorded."""
        self.ensure_one()
        self._ems_check_can_verify()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Verify document"),
            'res_model': 'ems.convalidation.verification_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_document_id': self.id,
                        'default_result': 'verified' if self.state == 'pending' else self.state,
                        'default_attachment_ids': [(6, 0, self.attachment_ids.ids)],
                        'default_notes': self.verification_notes},
        }

    def _ems_set_verification(self, result, attachments, notes):
        """The secretariat's result for this document, which can be corrected while the request is
        still under review. The request goes back to the Head of Studies once nothing is pending."""
        self.ensure_one()
        self._ems_check_can_verify()
        notes = (notes or '').strip()
        if result == 'verified' and not attachments:
            raise UserError(_("Attach the scanned document."))
        if result == 'not_verified' and not notes:
            raise UserError(_("Write why the document could not be verified."))
        # Another record's file, or somebody else's upload, cannot be passed off as the scan.
        # check(), not check_access(): only the former looks at who uploaded a file still unlinked.
        attachments.check('read')
        attachments._ems_link_to(self)
        if attachments.sudo().filtered(
                lambda attachment: (attachment.res_model, attachment.res_id) != (self._name, self.id)):
            raise UserError(_("Attach the scanned document."))
        self.sudo().write({
            'state': result,
            'attachment_ids': [(6, 0, attachments.ids)],
            'verification_notes': notes or False,
            'verification_date': fields.Date.context_today(self),
            'verified_by_id': self.env.user.id,
        })
        title = _("Document verified by the secretariat:") if result == 'verified' \
            else _("The secretariat could not verify the document:")
        self.convalidation_id._ems_post_note(Markup("<p>{} {}</p><p>{}</p>").format(title, self.display_name, notes))
        self.convalidation_id._ems_sync_documentation_state()

    # --- the Head of Studies -------------------------------------------------

    def action_discard(self):
        """The Head of Studies no longer needs a document that has not arrived."""
        requests = self.convalidation_id
        requests._ems_check_head_of_studies()
        requests._ems_check_state(REVIEW_STATES)
        if self.filtered(lambda document: document.state != 'pending'):
            raise UserError(_("Only a pending document can be removed."))
        for document in self:
            document.convalidation_id._ems_post_note(
                _("Document no longer needed: %s") % document.display_name)
        self.sudo().unlink()
        requests._ems_sync_documentation_state()
