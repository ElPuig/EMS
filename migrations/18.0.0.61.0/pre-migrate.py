# -*- coding: utf-8 -*-


from odoo.tools.sql import column_exists


def migrate(cr, version):
    _drop_outdated_convalidation_translations(cr)
    _create_missing_evaluations(cr)


def _create_missing_evaluations(cr):
    """Issue #964: every session has its evaluation, which is now required. The archived ones had none."""
    if not column_exists(cr, 'ems_grade_subject', 'evaluation_id'):
        return
    cr.execute("""
        INSERT INTO ems_grade_evaluation (group_id, study_id, round, state, create_date, write_date)
             SELECT DISTINCT ON (session.group_id, session.round) session.group_id, ems_group.study_id, session.round, session.state,
                    NOW() AT TIME ZONE 'UTC', NOW() AT TIME ZONE 'UTC'
               FROM ems_grade_subject AS session
               JOIN ems_group ON ems_group.id = session.group_id
              WHERE session.evaluation_id IS NULL
        ON CONFLICT (group_id, round) DO NOTHING
    """)
    cr.execute("""
        UPDATE ems_grade_subject AS session SET evaluation_id = evaluation.id
          FROM ems_grade_evaluation AS evaluation
         WHERE session.evaluation_id IS NULL AND evaluation.group_id = session.group_id AND evaluation.round = session.round
    """)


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
