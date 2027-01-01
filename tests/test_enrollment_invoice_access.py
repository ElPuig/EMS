import importlib.util
from datetime import date

from lxml import etree
from markupsafe import Markup

from odoo import Command
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import AccessError
from odoo.http import Request
from odoo.tests import Form, HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools.misc import file_path

from .common import create_role_user, mock_outgoing_email, next_student_id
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
        cls.paid_fee = fee = cls.env['product.product'].create({
            'name': 'Fee 544', 'type': 'service', 'invoice_policy': 'order', 'list_price': 100, 'taxes_id': False,
            'is_generic': True})
        cls.module = cls.env['ems.subject'].create({
            'code': 'SBAMOD', 'acronym': 'SBAM', 'name': 'Module 544',
            'study_ids': [Command.set(cls.group.study_id.ids)]}).product_id
        # The payment notice is written in the student's language, which the tours read.
        cls.students.lang = 'en_US'
        # The second one stays unpaid.
        cls.order, cls.unpaid_order = cls.env['sale.order'].create([{
            'partner_id': student.id, 'ems_study_id': cls.group.study_id.id, 'ems_course_id': cls.course.id,
            'order_line': [Command.create({'product_id': product.id}) for product in (fee, cls.module)],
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
        # Who reads the enrollment of this student without reading what it costs.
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
            self.assertTrue(order.read(['name', 'state']), user.login)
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


class TestEnrollmentPriceAccess(EnrollmentInvoiceFixtures, TransactionCase):
    """Issue #544: what an enrollment costs, whether it was invoiced and whether the AMPA fee is paid
    are for whoever reads the invoices. A tutor still prepares the enrollment, which gets its prices."""

    ORDER_FIELDS = (
        'amount_total', 'amount_untaxed', 'amount_tax', 'amount_undiscounted', 'amount_paid', 'tax_totals',
        'partner_credit_warning', 'invoice_status', 'invoice_count', 'invoice_ids', 'ems_has_fees', 'ems_fee_amount',
        'ems_non_fee_amount', 'ems_first_installment', 'ems_second_installment', 'ems_ampa_paid',
        'payment_term_id', 'ems_payment_method', 'transaction_ids', 'authorized_transaction_ids')
    LINE_FIELDS = (
        'price_unit', 'technical_price_unit', 'discount', 'price_subtotal', 'price_tax', 'price_total',
        'price_reduce_taxexcl', 'price_reduce_taxinc', 'pricelist_item_id', 'tax_id', 'qty_invoiced',
        'qty_invoiced_posted', 'qty_to_invoice', 'invoice_status', 'invoice_lines')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_invoice_fixtures()
        cls.env.flush_all()
        cls.users = {
            role: create_role_user(cls, role, f'test_price_{role}', email=f'test_price_{role}@example.com')
            for role in READER_ROLES + ('orientation', 'coexistence')}
        cls.readers = [cls.users[role] for role in READER_ROLES]
        cls.others = [cls.tutor_user, cls.department_chief, cls.users['orientation'], cls.users['coexistence']]
        cls.subject = cls.env['ems.subject'].create({
            'code': 'SBASUB', 'acronym': 'SBA1', 'name': 'Subject 544', 'study_ids': [Command.set(cls.group.study_id.ids)]})
        cls.fee = cls.env['product.template'].create({
            'name': 'Enrollment fee 544', 'type': 'service', 'invoice_policy': 'order', 'is_generic': True,
            'ems_is_enrollment_fee': True, 'list_price': 400, 'ems_subject_unit_cost': 120, 'taxes_id': False}).product_variant_id
        cls.ampa = cls.env.ref('ems.product_generic_ampa').product_variant_id
        cls.template = cls.env['sale.order.template'].create({
            'name': 'Template 544', 'ems_study_id': cls.group.study_id.id, 'study_year': 1,
            'sale_order_template_line_ids': [
                Command.create({'product_id': product.id, 'product_uom_qty': 1})
                for product in (cls.subject.product_id, cls.fee)]})

    def _assert_refused(self, user, attempt, what):
        self.env.flush_all()
        self.env.invalidate_all()
        with self.assertRaises(AccessError, msg=(user.login, what)):
            attempt()

    def test_readers_read_the_prices(self):
        for user in self.readers:
            self.env.flush_all()
            self.env.invalidate_all()
            order = self.order.with_user(user)
            self.assertEqual(order.read(['amount_total'])[0]['amount_total'], self.order.amount_total, user.login)
            self.assertTrue(order.read(self.ORDER_FIELDS), user.login)
            self.assertTrue(order.order_line.read(self.LINE_FIELDS), user.login)
            self.assertIn('tax_totals', order.get_view(view_type='form')['arch'], user.login)
            self.assertIn('amount_total', order.get_view(
                self.env.ref('ems.view_ems_enrollments_list').id, 'list')['arch'], user.login)
            self.assertTrue(order.search([('amount_total', '>', 0), ('id', '=', order.id)]), user.login)

    def test_nobody_else_reads_them(self):
        for user in self.others:
            module_line = self.order.order_line.filtered(lambda line: line.product_id == self.module)
            for records, names in ((self.order, self.ORDER_FIELDS), (module_line, self.LINE_FIELDS)):
                records = records.with_user(user)
                self.assertFalse(set(names) & set(records.fields_get()), user.login)
                for name in names:
                    self._assert_refused(user, lambda: records.read([name]), name)
                    self._assert_refused(user, lambda: records.web_read({name: {}}), name)
                    self._assert_refused(user, lambda: records.export_data([name]), name)

    def test_nobody_else_searches_sorts_or_groups_by_them(self):
        for user in self.others:
            module_line = self.order.order_line.filtered(lambda line: line.product_id == self.module)
            for records, names in ((self.order, self.ORDER_FIELDS), (module_line, self.LINE_FIELDS)):
                records = records.with_user(user)
                for name in names:
                    field = records._fields[name]
                    if not (field.store or field.search):
                        continue
                    self._assert_refused(user, lambda: records.search([(name, '!=', False)]), name)
                    if field.store:
                        self._assert_refused(user, lambda: records.read_group([], ['__count'], [name]), name)
                    if field.store and field.type != 'many2many':
                        self._assert_refused(user, lambda: records.search([], order=name), name)
                    if field.type in ('float', 'monetary'):
                        self._assert_refused(user, lambda: records.read_group([], [f'{name}:sum'], []), name)
            partners = self.env['res.partner'].with_user(user)
            for domain in ([('sale_order_ids.amount_total', '>', 0)], [('sale_order_ids.ems_ampa_paid', '=', True)],
                           [('sale_order_ids.order_line.invoice_lines', '!=', False)],
                           [('sale_order_ids.invoice_ids', '!=', False)],
                           [('sale_order_ids', 'any', [('order_line', 'any', [('tax_id', '!=', False)])])]):
                self._assert_refused(user, lambda: partners.search(domain), domain)
            orders = self.order.with_user(user)
            self.assertIn(self.order, orders.search([('order_line.name', 'ilike', 'Module 544')]))

    def test_nobody_else_gets_them_in_a_view(self):
        names = set(self.ORDER_FIELDS + self.LINE_FIELDS)
        for user in self.others:
            Order = self.env['sale.order'].with_user(user)
            views = Order.get_views([
                (self.env.ref('ems.view_ems_enrollments_list').id, 'list'),
                (self.env.ref('ems.view_ems_enrollments_kanban').id, 'kanban'),
                (self.env.ref('ems.view_ems_enrollments_form').id, 'form'), (False, 'form'), (False, 'search')])
            for view_type, view in views['views'].items():
                arch = etree.fromstring(view['arch'])
                shown = {node.get('name') for node in arch.iter('field')} & names
                self.assertFalse(shown, (user.login, view_type))
                filters = [node.get('domain', '') + node.get('context', '') for node in arch.iter('filter')]
                self.assertFalse([text for text in filters if any(f"'{name}'" in text for name in names)], view_type)
            for model, data in views['models'].items():
                if model in ('sale.order', 'sale.order.line'):
                    self.assertFalse(names & set(data['fields']), (user.login, model))

    def test_unsaved_form_values_do_not_carry_them(self):
        """An onchange answers with the fields it is asked for."""
        for user in self.others:
            self.env.flush_all()
            self.env.invalidate_all()
            order = self.order.with_user(user)
            values = order.onchange({}, [], {
                'name': {}, 'amount_total': {}, 'ems_first_installment': {}, 'ems_ampa_paid': {},
                'order_line': {'fields': {'name': {}, 'price_unit': {}, 'discount': {}}}})['value']
            self.assertFalse({'amount_total', 'ems_first_installment', 'ems_ampa_paid'} & set(values), user.login)
            self.assertNotIn('price_unit', str(values), user.login)
            partner = self.student.with_user(user)
            values = partner.onchange({}, [], {'ems_ampa_member': {}, 'sale_order_ids': {'fields': {'amount_total': {}}}})
            self.assertNotIn('ems_ampa_member', values['value'], user.login)
            self.assertNotIn('amount_total', str(values), user.login)
        values = self.order.with_user(self.users['secretary']).onchange({}, [], {'amount_total': {}})['value']
        self.assertIn('amount_total', values)

    def test_the_printed_enrollment(self):
        """The same document, without the amounts for whoever does not see them."""
        self.order.payment_term_id = self.env['account.payment.term'].create({'name': 'Payment term 544'})
        self.env.flush_all()
        for user, shown in [(user, True) for user in self.readers] + [(user, False) for user in self.others]:
            self.env.invalidate_all()
            html = self.env['ir.actions.report'].with_user(user)._render_qweb_html(
                'ems.report_enrollment', self.order.ids)[0].decode()
            self.assertIn('Module 544', html, user.login)
            self.assertEqual('Fee 544' in html, shown, user.login)
            self.assertEqual('Payment term 544' in html, shown, user.login)
            self.assertEqual('100.00' in html, shown, user.login)
            self.assertEqual('Total' in html, shown, user.login)

    def test_the_price_history_is_not_in_the_messages(self):
        """Odoo tracks the total of an enrollment already sent."""
        order = self.env['sale.order'].create({
            'partner_id': self.other_student().id, 'ems_study_id': self.group.study_id.id,
            'ems_course_id': self.course.id, 'order_line': [Command.create({'product_id': self.ampa.id})]})
        order.state = 'sent'
        self.env.flush_all()
        self.env.cr.precommit.run()
        order.order_line = [Command.create({'product_id': self.fee.id}), Command.create({'product_id': self.subject.product_id.id})]
        self.env.flush_all()
        self.env.cr.precommit.run()
        tracked = order.message_ids.sudo().tracking_value_ids.filtered(lambda value: value.field_id.name == 'amount_total')
        self.assertTrue(tracked)
        for user, shown in ((self.users['secretary'], True), (self.tutor_user, False)):
            formatted = Store(tracked.mail_message_id.with_user(user), for_current_user=True).get_result()
            self.assertEqual(
                'Total' in str([message['trackingValues'] for message in formatted['mail.message']]), shown, user.login)

    def other_student(self):
        return self.env['res.partner'].create({
            'name': 'Other 544', 'contact_type': 'student', 'student_id': next_student_id(), 'lang': 'en_US',
            'birth_date': '2008-01-01',
            'main_group_id': self.group.id, 'study_id': self.group.study_id.id})

    def test_staff_emails_do_not_carry_the_price(self):
        """Odoo puts the total in the header of the emails about an order, when they carry one."""
        self.order.partner_id.email = 'family544@example.com'
        for partner, shown in ((self.tutor_user.partner_id, False), (self.order.partner_id, True)):
            mails = self.env['mail.mail'].search([])
            self.order.with_user(self.users['secretary']).with_context(
                mail_notify_force_send=False, email_notification_force_header=True,
            ).message_post(body='Have a look', subtype_xmlid='mail.mt_comment', partner_ids=partner.ids)
            bodies = self.env['mail.mail'].search([('id', 'not in', mails.ids)]).filtered(
                lambda mail: partner in mail.recipient_ids).mapped('body_html')
            self.assertEqual(len(bodies), 1)
            self.assertIn(self.order.name, bodies[0])
            self.assertEqual('100.00' in bodies[0], shown, partner.name)

    def test_the_portal_link_is_for_price_readers(self):
        self.order.sudo()._portal_ensure_token()
        self.assertTrue(self.order.with_user(self.users['head_of_studies']).get_portal_url())
        order = self.order.with_user(self.tutor_user)
        self._assert_refused(self.tutor_user, lambda: order.read(['access_token']), 'reading the token')
        self._assert_refused(self.tutor_user, order.get_portal_url, 'asking for the link')
        # Their message to the family still goes out.
        draft = self.env['sale.order'].create({
            'partner_id': self.other_student().id, 'ems_study_id': self.group.study_id.id, 'ems_course_id': self.course.id})
        draft.partner_id.email = 'other544@example.com'
        self.tutor_user.partner_id.email = 'tutor544@example.com'
        message = draft.with_user(self.tutor_user).message_post(
            body='Have a look', subtype_xmlid='mail.mt_comment', message_type='comment', partner_ids=draft.partner_id.ids)
        self.assertEqual(message.notified_partner_ids, draft.partner_id)

    def test_messages_naming_the_invoice(self):
        """The benefits applied again, or a line changed once confirmed, say what was invoiced."""
        unpaid = self.unpaid_order
        unpaid._ems_generate_enrollment_invoice()
        unpaid.action_ems_reapply_benefits()
        unpaid.order_line.product_uom_qty = 0
        self.env.flush_all()
        self.env.invalidate_all()
        messages = unpaid.message_ids
        for text in ('Benefits re-applied', 'Invoiced Quantity'):
            message = messages.filtered(lambda message: text in message.body)
            self.assertTrue(message, text)
            for user, shown in ((self.users['head_of_studies'], True), (self.tutor_user, False)):
                self.env.invalidate_all()
                self.assertEqual(message in unpaid.with_user(user).message_ids, shown, (text, user.login))

    def test_notes_already_written_are_moved(self):
        """The notes naming the invoice written before they had a subtype, in any language."""
        note = self.env.ref('mail.mt_note')
        bodies = ['Benefits re-applied by X', 'Beneficios reaplicados por X', 'Quantitat facturada: 1.0', 'Call the family']
        messages = self.env['mail.message'].concat(*(
            self.order.message_post(body=body, subtype_xmlid='mail.mt_note') for body in bodies))
        quotation = self.env['sale.order'].create({'partner_id': self.env['res.partner'].create({'name': 'Customer 544'}).id})
        unrelated = quotation.message_post(body='Invoiced Quantity: 1.0', subtype_xmlid='mail.mt_note')
        self.env.flush_all()
        self._migration()._move_invoice_notes(self.env)
        self.env.invalidate_all()
        self.assertEqual(
            messages.mapped('subtype_id'), self.env.ref('ems.mt_enrollment_invoice') | note)
        self.assertEqual(messages.filtered(lambda message: message.subtype_id == note), messages[-1])
        self.assertEqual(unrelated.subtype_id, note)

    def test_comments_already_written_are_moved(self):
        """The families' comments marking a fee, written before they were told apart."""
        comment, payment = self.env.ref('mail.mt_comment'), self.env.ref('ems.mt_enrollment_payment')
        fee, module, free = (self.order.message_post(body=Markup(body), subtype_xmlid='mail.mt_comment') for body in (
            '<b>Marked items:</b><ul><li>Fee 544 - Bonification 50%</li></ul>',
            '<b>Marked items:</b><ul><li>Module 544</li></ul>', 'Fee 544'))
        self.env.flush_all()
        self._migration()._move_fee_comments(self.env)
        self.env.invalidate_all()
        self.assertEqual([message.subtype_id for message in (fee, module, free)], [payment, comment, comment])

    def _migration(self):
        path = file_path('ems/migrations/18.0.0.61.1/post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_migration_61_1_notes', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        return migration

    def test_the_catalog_shows_no_price(self):
        for user, price in ((self.users['secretary'], 100), (self.tutor_user, 0)):
            order = self.order.with_user(user)
            line = self.order.order_line.filtered(lambda line: line.price_unit if price else line.product_id == self.module)
            self.assertEqual(line.with_user(user)._get_product_catalog_lines_data()['price'], price, user.login)
            self.assertEqual(
                self.paid_fee in self.env['product.product'].search(order._get_product_catalog_domain()), bool(price), user.login)
            self.assertEqual(
                bool(order.action_add_from_catalog()['context']['product_catalog_currency_id']), bool(price), user.login)

    def test_a_tutor_prepares_an_enrollment_with_its_prices(self):
        """Proposal, edition and removal: the tutor sees no amount, and everything is priced."""
        student = self.other_student()
        self.env['ems.student.benefit'].create({
            'student_id': student.id, 'benefit_type': 'scholarship',
            'document': self.benefit.document, 'document_name': 'test.pdf'})
        self.assertEqual(student.benefit_status, 'bonification')
        self.env.flush_all()
        self.env.invalidate_all()
        wizard = Form(self.env['ems.enrollment_proposal_wizard'].with_user(self.tutor_user).with_context(
            active_ids=student.ids))
        wizard.template_id = self.template
        wizard.save().action_create_enrollments()
        order = self.env['sale.order'].with_user(self.tutor_user).search([('partner_id', '=', student.id)])
        self.assertEqual(order.order_line.product_id, self.subject.product_id)
        self.assertEqual(order.sudo().order_line.filtered('discount').name.count('50%'), 1)
        prices = order.sudo().order_line.sorted('price_unit').mapped(lambda line: (line.price_unit, line.discount))
        self.assertEqual(prices, [(0, 0), (120, 50)])
        self.assertEqual((order.sudo().amount_total, order.sudo().ems_fee_amount), (60, 60))

        self.env.invalidate_all()
        with Form(order, 'ems.view_ems_enrollments_form') as form:
            self.assertNotIn('amount_total', form._view['fields'])
            form.shift = 'morning'
            with form.order_line.new() as line:
                line.product_id = self.module
        # The CFGS fee counts the new module, in the same request that saved it.
        self.assertEqual(order.sudo().amount_total, 120)
        self.assertEqual(order.order_line.product_id, self.subject.product_id | self.module)
        self.assertEqual(len(order.sudo().order_line), 3)
        self.env.invalidate_all()
        order.order_line.filtered(lambda line: line.product_id == self.module).unlink()
        self.assertEqual(order.sudo().amount_total, 60)
        self._assert_refused(self.tutor_user, lambda: order.order_line.write({'price_unit': 1}), 'writing a price')

        # What a tutor could already do with a draft of their own.
        order.action_confirm()
        invoice = order.sudo()._ems_enrollment_invoice()
        self.assertEqual(invoice.amount_total, 60)
        self.env.invalidate_all()
        self.assertTrue(order.web_read({name: {} for name in order.get_views([(False, 'form')])['models']['sale.order']['fields']}))

    def test_a_tutor_discards_a_draft(self):
        order = self.env['sale.order'].with_user(self.tutor_user).create({
            'partner_id': self.other_student().id, 'ems_study_id': self.group.study_id.id, 'ems_course_id': self.course.id,
            'order_line': [Command.create({'product_id': self.subject.product_id.id})]})
        order.sudo().order_line = [Command.create({'product_id': self.fee.id})]
        self.env.flush_all()
        self.env.invalidate_all()
        order.action_cancel()
        self.assertEqual(order.state, 'cancel')
        # And starts again from it: priced like a new one.
        self.env.flush_all()
        self.env.invalidate_all()
        again = order.copy()
        self.assertEqual(again.order_line.product_id, self.subject.product_id)
        self.assertEqual(again.sudo().order_line.product_id, self.subject.product_id | self.fee)
        self.assertEqual(again.sudo().amount_total, order.sudo().amount_total)

    def test_a_tutor_sets_no_price(self):
        """What the form does not offer, the server does not take."""
        vals = {
            'partner_id': self.other_student().id, 'ems_study_id': self.group.study_id.id, 'ems_course_id': self.course.id,
            'order_line': [Command.create({'product_id': self.module.id, 'price_unit': 1, 'discount': 100})]}
        Order = self.env['sale.order'].with_user(self.tutor_user)
        self._assert_refused(self.tutor_user, lambda: Order.create(vals), 'creating with a price')

    def test_the_family_keeps_its_prices(self):
        portal = new_test_user(self.env, 'test_price_portal', groups='base.group_portal', partner_id=self.student.id)
        self.order.message_subscribe(partner_ids=self.student.ids)
        self.env.invalidate_all()
        order = self.order.with_user(portal)
        self.assertEqual(order.amount_total, 100)
        self.assertEqual(order.ems_first_installment, 100)
        self.assertEqual(order.order_line.mapped('price_unit'), [100, 0])
        self.assertIn(self.paid_fee, order.order_line.product_id)

    def test_nobody_else_knows_of_the_fee_lines(self):
        """The lines of the fees: that there is no AMPA line already tells that it is not paid."""
        self.order.order_line = [Command.create({'product_id': self.ampa.id})]
        fees = self.order.order_line.filtered('product_id.is_generic')
        modules = self.order.order_line - fees
        self.assertEqual(len(fees), 2)
        for user in self.readers:
            self.env.flush_all()
            self.env.invalidate_all()
            self.assertEqual(self.order.with_user(user).order_line, modules | fees, user.login)
        for user in self.others:
            self.env.flush_all()
            self.env.invalidate_all()
            order = self.order.with_user(user)
            self.assertEqual(order.read(['order_line'])[0]['order_line'], modules.ids, user.login)
            read = order.web_read({'order_line': {'fields': {'product_id': {'fields': {'display_name': {}}}}}})
            self.assertEqual([line['id'] for line in read[0]['order_line']], modules.ids, user.login)
            self.assertEqual(order.mapped('order_line'), modules, user.login)
            self.assertFalse(order.env['sale.order.line'].search([('id', 'in', fees.ids)]), user.login)
            self.assertNotIn(self.ampa.product_tmpl_id, order.ems_existing_product_ids, user.login)
            self.assertNotIn('AMPA', str(order.export_data(['order_line/name', 'order_line/product_id/name'])), user.login)
            self.assertNotIn('AMPA', str(order.onchange({}, [], {'order_line': {'fields': {'name': {}}}})), user.login)
            for domain in ([('order_line', 'in', fees.ids)], [('order_line', '=', fees[0].id)],
                           [('order_line.product_id', 'in', fees.product_id.ids)], [('order_line', 'any', [('id', 'in', fees.ids)])]):
                self.assertFalse(order.search([('id', '=', order.id)] + domain), (user.login, domain))
            self.assertTrue(order.search([('id', '=', order.id), ('order_line', 'not in', fees.ids)]), user.login)
            self._assert_refused(user, lambda: fees.with_user(user).read(['name']), 'reading')
            self._assert_refused(user, lambda: fees.with_user(user).write({'sequence': 1}), 'writing')
            self._assert_refused(user, lambda: fees.with_user(user).unlink(), 'removing')
            # What the user read before doesn't change what the server works out.
            self.env.invalidate_all()
            self.assertEqual(len(order.order_line), 1)
            self.assertEqual(len(order.sudo().order_line), 3)

    def test_an_unsaved_line_does_not_tell_the_benefit(self):
        draft = self._draft(self.student_with_benefit())
        for user, shown in ((self.users['secretary'], True), (self.tutor_user, False)):
            self.env.flush_all()
            self.env.invalidate_all()
            Line = self.env['sale.order.line'].with_user(user)
            names = Line.onchange(
                {'order_id': draft.id, 'product_id': self.fee.id}, ['product_id'],
                {'product_id': {}, 'price_unit': {}, 'discount': {}, 'name': {}})
            self.assertEqual('50%' in str(names), shown, (user.login, names))

    def test_a_tutor_adds_no_fee(self):
        """Refused whether the enrollment has it or not, so that the answer doesn't tell."""
        draft = self._draft(self.other_student())
        draft.order_line = [Command.create({'product_id': self.fee.id})]
        for product in (self.fee, self.ampa):
            self._assert_refused(self.tutor_user, lambda: draft.with_user(self.tutor_user).write(
                {'order_line': [Command.create({'product_id': product.id})]}), product.name)

    def test_the_form_of_a_tutor_keeps_the_fees_of_the_template(self):
        """The form neither shows nor sends them: the server adds them, and changes them with the template."""
        other = self.template.copy({'name': 'Template 544 B', 'sale_order_template_line_ids': [
            Command.create({'product_id': product.id, 'product_uom_qty': 1}) for product in (self.module, self.ampa)]})
        Order = self.env['sale.order'].with_user(self.tutor_user)
        with Form(Order, 'ems.view_ems_enrollments_form') as form:
            form.partner_id = self.other_student()
            form.ems_study_id = self.group.study_id
            form.ems_course_id = self.course
            form.shift = 'morning'
            form.sale_order_template_id = self.template
            self.assertEqual(len(form.order_line), 1)
        order = form.record
        self.assertEqual(order.sudo().order_line.product_id, self.subject.product_id | self.fee)
        self.assertEqual(order.sudo().amount_total, 120)
        self.env.flush_all()
        self.env.invalidate_all()
        with Form(order, 'ems.view_ems_enrollments_form') as form:
            form.sale_order_template_id = other
        self.assertEqual(order.sudo().order_line.product_id, self.module | self.ampa)
        self.assertEqual(order.sudo().amount_total, self.ampa.list_price)

    def _draft(self, student):
        return self.env['sale.order'].create({
            'partner_id': student.id, 'ems_study_id': self.group.study_id.id, 'ems_course_id': self.course.id,
            'order_line': [Command.create({'product_id': self.module.id})]})

    def student_with_benefit(self):
        student = self.other_student()
        self.env['ems.student.benefit'].create({
            'student_id': student.id, 'benefit_type': 'scholarship',
            'document': self.benefit.document, 'document_name': 'test.pdf'})
        return student

    def test_the_secretary_invoices_an_enrollment(self):
        """End to end, as the secretary: template, confirmation, invoice, and the button for what is added later."""
        secretary = self.users['secretary']
        student = self.student_with_benefit()
        with Form(self.env['sale.order'].with_user(secretary), 'ems.view_ems_enrollments_form') as form:
            form.partner_id = student
            form.ems_study_id = self.group.study_id
            form.ems_course_id = self.course
            form.shift = 'morning'
            form.sale_order_template_id = self.template
            self.assertEqual(len(form.order_line), 2)
        order = form.record
        order.action_confirm()
        invoice = order.invoice_ids
        self.assertEqual((invoice.state, invoice.amount_total), ('posted', 60))
        self.assertIn('50%', str(invoice.invoice_line_ids.mapped('name')))
        order.order_line = [Command.create({'product_id': self.ampa.id, 'price_unit': self.ampa.list_price})]
        self.assertEqual(order.invoice_status, 'to invoice')
        self.env['sale.advance.payment.inv'].with_user(secretary).with_context(
            active_model='sale.order', active_ids=order.ids).create({'advance_payment_method': 'delivered'}).create_invoices()
        self.assertEqual(sum(order.invoice_ids.mapped('amount_total')), 60 + self.ampa.list_price)


@tagged('post_install', '-at_install')
class TestEnrollmentInvoiceTour(EnrollmentInvoiceFixtures, HttpCase):
    """The enrollment form opens for the student's tutor, without the invoice, its payments or any price."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_invoice_fixtures()
        cls.secretary = create_role_user(cls, 'secretary', 'test_invoice_tour_secretary')
        cls.head_of_studies = create_role_user(cls, 'head_of_studies', 'test_invoice_tour_head_of_studies')
        cls.url = f'/odoo/action-ems.action_ems_enrollments/{cls.order.id}'
        cls.extra = cls.env['ems.subject'].create({
            'code': 'SBAEXT', 'acronym': 'SBAE', 'name': 'Extra 544',
            'study_ids': [Command.set(cls.group.study_id.ids)]}).product_id
        student = cls.env['res.partner'].create({
            'name': 'Student Draft 544', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id})
        cls.draft = cls.env['sale.order'].create({
            'partner_id': student.id, 'ems_study_id': cls.group.study_id.id, 'ems_course_id': cls.course.id,
            'shift': 'morning',
            'order_line': [Command.create({'product_id': product.id}) for product in (cls.paid_fee, cls.module)]})
        cls.draft_url = f'/odoo/action-ems.action_ems_enrollments/{cls.draft.id}'

    def test_tutor_tour(self):
        self.start_tour(self.url, 'ems_enrollment_invoice_hidden', login=self.tutor_user.login)

    def test_secretary_tour(self):
        self.start_tour(self.url, 'ems_enrollment_invoice_visible', login=self.secretary.login)

    def test_tutor_price_tour(self):
        # The form a tutor reaches from their student: the Enrollments screen is read only for them.
        self.start_tour(f'/odoo/sale.order/{self.draft.id}', 'ems_enrollment_price_hidden', login=self.tutor_user.login)
        self.assertEqual(self.draft.order_line.product_id, self.paid_fee | self.module | self.extra)
        self.assertEqual(self.draft.amount_total, 100)

    def test_secretary_price_tour(self):
        self.start_tour(self.draft_url, 'ems_enrollment_price_visible', login=self.secretary.login)

    def test_secretary_catalog_tour(self):
        self.start_tour(self.draft_url, 'ems_enrollment_catalog_price', login=self.secretary.login)

    def test_head_of_studies_price_tour(self):
        self.start_tour(self.draft_url, 'ems_enrollment_price_visible', login=self.head_of_studies.login)

    def test_a_family_comment_marking_a_fee(self):
        """The tutor reads the comment and the modules marked, and the fees go to the payment readers."""
        student = self.draft.partner_id
        student.birth_date = '2000-01-01'
        self.draft.state = 'sent'
        new_test_user(self.env, 'test_invoice_portal_544', 'base.group_portal', partner_id=student.id, lang='en_US')
        self.authenticate('test_invoice_portal_544', 'test_invoice_portal_544')
        response = self.url_open('/my/gestion-matriculas/confirm', data={
            'csrf_token': Request.csrf_token(self), 'action': 'comment', 'comments': 'Please check',
            'commented_lines': self.draft.order_line.ids})
        response.raise_for_status()
        for user, shown in ((self.secretary, True), (self.tutor_user, False)):
            self.env.invalidate_all()
            bodies = ' '.join(self.draft.with_user(user).message_ids.mapped('body'))
            self.assertIn('Please check', bodies, user.login)
            self.assertIn('Module 544', bodies, user.login)
            self.assertEqual('Fee 544' in bodies, shown, user.login)

    def test_portal_page(self):
        """Any logged-in user who reads an order can open its portal page, prices included."""
        url = f'/my/orders/{self.order.id}'
        link = self.order.get_portal_url()
        for user, shown in ((self.secretary, True), (self.head_of_studies, True), (self.tutor_user, False)):
            self.authenticate(user.login, user.login)
            for address in (url, link, f'{url}?report_type=html'):
                response = self.url_open(address)
                self.assertEqual('100.00' in response.text, shown, (user.login, address))
