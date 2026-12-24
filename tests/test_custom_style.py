# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, tagged
from odoo.tools import file_open

from ..models.settings.company import CUSTOM_STYLE_SHEET
from .common import ROLE_GROUP_XMLIDS, create_role_user


@tagged('post_install', '-at_install')
class TestCustomStyle(HttpCase):
    """Issue #597: the style sheet set in the settings."""

    CSS = 'body { --ems-test: #112233; }'
    LINK = 'href="/ems/custom_style.css"'

    def setUp(self):
        super().setUp()
        self.env.company.write({'ems_custom_style_enabled': True, 'ems_custom_style_css': self.CSS})

    def test_enabled_sheet_is_served_and_linked(self):
        response = self.url_open('/ems/custom_style.css')
        self.assertEqual(response.text, self.CSS)
        self.assertIn('text/css', response.headers['Content-Type'])
        self.assertIn(self.LINK, self.url_open('/web/login').text)

    def test_new_company_has_the_style_on(self):
        self.assertTrue(self.env['res.company'].default_get(['ems_custom_style_enabled'])['ems_custom_style_enabled'])

    def test_empty_setting_uses_the_sheet_that_comes_with_ems(self):
        self.env.company.ems_custom_style_css = False
        self.assertEqual(self.url_open('/ems/custom_style.css').text, self._default_sheet())

    def _default_sheet(self):
        with file_open(CUSTOM_STYLE_SHEET) as sheet:
            return sheet.read()

    def test_settings_show_the_sheet_in_use(self):
        self.env.company.ems_custom_style_css = False
        self.assertEqual(self.env['res.config.settings'].create({}).ems_custom_style_css, self._default_sheet())

    def test_saving_the_default_sheet_keeps_no_copy(self):
        self.env['res.config.settings'].create({'ems_custom_style_css': self._default_sheet()})
        self.assertFalse(self.env.company.ems_custom_style_css)

    def test_saving_a_changed_sheet_stores_it(self):
        self.env['res.config.settings'].create({'ems_custom_style_css': self._default_sheet() + 'body {}'})
        self.assertTrue(self.env.company.ems_custom_style_css.endswith('body {}'))

    def test_restore_button_drops_the_own_sheet(self):
        self.env['res.config.settings'].create({}).action_ems_reset_custom_style()
        self.assertFalse(self.env.company.ems_custom_style_css)

    def test_unchanged_sheet_is_not_downloaded_again(self):
        etag = self.url_open('/ems/custom_style.css').headers['ETag']
        again = self.url_open('/ems/custom_style.css', headers={'If-None-Match': etag})
        self.assertEqual((again.status_code, again.text), (304, ''))
        self.env.company.ems_custom_style_css = 'body {}'
        changed = self.url_open('/ems/custom_style.css', headers={'If-None-Match': etag})
        self.assertEqual((changed.status_code, changed.text), (200, 'body {}'))

    def test_disabled_sheet_is_neither_served_nor_linked(self):
        self.env.company.ems_custom_style_enabled = False
        self.assertEqual(self.url_open('/ems/custom_style.css').text, '')
        self.assertNotIn(self.LINK, self.url_open('/web/login').text)

    def test_address_parameter_skips_the_sheet(self):
        self.assertNotIn(self.LINK, self.url_open('/web/login?ems_nocss=1').text)

    def test_only_the_administrator_changes_it(self):
        users = [create_role_user(self, role, login=f'style_{role}') for role in ROLE_GROUP_XMLIDS]
        users.append(self.env.ref('base.public_user'))
        for user in users:
            # Odoo's "Access Rights" level writes the company, and can give itself any other right.
            if not user.has_group('base.group_erp_manager'):
                with self.assertRaises(AccessError, msg=user.login):
                    self.env.company.with_user(user).write({'ems_custom_style_css': 'body {}'})
