import base64
from datetime import date, datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email
from .test_erasmus import PDF, create_erasmus_fixtures, upload
from .test_erasmus_staff import ErasmusStaffCase

FILE = base64.b64encode(PDF)


@tagged('post_install', '-at_install')
class TestErasmusCallSettings(TransactionCase):
    """Issue #1003 - what people applied with is fixed once the call is published."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.team_call = cls.call.with_user(cls.erasmus_user)

    def test_the_settings_of_a_published_call_cannot_change(self):
        call = self.team_call
        document = {'name': 'Another', 'requirement': 'required'}
        course = self.env['ems.course'].search([('id', '!=', call.course_id.id)], limit=1)
        refused = {
            'the audience': lambda: call.write({'audience': 'staff'}),
            'the course': lambda: call.write({'course_id': course.id}),
            'the minimum': lambda: call.write({'min_score': 10}),
            'the rules': lambda: call.write({'rules_document': FILE}),
            'the information': lambda: call.write({'description': '<p>Other</p>'}),
            'a modality added': lambda: call.write({'modality_ids': [(0, 0, {
                'name': 'X', 'level_ids': [(6, 0, self.other_level.ids)]})]}),
            'a modality renamed': lambda: call.modality_ids.write({'name': 'X'}),
            'a modality deleted': lambda: call.modality_ids.unlink(),
            'a modality translated': lambda: call.modality_ids.update_field_translations('name', {'en_US': 'X'}),
            'a document added': lambda: call.write({'document_ids': [(0, 0, document)]}),
            'a document changed': lambda: call.document_ids[:1].write({'requirement': 'optional'}),
            'a document deleted': lambda: call.document_ids[:1].unlink(),
            'a forged context': lambda: call.with_context(ems_calendar_as_shown=True, ems_server_flag=True).write(
                {'min_score': 10}),
        }
        for name, change in refused.items():
            with self.subTest(name), self.assertRaises(UserError), self.cr.savepoint():
                change()

    def test_what_the_process_needs_still_changes(self):
        """The places, the calendar, the mobility's own documents and the name."""
        call = self.team_call
        call.modality_ids.places = 3
        call.write({'name': 'Renamed', 'acceptance_deadline': call.date_close + timedelta(days=40)})
        mobility_document = call.env['ems.erasmus.call.document'].create({
            'call_id': call.id, 'name': 'Agreement', 'requirement': 'required', 'stage': 'preparation'})
        mobility_document.name = 'Learning agreement'
        with self.assertRaises(UserError):
            mobility_document.stage = 'application'
        mobility_document.unlink()

    def test_back_to_draft_opens_the_settings_again(self):
        self.team_call.action_back_to_draft()
        self.team_call.write({'min_score': 40})
        self.team_call.document_ids[:1].name = 'CV'
        self.assertEqual(self.call.min_score, 40)

    def test_the_form_shows_them_read_only(self):
        with Form(self.team_call) as form:
            for name in ('description', 'document_ids'):
                self.assertTrue(form._get_modifier(name, 'readonly'), name)
            with form.modality_ids.edit(0) as line:
                line.places = 4
                with self.assertRaises(AssertionError):
                    line.name = 'X'
        self.assertEqual(self.call.modality_ids.places, 4)


@tagged('post_install', '-at_install')
class TestErasmusCallFormLines(TransactionCase):
    """Issue #1065 - the call form's head and folded lines say in words what there is."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.team_call = cls.call.with_user(cls.erasmus_user).with_context(lang='en_US')

    def _fresh(self):
        self.team_call.invalidate_recordset()
        return self.team_call

    def test_the_applications_line(self):
        self.call.modality_ids.places = 16
        self.assertEqual(self._fresh().applications_summary, '0 received for 16 places')
        self.call.modality_ids.places = 1
        self.assertEqual(self._fresh().applications_summary, '0 received for 1 place')
        self.call.modality_ids.places = 0
        self.assertEqual(self._fresh().applications_summary, '0 received')

    def test_the_configuration_line_follows_the_dates(self):
        utils = self.env['ems.datetime_utils']
        now = fields.Datetime.now()
        self.call.write({'date_open': now - timedelta(days=1), 'date_close': now + timedelta(days=3)})
        self.assertTrue(self._fresh().config_summary.startswith('Open until '))
        self.call.date_open = now + timedelta(days=1)
        self.assertTrue(self._fresh().config_summary.startswith('Opens on '))
        self.call.date_close = utils.datetime_to_odoo(utils.time_float_to_utc_datetime(date(2030, 11, 13), 14.0))
        self.call.action_close()
        self.assertEqual(self._fresh().config_summary, 'Closed on November 13')
        draft = self.call.copy().with_user(self.erasmus_user).with_context(lang='en_US')
        self.assertEqual(draft.config_summary, 'Draft, not published yet')

    def test_the_head(self):
        # Its name instead when another call of the course has the same audience (the dev database).
        self.assertIn(self._fresh().card_context, (f'Internships {self.call.course_id.name}', self.call.name))
        self.assertEqual(self.team_call.step_title, self.team_call._ems_step_title(
            self.team_call.sudo()._ems_current_steps()[self.team_call.sudo()][1]))

    def test_a_teacher_keeps_the_limits(self):
        teacher = create_role_user(self, 'teacher', 'test_call_lines_teacher')
        shown = self.env['ems.erasmus.call'].with_user(teacher).fields_get()
        self.assertIn('card_context', shown)
        for name in ('step_title', 'applications_summary'):
            self.assertNotIn(name, shown)


@tagged('post_install', '-at_install')
class TestErasmusCallCalendar(TransactionCase):
    """Issue #1003 - moving a deadline moves the ones after it; one hour for all; a call reused."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.technician = create_role_user(cls, 'erasmus', 'test_call_form_technician')
        cls.utils = cls.env['ems.datetime_utils']
        # The centre's holidays and breaks of the dev database stay out of the dates checked here.
        cls.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('date_from', '<', '2028-03-31'), ('date_to', '>', '2026-11-01')]).unlink()

    def _utc(self, year, month, day, hour=14.0):
        return self.utils.datetime_to_odoo(self.utils.time_float_to_utc_datetime(date(year, month, day), hour))

    def _call(self, **values):
        """Closing on Friday 20/11/2026: score correction Fri 04/12, claims Wed 09/12, acceptance Tue 15/12."""
        return self.env['ems.erasmus.call'].with_user(self.technician).create({
            'name': 'Calendar call', 'date_open': self._utc(2026, 11, 9, 9.0), 'date_close': self._utc(2026, 11, 20),
            'modality_ids': [(0, 0, {'name': 'GM', 'level_ids': [(6, 0, self.level.ids)], 'places': 2})], **values})

    def test_moving_a_deadline_moves_the_ones_after_it(self):
        call = self._call()
        with Form(call) as form:
            form.interview_deadline = self._utc(2026, 12, 9)  # 5 days later
            self.assertEqual(form.claims_deadline, self._utc(2026, 12, 14))
            self.assertEqual(form.acceptance_deadline, self._utc(2026, 12, 21), "Sunday 20/12: the next school day.")
            # Again before saving: from what the form shows, not from what is stored.
            form.claims_deadline = self._utc(2026, 12, 15)
            self.assertEqual(form.acceptance_deadline, self._utc(2026, 12, 22))
        self.assertEqual((call.date_close, call.interview_deadline, call.claims_deadline, call.acceptance_deadline),
                         (self._utc(2026, 11, 20), self._utc(2026, 12, 9), self._utc(2026, 12, 15),
                          self._utc(2026, 12, 22)), "Nothing before it moves.")

    def test_moving_the_closing_date_moves_every_deadline_as_much(self):
        call = self._call(subsanation_deadline=self._utc(2026, 11, 26, 10.0), claims_deadline=self._utc(2026, 12, 10))
        with Form(call) as form:
            form.date_close = self._utc(2026, 11, 27)
            self.assertEqual(form.subsanation_deadline, self._utc(2026, 12, 3, 10.0), "At its own hour.")
            self.assertEqual(form.interview_deadline, self._utc(2026, 12, 11))
            self.assertEqual(form.claims_deadline, self._utc(2026, 12, 17))
            self.assertEqual(form.acceptance_deadline, self._utc(2026, 12, 22))
        # The same without the form.
        call.date_close = self._utc(2026, 11, 20)
        self.assertEqual((call.subsanation_deadline, call.interview_deadline, call.claims_deadline,
                          call.acceptance_deadline),
                         (self._utc(2026, 11, 26, 10.0), self._utc(2026, 12, 4), self._utc(2026, 12, 10),
                          self._utc(2026, 12, 15)))

    def test_a_deadline_put_back_in_the_form_is_saved_as_shown(self):
        call = self._call()
        with Form(call) as form:
            form.date_close = self._utc(2026, 11, 27)
            form.acceptance_deadline = self._utc(2026, 12, 15)
        self.assertEqual((call.claims_deadline, call.acceptance_deadline),
                         (self._utc(2026, 12, 16), self._utc(2026, 12, 15)))

    def test_the_corrections_deadline_set_for_the_first_time_moves_nothing(self):
        call = self._call()
        with Form(call) as form:
            form.subsanation_deadline = self._utc(2026, 12, 7)
        self.assertEqual(call.interview_deadline, self._utc(2026, 12, 4))

    def test_a_closing_date_emptied_in_the_form_moves_nothing(self):
        form = Form(self._call())
        form.date_close = False
        self.assertEqual(fields.Datetime.to_datetime(form.interview_deadline), self._utc(2026, 12, 4))

    def test_every_deadline_is_at_the_same_hour_unless_chosen(self):
        form = Form(self.env['ems.erasmus.call'].with_user(self.technician))
        now_hour = self.utils.get_local_datetime().hour
        # What the calendar proposes for an empty date: the current hour.
        form.date_close = self._utc(2026, 11, 20, float(now_hour))
        self.assertEqual(form.date_close, self._utc(2026, 11, 20))
        form.date_close = self._utc(2026, 11, 20, 0.0)  # typed without an hour
        self.assertEqual(form.date_close, self._utc(2026, 11, 20))
        form.date_close = self._utc(2026, 11, 20, 23.5)
        self.assertEqual(form.date_close, self._utc(2026, 11, 20, 23.5), "Chosen: kept.")

    def test_reusing_a_call_moves_every_date_as_much(self):
        self.level.name = 'Reused level'
        source = self._call(rules_document=FILE, rules_filename='rules.pdf', min_score=45,
                            subsanation_deadline=self._utc(2026, 11, 30))
        source.action_publish()
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        upload(application, self.cv)
        application.action_submit()
        copy = source.copy()
        self.assertEqual((copy.state, copy.min_score, copy.rules_filename, copy.rules_document),
                         ('draft', 45, 'rules.pdf', FILE))
        self.assertEqual(copy.modality_ids.mapped('places'), [2])
        dates = ('date_open', 'date_close', 'interview_deadline', 'claims_deadline', 'acceptance_deadline')
        shift = {copy._ems_local_date(copy[name]) - copy._ems_local_date(source[name]) for name in dates}
        self.assertEqual(len(shift), 1, "The same delta for all of them.")
        self.assertFalse(shift.pop().days % 364, "Whole weeks: the same weekdays.")
        self.assertGreater(copy.date_close, copy._ems_now())
        self.assertFalse(copy.subsanation_deadline, "Set when the corrections are asked for.")

    def test_a_reused_call_brings_no_applicants_nor_results(self):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        upload(application, self.cv)
        application.action_submit()
        self.call.action_close()
        copy = self.call.copy()
        self.assertFalse(copy.application_ids | copy.resolution_ids.line_ids.application_id)
        self.assertFalse(copy.resolution_ids)
        self.assertFalse(copy.announce_date)


@tagged('post_install', '-at_install')
class TestErasmusStaffFirstMobility(ErasmusStaffCase):
    """Issue #1003 - criterion 2 of a staff call, yes or no: EMS says, the team corrects. And the merits."""

    def _past_mobility(self, index, start):
        """An earlier staff mobility of that teacher, in a past call."""
        past = self.staff_call.copy({'date_open': datetime(2020, 1, 1), 'date_close': datetime(2020, 1, 31)})
        application = self.env['ems.erasmus.application'].create({
            'call_id': past.id, 'partner_id': self.staff_users[index].partner_id.id})
        self.env['ems.erasmus.mobility'].create({'application_id': application.id, 'date_start': start,
                                                 'date_end': start + timedelta(days=5)})

    def test_ems_says_whether_it_is_the_first_one(self):
        first, second = self._apply(0), self._apply(1, declared_never_staff_mobility=False)
        third = self._apply(2)
        self._past_mobility(2, date(2020, 6, 1))
        self.assertFalse(first.first_mobility_ems, "Worked out when the call closes.")
        self.staff_call.action_close()
        self.assertEqual((first.first_mobility_ems, second.first_mobility_ems, third.first_mobility_ems),
                         ('yes', 'no', 'no'), "Declared; not declared; declared, but EMS has one.")
        self.assertEqual((first.score_last_mobility, second.score_last_mobility, third.score_last_mobility),
                         (1.0, 0.0, 0.0))

    def test_the_team_prevails_over_ems(self):
        application = self._apply(0)
        self.staff_call.action_close()
        self.assertEqual(application.score_last_mobility, 1.0)
        application.with_user(self.erasmus_user).first_mobility = 'no'
        self.assertEqual(application.score_last_mobility, 0.0)
        self.assertEqual(application.first_mobility_user_id, self.erasmus_user)
        application.with_user(self.erasmus_user).first_mobility = False
        self.assertEqual(application.score_last_mobility, 1.0, "Empty: what EMS says.")

    def test_correcting_the_declaration_after_closing_is_heard(self):
        application = self._apply(0, declared_never_staff_mobility=False)
        application.declared_never_staff_mobility = True
        self.assertFalse(application.first_mobility_ems, "Before closing, nothing yet.")
        application.declared_never_staff_mobility = False
        self.staff_call.action_close()
        application.with_user(self.erasmus_user).declared_never_staff_mobility = True
        self.assertEqual((application.first_mobility_ems, application.score_last_mobility), ('yes', 1.0))

    def test_a_call_published_with_the_bands_keeps_them(self):
        """What the migration marks: its rules say when the last mobility was."""
        self.staff_call.mobility_bands = True
        application = self._apply(0, declared_never_staff_mobility=False)
        self.staff_call.action_close()
        self.assertEqual(application.score_last_mobility, 0.0)
        for band, points in (('never', 1.0), ('older', 1.0), ('two_courses', 0.5), ('recent', 0.0)):
            application.last_staff_mobility = band
            self.assertEqual(application.score_last_mobility, points, band)
        self.assertFalse(self.staff_call.copy().mobility_bands, "A new call is yes or no.")
        with self.assertRaises(Exception):
            self.staff_call.with_user(self.erasmus_user).mobility_bands = False

    def test_a_merit_without_a_title_cannot_be_validated(self):
        application = self._apply(0).with_user(self.erasmus_user)
        application.merit_ids = [(0, 0, {'kind': 'project_coordination'})]
        with self.assertRaises(ValidationError):
            application.merits_checked = True
        application.merit_ids.write({'name': 'Quality team 2025-26', 'document': FILE,
                                     'document_filename': 'minutes.pdf'})
        application.merits_checked = True
        self.assertEqual(application.score_projects, 1.0)
        with self.assertRaises(ValidationError):
            application.merit_ids = [(0, 0, {'kind': 'project_collaboration'})]
        with self.assertRaises(ValidationError):
            application.merit_ids.name = '  '

    def test_a_merit_document_is_a_safe_kind_of_file(self):
        application = self._apply(0)
        with self.assertRaises(UserError):
            application.merit_ids = [(0, 0, {'kind': 'project_coordination', 'name': 'X', 'document': FILE,
                                             'document_filename': 'virus.exe'})]
