# -*- coding: utf-8 -*-
# Issue #1045: the "Panel" of a call is its "Evaluation committee". An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    cr.execute("""
        UPDATE ir_model_fields
           SET field_description = field_description - ARRAY['ca_ES', 'es_ES'], help = help - ARRAY['ca_ES', 'es_ES']
         WHERE (model, name) IN (('ems.erasmus.call', 'panel_ids'), ('ems.erasmus.interview.schedule', 'evaluator_ids'))
    """)
