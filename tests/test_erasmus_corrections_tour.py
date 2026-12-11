from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email, shift_ems_clock
from .test_erasmus import create_erasmus_fixtures, upload


@tagged('post_install', '-at_install')
class TestErasmusCorrectionsTour(HttpCase):
    """Issue #979 - corrections that reach the applicant, as the Mobility technician: the
    applications' list and form, and the call's form (with its list)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        shift_ems_clock(cls)
        create_erasmus_fixtures(cls)
        cls.technician = create_role_user(cls, 'erasmus', 'test_corrections_tour_technician')
        cls.application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, cls.student)
        upload(cls.application, cls.cv)
        cls.application.action_submit()
        line = cls.application.document_ids.filtered(lambda line: line.call_document_id == cls.cv)
        line.write({'review_comment': 'The photo is missing'})
        line.action_mark_needs_change()

    def _tour(self, url, name):
        self.start_tour(url, name, login=self.technician.login)

    def test_notify_the_changes_while_open(self):
        self._tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_corrections_open')

    def test_warning_and_filter_after_closing(self):
        self.call.action_close()
        self._tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_corrections_closed')

    def test_request_corrections_from_the_call(self):
        self.call.action_close()
        self._tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_corrections_call')
        self.assertEqual(self.application.state, 'subsanation')
        self.assertTrue(self.call.subsanation_deadline)
