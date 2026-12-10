# -*- coding: utf-8 -*-
"""Issue #958: ems.grade_session is renamed to ems.grade_subject (each record is a subject's part of
a group's evaluation), and its wizards, which act on whole evaluations, to ems.grade_evaluation_*.
Raw SQL, before the module loads: otherwise Odoo would create empty tables and leave every grade
behind under the old names."""

# In this order: the longer names first.
NAMES = (
    ("menu_grade_sessions", "menu_grade_evaluations"),
    ("grade_session_state_wizard", "grade_evaluation_state_wizard"),
    ("grade_session_wizard", "grade_evaluation_wizard"),
    ("grade_session", "grade_subject"),
)
# Columns whose own name does not say "grade_session": (table after its rename, old, new, model).
COLUMNS = (
    ("ems_grade_claim", "session_id", "grade_subject_id", "ems.grade_claim"),
    ("ems_minute_board_analysis", "session_id", "grade_subject_id", "ems.minute.board.analysis"),
    ("ems_grade_subject_line", "session_state", "evaluation_state", "ems.grade_subject_line"),
)
# (table, column) holding a model's name or something built on it.
REFERENCES = (
    ("ir_model", "model"), ("ir_model_fields", "model"), ("ir_model_fields", "relation"), ("ir_model_fields", "name"),
    ("ir_model_fields", "relation_field"), ("ir_model_fields", "relation_table"), ("ir_model_fields", "column1"),
    ("ir_model_fields", "column2"), ("ir_model_data", "model"), ("ir_model_constraint", "name"),
    ("ir_model_relation", "name"), ("mail_followers", "res_model"), ("mail_message", "model"),
    ("mail_activity", "res_model"), ("mail_activity_type", "res_model"), ("mail_template", "model"),
    ("ir_attachment", "res_model"), ("ir_filters", "model_id"), ("ir_act_window", "res_model"),
    ("ir_ui_view", "model"), ("ir_act_server", "model_name"), ("queue_job", "model_name"), ("queue_job", "records"),
)


def _renamed(name):
    for old, new in NAMES:
        name = name.replace(old, new)
    return name


def _sql(column):
    expression = column
    for old, new in NAMES:
        expression = f"replace({expression}, '{old}', '{new}')"
    return expression


def _exists(cr, table, column):
    cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s", (table, column))
    return bool(cr.rowcount)


def migrate(cr, version):
    cr.execute("SELECT to_regclass('ems_grade_session')")
    if not cr.fetchone()[0]:
        return
    cr.execute("SELECT tablename FROM pg_tables WHERE schemaname = current_schema() AND tablename LIKE %s", ("%grade\\_session%",))
    for (table,) in cr.fetchall():
        cr.execute(f'ALTER TABLE "{table}" RENAME TO "{_renamed(table)}"')
    cr.execute("""SELECT table_name, column_name FROM information_schema.columns
                   WHERE table_schema = current_schema() AND column_name LIKE %s""", ("%grade\\_session%",))
    for table, column in cr.fetchall():
        cr.execute(f'ALTER TABLE "{table}" RENAME COLUMN "{column}" TO "{_renamed(column)}"')
    for table, old, new, model in COLUMNS:
        if _exists(cr, table, old):
            cr.execute(f'ALTER TABLE "{table}" RENAME COLUMN "{old}" TO "{new}"')
            cr.execute("UPDATE ir_model_fields SET name = %s WHERE model = %s AND name = %s", (new, model, old))
            cr.execute("UPDATE ir_model_data SET name = %s WHERE module = 'ems' AND name = %s",
                       (f"field_{model.replace('.', '_')}__{new}", f"field_{model.replace('.', '_')}__{old}"))
    # Constraints first (renaming one renames its index), then what is left: indexes and sequences.
    cr.execute("""SELECT rel.relname, con.conname FROM pg_constraint con JOIN pg_class rel ON rel.oid = con.conrelid
                   WHERE con.conname LIKE %s""", ("%grade\\_session%",))
    for table, constraint in cr.fetchall():
        cr.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{constraint}" TO "{_renamed(constraint)[:63]}"')
    cr.execute("SELECT relname, relkind FROM pg_class WHERE relkind IN ('i', 'S') AND relname LIKE %s", ("%grade\\_session%",))
    for name, kind in cr.fetchall():
        cr.execute(f'ALTER {"SEQUENCE" if kind == "S" else "INDEX"} "{name}" RENAME TO "{_renamed(name)[:63]}"')
    cr.execute("UPDATE ir_model_data SET name = " + _sql("name") + " WHERE module = 'ems' AND name LIKE %s", ("%grade\\_session%",))
    for table, column in REFERENCES:
        cr.execute("SELECT data_type FROM information_schema.columns WHERE table_name = %s AND column_name = %s", (table, column))
        row = cr.fetchone()
        if row:
            # The queue's record sets are JSON: replaced as text and read back as what they were.
            cr.execute(f'UPDATE "{table}" SET "{column}" = ({_sql(chr(34) + column + chr(34) + "::text")})::{row[0]} '
                       f'WHERE "{column}"::text LIKE %s', ("%grade\\_session%",))
