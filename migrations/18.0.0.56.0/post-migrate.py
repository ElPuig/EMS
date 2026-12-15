# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def _add_missing_outcome_lines(env):
    """Issue #997: an evaluation session built before its subject had outcomes (or a planning), or whose
    outcomes or planning changed afterwards, lacks the outcome lines the grid is made of, and nothing
    added them later. Gives every session not yet published the lines it lacks, from its planning's
    outcomes or the subject's; no grade is touched or removed."""
    sessions = env["ems.grade_subject"].with_context(active_test=False).search([])
    sessions._ems_sync_outcome_lines()


def _flag_imported_year_records(cr):
    """Issue #998: the records of the academic history imported from a file before is_imported existed
    (the 2024-2025 history imported in August 2026) are flagged, so the secretariat may delete a wrong
    one. An import that set an external id left it under the '__import__' module, the only trace of how
    the record was created; a record EMS generated has none."""
    cr.execute("""
        UPDATE ems_student_year_record record
           SET is_imported = TRUE
          FROM ir_model_data data
         WHERE data.model = 'ems.student.year_record'
           AND data.module = '__import__'
           AND data.res_id = record.id
           AND record.is_imported IS NOT TRUE
    """)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _add_missing_outcome_lines(env)
    _flag_imported_year_records(cr)
