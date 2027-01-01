import base64

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase

from .common import (
    create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)

BENEFIT_FIELDS = ('benefit_status', 'benefit_ids')
BANK_FIELDS = ('bank_ids', 'bank_account_count', 'duplicate_bank_partner_ids')
SPECIAL_NEEDS_FIELDS = ('stored_special_needs', 'special_needs')


class StudentDetailFixtures:
    """A student with a benefit and support needs, their tutor's branch, and the rest of the roles."""

    @classmethod
    def _setup_student_detail_fixtures(cls):
        cls.tutor_user = create_role_user(cls, 'tutor', 'test_benefit_access_tutor')
        cls.tutor = create_role_employee(cls, cls.tutor_user)
        create_head_of_studies_branch(cls, 'SBA', cls.tutor)
        __, __, cls.group = create_level_study_group(cls, 'SBA', group={'tutor_id': cls.tutor.id})
        cls.student, cls.plain_student = cls.env['res.partner'].create([{
            'firstname': firstname, 'lastname': 'Detalltest', 'contact_type': 'student',
            'student_id': next_student_id(), 'main_group_id': cls.group.id, 'stored_special_needs': needs,
        } for firstname, needs in (('Ambdues', 'nee_a'), ('Sense', False))])
        cls.students = cls.student | cls.plain_student
        cls.benefit = cls.env['ems.student.benefit'].create({
            'student_id': cls.student.id, 'benefit_type': 'scholarship',
            'document': base64.b64encode(b'%PDF-1.4 test'), 'document_name': 'test.pdf',
        })
        cls.teacher = create_role_user(cls, 'teacher', 'test_benefit_access_teacher')
        cls.other_tutor = create_role_user(cls, 'tutor', 'test_benefit_access_other_tutor')
        create_role_employee(cls, cls.other_tutor, name='Test Other Tutor (SBA)')


class TestStudentBenefitAccess(StudentDetailFixtures, TransactionCase):
    """A student's bonifications, exemptions and bank account are payment data: only the secretary's
    office, the Head of Studies and the administrator read them, not even the student's tutor. The type
    of their specific educational support needs is for the student's own tutor scope and a few
    centre-wide roles; any other teacher only knows whether there are any (issue #544)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_student_detail_fixtures()
        cls.hos, cls.orientation, cls.coexistence, cls.secretary = (
            create_role_user(cls, role, f'test_benefit_access_{role}')
            for role in ('head_of_studies', 'orientation', 'coexistence', 'secretary'))
        everywhere = (create_role_user(cls, 'academic_admin', 'test_benefit_access_admin'), cls.secretary,
                      cls.hos, cls.orientation)
        cls.scope = (cls.tutor_user, cls.department_chief)
        # Like any other teacher for this student: a tutor or a chief of somebody else's included.
        cls.others = (cls.teacher, create_role_user(cls, 'tac', 'test_benefit_access_tac'),
                      cls.other_tutor, cls.other_department_chief)
        cls.payment_readers = everywhere[:3]
        cls.payment_others = cls.scope + cls.others + (cls.orientation, cls.coexistence)
        cls.bank = cls.env['res.partner.bank'].create({
            'partner_id': cls.student.id, 'acc_number': 'ES9121000418450200051332'})
        cls.needs_readers_everywhere = everywhere
        cls.needs_readers = cls.scope + everywhere
        cls.needs_others = cls.others + (cls.coexistence,)
        cls.has_field_access = {
            user: user.has_group('ems.group_tutor') for user in cls.others + (cls.coexistence,)}

    def _found(self, user, domain, model='res.partner'):
        return self.env[model].with_user(user).search([('id', 'in', self.students.ids)] + domain)

    def _assert_hidden(self, user, student, field):
        """Refused to whoever has no use for the field at all, empty for a tutor of other students."""
        if self.has_field_access[user]:
            self.assertFalse(student.with_user(user).read([field])[0][field], (user.login, field))
        else:
            with self.assertRaises(AccessError, msg=(user.login, field)):
                student.with_user(user).read([field])

    def _assert_refused(self, user, attempt, what):
        self.env.flush_all()
        self.env.invalidate_all()
        with self.assertRaises(AccessError, msg=(user.login, what)):
            attempt()

    def test_readers_read_the_payment_data(self):
        for user in self.payment_readers:
            self.env.invalidate_all()
            student = self.student.with_user(user)
            self.assertEqual(student.benefit_ids, self.benefit, user.login)
            self.assertEqual(student.benefit_status, 'bonification', user.login)
            self.assertEqual(self.plain_student.with_user(user).benefit_status, 'none', user.login)
            self.assertEqual(student.bank_ids.read(['acc_number'])[0]['acc_number'], self.bank.acc_number, user.login)
            for domain in ([('benefit_status', '=', 'bonification')], [('benefit_ids', '!=', False)],
                           [('benefit_ids.benefit_type', '=', 'scholarship')], [('bank_ids', '!=', False)]):
                self.assertEqual(self._found(user, domain), self.student, (user.login, domain))
            self.assertEqual(len(student.read_group(
                [('id', 'in', self.students.ids)], ['id'], ['benefit_status'])), 2, user.login)
            arch = student.get_view(view_type='form')['arch']
            self.assertIn('benefit_ids', arch, user.login)
            self.assertIn('o_ems_benefit_status', arch, user.login)

    def test_the_form_offers_to_edit_the_benefits_to_who_can(self):
        for user, editable in ((self.secretary, True), (self.hos, False)):
            with Form(self.student.with_user(user), 'ems.view_contact_form') as form:
                self.assertEqual(not form._get_modifier('benefit_ids', 'readonly'), editable, user.login)

    def test_nobody_else_reads_the_payment_data(self):
        for user in self.payment_others:
            student = self.student.with_user(user)
            Partner = self.env['res.partner'].with_user(user)
            self.assertTrue(student.read(['name']), user.login)
            self.assertFalse(set(BENEFIT_FIELDS + BANK_FIELDS) & set(student.fields_get()), user.login)
            for field in BENEFIT_FIELDS + BANK_FIELDS:
                self._assert_refused(user, lambda: student.read([field]), field)
                self._assert_refused(user, lambda: student.web_read({field: {}}), field)
                self._assert_refused(user, lambda: student.export_data([field]), field)
                self.assertNotIn(field, student.onchange({}, [], {'name': {}, field: {}})['value'], user.login)
            for what in (
                    lambda: self.benefit.with_user(user).read(['benefit_type']),
                    lambda: self.env['ems.student.benefit'].with_user(user).search([]),
                    lambda: self.bank.with_user(user).read(['acc_number']),
                    lambda: Partner.search([], order='benefit_status', limit=1),
                    lambda: Partner.read_group([], ['id'], ['benefit_status'])):
                self._assert_refused(user, what, 'the lines, sorting or grouping')
            self.assertFalse(self.env['res.partner.bank'].with_user(user).search(
                [('partner_id', 'in', self.students.ids)]), user.login)

    def test_nobody_else_gets_the_payment_data_in_a_view(self):
        names = set(BENEFIT_FIELDS + BANK_FIELDS)
        for user in self.payment_others:
            views = self.env['res.partner'].with_user(user).get_views([
                (False, 'form'), (False, 'list'), (False, 'search'),
                (self.env.ref('ems.view_contact_list_tutor').id, 'list')])
            self.assertFalse(names & set(views['models']['res.partner']['fields']), user.login)
            for view_type, view in views['views'].items():
                for text in names | {'o_ems_benefit_status', 'Bonifications'}:
                    self.assertNotIn(text, view['arch'], (user.login, view_type))

    def test_readers_read_the_type_of_special_needs(self):
        for user in self.needs_readers:
            student = self.student.with_user(user)
            self.assertTrue(student.can_see_special_needs, user.login)
            self.assertEqual(student.special_needs, 'nee_a', user.login)

    def test_other_teachers_read_only_whether_there_are_special_needs(self):
        for user in self.needs_others:
            self.assertFalse(self.student.with_user(user).can_see_special_needs, user.login)
            self._assert_hidden(user, self.student, 'special_needs')
            self.assertTrue(self.student.with_user(user).has_special_needs, user.login)
            self.assertFalse(self.plain_student.with_user(user).has_special_needs, user.login)

    def test_stored_values_are_for_the_centre_wide_readers(self):
        """They are the ones to sort and group by, which can't be narrowed to one's own students."""
        for field, readers, rest in (
                ('stored_special_needs', self.needs_readers_everywhere, self.scope + self.needs_others),):
            for user in readers:
                Partner = self.env['res.partner'].with_user(user)
                domain = [('id', 'in', self.students.ids)]
                self.assertEqual(len(Partner.read_group(domain, ['id'], [field])), 2, (user.login, field))
                self.assertEqual(len(Partner.search(domain, order=field)), 2, (user.login, field))
            for user in rest:
                Partner = self.env['res.partner'].with_user(user)
                for attempt in (lambda: Partner.browse(self.student.id).read([field]),
                                lambda: Partner.search([(field, '!=', False)]),
                                lambda: Partner.search([], order=field, limit=1),
                                lambda: Partner.read_group([], ['id'], [field]),
                                lambda: self.env['res.users'].with_user(user).search(
                                    [(f'partner_id.{field}', '!=', False)])):
                    with self.assertRaises(AccessError, msg=(user.login, field)):
                        attempt()

    def test_the_computed_values_cannot_be_grouped_or_sorted_by(self):
        Partner = self.env['res.partner'].with_user(self.other_tutor)
        with self.assertRaises(ValueError):
            Partner.read_group([], ['id'], ['special_needs'])
        with self.assertRaises(ValueError):
            Partner.search([], order='special_needs')

    def test_searching_tells_what_reading_does(self):
        cases = (('special_needs', 'nee_a', 'nee_b', self.needs_readers, self.needs_others),)
        for field, value, other_value, readers, others in cases:
            for user in readers:
                for domain in ([(field, '=', value)], [(field, 'in', [value])], [(field, 'not in', ['none', False])]):
                    self.assertEqual(self._found(user, domain), self.student, (user.login, domain))
                for domain in ([(field, '!=', value)], [(field, 'in', ['none', False])]):
                    self.assertEqual(self._found(user, domain), self.plain_student, (user.login, domain))
                self.assertFalse(self._found(user, [(field, '=', other_value)]), user.login)
            for user in others:
                if not self.has_field_access[user]:
                    self._assert_refused(user, lambda: self._found(user, [(field, '=', value)]), field)
                    continue
                for domain in ([(field, '=', value)], [(field, '!=', False)], [(field, 'not in', [False])]):
                    self.assertFalse(self._found(user, domain), (user.login, domain))
                for domain in ([(field, '!=', value)], [(field, '=', False)], [(field, 'in', [value, False])]):
                    self.assertEqual(self._found(user, domain), self.students, (user.login, domain))
        with self.assertRaises(UserError):
            self._found(self.tutor_user, [('special_needs', 'ilike', 'nee')])

    def test_nobody_else_searches_by_the_payment_data(self):
        """Also from a model that joins the contacts' table."""
        staff = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Staff 544', 'login': 'test_benefit_access_staff',
            'groups_id': [Command.set((self.env.ref('base.group_user') | self.env.ref('base.group_partner_manager')).ids)]})
        for user in self.payment_others + (staff,):
            for domain in ([('benefit_status', '=', 'bonification')], [('benefit_ids', '!=', False)],
                           [('benefit_ids', 'in', self.benefit.ids)], [('benefit_ids', '=', self.benefit.id)],
                           [('benefit_ids', 'any', [])], [('benefit_ids.benefit_type', '!=', False)],
                           [('benefit_ids', 'not in', self.benefit.ids)], [('bank_ids', '!=', False)],
                           [('bank_ids.acc_number', 'like', 'ES')], [('invoice_ids', '!=', False)]):
                self._assert_refused(user, lambda: self._found(user, domain), domain)
                through_account = [(f'partner_id.{field}', *rest) for field, *rest in domain]
                self._assert_refused(
                    user, lambda: self.env['res.users'].with_user(user).search(through_account), through_account)

    def test_documents_that_justify_them(self):
        """A tutor reads the Google credentials of their students, and no other document."""
        documents = self.env['ems.student.document'].create([
            {'partner_id': self.student.id, 'doc_type': 'iban', 'doc_value': 'ES9121000418450200051332'},
            {'partner_id': self.student.id, 'doc_type': 'benefit', 'benefit_type': 'scholarship',
             'doc_file': self.benefit.document, 'doc_file_name': 'grant.pdf'},
            {'partner_id': self.student.id, 'doc_type': 'google_credentials', 'status': 'approved',
             'doc_file': self.benefit.document, 'doc_file_name': 'google.pdf'}])
        private = documents[:2]
        self.assertTrue(private.message_ids)
        self.assertEqual(
            documents.search([('partner_id', '=', self.student.id)]).with_user(self.tutor_user)._filtered_access('read'), documents[2])
        attachments = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'ems.student.document'), ('res_field', '=', 'doc_file'), ('res_id', 'in', private.ids)])
        self.assertTrue(attachments)
        for user in self.payment_others:
            self.env.flush_all()
            self.env.invalidate_all()
            env = self.env(user=user)
            self.assertFalse(env['mail.message'].search(
                [('model', '=', 'ems.student.document'), ('res_id', 'in', private.ids)]), user.login)
            self.assertFalse(env['mail.activity'].search(
                [('res_model', '=', 'ems.student.document'), ('res_id', 'in', private.ids)]), user.login)
            for what in (lambda: private.with_user(user).read(['display_name']),
                         lambda: private.message_ids.with_user(user).read(['body']),
                         lambda: attachments.with_user(user).read(['raw'])):
                self._assert_refused(user, what, 'a document')

    def test_an_unsaved_tutor_opens_nothing(self):
        """onchange() computes on the values the client sends, a tutor of its choice included."""
        employee = self.other_tutor.employee_id
        group = self.group.copy({'name': 'SBA forged', 'tutor_id': employee.id})
        self.student.private_notes = '<p>Detail 544</p>'
        spec = {field: {} for field in ('special_needs', 'private_notes', 'can_see_special_needs', 'main_group_id', 'tutor_id')}
        student = self.student.with_user(self.other_tutor)
        for changed in ({'tutor_id': employee.id}, {'main_group_id': group.id}):
            result = student.onchange(changed, list(changed), spec)['value']
            for field in ('special_needs', 'can_see_special_needs', 'private_notes'):
                self.assertFalse(result.get(field), (changed, field))

    def test_who_changes_the_special_needs(self):
        for user in self.needs_readers:
            self.student.stored_special_needs = 'nee_a'
            self.student.with_user(user).write({'special_needs': 'nee_b'})
            self.assertEqual(self.student.stored_special_needs, 'nee_b', user.login)
        for user in self.needs_others:
            for field in SPECIAL_NEEDS_FIELDS:
                with self.assertRaises(AccessError, msg=(user.login, field)):
                    self.student.with_user(user).write({field: 'nee_a'})
        self.assertEqual(self.student.stored_special_needs, 'nee_b')

    def test_the_benefit_status_only_comes_from_the_lines(self):
        """It sets the price of the enrollment, so nobody writes it by hand."""
        self.student.with_user(self.secretary).write({'benefit_status': 'exemption'})
        self.assertEqual(self.student.benefit_status, 'bonification')
        created = self.env['res.partner'].with_user(self.secretary).create({
            'name': 'Detalltest Nova', 'contact_type': 'student', 'student_id': next_student_id(),
            'benefit_status': 'exemption'})
        self.assertEqual(created.benefit_status, 'none')

    def test_a_relatives_tutor_does_not_change_the_special_needs(self):
        """The tutor of a student related to this one may edit the contact, but not this."""
        relative = self.env['res.partner'].create({
            'name': 'Detalltest Germana', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.copy({'name': 'SBA sister', 'tutor_id': self.other_tutor.employee_id.id}).id,
        })
        sibling = self.env['res.partner.relation.type'].create({'name': 'Sibling 544', 'name_inverse': 'Sibling 544'})
        self.env['res.partner.relation'].create({
            'left_partner_id': relative.id, 'right_partner_id': self.student.id, 'type_id': sibling.id})
        student = self.student.with_user(self.other_tutor)
        student.write({'phone': '600000544'})
        with self.assertRaises(AccessError):
            student.write({'special_needs': 'nee_b'})
        self.assertEqual(self.student.stored_special_needs, 'nee_a')

    def test_a_tutor_can_recompute_the_prices_of_an_enrollment(self):
        """The fee lines read the stored status, which a tutor has no access to."""
        order = self.env['sale.order'].create({'partner_id': self.student.id})
        product = self.env['product.product'].create({'name': 'Fee 544', 'list_price': 100})
        product.product_tmpl_id.ems_is_enrollment_fee = True
        line = self.env['sale.order.line'].create({'order_id': order.id, 'product_id': product.id})
        line.discount = 0
        self.env.flush_all()
        self.env.invalidate_all()
        line = line.with_user(self.tutor_user)
        self.env.add_to_compute(line._fields['discount'], line)
        line._recompute_recordset(['discount'])
        self.assertEqual(line.sudo().discount, 50)
