# -*- coding: utf-8 -*-
# Issue #1045: the "Panel" of a call is its "Evaluation committee". An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def _require_staff_language_certificate(cr):
    """Issue #1066: a teacher who declares a language level hands in the certificate. Not in a closed
    call still under review: its applicants were not asked for it."""
    cr.execute("""
        UPDATE ems_erasmus_call_document document
           SET requirement = 'language_declared'
          FROM ems_erasmus_call call
         WHERE call.id = document.call_id AND call.audience = 'staff'
           AND document.stage = 'application' AND document.requirement = 'optional'
           AND ARRAY[document.name->>'en_US', document.name->>'ca_ES', document.name->>'es_ES']
               && ARRAY['Language certificates', 'Certificats de llengües', 'Certificados de idiomas']
           AND NOT (call.state = 'closed' AND EXISTS (
               SELECT 1 FROM ems_erasmus_application application
                WHERE application.call_id = call.id AND application.state IN ('submitted', 'subsanation')))
    """)


def migrate(cr, version):
    _require_staff_language_certificate(cr)
    cr.execute("""
        UPDATE ir_model_fields
           SET field_description = field_description - ARRAY['ca_ES', 'es_ES'], help = help - ARRAY['ca_ES', 'es_ES']
         WHERE (model, name) IN (('ems.erasmus.call', 'panel_ids'), ('ems.erasmus.interview.schedule', 'evaluator_ids'))
    """)
