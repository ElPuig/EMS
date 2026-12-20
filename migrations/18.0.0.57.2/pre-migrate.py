# -*- coding: utf-8 -*-
# Issue #1017: texts of existing fields that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations(cr)


def _drop_old_translations(cr):
    """An invoice's "To pay" is "Payment requested"; the grant's and the pending amount's help changed."""
    cr.execute("""
        UPDATE ir_model_fields_selection option SET name = option.name - ARRAY['ca_ES', 'es_ES']
          FROM ir_model_fields field
         WHERE option.field_id = field.id AND option.value = 'to_pay'
           AND field.model = 'ems.erasmus.invoice' AND field.name = 'state'
    """)
    cr.execute("""
        UPDATE ir_model_fields SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE model = 'ems.erasmus.project' AND name IN ('grant_current', 'pending_amount')
    """)
