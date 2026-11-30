# -*- coding: utf-8 -*-
import logging

from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _walkout_phase_hours_to_school_days(cr)


def _walkout_phase_hours_to_school_days(cr):
    """Issue #839: the hours each phase of a student walkout lasted become the least school days of the
    group vote and of the joining (24 hours were one school day), in the settings and in the proposals
    already made. The old columns still exist at this point (Odoo drops them after the migration).
    A clean install, and an installation older than the walkouts, have none: the defaults (1) apply."""
    for table, hours, vote, join in (
            ('res_company', 'walkout_phase_hours', 'walkout_vote_min_days', 'walkout_join_min_days'),
            ('ems_student_walkout', 'phase_hours', 'vote_min_days', 'join_min_days')):
        if not column_exists(cr, table, hours):
            continue
        cr.execute(f"""
            UPDATE {table}
               SET {vote} = GREATEST(1, ROUND({hours} / 24.0)), {join} = GREATEST(1, ROUND({hours} / 24.0))
             WHERE {hours} IS NOT NULL
        """)
        _logger.info("Migration #839: %s %s row(s) moved from phase hours to school days.", cr.rowcount, table)
