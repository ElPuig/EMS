# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _seed_phone_storage(cr)


def _seed_phone_storage(cr):
    """Issue #463: the levels that store their phones (ESO and CFGM) and the strike reason of a
    student caught using a phone start as the centre asked; the same as post_init_hook does on a new
    installation. From then on the centre sets them in Settings and on the reason's form. Not done
    from the data files: the reasons' file is applied again on every upgrade and would give back the
    flag the centre may have changed. The 'phone' authorization form is a new row of data/custom,
    which the upgrade creates by itself."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company']._ems_seed_phone_storage_levels()
    env['ems.strike.reason']._ems_seed_notify_family_now()
    # The form was created by the data load, before the levels were chosen, so it reached no open
    # enrollment: attach it now to those of the levels that store their phones.
    declaration = env.ref('__import__.auth_template_phone', raise_if_not_found=False)
    if declaration:
        declaration.action_apply_to_open_enrollments()
    _logger.info("Migration #463: phone storage levels and strike reason seeded.")
