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
                     next_student_id, previous_course)


def activate_loan_forms(env):
    """The forms of the loans ship archived until the centre checks their text."""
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
        cls.laptop, cls.other, cls.staff_laptop = cls.Equipment.create([
            {'serial': 'TLN0AAA1', 'model': 'Loan 300w', 'audience': 'student', 'vpn_ip': '198.51.100.7', 'lan_ip': '192.0.2.7'},
            {'serial': 'TLN0AAA2', 'audience': 'student', 'vpn_ip': '198.51.100.8', 'lan_ip': '192.0.2.8'},
            {'serial': 'TLN0AAA3', 'audience': 'staff', 'vpn_ip': '203.0.113.9', 'lan_ip': '192.0.2.9'}])
        cls.room = cls.env['ems.space'].create({'code': 'TLN-A', 'name': 'Test Loan Room'})
        cls.forms = activate_loan_forms(cls.env)

    def _lend(self, student=None, laptop=None, **vals):
        return self.Loan.create({'equipment_id': (laptop or self.laptop).id, 'student_id': (student or self.adult).id, **vals})

    def _sign(self, loan, answer='yes'):
        """The family or the student answers on the portal (its controller writes with sudo)."""
        loan.sudo().acceptance_ids.sorted('id')[-1:].write({'status': answer, 'signed_document': base64.b64encode(b'%PDF-1.4')})

    def _handover(self, loan, kind, label=None, **vals):
        action = loan.action_deliver() if kind == 'deliver' else loan.action_return()
        wizard = self.env['ems.equipment.handover_wizard'].with_user(self.manager).with_context(**action['context']).create(vals)
        answer = wizard.ems_scan(label or loan.serial)
        return wizard, answer

    def _deliver(self, loan):
        loan.action_ask_acceptance()
        self._sign(loan)
        loan.action_prepare()
        self._handover(loan, 'deliver')[0].action_confirm()
        return loan

    # --- circuit ---------------------------------------------------------------------------

    def test_whole_circuit(self):
        loan = self._lend()
        self.assertEqual((loan.state, loan.acceptance_state, self.laptop.current_loan_id), ('assigned', 'none', loan))
        loan.action_ask_acceptance()
        asked = loan.sudo().acceptance_ids
        self.assertEqual((loan.acceptance_state, asked.partner_id), ('pending', self.adult))
        self.assertIn('Loan 300w (TLN0AAA1)', asked.legal_text_rendered)
        self.assertIn('Tlnadult', asked.legal_text_rendered)
        loan.action_prepare()
        self.assertEqual(loan.vpn_ip, '198.51.100.7')
        with self.assertRaisesRegex(UserError, 'not accepted'):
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
        self.assertEqual((self.laptop.state, self.laptop.config_step, self.laptop.space_id, self.laptop.current_loan_id.id),
                         ('registered', 'check', self.room, False))
        # Free again, for another student, once somebody has checked it.
        with self.assertRaisesRegex(UserError, 'configured'):
            self._lend(self.minor)
        self.laptop._ems_configured()
        self.assertEqual(self.laptop.state, 'available')
        self._lend(self.minor)

    def test_returned_and_ready_for_the_next_one(self):
        loan = self._deliver(self._lend())
        self._handover(loan, 'return', space_id=self.room.id, to_configure=False)[0].action_confirm()
        self.assertEqual(self.laptop.state, 'available')

    def test_unprepared_is_not_delivered(self):
        loan = self._lend()
        loan.action_ask_acceptance()
        self._sign(loan)
        with self.assertRaises(UserError):
            loan.action_deliver()
        loan.action_prepare()
        loan.action_undo_prepare()
        self.assertEqual(loan.state, 'assigned')

    def test_loan_form_must_be_active(self):
        self.forms.active = False
        with self.assertRaisesRegex(UserError, 'not active'):
            self._lend().action_ask_acceptance()

    def test_loan_forms_only_go_with_a_loan(self):
        for route in ('apply_on_enrollment', 'sendable_during_course'):
            with self.subTest(route=route), self.assertRaises(ValidationError):
                self.forms[0][route] = True

    def test_accepted_loan_is_final(self):
        loan = self._lend()
        loan.action_ask_acceptance()
        self._sign(loan, 'no')
        self.assertEqual(loan.acceptance_state, 'no')
        # Asked again after a refusal, it is a new one.
        loan.action_ask_acceptance()
        self.assertEqual((len(loan.sudo().acceptance_ids), loan.acceptance_state), (2, 'pending'))
        loan.action_ask_acceptance()
        self.assertEqual(len(loan.sudo().acceptance_ids), 2, "asking again while it is pending only insists")
        self._sign(loan)
        with self.assertRaises(ValidationError):
            self._sign(loan, 'no')
        notices = self.env['ems.info_notice'].sudo().search([('res_model', '=', loan._name), ('res_id', '=', loan.id)])
        self.assertEqual((len(notices), notices.user_id), (2, self.manager))
        with self.assertRaises(UserError):
            loan.action_ask_acceptance()

    def test_cancel_withdraws_the_question(self):
        loan = self._lend()
        loan.action_ask_acceptance()
        loan.action_cancel()
        self.assertEqual((loan.state, len(loan.sudo().acceptance_ids), self.laptop.current_loan_id.id), ('cancelled', 0, False))

    def test_portal_shows_the_loan_of_another_course(self):
        loan = self._lend()
        loan.action_ask_acceptance()
        course = previous_course(self.env, self.env['ems.course'].search([('is_current', '=', True)], limit=1))
        asked = loan.sudo().acceptance_ids
        asked.course_id = course
        self.assertIn(asked, self.adult.get_portal_authorizations())
        loan.action_cancel()
        self.assertFalse(self.adult.get_portal_authorizations().filtered('loan_id'))

    # --- who and what ----------------------------------------------------------------------

    def test_one_laptop_per_student_and_one_loan_per_laptop(self):
        self._lend()
        with self.assertRaisesRegex(ValidationError, 'already has a laptop'):
            self._lend(laptop=self.other)
        with self.assertRaisesRegex(ValidationError, 'already lent'):
            self._lend(self.minor)

    def test_label_read_on_a_new_loan(self):
        """The laptop is proposed for the form, and nothing is saved."""
        new = self.Loan.browse()
        chosen = {'equipment_id': [self.laptop.id, self.laptop.display_name]}
        answer = new.ems_scan('STLN0AAA1')
        self.assertEqual((answer['type'], answer['values']), ('success', chosen))
        [answer] = new.ems_scan_photo(['1S83LGS08E00TLN0AAA1', 'C895CE00004C'])
        self.assertEqual(answer['values'], chosen)
        # Without its addresses, only for whoever already has it: they are told, and it is chosen.
        pending = self.Equipment.create({'serial': 'TLN0AAA9'})
        answer = new.ems_scan('TLN0AAA9')
        self.assertEqual((answer['type'], answer['values']['equipment_id'][0]), ('warning', pending.id))
        self.assertIn('configured', answer['message'])
        self.assertFalse(self.laptop.loan_ids | pending.loan_ids)
        self._lend()
        self.other._ems_retire('withdrawn', '2026-01-10')
        for code, message in (('TLN0AAA1', 'already lent to Tlnadult'), ('TLN0AAA2', 'not at the centre'), ('TLN0ZZZ9', 'not registered')):
            with self.subTest(code=code):
                answer = new.ems_scan(code)
                self.assertEqual((answer['type'], 'values' in answer), ('danger', False))
                self.assertIn(message, answer['message'])
        with self.assertRaises(AccessError):
            new.with_user(self.teacher_user).ems_scan('TLN0AAA1')

    @mute_logger('odoo.sql_db')
    def test_index_stops_two_people_assigning_at_once(self):
        first = self._lend()
        second = self._lend(self.minor, self.other)
        with self.assertRaises(psycopg2.errors.UniqueViolation), self.cr.savepoint():
            self.cr.execute("UPDATE ems_equipment_loan SET equipment_id = %s WHERE id = %s", (first.equipment_id.id, second.id))

    def test_audience(self):
        keys = self.env['ems.equipment.category'].create({'name': 'Test keys', 'serial_required': False})
        key = self.Equipment.create({'category_id': keys.id, 'code': 'TLN-KEY'})
        self.assertEqual(key.state, 'available', "without addresses to write")
        self._lend(laptop=key)
        self.assertEqual(key.audience, 'student', "what has no audience takes the borrower's")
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
            ['TLN0AAA3', 'TEST.loan.teacher@example.com', '2026-09-10', '1', '0', 'x']])
        self.assertFalse(result['messages'])
        student_loan, staff_loan = self.Loan.browse(result['ids'])
        self.assertEqual((student_loan.student_id, student_loan.state, str(student_loan.delivery_date), student_loan.vpn_ip),
                         (self.adult, 'delivered', '2026-10-05', '198.51.100.7'))
        self.assertEqual((staff_loan.employee_id, staff_loan.borrower_type, staff_loan.charger_delivered, self.staff_laptop.state),
                         (self.teacher, 'staff', False, 'lent'))
        # They accept it afterwards.
        student_loan.action_ask_acceptance()
        self.assertEqual((student_loan.acceptance_state, student_loan.state), ('pending', 'delivered'))
        with self.assertRaises(UserError):
            self.Loan.create({'equipment_id': self.laptop.id, 'borrower_key': 'nobody@example.com'})

    def test_circuit_cannot_be_written(self):
        loan = self._lend()
        for context in ({}, {'ems_equipment_flow': True}):
            for vals in ({'state': 'delivered'}, {'staff_acceptance': 'yes'}, {'student_id': self.minor.id}):
                with self.subTest(context=context, vals=vals), self.assertRaises(UserError):
                    loan.with_context(**context).write(vals)
            with self.assertRaises(UserError):
                self.Loan.with_context(**context).create(
                    {'equipment_id': self.other.id, 'student_id': self.minor.id, 'state': 'delivered'})
        loan.note = 'Free'

    # --- staff -----------------------------------------------------------------------------

    def _lend_to_teacher(self, laptop=None):
        return self.Loan.create({'equipment_id': (laptop or self.staff_laptop).id, 'borrower_type': 'staff', 'employee_id': self.teacher.id})

    def test_staff_accept_in_ems(self):
        loan = self._lend_to_teacher()
        loan.action_ask_acceptance()
        task = loan.sudo().activity_ids
        self.assertEqual((task.user_id, loan.acceptance_state), (self.teacher_user, 'pending'))
        self.assertEqual(task.summary, "Accept the loan of the laptop TLN0AAA3")
        # Nobody answers for them.
        with self.assertRaises(UserError):
            loan.action_accept_loan()
        own = loan.with_user(self.teacher_user)
        self.assertIn('TLN0AAA3', own.acceptance_text_shown)
        own.action_accept_loan()
        self.assertEqual((loan.acceptance_state, bool(loan.staff_acceptance_date)), ('yes', True))
        self.assertFalse(loan.sudo().activity_ids)
        # What was accepted stays as it was, whatever happens to the form.
        self.forms.legal_text = '<p>Another text</p>'
        self.assertIn('TLN0AAA3', loan.acceptance_text_shown)
        with self.assertRaises(UserError):
            own.action_reject_loan()

    def test_second_laptop_for_staff_only_warns(self):
        self._lend_to_teacher()
        self.laptop.write({'audience': 'staff', 'vpn_ip': '203.0.113.7'})
        second = self._lend_to_teacher(self.laptop)
        self.assertIn('TLN0AAA3', second.other_loan)

    # --- leaving, coming of age, theft -----------------------------------------------------

    def test_student_leaves_with_the_laptop(self):
        self.env.ref('ems.mail_activity_equipment_recover').ems_assignee_ids = self.manager
        loan = self._deliver(self._lend())
        pending = self._lend(self.minor, self.other)
        summary = self.adult._ems_leave_centre()
        self.assertTrue(any('TLN0AAA1' in issue for issue in summary['issues']))
        self.assertEqual((loan.state, bool(loan.borrower_left_date), loan.sudo().activity_ids.user_id), ('delivered', True, self.manager))
        self.assertEqual(loan.sudo().activity_ids.summary, "Get back the laptop of Tlnadult (TLN0AAA1)")
        self.minor.active = False
        self.assertEqual(pending.state, 'cancelled', "what was not handed over is not claimed")
        self.adult.active = True
        self.assertFalse(loan.borrower_left_date or loan.sudo().activity_ids)
        self.adult.active = False
        self._handover(loan, 'return', space_id=self.room.id)[0].action_confirm()
        self.assertFalse(loan.borrower_left_date or loan.sudo().activity_ids)

    def test_teacher_leaves_with_the_laptop(self):
        coordinator = create_role_employee(self, self.manager)
        self.env.ref('ems.mail_activity_equipment_recover').ems_assignee_ids = False
        loan = self.Loan.create({'equipment_id': self.staff_laptop.id, 'borrower_type': 'staff', 'employee_id': self.teacher.id,
                                 'already_delivered': True})
        self.teacher.write({'active': False})
        self.assertTrue(loan.borrower_left_date)
        self.assertIn(coordinator.user_id, loan.sudo().activity_ids.user_id, "with nobody chosen, the TAC coordination")

    def test_coming_of_age_asks_again(self):
        loan = self._deliver(self._lend())
        family_answer = loan.sudo().acceptance_ids
        self.adult._ems_on_coming_of_age()
        self.assertEqual((loan.state, loan.acceptance_state, len(loan.sudo().acceptance_ids)), ('delivered', 'pending', 2))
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
        self.assertTrue(wizard.ask_acceptance)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        kinds = [wizard.ems_scan(code)['type'] for code in ('TLN0XXXX', 'TLN0AAA1', 'TLN0AAA2', 'TLN0AAA2')]
        self.assertEqual(kinds, ['warning', 'danger', 'success', 'info'])
        wizard.action_confirm()
        loan = self.other.current_loan_id
        self.assertEqual((loan.student_id, loan.acceptance_state), (self.adult, 'pending'))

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
        self.assertIn('TLN0AAA3', self.teacher.with_user(self.manager).ems_equipment_label)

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
        self.staff_laptop.installed_username = 'before'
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
        self.assertEqual((self.staff_laptop.installed_username, loans[1].previous_username), ('test.loan.teacher', 'before'))
        self.assertFalse(self._ansible(loans).line_ids, "already prepared")
        loans[1].action_undo_prepare()
        self.assertEqual((self.staff_laptop.installed_username, loans[1].username), ('before', False))

    def test_ansible_file_leaves_out_the_incomplete(self):
        complete, incomplete = self._lend(), self._lend(self.minor, self.other)
        self.other.vpn_ip = False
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
        self.laptop.installed_username = 'tlnadult'
        self.adult.student_email = 'tlnadult@example.com'
        row = self._rows(self._ansible(self._lend()))[0]
        self.assertEqual((row['action'], row['olduser']), ('reassign', ''))

    def test_loan_from_before_ems_sets_the_user(self):
        self.adult.student_email = 'tlnadult@example.com'
        self._lend(already_delivered=True)
        self.assertEqual(self.laptop.installed_username, 'tlnadult')

    # --- the guest user (issue #1089) --------------------------------------------------------

    def test_guest_user_without_a_loan(self):
        self.laptop.guest_user = True
        self.assertEqual((self.laptop.state, self.laptop.config_step), ('registered', 'guest'))
        with self.assertRaisesRegex(UserError, 'configured'):
            self._lend()
        [row] = self._rows(self._ansible())
        self.assertEqual({name: row[name] for name in ('serial', 'username', 'usercomment', 'olduser', 'action', 'destination', 'password_hash')}, {
            'serial': 'TLN0AAA1', 'username': 'convidat', 'usercomment': 'Convidat', 'olduser': 'usuariinstall', 'action': 'new',
            'destination': 'alumnes', 'password_hash': ''})
        self.laptop._ems_configured()
        self.assertEqual((self.laptop.state, self.laptop.installed_username), ('available', 'convidat'))
        # Lent, there is nothing left to do to it, and EMS has no password of it.
        self.adult.student_email = False
        loan = self._lend()
        self.assertEqual((loan.state, loan.username, loan.password_state, self.laptop.config_step), ('prepared', 'convidat', 'none', False))
        with self.assertRaisesRegex(UserError, 'guest'):
            loan.action_new_password()

    def test_guest_user_decided_once_assigned(self):
        """Somebody without a corporate email: the laptop is given to them with the guest user."""
        loan = self._lend()
        self.assertIn('corporate email', self._ansible(loan).line_ids.problem)
        self.laptop.guest_user = True
        [row] = self._rows(self._ansible(loan))
        self.assertEqual((row['username'], row['password_hash']), ('convidat', ''))
        self.assertFalse(loan.sudo().password_ids)

    def test_ansible_file_of_the_chosen_ones(self):
        """From the list to configure: the loans and the guests among them, and no others."""
        self.other.guest_user = True
        loan = self._lend_to_teacher()
        self._lend()
        context = (self.staff_laptop | self.other).action_ansible_file()['context']
        wizard = self.env['ems.equipment.ansible_wizard'].with_user(self.manager).with_context(**context).create({})
        self.assertEqual(wizard.line_ids.equipment_id, self.staff_laptop | self.other)
        wizard = wizard.with_context(**loan.action_ansible_file()['context']).create({})
        self.assertEqual(wizard.line_ids.equipment_id, self.staff_laptop, "from a loan, only its own")

    def test_configured_does_what_each_one_needs(self):
        loan = self._lend()
        self.other.to_configure = True
        bare = self.Equipment.create({'serial': 'TLN0AAA4'})
        self.assertEqual((bare.state, bare.config_step), ('registered', 'network'))
        with self.assertRaisesRegex(UserError, 'TLN0AAA4'):
            (self.laptop | self.other | bare).action_configured()
        self.assertEqual(loan.state, 'assigned')
        (self.laptop | self.other | self.staff_laptop)._ems_configured()
        self.assertEqual((loan.state, self.laptop.state, self.other.state), ('prepared', 'assigned', 'available'))
        loan.action_new_password()
        self.assertEqual(self.laptop.config_step, 'password')
        self.laptop._ems_configured()
        self.assertEqual((loan.password_state, self.laptop.config_step), ('applied', False))
        with self.assertRaises(UserError):
            self.laptop._ems_configured()
        with self.assertRaises(UserError):
            self.laptop.action_configure_again()
        self.staff_laptop.action_configure_again()
        self.assertEqual(self.staff_laptop.config_step, 'check')

    # --- after the first real test (issue #1089) -----------------------------------------------

    def test_group_stays_in_the_history(self):
        """The group of who leaves, or returns the laptop, is the one they were in."""
        loan = self._deliver(self._lend())
        _level, _study, other_group = create_level_study_group(self, 'TLP')
        self.adult.main_group_id = other_group
        self.assertEqual(loan.group_id, other_group, "while they have it, it follows them")
        self.adult.main_group_id = False
        self.assertEqual(loan.group_id, other_group)
        self._handover(loan, 'return', space_id=self.room.id)[0].action_confirm()
        self.adult.main_group_id = self.group
        self.assertEqual(loan.group_id, other_group)

    def test_return_needs_a_place(self):
        """The one it had before the loan is proposed."""
        self.laptop.space_id = self.room
        loan = self._deliver(self._lend())
        self.assertEqual((loan.origin_space_id, self.laptop.space_id.id), (self.room, False))
        wizard = self._handover(loan, 'return')[0]
        self.assertEqual(wizard.space_id, self.room)
        wizard.space_id = False
        with self.assertRaisesRegex(UserError, 'place'):
            wizard.action_confirm()

    def test_the_centre_asks_to_accept(self):
        """The email is the centre's, not that of whoever prepares the laptops."""
        self.adult.lang = 'ca_ES'
        self.env.company.email = 'centre@example.com'
        self._lend().action_ask_acceptance()
        mail = self.env['mail.mail'].sudo().search([('model', '=', 'res.partner'), ('res_id', '=', self.adult.id)], limit=1, order='id desc')
        self.assertEqual(mail.author_id, self.env.company.partner_id)
        self.assertIn('centre@example.com', mail.reply_to)
        self.assertNotIn('Tln Manager', mail.body_html)
        self.assertNotIn('whoever sent it', mail.body_html)
        self.assertNotRegex(mail.body_html, 'Hello|Kind regards|Answering this message')

    def test_ansible_state(self):
        """It is generated until what the file says of the laptop changes."""
        self.adult.student_email = 'tlnadult@example.com'
        loan = self._lend()
        self.assertEqual((self.laptop.ansible_state, self.other.ansible_state), ('missing', False))
        self._rows(self._ansible(loan))
        self.assertEqual(self.laptop.ansible_state, 'ready')
        changes = (lambda: self.laptop.write({'lan_ip': '192.0.2.77'}), lambda: self.adult.write({'student_email': 'tlnother@example.com'}),
                   lambda: loan.action_new_password())
        for number, change in enumerate(changes):
            with self.subTest(number=number):
                change()
                self.assertEqual(self.laptop.ansible_state, 'missing')
                self._rows(self._ansible(loan))
                self.assertEqual(self.laptop.ansible_state, 'ready')
        self.laptop._ems_configured()
        self.assertFalse(self.laptop.ansible_state)
        for context in ({}, {'ems_equipment_flow': True}):
            with self.assertRaises(UserError):
                self.laptop.with_context(**context).ansible_key = 'x'

    def test_configured_is_confirmed(self):
        """Nothing changes until it is, whoever has no file is pointed out, and it says where each one goes."""
        self.adult.student_email = 'tlnadult@example.com'
        loan = self._lend()
        self.other.to_configure = True
        action = (self.laptop | self.other | self.staff_laptop).action_configured()
        wizard = self.env[action['res_model']].with_user(self.manager).with_context(**action['context']).create({})
        self.assertEqual((loan.state, wizard.equipment_ids, wizard.missing_count), ('assigned', self.laptop | self.other, 1))
        self.assertEqual((self.laptop.next_state, self.other.next_state), ('assigned', 'available'))
        notice = wizard.action_confirm()['params']['message']
        self.assertEqual((loan.state, self.other.state), ('prepared', 'available'))
        self.assertEqual(set(notice.split('\n')), {'TLN0AAA1: Assigned', 'TLN0AAA2: Available'})

    def test_lend_to_a_group_automatically(self):
        """One free laptop for each student without one, in order; what was chosen by hand stays."""
        third = self.Equipment.create({'serial': 'TLN0AAA5', 'audience': 'student', 'vpn_ip': '198.51.100.9', 'lan_ip': '192.0.2.15'})
        free = self.env['ems.equipment'].search([('state', '=', 'available'), ('audience', '!=', 'staff'), ('serial', '!=', False)])
        wizard = self.env['ems.equipment.assign_wizard'].with_user(self.manager).create({
            'group_id': self.group.id, 'line_ids': [(0, 0, {'student_id': self.adult.id, 'equipment_id': third.id}),
                                                    (0, 0, {'student_id': self.minor.id})]})
        self.assertEqual((wizard.taken_ids, wizard.student_count, wizard.available_count), (third, 1, len(free) - 1))
        action = wizard.action_auto_assign()
        self.assertEqual((action['res_id'], wizard.line_ids[0].equipment_id, wizard.line_ids[1].equipment_id), (wizard.id, third, (free - third)[0]))
        with self.assertRaises(UserError):
            wizard.action_auto_assign()
        # More students than laptops: the last ones are left without.
        (free - self.other)._ems_retire('other', '2026-01-10')
        wizard = wizard.create({'group_id': self.group.id, 'line_ids': [
            (0, 0, {'student_id': student.id}) for student in self.adult | self.minor]})
        wizard.action_auto_assign()
        self.assertEqual(wizard.line_ids.mapped(lambda line: line.equipment_id.id), [self.other.id, False])
