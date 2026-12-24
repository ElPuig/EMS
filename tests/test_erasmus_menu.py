from odoo.tests.common import tagged

from .common import create_role_user
from .test_erasmus_scoring import ErasmusScoringCase

# Issue #1001: the Erasmus+ bar, by role (English names, the source language).
TEAM_BAR = ['Home', 'Calls', 'Mobilities', 'Projects', 'Quality', 'Configuration']
REMOVED = ('menu_erasmus_calls', 'menu_erasmus_applications', 'menu_erasmus_ranking', 'menu_erasmus_resolutions',
           'menu_erasmus_claims', 'menu_erasmus_offers', 'menu_erasmus_mobilities_to_validate',
           'menu_erasmus_host_entities', 'menu_erasmus_support_rates', 'menu_erasmus_quality_history')


@tagged('post_install', '-at_install')
class TestErasmusMenu(ErasmusScoringCase):
    """Issue #1001 - a shorter menu: from 26 entries to about 13. Classificació, Resolucions,
    Reclamacions and Ofertes are opened from the call; Gestió econòmica is in each project, and
    only Secretaria keeps the lists of every project's payments ("Payments")."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.director_user = create_role_user(cls, 'director', 'test_menu_director')
        cls.admin_user = create_role_user(cls, 'academic_admin', 'test_menu_admin')

    def _visible(self, user):
        return set(self.env['ir.ui.menu'].with_user(user)._visible_menu_ids())

    def _bar(self, user, parent='ems.menu_erasmus'):
        """The names of `parent`'s entries `user` sees, in the order the bar shows them."""
        visible = self._visible(user)
        menus = self.env.ref(parent).with_context(**{'ir.ui.menu.full_list': True}).child_id
        menus = menus.filtered(lambda menu: menu.id in visible).sorted(lambda menu: (menu.sequence, menu.id))
        return menus.with_context(lang='en_US').mapped('name')

    def _leaves(self, user):
        """Every entry `user` can open under Erasmus+ (an entry with an action)."""
        visible = self._visible(user)
        menus = self.env['ir.ui.menu'].with_context(**{'ir.ui.menu.full_list': True}).search(
            [('id', 'child_of', self.env.ref('ems.menu_erasmus').id), ('action', '!=', False)])
        return menus.filtered(lambda menu: menu.id in visible)

    def test_the_team_bar(self):
        self.assertEqual(self._bar(self.erasmus_user), TEAM_BAR)
        mobilities = self.env.ref('ems.menu_erasmus_section_mobilities')
        self.assertEqual(mobilities.action, self.env.ref('ems.action_erasmus_mobility'), "One screen (issue #1065).")
        self.assertFalse(mobilities.child_id)
        quality = self.env.ref('ems.menu_erasmus_section_quality')
        self.assertEqual(quality.action, self.env.ref('ems.action_erasmus_quality_panel_open'), "One entry (issue #1044).")
        self.assertFalse(quality.child_id)
        config = self.env.ref('ems.menu_erasmus_section_config')
        self.assertEqual(config.action, self.env.ref('ems.action_erasmus_configuration'), "One screen (issue #1065).")
        self.assertFalse(config.child_id)
        self.assertLessEqual(len(self._leaves(self.erasmus_user)), 10)

    def test_pending_opens_the_pending_screen(self):
        pending = self.env.ref('ems.menu_erasmus_pending')
        self.assertEqual(pending.parent_id, self.env.ref('ems.menu_erasmus'))
        self.assertEqual(pending.action, self.env.ref('ems.action_erasmus_pending'))
        self.assertEqual(pending.action.tag, 'ems.erasmus_pending')
        for user in (self.erasmus_user, self.hos_user, self.director_user, self.secretary_user, self.teacher_user,
                     self.admin_user):
            self.assertEqual(self._bar(user)[0], 'Home', user.login)

    def test_home_is_inici_in_the_menu_and_the_tab(self):
        """Issue #1056: a translation left from its earlier name won over the new one."""
        for record in (self.env.ref('ems.menu_erasmus_pending'), self.env.ref('ems.action_erasmus_pending')):
            self.assertEqual([record.with_context(lang=lang).name for lang in ('ca_ES', 'es_ES')], ['Inici', 'Inicio'])

    def test_calls_open_the_list_of_calls(self):
        """Its applications, ranking, resolutions, claims and offers are the call's buttons."""
        calls = self.env.ref('ems.menu_erasmus_section_calls')
        self.assertEqual(calls.action, self.env.ref('ems.action_erasmus_call'))
        for xmlid in REMOVED:
            self.assertFalse(self.env.ref(f'ems.{xmlid}', raise_if_not_found=False), xmlid)

    def test_head_of_studies_reaches_through_the_call(self):
        """They used Applications, Ranking and Resolutions from the menu: now from the call."""
        self.assertEqual(self._bar(self.hos_user)[:3], ['Home', 'Calls', 'Mobilities'])
        self.assertFalse({'Quality', 'Configuration', 'Payments'} & set(self._bar(self.hos_user)))
        arch = self.env['ems.erasmus.call'].with_user(self.hos_user).get_views([(False, 'form')])['views']['form']['arch']
        for button in ('action_view_applications', 'action_view_ranking', 'action_view_resolutions'):
            self.assertIn(f'name="{button}"', arch, button)

    def test_the_calls_team_buttons_are_only_the_teams(self):
        """Issue #1065: EMS refused them to the Head of Studies and the Director, but offered them."""
        buttons = ('action_announce', 'action_close', 'action_back_to_draft', 'action_offer_place')
        for user, offered in ((self.erasmus_user, True), (self.admin_user, True), (self.hos_user, False),
                              (self.director_user, False)):
            arch = self.env['ems.erasmus.call'].with_user(user).get_views([(False, 'form')])['views']['form']['arch']
            for button in buttons:
                self.assertEqual(f'name="{button}"' in arch, offered, (user.login, button))

    def test_payments_only_for_the_secretariat(self):
        self.assertEqual(self._bar(self.secretary_user), ['Home', 'Projects', 'Payments'])
        self.assertEqual(self._bar(self.secretary_user, 'ems.menu_erasmus_section_finances'),
                         ['Grant payments', 'Services paid by the centre', 'Project expenses'])
        for user in (self.erasmus_user, self.director_user, self.hos_user):
            self.assertNotIn('Payments', self._bar(user), user.login)
        self.assertIn('Payments', self._bar(self.admin_user), "The administrator is above everyone.")

    def test_direction(self):
        bar = self._bar(self.director_user)
        self.assertIn('Projects', bar)
        self.assertFalse({'Quality', 'Configuration', 'Payments'} & set(bar))

    def test_my_participation_only_for_the_teachers(self):
        self.assertEqual(self._bar(self.teacher_user), ['Home', 'My participation'])
        self.assertEqual(self._bar(self.teacher_user, 'ems.menu_erasmus_section_mine'),
                         ['Staff calls', 'My applications', 'My mobilities'])
        self.assertNotIn('My participation', self._bar(self.erasmus_user))
        self.assertNotIn('My participation', self._bar(self.secretary_user))

    def test_configuration_only_for_the_coordination(self):
        for user in (self.hos_user, self.director_user, self.secretary_user, self.teacher_user):
            self.assertNotIn('Configuration', self._bar(user), user.login)
        self.assertIn('Configuration', self._bar(self.admin_user))
