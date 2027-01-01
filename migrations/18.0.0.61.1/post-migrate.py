# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _count_discarded_hours(env)


def _count_discarded_hours(env):
    """Issue #1088: a discard reason says whether the discarded hours count as worked: all but a
    strike. What was discarded before is regularized where those hours still weigh on the teacher."""
    env['ems.absence_pending.discard_reason']._ems_seed_counts_as_worked()
    absences = env['ems.absence_pending']._ems_regularize_discarded()
    _logger.info("Issue #1088: the hours of %s discarded absences count as worked now: %s.", len(absences), absences.ids)
