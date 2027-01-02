import json

from odoo.http import Request
from odoo.tests.common import HttpCase, tagged
from odoo.tools import mute_logger

from .common import mock_outgoing_email, next_student_id


@tagged('post_install', '-at_install')
class TestPortalClientCalls(HttpCase):
    """What a portal account gets from the server when it calls it directly, without the portal's
    pages: its own (and its children's) records to read, as the pages show them, and nothing to
    write. Every call goes through the real endpoint, as a plain portal user."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.family, cls.child, cls.other, cls.other_family = cls.env['res.partner'].create([
            {'name': 'Calls Family', 'contact_type': 'family', 'email': 'calls.family@example.com'},
            {'name': 'Calls Child', 'contact_type': 'student', 'student_id': next_student_id()},
            {'name': 'Calls Other', 'contact_type': 'student', 'student_id': next_student_id()},
            {'name': 'Calls Other Family', 'contact_type': 'family'},
        ])
        father = cls.env.ref('ems.relation_type_father')
        cls.own_relation, cls.other_relation = cls.env['res.partner.relation'].create([
            {'left_partner_id': cls.family.id, 'type_id': father.id, 'right_partner_id': cls.child.id},
            {'left_partner_id': cls.other_family.id, 'type_id': father.id, 'right_partner_id': cls.other.id},
        ])
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Calls Family', 'login': 'test_calls_family', 'password': 'test_calls_family',
            'partner_id': cls.family.id, 'lang': 'en_US',
            'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        course = cls.env.company.current_course_id or cls.env['ems.course'].search([], limit=1)
        template = cls.env['ems.authorization.template'].create({
            'name': 'Calls authorization', 'legal_text': 'Text', 'sendable_during_course': True, 'apply_on_enrollment': False,
            'field_ids': [(0, 0, {'label': 'Calls question'})],
        })
        cls.own_authorization, cls.other_authorization = cls.env['ems.authorization'].create([
            {'template_id': template.id, 'partner_id': student.id, 'course_id': course.id}
            for student in (cls.child, cls.other)])
        cls.own_response, cls.other_response = cls.env['ems.authorization.response'].create([
            {'authorization_id': authorization.id, 'field_id': template.field_ids.id, 'value': 'An answer'}
            for authorization in (cls.own_authorization, cls.other_authorization)])

    def _call(self, model, method, *args, **kwargs):
        """The JSON answer ('result' or 'error') to a direct call from the portal account."""
        self.authenticate('test_calls_family', 'test_calls_family')
        with mute_logger('odoo.http', 'odoo.sql_db'):
            response = self.url_open(
                f'/web/dataset/call_kw/{model}/{method}', headers={'Content-Type': 'application/json'},
                data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
                    'model': model, 'method': method, 'args': args, 'kwargs': kwargs}}))
        return response.json()

    def _assert_refused(self, model, method, *args, **kwargs):
        answer = self._call(model, method, *args, **kwargs)
        self.assertIn('error', answer, f'{model}.{method}')
        self.assertEqual(answer['error']['data']['name'], 'odoo.exceptions.AccessError', f'{model}.{method}')

    def _ids(self, model):
        return self._call(model, 'search', [])['result']

    def test_reads_only_its_own_relations(self):
        self.assertEqual(self._ids('res.partner.relation'), self.own_relation.ids)
        both = self.env['res.partner.relation.all'].search([('this_partner_id', '=', self.family.id)])
        ids = self._ids('res.partner.relation.all')
        self.assertTrue(set(both.ids) <= set(ids))
        partners = self.env['res.partner.relation.all'].browse(ids)
        self.assertTrue(all(self.family in (row.this_partner_id | row.other_partner_id) for row in partners))

    def test_reads_only_its_childrens_answers(self):
        self.assertEqual(self._ids('ems.authorization.response'), self.own_response.ids)
        self.assertEqual(self._ids('ems.authorization'), self.own_authorization.ids)

    def test_answers_only_through_the_page(self):
        for model, record, vals in (
                ('ems.authorization', self.own_authorization, {'status': 'yes'}),
                ('ems.authorization', self.other_authorization, {'status': 'yes'}),
                ('ems.authorization.response', self.own_response, {'value': 'Another'}),
                ('ems.authorization.response', self.other_response, {'value': 'Another'})):
            self._assert_refused(model, 'write', record.ids, vals)
        self._assert_refused('ems.authorization.response', 'create', {
            'authorization_id': self.other_authorization.id, 'field_id': self.other_response.field_id.id, 'value': 'New'})

    def test_server_helpers_are_not_offered(self):
        line = self.env['ems.attendance_session_line'].search([], limit=1)
        for model, method, *args in (
                ('res.partner', 'get_portal_authorizations', self.other.ids),
                ('res.partner', 'get_portal_enrollment_ids', self.other.ids),
                ('res.partner', 'get_portal_enrollment', self.other.ids, False),
                ('res.partner', 'get_portal_inner_circle_ids', self.other.ids),
                ('ems.grade_claim', 'ems_file_from_portal', self.other.id, self.family.id, 'final-1', 'Reason'),
                ('ems.attendance_justification', 'get_current_justification_by_student', '2026-10-01', '2026-11-01'),
                ('ems.attendance_session_header', 'get_issue_status', [], line.id)):
            self._assert_refused(model, method, *args)

    def test_no_call_evaluates_text_on_the_server(self):
        # The report cells are read by field path: nothing takes an expression from the caller.
        for method in ('report_eval', '_ems_report_value'):
            self.assertIn('error', self._call('ems.attendance_session_line', method, [], '1 + 1'), method)

    def test_staff_notes_about_the_student_stay_with_the_staff(self):
        self.user.write({'partner_id': self.env['res.partner'].create({
            'name': 'Calls Adult', 'contact_type': 'student', 'student_id': next_student_id()}).id})
        for name in ('withdrawal_expected_date', 'withdrawal_expected_note', 'withdrawal_expected_by_id'):
            self._assert_refused('res.partner', 'read', self.user.partner_id.ids, [name])
        self.assertEqual(self._call('res.partner', 'read', self.user.partner_id.ids, ['name'])['result'][0]['name'], 'Calls Adult')

    def test_the_page_still_answers_an_authorization(self):
        self.authenticate('test_calls_family', 'test_calls_family')
        question = f'field_response_{self.own_response.field_id.id}'
        for authorization in (self.own_authorization, self.other_authorization):
            self.url_open(f'/my/gestion-matriculas/authorize/{authorization.id}', data={
                'decision': 'yes', question: 'From the page', 'csrf_token': Request.csrf_token(self)})
        self.assertEqual(self.own_authorization.status, 'yes')
        self.assertEqual(self.own_authorization.response_field_ids.value, 'From the page')
        self.assertEqual(self.other_authorization.status, 'pending')
