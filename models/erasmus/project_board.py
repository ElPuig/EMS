# -*- coding: utf-8 -*-
"""Issue #1065 - "Projects": the organisational support left on top, a card per project with its money and
what comes now, and a line per closed one. The figures are the stored ones of economy.py, for whoever
reads the economy only. See docs/en/developers/erasmus/economy.md, "The projects' screen"."""

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.tools import format_list

from .economy import ECONOMY_READERS
from .steps import PATH_READERS

# The projects the screen opens with (its search's "current" filter): a closed one while it has support left.
WITH_SUPPORT = ['|', ('active', '=', True), '&', ('closed_date', '!=', False), ('support_balance', '>', 0)]


class EmsErasmusProject(models.Model):
    _inherit = 'ems.erasmus.project'

    # A closed project is one line: nothing to fold.
    _ems_fold_finished = False

    card_money_html = fields.Html(string="Money on its card", compute='_compute_card_money_html', sanitize=False,
                                  groups=ECONOMY_READERS)
    card_turn = fields.Char(string="Whose turn on its card", compute='_compute_card_now', groups=PATH_READERS)
    card_turn_text = fields.Char(string="Whose turn, in words", compute='_compute_card_now', groups=PATH_READERS)
    card_step = fields.Char(string="What comes now on its card", compute='_compute_card_now', groups=PATH_READERS)

    @api.depends_context('lang')
    @api.depends('card_group', 'grants_available_amount', 'support_balance', 'account_amount')
    def _compute_card_money_html(self):
        for project in self:
            support, account = project._ems_money(project.support_balance), project._ems_money(project.account_amount)
            if project.card_group == 'finished':
                project.card_money_html = Markup("<span>{}</span><span>{}</span>").format(
                    _("%s of support left", support), _("In the account: %s", account))
                continue
            low = project.currency_id.compare_amounts(project.grants_available_amount, 0) < 0
            project.card_money_html = Markup(
                "<div class='o_ems_project_figures'><div class='{css}'><strong>{grants}</strong><span>{for_grants}</span></div>"
                "<div><strong>{support}</strong><span>{left}</span></div></div>"
                "<div class='o_ems_project_account'><span>{in_account}</span><strong>{account}</strong></div>").format(
                css='o_ems_project_low' if low else '', grants=project._ems_money(project.grants_available_amount),
                for_grants=_("for grants"), support=support, left=_("support left"), in_account=_("In the account"),
                account=account)

    @api.depends_context('uid', 'lang')
    def _compute_card_now(self):
        """What comes now and whose turn it is, for the projects under way: a line has no path to read."""
        running = self.filtered(lambda project: project.card_group != 'finished')
        (self - running).update({'card_turn': False, 'card_turn_text': False, 'card_step': False})
        for project, (_steps, step) in running._ems_current_steps().items():
            turn, words = project._ems_step_turn(step)
            title = project._ems_step_title(step)
            if step and step['key'] == 'mobilities' and not step['count_text']:
                words, title = _("Nothing pending"), _("No mobilities yet")
            elif step and step['key'] == 'transfers':
                title = step['count_text']
            project.update({'card_turn': turn, 'card_turn_text': words, 'card_step': title})

    @api.model
    def ems_support_left(self):
        """{'amount', 'detail', 'can_add'}: the support left of the projects the screen opens with, whatever is
        searched on it, and whose it is. False with none, or for whoever does not read the economy."""
        if not self.env.user.has_groups(ECONOMY_READERS):
            return False
        projects = self.with_context(active_test=False).search(WITH_SUPPORT)
        if not projects:
            return False
        parts = [_("%(amount)s of %(project)s", amount=project._ems_money(project.support_balance), project=project.display_name)
                 for project in projects if not project.currency_id.is_zero(project.support_balance)]
        return {
            'amount': projects[0]._ems_money(sum(projects.mapped('support_balance'))),
            'detail': " ".join(filter(None, [parts and f"{format_list(self.env, parts)}.", _("It is not money for grants.")])),
            'can_add': self.env['ems.erasmus.expense'].has_access('create')}
