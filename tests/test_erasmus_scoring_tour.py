from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import upload
from .test_portal_erasmus import create_portal_erasmus_fixtures


@tagged('post_install', '-at_install')
class TestErasmusScoringTour(HttpCase):
    """Issue #684 - the scoring and interview screens, each driven by the least-privileged user
    that uses it: a plain teacher as evaluator, the Erasmus team for the rest. The application is admitted and the call closed (its data frozen)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_erasmus_fixtures(cls)
        cls.evaluator = create_role_user(cls, 'teacher', 'test_erasmus_tour_evaluator')
        application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, cls.student)
        upload(application, cls.cv)
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        cls.call.action_close()
        # It took place an hour ago: an interview is only submitted from its start (issue #969).
        application.interview_date = fields.Datetime.now() - timedelta(hours=1)
        cls.application = application
        cls.interview = cls.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': cls.evaluator.id})

    def _second_interview(self):
        """Another admitted student of the closed call, for "the next one"."""
        student = self.env['res.partner'].create({
            'name': 'Erasmus Next Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.student.main_group_id.id, 'birth_date': '2000-01-01'})
        application = self.application.create({
            'call_id': self.call.id, 'partner_id': student.id, 'modality_id': self.application.modality_id.id})
        application.write({'state': 'admitted', 'interview_date': fields.Datetime.now() - timedelta(minutes=30)})
        return self.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': self.evaluator.id})

    def test_interview_saving_tour(self):
        """Issue #1065: quick changes, a failed save and coming back."""
        self.start_tour('/odoo/action-ems.action_erasmus_my_interviews', 'ems_erasmus_interview_saving',
                        login='test_erasmus_tour_evaluator')
        self.assertEqual((self.interview.motivation, self.interview.maturity), ('5', '3'))

    def _interview_tour(self, tour):
        self.start_tour('/odoo/action-ems.action_erasmus_my_interviews', tour, login='test_erasmus_tour_evaluator')

    def test_interview_timer_tour(self):
        """Issue #1065: the timer counts, pauses and warns, and never submits nor blocks."""
        self.evaluator.lang = 'en_US'
        self._interview_tour('ems_erasmus_interview_timer')
        self.assertEqual((self.interview.motivation, self.interview.state), ('3', 'draft'))

    def test_interview_leaving_tour(self):
        """Issue #1065: a score not saved asks before leaving, and is saved once the connection is back."""
        self.evaluator.lang = 'en_US'
        self._interview_tour('ems_erasmus_interview_leaving')
        self.assertEqual(self.interview.motivation, '3')

    def test_interview_reopen_tour(self):
        """Issue #1065: reopened, changed and submitted again from the scoring screen."""
        self.interview.write(dict.fromkeys(self.interview._ems_criteria, '3'))
        self.interview.with_user(self.evaluator).action_submit()
        self._interview_tour('ems_erasmus_interview_reopen')
        self.assertEqual((self.interview.state, self.interview.motivation), ('submitted', '5'))

    def test_my_evaluation_tour(self):
        self._second_interview()
        self.start_tour('/odoo/action-ems.action_erasmus_my_interviews', 'ems_erasmus_my_evaluation',
                        login='test_erasmus_tour_evaluator')
        self.assertEqual(self.interview.state, 'submitted')
        self.assertEqual((self.interview.general_score, self.interview.english_score), (12, 9))

    def test_schedule_deadline_warning_tour(self):
        """Issue #969: the Erasmus team is warned of the slots after the evaluation deadline."""
        self.application.interview_date = False
        self.call.interview_deadline = fields.Datetime.now() - timedelta(days=1)
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_schedule_deadline_warning',
                        login='test_erasmus_team')
        self.assertFalse(self.application.interview_date, "The tour only cancels.")

    def test_scoring_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_application', 'ems_erasmus_scoring',
                        login='test_erasmus_team')
        self.assertEqual(self.application.language_level, 'b2')
        self.assertEqual(self.application.first_mobility, 'yes')
        self.assertAlmostEqual(self.application.grade_average_certificate, 7.5)
        self.assertAlmostEqual(self.application.grade_average, 7.5)

    def test_ranking_tour(self):
        self.start_tour('/odoo/action-ems.action_erasmus_ranking', 'ems_erasmus_ranking',
                        login='test_erasmus_team')

    def test_recompute_average_tour(self):
        """Issue #945: from the call's Actions, by the Erasmus team; a grade entered after closing
        counts."""
        self.env['ems.grade_subject_line'].create({
            'grade_subject_id': self.env['ems.grade_subject'].create({
                'group_id': self.student.main_group_id.id, 'round': '1', 'subject_id': self.env['ems.subject'].create({
                    'code': 'TERRCA', 'acronym': 'TRC', 'name': 'Erasmus Recompute Subject', 'internal_hours': 60,
                    'study_ids': [(4, self.student.main_group_id.study_id.id)]}).id}).id,
            'student_id': self.student.id, 'is_overridden': True, 'internal_score': 8})
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_recompute_average',
                        login='test_erasmus_team')
        self.assertAlmostEqual(self.application.grade_average, 8.0)

    def test_application_study_shift_tour(self):
        """A students' call's applications show the study and shift of each student's main group,
        and group by them."""
        self.student.main_group_id.shift = 'morning'
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_application_study_shift',
                        login='test_erasmus_team')

    def test_interviews_list_tour(self):
        """The team's Interviews screen opens, list and form."""
        self.start_tour('/odoo/action-ems.action_erasmus_interview', 'ems_erasmus_ranking_interviews',
                        login='test_erasmus_team')

    def test_schedule_interviews_tour(self):
        """The team schedules the interviews from the call's Actions, in the order of the list."""
        # Only who has no interview date yet is proposed.
        self.application.interview_date = False
        self.start_tour(f'/odoo/action-ems.action_erasmus_call/{self.call.id}', 'ems_erasmus_schedule_interviews',
                        login='test_erasmus_team')
        self.assertEqual(self.application.interview_place, 'Room 12')
        self.assertEqual(self.application.interview_date.date().isoformat(), '2099-12-12')
