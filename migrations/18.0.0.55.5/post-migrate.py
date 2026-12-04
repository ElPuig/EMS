# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def _refresh_grade_weights(env):
    """Issue #926: the grade lines of the evaluations not yet published kept the weights the
    planning had when they were created."""
    env["ems.grade_session"].search([])._ems_refresh_weights()


def _close_failed_modules(env):
    """Issues #927 and #933: a module failed by its learning outcomes has a definitive final grade
    even with the work placement still to be done. In the history only when every outcome is graded.
    No stored result changes from passed to not passed, nor the other way round."""
    open_lines = env["ems.grade_subject_line"].search([("session_state", "not in", ["published", "final"])])
    env.add_to_compute(open_lines._fields["computed_score"], open_lines)
    open_lines.modified(["computed_score"])

    Subject = env["ems.student.year_record.subject"]
    records = Subject.search([
        ("state", "=", "failed"), ("has_final", "=", False), ("internal_grade", "<", 5),
        ("is_convalidated", "=", False), ("outcome_record_ids", "!=", False)])
    for record in records.filtered(lambda record: all(record.outcome_record_ids.mapped("final_is_scored"))):
        final_grade, has_final = Subject._ems_final(
            record.internal_grade, True, record.external_grade, record.external_is_scored,
            record.internal_weight, record.external_weight)
        record.write({"final_grade": final_grade, "has_final": has_final})
    placement = Subject.search([("external_weight", ">", 0)])
    env.add_to_compute(Subject._fields["final_pending"], placement)


def _mark_whole_provisional_columns(env):
    """Issue #931: a column is provisional as a whole. One holding any provisional grade is ticked,
    so every grade of it is (nothing a teacher left pending becomes definitive)."""
    columns = env["ems.grade_outcome_line"]._read_group(
        [("is_provisional", "=", True)], groupby=["grade_session_id"], aggregates=["outcome_id:recordset"])
    for session, outcomes in columns:
        session.write({"provisional_outcome_ids": [(4, outcome.id) for outcome in outcomes]})
        session.grade_outcome_line_ids._ems_apply_column_mark()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    _refresh_grade_weights(env)
    _close_failed_modules(env)
    _mark_whole_provisional_columns(env)
