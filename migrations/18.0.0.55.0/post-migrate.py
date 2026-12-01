# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _grant_staff_schedules_group(env)


def _grant_staff_schedules_group(env):
    """Issue #899: the Secretary role now grants 'ems.group_asp_schedule_manager' too. Whoever
    already holds the role gets it; a clean install has nobody holding it yet, and assigning it
    grants the group."""
    holders = env.ref('ems.role_secretary').with_context(active_test=False).employee_ids
    holders = env['hr.employee'].with_context(active_test=False).browse(holders.ids)
    holders._sync_security_groups()
    _logger.info("Staff schedules group granted to the Secretary role's holders: %s", holders.mapped('name'))
