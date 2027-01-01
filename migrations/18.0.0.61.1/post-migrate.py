# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _count_discarded_hours(env)
    _move_invoice_notes(env)


def _count_discarded_hours(env):
    """Issue #1088: a discard reason says whether the discarded hours count as worked: all but a
    strike. What was discarded before is regularized where those hours still weigh on the teacher."""
    env['ems.absence_pending.discard_reason']._ems_seed_counts_as_worked()
    absences = env['ems.absence_pending']._ems_regularize_discarded()
    _logger.info("Issue #1088: the hours of %s discarded absences count as worked now: %s.", len(absences), absences.ids)


def _move_invoice_notes(env):
    """Issue #544: the notes of an enrollment that name its invoice have a subtype of their own, which
    only those who read the invoices see. The ones already written are told by their text, in the
    language it was written in."""
    texts = (
        'Benefits re-applied by', 'Beneficis reaplicats per', 'Beneficios reaplicados por',
        'Invoiced Quantity:', 'Quantitat facturada:', 'Cantidad facturada:')
    env.cr.execute("""
        UPDATE mail_message message
           SET subtype_id = %s
          FROM sale_order enrollment
         WHERE message.model = 'sale.order'
           AND message.res_id = enrollment.id
           AND enrollment.ems_study_id IS NOT NULL
           AND message.subtype_id = %s
           AND message.body LIKE ANY(%s)
    """, [env.ref('ems.mt_enrollment_invoice').id, env.ref('mail.mt_note').id, [f'%{text}%' for text in texts]])
    _logger.info("Issue #544: %s notes naming the invoice of an enrollment are for invoice readers only.", env.cr.rowcount)
