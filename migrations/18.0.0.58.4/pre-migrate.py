# -*- coding: utf-8 -*-
# Issue #1056: "Pending" is "Home" and the cards replace two views. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    for table, column, names in (
            ('ir_ui_menu', 'name', ('menu_erasmus_pending',)),
            ('ir_act_client', 'name', ('action_erasmus_pending',)),
            ('ir_act_window', 'help', ('action_erasmus_project', 'action_erasmus_group_mobility')),
            ('ir_ui_view', 'arch_db', ('view_erasmus_mobility_kanban', 'view_erasmus_group_mobility_kanban',
                                       'view_erasmus_economy_panel_kanban'))):
        cr.execute(f"""
            UPDATE {table} SET {column} = {column} - ARRAY['ca_ES', 'es_ES']
             WHERE {column} IS NOT NULL
               AND id IN (SELECT res_id FROM ir_model_data WHERE module = 'ems' AND name IN %s)
        """, (names,))
