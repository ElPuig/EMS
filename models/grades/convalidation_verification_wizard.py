# -*- coding: utf-8 -*-

from odoo import fields, models


class EmsConvalidationVerificationWizard(models.TransientModel):
    _name = 'ems.convalidation.verification_wizard'
    _description = "The secretariat checks the original of a document asked for on a convalidation request."

    document_id = fields.Many2one(string="Document", comodel_name='ems.convalidation.document', required=True,
                                  ondelete='cascade')
    result = fields.Selection(string="Result", required=True, default='verified', selection=[
        ('verified', 'Verified'),
        ('not_verified', 'Could not be verified'),
    ])
    attachment_ids = fields.Many2many(string="Scanned document", comodel_name='ir.attachment',
                                      relation='ems_convalidation_verification_wizard_attachment_rel',
                                      column1='wizard_id', column2='attachment_id')
    notes = fields.Text(string="Remarks", help="Only the staff read them. Required when the document could not be verified.")

    def action_confirm(self):
        self.ensure_one()
        self.document_id._ems_set_verification(self.result, self.attachment_ids, self.notes)
        return {'type': 'ir.actions.act_window_close'}
