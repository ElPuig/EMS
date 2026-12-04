# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def _refresh_grade_weights(env):
    """Issue #926: the grade lines of the evaluations not yet published kept the weights the
    planning had when they were created."""
    env["ems.grade_session"].search([])._ems_refresh_weights()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    _refresh_grade_weights(env)
