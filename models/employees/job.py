# -*- coding: utf-8 -*-

from odoo import api, models, fields
from . import employee

class ems_job(models.Model):
    _inherit = "hr.job"

    employee_type = fields.Selection(string="Employee Type", selection=employee.employee_types)
    group_id = fields.Many2one(
        string="Security Group", comodel_name="res.groups",
        # Setting it grants permissions, and Odoo lets any HR officer write a job position.
        groups="ems.group_academic_admin,base.group_system", copy=False,
        help="If set, employees with this job position will be automatically added to this security group.")

    @api.model_create_multi
    def create(self, vals_list):
        jobs = super().create(vals_list)
        # Odoo does not apply a field's 'groups' on create, nor to a default taken from the context.
        if jobs.sudo().group_id:
            jobs.check_field_access_rights('write', ['group_id'])
        return jobs

    def write(self, vals):
        # Only a real change: every upgrade rewrites the catalog's positions as they are.
        changed = self.filtered(lambda job: job.sudo().group_id.id != vals['group_id']) if 'group_id' in vals else self.browse()
        holders, previous_groups = changed._ems_holders_groups()
        res = super().write(vals)
        holders._sync_security_groups(previous_groups)
        return res

    def unlink(self):
        holders, previous_groups = self._ems_holders_groups()
        res = super().unlink()
        holders._sync_security_groups(previous_groups)
        return res

    def _ems_holders_groups(self):
        """The employees holding these positions, archived ones included, and the groups their
        roles and position grant them now: what '_sync_security_groups()' needs after a change."""
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        holders = Employee.search([('job_id', 'in', self.ids)]) if self else Employee
        return holders, {holder.id: holder._ems_role_job_groups() for holder in holders}
