# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _mark_call_openings(env)
    _freeze_erasmus_targets(env)


def _mark_call_openings(env):
    """Issue #1044: the notice of a call's opening counts as diffusion, once per call; the closing
    reminders EMS recorded until now stay in the list and stop counting. Both were recorded alike,
    told apart by their name, in the centre's language of the day."""
    Diffusion = env['ems.erasmus.diffusion']
    openings = Diffusion.search([
        ('is_automatic', '=', True), ('call_id', '!=', False), '|', '|', ('name', '=like', 'Notice of the open call:%'),
        ('name', '=like', 'Avís de convocatòria oberta:%'), ('name', '=like', 'Aviso de convocatoria abierta:%')],
        order='date, id')
    first = Diffusion.union(*(actions[:1] for actions in openings.grouped('call_id').values()))
    first.is_opening = True
    _logger.info("Migration #1044: %s openings of a call count as diffusion.", len(first))


def _freeze_erasmus_targets(env):
    """The courses with a definitive list already published keep their target students from now: the
    day it was published nobody counted them for the whole course."""
    resolutions = env['ems.erasmus.resolution'].search([('kind', '=', 'definitive'), ('state', '=', 'published')])
    calls = resolutions.call_id.filtered(lambda call: call.audience == 'student')
    courses = calls.course_id | resolutions.group_mobility_id.course_id
    courses._ems_freeze_erasmus_target()
    _logger.info("Migration #1044: Erasmus+ target students kept for %s course(s).", len(courses))
