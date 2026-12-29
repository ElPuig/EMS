import base64
from datetime import date

from odoo.http import Request
from odoo.tests.common import HttpCase, tagged

from .test_equipment_loan import activate_custody_forms
from .common import mock_outgoing_email, next_student_id

FAKE_PDF = base64.b64encode(b'%PDF-1.4 fake test content')


@tagged('post_install', '-at_install')
class TestPortalActions(HttpCase):
    """The ~10 state-changing portal action routes (controllers/portal_enrollment.py) had zero
    coverage except portal_documentation_renew_iban (test_portal_enrollment.py). These are
    plain HttpCase.url_open() checks, not browser tours: a pure POST/GET action endpoint only
    needs to prove it doesn't 500 for a real request, matching the bar already set by the one
    action route that WAS tested - a page render deserves a tour, a state-mutation endpoint
    doesn't need more than this."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.course = cls.env['ems.course'].search([('is_enrollment_default', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2098, 'end': 2099, 'is_enrollment_default': True})
        cls.student = cls.env['res.partner'].create({
            'name': 'Portal Action Tour Student', 'contact_type': 'student', 'student_id': next_student_id(), 'birth_date': '2000-01-01',
        })
        cls.portal_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Portal Action Tour Student', 'login': 'test_portal_action_student',
            'partner_id': cls.student.id,
            'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        # A scopeless (no level/study restriction) template matches every order, so
        # sale.order's own authorization sync (_get_authorization_commands, triggered on
        # write) auto-creates the ems.authorization here - a second, manual (0, 0, {...})
        # command on top of it collides with the (enrollment_id, template_id) unique
        # constraint (confirmed empirically).
        cls.auth_template = cls.env['ems.authorization.template'].create({
            'name': 'Portal Action Tour Authorization', 'legal_text': '<p>Legal text</p>',
            'is_required': False, 'acceptance_only': False,
        })
        # Not applying to the enrollment keeps this one out of the enrollment sync entirely,
        # which is what lets it be sent to the student on its own.
        cls.standalone_template = cls.env['ems.authorization.template'].create({
            'name': 'Portal Action Mid-year Authorization', 'legal_text': '<p>Mid-year</p>',
            'is_required': False, 'apply_on_enrollment': False, 'sendable_during_course': True,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.student.id, 'ems_course_id': cls.course.id,
        })
        # get_portal_enrollment() only finds orders in state in ('sent', 'sale').
        cls.order.action_quotation_sent()
        cls.authorization = cls.order.ems_authorization_ids.filtered(
            lambda a: a.template_id == cls.auth_template)
        if not cls.authorization:
            cls.order.ems_authorization_ids = [(0, 0, {
                'template_id': cls.auth_template.id, 'status': 'pending',
            })]
            cls.authorization = cls.order.ems_authorization_ids.filtered(
                lambda a: a.template_id == cls.auth_template)

    def _authenticate(self):
        self.authenticate(self.portal_user.login, self.portal_user.login)

    def _post(self, url, data=None, files=None):
        self._authenticate()
        payload = {'csrf_token': Request.csrf_token(self)}
        payload.update(data or {})
        return self.url_open(url=url, data=payload, files=files)

    def test_select_student(self):
        """A student has no child to choose: the route answers and stores nothing (only a family
        does, issue #1036, TestPortalSelectedStudent)."""
        response = self._post('/my/select-student/%d' % self.student.id)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.student.selected_student_id)

    def test_enrollment_authorize(self):
        response = self._post(
            '/my/gestion-matriculas/authorize/%d' % self.authorization.id,
            {'decision': 'yes'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.authorization.status, 'yes')

    def test_enrollment_authorize_standalone(self):
        """An authorization sent during the course (issue #443) is answered through the very
        same route - it just has no enrollment behind it."""
        standalone = self.env['ems.authorization'].create({
            'partner_id': self.student.id,
            'course_id': self.course.id,
            'template_id': self.standalone_template.id,
        })
        response = self._post(
            '/my/gestion-matriculas/authorize/%d' % standalone.id, {'decision': 'yes'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(standalone.status, 'yes')
        # The certificate is generated and named after the academic year, there being no
        # enrollment code to name it after.
        self.assertTrue(standalone.signed_document)
        self.assertIn(self.course.name, standalone.signed_document_name)

    def test_laptop_custody(self):
        """The custody of a lent laptop (issue #1083) is answered on the same page; once accepted, it
        is final."""
        activate_custody_forms(self.env)
        laptop = self.env['ems.equipment'].create({
            'serial': 'TPACT001', 'audience': 'student', 'vpn_ip': '198.51.100.77', 'lan_ip': '192.0.2.77'})
        loan = self.env['ems.equipment.loan'].create({'equipment_id': laptop.id, 'student_id': self.student.id})
        loan.action_ask_custody()
        self._authenticate()
        self.assertIn('TPACT001', self.url_open('/my/gestion-matriculas').text)
        url = '/my/gestion-matriculas/authorize/%d' % loan.custody_ids.id
        self._post(url, {'decision': 'yes'})
        self.assertEqual((loan.custody_state, bool(loan.custody_ids.signed_document)), ('yes', True))
        self._post(url, {'decision': 'no'})
        self.assertEqual(loan.custody_state, 'yes')

    def test_cannot_answer_another_students_authorization(self):
        """Regression guard for the ownership check moving to auth.partner_id."""
        other_student = self.env['res.partner'].create({
            'name': 'Someone Else (Portal Actions)', 'contact_type': 'student',
            'student_id': next_student_id(),
        })
        theirs = self.env['ems.authorization'].create({
            'partner_id': other_student.id,
            'course_id': self.course.id,
            'template_id': self.standalone_template.id,
        })
        response = self._post(
            '/my/gestion-matriculas/authorize/%d' % theirs.id, {'decision': 'yes'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(theirs.status, 'pending')

    def test_authorization_document_download_standalone(self):
        standalone = self.env['ems.authorization'].create({
            'partner_id': self.student.id,
            'course_id': self.course.id,
            'template_id': self.standalone_template.id,
            'signed_document': FAKE_PDF,
            'signed_document_name': 'standalone_cert.pdf',
        })
        self._authenticate()
        response = self.url_open(
            url='/my/gestion-matriculas/authorization/%d/document' % standalone.id,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, base64.b64decode(FAKE_PDF))

    def test_enrollment_confirm_comment(self):
        response = self._post(
            '/my/gestion-matriculas/confirm',
            {'action': 'comment', 'comments': 'Tour: a question about my enrollment'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.order.message_ids.filtered(
            lambda m: 'Tour: a question about my enrollment' in (m.body or '')))

    def test_authorization_document_download(self):
        self.authorization.write({
            'signed_document': FAKE_PDF, 'signed_document_name': 'cert.pdf',
        })
        self._authenticate()
        response = self.url_open(
            url='/my/gestion-matriculas/authorization/%d/document' % self.authorization.id,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, base64.b64decode(FAKE_PDF))

    def test_documentation_submit_iban(self):
        response = self._post('/my/documentacion/submit', {
            'doc_type': 'iban', 'doc_value': 'ES9121000418450200051332',
            'doc_value2': 'Portal Action Tour Student',
        })
        self.assertEqual(response.status_code, 200)
        document = self.env['ems.student.document'].search([
            ('partner_id', '=', self.student.id), ('doc_type', '=', 'iban'),
        ])
        self.assertEqual(len(document), 1)

    def _submit_identity(self, doc_type, number):
        response = self._post('/my/documentacion/submit', {'doc_type': doc_type, 'doc_number': number},
                              files={'doc_file': ('scan.pdf', base64.b64decode(FAKE_PDF), 'application/pdf')})
        documents = self.env['ems.student.document'].search([
            ('partner_id', '=', self.student.id), ('doc_type', '=', doc_type),
        ])
        return response, documents

    def test_documentation_submit_identity_document_with_number(self):
        """Issue #338: the number goes with the scan, pending until the secretary approves it."""
        response, document = self._submit_identity('dni', '12345678Z')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(document.doc_number, '12345678Z')
        self.assertEqual(document.status, 'pending')
        self.assertFalse(self.student.document_id)

    def test_documentation_submit_identity_document_requires_number(self):
        response, document = self._submit_identity('passport', ' ')
        self.assertIn('error=missing_number', response.url)
        self.assertFalse(document)

    def test_documentation_submit_refuses_invalid_dni(self):
        response, document = self._submit_identity('dni', '12345678A')
        self.assertIn('error=invalid_dni', response.url)
        self.assertFalse(document)

    def test_documentation_upload_prefills_profile_number(self):
        self.student.passport_id = 'XDB123456'
        self._authenticate()
        response = self.url_open(url='/my/documentacion')
        self.assertIn('value="XDB123456"', response.text)

    def test_documentation_cancel(self):
        document = self.env['ems.student.document'].create({
            'partner_id': self.student.id, 'doc_type': 'iban',
            'doc_value': 'ES9121000418450200051332', 'doc_value2': 'Portal Action Tour Student',
            'expiry_date': date.today(),
        })
        self.assertEqual(document.status, 'pending')

        response = self._post('/my/documentacion/cancel/%d' % document.id)

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(document.status, 'pending')

    def test_documentation_download(self):
        document = self.env['ems.student.document'].create({
            'partner_id': self.student.id, 'doc_type': 'other',
            'doc_file': FAKE_PDF, 'doc_file_name': 'other.pdf',
        })
        self._authenticate()
        response = self.url_open(url='/my/documentacion/download/%d' % document.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, base64.b64decode(FAKE_PDF))

    def test_documentation_page_translates_selection_labels(self):
        """The history's type/status labels follow the visitor's language - the template used
        to read the fields' selections raw, which always rendered the English source."""
        self.env['res.lang']._activate_lang('ca_ES')
        self.portal_user.lang = 'ca_ES'
        # Set on purpose rather than relying on i18n/ca_ES.po, so a test database loaded without
        # the Catalan translations still proves the label goes through the translation layer.
        pending = self.env.ref('ems.selection__ems_student_document__status__pending')
        pending.with_context(lang='ca_ES').name = 'Etiqueta traduïda pendent'
        self.env['ems.student.document'].create({
            'partner_id': self.student.id, 'doc_type': 'other',
            'doc_file': FAKE_PDF, 'doc_file_name': 'other.pdf',
        })
        self._authenticate()
        response = self.url_open(url='/my/documentacion')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Etiqueta traduïda pendent', response.text)
