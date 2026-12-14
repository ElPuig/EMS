from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id

# Templates that are never emailed: texts the tutor copies for Social Services and the Inspection
# (ems.ex_officio_withdrawal._ems_render_copy_text).
COPY_TEXT_TEMPLATES = (
    'email_template_ex_officio_withdrawal_social_services',
    'email_template_ex_officio_withdrawal_inspection',
)


@tagged('post_install', '-at_install')
class TestMailLayout(TransactionCase):
    """Issue #775: every email EMS sends uses its card layout (views/shared/mail_layout/card.xml),
    with the family of its area: the templates through their email_layout_xmlid, the notices to
    staff and the conversations with students and families through the layout they are posted
    with."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mail_transport = mock_outgoing_email(cls)
        cls.sender = create_role_user(cls, 'teacher', 'test_sender_tml', name='TML Sender',
                                      email='sender.tml@example.com')
        cls.student = cls.env['res.partner'].create({
            'name': 'TML Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'email': 'student.tml@example.com',
        })
        cls.provider = cls.env['res.partner'].create({
            'name': 'TML Provider', 'contact_type': 'provider', 'email': 'provider.tml@example.com',
        })

    def _render(self, layout, record=None, author=None):
        message = self.env['mail.message'].sudo().new({
            'body': '<p>TML body</p>', 'author_id': author.id if author else False,
        })
        return str(self.env['ir.qweb']._render(layout, {
            'message': message, 'record': record or self.env['res.partner'], 'company': self.env.company,
        }, minimal_qcontext=True))

    # --- the templates ------------------------------------------------------------------

    def test_every_ems_template_uses_a_card_layout(self):
        data = self.env['ir.model.data'].search([('module', '=', 'ems'), ('model', '=', 'mail.template')])
        templates = self.env['mail.template'].browse(data.filtered(lambda d: d.name not in COPY_TEXT_TEMPLATES).mapped('res_id'))
        self.assertTrue(templates)
        wrong = templates.filtered(lambda template: not (template.email_layout_xmlid or '').startswith('ems.mail_layout_'))
        self.assertFalse(wrong, f"Templates without EMS's card layout: {wrong.mapped('name')}")
        for layout in set(templates.mapped('email_layout_xmlid')):
            self.assertTrue(self.env.ref(layout, raise_if_not_found=False), f"{layout} does not exist")

    def test_a_template_sent_is_wrapped_in_its_family(self):
        template = self.env.ref('ems.email_template_contact_data_request')
        mail = self.env['mail.mail'].browse(template.send_mail(self.student.id, email_values={'email_to': 'student.tml@example.com'}))
        self.assertIn('Secretariat', mail.body_html)
        self.assertIn('Answering this message writes to whoever sent it.', mail.body_html)

    # --- what each family says in its footer ----------------------------------------------

    def test_a_family_meant_to_be_answered_says_so(self):
        body = self._render('ems.mail_layout_coexistence')
        self.assertIn('Answering this message writes to whoever sent it.', body)
        self.assertNotIn('There is no need to reply', body)

    def test_attendance_issues_are_answered_to_the_tutor_walkouts_not_at_all(self):
        issue = self.env['ems.attendance_issue_status'].new({'send_to': 'x@example.com'})
        self.assertIn("Answering this message writes to the student's tutor.", self._render('ems.mail_layout_attendance', issue))
        self.assertIn('There is no need to reply', self._render('ems.mail_layout_attendance'))

    def test_the_enrolment_has_nothing_to_answer(self):
        order = self.env['sale.order'].new({'partner_id': self.student.id})
        self.assertIn('There is no need to reply', self._render('ems.mail_layout_secretariat', order))

    def test_a_staff_notice_is_answered_unless_a_scheduled_action_sent_it(self):
        self.assertIn('Answering this message', self._render('ems.mail_layout_staff', author=self.sender.partner_id))
        self.assertIn('There is no need to reply',
                      self._render('ems.mail_layout_staff', author=self.env.ref('base.partner_root')))

    # --- notices to staff and conversations with contacts ----------------------------------

    def test_ems_notices_to_staff_use_the_staff_family(self):
        self.provider._ems_notify(self.sender.partner_id, 'TML note')
        self.assertEqual(self.provider.message_ids[:1].email_layout_xmlid, 'ems.mail_layout_staff')

    def test_a_comment_to_a_student_uses_the_contacts_family(self):
        message = self.student.message_post(body='TML comment', message_type='comment',
                                            subtype_xmlid='mail.mt_comment')
        self.assertEqual(message.email_layout_xmlid, 'ems.mail_layout_contacts')

    def test_a_note_too_but_not_another_kind_of_contact(self):
        note = self.student.message_post(body='TML note', message_type='comment', subtype_xmlid='mail.mt_note')
        other = self.provider.message_post(body='TML comment', message_type='comment', subtype_xmlid='mail.mt_comment')
        notification = self.student.message_post(body='TML notification')
        self.assertEqual(note.email_layout_xmlid, 'ems.mail_layout_contacts')
        self.assertFalse(other.email_layout_xmlid)
        self.assertFalse(notification.email_layout_xmlid)

    def test_a_layout_chosen_by_the_caller_is_kept(self):
        message = self.student.message_post(body='TML', message_type='comment',
                                            email_layout_xmlid='mail.mail_notification_light')
        self.assertEqual(message.email_layout_xmlid, 'mail.mail_notification_light')

    def test_a_comment_on_a_student_s_enrolment_uses_the_contacts_family(self):
        order = self.env['sale.order'].create({'partner_id': self.student.id})
        message = order.message_post(body='TML comment', message_type='comment', subtype_xmlid='mail.mt_comment')
        self.assertEqual(message.email_layout_xmlid, 'ems.mail_layout_contacts')
