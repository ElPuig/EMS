from odoo.tests.common import HttpCase, tagged

from .common import mock_outgoing_email
from .test_erasmus import upload
from .test_portal_erasmus import create_portal_erasmus_fixtures


@tagged('post_install', '-at_install')
class TestErasmusTour(HttpCase):
    """Issue #683 - each Erasmus+ screen, driven by the least-privileged user that uses it: a
    student on the portal, the Erasmus team on the backend, and the Head of Studies for the
    read-only view."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.erasmus_user.name = 'Test Erasmus User'

    def _submitted_application(self):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        upload(application, self.cv)
        application.action_submit()
        return application

    def test_portal_apply_on_a_phone_tour(self):
        """Issue #1066: many students apply with their phone."""
        self.browser_size = '390x844'
        self.test_portal_apply_tour()

    def test_portal_apply_tour(self):
        self.certificate.requirement = 'language_declared'
        self.start_tour('/my/erasmus', 'ems_portal_erasmus_apply', login='test_portal_erasmus_student')
        application = self.env['ems.erasmus.application'].search([('partner_id', '=', self.student.id)])
        self.assertEqual(application.state, 'submitted')
        self.assertEqual(application.applicant_notes, 'Summer')
        self.assertEqual(application.declared_language_level, 'b2')
        self.assertTrue(application.document_ids.filtered(
            lambda line: line.call_document_id == self.certificate).attachment_ids)

    def test_review_tour(self):
        application = self._submitted_application()
        self.start_tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_review',
                        login='test_erasmus_team')
        document = application.document_ids.filtered('is_required')
        self.assertEqual(document.review_state, 'valid', "Sent back to correct, then valid again (issue #978)")
        self.assertEqual(document.review_comment, 'Upload it in English')

    def test_admit_bulk_tour(self):
        application = self._submitted_application()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        self.start_tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_admit_bulk',
                        login='test_erasmus_team')
        self.assertEqual(application.state, 'admitted')

    def test_calls_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_calls', login='test_erasmus_team')

    def test_head_of_studies_reads_tour(self):
        self._submitted_application()
        self.start_tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_head_of_studies_reads',
                        login='test_erasmus_hos')

    def test_call_announce_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_call', 'ems_erasmus_call_announce', login='test_erasmus_team')
        self.assertEqual(self.call.announce_count, 2)
        self.assertEqual(len(self.env['mail.mail'].search([('model', '=', 'ems.erasmus.call'),
                                                           ('res_id', '=', self.call.id)])), 2)
