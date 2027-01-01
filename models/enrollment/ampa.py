# -*- coding: utf-8 -*-
from odoo import _, api, fields, models

from ..shared.payment_access import INVOICE_READER_GROUPS

AMPA_PRODUCT_XMLID = 'ems.product_generic_ampa'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Stored so the students' filters are a plain domain instead of walking every invoice.
    ems_ampa_paid = fields.Boolean(
        string="AMPA fee paid", compute='_compute_ems_ampa_paid', store=True, compute_sudo=True,
        groups=INVOICE_READER_GROUPS,
        help="The confirmed enrollment carries the AMPA fee and the first installment of its "
             "invoice, the one the fee is billed in, has been collected.")

    @api.depends('state', 'order_line.product_id', 'order_line.invoice_lines.move_id.state',
                 'order_line.invoice_lines.move_id.line_ids.reconciled',
                 'order_line.invoice_lines.move_id.line_ids.amount_residual')
    def _compute_ems_ampa_paid(self):
        ampa = self.env.ref(AMPA_PRODUCT_XMLID, raise_if_not_found=False)
        for order in self:
            invoice = (order.state == 'sale' and ampa
                       and ampa in order.order_line.product_id.product_tmpl_id
                       and order._ems_enrollment_invoice())
            first = invoice and invoice._ems_installment_lines()[:1]
            order.ems_ampa_paid = bool(first) and first._ems_installment_paid()


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Selection rather than Boolean: empty (not "No") for a contact who is not a student.
    ems_ampa_member = fields.Selection(
        selection=[('yes', "Yes"), ('no', "No")], string="AMPA",
        compute='_compute_ems_ampa_member', search='_search_ems_ampa_member', compute_sudo=True,
        groups=INVOICE_READER_GROUPS,
        help="AMPA member: the confirmed enrollment of the running course, the student's own or "
             "a sibling's, carries the AMPA fee and its first installment has been collected. "
             "Shown to the secretary's office, the Head of Studies, the Director and the "
             "administration.")

    def _compute_ems_ampa_member(self):
        students = self.filtered(lambda partner: partner.contact_type == 'student')
        members = self._ems_ampa_member_ids() if students else set()
        for partner in self:
            member = 'yes' if partner._origin.id in members else 'no'
            partner.ems_ampa_member = member if partner in students else False

    def _search_ems_ampa_member(self, operator, value):
        self.check_field_access_rights('read', ['ems_ampa_member'])
        if operator not in ('=', '!=') or value not in ('yes', 'no'):
            raise NotImplementedError(_("Unsupported search on the AMPA membership"))
        member = (value == 'yes') == (operator == '=')
        return [('contact_type', '=', 'student'), ('id', 'in' if member else 'not in', list(self._ems_ampa_member_ids()))]

    @api.model
    def _ems_ampa_member_ids(self):
        """Ids of the AMPA members of the running course: the students whose confirmed
        enrollment has the AMPA fee paid, plus their siblings (students sharing a family
        contact), since the fee is paid once per family. Centre-wide on purpose: three
        queries, cheaper than narrowing them to the students on screen."""
        course = self._ems_running_course()
        payers = self.env['sale.order'].sudo().search([
            ('ems_course_id', '=', course.id), ('ems_ampa_paid', '=', True)]).partner_id
        Relation = self.env['res.partner.relation.all'].sudo()
        families = Relation.search([
            ('this_partner_id', 'in', payers.ids),
            ('other_partner_id.contact_type', '=', 'family')]).other_partner_id
        siblings = Relation.search([
            ('this_partner_id', 'in', families.ids),
            ('other_partner_id.contact_type', '=', 'student')]).other_partner_id
        return set((payers | siblings).ids)
