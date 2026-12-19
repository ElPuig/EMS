import re
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.addons.base.models.ir_actions import IrActionsServer
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import file_open

from .common import create_role_user, mock_outgoing_email
from .test_erasmus import PDF, create_erasmus_fixtures
from .test_erasmus_scoring import ErasmusScoringCase, score_interview
from .test_erasmus_staff import STAFF_PLAN, ErasmusStaffCase, create_staff_call_fixtures


@tagged('post_install', '-at_install')
class TestErasmusQuickFixesStaff(ErasmusStaffCase):
    """Issue #999 - the staff call: the committee's progress, the identity document required to
    apply, and what an incomplete score lacks."""

    def test_plan_ratings_counter_done_of_total(self):
        first, second = self._admitted(0), self._admitted(1)
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        total = len((first | second).plan_rating_ids)
        self.assertEqual(self.staff_call.plan_rating_count, total)
        self.assertEqual(self.staff_call.plan_rating_done_count, 0)
        self._rate(first, '1', '1')
        self.staff_call.invalidate_recordset(['plan_rating_done_count'])
        self.assertEqual(self.staff_call.plan_rating_done_count, len(first.plan_rating_ids))
        rating = second.sudo().plan_rating_ids[:1]
        rating.abstention_reason = 'Test conflict of interest'
        self.staff_call.invalidate_recordset(['plan_rating_done_count'])
        self.assertEqual(self.staff_call.plan_rating_done_count, len(first.plan_rating_ids) + 1,
                         "An abstention is done too.")

    def test_cannot_submit_without_an_identity_document(self):
        self.staff_employees[0].identification_id = False
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save({'declared_never_staff_mobility': True,
                                      'declared_centre_start_date': '2015-09-01', **STAFF_PLAN},
                                     {self.id_document.id: [('id.pdf', PDF)]})
        with self.assertRaises(UserError) as error:
            application.action_submit()
        self.assertIn('My Profile', str(error.exception))
        self.assertEqual(application.state, 'draft')
        mine = application.with_user(self.staff_users[0])
        self.assertTrue(mine.staff_identity_missing, "The form warns before trying.")
        wizard = self.env['ems.erasmus.staff.application.wizard'].with_user(self.staff_users[0]).create({
            'application_id': application.id})
        self.assertTrue(wizard.identity_missing, "The form's dialog too.")
        self.staff_employees[0].passport_id = 'PAA123456'
        mine.invalidate_recordset(['staff_identity_missing'])
        self.assertFalse(mine.staff_identity_missing)
        application.action_submit()
        self.assertEqual(application.state, 'submitted', "A passport is enough.")

    def test_teacher_records_their_own_identity_document(self):
        """The warning sends them to My Profile: they can write it there themselves."""
        self.staff_employees[0].identification_id = False
        user = self.staff_users[0].with_user(self.staff_users[0])
        user.write({'identification_id': '33333333P'})
        self.assertEqual(self.staff_employees[0].identification_id, '33333333P')
        application = self._apply(0)
        self.assertEqual(application.state, 'submitted', "With a DNI, submitted.")
        action = application.with_user(self.staff_users[0]).action_staff_open_profile()
        self.assertEqual((action['res_model'], action['res_id']), ('res.users', self.staff_users[0].id))

    def test_call_warns_of_admitted_applications_without_identity_document(self):
        self._admitted(0)
        self._admitted(1)
        self.assertEqual(self.staff_call.identity_missing_count, 0)
        self.staff_employees[0].identification_id = False
        self.staff_call.invalidate_recordset(['identity_missing_count'])
        self.assertEqual(self.staff_call.identity_missing_count, 1)
        # An excluded application is on the admission list too, so it stops it just the same.
        application = self.staff_call.application_ids.filtered(
            lambda application: application.employee_id == self.staff_employees[1])
        application.exclusion_reason = 'Test'
        application.action_exclude()
        self.staff_employees[1].write({'identification_id': False, 'passport_id': False})
        self.staff_call.invalidate_recordset(['identity_missing_count'])
        self.assertEqual(self.staff_call.identity_missing_count, 2)
        with self.assertRaises(AccessError):
            self.staff_call.with_user(self.teacher_user).read(['identity_missing_count'])
        # The call's path says the same count: a teacher does not read it by RPC either (#1000).
        with self.assertRaises(AccessError):
            self.staff_call.with_user(self.teacher_user).read(['steps_html'])
        for role in ('head_of_studies', 'director', 'secretary'):
            reader = create_role_user(self, role, f'test_path_reader_{role}')
            self.assertTrue(self.staff_call.with_user(reader).read(['steps_html'])[0]['steps_html'], role)

    def test_incomplete_staff_score_says_what_is_missing(self):
        application = self._admitted(0)
        self.staff_call.action_close()
        application = application.with_context(lang='en_US')
        self.assertFalse(application.score_complete)
        self.assertEqual(application.score_missing, 'Plan, merits')
        self._complete(application)
        self.assertEqual(application.score_missing, 'Plan', "The merits reviewed, only the panel's rating left.")


@tagged('post_install', '-at_install')
class TestErasmusQuickFixesStudent(ErasmusScoringCase):
    """Issue #999 - the students' call: an incomplete score said as such, and every email about the
    application kept in its history."""

    def test_incomplete_score_says_what_is_missing(self):
        application = self._admitted().with_context(lang='en_US')
        self.call.action_close()
        self.assertFalse(application.score_complete)
        self.assertTrue(application.score_missing.startswith('Record, interview'), application.score_missing)
        application.grade_average_certificate = 7.0  # no average in EMS: the certificate's (issue #945)
        application.write({'language_level': 'b2', 'fewer_opportunities_check': 'yes', 'first_mobility': 'yes'})
        self.assertEqual(application.score_missing, 'Interview')
        for evaluator in (self.evaluator_1, self.evaluator_2):
            interview = self.env['ems.erasmus.interview'].create({
                'application_id': application.id, 'evaluator_id': evaluator.id})
            score_interview(interview.with_user(evaluator), 5, 3)
        self.assertTrue(application.score_complete)
        self.assertFalse(application.score_missing)

    def test_exclusion_email_stays_in_the_application_history(self):
        self.student.write({'document_id': '12345678Z', 'student_email': 'erasmus.student@school.example.com'})
        application = self._admitted()
        self.call.action_close()
        admission = self.env['ems.erasmus.resolution'].with_user(self.erasmus_user).create({
            'call_id': self.call.id, 'kind': 'admission'})
        admission.action_prepare()
        admission.action_publish()
        application.exclusion_reason = 'Test: did not attend the interview'
        application.action_exclude()
        template = self.env.ref('ems.email_template_erasmus_application_excluded')
        sent = self.env['mail.message'].search([('model', '=', application._name), ('res_id', '=', application.id),
                                                ('message_type', '=', 'email_outgoing')])
        copy = sent.filtered(
            lambda message: message.subject == template.with_context(lang=self.student.lang)._render_field(
                'subject', application.ids)[application.id])
        self.assertEqual(len(copy), 1, "The exclusion email, in the application's history.")
        mail = self.env['mail.mail'].search([('mail_message_id', '=', copy.id)])
        self.assertFalse(mail.auto_delete, "Kept once sent, as proof.")
        self.assertIn('did not attend the interview', str(copy.body))
        self.assertGreaterEqual(len(sent), 3, "The receipt and the admission list's notice too.")


@tagged('post_install', '-at_install')
class TestErasmusQuickFixesCronLanguage(TransactionCase):
    """Issues #999 and #1002 - the crons run as OdooBot, in English: what they write in a record's
    history is in the centre language (models/erasmus/ir_actions_server.py)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.student.student_email = 'erasmus.student@school.example.com'
        cls.env.company.ems_lang = 'ca_ES'

    def _run_cron(self, xmlid):
        """As the scheduler runs it: OdooBot, in its own language."""
        cron = self.env.ref(xmlid).with_user(self.env.ref('base.user_root')).with_context(lang='en_US')
        cron.method_direct_trigger()

    def test_every_erasmus_cron_runs_in_the_centre_language(self):
        """Whichever it is, a new one included, launched by the scheduler or by hand; no other
        module's is touched."""
        languages = {}

        def run(action):
            languages[action.id] = action.env.lang

        crons = self.env['ir.cron'].with_context(active_test=False, lang='en_US').search([])
        erasmus = crons.filtered(lambda cron: cron.model_id.model.startswith('ems.erasmus.'))
        other = self.env.ref('base.autovacuum_job').with_context(lang='en_US')
        self.assertGreaterEqual(len(erasmus), 11)
        for launch in (lambda cron: cron._callback(cron.name, cron.ir_actions_server_id.id),
                       lambda cron: cron.method_direct_trigger()):
            languages.clear()
            with patch.object(IrActionsServer, 'run', autospec=True, side_effect=run):
                for cron in erasmus | other:
                    launch(cron)
            self.assertEqual({languages[cron.ir_actions_server_id.id] for cron in erasmus}, {'ca_ES'})
            self.assertNotEqual(languages[other.ir_actions_server_id.id], 'ca_ES')

    def test_no_text_for_the_user_names_an_issue(self):
        """"issue #772" means nothing to whoever reads it (found in a call's history)."""
        with file_open('ems/i18n/ca_ES.po') as po:
            text = re.sub(r'"\n"', '', po.read())
        self.assertEqual(re.findall(r'^msg(?:id|str) ".*issue #\d+.*$', text, flags=re.MULTILINE), [])

    def test_reminder_written_in_the_centre_language(self):
        self.call.with_user(self.erasmus_user)._ems_send_announce()
        close_day = self.call._ems_local_date(self.call.date_close)
        morning = datetime.combine(close_day - timedelta(days=self.call.reminder_days), datetime.min.time())
        utils = self.env['ems.datetime_utils']
        with patch.object(type(utils), 'get_local_datetime',
                          return_value=(morning + timedelta(hours=10)).replace(tzinfo=utils.current_tz())):
            self._run_cron('ems.ir_cron_erasmus_remind_closing')
        self.assertTrue(self.call.reminder_date)
        bodies = ' '.join(str(body) for body in self.call.message_ids.mapped('body'))
        self.assertIn('Recordatori abans del tancament', bodies)
        self.assertNotIn('Reminder before the closing date', bodies)

    def test_closing_by_the_path_cron_written_in_the_centre_language(self):
        self.call.date_close = fields.Datetime.now() - timedelta(hours=1)
        self._run_cron('ems.ir_cron_erasmus_call_path')
        self.assertEqual(self.call.state, 'closed')
        bodies = ' '.join(str(body) for body in self.call.message_ids.mapped('body'))
        self.assertIn('ha tancat les sol·licituds', bodies)
        self.assertNotIn('Applications closed by EMS', bodies)


@tagged('post_install', '-at_install')
class TestErasmusQuickFixesTour(HttpCase):
    """Issue #999 - a teacher without an identity document sees why they can't submit, in their
    application and in its form (the teacher role, the least privileged that applies)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_staff_call_fixtures(cls)

    def test_identity_document_warning_tour(self):
        self.staff_employees[0].identification_id = False
        self.staff_users[0].lang = 'en_US'
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.staff_call, self.staff_users[0].partner_id)
        application._ems_portal_save(
            {'declared_never_staff_mobility': True, 'declared_centre_start_date': '2015-09-01', **STAFF_PLAN},
            {self.id_document.id: [('id.pdf', PDF)]})
        self.start_tour(f'/odoo/action-ems.action_erasmus_my_applications/{application.id}',
                        'ems_erasmus_identity_warning', login='test_erasmus_staff_1')
        self.assertEqual(application.state, 'draft', "Still a draft: it could not be submitted.")
