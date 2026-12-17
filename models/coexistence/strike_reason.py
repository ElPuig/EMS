# -*- coding: utf-8 -*-

from odoo import fields, models


class EmsStrikeReason(models.Model):
    _name = "ems.strike.reason"
    _inherit = "ems.reason.catalog"
    _description = "Strike reason: predefined reasons a teacher can pick when issuing a strike."

    # Issue #463: a strike with this reason tells the family at once, whatever the company's
    # strike_family_notification_mode says (the minor / auth_share rule still decides who).
    notify_family_now = fields.Boolean(
        string="Notify the family at once",
        help="A strike with this reason always notifies the family immediately, whether or not the "
             "student was kicked out of class and whatever the general family notification setting says.")

    def _ems_seed_notify_family_now(self):
        """The reason of a student caught using a phone ships flagged (issue #463). Done here, once, by
        post_init_hook and the migration, and not from the reasons' data file: that file is applied
        again on every upgrade and would give back the flag the centre may have changed since."""
        self.env.ref('ems.strike_reason_device_misuse').notify_family_now = True
