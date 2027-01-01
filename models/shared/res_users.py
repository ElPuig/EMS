# -*- coding: utf-8 -*-

from odoo import api, models


class ResUsersTopAdmin(models.Model):
    _inherit = 'res.users'

    def _ems_is_top_admin(self):
        """Whether this user is the administrator at the top of the permission pyramid, above
        Direction: the system's (base.group_system) or the academic one. Judges the user alone,
        for checks that may run in sudo; elsewhere, see ems.base.get_user_is_top_admin()."""
        self.ensure_one()
        return self.has_group('base.group_system') or self.has_group('ems.group_academic_admin')

    @api.model
    def _search(self, domain, *args, **kwargs):
        # Odoo joins the contacts' table without asking them who may search by what (issue #544).
        self._ems_check_domain_access(domain)
        return super()._search(domain, *args, **kwargs)
