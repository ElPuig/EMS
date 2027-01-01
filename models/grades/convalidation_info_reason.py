# -*- coding: utf-8 -*-

from odoo import api, fields, models


class EmsConvalidationInfoReason(models.Model):
    _name = "ems.convalidation.info_reason"
    _inherit = "ems.reason.catalog"
    _description = "Document that can be asked for on a convalidation request."

    requires_verification = fields.Boolean(
        string="Verified by the secretariat",
        help="Ticked by default when this document is asked for: the applicant takes the original to the "
             "secretariat, which checks it and scans it. It can be changed on each request.")

    @api.model
    def _ems_seed_requires_verification(self):
        """The official certificates and titles ship as verified by the secretariat (issue #1080). Done
        here, once, by post_init_hook and the migration, and not from the data file: that file is
        applied again on every upgrade and would undo what the centre has changed since."""
        for name in ('previous_centre', 'title', 'language'):
            self.env.ref(f'ems.convalidation_info_reason_{name}').requires_verification = True
