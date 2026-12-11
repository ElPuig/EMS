# -*- coding: utf-8 -*-
"""Issue #982: criteria C, D and E of the students' applications from what is declared and
validated. Applications whose scoring data is already frozen (a closed call) get criterion E from
the Erasmus+ history up to their call's closing date, and every student application's score is
recomputed with the new rules. Whatever the Erasmus team set by hand prevails, so it doesn't change."""

from odoo import SUPERUSER_ID, api


def _score_applications(env):
    Application = env['ems.erasmus.application']
    Application.search([('audience', '=', 'student'), ('scoring_frozen_date', '!=', False)])._ems_freeze_first_mobility()
    students = Application.search([('audience', '=', 'student')])
    for field in Application._fields.values():
        if field.compute == '_compute_scores':
            env.add_to_compute(field, students)
    env.flush_all()


def migrate(cr, version):
    _score_applications(api.Environment(cr, SUPERUSER_ID, {}))
