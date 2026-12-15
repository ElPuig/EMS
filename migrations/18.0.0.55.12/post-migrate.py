# -*- coding: utf-8 -*-
"""Issue #998: the records of the academic history imported from a file before is_imported existed
(the 2024-2025 history imported in August 2026) are flagged, so the secretariat may delete a wrong
one. An import that set an external id left it under the '__import__' module, the only trace of how
the record was created; a record EMS generated has none.
"""


def _flag_imported_year_records(cr):
    cr.execute("""
        UPDATE ems_student_year_record record
           SET is_imported = TRUE
          FROM ir_model_data data
         WHERE data.model = 'ems.student.year_record'
           AND data.module = '__import__'
           AND data.res_id = record.id
           AND record.is_imported IS NOT TRUE
    """)


def migrate(cr, version):
    _flag_imported_year_records(cr)
