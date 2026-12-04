# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def _refresh_grade_weights(env):
    """Issue #926: the grade lines of the evaluations not yet published kept the weights the
    planning had when they were created."""
    env["ems.grade_session"].search([])._ems_refresh_weights()


def _record_failed_placements(env):
    """Issue #927: a placement below 5 was kept as not informed and failed nothing. Recorded now as
    informed: the module is failed. Published and finalised evaluations keep what was published,
    except for the placement grade, which was already shown nowhere as a result."""
    lines = env["ems.grade_subject_line"].search([
        ("external_is_scored", "=", False), ("external_score", ">", 0), ("external_score", "<", 5)])
    lines.with_context(ems_em_grading=True).write({"external_is_scored": True})
    open_lines = env["ems.grade_subject_line"].search([("session_state", "not in", ["published", "final"])])
    env.add_to_compute(open_lines._fields["computed_score"], open_lines)
    open_lines.modified(["computed_score"])

    records = env["ems.student.year_record.subject"].search([("external_weight", ">", 0), ("is_convalidated", "=", False)])
    for record in records.filtered(lambda record: 0 < record.external_grade < 5 and not record.external_is_scored):
        record.apply_external_grade(record.external_grade)
    for record in records.filtered(lambda record: not record.has_final and record.internal_grade < 5
                                   and record.state == "failed" and record.outcome_record_ids.filtered("final_is_scored")):
        record.write({"final_grade": record.internal_grade, "has_final": True})
    env.add_to_compute(records._fields["final_pending"], records)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    _refresh_grade_weights(env)
    _record_failed_placements(env)
