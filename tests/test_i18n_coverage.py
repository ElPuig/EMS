import ast
import glob
import os
import re
from collections import defaultdict

import polib

from odoo.models import is_definition_class
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import SQL
from odoo.tools.translate import babel_extract_qweb

MODULE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
LANGUAGES = ('ca_ES', 'es_ES')
# Folders whose _() strings never reach a user: tests, migrations and helper scripts.
PYTHON_SKIPPED_FOLDERS = ('tests', 'migrations', 'scripts')
# Official documents the centre writes in Catalan, as the Departament d'Educació asks: their texts
# are not translated (issue #896).
CATALAN_ONLY_VIEWS = {'report_schedule_declaration_document', 'report_group_schedule_declaration_document',
                      'schedule_declaration_header', 'schedule_declaration_footer'}
# The file names those documents download with, in Catalan as well.
CATALAN_ONLY_REPORTS = {'action_report_schedule_declaration', 'action_report_group_schedule_declaration'}
# Views whose source texts are Catalan: nothing to translate into Catalan.
CATALAN_SOURCE_VIEWS = {'report_enrollment'}
# Texts that read the same in every language: acronyms, codes, names and example values.
SAME_IN_EVERY_LANGUAGE = {
    '(WC)', '-----BEGIN PGP PUBLIC KEY BLOCK-----', 'EMS', 'LimeSurvey', 'PDAC', 'Plantilla', 'HH:MM', 'X1', 'h',
    'jdoe', 'secretaria@example.com', 'erasmus@elpuig.xeill.net', 'https://drive.google.com/drive/folders/...',
    'https://ejemplo.com/plantilla.pdf', '{ "type": "service_account", ... }', 'ES00 0000 0000 0000 0000 0000',
    'Matrícula:<br/>', '<strong>IDALU</strong>', '<strong>IBAN: </strong>', '<strong>IBAN: </strong>ES00 0000 0000 0000 0000 0000',
    '<span class="form-label small">IBAN</span>',
    '<span class="form-label small">IBAN <span class="text-danger">*</span></span>',
    # Codes of the Departament d'Educació's schedule declaration (declaration_code fields).
    'BAT', 'CAM', 'CC', 'CD', 'CEFP', 'CFGB', 'CFGM', 'CFGS', 'CPIGS', 'ESO', 'FCT', 'G', 'IOC', 'PFI', 'PPAS', 'PSI',
    'RD/RC', 'SIEI', 'T-BAT', 'T-ESO', 'T-FP',
}


def _has_words(term):
    """Whether a term holds any text: not only markup, symbols and expressions."""
    return bool(re.search(r'[^\W\d_]', re.sub(r'<[^>]*>|#\{.*?\}|\{\{.*?\}\}|\$\d', '', term)))


def _expression_has_words(expression):
    """Whether a Python expression (a report's file name) holds a literal text of its own."""
    return any(isinstance(node, ast.Constant) and isinstance(node.value, str)
               and _has_words(re.sub(r'%\w', '', node.value)) for node in ast.walk(ast.parse(expression.strip(), mode='eval')))


def _unescape(text):
    return re.sub(r'\\(.)', lambda match: {'n': '\n', 't': '\t'}.get(match.group(1), match.group(1)), text)


def _python_strings():
    """(path, line, text) of every _("literal") in the module's own Python code."""
    for path in sorted(glob.glob(os.path.join(MODULE_ROOT, '**', '*.py'), recursive=True)):
        relative = os.path.relpath(path, MODULE_ROOT)
        if relative.split(os.sep)[0] in PYTHON_SKIPPED_FOLDERS:
            continue
        with open(path, encoding='utf-8') as handle:
            tree = ast.parse(handle.read())
        for node in ast.walk(tree):
            function = getattr(node, 'func', None)
            name = getattr(function, 'id', None) or getattr(function, 'attr', None)
            if (isinstance(node, ast.Call) and name == '_' and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                yield relative, node.lineno, node.args[0].value


def _javascript_strings():
    """(path, line, text) of every _t("literal") with a single string literal in static/src."""
    pattern = re.compile(r'''_t\(\s*(["'])((?:(?!\1)[^\\\n]|\\.)*)\1\s*[,)]''')
    for path in sorted(glob.glob(os.path.join(MODULE_ROOT, 'static', 'src', '**', '*.js'), recursive=True)):
        with open(path, encoding='utf-8') as handle:
            content = handle.read()
        for match in pattern.finditer(content):
            yield (os.path.relpath(path, MODULE_ROOT), content.count('\n', 0, match.start()) + 1,
                   _unescape(match.group(2)))


def _template_strings():
    """(path, line, text) of every text of the web client's templates (static/src/**/*.xml)."""
    for path in sorted(glob.glob(os.path.join(MODULE_ROOT, 'static', 'src', '**', '*.xml'), recursive=True)):
        with open(path, 'rb') as handle:
            for line, _function, text, _comments in babel_extract_qweb(handle, None, None, None):
                if _has_words(text):
                    yield os.path.relpath(path, MODULE_ROOT), line, text


@tagged('post_install', '-at_install')
class TestI18nCoverage(TransactionCase):
    """Every user-facing text EMS adds must be translated to Catalan and Spanish (see CLAUDE.md's
    "All literals must be translatable"). Wrapping a string in _() or _t() only makes it
    translatable; without its .po entry it shows in English to everyone (issue #557)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.po = {lang: polib.pofile(os.path.join(MODULE_ROOT, 'i18n', f'{lang}.po')) for lang in LANGUAGES}

    def _assert_strings_translated(self, strings, marker):
        # Besides the marker, the block needs a 'code:' reference: Odoo loads a code translation
        # from its references (TranslationFileReader gives a row the 'code' type per 'code:'
        # occurrence), so a block holding only field references never translates the message
        # at runtime (issue #644: the "Expected withdrawal" ribbon stayed in English).
        for lang in LANGUAGES:
            translated = {
                entry.msgid for entry in self.po[lang]
                if entry.msgstr and marker in entry.comment
                and any(reference.startswith('code:') for reference, _line in entry.occurrences)
            }
            missing = sorted({f'{path}:{line}: {text!r}' for path, line, text in strings if text not in translated})
            with self.subTest(lang=lang):
                self.assertFalse(missing, f"Not translated in i18n/{lang}.po (or its block lacks "
                                          f"'#. {marker}' or a 'code:' reference):\n" + '\n'.join(missing))

    def test_python_messages_are_translated(self):
        # A Python string only loads at runtime if its block carries '#. odoo-python'
        # (odoo/tools/translate.py, PYTHON_TRANSLATION_COMMENT).
        self._assert_strings_translated(list(_python_strings()), 'odoo-python')

    def test_python_message_translates_at_runtime(self):
        # The test above only checks the .po files; this proves Odoo actually loads one of the
        # messages fixed in issue #557 for a Catalan/Spanish user.
        message = 'Guard mode requires teacher access.'
        self.assertEqual(self.env(context={'lang': 'ca_ES'})._(message), 'El mode guàrdia requereix accés de docent.')
        self.assertEqual(self.env(context={'lang': 'es_ES'})._(message), 'El modo guardia requiere acceso de docente.')

    def test_javascript_messages_are_translated(self):
        self._assert_strings_translated(list(_javascript_strings()), 'odoo-javascript')

    def test_web_templates_are_translated(self):
        self._assert_strings_translated(list(_template_strings()), 'odoo-javascript')

    def _ems_field_attribute(self, model, name, attribute):
        """Whether EMS gives the field its label ('string') or its help: every field of its own
        models, mixins' included (Odoo stores them once per model and only EMS can translate those),
        the fields it adds to a native model and the texts it changes on a native field."""
        if model not in self.env:
            return False
        if self.env[model]._original_module == 'ems':
            return True
        field = self.env[model]._fields.get(name)
        while field and field.inherited:  # res.users' fields taken from res.partner
            field = field.inherited_field
        if not field:
            return False
        definitions = [
            definition for owner in type(self.env[field.model_name]).mro() if is_definition_class(owner)
            for definition in owner._field_definitions if definition.name == name
        ]
        return bool(definitions) and (
            all(definition._module == 'ems' for definition in definitions)
            or any(definition._module == 'ems' and attribute in definition._args__ for definition in definitions))

    def _is_ems_text(self, record, field_name, shared):
        """Whether EMS is who translates a text of a record with an 'ems' XML ID. When another module
        declares the record too, the text is that module's; EMS's own are told apart one by one."""
        if record._name == 'ir.model.fields':
            attribute = {'field_description': 'string', 'help': 'help'}.get(field_name)
            return bool(attribute) and self._ems_field_attribute(record.model, record.name, attribute)
        if record._name == 'ir.model':
            return record.model in self.env and self.env[record.model]._original_module == 'ems'
        return not shared

    def _stored_texts(self):
        """(reference, term, {lang: text} or None) of every translatable text of EMS's records:
        labels, helps, selection values, views, menus, actions, groups, email templates, catalogs...
        The last value is what the database shows, None for the texts translated term by term."""
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT d.model, d.res_id, array_agg(d.name ORDER BY d.name),
                   EXISTS(SELECT FROM ir_model_data o WHERE o.model = d.model AND o.res_id = d.res_id
                                                       AND o.module NOT IN ('ems', '__import__', '__export__'))
              FROM ir_model_data d
             WHERE d.module = 'ems'
          GROUP BY d.model, d.res_id
        """)
        records = defaultdict(dict)
        for model, res_id, names, shared in self.env.cr.fetchall():
            records[model][res_id] = (names, shared)
        for model, xmlids in records.items():
            if model not in self.env or not self.env[model]._translate:
                continue
            Model = self.env[model].with_context(active_test=False)
            for field in [field for field in Model._fields.values() if field.translate and field.store]:
                kind = 'model' if field.translate is True else 'model_terms'
                self.env.cr.execute(SQL(
                    "SELECT id, %(field)s FROM %(table)s WHERE id = ANY(%(ids)s) AND %(field)s IS NOT NULL",
                    field=SQL.identifier(field.name), table=SQL.identifier(Model._table), ids=list(xmlids)))
                for res_id, values in self.env.cr.fetchall():
                    source = values.get('_en_US', values.get('en_US'))
                    names, shared = xmlids[res_id]
                    if not source or not self._is_ems_text(Model.browse(res_id), field.name, shared):
                        continue
                    for name in names:
                        reference = f'{kind}:{model},{field.name}:ems.{name}'
                        for term in [source] if kind == 'model' else field.get_trans_terms(source):
                            yield reference, term, values if kind == 'model' else None

    def _needs_translation(self, reference, term, lang):
        _kind, field, xmlid = reference.split(':')
        name = xmlid.removeprefix('ems.')
        if field == 'ir.actions.report,print_report_name':
            return name not in CATALAN_ONLY_REPORTS and _expression_has_words(term)
        if field == 'ir.ui.view,arch_db' and (
                name in CATALAN_ONLY_VIEWS or lang == 'ca_ES' and name in CATALAN_SOURCE_VIEWS):
            return False
        return term.strip() not in SAME_IN_EVERY_LANGUAGE and _has_words(term)

    def test_stored_texts_are_translated(self):
        # Against the .po files, not only the database: an entry reaches a record through its own
        # reference, a translation of an earlier text stays in the database when the text changes, and
        # a development database keeps translations that a new installation never gets.
        installed = [lang for lang in LANGUAGES if self.env['res.lang']._lang_get(lang)]
        self.assertTrue(installed, "Neither Catalan nor Spanish is installed - nothing was checked.")
        texts = list(self._stored_texts())
        for lang in LANGUAGES:
            references = defaultdict(dict)
            for entry in self.po[lang]:
                for reference, _line in entry.occurrences:
                    references[reference][entry.msgid] = entry.msgstr
            missing, not_loaded = [], []
            for reference, term, stored in texts:
                if not self._needs_translation(reference, term, lang):
                    continue
                entries = references.get(reference, {})
                if stored is None:
                    translated = entries.get(term)
                else:  # Odoo ignores the msgid here: a second one, of an earlier text, could win
                    translated = [msgid.strip() for msgid, msgstr in entries.items() if msgstr] == [term.strip()]
                if not translated:
                    missing.append(f'{reference}: {term!r}')
                elif stored is not None and lang in installed and not stored.get(lang):
                    not_loaded.append(f'{reference}: {term!r}')
            with self.subTest(lang=lang):
                problems = []
                if missing:
                    problems.append(
                        f"{len(missing)} texts with no translation in i18n/{lang}.po, or with the one of an earlier "
                        "text. Add the reference to the block that already translates the text, or a new block, and "
                        "take it out of any other block:")
                    problems += sorted(missing)
                if not_loaded:
                    problems.append(f"Translated in i18n/{lang}.po but not in the database (run ./upgrade.sh):")
                    problems += sorted(not_loaded)
                if problems:
                    self.fail('\n'.join(problems))

    def test_translated_report_file_names_are_expressions(self):
        # The name is Python code that Odoo runs on every download: a slip in its translation (an
        # apostrophe inside single quotes) would break the download in that language only.
        for lang in LANGUAGES:
            for entry in self.po[lang]:
                if entry.msgstr and any('ir.actions.report,print_report_name:' in reference
                                        for reference, _line in entry.occurrences):
                    with self.subTest(lang=lang, expression=entry.msgstr):
                        ast.parse(entry.msgstr, mode='eval')
