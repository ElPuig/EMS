# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _create_department_analyses(env)


def _create_department_analyses(env):
    """Issue #924: the transversal subjects get the department that analyses them, and the evaluations
    already past their board ask their departments' chiefs for the analysis."""
    env["ems.subject"]._backfill_analysis_department()
    env["ems.grade_department_analysis"]._ems_sync(env["ems.grade_subject"].search([]))
