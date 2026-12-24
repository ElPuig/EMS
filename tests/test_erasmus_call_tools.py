import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

from .common import mock_outgoing_email
from .test_erasmus import PDF, create_erasmus_fixtures, upload

NEW_PDF = b'%PDF-1.4 the corrected rules'


@tagged('post_install', '-at_install')
class TestErasmusCallTools(TransactionCase):
    """Issue #1045 - the rules of a published call corrected with a reason, and the applicants' emails."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.call.sudo().write({'rules_document': base64.b64encode(PDF), 'rules_filename': 'rules.pdf',
                               'description': '<p>The first text</p>'})
        cls.team_call = cls.call.with_user(cls.erasmus_user)

    # --- the rules ----------------------------------------------------------------------------

    def _replace(self, user=None, **vals):
        wizard = self.env['ems.erasmus.call.rules_wizard'].with_user(user or self.erasmus_user).create(
            {'call_id': self.call.id, 'reason': 'A wrong date', **vals})
        wizard.action_replace()
        self.env.invalidate_all()
        return self.call.message_ids[0]

    def test_both_are_replaced_and_the_previous_ones_kept(self):
        mails = self.env['mail.mail'].search_count([])
        note = self._replace(rules_document=base64.b64encode(NEW_PDF), rules_filename='corrected.pdf',
                             description='<p>The second text</p>')
        self.assertEqual(base64.b64decode(self.call.rules_document), NEW_PDF)
        self.assertEqual(self.call.rules_filename, 'corrected.pdf')
        self.assertIn('The second text', self.call.description)
        self.assertIn('A wrong date', note.body)
        self.assertEqual(note.author_id, self.erasmus_user.partner_id)
        self.assertEqual(note.subtype_id, self.env.ref('mail.mt_note'))
        kept = {attachment.name.rsplit('.', 1)[1]: attachment.raw for attachment in note.attachment_ids}
        self.assertEqual(kept['pdf'], PDF)
        self.assertIn(b'The first text', kept['html'])
        self.assertEqual(self.env['mail.mail'].search_count([]), mails, "Nobody is emailed.")

    def test_either_can_change_alone(self):
        note = self._replace(rules_document=base64.b64encode(NEW_PDF), rules_filename='corrected.pdf')
        self.assertEqual(len(note.attachment_ids), 1)
        self.assertIn('The first text', self.call.description)
        note = self._replace(description='<p>The second text</p>')
        self.assertEqual(len(note.attachment_ids), 1)
        self.assertEqual(base64.b64decode(self.call.rules_document), NEW_PDF)
        # A call published without rules: nothing to keep.
        self.call.sudo().write({'rules_document': False, 'rules_filename': False})
        self.assertFalse(self._replace(rules_document=base64.b64encode(NEW_PDF),
                                       rules_filename='corrected.pdf').attachment_ids)

    def test_a_closed_call_too_but_not_a_draft(self):
        self.call.sudo().state = 'closed'
        self._replace(description='<p>Closed</p>')
        self.assertIn('Closed', self.call.description)
        self.call.sudo().state = 'draft'
        with self.assertRaises(UserError):
            self.team_call.action_replace_rules()
        with self.assertRaises(UserError):
            self._replace(description='<p>Draft</p>')

    def test_what_is_refused(self):
        cases = {
            'no reason': {'description': '<p>Other</p>', 'reason': '  '},
            'no change': {},
            'the same PDF': {'rules_document': base64.b64encode(PDF), 'rules_filename': 'again.pdf'},
            'not a PDF': {'rules_document': base64.b64encode(b'text'), 'rules_filename': 'rules.pdf'},
        }
        for name, vals in cases.items():
            with self.subTest(name), self.assertRaises(UserError):
                self._replace(**vals)

    def test_a_direct_write_is_still_refused(self):
        for vals in ({'rules_document': base64.b64encode(NEW_PDF)}, {'description': '<p>Other</p>'}):
            with self.assertRaises(UserError):
                self.team_call.write(vals)

    # --- the applicants' emails ---------------------------------------------------------------

    def _apply(self, partner, submit=True):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, partner)
        if submit:
            upload(application, self.cv)
            if partner == self.minor:
                upload(application, self.authorization)
            application.sudo().action_submit()
        return application

    def _emails(self):
        action = self.team_call.action_copy_applicant_emails()
        return self.env[action['res_model']].with_user(self.erasmus_user).with_context(action['context']).create({})

    def test_the_emails_of_whoever_applied(self):
        self.outsider.write({'main_group_id': self.group.id, 'student_email': 'erasmus.draft@example.com'})
        self._apply(self.outsider, submit=False)
        self.team_call.invalidate_recordset()
        self.assertFalse(self.team_call.has_applicants, "A draft is not an application yet.")
        with self.assertRaises(UserError):
            self.team_call.action_copy_applicant_emails()
        self.student.email = 'personal@example.com'
        self._apply(self.student)
        excluded = self._apply(self.minor)
        excluded.sudo().state = 'excluded'
        self.team_call.invalidate_recordset()
        wizard = self._emails()
        self.assertEqual(wizard.emails, 'erasmus.minor@example.com, erasmus.student@example.com')
        self.assertEqual((wizard.email_count, wizard.without_email), (2, ''))
        # The same address is shown once; whoever has none is named.
        self.minor.student_email = 'ERASMUS.student@example.com'
        self.assertEqual(self._emails().email_count, 1)
        self.minor.student_email = False
        self.assertEqual(self._emails().without_email, self.minor.name)

    # --- who ----------------------------------------------------------------------------------

    def test_only_the_erasmus_team(self):
        self._apply(self.student)
        for user in (self.hos_user, self.teacher_user):
            call = self.call.with_user(user)
            for action in (call.action_replace_rules, call.action_copy_applicant_emails):
                with self.assertRaises(AccessError):
                    action()
            with self.assertRaises(AccessError):
                self._replace(user=user, description='<p>Other</p>')
            with self.assertRaises(AccessError):
                self.env['ems.erasmus.call.emails_wizard'].with_user(user).create({'call_id': self.call.id})
