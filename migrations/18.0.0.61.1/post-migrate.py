# -*- coding: utf-8 -*-
import logging

from markupsafe import escape

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _count_discarded_hours(env)
    _move_invoice_notes(env)
    _move_fee_comments(env)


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


def _move_fee_comments(env):
    """Issue #544: the same for what a family wrote on the portal marking a fee of its enrollment (the
    enrollment fee, with its discount, the AMPA...). Told by the names of the centre's fees."""
    fees = env['product.template'].with_context(active_test=False).search([('is_generic', '=', True)])
    names = {name for lang, _name in env['res.lang'].get_installed() for name in fees.with_context(lang=lang).mapped('name')}
    if not names:
        return
    env.cr.execute("""
        UPDATE mail_message message
           SET subtype_id = %s
          FROM sale_order enrollment
         WHERE message.model = 'sale.order'
           AND message.res_id = enrollment.id
           AND enrollment.ems_study_id IS NOT NULL
           AND message.subtype_id = %s
           AND message.body LIKE '%%<b>Marked items:</b>%%'
           AND message.body LIKE ANY(%s)
    """, [env.ref('ems.mt_enrollment_payment').id, env.ref('mail.mt_comment').id, [f'%<li>%{escape(name)}%' for name in names]])
    _logger.info("Issue #544: %s comments marking a fee are for invoice readers and the family only.", env.cr.rowcount)
