# -*- coding: utf-8 -*-

import base64
import csv
import io

from passlib.hash import sha512_crypt

from odoo.exceptions import AccessError, UserError
from odoo.http import Request
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger

from .common import (create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id)
from .test_equipment_loan import activate_custody_forms


class PasswordCase:

    @classmethod
    def _set_up_password(cls):
        mock_outgoing_email(cls)
        activate_custody_forms(cls.env)
        cls.manager = create_role_user(cls, 'tac_admin', 'test_password_manager')
        cls.tutor_user = create_role_user(cls, 'teacher', 'test_password_tutor')
        cls.teacher_user = create_role_user(cls, 'teacher', 'test_password_teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user, name='0000 Tpw Teacher', work_email='tpw.teacher@example.com')
        _level, _study, group = create_level_study_group(cls, 'TPW')
        group.tutor_id = create_role_employee(cls, cls.tutor_user, name='0000 Tpw Tutor')
        cls.student = cls.env['res.partner'].create({
            'name': 'Tpw Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': group.id,
            'birth_date': '2000-01-01', 'email': 'tpw@example.com', 'student_email': 'tpw.student@example.com'})
        cls.student_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Tpw Student', 'login': 'test_password_student', 'password': 'test_password_student', 'partner_id': cls.student.id,
            'lang': 'en_US', 'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])]})
        # No VPN ranges to fit in: only what the file needs.
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.laptop, cls.other = cls.env['ems.equipment'].with_user(cls.manager).create([
            {'serial': 'TPW0AAA1', 'audience': 'student', 'lan_ip': '192.0.2.61', 'vpn_ip': '198.51.100.61'},
            {'serial': 'TPW0AAA2', 'audience': 'staff', 'lan_ip': '192.0.2.62', 'vpn_ip': '203.0.113.62'}])
        cls.loan = cls.env['ems.equipment.loan'].with_user(cls.manager).create({'equipment_id': cls.laptop.id, 'student_id': cls.student.id})

    def _file(self, loans):
        wizard = self.env['ems.equipment.ansible_wizard'].with_user(self.manager).create({'loan_ids': [(6, 0, loans.ids)]})
        wizard.action_download()
        return list(csv.DictReader(io.StringIO(base64.b64decode(wizard.file).decode())))

    def _deliver(self, loan=None):
        loan = loan or self.loan
        self._file(loan)
        loan.action_prepare()
        loan.sudo()._ems_set_delivered()
        return loan


@tagged('post_install', '-at_install')
class TestEquipmentPassword(PasswordCase, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_up_password()

    def _seen(self, loan, user):
        return loan.with_user(user).action_show_password()['params']['message']

    # --- how it is kept --------------------------------------------------------------------

    def test_only_the_hash_leaves_and_the_database_has_it_encrypted(self):
        row = self._file(self.loan)[0]
        password = self._seen(self.loan, self.manager).partition(' ')[0]
        self.assertRegex(password, r'^[a-z]{4}-[a-z]{4}-[a-z]{4}-[2-9]{2}$')
        self.assertTrue(sha512_crypt.verify(password, row['password_hash']))
        self.assertNotIn(password, str(row))
        self.env.flush_all()
        for table in ('ems_equipment_password', 'ems_equipment_loan', 'mail_message', 'ems_equipment_ansible_wizard'):
            self.env.cr.execute(f'SELECT count(*) FROM {table} t WHERE t::text LIKE %s', (f'%{password}%',))
            self.assertEqual(self.env.cr.fetchone()[0], 0, table)

    @mute_logger('odoo.addons.base.models.ir_model')
    def test_nobody_reads_the_model(self):
        self._file(self.loan)
        admin = create_role_user(self, 'academic_admin', 'test_password_admin')
        for user in (self.manager, admin, self.student_user):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.env['ems.equipment.password'].with_user(user).search([]).read(['secret'])

    def test_same_password_in_the_next_file(self):
        first = self._file(self.loan)[0]
        self.assertEqual(self._file(self.loan)[0]['password_hash'], first['password_hash'])

    def test_another_server_cannot_read_it(self):
        self._file(self.loan)
        self.loan.sudo().password_ids.secret = 'gAAAAA-not-ours'
        with self.assertRaises(UserError):
            self.loan.action_show_password()

    # --- who sees it -----------------------------------------------------------------------

    @mute_logger('odoo.addons.base.models.ir_rule')
    def test_who_sees_it(self):
        self._file(self.loan)
        secretary = create_role_user(self, 'secretary', 'test_password_secretary')
        for user in (secretary, self.teacher_user):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._seen(self.loan, user)
        self.assertFalse(self.loan.with_user(self.student_user).sudo(False).can_see_password, "not delivered yet")
        self.assertTrue(self._seen(self.loan, self.tutor_user))
        self._deliver()
        self.assertTrue(self.loan.with_user(self.student_user).can_see_password)
        self.loan.sudo()._ems_set_returned()
        self.assertFalse(self.loan.with_user(self.student_user).can_see_password)
        self.assertFalse(self.loan.with_user(self.tutor_user).can_see_password)

    def test_staff_see_their_own(self):
        loan = self.env['ems.equipment.loan'].with_user(self.manager).create({
            'equipment_id': self.other.id, 'borrower_type': 'staff', 'employee_id': self.teacher.id})
        self._deliver(loan)
        self.assertTrue(self._seen(loan, self.teacher_user))

    def test_each_look_is_written_down(self):
        self._file(self.loan)
        self._seen(self.loan, self.tutor_user)
        self._seen(self.loan, self.manager)
        views = self.loan.password_view_ids
        self.assertEqual(views.user_id, self.tutor_user | self.manager)
        with self.assertRaises(AccessError):
            views[0].unlink()

    # --- changing it -----------------------------------------------------------------------

    def test_change_shows_both_until_it_is_applied(self):
        self._deliver()
        old = self._seen(self.loan, self.manager)
        self.assertEqual(self.loan.password_state, 'applied')
        self.loan.action_new_password()
        both = self._seen(self.loan, self.manager)
        self.assertTrue(both.startswith(old) and len(both) > len(old))
        self.assertEqual(self.loan.password_state, 'pending')
        row = self._file(self.loan)[0]
        self.assertEqual((row['action'], row['username'], row['olduser']), ('password', 'tpw.student', ''))
        self.assertFalse(sha512_crypt.verify(old, row['password_hash']))
        self.loan.action_password_applied()
        new = self._seen(self.loan, self.manager)
        self.assertTrue(sha512_crypt.verify(new, row['password_hash']))
        self.assertEqual(len(self.loan.sudo().password_ids), 1)
        self.loan.action_password_applied()
        self.assertEqual(self._seen(self.loan, self.manager), new)

    def test_changed_ones_are_in_the_file_by_default(self):
        self._deliver()
        Wizard = self.env['ems.equipment.ansible_wizard'].with_user(self.manager)
        self.assertNotIn(self.loan, Wizard.create({}).loan_ids)
        self.loan.action_new_password()
        self.assertIn(self.loan, Wizard.create({}).loan_ids)

    @mute_logger('odoo.addons.base.models.ir_rule')
    def test_only_who_manages_changes_it(self):
        self._deliver()
        for method in ('action_new_password', 'action_password_applied'):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(self.loan.with_user(self.tutor_user), method)()

    def test_no_password_yet(self):
        with self.assertRaises(UserError):
            self.loan.action_show_password()

    def test_deleted_when_of_no_use(self):
        self._deliver()
        self.loan.sudo()._ems_set_returned()
        self.assertTrue(self.loan.sudo().password_ids, "The user is still on the laptop")
        self.laptop.action_configured()
        self.laptop.write({'audience': 'staff', 'vpn_ip': '203.0.113.61'})
        following = self.env['ems.equipment.loan'].with_user(self.manager).create({
            'equipment_id': self.laptop.id, 'borrower_type': 'staff', 'employee_id': self.teacher.id})
        following.sudo()._ems_ensure_password()
        following.action_prepare()
        self.assertFalse(self.loan.sudo().password_ids)
        self.assertTrue(following.sudo().password_ids)
        following.action_cancel()
        self.assertFalse(following.sudo().password_ids)


@tagged('post_install', '-at_install')
class TestEquipmentPasswordPortal(PasswordCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._set_up_password()

    def _show(self):
        return self.url_open('/my/portatil/contrasenya', data={'csrf_token': Request.csrf_token(self)})

    def test_student_sees_it_on_request(self):
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertNotIn('/my/portatil', self.url_open('/my/home').text)
        self.assertTrue(self.url_open('/my/portatil').url.endswith('/my/home'))
        self._show()
        self.assertFalse(self.loan.password_view_ids)
        self._deliver()
        self.assertIn('/my/portatil', self.url_open('/my/home').text)
        page = self.url_open('/my/portatil').text
        self.assertIn('TPW0AAA1', page)
        self.assertNotIn('o_ems_laptop_password', page)
        answer = self._show()
        password = self.loan.sudo().password_ids._ems_read()
        self.assertIn(password, answer.text)
        self.assertIn('no-store', answer.headers['Cache-Control'])
        self.assertEqual(self.loan.password_view_ids.user_id, self.student_user)

    def test_family_does_not_see_it(self):
        family = self.env['res.partner'].create({'name': 'Tpw Family', 'contact_type': 'family'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_father').id, 'right_partner_id': self.student.id})
        self.student.birth_date = '2012-01-01'
        self._deliver()
        self.assertFalse(family._ems_portal_laptop_loans())
