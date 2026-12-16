from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_role_user


class TestContactProviderAccess(TransactionCase):
    """Issue #988: the secretary's office (its staff and the Secretary) and the Director manage the
    providers, the administrator above them; nobody else sees the Providers menu or creates, edits
    or deletes a provider, whatever their rights on other contacts. Everyone keeps reading them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env['res.partner'].create({
            'name': 'Access Provider SL', 'contact_type': 'provider', 'is_company': True,
        })
        cls.menu = cls.env.ref('ems.menu_providers')
        cls.managers = [create_role_user(cls, role, f'test_{role}_provider_access')
                        for role in ('secretary', 'secretary_admin', 'director', 'academic_admin')]
        cls.others = [create_role_user(cls, role, f'test_{role}_provider_access')
                      for role in ('head_of_studies', 'teacher', 'tac', 'erasmus', 'vet_coordinator')]

    def _sees_menu(self, user):
        return self.menu.id in self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()

    def test_the_secretary_and_the_director_manage_providers(self):
        for user in self.managers:
            with self.subTest(user=user.login):
                self.assertTrue(self._sees_menu(user))
                partners = self.env['res.partner'].with_user(user)
                created = partners.create({'name': f'New provider {user.login}', 'contact_type': 'provider',
                                           'is_company': True})
                created.vat = 'B12345678'
                self.provider.with_user(user).vat = 'B87654321'
                created.unlink()

    def test_nobody_else_manages_providers(self):
        for user in self.others:
            with self.subTest(user=user.login):
                self.assertFalse(self._sees_menu(user))
                self.assertEqual(self.provider.with_user(user).name, 'Access Provider SL')
                partners = self.env['res.partner'].with_user(user)
                with self.assertRaises(AccessError):
                    partners.create({'name': 'Forbidden provider', 'contact_type': 'provider', 'is_company': True})
                with self.assertRaises(AccessError):
                    self.provider.with_user(user).vat = 'B11111111'
                with self.assertRaises(AccessError):
                    self.provider.with_user(user).unlink()

    def test_the_head_of_studies_keeps_managing_other_contacts(self):
        head_of_studies = self.others[0]
        family = self.env['res.partner'].with_user(head_of_studies).create(
            {'name': 'Head of Studies Family', 'contact_type': 'family'})
        family.phone = '600000000'
        family.unlink()
