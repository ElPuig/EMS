import base64

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form
from odoo.tests.common import HttpCase, tagged

from .test_erasmus import PDF
from .test_erasmus_mobility import ErasmusMobilityCase


class ErasmusGrantCase(ErasmusMobilityCase):
    """Both students accepted their place and are preparing their mobility."""

    def _preparing(self):
        first, second = self._accepted()
        (first | second)._ems_set_state('preparing')
        return first, second

    def _transfer(self, records, user, receipt=True, reference='TR-TEST-1'):
        """The Secretary's transfer wizard, as `user`, for payments or invoices."""
        field = 'payment_ids' if records._name == 'ems.erasmus.payment' else 'invoice_ids'
        action = records.with_user(user).action_register_transfer()
        wizard = self.env['ems.erasmus.transfer.wizard'].with_user(user).with_context(action['context']).create({
            'receipt': receipt and base64.b64encode(PDF), 'receipt_filename': receipt and 'receipt.pdf',
            'reference': reference})
        self.assertEqual(wizard[field], records)
        wizard.action_confirm()

    def _undo(self, records, user=None, reason='Registered by mistake'):
        """Undo a transfer through its wizard, with a reason (audit D-18)."""
        records = records.with_user(user) if user else records
        action = records.action_mark_unpaid()
        self.env[action['res_model']].with_user(user or self.env.user).with_context(action['context']).create(
            {'reason': reason}).action_confirm()

    def _invoice(self, mobilities, amount, reviewed=True, **vals):
        """An invoice for `mobilities`, with its payment already requested (issue #1017) unless `reviewed` is False."""
        invoice = self.env['ems.erasmus.invoice'].create({
            'name': 'F-TEST-1', 'amount': amount, 'concept': 'travel', 'mobility_ids': [(6, 0, mobilities.ids)], **vals})
        if reviewed:
            invoice.action_review()
        return invoice


@tagged('post_install', '-at_install')
class TestErasmusGrant(ErasmusGrantCase):
    """Issue #697 - grants, provision of services, invoices and payments."""

    def test_invoice_list_shows_its_participants_project_or_various(self):
        """Issue #810: a participants' invoice shows their project; Various when they are of several."""
        first, second = self._preparing()
        vet, other = self.env['ems.erasmus.project'].create([
            {'name': '2095-1-ES01-KA121-VET-000000810', 'kind': 'ka121_vet'},
            {'name': '2095-1-ES01-KA121-VET-000000811', 'kind': 'ka121_vet'}])
        invoice = self._invoice(first | second, 100)
        self.assertFalse(invoice.project_label)
        (first | second).project_id = vet
        invoice.invalidate_recordset(['project_label'])
        self.assertEqual(invoice.project_label, '2095-VET')
        second.project_id = other
        invoice.invalidate_recordset(['project_label'])
        self.assertEqual(invoice.project_label, 'Various')

    def test_project_tab_lists_its_participants_invoices_without_changing_figures(self):
        """C34: a participants' invoice shows in its project's tab (the set the figures use); its own
        project stays empty and no figure changes."""
        first, second = self._preparing()
        project = self.env['ems.erasmus.project'].create({'name': '2095-1-ES01-KA121-VET-000000824', 'kind': 'ka121_vet'})
        (first | second).write({'project_id': project.id, 'grant_amount': 1000})
        figures = ['committed_amount', 'paid_amount', 'other_expense_amount', 'available_amount']
        before = project.read(figures)[0]
        invoice = self._invoice(first | second, 620)
        project.invalidate_recordset()
        self.assertFalse(project.invoice_ids)
        self.assertEqual(project.all_invoice_ids, invoice)
        self.assertFalse(invoice.project_id)
        self.assertEqual(project.read(figures)[0], before)

    def test_invoice_is_split_equally_with_the_cents_left_on_the_first_share(self):
        first, second = self._preparing()
        third = self.env['ems.erasmus.mobility']
        invoice = self._invoice(first | second, 1000.01)
        shares = {provision.mobility_id: provision.amount for provision in invoice.provision_ids}
        self.assertEqual(shares, {first: 500.01, second: 500.0})
        self.assertEqual(invoice.unassigned_amount, 0)
        invoice.provision_ids.filtered(lambda provision: provision.mobility_id == second).amount = 400
        self.assertAlmostEqual(invoice.unassigned_amount, 100.0)
        invoice.mobility_ids = first | third
        self.assertEqual(invoice.provision_ids.mobility_id, first, "A change of participants splits it again.")
        self.assertEqual(invoice.provision_ids.amount, 1000.01)

    def test_grant_net_is_the_grant_minus_what_the_centre_pays(self):
        first, second = self._preparing()
        first.grant_amount = 1250
        self._invoice(first | second, 600)
        first.provision_ids = [(0, 0, {'concept': 'other', 'description': 'Equipment', 'amount': 50})]
        self.assertEqual(first.provision_amount, 350)
        self.assertEqual(first.grant_net, 900)

    def test_prefinancing_then_final_payment_absorbs_later_changes(self):
        first, _second = self._preparing()
        first.write({'grant_amount': 2000, 'prefinancing_percent': 80})
        first.action_request_prefinancing()
        self.assertEqual(first.payment_ids.mapped('kind'), ['prefinancing'])
        self.assertEqual(first.payment_ids.amount, 1600)
        with self.assertRaises(UserError):
            first.action_request_prefinancing()
        self._invoice(first, 300)
        first.action_request_final_payment()
        final = first.payment_ids.filtered(lambda payment: payment.kind == 'final')
        self.assertEqual(final.amount, 100, "2000 - 300 paid by the centre - 1600 already requested.")
        with self.assertRaises(UserError):
            first.action_request_final_payment()

    def test_full_prefinancing_is_a_single_payment(self):
        first, _second = self._preparing()
        first.write({'grant_amount': 1300, 'prefinancing_percent': 100})
        first.action_request_prefinancing()
        self.assertEqual(first.payment_ids.kind, 'single')
        self.assertEqual(first.payment_ids.amount, 1300)
        with self.assertRaises(UserError):
            first.action_request_final_payment()

    def test_nothing_to_pay_when_the_centre_pays_everything(self):
        first, _second = self._preparing()
        first.grant_amount = 500
        self._invoice(first, 500)
        with self.assertRaises(UserError):
            first.action_request_prefinancing()

    def test_prefinancing_is_a_percentage(self):
        first, _second = self._preparing()
        with self.assertRaises(ValidationError):
            first.prefinancing_percent = 0
        with self.assertRaises(ValidationError):
            first.prefinancing_percent = 120

    def test_only_the_erasmus_team_requests_payments(self):
        first, _second = self._preparing()
        first.grant_amount = 1000
        with self.assertRaises(AccessError):
            first.with_user(self.secretary_user).action_request_prefinancing()
        first.with_user(self.erasmus_user).action_request_prefinancing()
        self.assertTrue(first.payment_ids)

    def test_secretary_pays_and_a_paid_payment_is_frozen(self):
        first, _second = self._preparing()
        self.student.bank_ids = [(0, 0, {'acc_number': 'ES9121000418450200051332'})]
        first.grant_amount = 1000
        first.action_request_prefinancing()
        payment = first.payment_ids.with_user(self.secretary_user)
        self.assertEqual(payment.bank_account, 'ES91 2100 0418 4502 0005 1332')
        self.assertEqual(payment.partner_id, self.student)
        with self.assertRaises(AccessError):
            first.payment_ids.with_user(self.erasmus_user).action_register_transfer()
        with self.assertRaises(AccessError):
            first.payment_ids.with_user(self.erasmus_user).write({'state': 'paid'})
        self._transfer(first.payment_ids, self.secretary_user)
        self.assertEqual(first.payment_ids.state, 'paid')
        self.assertEqual(first.payment_ids.paid_by_id, self.secretary_user)
        self.assertEqual(first.payment_ids.receipt_ids.mapped('name'), ['receipt.pdf'])
        team_payment = first.payment_ids.with_user(self.erasmus_user)
        with self.assertRaises(UserError):
            team_payment.amount = 1
        with self.assertRaises(UserError):
            team_payment.unlink()
        self._undo(payment)
        self.assertEqual(first.payment_ids.state, 'to_pay')
        team_payment.unlink()
        self.assertFalse(first.payment_ids)

    def test_every_payment_or_invoice_to_pay_is_a_task_for_the_secretary(self):
        """The Secretary (role) gets one task per amount to transfer, in their daily summary of
        pending tasks, until the transfer is registered; undoing it brings the task back."""
        # The Secretary role comes from managing the top-level Secretary department (one per centre).
        secretary = self.env['hr.employee'].create({'name': 'Test Secretary', 'user_id': self.secretary_user.id,
                                                    'employee_type': 'teacher'})
        department = self.env['hr.department'].search([('top_level_role', '=', 'secretary')], limit=1)
        if department:
            department.manager_id = secretary
        else:
            self.env['hr.department'].create({'name': 'Test Secretary Department', 'is_top_level': True,
                                              'top_level_area': 'asp', 'top_level_role': 'secretary',
                                              'manager_id': secretary.id})
        self.assertIn(self.env.ref('ems.role_secretary'), secretary.role_ids)
        first, second = self._preparing()
        first.grant_amount = 1000
        first.action_request_prefinancing()
        payment = first.payment_ids
        invoice = self._invoice(first | second, 300)
        for record in (payment, invoice):
            self.assertEqual(record.activity_ids.user_id, self.secretary_user)
        self.assertIn(first.partner_id.name, payment.activity_ids.summary)
        self._transfer(payment, self.secretary_user)
        self._transfer(invoice, self.secretary_user)
        self.assertFalse(payment.activity_ids | invoice.activity_ids)
        self._undo(payment, self.secretary_user)
        self.assertEqual(payment.activity_ids.user_id, self.secretary_user)

    def test_one_transfer_pays_several_payments_with_one_receipt(self):
        first, second = self._preparing()
        (first | second).write({'grant_amount': 1000, 'prefinancing_percent': 100})
        (first | second).action_request_prefinancing()
        payments = (first | second).payment_ids
        self._transfer(payments, self.secretary_user)
        self.assertEqual(set(payments.mapped('state')), {'paid'})
        self.assertEqual(len(payments.receipt_ids), 1, "The receipt is shared, not copied.")
        self.assertEqual(payments.with_user(self.erasmus_user).receipt_ids.raw, PDF,
                         "The Erasmus team reads the receipt too.")

    def test_secretary_pays_an_invoice_and_then_it_cannot_be_deleted(self):
        first, second = self._preparing()
        invoice = self._invoice(first | second, 900)
        with self.assertRaises(AccessError):
            invoice.with_user(self.erasmus_user).write({'state': 'paid'})
        self._transfer(invoice, self.secretary_user)
        self.assertEqual(invoice.state, 'paid')
        self.assertTrue(invoice.receipt_ids)
        with self.assertRaises(UserError):
            invoice.with_user(self.erasmus_user).unlink()

    def test_secretary_enters_the_services_paid_by_the_centre(self):
        """Issue #791 (11.11): the Secretary also enters them, whoever the invoice reaches first, so the
        participants' grants are always reduced; never deletes one."""
        first, second = self._preparing()
        invoice = self.env['ems.erasmus.invoice'].with_user(self.secretary_user).create({
            'name': 'F-SECRETARY-1', 'amount': 300, 'mobility_ids': [(6, 0, (first | second).ids)]})
        self.assertEqual(invoice.provision_ids.partner_id, self.student | self.second)
        invoice.amount = 400
        self.assertEqual(sum(invoice.provision_ids.mapped('amount')), 400, "Split again.")
        with self.assertRaises(AccessError):
            invoice.unlink()

    def test_team_creates_host_entities_and_their_tutors_but_no_other_contact(self):
        Partner = self.env['res.partner'].with_user(self.erasmus_user)
        host = Partner.create({'name': 'Test Host GmbH', 'is_company': True, 'is_erasmus_host': True})
        tutor = Partner.create({'name': 'Test Tutor', 'parent_id': host.id, 'email': 'tutor@example.com'})
        host.city = 'Reutlingen'
        with self.assertRaises(AccessError):
            Partner.create({'name': 'Not a host', 'is_company': True})
        with self.assertRaises(AccessError):
            self.student.with_user(self.erasmus_user).city = 'Elsewhere'
        first, _second = self._preparing()
        with Form(first.with_user(self.erasmus_user)) as form:
            form.host_partner_id = host
            self.assertEqual(form.host_contact_id, tutor, "The host entity's only contact is the tutor.")
        self.assertEqual(first.host_contact_email, 'tutor@example.com')

    def test_the_team_sees_a_host_entitys_details_but_never_a_students(self):
        """Issue #777 (13.3): the contact form's details block (address, country, website, OID) is
        hidden from whoever is not admin, Secretary, Head of Studies or tutor; the Erasmus team
        sees it on host entities and their tutors only."""
        Partner = self.env['res.partner'].with_user(self.erasmus_user)
        host = Partner.create({'name': 'Test Host Details', 'is_company': True, 'is_erasmus_host': True})
        tutor = Partner.create({'name': 'Test Details Tutor', 'parent_id': host.id})
        self.assertTrue(host.can_edit_erasmus_host)
        self.assertTrue(tutor.can_edit_erasmus_host, "The host entity's tutors too.")
        self.assertFalse(self.student.with_user(self.erasmus_user).can_edit_erasmus_host)
        self.assertFalse(host.with_user(self.teacher_user).can_edit_erasmus_host, "Only the Erasmus team.")
        host.write({'street': 'Hauptstrasse 1', 'erasmus_oid': 'E10150031'})
        self.assertEqual(host.erasmus_oid, 'E10150031')

    def test_secretary_changes_only_the_concept_of_a_split_invoice(self):
        """Issue #1047: the shares follow the invoice, whoever edits it; the amounts stay as they were."""
        first, second = self._preparing()
        invoice = self._invoice(first | second, 301)
        shares = invoice.provision_ids.mapped('amount')
        invoice.with_user(self.secretary_user).write({'concept': 'accommodation', 'description': 'Hotel'})
        self.assertEqual(set(invoice.provision_ids.mapped(lambda share: (share.concept, share.description))),
                         {('accommodation', 'Hotel')})
        self.assertEqual(invoice.provision_ids.mapped('amount'), shares)
        with self.assertRaises(AccessError):
            invoice.provision_ids.with_user(self.secretary_user).write({'amount': 1})

    def test_an_invoice_is_for_a_group_mobility_or_for_participants_never_both(self):
        """Issue #777 (11.2): a group's invoice is split among the group's participants, a
        participants' invoice into shares of their grants: both at once would count it twice. A
        group's invoice has nothing left to assign."""
        first, _second = self._preparing()
        group = self.env['ems.erasmus.group.mobility'].create({
            'name': 'Test invoice group', 'project_id': self.env['ems.erasmus.project'].create(
                {'name': 'TEST-INVOICE-GROUP', 'kind': 'ka121_vet'}).id})
        invoice = self.env['ems.erasmus.invoice'].create({
            'name': 'F-TEST-GROUP', 'amount': 900, 'concept': 'travel', 'group_mobility_id': group.id})
        self.assertEqual(invoice.unassigned_amount, 0, "A group's invoice is never shown as not assigned.")
        with self.assertRaises(ValidationError):
            invoice.mobility_ids = first
        participants = self._invoice(first, 300)
        self.assertEqual(participants.unassigned_amount, 0)
        with self.assertRaises(ValidationError):
            participants.group_mobility_id = group


@tagged('post_install', '-at_install')
class TestPortalErasmusGrant(HttpCase, ErasmusGrantCase):
    """Issue #697 - the participant reads their grant on the portal."""

    def test_portal_shows_the_grant_what_the_centre_pays_and_the_payments(self):
        first, second = self._preparing()
        first.grant_amount = 1250
        self._invoice(first | second, 800, description='Flights to Larnaca')
        first.action_request_prefinancing()
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': self.student.name, 'login': 'test_erasmus_grant_student', 'password': 'test_erasmus_grant_student',
            'partner_id': self.student.id, 'lang': 'en_US',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self.authenticate('test_erasmus_grant_student', 'test_erasmus_grant_student')
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('o_ems_erasmus_grant', page)
        self.assertIn('Flights to Larnaca', page)
        self.assertIn('850.00', page, "1250 minus a 400 share of the flights.")
        self.assertIn('Prefinancing', page)
