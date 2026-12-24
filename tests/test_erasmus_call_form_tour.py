from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email
from .test_erasmus_staff import create_staff_call_fixtures


@tagged('post_install', '-at_install')
class TestErasmusCallFormTour(HttpCase):
    """Issue #1003 - the call's form in each phase, and an application without an interview yet, as
    the Mobility technician."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)
        cls.technician = create_role_user(cls, 'erasmus', 'test_call_form_tour_technician')
        cls.technician.lang = 'en_US'  # a date is typed in
        # The centre's holidays and breaks of the dev database stay out of the dates checked here.
        cls.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('date_from', '<', '2027-01-31'), ('date_to', '>', '2026-11-01')]).unlink()

    def _tour(self, name, record=None):
        record = record or self.call
        action = 'action_erasmus_call' if record._name == 'ems.erasmus.call' else 'action_erasmus_application'
        self.start_tour(f'/odoo/action-ems.{action}/{record.id}', name, login=self.technician.login)

    def _resolve(self, call):
        call.state = 'closed'
        self.env['ems.erasmus.resolution'].create({'call_id': call.id, 'kind': 'definitive', 'state': 'published'})

    def test_draft_tour(self):
        utils = self.env['ems.datetime_utils']
        self.call.action_back_to_draft()
        self.call.write({name: utils.datetime_to_odoo(utils.time_float_to_utc_datetime(day, 14.0)) for name, day in (
            ('date_open', date(2026, 11, 9)), ('date_close', date(2026, 11, 20)),
            ('interview_deadline', date(2026, 12, 4)), ('claims_deadline', date(2026, 12, 9)))})
        self.start_tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_call_form_draft',
                        login=self.technician.login)
        self.assertEqual(self.call.min_score, 45)
        self.assertEqual(self.call._ems_local_date(self.call.claims_deadline), date(2026, 12, 14))

    def test_published_tour(self):
        self._tour('ems_erasmus_call_form_published')
        self.assertEqual(self.call.modality_ids.places, 7)

    def test_head_of_studies_tour(self):
        reader = create_role_user(self, 'head_of_studies', 'test_call_form_tour_hos')
        reader.lang = 'en_US'
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_call_form_reader',
                        login=reader.login)

    def test_missing_field_tour(self):
        self._tour('ems_erasmus_call_form_missing_field')
        self.assertTrue(self.call.name)

    def test_new_call_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_call/new', 'ems_erasmus_call_form_new',
                        login=self.technician.login)

    def test_closed_tour(self):
        self.call.action_close()
        self._tour('ems_erasmus_call_form_closed')

    def test_resolved_tour(self):
        self._resolve(self.call)
        self._tour('ems_erasmus_call_form_resolved')
        self.assertEqual(self.call.modality_ids.places, 8)

    def test_staff_closed_tour(self):
        self.staff_call.action_close()
        self._tour('ems_erasmus_call_form_staff_closed', self.staff_call)

    def test_staff_resolved_tour(self):
        self._resolve(self.staff_call)
        self._tour('ems_erasmus_call_form_staff_resolved', self.staff_call)

    def test_application_without_interview_tour(self):
        application = self.env['ems.erasmus.application'].create({
            'call_id': self.call.id, 'partner_id': self.student.id, 'modality_id': self.call.modality_ids.id,
            'state': 'admitted'})
        self._tour('ems_erasmus_application_no_interview', application)
