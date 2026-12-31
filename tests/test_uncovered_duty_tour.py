from odoo.tests import HttpCase, tagged

from .common import create_level_study, create_role_user


@tagged('post_install', '-at_install')
class TestUncoveredDutyTour(HttpCase):

    def test_settings_admin_chooses_who_is_warned(self):
        area = self.env['hr.department'].create({
            'name': 'TUDT Area', 'is_top_level': True, 'top_level_area': 'academic', 'top_level_role': 'dhos'})
        _level, study = create_level_study(self, 'TUDT')
        study.managing_department_id = area
        settings_admin = create_role_user(self, 'settings_admin', 'test_uncovered_tour_settings_admin')
        self.start_tour("/odoo", "ems_uncovered_duty_settings", login=settings_admin.login)
        self.assertTrue(area.ems_uncovered_warn_manager)
        self.assertFalse(area.ems_uncovered_warn_chiefs)
