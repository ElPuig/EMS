# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date, formatLang
from odoo.tools.sql import create_unique_index

from .payee import split_amount
from .workflow import check_workflow_create

# What the centre may pay directly out of a participant's grant (issue #697).
CONCEPTS = [('travel', "Travel"), ('accommodation', "Accommodation"), ('course', "Course fees"), ('other', "Other")]
PAYMENT_KINDS = [('prefinancing', "Prefinancing"), ('final', "Final payment"), ('single', "Single payment")]
# The transfer wizards' field for each kind of record they pay (issue #762 added the expenses, #1048 the partners).
TRANSFER_FIELDS = {'ems.erasmus.payment': 'payment_ids', 'ems.erasmus.invoice': 'invoice_ids',
                   'ems.erasmus.expense': 'expense_ids', 'ems.erasmus.partner.payment': 'partner_payment_ids'}
PAYERS = 'ems.group_erasmus,ems.group_secretary,ems.group_academic_admin'
# Only the transfer wizard, action_mark_unpaid() and an invoice's action_review() write them.
PAYMENT_STATE_FIELDS = {'state', 'paid_date', 'paid_by_id', 'receipt_ids', 'transfer_reference', 'reviewed_by_id',
                        'review_date'}
# Issue #1017: what the review of an invoice approved; changing any of it asks for a new review.
REVIEWED_FIELDS = {'amount', 'mobility_ids', 'group_mobility_id', 'project_id', 'supplier_id'}


def _check_transfer_fields(records, vals):
    """A payment or an invoice is paid, with its receipt, only through the transfer wizard."""
    if not records.env.su and PAYMENT_STATE_FIELDS & set(vals):
        raise AccessError(_("A payment is marked as paid by registering its transfer."))


def _wizard_action(records, model, name):
    _check_payer(records.env)
    return {
        'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'view_mode': 'form', 'target': 'new',
        'context': {f'default_{TRANSFER_FIELDS[records._name]}': records.ids},
    }


def _transfer_wizard_action(records):
    """With only what is still to pay, so the list, the total and what is registered are the same."""
    to_pay = records.filtered(lambda record: record.state == 'to_pay')
    if records and not to_pay:
        raise UserError(_("Everything selected is already paid."))
    return _wizard_action(to_pay, 'ems.erasmus.transfer.wizard', _("Register transfer"))


def _undo_wizard_action(records):
    return _wizard_action(records, 'ems.erasmus.undo.transfer.wizard', _("Undo the transfer"))


def _secretary_users(env):
    """Who pays: whoever holds the Secretary role (ems.role_secretary); without anyone, the
    administrators."""
    users = env['ems.base'].role_task_users('ems.role_secretary')
    return users.filtered(lambda user: not user.share) or env['res.users'].sudo().search(
        [('groups_id', '=', env.ref('ems.group_academic_admin').id), ('share', '=', False)])


def _ask_users(records, users, summary):
    """A to-do for each of `users` on every record, with the text `summary(record)` gives."""
    activity_type = records.env.ref('mail.mail_activity_data_todo')
    for record in records.sudo().with_context(mail_activity_quick_update=True):
        for user in users:
            record.activity_schedule(activity_type_id=activity_type.id, user_id=user.id, summary=summary(record))


def _ask_transfer(records):
    """A task for the Secretary per payment or invoice to pay: it shows in their daily summary of
    pending tasks until the transfer is registered. A group mobility's pocket money is one task
    for the whole group (issue #764)."""
    if records._name == 'ems.erasmus.payment':
        records.group_mobility_id._ems_sync_transfer_task()
        records = records.filtered(lambda payment: not payment.group_participant_id)
    _ask_users(records, _secretary_users(records.env), lambda record: record._ems_transfer_summary())


def _check_payer(env):
    """The Secretary pays; the administrator is above every role."""
    if not (env.user.has_group('ems.group_secretary') or env.user.has_group('ems.group_academic_admin')):
        raise AccessError(_("Only the Secretary registers the transfers of the Erasmus+ grants and invoices."))


class EmsErasmusProvision(models.Model):
    """Issue #697 - part of a participant's grant the centre pays directly (flights,
    accommodation, course fees...): deducted from what the participant receives. Usually one
    share of an invoice, split among the participants it covers."""
    _name = 'ems.erasmus.provision'
    _description = 'Erasmus+ provision of services'
    _order = 'mobility_id, id'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', required=True,
                                  ondelete='cascade', index=True)
    partner_id = fields.Many2one(string="Participant", related='mobility_id.partner_id', store=True)
    project_id = fields.Many2one(string="Project", related='mobility_id.project_id',
                                 help="The project this share is charged to: one invoice can cover several.")
    invoice_id = fields.Many2one(string="Invoice", comodel_name='ems.erasmus.invoice', ondelete='cascade', index=True)
    concept = fields.Selection(string="Concept", selection=CONCEPTS, required=True, default='travel')
    description = fields.Char(string="Description")
    currency_id = fields.Many2one(string="Currency", related='mobility_id.currency_id')
    amount = fields.Monetary(string="Amount", required=True)


class EmsErasmusInvoice(models.Model):
    """Issue #697 - a supplier's invoice the centre paid for some participants (e.g. the group's
    flights and accommodation). Its amount is split equally among them as provisions of services,
    each share editable afterwards. Issue #1017: the Erasmus team reviews it, which asks the
    Secretary to pay it; reviewing is never paying."""
    _name = 'ems.erasmus.invoice'
    _description = 'Erasmus+ service paid by the centre'
    _inherit = ['ems.base', 'ems.erasmus.files.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string="Invoice number", required=True)
    supplier_id = fields.Many2one(string="Supplier", comodel_name='res.partner')
    date = fields.Date(string="Date", default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    concept = fields.Selection(string="Concept", selection=CONCEPTS, required=True, default='travel')
    description = fields.Char(string="Description")
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project')
    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency',
                                  default=lambda self: self.env.company.currency_id)
    amount = fields.Monetary(string="Amount", required=True)
    document = fields.Binary(string="Invoice file", attachment=True)
    document_filename = fields.Char(string="Invoice file name")
    mobility_ids = fields.Many2many(string="Participants", comodel_name='ems.erasmus.mobility',
                                    relation='ems_erasmus_invoice_mobility_rel',
                                    help="Who the invoice covers: its amount is split equally among them.")
    provision_ids = fields.One2many(string="Shares", comodel_name='ems.erasmus.provision', inverse_name='invoice_id')
    state = fields.Selection(string="State", required=True, default='to_review', readonly=True, tracking=True,
                             selection=[('to_review', "To review"), ('to_pay', "Payment requested"),
                                        ('paid', "Paid")])
    reviewed_by_id = fields.Many2one(string="Reviewed by", comodel_name='res.users', readonly=True)
    review_date = fields.Date(string="Payment requested on", readonly=True)
    can_review = fields.Boolean(string="Can review", compute='_compute_can_review')
    paid_date = fields.Date(string="Paid on", readonly=True)
    paid_by_id = fields.Many2one(string="Marked paid by", comodel_name='res.users', readonly=True)
    transfer_reference = fields.Char(string="Transfer reference", readonly=True)
    receipt_ids = fields.Many2many(string="Transfer receipts", comodel_name='ir.attachment',
                                   relation='ems_erasmus_invoice_receipt_rel', readonly=True,
                                   help="Added by the Secretary when registering the transfer.")
    unassigned_amount = fields.Monetary(string="Not assigned", compute='_compute_unassigned_amount',
                                        help="The invoice's amount minus its shares: zero once fully assigned.")
    project_label = fields.Char(string="Project shown", compute='_compute_project_label',
                                help="The invoice's project, or its participants' one; Various when they are of "
                                     "different projects.")

    @api.depends('project_id', 'mobility_ids.project_id')
    def _compute_project_label(self):
        """Issue #810: a participants' invoice usually has no project of its own; the list shows theirs."""
        for invoice in self:
            projects = invoice.project_id | invoice.mobility_ids.project_id
            invoice.project_label = _("Various") if len(projects) > 1 else projects.display_name

    @api.depends_context('uid')
    @api.depends('state')
    def _compute_can_review(self):
        reviewer = self.env['ems.erasmus.application']._ems_can_manage()
        for invoice in self:
            invoice.can_review = reviewer and invoice.state == 'to_review'

    @api.depends('amount', 'provision_ids.amount')
    def _compute_unassigned_amount(self):
        for invoice in self:
            invoice.unassigned_amount = invoice.amount - sum(invoice.provision_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        invoices = super().create(vals_list)
        invoices._ems_split()
        invoices._ems_ask_review()
        return invoices

    def write(self, vals):
        _check_transfer_fields(self, vals)
        if not self.env.su and self.filtered(lambda invoice: invoice.state == 'paid'):
            raise UserError(_("A paid invoice cannot change."))
        requested = self.filtered(lambda invoice: invoice.state == 'to_pay') if REVIEWED_FIELDS & set(vals) \
            else self.browse()
        result = super().write(vals)
        if {'amount', 'mobility_ids'} & set(vals):
            self._ems_split()
        elif {'concept', 'description'} & set(vals):
            # As superuser, as _ems_split: the Secretary edits invoices, never the shares (issue #1047).
            for invoice in self.sudo():
                invoice.provision_ids.write({'concept': invoice.concept, 'description': invoice._ems_share_description()})
        requested._ems_back_to_review()
        return result

    def unlink(self):
        if self.filtered(lambda invoice: invoice.state == 'paid'):
            raise UserError(_("A paid invoice cannot be deleted."))
        return super().unlink()

    # --- the review (issue #1017) ---------------------------------------------------------------

    def _ems_ask_review(self):
        """A task for the Erasmus team per invoice to review, whoever entered it."""
        _ask_users(self, self.env['ems.erasmus.call']._ems_erasmus_team(), lambda invoice: invoice.env._(
            "Erasmus+: review the invoice %(number)s (%(amount)s)", number=invoice.name,
            amount=formatLang(invoice.env, invoice.amount, currency_obj=invoice.currency_id)))

    def action_review(self):
        """The Erasmus team has checked the invoice: the Secretary is asked to pay it. Nothing is paid
        here, and what was already paid does not change."""
        if not self.env['ems.erasmus.application']._ems_can_manage():
            raise AccessError(_("Only the Erasmus team reviews the invoices."))
        for invoice in self:
            if invoice.state != 'to_review':
                raise UserError(_("The invoice %s is already reviewed.", invoice.name))
            if invoice.currency_id.compare_amounts(invoice.amount, 0) <= 0:
                raise UserError(_("Write the amount of the invoice %s first.", invoice.name))
            if invoice.mobility_ids and not invoice.currency_id.is_zero(invoice.unassigned_amount):
                raise UserError(_("The shares of the invoice %(number)s do not add up to its amount: %(left)s is not "
                                  "assigned.", number=invoice.name,
                                  left=formatLang(self.env, invoice.unassigned_amount, currency_obj=invoice.currency_id)))
        invoices = self.sudo()
        invoices.activity_ids.action_feedback()
        invoices.write({'state': 'to_pay', 'reviewed_by_id': self.env.uid,
                        'review_date': self.env['ems.datetime_utils'].get_local_today()})
        _ask_transfer(self)

    @api.model
    def _ems_open_to_review(self, domain):
        """The invoices to review of a path's step: the only one, or their list."""
        invoices = self.search(domain + [('state', '=', 'to_review')])
        action = {'type': 'ir.actions.act_window', 'name': _("Invoices to review"), 'res_model': self._name}
        if len(invoices) == 1:
            return {**action, 'view_mode': 'form', 'res_id': invoices.id}
        return {**action, 'view_mode': 'list,form', 'domain': [('id', 'in', invoices.ids)]}

    def _ems_back_to_review(self):
        """A reviewed invoice changed before being paid: the request to pay it is withdrawn."""
        if not self:
            return
        invoices = self.sudo()
        invoices.activity_ids.unlink()
        invoices.write({'state': 'to_review', 'reviewed_by_id': False, 'review_date': False})
        for invoice in invoices:
            invoice.chatter(_("Changed after its review: the payment request is withdrawn until it is reviewed again."))
        self._ems_ask_review()

    def action_register_transfer(self):
        if self.filtered(lambda invoice: invoice.state == 'to_review'):
            raise UserError(_("The Erasmus team has to review the invoice before it is paid."))
        return _transfer_wizard_action(self)

    def action_mark_unpaid(self):
        """Undo a transfer registered by mistake, saying why."""
        return _undo_wizard_action(self)

    def _ems_split(self):
        """One equal share per participant, the cents left over on the first one (the mobility created
        first, so the same invoice always gives the same shares): a change of the amount or the
        participants splits it again from scratch."""
        # As superuser: the shares follow the invoice, whoever enters it (the Secretary too, issue #791).
        for invoice in self.sudo():
            invoice.provision_ids.unlink()
            mobilities = invoice.mobility_ids.sorted('id')
            self.env['ems.erasmus.provision'].sudo().create([{
                'invoice_id': invoice.id, 'mobility_id': mobility.id, 'concept': invoice.concept,
                'description': invoice._ems_share_description(), 'amount': share,
            } for mobility, share in zip(mobilities, split_amount(invoice.amount, len(mobilities), invoice.currency_id))])

    def _ems_transfer_summary(self):
        self.ensure_one()
        return _("Erasmus+: pay the invoice %(number)s (%(amount)s)", number=self.name,
                 amount=formatLang(self.env, self.amount, currency_obj=self.currency_id))

    def _ems_share_description(self):
        self.ensure_one()
        return self.description or _("Invoice %s", self.name)


class EmsErasmusPayment(models.Model):
    """Issue #697 - an amount of a participant's grant the Secretary transfers to their bank
    account: a prefinancing before leaving and the rest on return, or a single payment when the
    prefinancing is 100 %. Requested by the Erasmus team from the mobility, or from the group
    mobility for its participants' pocket money (issue #764); the Secretary marks it paid."""
    _name = 'ems.erasmus.payment'
    _description = 'Erasmus+ grant payment'
    _inherit = ['ems.base', 'ems.erasmus.files.mixin']
    _order = 'state desc, request_date, id'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', ondelete='restrict',
                                  index=True)
    group_participant_id = fields.Many2one(string="Group participant", comodel_name='ems.erasmus.group.participant',
                                           ondelete='restrict', index=True)
    group_mobility_id = fields.Many2one(string="Group mobility", related='group_participant_id.group_mobility_id',
                                        store=True, index=True)
    partner_id = fields.Many2one(string="Participant", comodel_name='res.partner', compute='_compute_payee',
                                 store=True, index=True)
    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', compute='_compute_payee', store=True)
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', compute='_compute_payee',
                                 store=True)
    kind = fields.Selection(string="Payment", selection=PAYMENT_KINDS, required=True)
    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency', compute='_compute_currency_id')
    amount = fields.Monetary(string="Amount", required=True)
    request_date = fields.Date(string="Requested on", readonly=True,
                               default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    state = fields.Selection(string="State", required=True, default='to_pay', readonly=True, tracking=True,
                             selection=[('to_pay', "To pay"), ('paid', "Paid")])
    paid_date = fields.Date(string="Paid on", readonly=True)
    paid_by_id = fields.Many2one(string="Marked paid by", comodel_name='res.users', readonly=True)
    transfer_reference = fields.Char(string="Transfer reference", readonly=True)
    receipt_ids = fields.Many2many(string="Transfer receipts", comodel_name='ir.attachment',
                                   relation='ems_erasmus_payment_receipt_rel', readonly=True,
                                   help="Added by the Secretary when registering the transfer; one receipt can cover "
                                        "several payments.")
    # Who transfers, and the team that requests it: the Director reads the payments' figures, never
    # the participants' bank accounts (issue #762).
    bank_account = fields.Char(string="IBAN", compute='_compute_bank_account', groups=PAYERS)
    bank_holder = fields.Char(string="Account holder", compute='_compute_bank_account', groups=PAYERS)

    _sql_constraints = [
        ('one_payee', 'CHECK((mobility_id IS NULL) != (group_participant_id IS NULL))',
         "A grant payment is for one mobility or one participant of a group mobility."),
    ]

    @api.depends('mobility_id.partner_id', 'mobility_id.call_id', 'mobility_id.project_id',
                 'group_participant_id.partner_id', 'group_participant_id.group_mobility_id.project_id')
    def _compute_payee(self):
        for payment in self:
            payee = payment.mobility_id or payment.group_participant_id
            payment.partner_id = payee.partner_id
            payment.call_id = payment.mobility_id.call_id
            payment.project_id = payment.mobility_id.project_id or payment.group_mobility_id.project_id

    def _compute_currency_id(self):
        self.currency_id = self.env.company.currency_id

    def _compute_display_name(self):
        kinds = dict(self._fields['kind']._description_selection(self.env))
        for payment in self:
            payment.display_name = f"{payment.partner_id.name} - {kinds.get(payment.kind, '')}"

    def init(self):
        """The first payment (prefinancing or single) and the final one, once per payee: the check in
        the request actions cannot see a request made at the same moment in another transaction."""
        create_unique_index(self.env.cr, 'ems_erasmus_payment_once_per_mobility', self._table,
                            ['mobility_id', "(kind = 'final')"])
        create_unique_index(self.env.cr, 'ems_erasmus_payment_once_per_group_participant', self._table,
                            ['group_participant_id', "(kind = 'final')"])

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        payments = super().create(vals_list)
        _ask_transfer(payments)
        return payments

    def _ems_transfer_summary(self):
        self.ensure_one()
        return _("Erasmus+: transfer %(amount)s to %(participant)s", participant=self.partner_id.name,
                 amount=formatLang(self.env, self.amount, currency_obj=self.currency_id))

    def _compute_bank_account(self):
        """The payee's account (`_ems_payee_bank()`)."""
        for payment in self:
            payee = (payment.mobility_id or payment.group_participant_id).sudo()
            payment.bank_account, payment.bank_holder = payee._ems_payee_bank() if payee else (False, False)

    def write(self, vals):
        _check_transfer_fields(self, vals)
        if not self.env.su and self.filtered(lambda payment: payment.state == 'paid'):
            raise UserError(_("A paid payment cannot change."))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda payment: payment.state == 'paid'):
            raise UserError(_("A paid payment cannot be deleted."))
        return super().unlink()

    def action_register_transfer(self):
        return _transfer_wizard_action(self)

    def action_mark_unpaid(self):
        """Undo a transfer registered by mistake, saying why: back to pay, its receipts kept apart from it."""
        return _undo_wizard_action(self)

    def action_register_group_transfer(self):
        """Issue #764: one transfer for every pocket money payment of this payment's group still to pay."""
        self.ensure_one()
        return _transfer_wizard_action(self.search([('group_mobility_id', '=', self.group_mobility_id.id),
                                                    ('state', '=', 'to_pay')]))


def _mark_paid(records, paid_date, receipts=None, reason='', reference=''):
    """Paid on `paid_date` with the bank's `reference` and `receipts` added, or (paid_date False) back
    to pay without them: who undid it and why, when it had been paid, its reference and by whom, and
    its receipts stay in each one's history (audit R-24, D-18)."""
    vals = {'state': 'paid', 'paid_by_id': records.env.uid, 'paid_date': paid_date, 'transfer_reference': reference} \
        if paid_date else {'state': 'to_pay', 'paid_by_id': False, 'paid_date': False, 'transfer_reference': False,
                           'receipt_ids': [(5, 0, 0)]}
    if paid_date and receipts:
        vals['receipt_ids'] = [(4, receipt.id) for receipt in receipts]
    undone = {record: (record.paid_date, record.paid_by_id, record.receipt_ids, record.transfer_reference)
              for record in records.sudo()} if not paid_date else {}
    records.sudo().write(vals)
    for record, (was_paid_on, was_paid_by, was_receipts, was_reference) in undone.items():
        record.message_post(
            body=records.env._("Transfer undone by %(user)s: %(reason)s. It had been marked paid on %(date)s by %(payer)s "
                   "(reference %(reference)s); its receipts are attached here.", user=records.env.user.name,
                   reason=reason, date=format_date(records.env, was_paid_on), payer=was_paid_by.name,
                   reference=was_reference or '-'),
            attachment_ids=was_receipts.ids,
            message_type='notification', subtype_xmlid='mail.mt_note')
    if paid_date:
        own = records.filtered(lambda record: not (record._name == 'ems.erasmus.payment' and record.group_participant_id))
        own.sudo().activity_ids.action_feedback()
        if records._name == 'ems.erasmus.payment':
            records.group_mobility_id._ems_sync_transfer_task()
    else:
        _ask_transfer(records)


class EmsErasmusTransferWizard(models.TransientModel):
    """Issue #697 - the Secretary registers a bank transfer: the grant payments or the invoices it
    pays (one transfer can cover several, e.g. a batch of grants or a travel agency's invoice), its
    date and its receipt, which is kept on each of them for the project's dossier."""
    _name = 'ems.erasmus.transfer.wizard'
    _description = 'Erasmus+ transfer'

    payment_ids = fields.Many2many(string="Grant payments", comodel_name='ems.erasmus.payment',
                                   relation='ems_erasmus_transfer_wizard_payment_rel')
    invoice_ids = fields.Many2many(string="Invoices", comodel_name='ems.erasmus.invoice',
                                   relation='ems_erasmus_transfer_wizard_invoice_rel')
    date = fields.Date(string="Transfer date", required=True,
                       default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency',
                                  default=lambda self: self.env.company.currency_id)
    total = fields.Monetary(string="Total", compute='_compute_total')
    reference = fields.Char(string="Transfer reference", required=True,
                            help="The bank's reference of the transfer: it says which transfer paid each one.")
    receipt = fields.Binary(string="Receipt", help="The bank's receipt of the transfer (PDF).")
    receipt_filename = fields.Char(string="Receipt file name")

    @api.depends(lambda self: [f'{name}.amount' for name in self._ems_record_fields()])
    def _compute_total(self):
        for wizard in self:
            wizard.total = sum(sum(records.mapped('amount')) for records in wizard._ems_records())

    def _ems_record_fields(self):
        """The wizard's fields holding what it pays, extended by the models that add one."""
        return [name for name in TRANSFER_FIELDS.values() if name in self._fields]

    def _ems_records(self):
        self.ensure_one()
        return [self[name] for name in self._ems_record_fields()]

    def action_confirm(self):
        self.ensure_one()
        _check_payer(self.env)
        reference = (self.reference or '').strip()
        if not reference:
            raise UserError(_("Write the reference of the transfer first."))
        records = [records.filtered(lambda record: record.state == 'to_pay') for records in self._ems_records()]
        if not any(records):
            raise UserError(_("Everything selected is already paid."))
        first = next(paid for paid in records if paid)
        receipt = self.receipt and self.env['ir.attachment'].sudo().create({
            'name': self.receipt_filename or _("Transfer receipt %s.pdf", self.date), 'datas': self.receipt,
            'res_model': first._name, 'res_id': first[:1].id})
        for paid in records:
            _mark_paid(paid, self.date, receipt, reference=reference)
        return {'type': 'ir.actions.act_window_close'}


class EmsErasmusUndoTransferWizard(models.TransientModel):
    """Audit D-18 - the Secretary undoes a transfer registered by mistake and says why; the reason
    stays in the history of each payment or invoice, with who undid it and its receipts."""
    _name = 'ems.erasmus.undo.transfer.wizard'
    _description = 'Erasmus+ undo a transfer'

    payment_ids = fields.Many2many(string="Grant payments", comodel_name='ems.erasmus.payment',
                                   relation='ems_erasmus_undo_transfer_wizard_payment_rel')
    invoice_ids = fields.Many2many(string="Invoices", comodel_name='ems.erasmus.invoice',
                                   relation='ems_erasmus_undo_transfer_wizard_invoice_rel')
    reason = fields.Text(string="Reason", required=True, help="Why the transfer is undone: it stays in the history.")

    _ems_record_fields = EmsErasmusTransferWizard._ems_record_fields
    _ems_records = EmsErasmusTransferWizard._ems_records

    def action_confirm(self):
        self.ensure_one()
        _check_payer(self.env)
        if not (self.reason or '').strip():
            raise UserError(_("Write the reason for undoing the transfer first."))
        for records in self._ems_records():
            _mark_paid(records.filtered(lambda record: record.state == 'paid'), False, reason=self.reason.strip())
        return {'type': 'ir.actions.act_window_close'}
