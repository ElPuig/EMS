# -*- coding: utf-8 -*-


def migrate(cr, version):
    _drop_outdated_convalidation_translations(cr)


# Issue #1080: these texts change. A deploy never overwrites a Catalan or Spanish value the database
# already holds, so the old ones are dropped here and the module's own files fill them in again.
OUTDATED_TRANSLATIONS = (
    ('ems_convalidation_info_reason', 'name', 'ems.convalidation.info_reason', (
        'convalidation_info_reason_previous_centre', 'convalidation_info_reason_title',
        'convalidation_info_reason_syllabus')),
    ('mail_template', 'body_html', 'mail.template', ('email_template_convalidation_info_request',)),
    ('ir_ui_menu', 'name', 'ir.ui.menu', ('menu_ems_convalidation_info_reasons',)),
    ('ir_act_window', 'name', 'ir.actions.act_window', ('action_convalidation_info_reason_list',)),
)


def _drop_outdated_convalidation_translations(cr):
    for table, column, model, names in OUTDATED_TRANSLATIONS:
        cr.execute(f"""
            UPDATE {table} AS record SET {column} = record.{column} - 'ca_ES' - 'es_ES'
              FROM ir_model_data AS data
             WHERE data.module = 'ems' AND data.model = %s AND data.name IN %s AND data.res_id = record.id
        """, [model, names])
