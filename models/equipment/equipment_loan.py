# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..shared.server_flag import SERVER_FLAG, server_flag

# A loan that still ties the laptop to its borrower.
ACTIVE_STATES = ('assigned', 'prepared', 'delivered')
# The user of the laptops that work without one of the borrower's own.
GUEST_USER = 'convidat'
# What whoever creates a loan writes; everything else is set by the circuit's own actions.
BORROWER_FIELDS = frozenset({'equipment_id', 'student_id', 'employee_id', 'borrower_type'})
FREE_FIELDS = BORROWER_FIELDS | {'note', 'assign_date', 'delivery_date', 'already_delivered', 'charger_delivered', 'borrower_key'}
RECOVER_TASK = 'ems.mail_activity_equipment_recover'
ACCEPTANCE_TASK = 'ems.mail_activity_equipment_acceptance'


class EmsEquipmentLoan(models.Model):
    """A laptop lent to a student, until they finish their studies, or to a member of staff, until
    they leave the centre. See docs/en/developers/equipment/equipment_loan.md."""
    _name = 'ems.equipment.loan'
    _description = "Equipment loan"
    _inherit = ['mail.thread', 'mail.activity.mixin', 'ems.equipment.scan_mixin']
    _order = 'id desc'
    _rec_name = 'borrower_name'
    _rec_names_search = ['borrower_name', 'serial']
    _ems_one_label = True

    def init(self):
        """One active loan per laptop and per student, also when two people assign at once."""
        for column in ('equipment_id', 'student_id'):
            self.env.cr.execute(f"""
                CREATE UNIQUE INDEX IF NOT EXISTS ems_equipment_loan_active_{column}
                ON ems_equipment_loan ({column}) WHERE state IN ('assigned', 'prepared', 'delivered')""")

    equipment_id = fields.Many2one(
        string="Laptop", comodel_name='ems.equipment', required=True, index=True, ondelete='restrict', tracking=True,
        domain="[('state', 'in', ['available', 'registered'] if already_delivered else ['available'])]")
    # For whoever may see the loan but not the inventory: the borrower and the student's tutor.
    equipment_label = fields.Char(string="Lent laptop", compute='_compute_equipment_label', compute_sudo=True)
    serial = fields.Char(related='equipment_id.serial', store=True)
    borrower_type = fields.Selection(
        selection=[('student', "Student"), ('staff', "Staff")], string="Lent to", required=True, default='student')
    student_id = fields.Many2one(
        string="Student", comodel_name='res.partner', index=True, ondelete='restrict', tracking=True,
        domain="[('contact_type', '=', 'student')]")
    employee_id = fields.Many2one(
        string="Member of staff", comodel_name='hr.employee', index=True, ondelete='restrict', tracking=True)
    borrower_key = fields.Char(
        string="Borrower (IDALU or email)", store=False,
        help="Only to import loans: the student's IDALU, or the corporate email of the student or the teacher.")
    borrower_name = fields.Char(string="Borrower", compute='_compute_borrower_name', store=True, compute_sudo=True)
    group_id = fields.Many2one(
        string="Group", comodel_name='ems.group', compute='_compute_group_id', store=True, compute_sudo=True, index=True,
        help="The student's group. Once they return the laptop or leave the centre, the one they were in.")
    state = fields.Selection(
        selection=[('assigned', "Assigned"), ('prepared', "Prepared"), ('delivered', "Delivered"),
                   ('returned', "Returned"), ('lost', "Stolen or lost"), ('cancelled', "Cancelled")],
        string="State", default='assigned', required=True, readonly=True, copy=False, index=True, tracking=True)
    note = fields.Text(string="Notes")

    assign_date = fields.Date(
        string="Assigned on", required=True, copy=False, default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    already_delivered = fields.Boolean(
        string="They already have it", copy=False,
        help="For the laptops handed over before EMS managed the loans: the loan starts as delivered, and it is "
             "accepted afterwards.")
    prepared_date = fields.Date(string="Prepared on", readonly=True, copy=False)
    prepared_uid = fields.Many2one(string="Prepared by", comodel_name='res.users', readonly=True, copy=False)
    username = fields.Char(
        string="User on the laptop", readonly=True, copy=False,
        help="The part before the @ of the borrower's corporate email, as it was when the laptop was prepared.")
    previous_username = fields.Char(
        string="Previous user", readonly=True, copy=False, help="Whose user the laptop had before this loan.")
    ansible_date = fields.Datetime(
        string="Last in an Ansible file", readonly=True, copy=False, help="Last time it was in a file for Ansible.")
    delivery_date = fields.Date(string="Delivered on", copy=False, tracking=True)
    delivery_uid = fields.Many2one(string="Delivered by", comodel_name='res.users', readonly=True, copy=False)
    origin_space_id = fields.Many2one(
        string="Place before the loan", comodel_name='ems.space', readonly=True, copy=False,
        help="Where it was kept when it was handed over: the place proposed for its return.")
    charger_delivered = fields.Boolean(string="Delivered with its charger", default=True, copy=False)
    delivery_note = fields.Text(string="State when delivered", readonly=True, copy=False)
    return_date = fields.Date(string="Returned on", readonly=True, copy=False, tracking=True)
    return_uid = fields.Many2one(string="Received by", comodel_name='res.users', readonly=True, copy=False)
    charger_returned = fields.Boolean(string="Returned with its charger", readonly=True, copy=False)
    damaged = fields.Boolean(string="Returned damaged", readonly=True, copy=False, tracking=True)
    return_note = fields.Text(string="State when returned", readonly=True, copy=False)
    vpn_ip = fields.Char(
        string="VPN address", readonly=True, copy=False,
        help="The one the laptop had during the loan: the address belongs to the laptop, not to the borrower.")
    borrower_left_date = fields.Date(
        string="Left the centre on", readonly=True, copy=False, tracking=True,
        help="The borrower has left the centre and has not returned the laptop.")

    # A student's loan is accepted with an EMS authorization, on the portal; staff accept theirs here.
    acceptance_ids = fields.One2many(string="Answers of the borrower", comodel_name='ems.authorization', inverse_name='loan_id')
    staff_acceptance = fields.Selection(
        selection=[('pending', "Pending"), ('yes', "Accepted"), ('no', "Not accepted")], readonly=True, copy=False)
    staff_acceptance_date = fields.Datetime(string="Answered on", readonly=True, copy=False)
    acceptance_state = fields.Selection(
        selection=[('none', "Not asked"), ('pending', "Pending"), ('yes', "Accepted"), ('no', "Not accepted")],
        string="Acceptance", compute='_compute_acceptance_state', store=True, compute_sudo=True, tracking=True)
    acceptance_text = fields.Html(string="Accepted text", readonly=True, copy=False, sanitize=False)
    acceptance_text_shown = fields.Html(string="Text of the conditions", compute='_compute_acceptance_text_shown', compute_sudo=True, sanitize=False)
    is_borrower = fields.Boolean(compute='_compute_is_borrower', compute_sudo=True)
    guest_user = fields.Boolean(related='equipment_id.guest_user')
    other_loan = fields.Char(compute='_compute_other_loan', compute_sudo=True)

    # --- computes ------------------------------------------------------------------------------

    @api.depends('equipment_id.brand', 'equipment_id.model', 'equipment_id.serial', 'equipment_id.code')
    def _compute_equipment_label(self):
        for loan in self:
            loan.equipment_label = loan.equipment_id.display_name

    @api.depends('student_id.name', 'employee_id.name')
    def _compute_borrower_name(self):
        for loan in self:
            loan.borrower_name = loan.student_id.name or loan.employee_id.name

    @api.depends('student_id.main_group_id')
    def _compute_group_id(self):
        """It follows the student while they have the laptop, and stays afterwards: who leaves the centre
        has no group any more, and the history has to say which one theirs was."""
        for loan in self:
            current = loan.student_id.main_group_id
            loan.group_id = current if current and loan.state in ACTIVE_STATES else loan.group_id

    @api.depends('borrower_name', 'equipment_label')
    def _compute_display_name(self):
        for loan in self:
            loan.display_name = " - ".join(filter(None, [loan.borrower_name, loan.equipment_label]))

    @api.depends('acceptance_ids.status', 'staff_acceptance')
    def _compute_acceptance_state(self):
        for loan in self:
            # The latest one: a student who turns 18 is asked again, and the family's stays as history.
            last = loan.acceptance_ids.sorted('id')[-1:]
            loan.acceptance_state = last.status or loan.staff_acceptance or 'none'

    @api.depends('acceptance_text', 'staff_acceptance', 'equipment_label', 'borrower_name')
    def _compute_acceptance_text_shown(self):
        template = self._ems_acceptance_template('staff')
        for loan in self:
            loan.acceptance_text_shown = loan.acceptance_text or (
                loan.staff_acceptance and template and template._ems_render_text(loan._ems_acceptance_values()))

    @api.depends_context('uid')
    @api.depends('employee_id.user_id')
    def _compute_is_borrower(self):
        for loan in self:
            loan.is_borrower = loan.employee_id.user_id == self.env.user

    @api.depends('employee_id')
    def _compute_other_loan(self):
        """The laptop a member of staff already has: allowed, but whoever assigns should know."""
        for loan in self:
            others = loan.employee_id and self.search([
                ('employee_id', '=', loan.employee_id._origin.id), ('state', 'in', ACTIVE_STATES), ('id', '!=', loan._origin.id)])
            loan.other_loan = others and ", ".join(others.mapped('equipment_label')) or False

    @api.onchange('borrower_type')
    def _onchange_borrower_type(self):
        if self.borrower_type == 'student':
            self.employee_id = False
        else:
            self.student_id = False

    # --- checks --------------------------------------------------------------------------------

    @api.model
    def _ems_not_lendable(self, equipment, borrower=False, already_delivered=False):
        """Why a laptop cannot be lent, as a message, or False. `borrower`: the name of whoever has it."""
        if borrower:
            return _("%(laptop)s is already lent to %(borrower)s.", laptop=equipment.display_name, borrower=borrower)
        if equipment.state == 'retired':
            return _("%(laptop)s is not at the centre: it cannot be lent.", laptop=equipment.display_name)
        # One they already had before EMS may still lack its addresses here.
        if equipment.state == 'registered' and not already_delivered:
            return _("%(laptop)s still has to be configured: see Configuration > Equipment to configure.",
                     laptop=equipment.display_name)
        return False

    @api.model
    def _ems_check_free(self, vals_list):
        """What can be lent, and to whom. Before inserting, not as a constraint: the unique indexes
        (see init()) would fail first, with a message nobody understands."""
        self.flush_model(['state', 'equipment_id', 'student_id'])
        equipments = self.env['ems.equipment'].browse([vals['equipment_id'] for vals in vals_list if vals.get('equipment_id')])
        active = self.sudo().search([('state', 'in', ACTIVE_STATES), '|', ('equipment_id', 'in', equipments.ids),
                                     ('student_id', 'in', [vals['student_id'] for vals in vals_list if vals.get('student_id')])])
        borrowers = {loan.equipment_id.id: loan.borrower_name for loan in active}
        laptops = {loan.student_id.id: loan.equipment_label for loan in active if loan.student_id}
        audiences = dict(equipments._fields['audience']._description_selection(self.env))
        for vals in vals_list:
            equipment = equipments.browse(vals.get('equipment_id'))
            student = self.env['res.partner'].browse(vals.get('student_id'))
            employee = self.env['hr.employee'].browse(vals.get('employee_id'))
            if not equipment or bool(student) == bool(employee) or bool(student) != (vals['borrower_type'] == 'student'):
                raise ValidationError(_("Choose who the laptop is lent to: one student or one member of staff."))
            problem = self._ems_not_lendable(equipment, borrowers.get(equipment.id), vals.get('already_delivered'))
            if problem:
                raise ValidationError(problem)
            if student.id in laptops:
                raise ValidationError(_("%(borrower)s already has a laptop: %(laptop)s.",
                                        laptop=laptops[student.id], borrower=student.name))
            if equipment.audience and equipment.audience != vals['borrower_type']:
                raise UserError(_(
                    "%(laptop)s is for \"%(audience)s\". To lend it to somebody else, change it first on its form: its "
                    "VPN address changes too.", laptop=equipment.display_name, audience=audiences[equipment.audience]))
            borrowers[equipment.id] = student.name or employee.name
            if student:
                laptops[student.id] = equipment.display_name

    def ems_scan(self, code):
        """The label reader of a new loan: which laptop it is (static/src/js/backend/equipment_scan.js).
        Nothing is saved; _ems_check_free() has the last word."""
        equipment = self.env['ems.equipment']._ems_find_by_label(code)
        if not equipment:
            return {'type': 'danger', 'message': _("%(code)s is not registered.", code=code)}
        problem = self._ems_not_lendable(equipment, equipment.borrower_name, already_delivered=True)
        if problem:
            return {'type': 'danger', 'message': problem}
        # Not configured yet: only for whoever already has it, which is said on the form.
        pending = self._ems_not_lendable(equipment)
        return {'type': 'warning' if pending else 'success', 'message': pending or equipment.display_name,
                'values': {'equipment_id': [equipment.id, equipment.display_name]}}

    # --- CRUD ----------------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [self._ems_resolve_borrower(vals) for vals in vals_list]
        if not self._ems_in_flow() and any(vals.keys() - FREE_FIELDS - self._ems_mail_fields() for vals in vals_list):
            raise UserError(_("A loan changes state with its own actions."))
        vals_list = [self._add_missing_default_values(vals) for vals in vals_list]
        self._ems_check_free(vals_list)
        loans = super().create(vals_list)
        for loan in loans.filtered(lambda loan: not loan.equipment_id.audience):
            loan.equipment_id.audience = loan.borrower_type
        loans.filtered('already_delivered')._ems_set_delivered()
        assigned = loans.filtered(lambda loan: loan.state == 'assigned')
        assigned.filtered('delivery_date')._ems_flow().delivery_date = False
        # The guest user is already on it: Ansible has nothing to do.
        assigned.filtered(lambda loan: loan.equipment_id.guest_user and loan.equipment_id.installed_username == GUEST_USER).action_prepare()
        return loans

    def write(self, vals):
        if not self._ems_in_flow() and vals.keys() - {'note', 'assign_date'} - self._ems_mail_fields():
            raise UserError(_("A loan changes state with its own actions."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_delivered(self):
        if self.filtered(lambda loan: loan.state not in ('assigned', 'prepared', 'cancelled')):
            raise UserError(_("The laptop was handed over: its loan is kept."))

    @api.model
    def _ems_mail_fields(self):
        """What the chatter and the tasks write on the record."""
        return {name for name in self._fields if name.startswith(('message_', 'activity_', 'website_message_'))}

    @api.model
    def _ems_resolve_borrower(self, vals):
        """An imported row names its borrower by their IDALU or corporate email (`borrower_key`)."""
        vals = dict(vals)
        key = (vals.pop('borrower_key', None) or '').strip()
        if key:
            student = self.env['res.partner'].search([
                ('contact_type', '=', 'student'), '|', ('student_id', '=', key), ('student_email', '=ilike', key)])
            employee = self.env['hr.employee'].search([('work_email', '=ilike', key)]) if '@' in key else self.env['hr.employee']
            if len(student) + len(employee) != 1:
                raise UserError(_("Nobody at the centre, or more than one person, has the IDALU or email %(key)s.", key=key))
            vals.update({'student_id': student.id, 'employee_id': employee.id, 'borrower_type': 'student' if student else 'staff'})
        return vals

    @api.model
    def get_import_templates(self):
        return [{'label': _("Template for the current loans"), 'template': '/ems/static/import/equipment_loan.csv'}]

    @api.model
    def _ems_active_loans(self, students=None, employees=None):
        return self.search([('state', 'in', ACTIVE_STATES)] + (
            [('student_id', 'in', students.ids)] if students is not None else [('employee_id', 'in', employees.ids)]))

    def _ems_in_flow(self):
        return self.env.su or server_flag(self.env, 'ems_equipment_flow')

    def _ems_flow(self):
        """self, allowed to change what only the circuit's actions change (see write())."""
        return self.with_context(ems_equipment_flow=SERVER_FLAG)

    # --- accepting the loan ----------------------------------------------------------------------

    @api.model
    def _ems_acceptance_template(self, borrower_type):
        """The active form with the conditions, for students or for staff (Authorizations > Forms), if any."""
        return self.env['ems.authorization.template'].sudo().search(
            [('auth_type', '=', 'equipment' if borrower_type == 'student' else 'equipment_staff')], limit=1)

    def _ems_acceptance_values(self):
        self.ensure_one()
        return {'{{borrower_name}}': self.borrower_name or '', '{{equipment}}': self.equipment_label or ''}

    def action_ask_acceptance(self):
        """Asks to accept the loan, or insists when there is no answer yet."""
        loans = self.filtered(lambda loan: loan.state in ACTIVE_STATES and loan.acceptance_state != 'yes')
        if not loans:
            raise UserError(_("There is nothing to ask: these loans are closed or already accepted."))
        issues = loans._ems_ask_acceptance()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': _("Acceptance"), 'type': 'warning' if issues else 'success', 'sticky': bool(issues),
                'message': "\n".join([_("Asked to accept: %(count)s.", count=len(loans))] + issues),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _ems_ask_acceptance(self):
        """Creates the authorization of each student (unless one is still waiting) and emails whoever
        answers it, or gives the member of staff a task. Returns what went wrong, as messages."""
        issues = []
        # sudo: who lends laptops does not maintain the authorizations.
        for loan in self.sudo():
            template = loan._ems_acceptance_template(loan.borrower_type)
            if not template:
                raise UserError(_(
                    "The text of the loan is not active yet. Check it in Academic management > Configuration > "
                    "Authorization Forms (\"Archived\" filter) and unarchive it."))
            if loan.employee_id:
                if loan.staff_acceptance != 'pending':
                    loan.write({'staff_acceptance': 'pending', 'staff_acceptance_date': False, 'acceptance_text': False})
                if loan.employee_id.user_id:
                    loan._ems_sync_user_tasks(self.env.ref(ACCEPTANCE_TASK), loan.employee_id.user_id, loan._ems_today(),
                                              summary=loan._ems_task_summary(ACCEPTANCE_TASK, loan.employee_id.user_id))
                else:
                    issues.append(_("%(borrower)s has no EMS user.", borrower=loan.borrower_name))
                continue
            asked = loan.acceptance_ids.filtered(lambda authorization: authorization.status == 'pending')[-1:]
            student = loan.student_id
            course = student._ems_course_in_force()
            if not asked:
                asked = self.env['ems.authorization'].sudo().create({
                    'partner_id': student.id, 'course_id': course.id, 'template_id': template.id, 'loan_id': loan.id})
            _sent, issue = student._ems_send_authorization_notification(
                asked, asked.course_id, layout='ems.mail_layout_equipment', email_values=self._ems_centre_email_values())
            if issue:
                issues.append(issue)
        return issues

    def action_accept_loan(self):
        self._ems_answer_loan('yes')

    def action_reject_loan(self):
        self._ems_answer_loan('no')

    def _ems_answer_loan(self, answer):
        """The member of staff answers about their own laptop; nobody else can do it for them."""
        self.ensure_one()
        self.check_access('read')
        if not self.is_borrower or self.staff_acceptance != 'pending' or self.state not in ACTIVE_STATES:
            raise UserError(_("Only whoever is lent the laptop answers, and only while it is being asked."))
        loan = self.sudo()
        loan.write({'staff_acceptance': answer, 'staff_acceptance_date': fields.Datetime.now(),
                    'acceptance_text': loan.acceptance_text_shown})
        loan._ems_sync_user_tasks(self.env.ref(ACCEPTANCE_TASK), loan.employee_id.user_id, loan._ems_today(), done=True)
        loan._ems_loan_answered()

    def _ems_loan_answered(self):
        """Whoever assigned the laptop hears of the answer in their daily summary."""
        for loan in self:
            def compose(user, loan=loan):
                translated = loan.with_context(lang=user.lang or self.env.lang)
                answer = dict(translated._fields['acceptance_state']._description_selection(translated.env))[loan.acceptance_state]
                return translated.env._("Loan of the laptop %(laptop)s, %(borrower)s: %(answer)s.",
                                        laptop=loan.equipment_label, borrower=loan.borrower_name, answer=answer)
            self.env['ems.info_notice']._ems_queue(loan.create_uid, loan, compose)

    def _ems_task_summary(self, task, users):
        """The name of a task of the loan, in the language of whoever gets it: with whose laptop it is
        and which one, their list of tasks needs nothing else."""
        self.ensure_one()
        loan = self.with_context(lang=users[:1].lang or self.env.lang)
        if task == RECOVER_TASK:
            return loan.env._("Get back the laptop of %(borrower)s (%(laptop)s)", borrower=loan.borrower_name,
                              laptop=loan.serial or loan.equipment_label)
        return loan.env._("Accept the loan of the laptop %(laptop)s", laptop=loan.serial or loan.equipment_label)

    def _ems_centre_email_values(self):
        """Asking to accept the loan is the centre's business, not that of whoever prepares the
        laptops: the answers go to the centre's address and not to them."""
        partner = self.env.company.partner_id
        return {'author_id': partner.id, 'reply_to': partner.email_formatted}

    # --- circuit -------------------------------------------------------------------------------

    @api.model
    def _ems_today(self):
        return self.env['ems.datetime_utils'].get_local_today()

    def _ems_expect(self, *states):
        wrong = self.filtered(lambda loan: loan.state not in states)
        if wrong:
            labels = dict(self._fields['state']._description_selection(self.env))
            raise UserError(_("%(loan)s is \"%(state)s\": this cannot be done.",
                              loan=wrong[0].display_name, state=labels[wrong[0].state]))

    def action_prepare(self):
        """The technician has the laptop ready: the borrower's user exists on it."""
        self._ems_expect('assigned')
        for loan in self._ems_flow():
            loan.write({'state': 'prepared', 'prepared_date': self._ems_today(), 'prepared_uid': self.env.uid,
                        'vpn_ip': loan.equipment_id.vpn_ip})
            loan._ems_install_user()

    def action_configured(self):
        """The laptop is ready, or has its new password: the same as from the list to configure."""
        return self.equipment_id.action_configured()

    def action_ansible_file(self):
        """The file for Ansible of the chosen loans (see ems.equipment.ansible_wizard)."""
        return {
            'type': 'ir.actions.act_window', 'name': _("File for Ansible"), 'res_model': 'ems.equipment.ansible_wizard',
            'view_mode': 'form', 'target': 'new', 'context': {
                'default_loan_ids': self.ids, 'default_guest_ids': [], 'dialog_size': 'extra-large'},
        }

    def action_undo_prepare(self):
        self._ems_expect('prepared')
        for loan in self._ems_flow():
            loan.equipment_id.installed_username = loan.previous_username
            loan.write({'state': 'assigned', 'prepared_date': False, 'prepared_uid': False, 'username': False,
                        'previous_username': False})

    def _ems_borrower_username(self):
        """The user the borrower has on the centre's laptops: their corporate email without the domain."""
        self.ensure_one()
        if self.equipment_id.guest_user:
            return GUEST_USER
        # sudo: whoever lends laptops may not read every field of an employee.
        email = self.sudo().student_id.student_email or self.sudo().employee_id.work_email or ''
        return email.partition('@')[0].strip().lower()

    def _ems_install_user(self):
        """The borrower's user is on the laptop from now on, in place of the previous one."""
        for loan in self._ems_flow():
            loan.write({'username': loan._ems_borrower_username(), 'previous_username': loan.equipment_id.installed_username})
            loan.equipment_id.installed_username = loan.username

    def action_deliver(self):
        self._ems_check_deliverable()
        return self._ems_handover_action('deliver', _("Deliver the laptop"))

    def action_return(self):
        self._ems_expect('delivered')
        return self._ems_handover_action('return', _("Return of the laptop"))

    def _ems_handover_action(self, kind, name):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': 'ems.equipment.handover_wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_loan_id': self.id, 'default_kind': kind},
        }

    def _ems_check_deliverable(self):
        self._ems_expect('prepared')
        for loan in self:
            if loan.acceptance_state != 'yes':
                raise UserError(_("%(borrower)s has not accepted the loan of the laptop yet.", borrower=loan.borrower_name))

    def _ems_set_delivered(self, **values):
        for loan in self._ems_flow():
            date = values.get('delivery_date') or loan.delivery_date or self._ems_today()
            loan.write({'delivery_uid': self.env.uid, **values, 'state': 'delivered', 'delivery_date': date,
                        'vpn_ip': loan.equipment_id.vpn_ip, 'origin_space_id': loan.equipment_id.space_id.id})
            loan.equipment_id.space_id = False
            if not loan.username:  # A loan from before EMS, which was never marked as prepared.
                loan._ems_install_user()

    def _ems_set_returned(self, space=None, to_configure=True, **values):
        self._ems_expect('delivered')
        self._ems_flow().write({'return_date': self._ems_today(), 'return_uid': self.env.uid, 'borrower_left_date': False,
                                **values, 'state': 'returned'})
        self.equipment_id.write({
            'to_configure': to_configure, 'space_id': space.id if space else False, 'last_check_date': self._ems_today()})
        self._ems_close_tasks(done=True)

    def action_cancel(self):
        """The laptop was never handed over after all."""
        self._ems_expect('assigned', 'prepared')
        self._ems_flow().write({'state': 'cancelled'})
        self._ems_close_tasks()

    def _ems_set_lost(self, date):
        self._ems_expect('delivered')
        self._ems_flow().write({'state': 'lost', 'return_date': date})
        self._ems_close_tasks(done=True)

    def _ems_undo_lost(self):
        """The laptop retired by mistake is again in the hands of whoever had it, unless they have
        been lent another one since."""
        for loan in self.filtered(lambda loan: loan.state == 'lost'):
            if loan.student_id and self.search_count([('student_id', '=', loan.student_id.id), ('state', 'in', ACTIVE_STATES)]):
                continue
            loan._ems_flow().write({'state': 'delivered', 'return_date': False})

    def _ems_close_tasks(self, done=False):
        """Nothing else to ask: a question not answered yet is withdrawn and the tasks end."""
        # sudo: tasks and authorizations of other people.
        for loan in self.sudo():
            loan.acceptance_ids.filtered(lambda authorization: authorization.status == 'pending').unlink()
            if loan.staff_acceptance == 'pending':
                loan.staff_acceptance = False
            if done:
                loan.activity_ids.action_feedback()
            else:
                loan.activity_ids.unlink()

    # --- the borrower leaves or comes back ------------------------------------------------------

    def _ems_borrower_left(self):
        """The exit is never blocked: what was not handed over is cancelled, and a laptop not returned
        becomes a task for whoever gets the laptops back."""
        self.filtered(lambda loan: loan.state in ('assigned', 'prepared')).action_cancel()
        by_language = self._ems_recover_users().grouped('lang')
        for loan in self.filtered(lambda loan: loan.state == 'delivered' and not loan.borrower_left_date):
            loan.borrower_left_date = self._ems_today()
            for users in by_language.values():
                loan._ems_sync_user_tasks(self.env.ref(RECOVER_TASK), users, self._ems_today(),
                                          summary=loan._ems_task_summary(RECOVER_TASK, users))

    def _ems_borrower_back(self):
        for loan in self.filtered('borrower_left_date'):
            loan.borrower_left_date = False
            loan._ems_sync_user_tasks(self.env.ref(RECOVER_TASK), self.env['res.users'], self._ems_today())

    @api.model
    def _ems_recover_users(self):
        """Who gets the laptops back: the people chosen in Task Assignment or, while nobody is, the
        TAC coordination."""
        users = self.env.ref(RECOVER_TASK)._ems_task_users()
        return users or self.env.ref('ems.group_tac_admin').sudo().users.filtered(
            lambda user: user.active and user.id != SUPERUSER_ID and user.employee_ids)
