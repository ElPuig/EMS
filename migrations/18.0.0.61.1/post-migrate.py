# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _count_discarded_hours(env)
    _correct_next_course_dates(env)


def _count_discarded_hours(env):
    """Issue #1088: a discard reason says whether the discarded hours count as worked: all but a
    strike. What was discarded before is regularized where those hours still weigh on the teacher."""
    env['ems.absence_pending.discard_reason']._ems_seed_counts_as_worked()
    absences = env['ems.absence_pending']._ems_regularize_discarded()
    _logger.info("Issue #1088: the hours of %s discarded absences count as worked now: %s.", len(absences), absences.ids)


def _correct_next_course_dates(env):
    """Issue #1096: the classes created by a timetable change since January were dated in the next
    course, so the roll-call didn't offer them."""
    templates = env['ems.attendance_template']._ems_correct_next_course_dates()
    _logger.info("Issue #1096: %s classes dated in the next course corrected: %s.", len(templates), templates.ids)
