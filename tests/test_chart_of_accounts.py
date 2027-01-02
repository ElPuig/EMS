from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user

from .common import create_role_user


class TestChartOfAccounts(TransactionCase):
    """Issue #826: Odoo's chart of accounts offers New, Edit and Delete only to whoever may use them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env['account.account'].create({
            'code': '000826', 'name': 'Test account (#826)', 'account_type': 'expense',
        })
        cls.readers = (create_role_user(cls, 'secretary', 'test_coa_secretary')
                       | create_role_user(cls, 'secretary_admin', 'test_coa_secretary_admin'))
        cls.accountant = new_test_user(
            cls.env, 'test_coa_accountant', groups='base.group_user,account.group_account_manager')

    def _offered(self, user):
        """What each view of the menu's action, and the first steps' list, offer to `user`."""
        action = self.env.ref('account.action_account_form')
        accounts = self.env['account.account'].with_user(user)
        archs = [view['arch'] for view_type, view in accounts.get_views(action.views)['views'].items()
                 if view_type != 'search']
        archs.append(accounts.get_view(self.env.ref('account.init_accounts_tree').id, 'list')['arch'])
        self.assertEqual(len(archs), 4, "list, kanban, form and the first steps' list")
        return [{operation for operation in ('create', 'edit', 'delete')
                 if etree.fromstring(arch).get(operation, 'True').lower() not in ('false', '0')} for arch in archs]

    def test_secretary_is_offered_nothing_to_change(self):
        for user in self.readers:
            with self.subTest(user=user.login):
                self.assertEqual(self._offered(user), [set()] * 4)

    def test_accountant_keeps_new_edit_and_delete(self):
        self.assertEqual(self._offered(self.accountant), [{'create', 'edit', 'delete'}] * 4)

    def test_secretary_is_refused_by_the_server(self):
        for user in self.readers:
            account = self.account.with_user(user)
            self.assertEqual(account.name, 'Test account (#826)')
            for change in (
                lambda: account.create({'code': '000827', 'name': 'New', 'account_type': 'expense'}),
                lambda: account.write({'name': 'Changed'}),
                lambda: account.copy(),
                lambda: account.unlink(),
            ):
                with self.subTest(user=user.login), self.assertRaises(AccessError):
                    change()
