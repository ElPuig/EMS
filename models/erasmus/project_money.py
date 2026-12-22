# -*- coding: utf-8 -*-
"""Issue #1048 - whose money a project's is: the part of each partner and its payments, and the three
cards that say what is left for grants, what is left of the organisational support and what there is in
the account. The figures are in economy.py, with the rest of the project's. See
docs/en/developers/erasmus/economy.md, "Partners, support left and the account"."""

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date, formatLang

from .economy import ECONOMY_READERS, _check_manager
from .grant import _ask_transfer, _check_transfer_fields, _transfer_wizard_action, _undo_wizard_action
from .workflow import check_workflow_create, check_workflow_write, staff_wizard

PROJECT_STATES = [('running', "Under way"), ('closed', "Closed")]


class EmsErasmusPartnerShare(models.Model):
    """The part of a project's grant that belongs to another centre, with the agreement signed with it.
    A name, not a contact: the Erasmus team cannot create contacts, nor needs to browse the centre's."""
    _name = 'ems.erasmus.partner.share'
    _description = 'Erasmus+ project partner'
    _inherit = ['ems.erasmus.project.line']
    _order = 'id'

    name = fields.Char(string="Entity", required=True)
    date = fields.Date(string="Agreement date")
    amount = fields.Monetary(string="Its part")
    attachment_ids = fields.Many2many(string="Signed agreement", relation='ems_erasmus_partner_share_attachment_rel')
    payment_ids = fields.One2many(string="Payments", comodel_name='ems.erasmus.partner.payment', inverse_name='share_id')
    paid_amount = fields.Monetary(string="Paid", compute='_compute_payments')
    pending_amount = fields.Monetary(string="Pending", compute='_compute_payments', help="Its part minus what it has been paid.")
    unrequested_amount = fields.Monetary(string="Not requested yet", compute='_compute_payments')

    @api.depends('amount', 'payment_ids.amount', 'payment_ids.state', 'project_id.legacy_partner_paid',
                 'project_id.partner_share_ids')
    def _compute_payments(self):
        """What was paid before EMS is written down for the whole project: with a single partner, it is its."""
        for share in self:
            legacy = share.project_id.legacy_partner_paid if len(share.project_id.partner_share_ids) == 1 else 0.0
            payments = share.payment_ids
            share.paid_amount = sum(payments.filtered(lambda payment: payment.state == 'paid').mapped('amount')) + legacy
            share.pending_amount = share.amount - share.paid_amount
            share.unrequested_amount = share.amount - sum(payments.mapped('amount')) - legacy

    @api.constrains('amount')
    def _check_amount(self):
        for share in self:
            if share.amount <= 0:
                raise ValidationError(_("A partner's part is an amount above zero."))

    def _ems_label(self):
        return _("Partner centre")

    def _ems_summary(self):
        self.ensure_one()
        return f"{self.name}, {formatLang(self.env, self.amount, currency_obj=self.currency_id)}"


class EmsErasmusPartnerPayment(models.Model):
    """What the centre transfers to a partner of its part: asked by the Erasmus team, paid by the Secretary
    with the same wizard as the rest. It is no expense of the project: it only lowers the account."""
    _name = 'ems.erasmus.partner.payment'
    _description = 'Erasmus+ payment to a partner'
    _inherit = ['ems.base']
    _order = 'date desc, id desc'

    share_id = fields.Many2one(string="Partner centre", comodel_name='ems.erasmus.partner.share', required=True,
                               ondelete='restrict', index=True, tracking=True)
    project_id = fields.Many2one(string="Project", related='share_id.project_id', store=True, index=True)
    date = fields.Date(string="Date", required=True, tracking=True,
                       default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    currency_id = fields.Many2one(string="Currency", related='share_id.currency_id')
    amount = fields.Monetary(string="Amount", required=True, tracking=True)
    state = fields.Selection(string="State", required=True, default='to_pay', readonly=True, tracking=True,
                             selection=[('to_pay', "To pay"), ('paid', "Paid")])
    paid_date = fields.Date(string="Paid on", readonly=True)
    paid_by_id = fields.Many2one(string="Marked paid by", comodel_name='res.users', readonly=True)
    transfer_reference = fields.Char(string="Transfer reference", readonly=True)
    receipt_ids = fields.Many2many(string="Transfer receipts", comodel_name='ir.attachment',
                                   relation='ems_erasmus_partner_payment_receipt_rel', readonly=True,
                                   help="Added by the Secretary when registering the transfer.")
    is_above_share = fields.Boolean(string="More than what is left of its part", compute='_compute_is_above_share')

    @api.depends('share_id.name', 'date')
    def _compute_display_name(self):
        for payment in self:
            payment.display_name = f"{payment.share_id.name} - {format_date(self.env, payment.date)}"

    @api.depends('amount', 'state', 'share_id.unrequested_amount')
    def _compute_is_above_share(self):
        for payment in self:
            share, saved = payment.share_id, payment._origin
            left = share.unrequested_amount + (saved.amount if saved.share_id == share._origin else 0.0)
            payment.is_above_share = bool(share) and payment.state == 'to_pay' \
                and share.currency_id.compare_amounts(payment.amount, left) > 0

    @api.constrains('amount')
    def _check_amount(self):
        for payment in self:
            if payment.amount <= 0:
                raise ValidationError(_("A payment to a partner is an amount above zero."))

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        payments = super().create(vals_list)
        _ask_transfer(payments)
        return payments

    def write(self, vals):
        _check_transfer_fields(self, vals)
        check_workflow_write(self, vals)
        if not self.env.su and self.filtered(lambda payment: payment.state == 'paid'):
            raise UserError(_("A paid payment cannot change."))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda payment: payment.state == 'paid'):
            raise UserError(_("A paid payment cannot be deleted."))
        return super().unlink()

    def _ems_transfer_summary(self):
        self.ensure_one()
        return _("Erasmus+: pay %(amount)s to the partner %(partner)s", partner=self.share_id.name,
                 amount=formatLang(self.env, self.amount, currency_obj=self.currency_id))

    def action_register_transfer(self):
        return _transfer_wizard_action(self)

    def action_mark_unpaid(self):
        return _undo_wizard_action(self)

    def action_open(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form'}


class EmsErasmusProject(models.Model):
    """The partners of a project and its three cards (what is left for grants, of the support and in the
    account), with what each figure is made of."""
    _inherit = 'ems.erasmus.project'

    partner_share_ids = fields.One2many(string="Partners", comodel_name='ems.erasmus.partner.share',
                                        inverse_name='project_id', groups=ECONOMY_READERS)
    partner_payment_ids = fields.One2many(string="Payments to the partners", comodel_name='ems.erasmus.partner.payment',
                                          inverse_name='project_id', groups=ECONOMY_READERS)
    project_state = fields.Selection(string="State", selection=PROJECT_STATES, compute='_compute_project_state')
    grants_card_html = fields.Html(string="Available for grants, explained", compute='_compute_money_cards',
                                   sanitize=False, groups=ECONOMY_READERS)
    support_card_html = fields.Html(string="Support left, explained", compute='_compute_money_cards', sanitize=False,
                                    groups=ECONOMY_READERS)
    account_card_html = fields.Html(string="In the account, explained", compute='_compute_money_cards', sanitize=False,
                                    groups=ECONOMY_READERS)
    partners_html = fields.Html(string="Partners' card", compute='_compute_partners_html', sanitize=False,
                                groups=ECONOMY_READERS)
    partner_unrequested_amount = fields.Monetary(string="Not requested yet for the partners",
                                                 compute='_compute_partners_html', groups=ECONOMY_READERS)
    movements_html = fields.Html(string="Movements", compute='_compute_movements_html', sanitize=False,
                                 groups=ECONOMY_READERS)

    @api.depends('closed_date')
    def _compute_project_state(self):
        for project in self:
            project.project_state = 'closed' if project.closed_date else 'running'

    @api.depends_context('uid', 'show_support_left', 'lang')
    @api.depends('support_balance', 'closed_date')
    def _compute_display_name(self):
        """Where an expense chooses its project (`show_support_left`), each one says what it has left."""
        super()._compute_display_name()
        if not self.env.context.get('show_support_left') or not self.env.user.has_groups(ECONOMY_READERS):
            return
        for project in self.filtered('display_name'):
            text = _("%(project)s (closed) · %(amount)s left") if project.closed_date else _("%(project)s · %(amount)s left")
            project.display_name = text % {'project': project.display_name, 'amount': project._ems_money(project.support_balance)}

    # --- the cards ------------------------------------------------------------------------------

    def _ems_money(self, amount):
        """An amount in the cards: its cents only when it has any."""
        amount = self.currency_id.round(amount) + 0.0
        text = formatLang(self.env, amount, digits=0 if amount == int(amount) else 2)
        return f"{text}\N{NO-BREAK SPACE}{self.currency_id.symbol}"

    @api.model
    def _ems_render_meter(self, part, whole, label):
        """A bar of `part` over `whole`, which `label` says in words."""
        width = max(min(part / whole * 100, 100), 0) if whole > 0 else 100 if part > 0 else 0
        return Markup("<div class='o_ems_money_meter' role='img' aria-label='{label}' title='{label}'>"
                      "<i style='width:{width}%'></i></div>").format(label=label, width=f'{width:.1f}')

    def _ems_render_card(self, amount, why, meter=''):
        return Markup("<div class='o_ems_money_number'>{amount}</div>{meter}<p class='o_ems_money_why'>{why}.</p>").format(
            amount=self._ems_money(amount), meter=meter, why=why)

    @api.depends_context('lang')
    @api.depends('available_amount', 'grants_available_amount', 'centre_amount', 'grants_committed_amount', 'support_balance',
                 'support_generated', 'support_expense_amount', 'account_amount', 'received_amount', 'partner_paid_amount',
                 'paid_amount', 'partner_share_ids')
    def _compute_money_cards(self):
        for project in self:
            money = project._ems_money
            spent, shared = project.support_expense_amount, project.partner_share_ids or project.partner_paid_amount
            # What grants_available_amount sets aside for the support (_compute_economy).
            reserved = project.available_amount + spent - project.grants_available_amount
            other = project.centre_amount - project.grants_committed_amount - reserved - project.grants_available_amount
            project.grants_card_html = project._ems_render_card(project.grants_available_amount, " − ".join(filter(None, [
                _("%s of the centre", money(project.centre_amount)) if shared else _("%s of the grant", money(project.centre_amount)),
                _("%s in grants", money(project.grants_committed_amount)),
                not project.currency_id.is_zero(other) and _("%s in other expenses", money(other)),
                _("%s of support", money(reserved))])))
            why = _("%(spent)s spent of %(generated)s generated", spent=money(spent), generated=money(project.support_generated))
            project.support_card_html = project._ems_render_card(
                project.support_balance, why, project._ems_render_meter(spent, project.support_generated, why))
            project.account_card_html = project._ems_render_card(project.account_amount, " − ".join(filter(None, [
                _("%s received from SEPIE", money(project.received_amount)),
                shared and (_("%s to the partners", money(project.partner_paid_amount)) if len(project.partner_share_ids) > 1
                            else _("%s to the partner", money(project.partner_paid_amount))),
                _("%s paid", money(project.paid_amount))])))

    @api.depends_context('lang')
    @api.depends('partner_share_ids.name', 'partner_share_ids.amount', 'partner_share_ids.payment_ids.amount',
                 'partner_share_ids.payment_ids.state', 'legacy_partner_paid')
    def _compute_partners_html(self):
        for project in self:
            money, rows = project._ems_money, []
            for share in project.partner_share_ids:
                if project.currency_id.compare_amounts(share.pending_amount, 0) > 0:
                    left = Markup("<strong>{}</strong>").format(_("%s pending", money(share.pending_amount)))
                    requested = share.pending_amount - share.unrequested_amount
                    if project.currency_id.compare_amounts(requested, 0) > 0:
                        left += Markup(" · 🕓 {}").format(_("the Secretary has to transfer %s", money(requested)))
                else:
                    left = _("✓ All paid")
                rows.append(Markup(
                    "<div class='o_ems_money_partner'><div class='o_ems_money_row'><strong>{name}</strong><span>{part}</span></div>"
                    "{meter}<p class='o_ems_money_why'>{paid} · {left}</p></div>").format(
                    name=share.name, part=Markup(escape(_("Its part is %s"))) % Markup("<strong>{}</strong>").format(money(share.amount)), paid=_("%s paid", money(share.paid_amount)),
                    left=left, meter=project._ems_render_meter(share.paid_amount, share.amount, _(
                        "%(paid)s paid of %(amount)s", paid=money(share.paid_amount), amount=money(share.amount)))))
            if len(rows) > 1 and project.legacy_partner_paid:
                rows.append(Markup("<p class='o_ems_money_why'>{}</p>").format(
                    _("Besides, %s were paid to the partners before EMS.", money(project.legacy_partner_paid))))
            project.partners_html = Markup().join(rows) or False
            project.partner_unrequested_amount = sum(max(share.unrequested_amount, 0) for share in project.partner_share_ids)

    @api.depends_context('lang')
    @api.depends('expense_ids.concept', 'expense_ids.date', 'expense_ids.state', 'expense_ids.counted_amount')
    def _compute_movements_html(self):
        """The project's expenses, the latest first, each one a link to its form."""
        states = {'paid': _("✓ Paid"), 'to_pay': _("🕓 The Secretary pays it"), 'cancelled': _("Cancelled")}
        labels = {'date': _("Date"), 'state': _("State"), 'amount': _("Amount")}
        for project in self:
            rows = Markup().join(Markup(
                "<tr><td><a href='/odoo/action-ems.action_erasmus_expense/{id}'>{concept}</a></td>"
                "<td data-label='{labels[date]}'>{date}</td>"
                "<td data-label='{labels[state]}'><span class='o_ems_money_state o_ems_money_{key}'>{state}</span></td>"
                "<td class='text-end' data-label='{labels[amount]}'>{amount}</td></tr>").format(
                id=expense._origin.id, labels=labels, concept=expense.concept, date=format_date(self.env, expense.date),
                key=expense.state, state=states[expense.state], amount=project._ems_money(expense.counted_amount))
                for expense in project.expense_ids.filtered(lambda line: line._origin).sorted(lambda line: (line.date, line._origin.id), reverse=True))
            project.movements_html = rows and Markup(
                "<table class='o_ems_money_table'><thead><tr><th>{concept}</th><th>{labels[date]}</th><th>{labels[state]}</th>"
                "<th class='text-end'>{labels[amount]}</th></tr></thead><tbody>{rows}</tbody></table>").format(
                concept=_("Concept"), labels=labels, rows=rows)

    # --- their buttons --------------------------------------------------------------------------

    def action_add_support_expense(self):
        """The short dialog to register an organisational support expense, on a closed project too."""
        self.ensure_one()
        if not self.env['ems.erasmus.expense'].has_access('create'):
            raise AccessError(_("Only the Erasmus+ team and the Secretary register the project's expenses."))
        action = staff_wizard(self.env, 'ems.erasmus.expense', _("Add an expense"), project_id=self.id,
                              category='organisational_support')
        return {**action, 'views': [(self.env.ref('ems.view_erasmus_expense_quick_form').id, 'form')]}

    def action_add_partner_payment(self):
        """The dialog to ask the Secretary to pay a partner: the one still to be paid, and what is left."""
        self.ensure_one()
        _check_manager(self.env)
        self._ems_check_not_closed()
        pending = self.partner_share_ids.filtered(lambda share: share.unrequested_amount > 0)
        defaults = {'share_id': pending.id, 'amount': pending.unrequested_amount} if len(pending) == 1 else {}
        action = staff_wizard(self.env, 'ems.erasmus.partner.payment', _("Add a payment"), **defaults)
        return {**action, 'views': [(self.env.ref('ems.view_erasmus_partner_payment_quick_form').id, 'form')],
                'context': {**action['context'], 'payment_project_id': self.id}}


class EmsErasmusTransferWizard(models.TransientModel):
    _inherit = 'ems.erasmus.transfer.wizard'

    partner_payment_ids = fields.Many2many(string="Payments to the partners", comodel_name='ems.erasmus.partner.payment',
                                           relation='ems_erasmus_transfer_wizard_partner_payment_rel')


class EmsErasmusUndoTransferWizard(models.TransientModel):
    _inherit = 'ems.erasmus.undo.transfer.wizard'

    partner_payment_ids = fields.Many2many(string="Payments to the partners", comodel_name='ems.erasmus.partner.payment',
                                           relation='ems_erasmus_undo_transfer_wizard_partner_payment_rel')
