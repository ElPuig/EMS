from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestChartOfAccountsTour(HttpCase):

    def test_secretary_reads_the_chart_of_accounts(self):
        """Issue #826: the Secretary consults the list, the form and the kanban, with nothing to change."""
        self.env['account.account'].create({
            'code': '000826', 'name': 'Test account (#826)', 'account_type': 'expense',
        })
        create_role_user(self, 'secretary', 'test_coa_tour_secretary')
        # To observe this tour in a real browser during development: add watch=True
        self.start_tour("/odoo", "ems_chart_of_accounts_read_only", login='test_coa_tour_secretary')
