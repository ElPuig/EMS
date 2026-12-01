# -*- coding: utf-8 -*-

from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_date


class EmsSummerPeriod(models.Model):
    """Issue #899: the days the staff's summer working schedule applies, set once for everybody.
    Every other day is winter (see models/employees/seasonal_schedule.py)."""
    _name = 'ems.summer_period'
    _description = "Summer period: the days the staff's summer working schedule applies."
    _order = 'date_from desc'
    _sql_constraints = [
        ('dates_order', 'CHECK (date_from <= date_to)', "A summer period can't end before it starts."),
    ]

    date_from = fields.Date(string="From", required=True)
    date_to = fields.Date(string="To", required=True)

    @api.depends('date_from', 'date_to')
    @api.depends_context('lang')
    def _compute_display_name(self):
        for period in self:
            period.display_name = "%s - %s" % (
                format_date(self.env, period.date_from), format_date(self.env, period.date_to))

    @api.constrains('date_from', 'date_to')
    def _check_overlap(self):
        for period in self:
            if self.search_count([
                    ('id', '!=', period.id), ('date_from', '<=', period.date_to),
                    ('date_to', '>=', period.date_from)], limit=1):
                raise ValidationError(_("The summer period %s overlaps another one.", period.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        self.env.registry.clear_cache()
        return super().create(vals_list)

    def write(self, vals):
        self.env.registry.clear_cache()
        return super().write(vals)

    def unlink(self):
        self.env.registry.clear_cache()
        return super().unlink()

    @api.model
    @tools.ormcache()
    def _ems_ranges(self):
        """Every period as ((date_from, date_to), ...). Cached: read by every working time
        computation of a schedule with summer blocks, and changed about once a year."""
        return tuple((period.date_from, period.date_to) for period in self.sudo().search([]))
