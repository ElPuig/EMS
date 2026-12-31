import re

from odoo.modules.module import get_manifest
from odoo.tests.common import TransactionCase
from odoo.tools import convert_file, html2plaintext

# QWeb expressions inside a translated body, and the {{ }} placeholders used by the header
# fields (subject, recipients). Both are code, not prose - a translator never has a reason to
# change them, so any divergence from the English source is a stale translation.
QWEB_EXPRESSION = re.compile(r't-(?:field|out|esc|raw|foreach)="([^"]+)"')
PLACEHOLDER_EXPRESSION = re.compile(r'\{\{([^}]+)\}\}')

CHECKED_FIELDS = (
    ('body_html', QWEB_EXPRESSION),
    ('subject', PLACEHOLDER_EXPRESSION),
    ('email_to', PLACEHOLDER_EXPRESSION),
    ('email_from', PLACEHOLDER_EXPRESSION),
)


class TestMailTemplateTranslations(TransactionCase):
    """Every EMS mail template's translated values must reference exactly the same fields and
    expressions as their English source.

    A field renamed in the code reaches the English source through the template's own XML data
    file, but the ca_ES/es_ES values only ever change through i18n/*.po. A .po block for a whole
    translatable field is applied by its '#:' xmlid reference alone - the msgid is discarded - so
    when a rename updates the source and forgets the .po, nothing complains about the mismatch:
    the stale msgstr simply keeps overwriting the translation with markup pointing at a field that
    no longer exists. Nothing catches it either: ./upgrade.sh
    succeeds, the backend tests pass, and the template only blows up at render time, in the one
    language nobody develops in.

    That is exactly how 'ems.mail_attendance_issue_tutor' shipped a body_html still pointing at
    'status.attendance_status' after 18.0.0.22.0 renamed it to 'attendance_status_id', leaving the
    daily tutor report failing with "KeyError: 'attendance_status'" for every single recipient in
    production (repaired by migrations/18.0.0.24.0/pre-migrate.py). This test compares the
    expressions rather than the prose, so it guards the whole class instead of that one instance.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        template_ids = cls.env['ir.model.data'].search([
            ('module', '=', 'ems'),
            ('model', '=', 'mail.template'),
        ]).mapped('res_id')
        cls.templates = cls.env['mail.template'].browse(template_ids).exists()
        cls.languages = cls.env['res.lang'].search([]).mapped('code')

    def _stale_expressions(self, template):
        """Returns [(field, lang, sorted expressions)] for every translated value of 'template'
        using an expression its English source does not have."""
        stale = []
        source = template.with_context(lang='en_US')
        for field_name, expression in CHECKED_FIELDS:
            expected = set(expression.findall(source[field_name] or ''))
            for lang in self.languages:
                if lang == 'en_US':
                    continue
                translated = template.with_context(lang=lang)[field_name] or ''
                extra = set(expression.findall(translated)) - expected
                if extra:
                    stale.append((field_name, lang, sorted(extra)))
        return stale

    def test_translations_reference_the_same_expressions_as_the_english_source(self):
        self.assertTrue(self.templates, "No EMS mail template found to check.")

        for template in self.templates:
            with self.subTest(template=template.name):
                self.assertFalse(
                    self._stale_expressions(template),
                    f"'{template.name}' has a translation using expressions absent from its "
                    f"English source - a stale translation left behind by a rename, which will "
                    f"fail at render time in that language. Update the matching block in "
                    f"i18n/<lang>.po (both its msgid and its msgstr), and repair already-existing "
                    f"databases from a migration script.",
                )

    def test_a_stale_translation_is_detected(self):
        """Proves the check above actually bites, by reproducing the original bug: a translation
        left pointing at a field the English source no longer references."""
        # With English inactive the write below would replace the source too.
        self.env['res.lang']._activate_lang('en_US')
        template = self.templates[0]
        template.with_context(lang='ca_ES').body_html = (
            '<span t-field="object.a_field_removed_by_a_rename"/>'
        )

        self.assertIn(
            ('body_html', 'ca_ES', ['object.a_field_removed_by_a_rename']),
            self._stale_expressions(template),
        )

    def _stored_english(self):
        """Returns {template xmlid: (body, subject)}, the English values as stored."""
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT d.name, t.body_html->>'en_US', t.subject->>'en_US'
              FROM mail_template t
              JOIN ir_model_data d ON d.res_id = t.id AND d.module = 'ems' AND d.model = 'mail.template'
        """)
        return {name: (body, subject) for name, body, subject in self.env.cr.fetchall()}

    def _load_mail_files(self):
        for path in get_manifest('ems')['data']:
            if path.startswith('mails/'):
                convert_file(self.env, 'ems', path, {}, mode='update')

    def test_loading_the_templates_without_english_active_keeps_their_english_text(self):
        """'odoo -i ems --load-language=ca_ES,es_ES' leaves English inactive, and then Odoo stores
        whatever is written in any language as the English value too: a translation written from the
        XML (a second <record> with a 'lang' in its context) replaced the English one (issue #1093).
        Translations belong in i18n/*.po, which never touches the source."""
        for lang in ('en_US', 'ca_ES', 'es_ES'):
            self.env['res.lang']._activate_lang(lang)
        self._load_mail_files()
        expected = self._stored_english()

        self.addCleanup(self.env.registry.clear_all_caches)
        # Straight in the table: Odoo refuses to deactivate a language somebody uses.
        self.env.cr.execute("UPDATE res_lang SET active = false WHERE code = 'en_US'")
        self.env.invalidate_all()
        self.env.registry.clear_all_caches()
        self._load_mail_files()

        stored = self._stored_english()
        self.assertFalse(
            sorted(name for name, texts in expected.items() if stored[name] != texts),
            "These templates lose their English text when English is not an active language: move "
            "their translations from the XML to i18n/<lang>.po.",
        )

    def test_no_translated_body_is_stored_as_the_english_one(self):
        for template in self.templates:
            english = template.with_context(lang='en_US').body_html
            if not html2plaintext(english or '').strip():
                continue  # only placeholders (e.g. the notices): the same in every language
            for lang in self.languages:
                if lang == 'en_US':
                    continue
                with self.subTest(template=template.name, lang=lang):
                    self.assertNotEqual(template.with_context(lang=lang).body_html, english)
