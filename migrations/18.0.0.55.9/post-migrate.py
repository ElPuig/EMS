# -*- coding: utf-8 -*-
"""Issue #958: the evaluations (ems.grade_evaluation) of what already exists, with their subjects and
current board minutes linked."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["ems.grade_evaluation"]._ems_sync(
        env["ems.grade_subject"].search([]).mapped("round") + env["ems.grade_subject_line"].search([]).mapped("round"))
