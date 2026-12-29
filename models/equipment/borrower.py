# -*- coding: utf-8 -*-

"""What the loans need from the people who borrow: the laptop shown on their form, and the day they
leave the centre or a student turns 18."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression

from .equipment_loan import ACTIVE_STATES

# Who sees every student's laptop; everyone else, only their tutor scope's.
CENTRE_WIDE_GROUPS = ('ems.group_equipment', 'ems.group_secretary', 'base.group_system')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    equipment_loan_ids = fields.One2many(
        string="Equipment loans", comodel_name='ems.equipment.loan', inverse_name='student_id', groups='base.group_user')
    ems_equipment_label = fields.Char(
        string="Laptop", compute='_compute_ems_equipment_label', search='_search_ems_equipment_label', compute_sudo=True,
        groups='ems.group_tutor,ems.group_secretary,ems.group_equipment',
        help="The laptop the centre lends to the student. Shown to their tutor and the chiefs above them, the "
             "secretary's office and whoever manages the equipment.")

    @api.depends_context('uid', 'lang')
    def _compute_ems_equipment_label(self):
        loans = self.env['ems.equipment.loan'].search(
            [('student_id', 'in', self._origin.ids), ('state', 'in', ACTIVE_STATES)] + self._ems_equipment_scope('student_id.'))
        states = dict(loans._fields['state']._description_selection(self.env))
        labels = {loan.student_id.id: f"{loan.equipment_label} - {states[loan.state]}" for loan in loans}
        for partner in self:
            partner.ems_equipment_label = labels.get(partner._origin.id, False)

    def _search_ems_equipment_label(self, operator, value):
        """`!= False` / `= False` for the filters, anything else as a search of its serial number."""
        with_laptop = [('equipment_loan_ids', 'any', [('state', 'in', ACTIVE_STATES)])]
        if value:
            with_laptop = [('equipment_loan_ids', 'any', [('state', 'in', ACTIVE_STATES), ('serial', operator, value)])]
        elif operator == '=':
            with_laptop = [('contact_type', '=', 'student'), '!'] + with_laptop
        return expression.AND([self._ems_equipment_scope(), with_laptop])

    @api.model
    def _ems_equipment_scope(self, path=''):
        user = self.env.user
        if any(user.has_group(group) for group in CENTRE_WIDE_GROUPS):
            return []
        return [(f'{path}tutor_id.tutor_scope_user_ids', '=', user.id)]

    def _ems_active_equipment_loans(self):
        # sudo: whoever registers an exit or a birthday's cron does not manage the equipment.
        return self.env['ems.equipment.loan'].sudo()._ems_active_loans(students=self)

    def write(self, vals):
        result = super().write(vals)
        if 'active' in vals:
            loans = self._ems_active_equipment_loans()
            if vals['active']:
                loans._ems_borrower_back()
            else:
                loans._ems_borrower_left()
        return result

    def _ems_leave_centre(self, kind=None):
        summary = super()._ems_leave_centre(kind=kind)
        for loan in self._ems_active_equipment_loans():
            summary['issues'].append(_("%(student)s has not returned the laptop %(laptop)s.",
                                       student=self.display_name, laptop=loan.equipment_label))
        return summary

    def _ems_on_coming_of_age(self):
        """The custody the family accepted ends when the student turns 18: they are asked themselves,
        and keep the laptop meanwhile."""
        super()._ems_on_coming_of_age()
        loans = self._ems_active_equipment_loans().filtered(lambda loan: loan.custody_state in ('pending', 'yes'))
        if loans and loans._ems_custody_template('student'):
            loans.custody_ids.filtered(lambda authorization: authorization.status == 'pending').unlink()
            loans._ems_ask_custody()


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # Restricted like every field EMS adds to hr.employee: without groups=, the prefetch would make any
    # reading of an employee fail for whoever is not an HR user (issue #492).
    ems_equipment_label = fields.Char(
        string="Laptop", compute='_compute_ems_equipment_label', compute_sudo=True,
        groups='ems.group_equipment,ems.group_secretary', help="The laptops the centre lends them.")

    @api.depends_context('lang')
    def _compute_ems_equipment_label(self):
        loans = self.env['ems.equipment.loan']._ems_active_loans(employees=self._origin)
        states = dict(loans._fields['state']._description_selection(self.env))
        for employee in self:
            employee.ems_equipment_label = ", ".join(
                f"{loan.equipment_label} - {states[loan.state]}"
                for loan in loans if loan.employee_id == employee._origin) or False

    def write(self, vals):
        result = super().write(vals)
        if 'active' in vals:
            # sudo: whoever archives a teacher does not manage the equipment.
            loans = self.env['ems.equipment.loan'].sudo()._ems_active_loans(employees=self)
            if vals['active']:
                loans._ems_borrower_back()
            else:
                loans._ems_borrower_left()
        return result


class EmsAuthorization(models.Model):
    _inherit = 'ems.authorization'

    loan_id = fields.Many2one(
        string="Equipment loan", comodel_name='ems.equipment.loan', index=True, readonly=True, ondelete='cascade',
        help="The laptop whose custody is asked for.")

    def _ems_can_answer(self):
        """On the portal: a custody already accepted, or whose loan has ended, is not answered again."""
        self.ensure_one()
        loan = self.sudo().loan_id
        return not loan or (self.status != 'yes' and loan.state in ACTIVE_STATES and self == loan.custody_ids.sorted('id')[-1:])

    def _ems_text_values(self):
        values = super()._ems_text_values()
        if self.loan_id:
            values.update(self.sudo().loan_id._ems_custody_values())
        return values

    def write(self, vals):
        answered = self.filtered(lambda authorization: authorization.loan_id and authorization.status != vals['status']) \
            if 'status' in vals else self.browse()
        if any(not authorization._ems_can_answer() for authorization in answered):
            raise ValidationError(_("The custody of this laptop is already accepted, or its loan has ended."))
        result = super().write(vals)
        if answered and vals['status'] != 'pending':
            answered.sudo().loan_id._ems_custody_answered()
        return result
