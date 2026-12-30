# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)

# The centre's process map: who owns each process (as in data/custom/quality/ems.quality.process.csv).
PROCESS_OWNERS = {
    'quality_process_pe1': 'role_director',
    'quality_process_pe2': 'role_director',
    'quality_process_pe3': 'role_quality',
    'quality_process_pc1': 'role_secretary',
    'quality_process_pc2': 'role_dhos',
    'quality_process_pc3': 'role_secretary',
    'quality_process_ps1': 'role_director',
    'quality_process_ps2': 'role_secretary',
}


def migrate(cr, version):
    _set_process_owners(cr)
    env = api.Environment(cr, SUPERUSER_ID, {})
    _move_common_data_to_evaluations(env)
    env['ems.convalidation.info_reason']._ems_seed_requires_verification()
    _convert_information_requests(env)
    # Issue #1091 before the analyses of #924, whose figures count these students apart.
    env['ems.convalidation.line']._ems_backfill_requested()
    _create_department_analyses(env)


def _set_process_owners(cr):
    """Issue #889: ems.quality.process gets its owner. The processes already there are frozen
    (data/custom/), so their CSV's new column reaches only a clean install. An owner already chosen in
    the app stays."""
    updated = 0
    for process, role in PROCESS_OWNERS.items():
        cr.execute("""
            UPDATE ems_quality_process process
               SET owner_role_id = role.res_id
              FROM ir_model_data data, ir_model_data role
             WHERE data.model = 'ems.quality.process' AND data.module = '__import__' AND data.name = %s
               AND role.model = 'ems.role' AND role.module = 'ems' AND role.name = %s
               AND process.id = data.res_id AND process.owner_role_id IS NULL
        """, (process, role))
        updated += cr.rowcount
    _logger.info("Issue #889: owner set on %s quality processes.", updated)


def _move_common_data_to_evaluations(env):
    """Issue #964: the claims period and "orientative grades allowed" move from each session to its
    group's evaluation, and a session apart from the rest of its group takes the evaluation's state."""
    cr = env.cr
    if not column_exists(cr, 'ems_grade_subject', 'allow_provisional'):
        return
    cr.execute("""
        UPDATE ems_grade_evaluation AS evaluation
           SET claim_date_from = common.claim_date_from, claim_date_to = common.claim_date_to,
               allow_provisional = common.allow_provisional
          FROM (SELECT evaluation_id, MIN(claim_date_from) AS claim_date_from, MAX(claim_date_to) AS claim_date_to,
                       BOOL_OR(COALESCE(allow_provisional, FALSE)) AS allow_provisional
                  FROM ems_grade_subject GROUP BY evaluation_id) AS common
         WHERE common.evaluation_id = evaluation.id
    """)
    _logger.info("Migration #964: %s evaluations take the claims period of their sessions.", cr.rowcount)
    cr.execute("""
        UPDATE ems_grade_subject AS session SET state = evaluation.state
          FROM ems_grade_evaluation AS evaluation
         WHERE evaluation.id = session.evaluation_id AND session.state IS DISTINCT FROM evaluation.state
     RETURNING session.id
    """)
    moved = [row[0] for row in cr.fetchall()]
    if moved:
        _logger.warning("Migration #964: sessions %s were not in the state of their evaluation and now are.", moved)
        cr.execute("""
            UPDATE ems_grade_subject_line AS line SET evaluation_state = session.state
              FROM ems_grade_subject AS session WHERE session.id = line.grade_subject_id AND session.id IN %s
        """, [tuple(moved)])
    cr.execute("""
        ALTER TABLE ems_grade_subject DROP COLUMN claim_date_from, DROP COLUMN claim_date_to, DROP COLUMN allow_provisional
    """)
    env.invalidate_all()
    env['ems.grade_evaluation']._ems_sync([value for value, _label in env['ems.grade_subject']._fields['round'].selection])


def _convert_information_requests(env):
    """Issue #1080: a request asked for one reason and a text, and now for a list of documents. The last
    one of each request becomes a document to attach on the portal, as it was: pending while the request
    still waits for it, received otherwise. No request changes its state."""
    cr = env.cr
    if not column_exists(cr, 'ems_convalidation', 'info_request'):
        return
    cr.execute("""
        INSERT INTO ems_convalidation_document
                    (convalidation_id, reason_id, details, requires_verification, state, is_superseded,
                     create_uid, create_date, write_uid, write_date)
             SELECT id, COALESCE(info_request_reason_id, %s), NULLIF(TRIM(info_request), ''), FALSE,
                    CASE WHEN state = 'documentation' THEN 'pending' ELSE 'received' END, FALSE,
                    %s, NOW() AT TIME ZONE 'UTC', %s, NOW() AT TIME ZONE 'UTC'
               FROM ems_convalidation AS request
              WHERE (info_request_reason_id IS NOT NULL OR NULLIF(TRIM(info_request), '') IS NOT NULL)
                AND NOT EXISTS (SELECT 1 FROM ems_convalidation_document WHERE convalidation_id = request.id)
    """, [env.ref('ems.convalidation_info_reason_other').id, SUPERUSER_ID, SUPERUSER_ID])
    _logger.info("Migration #1080: %s convalidation information requests converted to documents.", cr.rowcount)


def _create_department_analyses(env):
    """Issue #924: the transversal subjects get the department that analyses them, and the evaluations
    already past their board ask their departments' chiefs for the analysis."""
    env["ems.subject"]._backfill_analysis_department()
    env["ems.grade_department_analysis"]._ems_sync(env["ems.grade_subject"].search([]))
