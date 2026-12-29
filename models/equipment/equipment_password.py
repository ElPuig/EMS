# -*- coding: utf-8 -*-

import secrets

from cryptography.fernet import Fernet, InvalidToken
from passlib.hash import sha512_crypt

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .equipment_loan import ACTIVE_STATES

# Written by hand on a keyboard, often by a student: syllables that can be read aloud, with no
# letters or digits that look alike.
CONSONANTS, VOWELS, DIGITS = 'bcdfgjkmnprstvz', 'aeiou', '23456789'
# What Ubuntu hashes with; the number of rounds is what slows down whoever tries to guess it.
HASHER = sha512_crypt.using(rounds=50_000)


class EmsEquipmentPassword(models.Model):
    """The password of the borrower's user on a lent laptop. Encrypted with odoo.conf's `secret`, so a
    copy of the database is not enough to read it. Nobody has access to this model, not even an
    administrator: it is read only through the loan, which checks who asks and writes it down. See
    docs/en/developers/equipment/laptop_password.md."""
    _name = 'ems.equipment.password'
    _description = "Password of a lent laptop"
    _order = 'id desc'
    _rec_name = 'state'

    loan_id = fields.Many2one(string="Loan", comodel_name='ems.equipment.loan', required=True, index=True, ondelete='cascade')
    secret = fields.Char(string="Encrypted password", required=True, copy=False)
    hashed = fields.Char(string="Hash", required=True, copy=False, help="What the laptop needs: the password cannot be obtained from it.")
    state = fields.Selection(
        selection=[('pending', "Not on the laptop yet"), ('applied', "On the laptop")], string="State", required=True, default='pending')

    @api.model
    def _ems_cipher(self):
        return Fernet(self.env['res.company']._get_fernet_key())

    @api.model
    def _ems_random(self):
        """Six syllables and two digits, like 'bamo-tiku-seno-47': 43 bits."""
        def syllable():
            return secrets.choice(CONSONANTS) + secrets.choice(VOWELS)
        return "-".join([syllable() + syllable() for _word in range(3)] + [secrets.choice(DIGITS) + secrets.choice(DIGITS)])

    @api.model
    def _ems_generate(self, loans):
        cipher, values = self._ems_cipher(), []
        for loan in loans:
            password = self._ems_random()
            values.append({'loan_id': loan.id, 'secret': cipher.encrypt(password.encode()).decode(), 'hashed': HASHER.hash(password)})
        return self.create(values)

    def _ems_read(self):
        self.ensure_one()
        try:
            return self._ems_cipher().decrypt(self.secret.encode()).decode()
        except InvalidToken as error:
            raise UserError(_("The password cannot be read: it was encrypted on another server. Generate a new one.")) from error


class EmsEquipmentPasswordView(models.Model):
    """Who has seen the password of a laptop, and when. Written by EMS and never changed."""
    _name = 'ems.equipment.password_view'
    _description = "Somebody saw the password of a laptop"
    _order = 'date desc, id desc'
    _rec_name = 'user_id'

    loan_id = fields.Many2one(string="Loan", comodel_name='ems.equipment.loan', required=True, readonly=True, index=True, ondelete='cascade')
    user_id = fields.Many2one(string="Who", comodel_name='res.users', required=True, readonly=True, ondelete='restrict')
    date = fields.Datetime(string="When", required=True, readonly=True, default=fields.Datetime.now)


class EmsEquipmentLoan(models.Model):
    _inherit = 'ems.equipment.loan'

    password_ids = fields.One2many(
        string="Passwords", comodel_name='ems.equipment.password', inverse_name='loan_id', groups='base.group_no_one')
    password_state = fields.Selection(
        selection=[('none', "Not generated"), ('pending', "Not on the laptop yet"), ('applied', "On the laptop")], string="Password",
        compute='_compute_password_state', store=True, compute_sudo=True)
    can_see_password = fields.Boolean(compute='_compute_can_see_password', compute_sudo=True)
    password_view_ids = fields.One2many(
        string="Who has seen the password", comodel_name='ems.equipment.password_view', inverse_name='loan_id',
        groups='ems.group_equipment')

    @api.depends('password_ids.state')
    def _compute_password_state(self):
        for loan in self:
            loan.password_state = loan.password_ids.sorted('id')[-1:].state or 'none'

    @api.depends('state', 'student_id', 'employee_id')
    @api.depends_context('uid')
    def _compute_can_see_password(self):
        manages = self.env.user.has_group('ems.group_equipment')
        for loan in self:
            # The borrower, once they have the laptop: until then it is of no use to them.
            borrower = loan.employee_id.user_id | loan.student_id.user_ids
            loan.can_see_password = manages or (loan.state == 'delivered' and self.env.user in borrower) or (
                loan.state in ACTIVE_STATES and self.env['ems.base'].user_acts_as_tutor(loan.student_id.tutor_id))

    # --- reading it ----------------------------------------------------------------------------

    def _ems_passwords(self):
        """{'applied': ..., 'pending': ...} for whoever may see them, written down in the log."""
        self.ensure_one()
        if not self.can_see_password:
            raise AccessError(_("You cannot see the password of this laptop."))
        loan = self.sudo()
        found = {password.state: password._ems_read() for password in loan.password_ids}
        if not found:
            raise UserError(_("This laptop has no password in EMS yet."))
        self.env['ems.equipment.password_view'].sudo().create({'loan_id': loan.id, 'user_id': self.env.uid})
        return found

    def action_show_password(self):
        """In a notification: nothing with the password is ever stored, not even for a while."""
        self.check_access('read')
        found = self._ems_passwords()
        if 'pending' not in found:
            message = found['applied']
        elif 'applied' not in found:
            message = _("%(password)s (not on the laptop yet)", password=found['pending'])
        else:
            message = _("%(old)s. When the change reaches the laptop: %(new)s", old=found['applied'], new=found['pending'])
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _("Password of %(borrower)s", borrower=self.sudo().borrower_name), 'message': message, 'type': 'info',
            'sticky': True}}

    # --- changing it ---------------------------------------------------------------------------

    def _ems_check_manages(self):
        if not self.env.su and not self.env.user.has_group('ems.group_equipment'):
            raise AccessError(_("Only whoever manages the equipment can do this."))

    def _ems_ensure_password(self):
        """One for each loan that has none yet."""
        # sudo: nobody has access to the passwords (see EmsEquipmentPassword).
        self.env['ems.equipment.password'].sudo()._ems_generate(
            self.sudo().filtered(lambda loan: not loan.password_ids and not loan.equipment_id.guest_user))

    def action_new_password(self):
        """Another password. The laptop keeps the previous one until Ansible changes it, so both are
        shown until then."""
        self._ems_check_manages()
        self._ems_expect(*ACTIVE_STATES)
        if self.equipment_id.filtered('guest_user'):
            raise UserError(_("The guest user has no password in EMS."))
        self.sudo().password_ids.filtered(lambda password: password.state == 'pending').unlink()
        self.env['ems.equipment.password'].sudo()._ems_generate(self)

    def action_password_applied(self):
        """Ansible has changed it: the previous one is of no use any more."""
        self._ems_check_manages()
        for loan in self.sudo():
            pending = loan.password_ids.filtered(lambda password: password.state == 'pending')
            if pending:
                (loan.password_ids - pending).unlink()
                pending.state = 'applied'

    def action_prepare(self):
        result = super().action_prepare()
        self.action_password_applied()
        # Whoever had the laptop before has no user on it any more.
        self.sudo().search([('equipment_id', 'in', self.equipment_id.ids), ('state', 'not in', ACTIVE_STATES)]).password_ids.unlink()
        return result

    def action_cancel(self):
        result = super().action_cancel()
        self.sudo().password_ids.unlink()
        return result


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _ems_portal_laptop_loans(self):
        """The laptops this portal user has now. Only the student's own user: their family does not
        need the password."""
        self.ensure_one()
        # sudo: a portal user has no access to the loans.
        return self.env['ems.equipment.loan'].sudo().search([('student_id', '=', self.id), ('state', '=', 'delivered')])
