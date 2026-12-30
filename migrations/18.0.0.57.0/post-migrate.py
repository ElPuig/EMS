# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _rearchive_ex_students_with_portal(cr):
    """Issue #1013: the 18.0.0.49.3 migration (#833) reactivated archived ex-students by giving
    them a portal user; res.partner._ems_rearchive_ex_students_with_portal() revokes it and
    archives them again. A clean installation never ran 49.3, so post_init_hook needs nothing."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    archived, issues = env['res.partner']._ems_rearchive_ex_students_with_portal()
    _logger.info("Migration #1013: %s ex-student(s) archived again after #833 reactivated them.",
                 len(archived))
    for issue in issues:
        _logger.info("Migration #1013: %s", issue)


def _boards_back_in_person(cr):
    """Issue #1015: starting a board failed when its room was taken, so some were marked as online,
    which reserves no room. No board has been held online. SQL on purpose: through the ORM the
    reservation of an hour already gone would be made again."""
    cr.execute("UPDATE ems_minute SET modality = 'in-person' WHERE grade_round IS NOT NULL AND modality = 'online'")


def _unblock_reinforcement_evaluations(env):
    """Issue #1019: finishing a board left its students' reinforcement groups in the board."""
    env["ems.grade_subject"].search(
        [("group_id.group_type", "=", "reinforcement"), ("state", "=", "board")]).evaluation_id._ems_reinforcement_ready()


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
    _rearchive_ex_students_with_portal(cr)
    _boards_back_in_person(cr)
    env = api.Environment(cr, SUPERUSER_ID, {})
    _unblock_reinforcement_evaluations(env)
    _transfer_management(env)
