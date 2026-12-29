# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged

from .test_equipment_password import PasswordCase


@tagged('post_install', '-at_install')
class TestEquipmentPasswordTour(PasswordCase, HttpCase):

    def test_equipment_password_tour(self):
        self._set_up_password()
        self._deliver()
        self.start_tour('/odoo', 'ems_equipment_password_tutor', login='test_password_tutor')
        self.start_tour('/odoo', 'ems_equipment_password_manager', login='test_password_manager')
        self.start_tour('/my/home', 'ems_equipment_password_portal', login='test_password_student')
        self.assertEqual(self.loan.password_view_ids.user_id, self.tutor_user | self.student_user)
