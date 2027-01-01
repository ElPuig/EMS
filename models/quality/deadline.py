# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import QUALITY_STATE_CLOSED


class EmsQualityDeadline(models.AbstractModel):
    """The "Overdue" label of whatever has a `state` and a deadline: an action, its own; a quality
    record, those of its actions (`_ems_deadline_path`)."""

    _name = "ems.quality.deadline"
    _description = "Quality deadline: overdue while it is open and its deadline has passed."

    _ems_deadline_path = 'deadline_date'

    # A selection, not a boolean, to be shown as a label. Not stored: a day going by is enough to
    # change it, with nothing written.
    deadline_state = fields.Selection(
        string="Overdue",
        selection=[('late', "Overdue")],
        compute='_compute_deadline_state',
        search='_search_deadline_state',
        compute_sudo=True,
        help="Overdue while it is open and its deadline, or that of any of its actions, has passed.",
    )

    @api.model
    def _ems_late_domain(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        return ['&', ('state', '!=', QUALITY_STATE_CLOSED), (self._ems_deadline_path, '<', today)]

    @api.depends(lambda self: ('state', self._ems_deadline_path))
    def _compute_deadline_state(self):
        late = self.filtered_domain(self._ems_late_domain())
        for record in self:
            record.deadline_state = 'late' if record in late else False

    def _search_deadline_state(self, operator, value):
        if operator not in ('=', '!=') or value not in ('late', False):
            raise UserError(_("Unsupported search on \"Overdue\"."))
        domain = self._ems_late_domain()
        return domain if (operator == '=') == (value == 'late') else ['!', *domain]
