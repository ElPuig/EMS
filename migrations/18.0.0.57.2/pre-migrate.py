# -*- coding: utf-8 -*-
# Issue #1017: texts of existing fields that say something else now. An upgrade fills in a missing
# translation but never replaces one, so the old ones go before the new ones load.


def _drop_old_translations(cr):
    """An invoice's "To pay" is "Payment requested"; the grant's and the pending amount's help changed."""
    cr.execute("""
        UPDATE ir_model_fields_selection option SET name = option.name - ARRAY['ca_ES', 'es_ES']
          FROM ir_model_fields field
         WHERE option.field_id = field.id AND option.value = 'to_pay'
           AND field.model = 'ems.erasmus.invoice' AND field.name = 'state'
    """)
    cr.execute("""
        UPDATE ir_model_fields SET help = help - ARRAY['ca_ES', 'es_ES']
         WHERE model = 'ems.erasmus.project' AND name IN ('grant_current', 'pending_amount')
    """)


TEMPLATES = (
    'email_template_erasmus_application_submitted',
    'email_template_erasmus_application_excluded',
    'email_template_erasmus_resolution_published',
)


def _reload_erasmus_email_translations(cr):
    """Issue #1046: three Erasmus+ emails say something else now. A translation already in the database
    wins over the .po on a deploy (it runs without '--i18n-overwrite', see migrations/18.0.0.24.0), so
    production would keep sending the old Catalan and Spanish texts: the receipt would still name the
    confidential documents. Dropped here, before the module's .po files load the new ones."""
    cr.execute(
        """
        UPDATE mail_template t
           SET body_html = t.body_html - 'ca_ES' - 'es_ES'
          FROM ir_model_data d
         WHERE d.module = 'ems' AND d.model = 'mail.template' AND d.name IN %s AND d.res_id = t.id
        """, (TEMPLATES,))


def migrate(cr, version):
    _drop_old_translations(cr)
    _reload_erasmus_email_translations(cr)
