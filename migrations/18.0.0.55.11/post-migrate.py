# -*- coding: utf-8 -*-
"""Issue #982: criteria C, D and E of the students' applications from what is declared and
validated. Applications whose scoring data is already frozen (a closed call) get criterion E from
the Erasmus+ history up to their call's closing date, and every student application's score is
recomputed with the new rules. Whatever the Erasmus team set by hand prevails, so it doesn't change.

Issue #989: the evaluations still open when reinforcement groups got their own sessions.

From now on the creation wizard adds a session per subject for each reinforcement group of the main
groups it opens. An evaluation opened before that has none, so the reinforcement's teachers cannot
grade their subject. This gives each reinforcement group the sessions its main group's open
evaluation already has, the same way the wizard does. An evaluation already in the board or beyond
is left alone: the reinforcement's grades are no longer entered there.
"""

from odoo import SUPERUSER_ID, api

from odoo.addons.ems.models.grades.grade_evaluation import DEFER_SYNC


def _score_applications(env):
    Application = env['ems.erasmus.application']
    Application.search([('audience', '=', 'student'), ('scoring_frozen_date', '!=', False)])._ems_freeze_first_mobility()
    students = Application.search([('audience', '=', 'student')])
    for field in Application._fields.values():
        if field.compute == '_compute_scores':
            env.add_to_compute(field, students)
    env.flush_all()

from odoo.addons.ems.models.grades.grade_evaluation import DEFER_SYNC


def _open_evaluation(main):
    """(round, allow_provisional) of the main group's evaluation in progress when every one of its
    sessions is still open, else None."""
    sessions = main.env["ems.grade_subject"].search([("group_id", "=", main.id), ("state", "!=", "final")])
    if not sessions:
        return None
    number = min(int(session.round) for session in sessions)
    current = sessions.filtered(lambda session: int(session.round) == number)
    if any(session.state != "open" for session in current):
        return None
    return str(number), current[0].allow_provisional


def _open_reinforcement_sessions(env):
    session_model = env["ems.grade_subject"].sudo().with_context(**{DEFER_SYNC: True})
    reinforcements = env["ems.group"].search([("group_type", "=", "reinforcement"), ("parent_group_ids", "!=", False)])
    data = env["ems.grade_evaluation_wizard_line"]._group_data(reinforcements)
    rounds = set()
    for group in reinforcements:
        subjects = data.get(group, {}).get("subjects", set())
        if not subjects:
            continue
        for main in group.parent_group_ids:
            evaluation = _open_evaluation(main)
            if not evaluation:
                continue
            number, allow_provisional = evaluation
            # Archived sessions keep their place (UNIQUE group, subject, round), so they count too.
            taken = session_model.with_context(active_test=False).search(
                [("group_id", "=", group.id), ("round", "=", number)]).subject_id
            missing = [subject for subject in subjects if subject not in taken]
            if missing and session_model._ems_create_group_sessions(group, missing, number, allow_provisional):
                rounds.add(number)
    if rounds:
        env["ems.grade_evaluation"]._ems_sync(list(rounds))


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _score_applications(env)
    _open_reinforcement_sessions(env)
