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

Issue #992: the own calendar of a staff (ASP) member made before the staff flag existed is flagged and its
blocks typed as a working day.

Issue #995: the evaluation sessions of the PFI modules, created before their learning outcomes (RA) came with
data/cat, get their lines, as long as nobody has graded or commented anything in them.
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


def _fix_staff_calendars_without_the_staff_flag(env):
    """Issue #992: the own calendar of a staff (ASP) member made before the staff flag existed was
    never flagged, so the blocks saved on it had no type and the Schedule tab hid them while its
    hours summary still counted them. Flags those calendars and types their blocks as a working day."""
    work = env.ref("ems.non_teaching_work")
    env.cr.execute("""
        UPDATE resource_calendar calendar SET is_asp_schedule = TRUE
          FROM hr_employee employee
         WHERE calendar.employee_id = employee.id AND employee.resource_calendar_id = calendar.id
           AND employee.employee_type = 'asp' AND calendar.is_asp_schedule IS NOT TRUE""")
    env.cr.execute("""
        UPDATE resource_calendar_attendance attendance SET non_teaching = %s
          FROM resource_calendar calendar
         WHERE attendance.calendar_id = calendar.id AND calendar.is_asp_schedule AND calendar.employee_id IS NOT NULL
           AND attendance.non_teaching IS NULL AND attendance.subject_id IS NULL""", [work.id])


def fill_sessions_without_outcome_lines(env):
    """Rebuild the lines (subject and outcome) of the sessions whose subject now has outcomes but
    that hold no outcome line and no teacher input yet; any other session is left as it is."""
    Session = env["ems.grade_subject"].with_context(active_test=False)
    candidates = Session.search([
        ("subject_id.outcome_ids", "!=", False),
        ("grade_subject_line_ids", "!=", False),
        ("grade_outcome_line_ids", "=", False),
    ])
    touched = Session.search([
        ("id", "in", candidates.ids),
        "|", "|", "|",
        ("grade_subject_line_ids.is_overridden", "=", True),
        ("grade_subject_line_ids.internal_is_scored", "=", True),
        ("grade_subject_line_ids.has_final", "=", True),
        ("grade_subject_line_ids.notes", "!=", False),
    ])
    (candidates - touched).fill_students()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _score_applications(env)
    _open_reinforcement_sessions(env)
    _fix_staff_calendars_without_the_staff_flag(env)
    fill_sessions_without_outcome_lines(env)
