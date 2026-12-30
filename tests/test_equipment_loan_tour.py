# -*- coding: utf-8 -*-

import base64

from odoo.tests.common import HttpCase, tagged

from .common import (create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email,
                     next_student_id)
from .test_equipment_loan import activate_loan_forms


@tagged('post_install', '-at_install')
class TestEquipmentLoanTour(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_role_user(cls, 'head_of_studies', 'test_loan_tour_manager')
        cls.teacher_user = create_role_user(cls, 'teacher', 'test_loan_tour_teacher', name='Loantour Teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user)
        _level, _study, cls.group = create_level_study_group(cls, 'LoanTour')
        cls.student = cls.env['res.partner'].create({
            'name': 'Loantour Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'birth_date': '2000-01-01', 'email': 'loantour@example.com'})
        cls.env['ems.equipment.vpn_range'].search([]).unlink()
        cls.env['res.partner'].create({
            'name': 'Zloantour Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id})
        room = cls.env['ems.space'].create({'code': 'TLT-A', 'name': '000 Loan Tour Room'})
        cls.laptop, cls.other, cls.spare = cls.env['ems.equipment'].create([
            {'serial': 'TLTOUR01', 'space_id': room.id, 'audience': 'student', 'vpn_ip': '198.51.100.81', 'lan_ip': '192.0.2.81'},
            {'serial': 'TLTOUR02', 'audience': 'staff', 'vpn_ip': '203.0.113.82', 'lan_ip': '192.0.2.82'},
            {'serial': 'TLTOUR03', 'audience': 'student', 'vpn_ip': '198.51.100.83', 'lan_ip': '192.0.2.83'}])
        activate_loan_forms(cls.env)

    def test_equipment_loan_tour(self):
        self.start_tour('/odoo', 'ems_equipment_loan_assign', login='test_loan_tour_manager')
        loan = self.laptop.current_loan_id
        self.assertEqual((loan.state, loan.acceptance_state), ('prepared', 'pending'))
        loan.acceptance_ids.write({'status': 'yes', 'signed_document': base64.b64encode(b'%PDF-1.4')})
        self.start_tour('/odoo', 'ems_equipment_loan_handover', login='test_loan_tour_manager')
        self.assertEqual((loan.state, loan.damaged, self.laptop.state), ('returned', True, 'registered'))

    def test_equipment_loan_group_tour(self):
        self.start_tour('/odoo', 'ems_equipment_loan_group', login='test_loan_tour_manager')
        self.assertEqual(self.laptop.current_loan_id.student_id, self.student)

    def test_equipment_loan_teacher_tour(self):
        loan = self.env['ems.equipment.loan'].create({
            'equipment_id': self.other.id, 'borrower_type': 'staff', 'employee_id': self.teacher.id})
        loan.action_ask_acceptance()
        self.start_tour('/odoo', 'ems_equipment_loan_teacher', login='test_loan_tour_teacher')
        self.assertEqual((loan.staff_acceptance, loan.message_ids.author_id & self.teacher_user.partner_id),
                         ('yes', self.teacher_user.partner_id))

    def test_equipment_loan_tutor_tour(self):
        self.group.tutor_id = self.teacher
        self.env['ems.equipment.loan'].create({'equipment_id': self.laptop.id, 'student_id': self.student.id})
        self.start_tour(f'/odoo/res.partner/{self.student.id}', 'ems_equipment_loan_tutor', login='test_loan_tour_teacher')
