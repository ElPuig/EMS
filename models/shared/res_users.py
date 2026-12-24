# -*- coding: utf-8 -*-

from odoo import models


class ResUsersTopAdmin(models.Model):
    _inherit = 'res.users'

    def _ems_is_top_admin(self):
        """Whether this user is the administrator at the top of the permission pyramid, above
        Direction: the system's (base.group_system) or the academic one. Judges the user alone,
        for checks that may run in sudo; elsewhere, see ems.base.get_user_is_top_admin()."""
        self.ensure_one()
        return self.has_group('base.group_system') or self.has_group('ems.group_academic_admin')
