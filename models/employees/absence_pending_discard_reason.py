# -*- coding: utf-8 -*-

from odoo import api, fields, models


class EmsAbsencePendingDiscardReason(models.Model):
    """Why a reviewer discards a detected absence (issue #818), picked from this catalog like the
    convalidation refusal reasons. Maintained by the Heads of Studies and the administrator, who
    archive a reason rather than delete it. The reason also decides whether the discarded hours
    count as worked (issue #1088): the reviewer cannot change it on each absence."""
    _name = "ems.absence_pending.discard_reason"
    _inherit = "ems.reason.catalog"
    _description = "Detected absence discard reason"

    counts_as_worked = fields.Boolean(
        string="Hours count as worked", default=True,
        help="Discarding an absence for this reason records the teacher's attendance for the hours of their "
             "schedule it covers. Untick it for the reasons whose hours were not worked, such as a strike.")

    @api.model
    def _ems_seed_counts_as_worked(self):
        """A strike's hours are not worked (issue #1088). Done here, once, by post_init_hook and the
        migration, and not from the data file: that file is applied again on every upgrade and
        would undo what the centre has changed since."""
        self.env.ref('ems.absence_pending_discard_reason_strike').counts_as_worked = False
