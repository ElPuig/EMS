# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['ems.convalidation.info_reason']._ems_seed_requires_verification()
    _convert_information_requests(env)
    # Issue #1091 before the analyses of #924, whose figures count these students apart.
    env['ems.convalidation.line']._ems_backfill_requested()
    _create_department_analyses(env)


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
