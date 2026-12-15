# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def _add_missing_outcome_lines(env):
    """Issue #997: an evaluation session built before its subject had outcomes (or a planning), or whose
    outcomes or planning changed afterwards, lacks the outcome lines the grid is made of, and nothing
    added them later. Gives every session not yet published the lines it lacks, from its planning's
    outcomes or the subject's; no grade is touched or removed."""
    sessions = env["ems.grade_subject"].with_context(active_test=False).search([])
    sessions._ems_sync_outcome_lines()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _add_missing_outcome_lines(env)
