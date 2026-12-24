import importlib.util
from datetime import date, timedelta
from pathlib import Path

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged

from .test_erasmus import PDF, publish_resolution
from .test_erasmus_mobility import ErasmusStaffMobilityCase
from .test_erasmus_staff import STAFF_PLAN


@tagged('post_install', '-at_install')
class TestErasmusStaffBackend(ErasmusStaffMobilityCase):
    """The 2026-11-04 review: staff apply to a staff call, follow their application and prepare
    their mobility in the backend, reading only their own records; the portal is for students and
    families only."""

    def _as(self, index=0):
        return self.env(user=self.staff_users[index])

    def _wizard(self, env, model, values=None, **defaults):
        return env[model].with_context(**{f'default_{key}': value for key, value in defaults.items()}).create(
            values or {})

    def _apply_in_backend(self, index=0):
        """The application opened from the call: its form while it is a draft."""
        env = self._as(index)
        action = env['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()
        if action['res_model'] == 'ems.erasmus.staff.application.wizard':
            return env[action['res_model']].browse(action['res_id']).application_id
        return env['ems.erasmus.application'].browse(action['res_id'])

    def test_a_teacher_sees_the_published_staff_calls_open_to_them(self):
        Call = self._as()['ems.erasmus.call']
        self.assertEqual(Call.search([('staff_mine', '=', True)]), self.staff_call)
        draft = self.env['ems.erasmus.call'].create({**self.staff_call.copy_data()[0], 'name': 'Test Draft Staff Call'})
        visible = Call.search([])
        self.assertIn(self.staff_call, visible)
        self.assertFalse((self.call | draft) & visible, "Neither the students' call nor a staff call in draft.")
        self.assertFalse(self.env(user=self.panel_teacher)['ems.erasmus.call'].search([('staff_mine', '=', True)]),
                         "No employee file that can apply.")
        # Their groups' rules add up: the Head of Studies (also a teacher) and the team still read every call.
        for user in (self.hos_user, self.erasmus_user):
            self.assertIn(self.call, self.env(user=user)['ems.erasmus.call'].search([]))

    def test_apply_fill_in_and_submit_from_the_backend(self):
        env = self._as()
        apply = env['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()
        self.assertEqual((apply['res_model'], apply['target']), ('ems.erasmus.staff.application.wizard', 'current'),
                         "A draft opens where it is written (issues #802 and #1065).")
        wizard = env[apply['res_model']].browse(apply['res_id'])
        self.assertTrue(wizard.open_application)
        application = wizard.application_id
        self.assertEqual((application.state, application.partner_id), ('draft', self.staff_users[0].partner_id))
        self.assertEqual(self._apply_in_backend(), application, "The same application, opened again.")
        self.assertTrue(application.staff_editable)
        self.assertFalse(application.staff_answered, "No empty answers shown on the application.")
        self.assertEqual(application.with_context(lang='en_US').staff_next_step,
                         "Complete your application and submit it.")
        wizard.write({**STAFF_PLAN, 'declared_centre_start_date': date(2015, 9, 17), 'support_needs': 'Test need',
                      'declared_language_level': 'c1'})
        opened = wizard.action_save()
        self.assertEqual((opened['res_model'], opened['res_id']), ('ems.erasmus.application', application.id),
                         "Saved from the call: the application opens.")
        self.assertTrue(application.staff_answered)
        self.assertEqual(env['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()['res_model'],
                         'ems.erasmus.staff.application.wizard', "Still a draft: its form opens again.")
        self.assertEqual(application.sudo().support_needs, 'Test need')
        self.assertEqual(application.staff_support_needs, 'Test need', "The applicant reads their own answer.")
        self.assertEqual(application.declared_centre_start_date, date(2015, 9, 1), "The month counts.")
        with self.assertRaises(UserError):
            application.action_staff_submit()  # the identity document is required
        line = application.document_ids.filtered(lambda line: line.call_document_id == self.id_document)
        self.assertTrue(line.staff_can_upload)
        upload = self._wizard(env, 'ems.erasmus.staff.document.wizard', line_id=line.id)
        upload.attachment_ids = env['ir.attachment'].create({'name': 'id.pdf', 'raw': PDF})
        upload.action_confirm()
        self.assertEqual(line.attachment_ids.mapped('name'), ['id.pdf'])
        self._wizard(env, 'ems.erasmus.staff.application.wizard', application_id=application.id).action_save_submit()
        self.assertEqual(application.state, 'submitted')
        self.assertEqual(env['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()['res_id'],
                         application.id, "Submitted: the application itself opens.")

    def test_a_declared_level_needs_its_certificate_to_submit(self):
        """adriamt, 2026-12-23: with the documents a new staff call brings, no certificate, no submitting."""
        self.staff_call.document_ids.unlink()
        self.staff_call.document_ids = self.staff_call._ems_staff_documents()
        application = self._apply_in_backend()
        wizard = self._wizard(self._as(), 'ems.erasmus.staff.application.wizard', application_id=application.id)
        wizard.write({**STAFF_PLAN, 'declared_centre_start_date': date(2015, 9, 17)})
        certificate = application.document_ids
        for level, required in ((False, False), ('none', False), ('b2', True), ('c1', True), ('c2', True)):
            wizard.declared_language_level = level
            self.assertEqual((certificate.is_required, certificate.name in (wizard.missing_html or '')),
                             (required, required), level)
        with self.assertRaisesRegex(UserError, certificate.name):
            wizard.action_save_submit()
        self.assertEqual(application.state, 'draft')
        certificate.sudo()._ems_add_files([('c2.pdf', PDF)])
        wizard.action_save_submit()
        self.assertEqual(application.state, 'submitted')

    def test_the_upgrade_requires_the_certificate_in_existing_staff_calls(self):
        path = Path(__file__).parent.parent / 'migrations' / '18.0.0.59.1' / 'pre-migrate.py'
        spec = importlib.util.spec_from_file_location('ems_migration_1066', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        application = self._apply_in_backend()
        document = self.staff_certificate
        document.name = 'Language certificates'
        for call_state, state, expected in (('published', 'submitted', 'language_declared'),
                                            ('closed', 'submitted', 'optional'),
                                            ('closed', 'admitted', 'language_declared')):
            document.requirement = 'optional'
            application.sudo().state = state
            self.staff_call.state = call_state
            self.env.flush_all()
            migration._require_staff_language_certificate(self.env.cr)
            self.env.invalidate_all()
            self.assertEqual(document.requirement, expected, (call_state, state))
        self.assertEqual(self.id_document.requirement, 'required')

    def test_a_form_half_written_is_only_its_authors(self):
        """Issue #1065: the form keeps the answers while they are written: nobody else opens it by RPC."""
        application = self._apply_in_backend(0)
        Form = self.env['ems.erasmus.staff.application.wizard']
        form = Form.with_user(self.staff_users[0]).create({'application_id': application.id,
                                                           'support_needs': 'Something personal'})
        form.write({'support_needs': 'Something else'})
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(form.support_needs, 'Something else')
        for user in (self.staff_users[1], self.hos_user, self.erasmus_user):
            theirs = Form.with_user(user).browse(form.id)
            if Form.with_user(user).has_access('read'):
                self.assertFalse(Form.with_user(user).search([('id', '=', form.id)]))
            with self.assertRaises(AccessError):
                theirs.read(['support_needs'])
            with self.assertRaises(AccessError):
                theirs.write({'support_needs': 'Changed'})
            with self.assertRaises(AccessError):
                theirs.unlink()

    def test_every_form_a_teacher_opens_is_only_its_authors(self):
        """The same for the rest: a claim, a self-assessment, a bank account..."""
        groups = self.env.ref('ems.group_teacher') | self.env.ref('ems.group_erasmus_group_teacher')
        access = self.env['ir.model.access'].search([('group_id', 'in', groups.ids), ('perm_read', '=', True),
                                                     ('model_id.model', '=like', 'ems.erasmus.%')])
        forms = access.model_id.filtered(lambda model: self.env[model.model]._transient)
        self.assertIn('ems.erasmus.staff.claim.wizard', forms.mapped('model'))
        for model in forms:
            rules = model.rule_ids.filtered(lambda rule: rule.groups & groups)
            self.assertEqual(set(rules.mapped('domain_force')), {"[('create_uid', '=', user.id)]"}, model.model)

    def _open_form(self, env, action, values):
        """The form a button opened, filled in by its author."""
        return env[action['res_model']].with_context(**action['context']).create(values)

    def test_the_commitment_and_self_assessment_forms_are_completed_by_their_author(self):
        """Issue #1065: with every form only its author's, the author still completes it."""
        self.staff_call.commitment_text = '<p>Test commitment</p>'
        self.staff_call.self_assessment_question_ids = [(0, 0, {'name': 'Test question', 'kind': 'rating'})]
        mobility = self._validated_staff()
        env = self._as()
        own = env['ems.erasmus.mobility'].browse(mobility.id)
        self._open_form(env, own.action_staff_commitment(), {'accepted': True}).action_confirm()
        self.assertFalse(mobility.commitment_pending)
        today = self.env['ems.datetime_utils'].get_local_today()
        mobility.write({'date_start': today - timedelta(days=2), 'date_end': today + timedelta(days=2)})
        own.invalidate_recordset()
        form = self._open_form(env, own.action_staff_self_assessment(), {})
        for line in form.line_ids:
            line.write({'rating': '4'} if line.kind == 'rating' else {'text': 'Test answer'})
        form.action_confirm()
        self.assertEqual(mobility.self_assessment_ids.mapped('week'), [1])

    def test_the_claim_form_is_completed_by_its_author(self):
        applications = self._admitted(0), self._admitted(1)
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        for application, seniority in zip(applications, ('y5', 'y2')):
            self._rate(application, '1', '1')
            self._complete(application, seniority=seniority)
        for kind in ('admission', 'provisional'):
            publish_resolution(self.env['ems.erasmus.resolution'].with_user(self.erasmus_user).create({
                'call_id': self.staff_call.id, 'kind': kind}))
        self.staff_call.claims_deadline = fields.Datetime.now() + timedelta(days=7)
        env = self._as()
        application = env['ems.erasmus.application'].browse(applications[0].id)
        self._open_form(env, application.action_staff_claim(), {'description': 'Test claim'}).action_confirm()
        claim = self.env['ems.erasmus.claim'].search([('application_id', '=', applications[0].id)])
        self.assertEqual(claim.mapped('description'), ['Test claim'])

    def test_a_teacher_reads_and_changes_only_their_own_application(self):
        mine, other = self._apply_in_backend(0), self._apply_in_backend(1)
        env = self._as(0)
        self.assertEqual(env['ems.erasmus.application'].search([]), mine)
        with self.assertRaises(AccessError):
            env['ems.erasmus.application'].browse(other.id).call_id
        for action in ('action_staff_edit', 'action_staff_submit', 'action_staff_claim'):
            with self.assertRaises(AccessError):
                getattr(env['ems.erasmus.application'].browse(other.id), action)()
        with self.assertRaises(AccessError):
            self._wizard(env, 'ems.erasmus.staff.application.wizard', application_id=other.id)
        with self.assertRaises(AccessError):
            env['ems.erasmus.application'].browse(mine.id).proposal_a = 'Written by hand'
        with self.assertRaises(AccessError):
            env['ems.erasmus.application'].browse(mine.id).action_admit()
        # Rules add up across groups: the Head of Studies, also a teacher, still reads them all.
        self.assertEqual(self.env(user=self.hos_user)['ems.erasmus.application'].search(
            [('call_id', '=', self.staff_call.id)]), mine | other)

    def test_results_offer_and_mobility_from_the_backend(self):
        applications = self._admitted(0), self._admitted(1)
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        for application, seniority in zip(applications, ('y5', 'y2')):
            self._rate(application, '1', '1')
            self._complete(application, seniority=seniority)
        for kind in ('admission', 'provisional', 'definitive'):
            publish_resolution(self.env['ems.erasmus.resolution'].with_user(self.erasmus_user).create({
                'call_id': self.staff_call.id, 'kind': kind}))
        env = self._as()
        application = env['ems.erasmus.application'].browse(applications[0].id)
        self.assertEqual(len(application.resolution_line_ids), 3, "The published lists they are on.")
        self.assertEqual(env['ems.erasmus.resolution.line'].search([]), application.resolution_line_ids,
                         "Never the other applicants' lines.")
        download = application.resolution_line_ids[:1].action_staff_download()
        self.assertTrue(download['url'].startswith('/ems/erasmus/resolution/'))
        self.assertTrue(application.staff_offer_id)
        application.action_staff_accept_offer()
        self.assertEqual(application.state, 'accepted')
        mobility = env['ems.erasmus.mobility'].browse(application.staff_mobility_id.id)
        self.assertEqual(env['ems.erasmus.mobility'].search([]), mobility)
        self.assertTrue(mobility.staff_can_propose)
        proposal = self._wizard(env, 'ems.erasmus.staff.proposal.wizard', {
            'proposal_activity': 'course', 'proposal_host': 'Test Course Provider',
            'proposal_country_id': self.env.ref('base.mt').id, 'proposal_date_start': date(2027, 7, 5),
            'proposal_date_end': date(2027, 7, 9)}, mobility_id=mobility.id)
        with self.assertRaises(UserError):
            proposal.action_confirm()  # the responsible declaration
        proposal.leave_declaration = True
        proposal.action_confirm()
        self.assertEqual((mobility.proposal_state, mobility.proposal_host), ('pending', 'Test Course Provider'))
        self.assertFalse(mobility.staff_can_propose, "Waiting for the Direction.")
        with self.assertRaises(AccessError):
            self._as(1)['ems.erasmus.mobility'].browse(mobility.id).action_staff_renounce()
        self._wizard(env, 'ems.erasmus.staff.renounce.wizard', mobility_id=mobility.id,
                     reason='Test reason').action_confirm()
        self.assertEqual((mobility.state, application.state), ('cancelled', 'renounced'))

    def test_staff_never_use_the_portal(self):
        self._apply_in_backend()
        partner = self.staff_users[0].partner_id
        self.assertFalse(partner._ems_erasmus_portal_visible(), "No Erasmus+ card nor entry on the portal.")
        self.assertTrue(self.student._ems_erasmus_portal_visible())

    def test_staff_emails_and_tasks_open_the_backend(self):
        application = self._apply_in_backend()
        self.assertTrue(application._ems_mail_url().endswith(
            f'/odoo/action-ems.action_erasmus_my_applications/{application.id}'))
        self.assertEqual(application.with_context(lang='en_US')._ems_mail_place(), 'in EMS')
        self.assertTrue(self.staff_call._ems_mail_url().endswith(
            f'/odoo/action-ems.action_erasmus_staff_calls/{self.staff_call.id}'))
        self.assertTrue(self.call._ems_mail_url().endswith(f'/my/erasmus/call/{self.call.id}'),
                        "A students' call still links to the portal.")
        self.assertEqual(application.get_formview_id(access_uid=self.staff_users[0].id),
                         self.env.ref('ems.view_erasmus_application_staff_form').id)
        self.assertNotEqual(application.get_formview_id(access_uid=self.erasmus_user.id),
                            self.env.ref('ems.view_erasmus_application_staff_form').id)
