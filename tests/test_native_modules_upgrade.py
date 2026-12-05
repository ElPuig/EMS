from odoo.tests.common import TransactionCase


class TestNativeModulesUpgrade(TransactionCase):
    """Issue #902: upgrades reload the native Odoo modules (-u all), which puts back some of their
    data. What EMS needs differently is reasserted on every install and upgrade."""

    def setUp(self):
        super().setUp()
        self.cron = self.env.ref('hr_attendance.hr_attendance_check_out_cron')
        self.standard = self.env.ref('resource.resource_calendar_std', raise_if_not_found=False)

    def _as_reloaded_by_hr_attendance(self):
        self.cron.write({'interval_number': 4, 'interval_type': 'hours'})

    def test_ems_auto_checkout_cron_is_hourly_again(self):
        self.env.company.auto_checkout_mode = 'ems'
        self._as_reloaded_by_hr_attendance()
        nextcall = self.cron.nextcall

        self.env['res.company']._ems_reassert_native_data()

        self.assertEqual((self.cron.interval_number, self.cron.interval_type, self.cron.active), (1, 'hours', True))
        # Its next run is left alone: moving it to the check-out time would skip the runs until then.
        self.assertEqual(self.cron.nextcall, nextcall)

    def test_native_auto_checkout_keeps_odoos_cron(self):
        self.env.company.auto_checkout_mode = 'native'
        self._as_reloaded_by_hr_attendance()

        self.env['res.company']._ems_reassert_native_data()

        self.assertEqual(self.cron.interval_number, 4)

    def _standard_calendar(self):
        """Odoo's generic calendar, used by nobody (its users moved elsewhere)."""
        if not self.standard:
            self.skipTest("resource.resource_calendar_std not present in this database")
        other = self.env['resource.calendar'].create({'name': 'TNMU Other Calendar'})
        self.env['res.company'].search([('resource_calendar_id', '=', self.standard.id)]).resource_calendar_id = other
        self.env['resource.resource'].with_context(active_test=False).search(
            [('calendar_id', '=', self.standard.id)]).calendar_id = other
        self.standard.active = True
        return self.standard

    def test_unused_standard_calendar_is_archived(self):
        standard = self._standard_calendar()
        self.env['res.company']._ems_reassert_native_data()
        self.assertFalse(standard.active)

    def test_standard_calendar_of_the_company_is_kept(self):
        standard = self._standard_calendar()
        self.env.company.resource_calendar_id = standard
        self.env['res.company']._ems_reassert_native_data()
        self.assertTrue(standard.active)

    def test_standard_calendar_of_somebody_is_kept(self):
        standard = self._standard_calendar()
        self.env['resource.resource'].create({'name': 'TNMU Resource', 'calendar_id': standard.id})
        self.env['res.company']._ems_reassert_native_data()
        self.assertTrue(standard.active)

    def test_attendance_menu_and_action_keep_ems_translations(self):
        records = self.env.ref('hr_attendance.menu_hr_attendance_root'), self.env.ref('hr_attendance.hr_attendance_action')
        installed = dict(self.env['res.lang'].get_installed())
        for lang, name in (('ca_ES', "Assistència del personal"), ('es_ES', "Asistencia del personal")):
            if lang in installed:
                for record in records:
                    self.assertEqual(record.with_context(lang=lang).name, name, record._name)
