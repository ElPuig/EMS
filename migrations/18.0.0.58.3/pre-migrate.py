# -*- coding: utf-8 -*-
# Issue #1044: texts of existing records that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations(cr)


def _drop_old_translations(cr):
    """The quality screen, two of its fields, its actions' name, its PDF and the empty diffusion list."""
    for table, column, names in (
            ('ir_ui_view', 'arch_db', ('view_erasmus_quality_panel_form', 'report_erasmus_quality')),
            ('ir_act_window', 'name', ('action_erasmus_quality_panel',)),
            ('ir_act_window', 'help', ('action_erasmus_diffusion',)),
            ('ir_model_fields', 'field_description', ('field_ems_erasmus_quality_panel__breakdown_html',
                                                      'field_ems_erasmus_quality_panel__low_note')),
            ('ir_act_server', 'name', ('action_erasmus_quality_panel_open',))):
        cr.execute(f"""
            UPDATE {table} SET {column} = {column} - ARRAY['ca_ES', 'es_ES']
             WHERE {column} IS NOT NULL
               AND id IN (SELECT res_id FROM ir_model_data WHERE module = 'ems' AND name IN %s)
        """, (names,))
