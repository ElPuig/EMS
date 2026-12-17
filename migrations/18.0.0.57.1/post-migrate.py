# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api

OLD_DEADLINE = """<strong t-out="object.escalation_deadline" t-options="{'widget': 'date'}"/>"""
NEW_DEADLINE = """<strong t-out="object.env['ems.datetime_utils'].format_local_datetime(object.escalation_deadline)"/>"""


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


def _fix_claim_answered_stale_translations(cr):
    """Issue #1031: the "Grade claim answered" email now writes the escalation deadline (a date and
    time) with format_local_datetime(), but the catalan and spanish values of its body kept the old
    expression. A .po block of a whole translatable field is matched by its xmlid, and a value
    already in the database wins over the .po on a deploy (see migrations/18.0.0.24.0), so the
    stored translations are repaired here, in place, keeping their wording."""
    cr.execute(
        """
        UPDATE mail_template t
           SET body_html = (
               SELECT jsonb_object_agg(lang, to_jsonb(replace(value, %(old)s, %(new)s)))
                 FROM jsonb_each_text(t.body_html) AS translation(lang, value)
           )
          FROM ir_model_data d
         WHERE d.module = 'ems' AND d.model = 'mail.template'
           AND d.name = 'email_template_grade_claim_answered' AND d.res_id = t.id
           AND EXISTS (SELECT 1 FROM jsonb_each_text(t.body_html) AS existing(lang, value)
                        WHERE existing.value LIKE %(pattern)s)
        """,
        {'old': OLD_DEADLINE, 'new': NEW_DEADLINE, 'pattern': f'%{OLD_DEADLINE}%'})


def migrate(cr, version):
    _claims_period_to_datetimes(api.Environment(cr, SUPERUSER_ID, {}))
    _fix_claim_answered_stale_translations(cr)
