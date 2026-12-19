# -*- coding: utf-8 -*-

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
    _reload_erasmus_email_translations(cr)
