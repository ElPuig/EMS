# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def _claims_period_to_datetimes(env):
    """Issue #1031: the claims period of an evaluation session had two dates and now has a time too.
    Odoo has already turned the columns into timestamps, reading each date as midnight UTC: the
    period keeps covering the same days, from the first second of the first one (the centre's
    timezone) to the last second of the last one."""
    datetime_utils = env["ems.datetime_utils"]
    env.cr.execute("""
        SELECT id, claim_date_from::date, claim_date_to::date
          FROM ems_grade_subject
         WHERE claim_date_from IS NOT NULL OR claim_date_to IS NOT NULL
    """)
    for session_id, date_from, date_to in env.cr.fetchall():
        env.cr.execute(
            "UPDATE ems_grade_subject SET claim_date_from = %s, claim_date_to = %s WHERE id = %s",
            (datetime_utils.start_of_local_day(date_from) if date_from else None,
             datetime_utils.end_of_local_day(date_to) if date_to else None,
             session_id))


def migrate(cr, version):
    _claims_period_to_datetimes(api.Environment(cr, SUPERUSER_ID, {}))
