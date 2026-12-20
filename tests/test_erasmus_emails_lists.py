import base64
import html
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user
from .test_erasmus import PDF, upload
from .test_erasmus_grant import ErasmusGrantCase
from .test_erasmus_group_mobility import ErasmusGroupMobilityCase
from .test_erasmus_pocket_money import ErasmusPocketMoneyCase
from .test_erasmus_resolution import ErasmusResolutionCase
from .test_erasmus_staff import ErasmusStaffCase


def mail_text(mails):
    """The emails' bodies on one line, to look for a sentence the template breaks in two."""
    return " ".join(html.unescape(" ".join(mails.mapped('body_html'))).split())


@tagged('post_install', '-at_install')
class TestErasmusEmailsLists(ErasmusResolutionCase):
    """Issue #1046 - the calls: the receipt, the claims, the interview notice and an outdated list."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.student | cls.second).lang = 'en_US'

    def _claims(self, **delta):
        self.call.claims_deadline = fields.Datetime.now() + timedelta(**delta)

    def _line(self, resolution, application):
        return resolution.line_ids.filtered(lambda line: line.application_id == application)

    # --- 1. the receipt ---

    def test_the_receipt_counts_the_confidential_documents_without_naming_them(self):
        family = self.env['res.partner'].create({
            'name': 'Receipt Test Mother', 'contact_type': 'family', 'email': 'receipt.mother@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'right_partner_id': self.student.id,
            'type_id': self.env.ref('ems.relation_type_mother').id})
        self.authorization.unlink()
        self.call.document_ids = [(0, 0, {'name': 'Health report', 'requirement': 'optional', 'confidential': True})]
        health = self.call.document_ids.filtered(lambda document: document.name == 'Health report')
        self.student.birth_date = '2015-01-01'
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        upload(application, self.cv, name='my-cv.pdf')
        upload(application, self.evidence, name='disability-report.pdf')
        application.action_submit()
        mail = self._mails(application)
        self.assertEqual(mail.email_cc, 'receipt.mother@example.com')
        text = mail_text(mail)
        self.assertIn('Europass CV: my-cv.pdf', text)
        self.assertIn('1 confidential document', text)
        self.assertNotIn(self.evidence.name, text)
        self.assertNotIn('disability-report', text)
        upload(application, health, name='health-report.pdf')
        before = self._mails(application)
        application.action_submit()
        text = mail_text(self._mails(application) - before)
        self.assertIn('2 confidential documents', text)
        self.assertNotIn('ealth', text)

    def test_the_receipt_without_confidential_documents_says_nothing_of_them(self):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        upload(application, self.cv, name='my-cv.pdf')
        application.action_submit()
        text = mail_text(self._mails(application))
        self.assertIn('Europass CV: my-cv.pdf', text)
        self.assertNotIn('confidential', text)

    # --- 2. the claims against the provisional resolution ---

    def _excluded_and_ranked(self):
        """The first student excluded, the second ranked; the admission list published."""
        first, second = self._scored_call()
        self._publish('admission')
        first.exclusion_reason = 'Did not attend the interview'
        first.action_exclude()
        return first, second

    def test_whoever_can_claim_is_told_so_with_the_deadline(self):
        """Excluded, selected and reserve alike: the email and the portal's next step say what the
        portal lets them do, and the portal stops saying it once the deadline has passed."""
        for excluded in (True, False):
            with self.subTest(excluded=excluded), self.cr.savepoint() as savepoint:
                applications = self._excluded_and_ranked() if excluded else self._scored_call()
                if not excluded:
                    self._publish('admission')
                self._claims(days=5)
                resolution = self._resolution('provisional')
                resolution.action_prepare()
                resolution.action_publish()
                deadline = self.call._ems_local_format(self.call.claims_deadline)
                self.assertEqual(
                    [self._line(resolution, application).result for application in applications],
                    ['excluded', 'selected'] if excluded else ['selected', 'reserve'])
                for application in applications:
                    self.assertEqual(application._ems_portal_claimable(), resolution)
                    text = mail_text(self._mails(self._line(resolution, application)))
                    self.assertIn(f"you can claim on the school portal until <strong>{deadline}</strong>", text)
                    nxt = application.with_context(lang='en_US')._ems_portal_progress()['next']
                    self.assertIn("you can claim", nxt['text'])
                    self.assertEqual((nxt['deadline'], nxt['level']), (self.call.claims_deadline, 'warning'))
                if excluded:
                    self.assertIn('Did not attend the interview',
                                  applications[0]._ems_portal_progress()['next']['text'], "The reason too.")
                self._claims(minutes=-1)
                for application in applications:
                    self.assertFalse(application._ems_portal_claimable())
                    nxt = application.with_context(lang='en_US')._ems_portal_progress()['next']
                    self.assertNotIn("claim", nxt['text'])
                    self.assertFalse(nxt['deadline'])
                savepoint.rollback()

    def test_the_admission_and_definitive_lists_say_nothing_of_claiming(self):
        first, _second = self._excluded_and_ranked()
        self._publish('provisional')
        definitive = self._publish('definitive')
        admission = self.call.resolution_ids.filtered(lambda resolution: resolution.kind == 'admission')
        for resolution in (admission, definitive):
            self.assertNotIn('you can claim', mail_text(self._mails(self._line(resolution, first))))

    def test_excluded_once_the_provisional_is_out_can_claim_until_the_deadline(self):
        """Their provisional result can still be claimed against, so the exclusion email says so."""
        first, second = self._scored_call()
        self._publish('admission')
        self._publish('provisional')
        self._claims(days=5)
        template = self.env.ref('ems.email_template_erasmus_application_excluded')
        for application, claimable in ((first, True), (second, False)):
            if not claimable:
                self._claims(minutes=-1)
            application.exclusion_reason = 'Left the school'
            application.action_exclude()
            body = " ".join(template.with_context(lang='en_US')._render_field(
                'body_html', application.ids)[application.id].split())
            self.assertEqual('you can claim on the school portal until' in body, claimable)
            self.assertEqual('talk to the Erasmus team' in body, not claimable)

    def test_a_provisional_list_needs_a_future_claims_deadline(self):
        self._scored_call()
        self._publish('admission')
        resolution = self._resolution('provisional')
        resolution.action_prepare()
        for deadline in (False, fields.Datetime.now() - timedelta(minutes=1)):
            self.call.claims_deadline = deadline
            with self.assertRaisesRegex(UserError, 'claims deadline'):
                resolution.action_publish()
        self.assertEqual(resolution.state, 'draft')
        self._claims(days=1)
        resolution.action_publish()
        self.assertEqual(resolution.state, 'published')

    # --- 4. the interview notice ---

    def test_the_interview_notice_is_recorded_only_for_who_was_sent_it(self):
        first, second = self._admitted(), self._admitted(self.second)
        self.call.action_close()
        self.second.write({'email': False, 'student_email': False})
        wizard = self.env['ems.erasmus.interview.schedule'].with_user(self.erasmus_user).with_context(
            active_id=self.call.id).create({'date_start': fields.Datetime.now() + timedelta(days=3), 'duration': 20,
                                            'place': 'Room 12', 'evaluator_ids': [(6, 0, self.evaluator_1.ids)]})
        action = wizard.action_confirm()
        self.assertTrue(first.interview_call_date)
        self.assertFalse(second.interview_call_date, "Nothing was sent.")
        self.assertIn('Room 12', mail_text(self._mails(first)))
        self.assertEqual((action['tag'], action['params']['type']), ('display_notification', 'warning'))
        self.assertIn(self.second.name, action['params']['message'])
        self.assertNotIn(self.student.name, action['params']['message'])
        self.assertEqual(action['params']['next'], {'type': 'ir.actions.act_window_close'}, "The dialog closes.")
        # From the application's own form too; with an address there is nothing to warn about.
        self.assertIn(self.second.name, second.action_send_interview_call()['params']['message'])
        self.assertFalse(second.interview_call_date)
        self.second.student_email = 'erasmus.second@example.com'
        self.assertFalse(second.action_send_interview_call())
        self.assertTrue(second.interview_call_date)

    # --- 5. an outdated list ---

    def test_an_outdated_list_is_not_published_until_it_is_updated(self):
        first, second = self._scored_call()
        self._publish('admission')
        self._claims(days=5)
        resolution = self._resolution('provisional')
        resolution.action_prepare()
        second.write({'language_level': 'c2', 'fewer_opportunities_check': 'yes'})  # goes ahead of the first
        with self.assertRaisesRegex(UserError, r'\b2\b'):
            resolution.action_publish()
        self.assertEqual(resolution.state, 'draft')
        self.assertFalse(self._mails(resolution.line_ids))
        self.assertEqual(self._line(resolution, first).rank, 1, "The team updates the list, not the publication.")
        resolution.action_prepare()
        resolution.action_publish()
        self.assertEqual((resolution.state, self._line(resolution, second).rank), ('published', 1))

    def test_one_more_or_one_less_also_makes_a_list_outdated(self):
        first = self._admitted()
        second = self._admitted(self.second)
        self.call.action_close()
        resolution = self._resolution('admission')
        resolution.action_prepare()
        second.exclusion_reason = 'Documents missing'
        second.action_exclude()
        with self.assertRaisesRegex(UserError, r'\b1\b'):
            resolution.action_publish()
        resolution.action_prepare()
        second.exclusion_reason = 'Documents missing: the CV'
        with self.assertRaises(UserError, msg="What the applicant reads changed."):
            resolution.action_publish()
        resolution.action_prepare()
        self._line(resolution, first).sudo().unlink()
        with self.assertRaisesRegex(UserError, r'\b1\b'):
            resolution.action_publish()


@tagged('post_install', '-at_install')
class TestErasmusStaffProvisionalEmail(ErasmusStaffCase):

    def test_an_excluded_teacher_is_told_to_claim_in_ems(self):
        """Issue #1046: staff never use the portal, so they are sent where they can claim."""
        application = self._apply(0)
        application.partner_id.lang = 'en_US'
        self.staff_call.action_close()
        application.exclusion_reason = 'Not eligible'
        application.action_exclude()
        self._publish('admission')
        provisional = self._publish('provisional')
        mail = self.env['mail.mail'].search([
            ('model', '=', application._name), ('res_id', '=', application.id),
            ('subject', 'like', provisional.with_context(lang='en_US').name)])
        self.assertIn('you can claim in EMS until', mail_text(mail))


@tagged('post_install', '-at_install')
class TestErasmusGroupProvisionalEmail(ErasmusGroupMobilityCase):
    """Issue #1046 - a group mobility's provisional list: the same word as its PDF for the number, and
    the claim, whatever the result."""

    def _provisional_emails(self):
        registrations = self._ranked()
        self.students.lang = 'en_US'
        registrations[9].with_user(self.coordinator_user).write(
            {'result_override': 'excluded', 'override_reason': 'Serious conduct record'})
        self.mobility.with_user(self.leader_user).action_submit_proposal()
        self._publish_provisional()
        lines = self.mobility.resolution_ids.line_ids
        return {registration: mail_text(self.env['mail.mail'].search([
            ('model', '=', lines._name),
            ('res_id', '=', lines.filtered(lambda line: line.group_registration_id == registration).id)]))
            for registration in registrations}

    def test_ranked_by_the_score(self):
        emails = self._provisional_emails()
        deadline = self.env['ems.erasmus.call']._ems_local_format(self.mobility.claims_deadline)
        for registration, text in emails.items():
            self.assertTrue(registration._ems_portal_claimable())
            self.assertIn(f"you can claim on the school portal until <strong>{deadline}</strong>", text)
        first, *_others, excluded = emails
        self.assertIn('Position <strong>1</strong>, score <strong>9.00</strong>', emails[first])
        self.assertNotIn('average', emails[first])
        self.assertIn('Serious conduct record', emails[excluded])

    def test_ranked_by_the_average(self):
        self.mobility.sudo().rank_by_score = False
        emails = self._provisional_emails()
        first = next(iter(emails))
        self.assertIn('Position <strong>1</strong>, average <strong>9.00</strong>', emails[first])
        self.assertNotIn('score <strong>', emails[first])


@tagged('post_install', '-at_install')
class TestErasmusTransferTotal(ErasmusGrantCase):
    """Issue #1046 - the transfer dialog: what it lists and adds up is what it registers."""

    def _open(self, records):
        action = records.with_user(self.secretary_user).action_register_transfer()
        return self.env['ems.erasmus.transfer.wizard'].with_user(self.secretary_user).with_context(action['context']).create(
            {'receipt': base64.b64encode(PDF), 'receipt_filename': 'receipt.pdf', 'reference': 'TR-TEST-1'})

    def _check(self, paid, to_pay):
        """`paid`, already paid, selected with `to_pay`: only the second is listed, added and registered."""
        records = paid | to_pay
        self._open(paid).action_confirm()
        paid_date = fields.Date.from_string('2026-01-15')
        paid.sudo().paid_date = paid_date
        wizard = self._open(records)
        self.assertEqual([found for found in wizard._ems_records() if found], [to_pay])
        self.assertEqual(wizard.total, sum(to_pay.mapped('amount')))
        wizard.action_confirm()
        self.assertEqual(set(records.mapped('state')), {'paid'})
        self.assertEqual(set(paid.mapped('paid_date')), {paid_date}, "Untouched.")
        with self.assertRaises(UserError, msg="Nothing left to pay: no empty dialog."):
            records.with_user(self.secretary_user).action_register_transfer()

    def test_payments(self):
        first, second = self._preparing()
        first.grant_amount, second.grant_amount = 1000, 700
        (first | second).prefinancing_percent = 100
        (first | second).action_request_prefinancing()
        self._check(first.payment_ids, second.payment_ids)

    def test_invoices(self):
        first, second = self._preparing()
        self._check(self._invoice(first, 300), self._invoice(second, 120.5, name='F-TEST-2'))


@tagged('post_install', '-at_install')
class TestErasmusPocketMoneyTransferTotal(ErasmusPocketMoneyCase):
    _open = TestErasmusTransferTotal._open
    _check = TestErasmusTransferTotal._check

    def test_pocket_money(self):
        self._ready()
        payments = self._request()
        self._check(payments[:3], payments[3:])


@tagged('post_install', '-at_install')
class TestErasmusEmailsListsTour(HttpCase, ErasmusResolutionCase):
    """Issue #1046 - the same from the screens, each as the least privileged role that does it."""

    def test_interview_notice_without_an_address_tour(self):
        technician = create_role_user(self, 'erasmus', 'test_erasmus_notice_technician')
        first, second = self._admitted(), self._admitted(self.second)
        self.call.action_close()
        self.second.write({'email': False, 'student_email': False})
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}',
                        'ems_erasmus_interview_notice_no_address', login=technician.login)
        self.assertEqual((bool(first.interview_call_date), bool(second.interview_call_date)), (True, False))

    def test_outdated_list_tour(self):
        _first, second = self._scored_call()
        self._publish('admission')
        self.call.claims_deadline = fields.Datetime.now() + timedelta(days=7)
        resolution = self._resolution('provisional')
        resolution.action_prepare()
        second.write({'language_level': 'c2', 'fewer_opportunities_check': 'yes'})
        self.start_tour(f'/odoo/action-ems.action_erasmus_resolution/{resolution.id}', 'ems_erasmus_outdated_list',
                        login=self.erasmus_user.login)
        self.assertEqual(resolution.state, 'published')

    def test_an_excluded_student_reads_on_the_portal_that_they_can_claim(self):
        application = self._admitted()
        self.call.action_close()
        self._publish('admission')
        application.exclusion_reason = 'Did not attend the interview'
        application.action_exclude()
        self._publish('provisional')
        login = 'test_erasmus_excluded_student'
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': self.student.name, 'login': login, 'password': login, 'partner_id': self.student.id,
            'lang': 'en_US', 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self.authenticate(login, login)
        for days in (5, -1):
            self.call.claims_deadline = fields.Datetime.now() + timedelta(days=days)
            page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
            self.assertIn('Reason: Did not attend the interview', page)
            self.assertEqual('interview. If you disagree, you can claim.' in page, days > 0, "What to do now.")
            self.assertEqual('o_ems_erasmus_claim"' in page, days > 0, "The form to claim.")


@tagged('post_install', '-at_install')
class TestErasmusTransferTotalTour(HttpCase, ErasmusGrantCase):

    def test_only_what_is_to_pay_tour(self):
        first, second = self._preparing()
        first.grant_amount, second.grant_amount = 1000, 700
        (first | second).prefinancing_percent = 100
        (first | second).action_request_prefinancing()
        self._transfer(first.payment_ids, self.secretary_user)
        self.start_tour('/odoo/action-ems.action_erasmus_payment', 'ems_erasmus_transfer_only_to_pay',
                        login=self.secretary_user.login)
        self.assertEqual(second.payment_ids.state, 'paid')
