# -*- coding: utf-8 -*-

from odoo import models


class IrActionsServer(models.Model):
    """The Erasmus+ scheduled actions run in the centre language (issues #999 and #1002): they run as
    OdooBot, whose own language is English, and what they write stays in a record's history or in
    somebody's tasks. Here for all of them, not in each one, and not on ir.cron: its "Run Manually"
    drops the context before running the action. What goes to one person (an email, a notice) is
    still written in that person's language."""
    _inherit = 'ir.actions.server'

    def run(self):
        if self and all(action.usage == 'ir_cron' and (action.model_id.model or '').startswith('ems.erasmus.')
               for action in self.sudo()):
            self = self.with_env(self.env['res.company']._ems_centre_env())
        return super(IrActionsServer, self).run()
