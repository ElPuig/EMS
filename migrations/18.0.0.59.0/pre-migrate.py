# -*- coding: utf-8 -*-
# Release 18.0.0.59.0: texts of existing records that say something else now. An upgrade fills in a
# missing translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations_1047(cr)
    _drop_old_translations_1048(cr)
    _drop_old_translations_1044(cr)
    _drop_old_translations_1056(cr)


def _drop_old_translations_1047(cr):
    """The audience's and the selection criteria's help, the grant already transferred, the quality
    report's file name and the application's receipt."""
    cr.execute("""
        UPDATE ir_model_fields SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE model LIKE 'ems.erasmus.%' AND help IS NOT NULL
           AND (name IN ('audience', 'call_audience') OR (model = 'ems.erasmus.group.mobility' AND name = 'tie_break'))
    """)
    cr.execute("""
        UPDATE ir_model_fields SET field_description = field_description - ARRAY['ca_ES', 'es_ES']
         WHERE model = 'ems.erasmus.mobility' AND name = 'grant_paid'
    """)
    for table, column, name in (('ir_act_report_xml', 'print_report_name', 'action_report_erasmus_quality'),
                                ('mail_template', 'body_html', 'email_template_erasmus_application_submitted')):
        cr.execute(f"""
            UPDATE {table} SET {column} = {column} - ARRAY['ca_ES', 'es_ES']
             WHERE id IN (SELECT res_id FROM ir_model_data WHERE module = 'ems' AND name = %s)
        """, (name,))


def _drop_old_translations_1048(cr):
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


def _drop_old_translations_1044(cr):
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


def _drop_old_translations_1056(cr):
    """Issue #1056: "Pending" is "Home" and the cards replace two views."""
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
