# -*- coding: utf-8 -*-
import logging

from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _walkout_phase_hours_to_limits(cr)


def _walkout_phase_hours_to_limits(cr):
    """Issue #839: the hours each phase of a student walkout lasted become the most the group vote may
    last and the least the joining lasts (its own minimum keeps the default, one hour). The old column
    still exists at this point (Odoo drops it after the migration). A clean install, and an installation
    older than the walkouts, have none: the defaults apply."""
    if not column_exists(cr, 'res_company', 'walkout_phase_hours'):
        return
    cr.execute("""
        UPDATE res_company
           SET walkout_vote_max_hours = GREATEST(1, walkout_phase_hours),
               walkout_join_min_hours = GREATEST(1, walkout_phase_hours)
         WHERE walkout_phase_hours IS NOT NULL
    """)
    _logger.info("Migration #839: %s compan(ies) moved from the phase hours to the new limits.", cr.rowcount)
