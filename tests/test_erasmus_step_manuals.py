import os
import re

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path

# The path's source files whose steps each model's manual explains, besides the ones they share.
PATHS = {'ems.erasmus.mobility': 'mobility_path', 'ems.erasmus.group.mobility': 'group_path',
         'ems.erasmus.project': 'project_path'}
DOCUMENT_STEPS = ('review', 'team', 'hand_in', 'signatures')


@tagged('post_install', '-at_install')
class TestErasmusStepManuals(TransactionCase):
    """Issue #1002 - "How this step works" opens the manual at the step: its anchor has to exist in the
    manual of each kind of mobility and of the projects (#1017), in the three languages."""

    def _keys(self, source):
        with open(file_path(f'ems/models/erasmus/{source}.py')) as code:
            keys = set(re.findall(r"""\badd\(\s*'([a-z_]+)'""", code.read()))
        if source == 'project_path':
            return keys
        return keys | {f'{stage}_{step}' for stage in ('preparation', 'return') for step in DOCUMENT_STEPS}

    def test_every_step_has_its_anchor_in_the_three_languages(self):
        docs = file_path('ems/docs')
        for model, source in PATHS.items():
            keys = self._keys(source)
            self.assertGreater(len(keys), 10)
            page = self.env[model]._ems_steps_manual_page
            for lang in ('ca', 'es', 'en'):
                with open(os.path.join(docs, lang, 'erasmus', f'{page}.md')) as manual:
                    anchors = re.findall(r'<a id="step-([a-z_]+)"></a>', manual.read())
                self.assertEqual(len(anchors), len(set(anchors)), f"Repeated anchors in {lang}/{page}")
                self.assertEqual(keys - set(anchors), set(), f"Steps with no anchor in {lang}/{page}")

    def test_the_link_opens_its_own_manual(self):
        for model, page in (('ems.erasmus.mobility', 'mobility-preparation'),
                            ('ems.erasmus.group.mobility', 'group-mobilities'),
                            ('ems.erasmus.project', 'economy'),
                            ('ems.erasmus.call', 'process-and-deadlines')):
            url = self.env[model].with_context(lang='es_ES')._ems_step_manual_url('refund')
            self.assertTrue(url.endswith(f'/es/erasmus/{page}.html#step-refund'), url)
