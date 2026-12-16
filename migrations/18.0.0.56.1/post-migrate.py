# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _rearchive_ex_students_with_portal(cr)
    _restore_board_modality(cr)


def _rearchive_ex_students_with_portal(cr):
    """Issue #1013: the 18.0.0.49.3 migration (#833) reactivated archived ex-students by giving
    them a portal user; res.partner._ems_rearchive_ex_students_with_portal() revokes it and
    archives them again. A clean installation never ran 49.3, so post_init_hook needs nothing."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    archived, issues = env['res.partner']._ems_rearchive_ex_students_with_portal()
    _logger.info("Migration #1013: %s ex-student(s) archived again after #833 reactivated them.",
                 len(archived))
    for issue in issues:
        _logger.info("Migration #1013: %s", issue)


def _restore_board_modality(cr):
    """Issue #1015: starting a board failed when its room was taken, so some were marked as online,
    which reserves no room. No board has been held online. SQL on purpose: through the ORM the
    reservation of an hour already gone would be made again."""
    cr.execute("UPDATE ems_minute SET modality = 'in-person' WHERE grade_round IS NOT NULL AND modality = 'online'")
