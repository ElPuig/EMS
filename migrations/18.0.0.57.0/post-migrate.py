# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _transfer_management(env):
    """Issue #1007: "Also managed by the departments" (several departments, only for guard duties)
    became "Management transferred to" (one area, which takes the teacher over). Each teacher with
    departments of one other area named is transferred to it, through the ORM so their open tasks are
    handed over too. The old field's table is still there at this point of the upgrade."""
    cr = env.cr
    cr.execute("SELECT to_regclass('hr_employee_managing_department_rel')")
    if not cr.fetchone()[0]:
        return
    cr.execute("SELECT hr_employee_public_id, hr_department_id FROM hr_employee_managing_department_rel")
    named = {}
    for employee_id, department_id in cr.fetchall():
        named.setdefault(employee_id, []).append(department_id)
    for employee in env["hr.employee"].with_context(active_test=False).browse(named).exists():
        departments = env["hr.department"].browse(named[employee.id])
        areas = env["hr.department"].union(*[department._top_level_department() for department in departments])
        areas -= employee.department_id._top_level_department()
        if len(areas) == 1:
            employee.write({"transferred_area_id": areas.id})
        elif areas:
            _logger.warning(
                "Employee %s was also managed by departments of several areas (%s): set \"Management "
                "transferred to\" on their form by hand.", employee.id, areas.ids,
            )


def migrate(cr, version):
    _transfer_management(api.Environment(cr, SUPERUSER_ID, {}))
