from odoo.exceptions import AccessError
from odoo.tests import Form
from odoo.tests.common import HttpCase, tagged
from odoo.tools.safe_eval import safe_eval

from .test_erasmus_project_money import ErasmusProjectMoneyCase

MONEY = ('support_balance', 'account_amount', 'grants_available_amount')


class ErasmusProjectBoardCase(ErasmusProjectMoneyCase):
    """Issue #1065 - "Projects": the support left on top, a card per project, a line per closed one."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.erasmus_user | cls.secretary_user | cls.director_user | cls.hos_user).lang = 'en_US'
        cls.env.flush_all()
        # Only the test's own (rolled back): neither under way nor closed with support.
        cls.env.cr.execute("UPDATE ems_erasmus_project SET active = FALSE, closed_date = NULL, card_group = 'finished' "
                           "WHERE id NOT IN %s", (tuple((cls.vet | cls.hed).ids),))
        cls.env.invalidate_all()


@tagged('post_install', '-at_install')
class TestErasmusProjectBoard(ErasmusProjectBoardCase):

    def _project(self, user):
        return self.env['ems.erasmus.project'].with_user(user).with_context(lang='en_US')

    def _opened_with(self, user):
        """The projects the screen shows when `user` opens it: its action's filter, as their search view has it."""
        Project = self._project(user)
        arch = Project.get_view(self.env.ref('ems.view_erasmus_economy_panel_search').id, 'search')['arch']
        domain = arch.split('name="current"')[1].split('domain="')[1].split('"')[0]
        return Project.search(safe_eval(domain.replace('&amp;', '&').replace('&gt;', '>')))

    def test_the_support_left_is_the_projects_sum(self):
        self._closed()
        self.hed.legacy_support_generated = 2500.5
        shown = self._opened_with(self.erasmus_user)
        self.assertEqual(shown, self.vet | self.hed)
        self.assertEqual(sum(shown.mapped('support_balance')), 15500.5, "The closed one's 13,000 € included.")
        support = self._project(self.erasmus_user).ems_support_left()
        self.assertEqual(support['amount'], '15,500.50\xa0€')
        self.assertIn('13,000\xa0€ of 2019-VET', support['detail'])
        self.assertIn('2,500.50\xa0€ of 2019-HED', support['detail'])
        # Spent to the end, the closed one is out of the screen, of the total and of its explanation.
        self._support(13000)
        support = self._project(self.erasmus_user).ems_support_left()
        self.assertEqual(support['amount'], '2,500.50\xa0€')
        self.assertNotIn('2019-VET', support['detail'])
        self.assertEqual(self._opened_with(self.erasmus_user), self.hed)

    def test_nothing_left_and_no_project(self):
        support = self._project(self.erasmus_user).ems_support_left()
        self.assertEqual((support['amount'], support['detail']), ('0\xa0€', "It is not money for grants."))
        (self.vet | self.hed).active = False
        self.assertFalse(self._project(self.erasmus_user).ems_support_left())

    def test_who_sees_the_amounts(self):
        """The team, the Secretary and the Director; the Head of Studies opens the screen with none."""
        self._closed()
        view = self.env.ref('ems.view_erasmus_economy_panel_kanban').id
        for user, can_add in ((self.erasmus_user, True), (self.secretary_user, True), (self.director_user, False)):
            with self.subTest(user=user.login):
                self.assertEqual(self._project(user).ems_support_left()['can_add'], can_add)
                self.assertIn('card_money_html', self._project(user).get_view(view, 'kanban')['arch'])
        Project = self._project(self.hos_user)
        self.assertFalse(Project.ems_support_left())
        self.assertEqual(self._opened_with(self.hos_user), self.hed, "It opens, with the ones under way.")
        kanban = Project.get_view(view, 'kanban')
        for name in MONEY + ('card_money_html',):
            self.assertNotIn(name, kanban['arch'])
            with self.assertRaises(AccessError):
                self.hed.with_user(self.hos_user).read([name])
        search = Project.get_view(self.env.ref('ems.view_erasmus_economy_panel_search').id, 'search')['arch']
        self.assertNotIn('support_balance', search)
        self.assertNotIn('available_amount', search)

    def test_a_card_says_the_money_and_what_comes_now(self):
        self._example()
        card = self.vet.with_user(self.erasmus_user).with_context(lang='en_US')
        money = str(card.card_money_html)
        for text in ('>0\xa0€<', 'for grants', '7,000\xa0€', 'support left', 'In the account', '10,000\xa0€'):
            self.assertIn(text, money)
        self.assertEqual((card.card_turn, card.card_turn_text, card.card_step),
                         ('mine', "Your turn", "Add the grant agreement"))
        # Whoever only reads the path: the team's turn.
        hos = self.vet.with_user(self.hos_user).with_context(lang='en_US')
        self.assertEqual((hos.card_turn, hos.card_step), ('waiting', "Add the grant agreement"))
        # Something the Secretary has to transfer: how many, and nobody else's button.
        self._add_document('agreement')
        self._support(100, paid=False)
        self.env.invalidate_all()
        self.assertEqual((card.card_turn, card.card_turn_text, card.card_step),
                         ('waiting', "Waiting for the Secretary", "1 to transfer"))

    def test_a_project_with_no_mobilities_waits_for_nobody(self):
        self.vet.budget = 1000
        self._add_document('agreement')
        self.vet.write({'date_start': '2090-01-01', 'date_end': '2090-12-31'})
        card = self.vet.with_user(self.erasmus_user).with_context(lang='en_US')
        self.assertEqual((card.step_key, card.card_turn_text, card.card_step),
                         ('mobilities', "Nothing pending", "No mobilities yet"))

    def test_a_closed_project_is_a_line(self):
        self._closed()
        line = self.vet.with_user(self.erasmus_user).with_context(lang='en_US')
        self.assertFalse(line.card_step, "A line has no path to compute.")
        money = str(line.card_money_html)
        self.assertIn('13,000\xa0€ of support left', money)
        self.assertIn('In the account: 13,000\xa0€', money)
        groups = self._project(self.erasmus_user).web_read_group(
            [('id', 'in', (self.vet | self.hed).ids), ('active', 'in', (True, False))], [], ['card_group'])['groups']
        self.assertEqual([(group['card_group'], group['__fold']) for group in groups], [('active', False), ('finished', False)])

    def test_an_expense_from_the_top_asks_for_its_project(self):
        self._closed()
        action = self._project(self.secretary_user).action_add_support_expense()
        Expense = self.env['ems.erasmus.expense'].with_user(self.secretary_user)
        with Form(Expense.with_context(**action['context']), view='ems.view_erasmus_expense_quick_form') as form:
            self.assertFalse(form.project_id)
            form.project_id = self.vet
            form.concept = 'Fair'
            form.amount = 1000
        self.assertEqual((form.record.project_id, form.record.category), (self.vet, 'organisational_support'))
        with self.assertRaises(AccessError):
            self._project(self.director_user).action_add_support_expense()

    def test_no_query_per_card(self):
        names = ['display_name', 'card_money_html', 'card_turn', 'card_turn_text', 'card_step']

        def queries(projects):
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            projects.with_user(self.erasmus_user).read(names)
            return self.env.cr.sql_log_count - before
        queries(self.vet)  # what the first call of the test loads once
        one = queries(self.vet)
        more = self.vet | self.hed | self.env['ems.erasmus.project'].create([
            {'name': f'Board project {index}', 'kind': 'ka121_vet', 'budget': 1000} for index in range(8)])
        self.assertLessEqual(queries(more), one + 2)


@tagged('post_install', '-at_install')
class TestErasmusProjectBoardTour(HttpCase, ErasmusProjectBoardCase):

    def test_the_team_adds_an_expense_from_the_top(self):
        self._closed()
        self.hed.legacy_support_generated = 2000
        self.start_tour('/odoo/action-ems.action_erasmus_project', 'ems_erasmus_project_board', login=self.erasmus_user.login)
        expense = self.hed.expense_ids
        self.assertEqual((expense.amount, expense.category), (500, 'organisational_support'))

    def test_the_other_roles(self):
        """The Head of Studies with no amount at all, the Director reading them with no button."""
        self._closed()
        self.start_tour('/odoo/action-ems.action_erasmus_project', 'ems_erasmus_project_board_no_money',
                        login=self.hos_user.login)
        self.start_tour('/odoo/action-ems.action_erasmus_project', 'ems_erasmus_project_board_director',
                        login=self.director_user.login)
