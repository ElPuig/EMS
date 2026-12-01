# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

# Seconds a membership change waits before it runs: Google needs a moment to know a brand-new
# account, and a schedule import rewrites many teaching rows of the same teacher in a row (the
# job's identity_key keeps only one waiting per employee).
GW_GROUP_SYNC_DELAY = 5 * 60
# Same trio as the other google_ws_* fields (see google_workspace_integration.py).
GW_FIELD_GROUPS = "base.group_system,hr.group_hr_user,ems.group_teacher"


class HrEmployeeGoogleGroups(models.Model):
    """Staff membership of Google groups (issue #708).

    EMS keeps the groups of the accounts it creates itself ('google_ws_groups_managed'): those of
    their departments and of the departments they teach for. Accounts that already existed are
    left alone while active, and every account leaves the groups of EMS's catalog when it is
    suspended, going back to them if reactivated."""
    _inherit = 'hr.employee'

    google_ws_groups_managed = fields.Boolean(
        string="Google groups kept by EMS", copy=False, readonly=True, groups=GW_FIELD_GROUPS)
    google_ws_group_ids = fields.Many2many(
        string="Google groups", comodel_name="ems.google_group", relation="hr_employee_ems_google_group_rel",
        column1="employee_id", column2="group_id", copy=False, readonly=True, groups=GW_FIELD_GROUPS,
        help="The Google groups EMS has added this employee to.")
    google_ws_removed_group_ids = fields.Many2many(
        string="Google groups left on suspension", comodel_name="ems.google_group",
        relation="hr_employee_ems_google_group_removed_rel", column1="employee_id", column2="group_id",
        copy=False, readonly=True, groups=GW_FIELD_GROUPS,
        help="The Google groups this employee was removed from when the account was suspended. "
             "Reactivating the account adds them back.")
    # The departments last taught for, kept while there is no teaching at all (course transition,
    # schedule not loaded yet) so nobody loses their groups in between.
    google_ws_taught_department_ids = fields.Many2many(
        string="Departments last taught for", comodel_name="hr.department",
        relation="hr_employee_gw_taught_department_rel", column1="employee_id", column2="department_id",
        copy=False, readonly=True, groups=GW_FIELD_GROUPS)

    def write(self, vals):
        result = super().write(vals)
        if vals.keys() & {'department_id', 'managing_department_ids'}:
            self._gw_enqueue_managed_groups()
        return result

    def action_sync_google_groups(self):
        """"Sync Google groups": run now what the background job does, e.g. after fixing a group.
        Offered whenever that job has something to keep: a suspended account (leaving its
        groups), or an active one that EMS keeps or that still has groups to go back to."""
        self.ensure_one()
        if not self._gw()._gw_user_manages_staff_accounts():
            raise AccessError(_("You are not allowed to change the Google groups of the staff."))
        if not self.env.company.google_ws_enabled:
            raise UserError(_("The Google Workspace integration is not enabled."))
        employee = self.sudo()
        pending = employee.google_ws_groups_managed or employee.google_ws_removed_group_ids
        if not (employee.google_ws_state == 'suspended'
                or (employee.google_ws_state in ('active', 'pending_user') and pending)):
            raise UserError(_("EMS does not keep the Google groups of %s.", self.name))
        self._gw_apply_groups()

    @api.model
    def _gw_enqueue_group_changes(self, domain):
        """Queue the sync of the managed employees matching `domain`, after a configuration change."""
        if self.env.company.google_ws_enabled:
            self.sudo().search([('google_ws_groups_managed', '=', True)] + domain)._gw_enqueue_managed_groups()

    def _gw_enqueue_managed_groups(self):
        """Queue the sync of those among these employees whose groups EMS keeps, once per
        transaction: a schedule import writes hundreds of teaching rows one by one, and queuing
        on each cost a dozen queries (the job reads the final state anyway)."""
        if not self.env.company.google_ws_enabled:
            return
        managed = self.sudo().filtered('google_ws_groups_managed')
        if not managed:
            return
        data = self.env.cr.precommit.data
        pending = data.get('ems.google_groups_pending')
        if pending is None:
            pending = data['ems.google_groups_pending'] = set()
            employees = self.env['hr.employee'].sudo()
            self.env.cr.precommit.add(
                lambda: employees.browse(sorted(pending)).exists()._gw_enqueue_groups(GW_GROUP_SYNC_DELAY))
        pending.update(managed.ids)

    def _gw_enqueue_groups(self, delay=None):
        """Queue '_gw_apply_groups' for these employees. Nothing to do until the catalog has a group."""
        if not self or not self.env.company.google_ws_enabled or not self._gw_group_catalog(limit=1):
            return
        for employee in self.sudo().filtered(lambda e: e.employee_type in ('teacher', 'asp') and e.work_email):
            employee.with_delay(
                eta=delay,
                identity_key='gw_emp_groups_%s' % employee.id,
                description="Google groups: %s" % employee.name,
            )._gw_apply_groups()

    def _gw_group_catalog(self, domain=(), limit=None):
        return self.env['ems.google_group'].sudo().with_context(active_test=False).search(
            list(domain), limit=limit)

    def _gw_apply_groups(self):
        """Bring the Google groups in line with the employee as they are now (queue_job target):
        out of the catalog's groups while suspended; otherwise back into the ones left on
        suspension and, for a managed account, into those '_gw_desired_groups' gives."""
        if not self.exists():
            return
        self.ensure_one()
        # active_test off: an archived group is still one the employee may be in.
        employee = self.sudo().with_context(active_test=False)
        if (not self.env.company.google_ws_enabled or employee.employee_type not in ('teacher', 'asp')
                or not employee.work_email):
            return
        changes = {'added': [], 'removed': [], 'failed': []}
        if employee.google_ws_suspended:
            employee._gw_leave_groups(changes)
        else:
            employee._gw_restore_groups(changes)
            if employee.google_ws_groups_managed:
                employee._gw_sync_groups(changes)
        employee._gw_post_group_changes(changes)

    def _gw_change_membership(self, group, changes, join):
        """Add the employee to `group` or remove them, noting it in `changes`. Returns
        (changed, error), as 'google.workspace.mixin._gw_group_call'."""
        gw = self.env['google.workspace.mixin']
        method = gw._gw_group_add_member if join else gw._gw_group_remove_member
        changed, error = method(group.email, self.work_email)
        if error:
            changes['failed'].append(f"{group.email}: {error}")
        elif changed:
            changes['added' if join else 'removed'].append(group.email)
        return changed, error

    def _gw_leave_groups(self, changes):
        # The service account cannot ask Google which groups an account is in, so every listed
        # group is tried and "not a member" tells them apart. While only simulated, just the
        # ones EMS itself added are known.
        simulated = self.env['google.workspace.mixin']._gw_groups_mode() == 'simulated'
        candidates = self.google_ws_group_ids if simulated else self._gw_group_catalog()
        for group in candidates - self.google_ws_removed_group_ids:
            changed, _error = self._gw_change_membership(group, changes, join=False)
            if changed:
                self.write({'google_ws_removed_group_ids': [(4, group.id)]})

    def _gw_restore_groups(self, changes):
        for group in self.google_ws_removed_group_ids:
            _changed, error = self._gw_change_membership(group, changes, join=True)
            if not error:
                self.write({'google_ws_removed_group_ids': [(3, group.id)]})

    def _gw_sync_groups(self, changes):
        taught = self.teaching_ids.group_id.managing_department_ids
        if taught and taught != self.google_ws_taught_department_ids:
            self.write({'google_ws_taught_department_ids': [(6, 0, taught.ids)]})
        desired = self._gw_desired_groups()
        applied = self.google_ws_group_ids
        for group in desired - applied:
            _changed, error = self._gw_change_membership(group, changes, join=True)
            if not error:
                self.write({'google_ws_group_ids': [(4, group.id)]})
        # Only what EMS added, and an archived group is left as it is.
        for group in (applied - desired).filtered('active'):
            _changed, error = self._gw_change_membership(group, changes, join=False)
            if not error:
                self.write({'google_ws_group_ids': [(3, group.id)]})

    def _gw_desired_groups(self):
        """The groups a managed account belongs to: those of the employee's department, of the
        departments also managing them and of the departments last taught for (refreshed by
        '_gw_sync_groups'), each with the departments above it. Another source of members (e.g.
        tutors) would be added here."""
        self.ensure_one()
        employee = self.sudo()
        departments = (employee.department_id | employee.managing_department_ids
                       | employee.google_ws_taught_department_ids)
        return departments._ems_with_ancestors().google_group_ids.filtered('active')

    def _gw_post_group_changes(self, changes):
        if not any(changes.values()):
            return
        lines = []
        if changes['added']:
            lines.append(_("added to %s", ", ".join(sorted(changes['added']))))
        if changes['removed']:
            lines.append(_("removed from %s", ", ".join(sorted(changes['removed']))))
        if changes['failed']:
            lines.append(_("could not be changed: %s", "; ".join(sorted(changes['failed']))))
        simulated = self.env['google.workspace.mixin']._gw_groups_mode() == 'simulated'
        self.message_post(body=_("Google groups%(simulated)s: %(changes)s.",
                                 simulated=_(" [simulated]") if simulated else '',
                                 changes="; ".join(lines)))
