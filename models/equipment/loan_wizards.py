# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EmsEquipmentHandoverWizard(models.TransientModel):
    """Handing a laptop over or getting it back: its label is read, which must be the one of the loan."""
    _name = 'ems.equipment.handover_wizard'
    _description = "Delivery or return of a lent laptop"
    _inherit = ['ems.equipment.scan_mixin']
    _ems_one_label = True

    loan_id = fields.Many2one(string="Loan", comodel_name='ems.equipment.loan', required=True, ondelete='cascade')
    kind = fields.Selection(selection=[('deliver', "Delivery"), ('return', "Return")], required=True)
    borrower_name = fields.Char(related='loan_id.borrower_name')
    equipment_label = fields.Char(related='loan_id.equipment_label', string="Laptop")
    label_read = fields.Boolean(string="Label read", readonly=True)
    charger = fields.Boolean(string="With its charger", default=True)
    charger_delivered = fields.Boolean(related='loan_id.charger_delivered')
    delivery_note = fields.Text(related='loan_id.delivery_note')
    damaged = fields.Boolean(string="Damaged")
    space_id = fields.Many2one(
        string="Place where it is kept", comodel_name='ems.space', compute='_compute_space_id', store=True, readonly=False)
    to_configure = fields.Boolean(
        string="Configure it again", default=True, help="It goes to Configuration, to be checked before it is lent again.")
    note = fields.Text(string="State of the laptop")

    @api.depends('loan_id', 'kind')
    def _compute_space_id(self):
        for wizard in self:
            wizard.space_id = wizard.kind == 'return' and wizard.loan_id.origin_space_id

    def ems_scan(self, code):
        """See static/src/js/backend/equipment_scan.js."""
        self.ensure_one()
        equipment = self.env['ems.equipment']._ems_find_by_label(code)
        if equipment == self.loan_id.equipment_id:
            self.sudo().label_read = True
            return {'type': 'success', 'message': _("It is the right laptop.")}
        if not equipment:
            return {'type': 'danger', 'message': _("%(code)s is not registered.", code=code)}
        return {'type': 'danger', 'message': _(
            "This is not the laptop of %(borrower)s: it is %(laptop)s.", borrower=self.borrower_name, laptop=" - ".join(
                filter(None, [equipment.display_name, equipment.borrower_name])))}

    def action_confirm(self):
        self.ensure_one()
        if not self.label_read:
            raise UserError(_("Read the label of the laptop first: it must be the one of this loan."))
        if self.kind == 'deliver':
            self.loan_id._ems_check_deliverable()
            self.loan_id._ems_set_delivered(charger_delivered=self.charger, delivery_note=self.note)
        else:
            if not self.space_id:
                raise UserError(_("Write the place where the laptop is kept."))
            self.loan_id._ems_set_returned(
                space=self.space_id, to_configure=self.to_configure, charger_returned=self.charger, damaged=self.damaged, return_note=self.note)
        return {'type': 'ir.actions.act_window_close'}


class EmsEquipmentAssignWizard(models.TransientModel):
    """Lending to a whole group: each label read goes to the next student without a laptop."""
    _name = 'ems.equipment.assign_wizard'
    _description = "Lend laptops to a group"
    _inherit = ['ems.equipment.scan_mixin']

    group_id = fields.Many2one(string="Group", comodel_name='ems.group', required=True, ondelete='cascade')
    ask_acceptance = fields.Boolean(string="Ask to accept it now", default=lambda self: self._ems_acceptance_active())
    acceptance_active = fields.Boolean(compute='_compute_acceptance_active')
    line_ids = fields.One2many(string="Students", comodel_name='ems.equipment.assign_wizard.line', inverse_name='wizard_id')
    taken_ids = fields.Many2many(
        string="Laptops of the list", comodel_name='ems.equipment', compute='_compute_taken_ids',
        help="Those already chosen for a student are not offered for the others.")
    student_count = fields.Integer(string="Students without a laptop", compute='_compute_taken_ids')
    available_count = fields.Integer(string="Laptops left to choose", compute='_compute_taken_ids')

    @api.model
    def _ems_acceptance_active(self):
        return bool(self.env['ems.equipment.loan']._ems_acceptance_template('student'))

    @api.depends('group_id')
    def _compute_acceptance_active(self):
        self.acceptance_active = self._ems_acceptance_active()

    @api.depends('line_ids.equipment_id')
    def _compute_taken_ids(self):
        available = self.env['ems.equipment'].search_count(self._ems_available_domain())
        for wizard in self:
            taken = wizard.line_ids.equipment_id
            wizard.taken_ids = taken
            wizard.student_count = len(wizard.line_ids.filtered(lambda line: not line.equipment_id))
            wizard.available_count = available - len(taken)

    @api.model
    def _ems_available_domain(self):
        return [('state', '=', 'available'), ('audience', '!=', 'staff'), ('serial', '!=', False)]

    @api.onchange('group_id')
    def _onchange_group_id(self):
        students = self.env['res.partner'].search(
            [('contact_type', '=', 'student'), ('main_group_id', '=', self.group_id._origin.id)], order='name')
        lent = self.env['ems.equipment.loan']._ems_active_loans(students=students).student_id
        self.line_ids = [(5, 0, 0)] + [(0, 0, {'student_id': student.id}) for student in students - lent]

    def ems_scan(self, code):
        self.ensure_one()
        equipment = self.env['ems.equipment']._ems_find_by_label(code)
        if not equipment:
            return {'type': 'warning', 'message': _("%(serial)s is not registered.", serial=code)}
        if equipment.state != 'available' or equipment.audience == 'staff':
            return {'type': 'danger', 'message': _("%(laptop)s cannot be lent to a student: check its form.", laptop=equipment.display_name)}
        if equipment in self.line_ids.equipment_id:
            return {'type': 'info', 'message': _("%(serial)s had already been read.", serial=equipment.serial or equipment.code)}
        line = self.line_ids.filtered(lambda line: not line.equipment_id)[:1]
        if not line:
            return {'type': 'warning', 'message': _("Every student of the list already has a laptop.")}
        line.equipment_id = equipment
        return {'type': 'success', 'message': _("%(laptop)s for %(student)s.", laptop=equipment.display_name,
                                                student=line.student_id.name)}

    def action_auto_assign(self):
        """One of the free laptops for each student that has none yet, in the order of the list."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: not line.equipment_id)
        free = self.env['ems.equipment'].search(
            self._ems_available_domain() + [('id', 'not in', self.taken_ids.ids)], limit=len(lines)) if lines else lines.equipment_id
        if not free:
            raise UserError(_("There is no laptop left to assign, or every student of the list has one."))
        for line, equipment in zip(lines, free):
            line.equipment_id = equipment
        # The same dialog again, with the laptops in place.
        return {'type': 'ir.actions.act_window', 'name': _("Lend to a group"), 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    def action_confirm(self):
        self.ensure_one()
        lines = self.line_ids.filtered('equipment_id')
        if not lines:
            raise UserError(_("Choose at least one laptop."))
        loans = self.env['ems.equipment.loan'].create([
            {'equipment_id': line.equipment_id.id, 'student_id': line.student_id.id} for line in lines])
        issues = loans._ems_ask_acceptance() if self.ask_acceptance and self.acceptance_active else []
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_equipment_loan')
        action.update({'domain': [('id', 'in', loans.ids)], 'context': {}, 'target': 'main'})
        if not issues:
            return action
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _("Acceptance"), 'type': 'warning', 'sticky': True, 'message': "\n".join(issues), 'next': action}}


class EmsEquipmentAssignWizardLine(models.TransientModel):
    _name = 'ems.equipment.assign_wizard.line'
    _description = "Student of a group and the laptop they are lent"

    wizard_id = fields.Many2one(comodel_name='ems.equipment.assign_wizard', required=True, ondelete='cascade')
    student_id = fields.Many2one(string="Student", comodel_name='res.partner', required=True, ondelete='cascade')
    equipment_id = fields.Many2one(
        string="Laptop", comodel_name='ems.equipment', ondelete='cascade',
        domain="[('state', '=', 'available'), ('audience', '!=', 'staff')]")
