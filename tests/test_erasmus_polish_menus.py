from odoo.tests.common import HttpCase, tagged

from .test_erasmus_satisfaction import ErasmusSatisfactionCase


@tagged('post_install', '-at_install')
class TestErasmusPolishMenus(ErasmusSatisfactionCase):
    """Issue #789 - the Erasmus+ menus."""

    def test_projects_open_on_the_economic_figures(self):
        """10.1, #1056: cards, list with the panel's amounts, the comparison by call, then the project."""
        action = self.env.ref('ems.action_erasmus_project')
        self.assertEqual(action.view_mode, 'kanban,list,pivot,form')
        self.assertEqual(action.view_ids.sorted('sequence').view_id[:2],
                         self.env.ref('ems.view_erasmus_economy_panel_kanban') | self.env.ref('ems.view_erasmus_economy_panel_list'))
        for user in (self.technician_user, self.env.ref('base.user_admin')):
            self.assertIn(self.env.ref('ems.menu_erasmus_projects').id,
                          self.env['ir.ui.menu'].with_user(user)._visible_menu_ids())

    def test_low_scores_from_the_quality_panel(self):
        """12.6: how many low scores, how many without an improvement action, and a link to them."""
        self.env['ems.erasmus.satisfaction'].search([('is_low', '=', True)]).unlink()  # The database's own.
        survey, other = self._open()
        survey._ems_portal_answer(5, what_failed='No tasks')
        other._ems_portal_answer(4, what_failed='No mentor')
        Panel = self.env['ems.erasmus.quality.panel'].with_user(self.technician_user).with_context(lang='en_US')
        self.technician_user.groups_id |= self.env.ref('ems.group_teacher')
        other.with_user(self.technician_user).action_create_improvement()
        panel = Panel.create({'course_id': self.call.course_id.id})
        self.assertEqual(panel.low_note, "1 low score without improvement")
        action = panel.action_open_low_scores()
        self.assertLessEqual(survey | other, self.env['ems.erasmus.satisfaction'].search(action['domain']))
        self.assertEqual(action['context'], {'search_default_no_action': 1})
        survey.with_user(self.technician_user).action_create_improvement()
        self.assertFalse(Panel.create({'course_id': self.call.course_id.id}).low_note, "Nothing left: no line.")


@tagged('post_install', '-at_install')
class TestErasmusPolishMenusTour(HttpCase, ErasmusSatisfactionCase):
    """Issue #789 (12.6) - the coordinator goes from the panel to the low scores without an action."""

    def test_low_scores_link(self):
        survey, _other = self._open()
        survey._ems_portal_answer(3, what_failed='No mentor')
        self.technician_user.lang = 'en_US'
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_polish_menus_low_scores',
                        login=self.technician_user.login)
