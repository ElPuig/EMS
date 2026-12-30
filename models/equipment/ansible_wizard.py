# -*- coding: utf-8 -*-

import base64
import csv
import io
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .equipment_loan import ACTIVE_STATES, GUEST_USER

# The columns the script that writes Ansible's files reads. Never a key nor a password, only its
# hash: the file travels by hand, and the VPN keys stay where the VPN is managed.
COLUMNS = ('serial', 'lan_ip', 'vpn_ip', 'username', 'usercomment', 'olduser', 'action', 'destination', 'password_hash')
DESTINATIONS = {'student': 'alumnes', 'staff': 'professors'}
# The user a laptop is installed with, removed once the borrower's exists.
INSTALL_USER = 'usuariinstall'
# What Ubuntu accepts (`useradd`).
LINUX_USER = re.compile(r'^[a-z_][a-z0-9_.-]{0,31}$')


class EmsEquipmentAnsibleWizard(models.TransientModel):
    """The file from which Ansible prepares the assigned laptops, and those of the guest user: which user
    each one needs and which one it had. See docs/en/developers/equipment/ansible_file.md."""
    _name = 'ems.equipment.ansible_wizard'
    _description = "File to prepare laptops with Ansible"

    loan_ids = fields.Many2many(
        string="Loans", comodel_name='ems.equipment.loan', default=lambda self: self.env['ems.equipment.loan'].search([
            '|', ('state', '=', 'assigned'), '&', ('state', 'in', ACTIVE_STATES), ('password_state', '=', 'pending'),
        ], order='borrower_type, group_id, borrower_name'))
    guest_ids = fields.Many2many(
        string="With the guest user", comodel_name='ems.equipment', default=lambda self: self.env['ems.equipment'].search(
            [('config_step', '=', 'guest')]))
    line_ids = fields.One2many(
        string="Laptops", comodel_name='ems.equipment.ansible_wizard.line', inverse_name='wizard_id',
        compute='_compute_line_ids', store=True)
    problem_count = fields.Integer(string="Left out", compute='_compute_counts')
    ready_count = fields.Integer(string="Laptops in the file", compute='_compute_counts')
    file = fields.Binary(string="File", readonly=True, attachment=False)

    @api.depends('loan_ids', 'guest_ids')
    def _compute_line_ids(self):
        for wizard in self:
            loans = wizard.loan_ids._origin.filtered(wizard._ems_wanted)
            guests = wizard.guest_ids._origin.filtered(lambda equipment: equipment.config_step == 'guest')
            wizard.line_ids = [(5, 0, 0)] + [
                (0, 0, wizard._ems_line_values(loan.equipment_id, loan)) for loan in loans] + [
                (0, 0, wizard._ems_line_values(equipment)) for equipment in guests]

    @api.depends('line_ids.problem')
    def _compute_counts(self):
        for wizard in self:
            wizard.problem_count = len(wizard.line_ids.filtered('problem'))
            wizard.ready_count = len(wizard.line_ids) - wizard.problem_count

    @api.model
    def _ems_wanted(self, loan):
        """Those to prepare, and those already in use whose password has been changed in EMS."""
        return loan.state == 'assigned' or (loan.state in ACTIVE_STATES and loan.password_state == 'pending')

    @api.model
    def _ems_line_values(self, equipment, loan=None):
        in_use = bool(loan) and loan.state != 'assigned'
        username = (in_use and loan.username or loan._ems_borrower_username()) if loan else GUEST_USER
        installed = equipment.installed_username
        missing = [equipment._fields[name]._description_string(self.env)
                   for name in ('serial', 'lan_ip', 'vpn_ip', 'audience') if not equipment[name]]
        problems = [_("Missing: %(fields)s.", fields=", ".join(missing))] if missing else []
        if not username:
            problems.append(_("The borrower has no corporate email."))
        elif not LINUX_USER.match(username):
            problems.append(_("%(username)s cannot be a user of the laptop.", username=username))
        return {
            'equipment_id': equipment.id, 'loan_id': loan.id if loan else False, 'username': username, 'action': 'password' if in_use else 'reassign' if installed else 'new',
            # The same person again: nobody to remove.
            'olduser': False if in_use or installed == username else installed or INSTALL_USER, 'problem': " ".join(problems)}

    def action_download(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: not line.problem and (
            self._ems_wanted(line.loan_id) if line.loan_id else line.equipment_id.config_step == 'guest'))
        if not lines:
            raise UserError(_("There is no laptop to put in the file."))
        lines.loan_id._ems_ensure_password()
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(line._ems_row() for line in lines)
        self.file = base64.b64encode(buffer.getvalue().encode())
        lines.loan_id._ems_flow().ansible_date = fields.Datetime.now()
        lines.equipment_id._ems_in_ansible_file()
        name = f"portatils-{self.env['ems.datetime_utils'].get_local_datetime():%Y%m%d-%H%M}.csv"
        return {'type': 'ir.actions.act_url', 'target': 'download',
                'url': f'/web/content/{self._name}/{self.id}/file/{name}?download=true'}


class EmsEquipmentAnsibleWizardLine(models.TransientModel):
    _name = 'ems.equipment.ansible_wizard.line'
    _description = "Laptop of a file for Ansible"

    wizard_id = fields.Many2one(comodel_name='ems.equipment.ansible_wizard', required=True, ondelete='cascade')
    loan_id = fields.Many2one(string="Loan", comodel_name='ems.equipment.loan', ondelete='cascade')
    equipment_id = fields.Many2one(string="Equipment", comodel_name='ems.equipment', required=True, ondelete='cascade')
    borrower_name = fields.Char(related='loan_id.borrower_name')
    username = fields.Char(string="User")
    olduser = fields.Char(string="User to remove")
    action = fields.Selection(
        selection=[('new', "Install"), ('reassign', "Only change the user"), ('password', "Only change the password")], string="What to do")
    problem = fields.Char(string="What it lacks")

    def _ems_row(self):
        self.ensure_one()
        equipment = self.equipment_id
        # ':' and ',' separate the fields of the user's comment in the system's own files.
        comment = "Convidat" if self.username == GUEST_USER else re.sub(r'[:,\s]+', ' ', self.borrower_name or '').strip()
        return (equipment.serial, equipment.lan_ip, equipment.vpn_ip, self.username, comment, self.olduser or '',
                # sudo: nobody has access to the passwords; the last one is the one it must have. The
                # guest user has none in EMS: its column goes empty.
                self.action, DESTINATIONS[equipment.audience], self.loan_id.sudo().password_ids.sorted('id')[-1:].hashed or '')
