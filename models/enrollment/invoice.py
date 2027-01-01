# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models
from odoo.osv import expression
from odoo.tools import format_amount, format_date

from ..shared.payment_access import INVOICE_READER_GROUPS, PRICE_READER_GROUPS
from ..shared.server_flag import SERVER_FLAG


class AccountMove(models.Model):
    """Portal-visible payment notifications for an enrollment invoice (issue #491)."""
    _inherit = 'account.move'

    def _ems_enrollment_order(self):
        """The EMS enrollment this invoice bills, if any."""
        self.ensure_one()
        orders = self.invoice_line_ids.sale_line_ids.order_id
        return orders.filtered(lambda order: order.ems_course_id)[:1]

    def _ems_installment_lines(self):
        """The invoice's installments, oldest due date first."""
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: line.display_type == 'payment_term'
        ).sorted(lambda line: (line.date_maturity or self.invoice_date_due, line.id))

    def _ems_notify_enrollment_payment(self, settled_lines):
        """Post one message per just-settled installment on the enrollment's own chatter.

        Posting on the `sale.order` rather than widening any portal domain to `account.move`
        is what makes a payment visible on both portal pages that list communications, without
        exposing anything else of the invoice. The message carries `ems.mt_enrollment_payment`,
        a subtype nobody is subscribed to (`default=False`), so it is stored and readable in the
        portal without emailing the enrollment's followers.
        """
        for move in self:
            order = move._ems_enrollment_order()
            if not order:
                continue
            lines = move._ems_installment_lines()
            # The family reads this, not the person who registered the payment.
            move_lang = move.with_context(lang=order.partner_id.lang or self.env.lang)
            for number, line in enumerate(lines, start=1):
                if line not in settled_lines:
                    continue
                amount = format_amount(move_lang.env, abs(line.amount_currency), move.currency_id)
                if len(lines) > 1:
                    body = move_lang.env._(
                        "Payment received for installment %(number)s of %(count)s of enrollment "
                        "%(enrollment)s: %(amount)s (due %(due_date)s).",
                        number=number, count=len(lines), enrollment=order.name, amount=amount,
                        due_date=format_date(move_lang.env, line.date_maturity),
                    )
                else:
                    body = move_lang.env._(
                        "Payment received for enrollment %(enrollment)s: %(amount)s.",
                        enrollment=order.name, amount=amount,
                    )
                order.sudo().message_post(
                    body=body,
                    message_type='comment',
                    subtype_xmlid='ems.mt_enrollment_payment',
                )


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _ems_installment_paid(self):
        """Whether this installment (a payment_term line) is collected: reconciled, or nothing
        left to pay. Shared by the portal's payment block and the AMPA membership (#820)."""
        self.ensure_one()
        return self.reconciled or self.move_id.currency_id.is_zero(self.amount_residual)

    def _reconcile_pre_hook(self):
        # Snapshot of the installments still open before this reconciliation: comparing against
        # it afterwards is what keeps _ems_notify_enrollment_payment() from ever announcing a
        # payment registered before this feature existed - no stored flag, no backfill.
        data = super()._reconcile_pre_hook()
        invoices = data['not_paid_invoices'] | data['in_payment_invoices']
        data['ems_open_installments'] = invoices.line_ids.filtered(
            lambda line: line.display_type == 'payment_term' and not line.reconciled)
        return data

    def _reconcile_post_hook(self, data):
        super()._reconcile_post_hook(data)
        settled = data.get(
            'ems_open_installments', self.env['account.move.line']
        ).filtered(lambda line: line.reconciled)
        settled.move_id._ems_notify_enrollment_payment(settled)


class EnrollmentLines(fields.One2many):
    """The lines of an order. Those of its fees (enrollment fee, AMPA...) are only for whoever reads the
    prices: a missing AMPA line already tells that it is not paid. They are left out when the value is
    handed to the user and not by the record rule alone: the cache is shared with the server's own
    computations, which would add up the total without them."""

    def read(self, records):
        super().read(records.sudo())

    def convert_to_record(self, value, record):
        return super().convert_to_record(value, record)._ems_without_hidden_fees()

    def convert_to_record_multi(self, values, records):
        return super().convert_to_record_multi(values, records)._ems_without_hidden_fees()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    order_line = EnrollmentLines()
    # For the form: whoever does not see the fees is not offered to add one either.
    ems_sees_prices = fields.Boolean(string="Sees the prices", compute='_compute_ems_sees_prices')
    # How the family pays.
    payment_term_id = fields.Many2one(groups=PRICE_READER_GROUPS)
    transaction_ids = fields.Many2many(groups=PRICE_READER_GROUPS)
    authorized_transaction_ids = fields.Many2many(groups=PRICE_READER_GROUPS, compute_sudo=True)

    # What the enrollment costs and what was billed are for the same readers. The prices are stored or
    # computed as superuser, so a tutor preparing an enrollment gets it priced without reading them.
    amount_untaxed = fields.Monetary(groups=PRICE_READER_GROUPS)
    amount_tax = fields.Monetary(groups=PRICE_READER_GROUPS)
    # The portal page of an order, which this opens, has its prices.
    access_token = fields.Char(groups=PRICE_READER_GROUPS)
    amount_total = fields.Monetary(groups=PRICE_READER_GROUPS)
    amount_undiscounted = fields.Float(groups=PRICE_READER_GROUPS)
    amount_paid = fields.Float(groups=PRICE_READER_GROUPS)
    tax_totals = fields.Binary(groups=PRICE_READER_GROUPS)
    partner_credit_warning = fields.Text(groups=PRICE_READER_GROUPS)
    invoice_status = fields.Selection(groups=PRICE_READER_GROUPS)
    # Cancelling a draft looks for its invoices, whoever does it.
    invoice_count = fields.Integer(groups=PRICE_READER_GROUPS, compute_sudo=True)
    invoice_ids = fields.Many2many(groups=PRICE_READER_GROUPS, compute_sudo=True)
    amount_to_invoice = fields.Monetary(groups=PRICE_READER_GROUPS)
    amount_invoiced = fields.Monetary(groups=PRICE_READER_GROUPS)

    @api.model
    def _search(self, domain, *args, **kwargs):
        self._ems_check_domain_access(domain)
        return super()._search(domain, *args, **kwargs)

    @api.depends('partner_id')
    @api.depends_context('uid')
    def _compute_ems_sees_prices(self):
        self.ems_sees_prices = self._ems_sees_prices()

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        if not self._ems_sees_prices():
            # Only what a form sends: a proposal gets every line of its template afterwards.
            orders.browse([order.id for order, vals in zip(orders, vals_list) if 'order_line' in vals])._ems_sync_template_fees()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if not vals.keys().isdisjoint(('sale_order_template_id', 'ems_study_id')) and not self._ems_sees_prices():
            self._ems_sync_template_fees()
        return res

    def _ems_sync_template_fees(self):
        """The fees of the template, in a draft saved by somebody who does not see them: their form
        neither shows them nor sends them."""
        for order in self.sudo().filtered(lambda order: order.ems_study_id and order.state == 'draft'):
            fees = order.order_line.filtered('product_id.is_generic')
            lines = order.sale_order_template_id.with_context(
                lang=order.partner_id.lang).sale_order_template_line_ids.filtered('product_id.is_generic')
            order.order_line = [
                Command.unlink(fee.id) for fee in fees if fee.product_id not in lines.product_id
            ] + [
                Command.create(line._prepare_order_line_values()) for line in lines if line.product_id not in fees.product_id]

    def copy_data(self, default=None):
        """Duplicating an enrollment without reading how it is paid: the family chooses again."""
        if self._ems_sees_prices():
            return super().copy_data(default=default)
        self.check_access('read')
        default = dict(default or {})
        lines = [default.pop('order_line')] * len(self) if 'order_line' in default else [
            [Command.create(line) for line in order.order_line.copy_data()] for order in self]
        vals_list = super(SaleOrder, self.sudo()).copy_data(default={**default, 'order_line': []})
        return [
            {**{name: value for name, value in vals.items() if self._fields[name].is_accessible(self.env)},
             'order_line': order_lines}
            for vals, order_lines in zip(vals_list, lines)]

    def copy(self, default=None):
        copies = super().copy(default)
        if not self._ems_sees_prices():
            for order, copied in zip(self.sudo(), copies.sudo()):
                fees = order.order_line.filtered('product_id.is_generic')
                fees.filtered(lambda fee: fee.product_id not in copied.order_line.product_id).copy({'order_id': copied.id})
        return copies

    def action_view_invoice(self, invoices=False):
        self.check_field_access_rights('read', ['invoice_ids'])
        return super().action_view_invoice(invoices=invoices)

    def _sign_token(self, pid):
        # Whoever writes to the family from the enrollment gets its link signed without reading the token.
        return super(SaleOrder, self.sudo())._sign_token(pid)

    @api.model
    def _ems_sees_prices(self):
        return self._fields['amount_total'].is_accessible(self.env)

    def _get_product_catalog_domain(self):
        domain = super()._get_product_catalog_domain()
        return domain if self._ems_sees_prices() else expression.AND([domain, [('is_generic', '=', False)]])

    def _get_action_add_from_catalog_extra_context(self):
        # Without a currency the catalog shows no price (static/src/js/backend/product_catalog_price.js).
        context = super()._get_action_add_from_catalog_extra_context()
        if not self._ems_sees_prices():
            context['product_catalog_currency_id'] = False
        return context

    def _notify_by_email_render_layout(self, message, recipients_group, msg_vals=False, render_values=None):
        """The header of Odoo's emails about an order carries its total. One email goes to all the staff following an
        enrollment, readers or not, so theirs leaves the amounts out; the family's keeps them."""
        if self.ems_study_id and render_values and recipients_group.get('notification_group_name') == 'user':
            amounts = [name for name, field in self._fields.items() if field.groups == PRICE_READER_GROUPS]
            labels = {info['string'] for info in self.sudo().fields_get(amounts, ['string']).values()}
            render_values = {
                **render_values,
                'subtitles': render_values.get('subtitles', [])[:1],
                'tracking_values': [value for value in render_values.get('tracking_values', []) if value[0] not in labels],
            }
        return super()._notify_by_email_render_layout(
            message, recipients_group, msg_vals=msg_vals, render_values=render_values)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    price_unit = fields.Float(groups=PRICE_READER_GROUPS)
    technical_price_unit = fields.Float(groups=PRICE_READER_GROUPS)
    discount = fields.Float(groups=PRICE_READER_GROUPS)
    price_subtotal = fields.Monetary(groups=PRICE_READER_GROUPS)
    price_tax = fields.Float(groups=PRICE_READER_GROUPS)
    price_total = fields.Monetary(groups=PRICE_READER_GROUPS)
    price_reduce_taxexcl = fields.Monetary(groups=PRICE_READER_GROUPS)
    price_reduce_taxinc = fields.Monetary(groups=PRICE_READER_GROUPS)
    pricelist_item_id = fields.Many2one(groups=PRICE_READER_GROUPS)
    tax_id = fields.Many2many(groups=PRICE_READER_GROUPS)
    qty_invoiced = fields.Float(groups=PRICE_READER_GROUPS)
    qty_invoiced_posted = fields.Float(groups=PRICE_READER_GROUPS)
    qty_to_invoice = fields.Float(groups=PRICE_READER_GROUPS)
    invoice_status = fields.Selection(groups=PRICE_READER_GROUPS)
    invoice_lines = fields.Many2many(groups=PRICE_READER_GROUPS)
    untaxed_amount_invoiced = fields.Monetary(groups=PRICE_READER_GROUPS)
    amount_invoiced = fields.Monetary(groups=PRICE_READER_GROUPS)
    untaxed_amount_to_invoice = fields.Monetary(groups=PRICE_READER_GROUPS)
    amount_to_invoice = fields.Monetary(groups=PRICE_READER_GROUPS)
    # Whether the item can still be changed depends on it having been invoiced.
    product_updatable = fields.Boolean(compute_sudo=True)

    @api.model
    def _search(self, domain, *args, **kwargs):
        self._ems_check_domain_access(domain)
        return super()._search(domain, *args, **kwargs)

    @api.model_create_multi
    def create(self, vals_list):
        # Odoo checks the fields of a write, not those of a create.
        self.check_field_access_rights('create', list({name for vals in vals_list for name in vals}) or ['id'])
        return super().create(vals_list)

    def _ems_without_hidden_fees(self):
        """These lines without the fees the user may not know about: the same that
        rule_sale_order_line_fees keeps from them."""
        if not self or self.env.su or self.env['sale.order']._ems_sees_prices():
            return self
        return self.filtered(lambda line: not line.sudo().product_id.is_generic).with_prefetch(self._prefetch_ids)

    # A search by an order's lines (order_line '=', '!=' or 'in') makes Odoo query this table past its
    # record rules, whatever the model it starts from. These two are what it calls.
    def _where_calc(self, domain, active_test=True):
        query = super()._where_calc(domain, active_test)
        if not self.env.su and not self.env['sale.order']._ems_sees_prices():
            self._apply_ir_rules(query, 'read')
        return query

    def _as_query(self, ordered=True):
        return super(SaleOrderLine, self._ems_without_hidden_fees())._as_query(ordered)

    def onchange(self, values, field_names, fields_spec):
        # An unsaved line for a fee would tell the student's benefit in its name.
        lines = self.with_context(ems_hide_benefit=not self.env['sale.order']._ems_sees_prices())
        return super(SaleOrderLine, lines).onchange(values, field_names, fields_spec)

    def copy_data(self, default=None):
        """Duplicating an enrollment without reading its prices: the copy is priced as a new one."""
        if self.order_id._ems_sees_prices():
            return super().copy_data(default=default)
        self.check_access('read')
        return [
            {name: value for name, value in vals.items() if self._fields[name].is_accessible(self.env)}
            for vals in super(SaleOrderLine, self.sudo()).copy_data(default=default)]

    def _get_discounted_price(self):
        """The price the product catalog shows for a line."""
        return super()._get_discounted_price() if self.order_id._ems_sees_prices() else 0.0

    def _update_line_quantity(self, values):
        # Odoo's message names the invoiced quantity.
        return super(SaleOrderLine, self.with_context(ems_invoice_note=SERVER_FLAG))._update_line_quantity(values)


class SaleOrderOption(models.Model):
    _inherit = 'sale.order.option'

    price_unit = fields.Float(groups=PRICE_READER_GROUPS)
    discount = fields.Float(groups=PRICE_READER_GROUPS)
