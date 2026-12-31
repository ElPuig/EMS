from datetime import date

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, TransactionCase, new_test_user, tagged

from .common import create_role_user, mock_outgoing_email
from .test_student_benefit_access import StudentDetailFixtures

READER_ROLES = ('head_of_studies', 'director', 'academic_admin', 'secretary', 'secretary_admin')
OTHER_ROLES = ('teacher', 'coexistence', 'coexistence_admin', 'orientation', 'orientation_admin', 'tac', 'tac_admin')


class EnrollmentInvoiceFixtures(StudentDetailFixtures):
    """A paid enrollment of a student, on top of their tutor's branch."""

    @classmethod
    def _setup_invoice_fixtures(cls):
        cls._setup_student_detail_fixtures()
        mock_outgoing_email(cls)
        cls.course = cls.env['ems.course'].search([('is_enrollment_default', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2099, 'end': 2100, 'is_enrollment_default': True})
        fee = cls.env['product.product'].create({
            'name': 'Fee 544', 'type': 'service', 'invoice_policy': 'order', 'list_price': 100})
        # The payment notice is written in the student's language, which the tours read.
        cls.students.lang = 'en_US'
        # The second one stays unpaid.
        cls.order, cls.unpaid_order = cls.env['sale.order'].create([{
            'partner_id': student.id, 'ems_study_id': cls.group.study_id.id, 'ems_course_id': cls.course.id,
            'order_line': [Command.create({'product_id': fee.id})],
        } for student in (cls.student, cls.plain_student)])
        (cls.order | cls.unpaid_order).write({'state': 'sale'})
        cls.invoice = cls.order._ems_generate_enrollment_invoice()
        cls.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=cls.invoice.ids,
        ).create({'payment_date': date.today()})._create_payments()
        subtype = cls.env.ref('ems.mt_enrollment_payment')
        cls.payment_message = cls.order.message_ids.filtered(lambda message: message.subtype_id == subtype)


class TestEnrollmentInvoiceAccess(EnrollmentInvoiceFixtures, TransactionCase):
    """Issue #544: the enrollment invoices are for the secretary's office, the Head of Studies (Deputy
    and Director included), the administrator and, on the portal, the family. No other role reads
    them, not even the student's own tutor, neither directly nor through the enrollment."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_invoice_fixtures()
        cls.attachment = cls.env['ir.attachment'].create({
            'name': 'invoice.pdf', 'raw': b'%PDF-1.4', 'res_model': 'account.move', 'res_id': cls.invoice.id})
        cls.users = {
            role: create_role_user(cls, role, f'test_invoice_{role}', email=f'test_invoice_{role}@example.com')
            for role in READER_ROLES + OTHER_ROLES}
        cls.readers = [cls.users[role] for role in READER_ROLES]
        cls.enrollment_readers = [
            cls.tutor_user, cls.department_chief, cls.users['orientation'], cls.users['coexistence']]
        cls.others = [cls.tutor_user, cls.department_chief, cls.other_tutor] + [cls.users[role] for role in OTHER_ROLES]

    def _assert_refused(self, user, attempt):
        self.env.flush_all()
        self.env.invalidate_all()
        with self.assertRaises(AccessError, msg=user.login):
            attempt()

    def test_readers_read_the_invoice(self):
        self.assertTrue(self.payment_message)
        for user in self.readers:
            self.env.invalidate_all()
            self.assertTrue(self.invoice.with_user(user).read(['amount_total']), user.login)
            self.assertTrue(self.invoice.invoice_line_ids.with_user(user).read(['name', 'balance']), user.login)
            order = self.order.with_user(user)
            self.assertEqual(order.invoice_ids, self.invoice, user.login)
            self.assertEqual(order.amount_invoiced, self.invoice.amount_total, user.login)
            self.assertIn('action_view_invoice', order.get_view(view_type='form')['arch'], user.login)
            self.assertIn(self.payment_message, order.message_ids, user.login)

    def test_two_roles_add_up(self):
        for role in ('head_of_studies', 'secretary'):
            both = create_role_user(self, 'tutor', f'test_invoice_tutor_{role}')
            both.groups_id = [Command.link(self.env.ref(f'ems.group_{role}').id)]
            self.assertTrue(self.invoice.with_user(both).read(['amount_total']), role)

    def test_nobody_else_reads_the_invoice(self):
        for user in self.others:
            env = self.env(user=user)
            for attempt in (
                    lambda: env['account.move'].browse(self.invoice.id).read(['amount_total']),
                    lambda: env['account.move'].search([], limit=1),
                    lambda: env['account.move.line'].search([], limit=1),
                    lambda: env['account.move.line'].read_group([], ['balance'], ['partner_id']),
                    lambda: env['account.payment'].search([], limit=1),
                    lambda: env['account.invoice.report'].search([], limit=1),
                    lambda: env['res.partner'].search([('invoice_ids.amount_total', '>', 0)]),
                    lambda: env['ir.actions.report']._render_qweb_html('account.report_invoice', self.invoice.ids),
                    lambda: env['ir.attachment'].browse(self.attachment.id).read(['raw'])):
                self._assert_refused(user, attempt)
            self.assertFalse(env['mail.message'].search(
                [('model', '=', 'account.move'), ('res_id', '=', self.invoice.id)]), user.login)

    def test_nobody_else_reads_it_through_the_enrollment(self):
        """These do read the enrollment itself."""
        for user in self.enrollment_readers:
            order = self.order.with_user(user)
            self.assertTrue(order.read(['name', 'amount_total']), user.login)
            for attempt in (
                    lambda: order.read(['invoice_ids']),
                    lambda: order.read(['invoice_count']),
                    lambda: order.read(['amount_invoiced']),
                    lambda: order.read(['amount_to_invoice']),
                    lambda: order.order_line.read(['amount_invoiced']),
                    lambda: order.order_line.read(['untaxed_amount_invoiced']),
                    lambda: order.search([('invoice_ids.amount_total', '>', 0)]),
                    lambda: order.search([('order_line.invoice_lines.name', 'ilike', 'fee')]),
                    lambda: order.search([('order_line.untaxed_amount_invoiced', '>', 0)]),
                    lambda: order.export_data(['name', 'invoice_ids/amount_total']),
                    lambda: order.action_view_invoice()):
                self._assert_refused(user, attempt)
            self.assertNotIn('invoice_count', order.get_view(view_type='form')['arch'], user.login)

    def test_payment_messages_are_hidden_on_the_enrollment(self):
        note = self.order.message_post(body='Ordinary note')
        for user in self.enrollment_readers:
            self.env.invalidate_all()
            messages = self.order.with_user(user).message_ids
            self.assertIn(note, messages, user.login)
            self.assertNotIn(self.payment_message, messages, user.login)
            self._assert_refused(user, lambda: self.payment_message.with_user(user).read(['body']))

    def test_the_family_keeps_the_payment_message(self):
        portal = new_test_user(self.env, 'test_invoice_portal', groups='base.group_portal', partner_id=self.student.id)
        self.order.message_subscribe(partner_ids=self.student.ids)
        self.env.invalidate_all()
        self.assertIn(self.payment_message, self.env['mail.message'].with_user(portal).search(
            self.order._ems_portal_message_domain()))
        self.assertTrue(self.order.with_user(portal)._ems_portal_installments()[0]['paid'])

    def test_who_reapplies_the_benefits(self):
        """The action cancels the invoice as superuser, so it checks who runs it."""
        unpaid = self.unpaid_order
        invoice = unpaid._ems_generate_enrollment_invoice()
        for user in (self.tutor_user, self.users['head_of_studies'], self.users['orientation']):
            self._assert_refused(user, lambda: unpaid.with_user(user).action_ems_reapply_benefits())
        self.assertEqual(invoice.state, 'posted')
        unpaid.with_user(self.users['secretary']).action_ems_reapply_benefits()
        self.assertEqual(invoice.state, 'cancel')

    def test_the_invoice_is_not_repeated_for_who_cannot_see_it(self):
        self.assertEqual(self.order.with_user(self.tutor_user)._ems_generate_enrollment_invoice(), self.invoice)


@tagged('post_install', '-at_install')
class TestEnrollmentInvoiceTour(EnrollmentInvoiceFixtures, HttpCase):
    """The enrollment form opens for the student's tutor, without the invoice or its payments."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_invoice_fixtures()
        cls.secretary = create_role_user(cls, 'secretary', 'test_invoice_tour_secretary')
        cls.url = f'/odoo/action-ems.action_ems_enrollments/{cls.order.id}'

    def test_tutor_tour(self):
        self.start_tour(self.url, 'ems_enrollment_invoice_hidden', login=self.tutor_user.login)

    def test_secretary_tour(self):
        self.start_tour(self.url, 'ems_enrollment_invoice_visible', login=self.secretary.login)
