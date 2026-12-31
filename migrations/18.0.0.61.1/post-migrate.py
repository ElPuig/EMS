# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _count_discarded_hours(env)
    _fix_enrollment_email_spanish(cr)


def _count_discarded_hours(env):
    """Issue #1088: a discard reason says whether the discarded hours count as worked: all but a
    strike. What was discarded before is regularized where those hours still weigh on the teacher."""
    env['ems.absence_pending.discard_reason']._ems_seed_counts_as_worked()
    absences = env['ems.absence_pending']._ems_regularize_discarded()
    _logger.info("Issue #1088: the hours of %s discarded absences count as worked now: %s.", len(absences), absences.ids)


def _fix_enrollment_email_spanish(cr):
    """Issue #1093: a Catalan word in the Spanish enrolment email. Its text comes from the .po now,
    which never replaces a translation already stored. A clean install gets the right one."""
    cr.execute("""
        UPDATE mail_template t
           SET body_html = jsonb_set(t.body_html, '{es_ES}', to_jsonb(
                   replace(t.body_html->>'es_ES', 'duda con los conceptes', 'duda con los conceptos')))
          FROM ir_model_data d
         WHERE d.module = 'ems' AND d.model = 'mail.template' AND d.name = 'email_template_enrollment_send'
           AND d.res_id = t.id AND t.body_html->>'es_ES' LIKE '%duda con los conceptes%'
    """)
    _logger.info("Issue #1093: Spanish enrolment email corrected in %s template(s).", cr.rowcount)
