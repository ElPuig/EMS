# -*- coding: utf-8 -*-

import base64
import csv
import io
from datetime import timedelta

import psycopg2

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import file_open, mute_logger

from .common import (create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id)


def activate_custody_forms(env):
    """The custody forms ship archived until the centre checks their text."""
    forms = env['ems.authorization.template'].with_context(active_test=False).search(
        [('auth_type', 'in', ('equipment', 'equipment_staff'))])
    forms.active = True
    return forms


@tagged('post_install', '-at_install')
class TestEquipmentLoan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.manager = create_role_user(cls, 'tac_admin', 'test_loan_manager', name='Tln Manager')
        cls.tutor_user = create_role_user(cls, 'teacher', 'test_loan_tutor', name='Tln Tutor')
        cls.tutor = create_role_employee(cls, cls.tutor_user)
        cls.teacher_user = create_role_user(cls, 'teacher', 'test_loan_teacher', name='Tln Teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user, work_email='test.loan.teacher@example.com')
        _level, _study, cls.group = create_level_study_group(cls, 'TLN')
        cls.group.tutor_id = cls.tutor
        cls.adult, cls.minor = cls.env['res.partner'].create([{
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
            'birth_date': birth_date, 'email': f'{name.lower()}@example.com'}
            for name, birth_date in (('Tlnadult', '2000-01-01'), ('Tlnminor', fields.Date.today() - timedelta(days=16 * 365)))])
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.Equipment = cls.env['ems.equipment'].with_user(cls.manager)
        cls.Loan = cls.env['ems.equipment.loan'].with_user(cls.manager)
        cls.laptop, cls.other = cls.Equipment.create([
            {'serial': 'TLN0AAA1', 'model': 'Loan 300w', 'audience': 'student', 'vpn_ip': '198.51.100.7'}, {'serial': 'TLN0AAA2'}])
        cls.room = cls.env['ems.space'].create({'code': 'TLN-A', 'name': 'Test Loan Room'})
        cls.forms = activate_custody_forms(cls.env)

    def _lend(self, student=None, laptop=None, **vals):
        return self.Loan.create({'equipment_id': (laptop or self.laptop).id, 'student_id': (student or self.adult).id, **vals})

    def _sign(self, loan, answer='yes'):
        """The family or the student answers on the portal (its controller writes with sudo)."""
        loan.sudo().custody_ids.sorted('id')[-1:].write({'status': answer, 'signed_document': base64.b64encode(b'%PDF-1.4')})

    def _handover(self, loan, kind, label=None, **vals):
        action = loan.action_deliver() if kind == 'deliver' else loan.action_return()
        wizard = self.env['ems.equipment.handover_wizard'].with_user(self.manager).with_context(**action['context']).create(vals)
        answer = wizard.ems_scan(label or loan.serial)
        return wizard, answer

    def _deliver(self, loan):
        loan.action_ask_custody()
        self._sign(loan)
        loan.action_prepare()
        self._handover(loan, 'deliver')[0].action_confirm()
        return loan

    # --- circuit ---------------------------------------------------------------------------

    def test_whole_circuit(self):
        loan = self._lend()
        self.assertEqual((loan.state, loan.custody_state, self.laptop.current_loan_id), ('assigned', 'none', loan))
        loan.action_ask_custody()
        custody = loan.sudo().custody_ids
        self.assertEqual((loan.custody_state, custody.partner_id), ('pending', self.adult))
        self.assertIn('Loan 300w (TLN0AAA1)', custody.legal_text_rendered)
        self.assertIn('Tlnadult', custody.legal_text_rendered)
        loan.action_prepare()
        self.assertEqual(loan.vpn_ip, '198.51.100.7')
        with self.assertRaisesRegex(UserError, 'custody'):
            loan.action_deliver()
        self._sign(loan)
        # The wrong laptop is not handed over.
        wizard, answer = self._handover(loan, 'deliver', 'TLN0AAA2', charger=False, note='A scratch')
        self.assertEqual(answer['type'], 'danger')
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(wizard.ems_scan('STLN0AAA1')['type'], 'success')
        wizard.action_confirm()
        self.assertEqual((loan.state, loan.charger_delivered, loan.delivery_note, self.laptop.state),
                         ('delivered', False, 'A scratch', 'lent'))
        wizard, _answer = self._handover(loan, 'return', space_id=self.room.id, damaged=True, charger=False)
        wizard.action_confirm()
        self.assertEqual((loan.state, loan.damaged, loan.charger_returned, loan.return_uid), ('returned', True, False, self.manager))
        self.assertEqual((self.laptop.state, self.laptop.space_id, self.laptop.current_loan_id.id), ('in_centre', self.room, False))
        # Free again, for another student.
        self._lend(self.minor)

    def test_unprepared_is_not_delivered(self):
        loan = self._lend()
        loan.action_ask_custody()
        self._sign(loan)
        with self.assertRaises(UserError):
            loan.action_deliver()
        loan.action_prepare()
        loan.action_undo_prepare()
        self.assertEqual(loan.state, 'assigned')

    def test_custody_form_must_be_active(self):
        self.forms.active = False
        with self.assertRaisesRegex(UserError, 'not active'):
            self._lend().action_ask_custody()

    def test_custody_forms_only_go_with_a_loan(self):
        for route in ('apply_on_enrollment', 'sendable_during_course'):
            with self.subTest(route=route), self.assertRaises(ValidationError):
                self.forms[0][route] = True

    def test_accepted_custody_is_final(self):
        loan = self._lend()
        loan.action_ask_custody()
        self._sign(loan, 'no')
        self.assertEqual(loan.custody_state, 'no')
        # Asked again after a refusal, it is a new one.
        loan.action_ask_custody()
        self.assertEqual((len(loan.sudo().custody_ids), loan.custody_state), (2, 'pending'))
        loan.action_ask_custody()
        self.assertEqual(len(loan.sudo().custody_ids), 2, "asking again while it is pending only insists")
        self._sign(loan)
        with self.assertRaises(ValidationError):
            self._sign(loan, 'no')
        notices = self.env['ems.info_notice'].sudo().search([('res_model', '=', loan._name), ('res_id', '=', loan.id)])
        self.assertEqual((len(notices), notices.user_id), (2, self.manager))
        with self.assertRaises(UserError):
            loan.action_ask_custody()

    def test_cancel_withdraws_the_custody(self):
        loan = self._lend()
        loan.action_ask_custody()
        loan.action_cancel()
        self.assertEqual((loan.state, len(loan.sudo().custody_ids), self.laptop.current_loan_id.id), ('cancelled', 0, False))

    def test_portal_shows_the_custody_of_another_course(self):
        loan = self._lend()
        loan.action_ask_custody()
        course = self.env['ems.course'].search([('is_current', '=', False), ('is_enrollment_default', '=', False)], limit=1)
        custody = loan.sudo().custody_ids
        custody.course_id = course
        self.assertIn(custody, self.adult.get_portal_authorizations())
        loan.action_cancel()
        self.assertFalse(self.adult.get_portal_authorizations().filtered('loan_id'))

    # --- who and what ----------------------------------------------------------------------

    def test_one_laptop_per_student_and_one_loan_per_laptop(self):
        self._lend()
        with self.assertRaisesRegex(ValidationError, 'already has a laptop'):
            self._lend(laptop=self.other)
        with self.assertRaisesRegex(ValidationError, 'already lent'):
            self._lend(self.minor)

    @mute_logger('odoo.sql_db')
    def test_index_stops_two_people_assigning_at_once(self):
        first = self._lend()
        second = self._lend(self.minor, self.other)
        with self.assertRaises(psycopg2.errors.UniqueViolation), self.cr.savepoint():
            self.cr.execute("UPDATE ems_equipment_loan SET equipment_id = %s WHERE id = %s", (first.equipment_id.id, second.id))

    def test_audience(self):
        self._lend(laptop=self.other)
        self.assertEqual(self.other.audience, 'student', "a laptop with no audience takes the borrower's")
        with self.assertRaisesRegex(UserError, 'VPN'):
            self.Loan.create({'equipment_id': self.laptop.id, 'employee_id': self.teacher.id, 'borrower_type': 'staff'})
        with self.assertRaises(ValidationError):
            self.Loan.create({'equipment_id': self.laptop.id})

    def test_retired_laptop_is_not_lent(self):
        self.laptop._ems_retire('withdrawn', '2026-01-10')
        with self.assertRaises(UserError):
            self._lend()

    def test_import_current_loans(self):
        with file_open('ems/static/import/equipment_loan.csv') as template:
            header = template.readline().strip().split(',')
        result = self.Loan.load(header, [
            ['TLN0AAA1', self.adult.student_id, '2026-10-05', '1', '1', ''],
            ['TLN0AAA2', 'TEST.loan.teacher@example.com', '2026-09-10', '1', '0', 'x']])
        self.assertFalse(result['messages'])
        student_loan, staff_loan = self.Loan.browse(result['ids'])
        self.assertEqual((student_loan.student_id, student_loan.state, str(student_loan.delivery_date), student_loan.vpn_ip),
                         (self.adult, 'delivered', '2026-10-05', '198.51.100.7'))
        self.assertEqual((staff_loan.employee_id, staff_loan.borrower_type, staff_loan.charger_delivered, self.other.state),
                         (self.teacher, 'staff', False, 'lent'))
        # Their custody is asked for afterwards.
        student_loan.action_ask_custody()
        self.assertEqual((student_loan.custody_state, student_loan.state), ('pending', 'delivered'))
        with self.assertRaises(UserError):
            self.Loan.create({'equipment_id': self.laptop.id, 'borrower_key': 'nobody@example.com'})

    def test_circuit_cannot_be_written(self):
        loan = self._lend()
        for context in ({}, {'ems_equipment_flow': True}):
            for vals in ({'state': 'delivered'}, {'staff_custody': 'yes'}, {'student_id': self.minor.id}):
                with self.subTest(context=context, vals=vals), self.assertRaises(UserError):
                    loan.with_context(**context).write(vals)
            with self.assertRaises(UserError):
                self.Loan.with_context(**context).create(
                    {'equipment_id': self.other.id, 'student_id': self.minor.id, 'state': 'delivered'})
        loan.note = 'Free'

    # --- staff -----------------------------------------------------------------------------

    def _lend_to_teacher(self, laptop=None):
        return self.Loan.create({'equipment_id': (laptop or self.other).id, 'borrower_type': 'staff', 'employee_id': self.teacher.id})

    def test_staff_accept_in_ems(self):
        loan = self._lend_to_teacher()
        loan.action_ask_custody()
        task = loan.sudo().activity_ids
        self.assertEqual((task.user_id, loan.custody_state), (self.teacher_user, 'pending'))
        # Nobody answers for them.
        with self.assertRaises(UserError):
            loan.action_accept_custody()
        own = loan.with_user(self.teacher_user)
        self.assertIn('TLN0AAA2', own.custody_text_shown)
        own.action_accept_custody()
        self.assertEqual((loan.custody_state, bool(loan.staff_custody_date)), ('yes', True))
        self.assertFalse(loan.sudo().activity_ids)
        # What was accepted stays as it was, whatever happens to the form.
        self.forms.legal_text = '<p>Another text</p>'
        self.assertIn('TLN0AAA2', loan.custody_text_shown)
        with self.assertRaises(UserError):
            own.action_reject_custody()

    def test_second_laptop_for_staff_only_warns(self):
        self._lend_to_teacher()
        self.laptop.write({'audience': 'staff', 'vpn_ip': False})
        second = self._lend_to_teacher(self.laptop)
        self.assertIn('TLN0AAA2', second.other_loan)

    # --- leaving, coming of age, theft -----------------------------------------------------

    def test_student_leaves_with_the_laptop(self):
        self.env.ref('ems.mail_activity_equipment_recover').ems_assignee_ids = self.manager
        loan = self._deliver(self._lend())
        pending = self._lend(self.minor, self.other)
        summary = self.adult._ems_leave_centre()
        self.assertTrue(any('TLN0AAA1' in issue for issue in summary['issues']))
        self.assertEqual((loan.state, bool(loan.borrower_left_date), loan.sudo().activity_ids.user_id), ('delivered', True, self.manager))
        self.minor.active = False
        self.assertEqual(pending.state, 'cancelled', "what was not handed over is not claimed")
        self.adult.active = True
        self.assertFalse(loan.borrower_left_date or loan.sudo().activity_ids)
        self.adult.active = False
        self._handover(loan, 'return')[0].action_confirm()
        self.assertFalse(loan.borrower_left_date or loan.sudo().activity_ids)

    def test_teacher_leaves_with_the_laptop(self):
        coordinator = create_role_employee(self, self.manager)
        self.env.ref('ems.mail_activity_equipment_recover').ems_assignee_ids = False
        loan = self.Loan.create({'equipment_id': self.other.id, 'borrower_type': 'staff', 'employee_id': self.teacher.id,
                                 'already_delivered': True})
        self.teacher.write({'active': False})
        self.assertTrue(loan.borrower_left_date)
        self.assertIn(coordinator.user_id, loan.sudo().activity_ids.user_id, "with nobody chosen, the TAC coordination")

    def test_coming_of_age_asks_again(self):
        loan = self._deliver(self._lend())
        family_answer = loan.sudo().custody_ids
        self.adult._ems_on_coming_of_age()
        self.assertEqual((loan.state, loan.custody_state, len(loan.sudo().custody_ids)), ('delivered', 'pending', 2))
        self.assertTrue(family_answer.signed_document)

    def test_stolen_and_undone(self):
        loan = self._deliver(self._lend())
        with self.assertRaisesRegex(UserError, 'return'):
            self.laptop._ems_retire('withdrawn', '2026-01-10')
        self.laptop._ems_retire('stolen', '2026-01-10')
        self.assertEqual((loan.state, self.laptop.state, str(loan.return_date)), ('lost', 'retired', '2026-01-10'))
        self.laptop.action_undo_retire()
        self.assertEqual((loan.state, self.laptop.state), ('delivered', 'lent'))

    def test_lent_laptop_in_a_count(self):
        self._deliver(self._lend())
        count = self.env['ems.equipment.count'].with_user(self.manager).create({'space_id': self.room.id})
        self.assertIn('Tlnadult', count.ems_scan('TLN0AAA1')['message'])
        count.action_finish()
        self.assertEqual((self.laptop.state, count.line_ids.result), ('lent', 'lent'))

    # --- a whole group ---------------------------------------------------------------------

    def test_lend_to_a_group(self):
        self._lend(self.minor)
        wizard = self.env['ems.equipment.assign_wizard'].with_user(self.manager).new({'group_id': self.group.id})
        wizard._onchange_group_id()
        self.assertEqual(wizard.line_ids.student_id._origin, self.adult, "only those without a laptop")
        wizard = wizard.create({'group_id': self.group.id, 'line_ids': [(0, 0, {'student_id': self.adult.id})]})
        self.assertTrue(wizard.ask_custody)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        kinds = [wizard.ems_scan(code)['type'] for code in ('TLN0XXXX', 'TLN0AAA1', 'TLN0AAA2', 'TLN0AAA2')]
        self.assertEqual(kinds, ['warning', 'danger', 'success', 'info'])
        wizard.action_confirm()
        loan = self.other.current_loan_id
        self.assertEqual((loan.student_id, loan.custody_state), (self.adult, 'pending'))

    # --- who sees it -----------------------------------------------------------------------

    def test_who_reads_a_loan(self):
        loan = self._lend()
        staff_loan = self._lend_to_teacher()
        secretary = create_role_user(self, 'secretary', 'test_loan_secretary')
        for user, visible in ((self.tutor_user, loan), (self.teacher_user, staff_loan), (secretary, loan | staff_loan),
                              (self.manager, loan | staff_loan)):
            with self.subTest(user=user.login):
                found = self.env['ems.equipment.loan'].with_user(user).search([('id', 'in', (loan | staff_loan).ids)])
                self.assertEqual(found, visible)
                self.assertTrue(all(found.mapped('equipment_label')))
        for user in (self.tutor_user, secretary):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                loan.with_user(user).action_prepare()

    def test_laptop_on_the_forms(self):
        self._lend()
        Partner = self.env['res.partner']
        students = self.adult | self.minor
        for user, seen in ((self.tutor_user, True), (self.manager, True)):
            with self.subTest(user=user.login):
                self.assertEqual('TLN0AAA1' in (self.adult.with_user(user).ems_equipment_label or ''), seen)
                self.assertFalse(self.minor.with_user(user).ems_equipment_label)
                domain = [('id', 'in', students.ids)]
                self.assertEqual(Partner.with_user(user).search(domain + [('ems_equipment_label', '!=', False)]), self.adult)
                self.assertEqual(Partner.with_user(user).search(domain + [('ems_equipment_label', '=', False)]), self.minor)
                self.assertEqual(Partner.with_user(user).search(domain + [('ems_equipment_label', 'ilike', 'tln0')]), self.adult)
        other_tutor = create_role_user(self, 'tutor', 'test_loan_other_tutor')
        self.assertFalse(self.adult.with_user(other_tutor).ems_equipment_label)
        self._lend_to_teacher()
        self.assertIn('TLN0AAA2', self.teacher.with_user(self.manager).ems_equipment_label)

    # --- the file for Ansible (issue #1084) --------------------------------------------------

    def _ansible(self, loans=None):
        return self.env['ems.equipment.ansible_wizard'].with_user(self.manager).create(
            {'loan_ids': [(6, 0, loans.ids)]} if loans is not None else {})

    def _rows(self, wizard):
        action = wizard.action_download()
        self.assertIn('download=true', action['url'])
        return list(csv.DictReader(io.StringIO(base64.b64decode(wizard.file).decode())))

    def test_ansible_file(self):
        self.adult.write({'student_email': 'Tln.Adult@example.com', 'name': 'Tln, Adult: x'})
        self.laptop.lan_ip = '192.0.2.7'
        self.other.write({'audience': 'staff', 'lan_ip': '192.0.2.8', 'vpn_ip': '203.0.113.8', 'installed_username': 'before'})
        loans = self._lend() | self._lend_to_teacher()
        wizard = self._ansible(loans)
        self.assertEqual((wizard.ready_count, wizard.problem_count), (2, 0))
        student, staff = self._rows(wizard)
        self.assertEqual(student, {
            'serial': 'TLN0AAA1', 'lan_ip': '192.0.2.7', 'vpn_ip': '198.51.100.7', 'username': 'tln.adult',
            'usercomment': 'Tln Adult x', 'olduser': 'usuariinstall', 'action': 'new', 'destination': 'alumnes',
            'password_hash': loans[0].sudo().password_ids.hashed})
        self.assertEqual((staff['username'], staff['olduser'], staff['action'], staff['destination']),
                         ('test.loan.teacher', 'before', 'reassign', 'professors'))
        self.assertTrue(all(loans.mapped('ansible_date')))
        # The user becomes the laptop's once it is prepared, and the previous one if that is undone.
        loans.action_prepare()
        self.assertEqual((self.other.installed_username, loans[1].previous_username), ('test.loan.teacher', 'before'))
        self.assertFalse(self._ansible(loans).line_ids, "already prepared")
        loans[1].action_undo_prepare()
        self.assertEqual((self.other.installed_username, loans[1].username), ('before', False))

    def test_ansible_file_leaves_out_the_incomplete(self):
        complete, incomplete = self._lend(), self._lend(self.minor, self.other)
        self.laptop.lan_ip = '192.0.2.7'
        self.adult.student_email = 'tlnadult@example.com'
        wizard = self._ansible()
        lines = {line.loan_id: line for line in wizard.line_ids}
        self.assertFalse(lines[complete].problem)
        self.assertIn('VPN', lines[incomplete].problem)
        self.assertIn('corporate email', lines[incomplete].problem)
        self.assertNotIn('TLN0AAA2', [row['serial'] for row in self._rows(wizard)])
        self.minor.student_email = 'not+valid@example.com'
        self.assertIn('not+valid', self._ansible(incomplete).line_ids.problem)
        with self.assertRaises(UserError):
            self._ansible(incomplete).action_download()

    def test_ansible_file_same_person_again(self):
        self.laptop.write({'lan_ip': '192.0.2.7', 'installed_username': 'tlnadult'})
        self.adult.student_email = 'tlnadult@example.com'
        row = self._rows(self._ansible(self._lend()))[0]
        self.assertEqual((row['action'], row['olduser']), ('reassign', ''))

    def test_loan_from_before_ems_sets_the_user(self):
        self.adult.student_email = 'tlnadult@example.com'
        self._lend(already_delivered=True)
        self.assertEqual(self.laptop.installed_username, 'tlnadult')
