# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    _boards_back_in_person(cr)
    _unblock_reinforcement_evaluations(api.Environment(cr, SUPERUSER_ID, {}))


def _unblock_reinforcement_evaluations(env):
    """Issue #1019: finishing a board left its students' reinforcement groups in the board."""
    env["ems.grade_subject"].search(
        [("group_id.group_type", "=", "reinforcement"), ("state", "=", "board")])._ems_reinforcement_ready()


def _boards_back_in_person(cr):
    """Issue #1015: starting a board failed when its room was taken, so some were marked as online,
    which reserves no room. No board has been held online. SQL on purpose: through the ORM the
    reservation of an hour already gone would be made again."""
    cr.execute("UPDATE ems_minute SET modality = 'in-person' WHERE grade_round IS NOT NULL AND modality = 'online'")
