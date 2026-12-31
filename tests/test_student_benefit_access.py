import base64

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import (
    create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)

BENEFIT_FIELDS = ('stored_benefit_status', 'benefit_status')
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
    """A student's bonifications and exemptions (family economic data, issue #511) and the type of
    their specific educational support needs are for the student's own tutor scope and a few
    centre-wide roles. Any other teacher gets nothing of the first, by no way (issue #544), and only
    whether there are any of the second."""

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
        cls.benefit_readers_everywhere = everywhere + (cls.coexistence,)
        cls.benefit_readers = cls.scope + cls.benefit_readers_everywhere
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

    def test_readers_read_benefits(self):
        for user in self.benefit_readers:
            student = self.student.with_user(user)
            self.assertEqual(student.benefit_ids, self.benefit, user.login)
            self.assertTrue(student.can_see_benefits, user.login)
            self.assertEqual(student.benefit_status, 'bonification', user.login)
            self.assertEqual(self.plain_student.with_user(user).benefit_status, 'none', user.login)

    def test_other_teachers_read_no_benefits(self):
        for user in self.others:
            student = self.student.with_user(user)
            self.assertFalse(student.benefit_ids, user.login)
            self.assertFalse(student.can_see_benefits, user.login)
            with self.assertRaises(AccessError, msg=user.login):
                self.benefit.with_user(user).read(['benefit_type'])
            self._assert_hidden(user, self.student, 'benefit_status')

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
                ('stored_benefit_status', self.benefit_readers_everywhere, self.scope + self.others),
                ('stored_special_needs', self.needs_readers_everywhere, self.scope + self.needs_others)):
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
        for field in ('benefit_status', 'special_needs'):
            with self.assertRaises(ValueError):
                Partner.read_group([], ['id'], [field])
            with self.assertRaises(ValueError):
                Partner.search([], order=field)

    def test_searching_tells_what_reading_does(self):
        cases = (('benefit_status', 'bonification', 'exemption', self.benefit_readers, self.others),
                 ('special_needs', 'nee_a', 'nee_b', self.needs_readers, self.needs_others))
        for field, value, other_value, readers, others in cases:
            for user in readers:
                for domain in ([(field, '=', value)], [(field, 'in', [value])], [(field, 'not in', ['none', False])]):
                    self.assertEqual(self._found(user, domain), self.student, (user.login, domain))
                for domain in ([(field, '!=', value)], [(field, 'in', ['none', False])]):
                    self.assertEqual(self._found(user, domain), self.plain_student, (user.login, domain))
                self.assertFalse(self._found(user, [(field, '=', other_value)]), user.login)
            for user in others:
                for domain in ([(field, '=', value)], [(field, '!=', False)], [(field, 'not in', [False])]):
                    self.assertFalse(self._found(user, domain), (user.login, domain))
                for domain in ([(field, '!=', value)], [(field, '=', False)], [(field, 'in', [value, False])]):
                    self.assertEqual(self._found(user, domain), self.students, (user.login, domain))
        with self.assertRaises(UserError):
            self._found(self.tutor_user, [('special_needs', 'ilike', 'nee')])

    def test_searching_by_the_benefit_lines_respects_their_rules(self):
        """Also from a model that joins the contacts' table, where their own search isn't called."""
        account = self.env['res.users'].with_context(no_reset_password=True).create({
            'login': 'test_benefit_access_student', 'partner_id': self.student.id,
            'groups_id': [Command.set(self.env.ref('base.group_portal').ids)],
        })
        with_benefit = ([('benefit_ids', '!=', False)], [('benefit_ids', 'in', self.benefit.ids)],
                        [('benefit_ids', '=', self.benefit.id)], [('benefit_ids', 'any', [])],
                        [('benefit_ids.benefit_type', '!=', False)])
        without = ([('benefit_ids', '=', False)], [('benefit_ids', 'not in', self.benefit.ids)])
        for users, found, not_found in ((self.benefit_readers, self.student, self.plain_student),
                                        (self.others, self.env['res.partner'], self.students)):
            for user in users:
                for domain in with_benefit:
                    self.assertEqual(self._found(user, domain), found, (user.login, domain))
                    through_account = [(f'partner_id.{field}', *rest) for field, *rest in domain]
                    self.assertEqual(
                        bool(self.env['res.users'].with_user(user).search([('id', '=', account.id)] + through_account)),
                        bool(found), (user.login, through_account))
                for domain in without:
                    self.assertEqual(self._found(user, domain), not_found, (user.login, domain))

    def test_staff_with_no_access_to_benefits_find_none(self):
        employee = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Staff 544', 'login': 'test_benefit_access_staff',
            'groups_id': [Command.set((self.env.ref('base.group_user') | self.env.ref('base.group_partner_manager')).ids)]})
        for domain in ([('benefit_ids', '!=', False)], [('benefit_ids', 'in', self.benefit.ids)]):
            self.assertFalse(self._found(employee, domain), domain)

    def test_an_unsaved_tutor_opens_nothing(self):
        """onchange() computes on the values the client sends, a tutor of its choice included."""
        employee = self.other_tutor.employee_id
        group = self.group.copy({'name': 'SBA forged', 'tutor_id': employee.id})
        self.student.private_notes = '<p>Detail 544</p>'
        spec = {field: {} for field in ('benefit_status', 'special_needs', 'can_see_benefits', 'private_notes',
                                        'can_see_special_needs', 'main_group_id', 'tutor_id')}
        student = self.student.with_user(self.other_tutor)
        for changed in ({'tutor_id': employee.id}, {'main_group_id': group.id}):
            result = student.onchange(changed, list(changed), spec)['value']
            for field in ('benefit_status', 'special_needs', 'can_see_benefits', 'can_see_special_needs', 'private_notes'):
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
        self.student.with_user(self.secretary).write({'stored_benefit_status': 'exemption'})
        self.assertEqual(self.student.stored_benefit_status, 'bonification')
        created = self.env['res.partner'].with_user(self.secretary).create({
            'name': 'Detalltest Nova', 'contact_type': 'student', 'student_id': next_student_id(),
            'stored_benefit_status': 'exemption'})
        self.assertEqual(created.stored_benefit_status, 'none')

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

    def test_only_enrollment_readers_read_the_invoices(self):
        """An invoice line spells out the student's bonification or exemption."""
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.student.id,
            'invoice_line_ids': [Command.create({'name': 'Fee - Bonification 50%', 'price_unit': 10})],
        })
        for user in self.benefit_readers:
            self.assertTrue(self.env['account.move'].with_user(user).search([('id', '=', invoice.id)]), user.login)
            self.assertTrue(invoice.with_user(user).invoice_line_ids.name, user.login)
        for user in self.others:
            for model in ('account.move', 'account.move.line'):
                self.assertFalse(self.env[model].with_user(user).search(
                    [('partner_id', '=', self.student.id)]), (user.login, model))
            with self.assertRaises(AccessError, msg=user.login):
                invoice.with_user(user).read(['amount_total'])

    def test_a_tutor_can_recompute_the_prices_of_an_enrollment(self):
        """The fee lines read the stored status, which a tutor has no access to."""
        order = self.env['sale.order'].create({'partner_id': self.student.id})
        product = self.env['product.product'].create({'name': 'Fee 544', 'list_price': 100})
        product.product_tmpl_id.ems_is_enrollment_fee = True
        line = self.env['sale.order.line'].create({'order_id': order.id, 'product_id': product.id})
        line.discount = 0
        self.env.flush_all()
        self.env.invalidate_all()
        line.with_user(self.tutor_user)._compute_discount()
        self.assertEqual(line.discount, 50)
