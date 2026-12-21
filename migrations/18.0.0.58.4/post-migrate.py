# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _name_the_step_of_the_tasks(api.Environment(cr, SUPERUSER_ID, {}))


def _name_the_step_of_the_tasks(env):
    """Issue #1056: "Home" finds a process's task by its step, which the tasks given until now do not say.
    The paths write it when they sync them; the calls do it every hour, the others only on a change."""
    for model, activity_type in (('ems.erasmus.call', 'ems.mail_activity_erasmus_call_step'),
                                 ('ems.erasmus.mobility', 'ems.mail_activity_erasmus_mobility_step'),
                                 ('ems.erasmus.group.mobility', 'ems.mail_activity_erasmus_group_step'),
                                 ('ems.erasmus.project', 'ems.mail_activity_erasmus_project_step')):
        activity_type = env.ref(activity_type)
        records = env[model].browse(env['mail.activity'].search([
            ('res_model', '=', model), ('activity_type_id', '=', activity_type.id)]).mapped('res_id')).exists()
        records._ems_sync_step_tasks(activity_type)
        _logger.info("Migration #1056: the step written on the tasks of %s %s.", len(records), model)
