# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

BENEFIT_DISCOUNTS = {'bonification': 50.0, 'exemption': 100.0}


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    ems_is_tutoria = fields.Boolean(
        related='product_template_id.ems_is_tutoria',
        string='Is Tutoria',
        readonly=True,
        store=False,
    )

    @api.onchange('product_id')
    def _onchange_product_id_check_duplicate(self):
        """Immediate warning if the subject is already in the list."""
        if self.product_id and self.order_id:
            # Check lines currently loaded in the interface
            duplicates = self.order_id.order_line.filtered(lambda l: l.product_id == self.product_id)
            if len(duplicates) > 1:
                name = self.product_id.display_name
                self.product_id = False  # Clear the field
                return {
                    'warning': {
                        'title': _("Duplicate Item"),
                        'message': _(
                            "The item '%(name)s' is already in the list. "
                            "Please select a different one.", name=name,
                        ),
                    }
                }
    def _ems_benefit_frozen_lines(self):
        """Lines of orders no longer editable by the student (confirmed,
        locked or cancelled): their prices and discounts must stay exactly as
        invoiced, so a benefit approved after confirmation never silently
        alters them. The explicit secretary action
        (sale.order.action_ems_reapply_benefits) lifts the freeze via context.
        """
        if self.env.context.get('ems_reapply_benefits'):
            return self.browse()
        return self.filtered(lambda l: l.order_id.state not in ('draft', 'sent'))

    @api.depends('product_id', 'order_id.order_line', 'order_id.partner_id.benefit_status')
    def _compute_price_unit(self):
        lines = self - self._ems_benefit_frozen_lines()
        # Run Odoo's own pricing logic first (price lists, etc.).
        super(SaleOrderLine, lines)._compute_price_unit()
        for line in lines:
            # A fee line's price is calculated, not looked up: only act on those.
            if line.product_template_id.ems_is_enrollment_fee:
                subject_lines = line.order_id.order_line.filtered(
                    lambda l: l.product_template_id and not l.product_template_id.is_generic and not l.product_template_id.ems_is_tutoria
                )
                count = len(subject_lines)

                max_fee = line.product_template_id.list_price
                unit_cost = line.product_template_id.ems_subject_unit_cost

                # Never exceed the product's own list price, however many subjects.
                line.price_unit = min(count * unit_cost, max_fee)
                
                # Shown to families (portal, invoice): translated, in the language of whoever
                # builds the enrollment.
                line.name = line._ems_with_benefit(_(
                    "%(product)s (%(count)s Subjects)", product=line.product_template_id.name, count=count))

    @api.depends('product_id', 'order_id.partner_id.benefit_status')
    def _compute_discount(self):
        lines = self - self._ems_benefit_frozen_lines()
        super(SaleOrderLine, lines)._compute_discount()
        for line in lines:
            if line.product_template_id.ems_is_enrollment_fee:
                line.discount = BENEFIT_DISCOUNTS.get(line._ems_benefit_status(), 0.0)
                line.name = line._ems_with_benefit(line.name)

    def _ems_benefit_status(self):
        # Whoever prepares the enrollment gets it priced, even if they can't read the benefits (issue #544).
        return self.order_id.partner_id.sudo().benefit_status

    def _ems_with_benefit(self, name):
        """A fee line's name, telling the family the benefit applied."""
        if self.env.context.get('ems_hide_benefit'):  # see onchange(), in invoice.py
            return name
        benefit = {'bonification': _("Bonification 50%"), 'exemption': _("Exemption 100%")}.get(self._ems_benefit_status())
        return f"{name} - {benefit}" if name and benefit and benefit not in name else name

    @api.constrains('product_id', 'order_id')
    def _check_unique_enrollment_item(self):
        """Database security validation on save."""
        for line in self:
            if not line.product_id:
                continue
            domain = [
                ('order_id', '=', line.order_id.id),
                ('product_id', '=', line.product_id.id),
                ('id', '!=', line.id)
            ]
            if self.search_count(domain) > 0:
                raise ValidationError(_(
                    "Item '%(name)s' is already enrolled in this record.",
                    name=line.product_id.name,
                ))

    @api.onchange('product_id', 'product_uom_qty')
    def _force_quantity_one(self):
        """
        Force quantity to 1.0 when selecting a product or 
        whenever the user tries to change the quantity manually.
        """
        if self.product_id and self.product_uom_qty != 1.0:
            self.product_uom_qty = 1.0
            return {
                'warning': {
                    'title': _("Invalid Quantity"),
                    'message': _("The quantity for an enrollment item must always be 1."),
                }
            }