# -*- coding: utf-8 -*-
# Issue #1047: texts of existing records that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def migrate(cr, version):
    _drop_old_translations(cr)


def _drop_old_translations(cr):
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
