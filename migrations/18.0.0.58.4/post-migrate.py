# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _name_the_step_of_the_tasks(env)
    _leave_only_real_dates(env)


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


def _leave_only_real_dates(env):
    """Issue #1056: the tasks EMS gave without a deadline have the day they were given, and "Home" would
    say they were due. The EU Survey's get its own deadline; the rest that have none, no date. A step's
    task already says it (above), and one added by hand (not `automated`) keeps the date somebody chose."""
    tasks = env['mail.activity'].search([
        ('res_model', 'in', env['ems.erasmus.pending']._ems_models()), ('automated', '=', True),
        ('ems_step_key', '=', False), ('ems_undated', '=', False)])
    documents = env.ref('ems.mail_activity_erasmus_documents')
    undated = tasks.browse()
    for task in tasks:
        record = env[task.res_model].browse(task.res_id)
        if hasattr(record, '_ems_activity_deadline'):
            deadline = record._ems_activity_deadline()
        elif task.activity_type_id == documents:
            deadline = record._ems_documents_deadline()
        else:
            deadline = False
        if not deadline:
            undated |= task
    undated.write({'ems_undated': True})
    mobilities = env['ems.erasmus.mobility'].search([('eu_survey_state', '=', 'done')])
    mobilities._ems_date_eu_survey_tasks()
    _logger.info("Migration #1056: %s tasks without a deadline, of %s; the EU Survey's of %s mobilities, by theirs.",
                 len(undated), len(tasks), len(mobilities))
