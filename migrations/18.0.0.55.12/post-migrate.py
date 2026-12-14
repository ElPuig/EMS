# -*- coding: utf-8 -*-
"""Issue #995: the PFI modules had no learning outcomes (RA) in the catalog, so their evaluation
sessions listed no students. The outcomes now come with data/cat; this gives their lines to the
sessions created before, as long as nobody has graded or commented anything in them."""

from odoo import SUPERUSER_ID, api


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
    fill_sessions_without_outcome_lines(api.Environment(cr, SUPERUSER_ID, {}))
