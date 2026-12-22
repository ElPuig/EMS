import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

from .common import mock_outgoing_email
from .test_erasmus import PDF, create_erasmus_fixtures

NEW_PDF = b'%PDF-1.4 the corrected rules'


@tagged('post_install', '-at_install')
class TestErasmusCallTools(TransactionCase):
    """Issue #1045 - the rules of a published call corrected with a reason."""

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

    # --- who ----------------------------------------------------------------------------------

    def test_only_the_erasmus_team(self):
        for user in (self.hos_user, self.teacher_user):
            call = self.call.with_user(user)
            with self.assertRaises(AccessError):
                call.action_replace_rules()
            with self.assertRaises(AccessError):
                self._replace(user=user, description='<p>Other</p>')
