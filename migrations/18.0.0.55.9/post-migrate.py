# -*- coding: utf-8 -*-
"""Issue #958: the evaluations (ems.grade_evaluation) of what already exists, with their subjects and
current board minutes linked.

Issue #951: the analysis tasks of the evaluations already in the board or ready to publish, where
the teachers can no longer write it."""

from odoo import SUPERUSER_ID, api


def _sync_evaluations(env):
    env["ems.grade_evaluation"]._ems_sync(
        env["ems.grade_subject"].search([]).mapped("round") + env["ems.grade_subject_line"].search([]).mapped("round"))


def _sync_analysis_tasks(env):
    env["ems.grade_subject"].search([("state", "in", ("board", "ready"))])._ems_sync_analysis_task()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _sync_evaluations(env)
    _sync_analysis_tasks(env)
