# -*- coding: utf-8 -*-
# Issue #1003: texts of existing fields that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations(cr)


def _drop_old_translations(cr):
    """Criterion 2 of a staff call is the first mobility, and a merit's old "Justification" its notes."""
    cr.execute("""
        UPDATE ir_model_fields SET field_description = field_description - ARRAY['ca_ES', 'es_ES']
         WHERE (model IN ('ems.erasmus.application', 'ems.erasmus.resolution.line') AND name = 'score_last_mobility')
            OR (model = 'ems.erasmus.application.merit' AND name = 'description')
    """)
    cr.execute("""
        UPDATE ir_model_fields SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE (model = 'ems.erasmus.application'
                AND name IN ('first_mobility', 'first_mobility_ems', 'merits_checked', 'declared_never_staff_mobility'))
            OR (model = 'ems.erasmus.application.merit' AND name = 'description')
    """)
