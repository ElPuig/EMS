import io
import zipfile
from datetime import date

import openpyxl

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form
from odoo.tests.common import HttpCase, tagged

from odoo.addons.ems.models.erasmus.grant import _secretary_users

from .test_erasmus import PDF
from .test_erasmus_project_path import ErasmusProjectPathCase

# Issue #1048, "Ejemplo que tiene que cuadrar": field of the project, before the balance and once settled.
EXAMPLE = {
    'received_amount': (80000, 100000),
    'partner_paid_amount': (15000, 20000),
    'grants_paid_amount': (50000, 62000),
    'support_generated': (12000, 18000),
    'support_expense_amount': (5000, 5000),
    'centre_amount': (80000, 80000),
    'grants_available_amount': (0, 0),
    'support_balance': (7000, 13000),
    'account_amount': (10000, 13000),
}
EXCEL_LABELS = {
    'received_amount': 'Received from SEPIE', 'partner_paid_amount': 'Paid to the partners',
    'grants_paid_amount': 'Grants paid', 'support_generated': 'Organisational support generated',
    'support_expense_amount': 'Organisational support spent', 'centre_amount': "Centre's part",
    'grants_available_amount': 'Available for grants', 'support_balance': 'Organisational support left',
    'account_amount': 'In the account',
}


class ErasmusProjectMoneyCase(ErasmusProjectPathCase):
    """Issue #1048 - the example's project: 100,000 € with a partner, its grants and its support."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The texts checked are in euros; a clean install's company, and so its projects, use dollars.
        cls.env.company.currency_id = cls.env.ref('base.EUR')
        cls.env['ems.erasmus.project'].with_context(active_test=False).search([]).currency_id = cls.env.company.currency_id

    def _share(self, amount=20000, project=None, name='Institut Soci (inventat)', **vals):
        return self.env['ems.erasmus.partner.share'].with_user(self.erasmus_user).create({
            'project_id': (project or self.vet).id, 'name': name, 'amount': amount, **vals})

    def _partner_payment(self, share, amount, paid=True):
        payment = self.env['ems.erasmus.partner.payment'].with_user(self.erasmus_user).create({
            'share_id': share.id, 'amount': amount})
        if paid:
            self._pay(payment, self.secretary_user)
        return payment

    def _support(self, amount, project=None, paid=True, **vals):
        expense = self._expense(project or self.vet, amount, user=self.erasmus_user, **vals)
        if paid:
            self._pay(expense, self.secretary_user)
        return expense

    def _example(self, partner=True):
        """Before SEPIE's balance: grants of 62,000 € (50,000 paid), support forecast 18,000 €, 12,000
        generated and 5,000 spent."""
        self.vet.budget = 100000 if partner else 80000
        self._rates(self.vet, (1, 1, 12000), (2, 0, 6000))
        self.first, self.second = self._preparing()
        self.first.write({'project_id': self.vet.id, 'grant_amount': 50000, 'prefinancing_percent': 100,
                          'date_start': date(2019, 3, 1), 'date_end': date(2019, 3, 30)})
        self.second.write({'project_id': self.vet.id, 'grant_amount': 12000, 'prefinancing_percent': 100,
                           'date_start': date(2019, 4, 1), 'date_end': date(2019, 4, 30)})
        self.env['ems.erasmus.project.income'].create({'project_id': self.vet.id, 'amount': 80000})
        self._pay_grant(self.first)
        if partner:
            self.share = self._share()
            self._partner_payment(self.share, 15000)
        self._support(3200, concept='Visita preparatòria')
        self._support(1800, concept='Material de difusió')

    def _pay_grant(self, mobility):
        mobility.action_request_prefinancing()
        self._transfer(mobility.payment_ids, self.secretary_user)
        mobility.sudo().state = 'done'

    def _settle(self):
        """The rest of the grants, the balance and what was left of the partner's share."""
        self._pay_grant(self.second)
        self._partner_payment(self.share, 5000)
        self._wizard(self.vet.with_user(self.erasmus_user).action_open_balance_wizard(), self.erasmus_user)

    def _closed(self):
        """The example, settled and closed."""
        self._example()
        self._settle()
        self.vet.write({'date_start': date(2019, 1, 1), 'date_end': date(2019, 12, 31)})
        self._add_document('agreement')
        self._add_document('final_report')
        self.vet.with_user(self.erasmus_user).action_close()

    def _summary(self):
        workbook = openpyxl.load_workbook(io.BytesIO(self.vet.with_user(self.director_user)._ems_economy_xlsx()))
        return {row[0]: row[1] for row in workbook.worksheets[0].iter_rows(values_only=True)}, workbook


@tagged('post_install', '-at_install')
class TestErasmusProjectMoney(ErasmusProjectMoneyCase):
    """Issue #1048 - the partners' share, the support left and the money in the account."""

    def _assert_example(self, column):
        project = self.vet.with_user(self.secretary_user)
        project.invalidate_recordset()
        expected = {name: values[column] for name, values in EXAMPLE.items()}
        self.assertEqual({name: project[name] for name in EXAMPLE}, expected, "On the project.")
        totals = project.read_group([('id', '=', project.id)], [f'{name}:sum' for name in EXAMPLE], [])[0]
        self.assertEqual({name: totals[name] for name in EXAMPLE}, expected, "On the list, with its totals.")
        summary, _workbook = self._summary()
        self.assertEqual({name: summary[label] for name, label in EXCEL_LABELS.items()}, expected, "On the Excel.")

    def _cards(self):
        project = self.vet.with_user(self.erasmus_user).with_context(lang='en_US')
        project.invalidate_recordset()
        return [str(project[name]) for name in ('grants_card_html', 'support_card_html', 'account_card_html')]

    def test_the_example_before_the_balance(self):
        self._example()
        self._assert_example(0)
        self.assertEqual((self.vet.committed_amount, self.vet.available_amount), (67000, 13000))
        grants, support, account = self._cards()
        for card, texts in ((grants, ('>0\xa0€<', '80,000\xa0€ of the centre', '62,000\xa0€ in grants', '18,000\xa0€ of support')),
                            (support, ('>7,000\xa0€<', '5,000\xa0€ spent of 12,000\xa0€ generated')),
                            (account, ('>10,000\xa0€<', '80,000\xa0€ received from SEPIE', '15,000\xa0€ to the partner',
                                       '55,000\xa0€ paid'))):
            for text in texts:
                self.assertIn(text, card)

    def test_the_example_once_settled(self):
        """With everything paid and the grants used up, what is in the account is the support left."""
        self._example()
        self._settle()
        self._assert_example(1)
        self.assertEqual(self.vet.account_amount, self.vet.support_balance)

    def test_paying_a_partner_only_moves_the_account(self):
        self._example()
        names = ['committed_amount', 'paid_amount', 'requested_amount', 'pending_amount', 'support_balance', 'available_amount']
        before = self.vet.read(names)
        payment = self._partner_payment(self.share, 5000, paid=False)
        self.assertEqual(payment.activity_ids.user_id, _secretary_users(self.env), "The same task as any other payment.")
        self.assertEqual(self.vet.account_amount, 10000, "Requested is not paid.")
        self._pay(payment, self.secretary_user)
        self.assertEqual((payment.state, payment.transfer_reference, len(payment.receipt_ids)), ('paid', 'TR-TEST-1', 1))
        self.assertEqual(self.vet.account_amount, 5000)
        self._figures_add_up_with_partners()
        self.assertEqual(self.vet.read(names), before)
        self._undo(payment, self.secretary_user)
        self.assertEqual((payment.state, self.vet.account_amount), ('to_pay', 10000))

    def _figures_add_up_with_partners(self):
        self.assertAlmostEqual(self.vet.centre_amount, self.vet.committed_amount + self.vet.available_amount)
        self.assertAlmostEqual(self.vet.grant_current, self.vet.centre_amount + self.vet.partner_amount)

    def test_without_partners_nothing_changes_but_the_split(self):
        self._example(partner=False)
        self.assertEqual((self.vet.grant_current, self.vet.centre_amount, self.vet.available_amount), (80000, 80000, 13000))
        self._figures_add_up(self.vet)
        self.assertEqual((self.vet.grants_available_amount, self.vet.support_balance, self.vet.account_amount), (0, 7000, 25000))
        grants, _support, account = self._cards()
        self.assertIn('of the grant', grants)
        self.assertNotIn('partner', account)
        self.assertFalse(self.vet.partners_html)

    def test_support_spent_above_the_forecast_and_other_expenses_lower_what_is_left_for_grants(self):
        self._example()
        self._support(14000, paid=False)
        self.assertEqual((self.vet.grants_available_amount, self.vet.support_balance), (-1000, -7000))
        self._expense(self.vet, 500, category='other')
        self.assertEqual((self.vet.grants_available_amount, self.vet.support_balance), (-1500, -7000))
        self.assertIn('500\xa0€ in other expenses', self._cards()[0])

    def test_support_spent_before_ems_is_not_counted_twice(self):
        self.vet.write({'budget': 50000, 'legacy_committed': 40000, 'legacy_paid': 38000, 'legacy_support_generated': 9000})
        self._share(5000)
        self.env['ems.erasmus.project.income'].create({'project_id': self.vet.id, 'amount': 50000})
        names = ['committed_amount', 'paid_amount', 'pending_amount', 'available_amount', 'account_amount']
        before = self.vet.read(names)
        self.assertEqual(self.vet.support_balance, 9000)
        self.vet.legacy_support_spent = 6000
        self.assertEqual((self.vet.support_expense_amount, self.vet.support_balance), (6000, 3000))
        self.assertEqual(self.vet.read(names), before, "It is already in what was committed and paid before EMS.")
        self.assertEqual(self.vet.grants_available_amount, 2000, "45,000 - 34,000 of grants - 9,000 of support.")
        self.vet.legacy_partner_paid = 4000
        self.assertEqual((self.vet.account_amount, self.vet.paid_amount), (8000, 38000))
        self.assertEqual(self.vet.partner_share_ids.pending_amount, 1000)
        for vals in ({'legacy_support_spent': -1}, {'legacy_partner_paid': -1}, {'legacy_support_spent': 38001}):
            with self.assertRaises(ValidationError):
                self.vet.write(vals)

    def test_a_lower_final_grant_asks_to_review_the_partner(self):
        self._example()
        wizard_form = lambda: Form(self.env['ems.erasmus.project.balance.wizard'].with_user(self.erasmus_user).with_context(
            default_project_id=self.vet.id, default_final_grant=100000))
        form = wizard_form()
        self.assertFalse(form.review_partners)
        form.final_grant = 90000
        self.assertTrue(form.review_partners)
        self.share.payment_ids.sudo().write({'state': 'to_pay'})
        self.share.payment_ids.sudo().unlink()
        self.share.with_user(self.erasmus_user).unlink()
        form = wizard_form()
        form.final_grant = 90000
        self.assertFalse(form.review_partners, "Nobody's share to review.")

    def test_permissions_are_those_of_the_economy(self):
        self._example()
        payment = self._partner_payment(self.share, 100, paid=False)
        for user in (self.director_user, self.secretary_user):
            self.assertEqual(payment.with_user(user).share_id.name, 'Institut Soci (inventat)')
            for refused in (lambda: self.share.with_user(user).write({'amount': 1}),
                            lambda: payment.with_user(user).write({'amount': 1}),
                            lambda: self.env['ems.erasmus.partner.payment'].with_user(user).create(
                                {'share_id': self.share.id, 'amount': 1}),
                            lambda: self.vet.with_user(user).action_add_partner_payment()):
                with self.assertRaises(AccessError):
                    refused()
        for user in (self.director_user, self.erasmus_user):
            with self.assertRaises(AccessError):
                payment.with_user(user).action_register_transfer()
        for values in ({'state': 'paid'}, {'transfer_reference': 'X'}):
            with self.assertRaises(AccessError):
                payment.with_user(self.erasmus_user).with_context(ems_paid=True).write(values)
        with self.assertRaises(AccessError):
            self.vet.with_user(self.director_user).action_add_support_expense()
        with self.assertRaises(AccessError):
            self.vet.with_user(self.hos_user).read(['account_amount'])
        with self.assertRaises(AccessError):
            self.vet.with_user(self.hos_user).read(['partners_html'])
        self._pay(payment, self.secretary_user)
        for refused in (lambda: payment.with_user(self.erasmus_user).write({'amount': 1}),
                        lambda: payment.with_user(self.erasmus_user).unlink(),
                        lambda: payment.receipt_ids.with_user(self.secretary_user).unlink()):
            with self.assertRaises(UserError):
                refused()

    def test_the_payment_dialog_proposes_what_is_left_of_the_partner(self):
        self._example()
        action = self.vet.with_user(self.erasmus_user).action_add_partner_payment()
        with Form(self.env[action['res_model']].with_user(self.erasmus_user).with_context(**action['context']),
                  view='ems.view_erasmus_partner_payment_quick_form') as form:
            self.assertEqual((form.share_id, form.amount, form.is_above_share), (self.share, 5000, False))
            form.amount = 5001
            self.assertTrue(form.is_above_share, "It warns, it does not block.")
        with self.assertRaises(ValidationError):
            self._partner_payment(self.share, 0, paid=False)

    def test_the_excel_lists_each_partner_and_its_payments(self):
        self._example()
        _summary, workbook = self._summary()
        rows = [row for row in workbook['Partners'].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(rows[0][:4], ('Institut Soci (inventat)', 'Share', 20000, None))
        self.assertEqual((rows[1][0], rows[1][1], rows[1][2], rows[1][5]), ('Institut Soci (inventat)', 'Payment', 15000, 'TR-TEST-1'))

    def test_the_archive_has_the_agreement_and_the_receipts(self):
        self._example()
        self.share.attachment_ids = [(0, 0, {'name': 'partner-agreement.pdf', 'raw': PDF})]
        export = self.env['ems.erasmus.export'].with_user(self.erasmus_user).create({'scope': 'project', 'project_id': self.vet.id})
        export.action_generate()
        with export._ems_zip() as archive:
            names = " ".join(name for name in zipfile.ZipFile(archive).namelist() if 'Institut_Soci' in name or 'Soci' in name)
        self.assertIn('partner-agreement.pdf', names)
        self.assertIn('receipt.pdf', names)


@tagged('post_install', '-at_install')
class TestErasmusClosedProjectSupport(ErasmusProjectMoneyCase):
    """Issue #1048 - the support of a closed project is spent without reopening it, and nothing else."""

    def test_an_expense_of_a_closed_project_only_takes_from_its_support(self):
        self._closed()
        other = self._support(100, project=self.hed)
        before = self.hed.read(['support_balance', 'account_amount'])
        expense = self._expense(self.vet, 400, user=self.erasmus_user)
        self.assertEqual((expense.category, self.vet.support_balance, self.vet.account_amount), ('organisational_support', 12600, 13000))
        self.assertFalse(self.vet.with_user(self.erasmus_user).step_key, "Its path stays finished.")
        self._pay(expense, self.secretary_user)
        self.assertEqual((expense.state, self.vet.account_amount, self.vet.active), ('paid', 12600, False))
        self.assertEqual(self.hed.read(['support_balance', 'account_amount']), before)
        self.assertTrue(other)

    def test_its_expenses_are_paid_corrected_and_cancelled(self):
        self._closed()
        team = lambda record: record.with_user(self.erasmus_user)
        expense = self._support(400)
        self.assertTrue(team(expense).can_manage)
        self._undo(expense, self.secretary_user)
        self._pay(expense, self.secretary_user)
        self._wizard(team(expense).action_correct(), self.erasmus_user, reason='Credit note', amount=300)
        self._wizard(team(expense).action_open_reconcile_wizard(), self.erasmus_user, note='TR-BACK')
        self.assertEqual((self.vet.support_expense_amount, self.vet.account_amount), (5300, 12700))
        self._wizard(team(expense).action_correct(), self.erasmus_user, reason='Again', amount=350)
        self.assertEqual(self.vet.support_expense_amount, 5350, "The difference, to pay.")
        mistake = self._support(10, paid=False)
        self._cancel_expense(mistake)
        self.assertEqual((mistake.state, self.vet.support_expense_amount), ('cancelled', 5350))
        with self.assertRaises(UserError):
            team(mistake).unlink()

    def test_everything_else_of_a_closed_project_is_refused(self):
        self._closed()
        support = self._support(50, paid=False)
        paid = self._support(60)
        open_other = self._expense(self.hed, 5, category='other')
        team = lambda record: record.with_user(self.erasmus_user)
        payment = self.share.payment_ids[0]
        refused = {
            'another category': lambda: self._expense(self.vet, 5, user=self.erasmus_user, category='other'),
            'to another category': lambda: team(support).write({'category': 'other'}),
            'to another category and project': lambda: team(support).write({'category': 'other', 'project_id': self.hed.id}),
            'corrected to another category': lambda: self._wizard(
                team(paid).action_correct(), self.erasmus_user, reason='x', category='other'),
            'moved in': lambda: team(open_other).write({'project_id': self.vet.id}),
            'share': lambda: team(self.share).write({'amount': 1}),
            'new share': lambda: self._share(5),
            'partner payment': lambda: self._partner_payment(self.share, 5, paid=False),
            'payment undone': lambda: self._undo(payment, self.secretary_user),
            'grant': lambda: team(self.first).write({'grant_amount': 9}),
            'invoice': lambda: self._invoice(self.first, 5),
            'income': lambda: self.env['ems.erasmus.project.income'].with_user(self.erasmus_user).create(
                {'project_id': self.vet.id, 'amount': 5}),
            'legacy': lambda: team(self.vet).write({'legacy_partner_paid': 1}),
            'document': lambda: self._add_document('agreement'),
        }
        for name, refuse in refused.items():
            with self.subTest(name), self.assertRaises(UserError), self.cr.savepoint():
                refuse()
        self.assertEqual((support.category, support.project_id), ('organisational_support', self.vet))

    def test_a_partner_payment_to_transfer_keeps_the_project_open(self):
        self._example()
        self._settle()
        payment = self._partner_payment(self.share, 5, paid=False)
        self.vet.write({'date_start': date(2019, 1, 1), 'date_end': date(2019, 12, 31)})
        self._add_document('agreement')
        self._add_document('final_report')
        self.assertEqual(self._step(), ('transfers', 'blocked'))
        self.assertIn('Institut Soci', self.vet.with_user(self.erasmus_user).path_rows_html)
        with self.assertRaises(UserError):
            self.vet.with_user(self.erasmus_user).action_close()
        self._pay(payment, self.secretary_user)
        self.vet.with_user(self.erasmus_user).action_close()
        self.assertTrue(self.vet.closed_date, "The support left and not spent stops nothing.")

    def test_the_expense_dialog_offers_the_closed_projects_with_support(self):
        self._closed()
        action = self.hed.with_user(self.erasmus_user).action_add_support_expense()
        Expense = self.env['ems.erasmus.expense'].with_user(self.erasmus_user)
        with Form(Expense.with_context(**action['context']), view='ems.view_erasmus_expense_quick_form') as form:
            self.assertEqual((form.project_id, form.category), (self.hed, 'organisational_support'))
            form.project_id = self.vet
            form.concept = 'Fair'
            form.amount = 13000
            self.assertFalse(form.support_excess)
            form.amount = 13000.5
            self.assertEqual(form.support_excess, 0.5, "It warns, it does not block.")
        self.assertEqual((form.record.project_id, form.record.support_excess), (self.vet, 0.5))
        named = self.vet.with_user(self.erasmus_user).with_context(show_support_left=True, lang='en_US')
        self.assertEqual(named.display_name, '2019-VET (closed) · -0.50\xa0€ left')
        self.assertEqual(self.vet.with_user(self.hos_user).with_context(show_support_left=True).display_name, '2019-VET',
                         "No amount for who does not read the economy.")

    def test_the_list_shows_the_closed_projects_until_their_support_is_spent(self):
        self._closed()
        arch = self.env['ems.erasmus.project'].with_user(self.erasmus_user).get_view(
            self.env.ref('ems.view_erasmus_economy_panel_search').id, 'search')['arch']
        self.assertIn('name="current"', arch)
        self.assertIn('search_default_current', self.env.ref('ems.action_erasmus_project').context)
        Project = self.env['ems.erasmus.project'].with_user(self.erasmus_user)
        domain = ['|', ('active', '=', True), '&', ('closed_date', '!=', False), ('support_balance', '>', 0)]
        self.assertEqual((self.vet.project_state, self.hed.project_state), ('closed', 'running'))
        self.assertIn(self.vet, Project.search(domain))
        self._support(13000)
        self.assertNotIn(self.vet, Project.search(domain))


@tagged('post_install', '-at_install')
class TestErasmusProjectMoneyTour(HttpCase, ErasmusProjectMoneyCase):
    """Issue #1048 - the three cards, the short expense dialog and a partner's payment, for the team and
    the Secretary, and a closed project on a phone."""

    def test_team_secretary_and_phone(self):
        (self.erasmus_user | self.secretary_user).lang = 'en_US'
        self._example()
        url = f'/odoo/action-ems.action_erasmus_project/{self.vet.id}'
        self.start_tour(url, 'ems_erasmus_project_money_team', login=self.erasmus_user.login)
        expense = self.vet.expense_ids.filtered(lambda line: line.concept == 'Tour fair')
        self.assertEqual((expense.amount, expense.category), (300, 'organisational_support'))
        payment = self.share.payment_ids.filtered(lambda line: line.state == 'to_pay')
        self.assertEqual(payment.amount, 5000)
        self.start_tour(f'/odoo/ems.erasmus.partner.payment/{payment.id}', 'ems_erasmus_project_money_secretary',
                        login=self.secretary_user.login)
        self.assertEqual(payment.state, 'paid')

    def test_a_closed_project_on_the_list_and_on_a_phone(self):
        (self.erasmus_user | self.secretary_user).lang = 'en_US'
        self._closed()
        self.start_tour('/odoo/action-ems.action_erasmus_project', 'ems_erasmus_project_money_list', login=self.erasmus_user.login)
        self.browser_size = '375x812'
        self.start_tour(f'/odoo/action-ems.action_erasmus_project/{self.vet.id}', 'ems_erasmus_project_money_phone',
                        login=self.secretary_user.login)
        self.start_tour('/odoo/action-ems.action_erasmus_project', 'ems_erasmus_project_money_phone_list',
                        login=self.secretary_user.login)
