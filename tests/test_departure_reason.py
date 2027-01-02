from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import convert_file


class TestDepartureReason(TransactionCase):
    """hr.departure.reason's EMS-added 'color' field (models/employees/departure_reason.py) -
    feeds the shared 'ems_archived_reason_ribbon' field widget on hr.employee's form/kanban."""

    def test_color_optional(self):
        reason = self.env['hr.departure.reason'].create({'name': 'Test Reason (No Color)'})
        self.assertFalse(reason.color)

    def test_color_accepts_hex(self):
        reason = self.env['hr.departure.reason'].create({
            'name': 'Test Reason (Color)', 'color': '#2E6C8E'})
        self.assertEqual(reason.color, '#2E6C8E')

    def test_color_must_be_hex(self):
        with self.assertRaises(ValidationError):
            self.env['hr.departure.reason'].create({
                'name': 'Test Reason (Bad Color)', 'color': 'not-a-hex-color'})

    def _load_shipped_reasons(self):
        convert_file(self.env, 'ems', 'data/main/hr.departure.reason.csv', {}, mode='update', noupdate=False, kind='data')

    def test_native_reasons_have_expected_colors(self):
        self.assertEqual(self.env.ref('hr.departure_retired').color, '#2E6C8E')
        self.assertEqual(self.env.ref('hr.departure_resigned').color, '#C97B3D')
        self.assertEqual(self.env.ref('ems.departure_reason_transfer').color, '#B8A1D9')

    def test_fired_is_shipped_without_a_color(self):
        # Left out of the file on purpose: with no color, the ribbon shows its own default red.
        fired = self.env.ref('hr.departure_fired')
        fired.color = False
        self._load_shipped_reasons()
        self.assertFalse(fired.color)

    def test_an_upgrade_keeps_the_color_the_centre_gave_to_fired(self):
        # Anybody managing employees can pick one (issue #1077: this database has its own).
        fired = self.env.ref('hr.departure_fired')
        fired.color = '#ED333B'
        self._load_shipped_reasons()
        self.assertEqual(fired.color, '#ED333B')
