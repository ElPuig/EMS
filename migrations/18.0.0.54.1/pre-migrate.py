# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _team_secretary_to_member(cr)


def _team_secretary_to_member(cr):
    """Issue #907: an improvement team only has a facilitator and its members, as it is registered
    in AGAI. Whoever was written down as its secretary stays in the team as a member."""
    cr.execute("UPDATE ems_minute_member_line SET team_role = 'member' WHERE team_role = 'secretary'")
    if cr.rowcount:
        _logger.info("Issue #907: %s team secretaries became members.", cr.rowcount)
