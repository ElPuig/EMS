# -*- coding: utf-8 -*-
# Issue #1048: texts of existing records that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations(cr)


def _drop_old_translations(cr):
    """The support spent and left, what "Available" is, how it is calculated and the empty projects list."""
    cr.execute("""
        UPDATE ir_model_fields SET field_description = field_description - ARRAY['ca_ES', 'es_ES']
         WHERE model = 'ems.erasmus.project' AND name IN ('support_expense_amount', 'support_balance')
    """)
    cr.execute("""
        UPDATE ir_model_fields SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE model = 'ems.erasmus.project' AND name = 'available_amount' AND help IS NOT NULL
    """)
    cr.execute("""
        UPDATE ir_act_window SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE help IS NOT NULL
           AND id IN (SELECT res_id FROM ir_model_data WHERE module = 'ems' AND name = 'action_erasmus_project')
    """)
    cr.execute("""
        UPDATE ir_ui_view SET arch_db = arch_db - ARRAY['ca_ES', 'es_ES']
         WHERE id IN (SELECT res_id FROM ir_model_data WHERE module = 'ems' AND name = 'view_erasmus_project_form_economy')
    """)
