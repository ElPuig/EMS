# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api, fields


def _refresh_interview_tasks(env):
    """Issue #1043: the task of an interview now says its time and place, and follows its date. The
    open tasks of the interviews still to come get both; those of past interviews keep their date,
    which their evaluator may have postponed."""
    env['ems.erasmus.interview'].search([
        ('state', '=', 'draft'), ('interview_date', '>', fields.Datetime.now()),
    ])._ems_refresh_activities()


def migrate(cr, version):
    _refresh_interview_tasks(api.Environment(cr, SUPERUSER_ID, {}))
