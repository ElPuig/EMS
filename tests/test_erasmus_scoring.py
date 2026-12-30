from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import create_erasmus_fixtures, upload

GENERAL = ('motivation', 'maturity', 'difficulties', 'money_management')
ENGLISH = ('comprehension', 'fluency', 'accuracy')


def score_interview(interview, general, english):
    """Score every general criterion with `general` and every English one with `english`, and
    submit the interview. An interview is only submitted once it has started (issue #969): one
    with no date yet is given one an hour ago."""
    application = interview.sudo().application_id
    if not application.interview_date:
        application.interview_date = fields.Datetime.now() - timedelta(hours=1)
    interview.write({**{name: str(general) for name in GENERAL}, **{name: str(english) for name in ENGLISH}})
    interview.action_submit()


class ErasmusScoringCase(TransactionCase):
    """Phase 1 fixtures plus two subjects of the call's study, a past course, a second student and
    two evaluators (plain teachers)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mail_transport = mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        cls.subject_a, cls.subject_b, cls.subject_other = cls.env['ems.subject'].create([
            {'code': 'TERASA', 'acronym': 'TEA', 'name': 'Erasmus Subject A', 'internal_hours': 60,
             'study_ids': [(4, cls.study.id)]},
            {'code': 'TERASB', 'acronym': 'TEB', 'name': 'Erasmus Subject B', 'internal_hours': 120,
             'study_ids': [(4, cls.study.id)]},
            {'code': 'TERASO', 'acronym': 'TEO', 'name': 'Erasmus Other Study Subject', 'internal_hours': 99,
             'study_ids': [(4, cls.other_group.study_id.id)]},
        ])
        cls.past_course = cls.env['ems.course'].create({'start': 2001, 'end': 2002})
        cls.second = cls.env['res.partner'].create({
            'name': 'Erasmus Second Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'birth_date': '2000-01-01', 'email': 'erasmus.second@example.com',
            'student_email': 'erasmus.second@example.com'})
        cls.evaluator_1 = create_role_user(cls, 'teacher', 'test_erasmus_evaluator_1')
        cls.evaluator_2 = create_role_user(cls, 'teacher', 'test_erasmus_evaluator_2')
        cls.secretary_user = create_role_user(cls, 'secretary', 'test_erasmus_secretary')
        cls.erasmus_user.email = 'erasmus.team@example.com'  # posts in the chatter

    def _admitted(self, partner=None):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(
            self.call, partner or self.student)
        upload(application, self.cv)
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        return application

    def _past_grade(self, partner, subject, grade, course=None, **vals):
        return self.env['ems.student.year_record'].create({
            'student_id': partner.id, 'course_id': (course or self.past_course).id, 'study_id': self.study.id,
            'subject_record_ids': [(0, 0, {'subject_id': subject.id, 'subject_name': subject.name,
                                           'final_grade': grade, 'has_final': True,
                                           'state': 'passed' if grade >= 5 else 'failed', **vals})],
        })

    def _current_grade(self, partner, subject, grade, group=None, **vals):
        """A live grade line of this course for `partner`: an overridden internal grade."""
        values = {'group_id': (group or self.group).id, 'subject_id': subject.id, 'round': '1'}
        session = self.env['ems.grade_subject'].search([(key, '=', value) for key, value in values.items()]) \
            or self.env['ems.grade_subject'].create(values)
        line = session.grade_subject_line_ids.filtered(lambda subject_line: subject_line.student_id == partner)
        line = line or self.env['ems.grade_subject_line'].create({
            'grade_subject_id': session.id, 'student_id': partner.id})
        line.write({'is_overridden': True, 'internal_score': grade, **vals})
        return line

    def _strike(self, partner, days_ago=1):
        return self.env['ems.strike'].create({
            'student_id': partner.id, 'teacher_id': self.env['hr.employee'].search([], limit=1).id,
            'date': fields.Datetime.now() - timedelta(days=days_ago),
        })

    def _complete(self, application, language='none', fewer='no', first='yes', general=3, english=3):
        """Every manual criterion and two interviews scoring `general`/`english` per criterion."""
        application.write({'language_level': language, 'fewer_opportunities_check': fewer,
                           'first_mobility': first})
        for evaluator in (self.evaluator_1, self.evaluator_2):
            interview = self.env['ems.erasmus.interview'].create({
                'application_id': application.id, 'evaluator_id': evaluator.id})
            score_interview(interview.with_user(evaluator), general, english)
        return application


@tagged('post_install', '-at_install')
class TestErasmusRecordAverage(ErasmusScoringCase):

    def test_hours_weighted_mean_of_past_and_current_modules(self):
        self._past_grade(self.student, self.subject_a, 6)
        self._current_grade(self.student, self.subject_b, 9)
        application = self._admitted()
        self.call.action_close()
        self.assertAlmostEqual(application.grade_average, 8.0)  # (6 x 60 + 9 x 120) / 180
        self.assertAlmostEqual(application.score_a, 32.0)
        self.assertEqual(sorted(application.grade_line_ids.mapped('grade')), [6, 9])
        self.assertTrue(application.scoring_frozen_date)

    def test_repeated_module_counts_once_with_its_latest_grade(self):
        self._past_grade(self.student, self.subject_a, 3)
        self._current_grade(self.student, self.subject_a, 7)
        application = self._admitted()
        self.call.action_close()
        self.assertEqual(application.grade_line_ids.mapped('grade'), [7])
        self.assertAlmostEqual(application.grade_average, 7.0)

    def test_failed_modules_count_convalidated_and_other_studies_do_not(self):
        self._past_grade(self.student, self.subject_a, 4)
        self._past_grade(self.student, self.subject_b, 9, course=self.env['ems.course'].create(
            {'start': 2002, 'end': 2003}), is_convalidated=True)
        record = self._past_grade(self.student, self.subject_other, 10, course=self.env['ems.course'].create(
            {'start': 2003, 'end': 2004}))
        record.study_id = self.other_group.study_id
        application = self._admitted()
        self.call.action_close()
        self.assertEqual(application.grade_line_ids.mapped('grade'), [4])
        self.assertAlmostEqual(application.grade_average, 4.0)

    def test_module_with_nothing_evaluated_is_left_out(self):
        self._current_grade(self.student, self.subject_a, 8)
        session = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject_b.id, 'round': '1'})
        if not session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student):
            self.env['ems.grade_subject_line'].create({'grade_subject_id': session.id, 'student_id': self.student.id})
        application = self._admitted()
        self.call.action_close()
        self.assertEqual(application.grade_line_ids.subject_id, self.subject_a)

    def test_module_with_the_convalidation_requested_is_left_out(self):
        """Issue #1091."""
        self._current_grade(self.student, self.subject_a, 8)
        self._current_grade(self.student, self.subject_b, 3).with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        application = self._admitted()
        self.call.action_close()
        self.assertEqual(application.grade_line_ids.subject_id, self.subject_a)

    def test_frozen_at_closing(self):
        line = self._current_grade(self.student, self.subject_a, 8)
        application = self._admitted()
        self.call.action_close()
        line.internal_score = 2
        self.assertAlmostEqual(application.grade_average, 8.0)

    def test_without_any_evaluated_grade_the_average_stays_pending(self):
        application = self._admitted()
        self.call.action_close()
        self.assertFalse(application.grade_line_ids)
        self.assertTrue(application.score_a_pending)
        self.assertFalse(application.score_complete)

    def test_recompute_takes_the_grades_entered_after_closing(self):
        """Issue #945: the team recomputes the average when it likes (e.g. after the 1st assessment);
        the conduct warnings stay the ones frozen at closing."""
        line = self._current_grade(self.student, self.subject_a, 6)
        application = self._admitted()
        self._strike(self.student)
        self.call.action_close()
        strikes = application.strike_ids
        line.internal_score = 9
        self._current_grade(self.student, self.subject_b, 6)
        self.call.with_user(self.erasmus_user).action_recompute_grade_average()
        self.assertAlmostEqual(application.grade_average, 7.0)  # (9 x 60 + 6 x 120) / 180
        self.assertEqual(sorted(application.grade_line_ids.mapped('grade')), [6, 9])
        self.assertEqual(application.strike_ids, strikes)
        log = self.call.message_ids[0].body
        self.assertIn(self.student.name, log)
        self.assertIn('(1 application)', log)
        self.assertIn('6.00', log)
        self.assertIn('7.00', log)

    def test_recompute_writes_the_averages_in_the_readers_number_format(self):
        """Issue #945: 8,00 in Catalan, as the forms show it, not 8.00."""
        self._admitted()
        self.call.action_close()
        self._current_grade(self.student, self.subject_a, 8)
        # Set on purpose rather than relying on the database's languages (see test_minute.py).
        self.env['res.lang']._activate_lang('ca_ES')
        self.call.with_user(self.erasmus_user).with_context(lang='ca_ES').action_recompute_grade_average()
        self.assertIn('8,00', self.call.message_ids[0].body)

    def test_recompute_gives_an_average_to_an_applicant_who_had_none(self):
        application = self._admitted()
        self.call.action_close()
        self.assertTrue(application.score_a_pending)
        self._current_grade(self.student, self.subject_a, 8)
        self.call.with_user(self.erasmus_user).action_recompute_grade_average()
        self.assertFalse(application.score_a_pending)
        self.assertAlmostEqual(application.grade_average, 8.0)

    def test_recompute_only_on_a_closed_call_before_the_provisional_resolution(self):
        self._admitted()
        with self.assertRaises(UserError):
            self.call.with_user(self.erasmus_user).action_recompute_grade_average()
        self.call.action_close()
        self.env['ems.erasmus.resolution'].sudo().create({
            'call_id': self.call.id, 'kind': 'provisional', 'state': 'published'})
        with self.assertRaises(UserError):
            self.call.with_user(self.erasmus_user).action_recompute_grade_average()

    def test_recompute_only_by_the_erasmus_team(self):
        self._admitted()
        self.call.action_close()
        with self.assertRaises(AccessError):
            self.call.with_user(self.evaluator_1).action_recompute_grade_average()

    def test_certificate_average_when_ems_has_none(self):
        """Art. 12: without an average in EMS, the one of the previous studies' certificate."""
        application = self._admitted()
        self.call.action_close()
        application.with_user(self.erasmus_user).grade_average_certificate = 7.5
        self.assertFalse(application.score_a_pending)
        self.assertAlmostEqual(application.grade_average, 7.5)
        self.assertAlmostEqual(application.score_a, 30.0)
        self.assertEqual(application.grade_average_certificate_user_id, self.erasmus_user)
        self.assertTrue(application.grade_average_certificate_date)
        with self.assertRaises(Exception):
            application.grade_average_certificate = 11

    def test_the_ems_average_prevails_over_the_certificate(self):
        application = self._admitted()
        self.call.action_close()
        application.grade_average_certificate = 5.0
        self._current_grade(self.student, self.subject_a, 8)
        self.call.action_recompute_grade_average()
        self.assertAlmostEqual(application.grade_average, 8.0)

    def test_secretariat_has_no_access(self):
        application = self._admitted()
        with self.assertRaises(AccessError):
            application.with_user(self.secretary_user).read(['score_total'])


@tagged('post_install', '-at_install')
class TestErasmusScore(ErasmusScoringCase):

    def test_conduct_warnings_of_the_cycle_until_the_closing_date(self):
        application = self._admitted()
        strikes = self.env['ems.strike']
        for _index in range(4):
            strikes |= self._strike(self.student)
        strikes.write({'group_id': self.group.id})
        other_cycle = self._strike(self.student)
        other_cycle.group_id = self.other_group
        self.call.action_close()
        self.assertEqual(application.strike_count, 4)
        self.assertEqual(application.strike_ids, strikes)
        self.assertEqual(application.score_f, -9, "Capped at -9")

    def test_a_pending_criterion_blocks_the_total(self):
        self._current_grade(self.student, self.subject_a, 7)
        application = self._admitted()
        self.call.action_close()
        self.assertFalse(application.score_complete)
        application.write({'language_level': 'b2', 'fewer_opportunities_check': 'yes', 'first_mobility': 'yes'})
        self.assertFalse(application.score_complete, "The interviews are still missing")
        for evaluator in (self.evaluator_1, self.evaluator_2):
            interview = self.env['ems.erasmus.interview'].create({
                'application_id': application.id, 'evaluator_id': evaluator.id})
            score_interview(interview.with_user(evaluator), 5, 3)
        self.assertTrue(application.score_complete)
        # A 28 + interview 20 + 9 + language 5 + fewer opportunities 10 + first mobility 5
        self.assertAlmostEqual(application.score_total, 77.0)
        self.assertTrue(application.is_eligible)

    def test_manual_criteria_record_author_and_date(self):
        application = self._admitted()
        application.with_user(self.erasmus_user).language_level = 'c1'
        self.assertEqual(application.language_level_user_id, self.erasmus_user)
        self.assertTrue(application.language_level_date)
        self.assertAlmostEqual(application.score_c, 7.5)

    def test_fewer_opportunities_only_for_the_erasmus_team(self):
        application = self._admitted()
        with self.assertRaises(AccessError):
            application.with_user(self.hos_user).fewer_opportunities_check = 'yes'
        with self.assertRaises(AccessError):
            application.with_user(self.hos_user).read(['fewer_opportunities_check'])

    def test_ranking_per_modality_with_the_tie_breaks(self):
        self._current_grade(self.student, self.subject_a, 6)
        self._current_grade(self.second, self.subject_a, 6)
        first = self._admitted()
        second = self._admitted(self.second)
        self.call.action_close()
        self._complete(first, fewer='no', first='no')
        self.assertEqual(first.rank, 0, "The ranking waits for every admitted application")
        self._complete(second, fewer='yes', first='no', language='none')
        # Same total once fewer opportunities is balanced by a language certificate.
        first.language_level = 'c2'
        self.assertEqual(first.score_total, second.score_total)
        self.assertEqual((second.rank, first.rank), (1, 2), "Fewer opportunities breaks the tie")

    def test_a_tie_after_every_criterion_needs_a_draw(self):
        self._current_grade(self.student, self.subject_a, 6)
        self._current_grade(self.second, self.subject_a, 6)
        first = self._admitted()
        second = self._admitted(self.second)
        self.call.action_close()
        self._complete(first)
        self._complete(second)
        self.assertEqual((first.rank, second.rank), (1, 1))
        self.assertTrue(first.needs_draw and second.needs_draw)
        (first | second).write({'draw_order': 2})
        second.draw_order = 1
        self.assertEqual((second.rank, first.rank), (1, 2))
        self.assertFalse(first.needs_draw)


@tagged('post_install', '-at_install')
class TestErasmusInterview(ErasmusScoringCase):

    def _interview(self, application, evaluator):
        """An interview that took place an hour ago, unless `application` already has a date."""
        if not application.interview_date:
            application.interview_date = fields.Datetime.now() - timedelta(hours=1)
        return self.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': evaluator.id})

    def _history(self, interview, step):
        """The history messages `step` adds to `interview` (issue #1065). Tracking is written at
        precommit, and never for a record created in the same transaction: run it first."""
        self.env.flush_all()
        self.cr.precommit.run()
        before = interview.sudo().message_ids
        step()
        self.env.flush_all()
        self.cr.precommit.run()
        return interview.sudo().message_ids - before

    def test_scores_saved_one_by_one_give_one_history_message(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        mine = interview.with_user(self.evaluator_1)
        self.assertFalse(self._history(interview, lambda: [mine.write({name: '3'}) for name in GENERAL + ENGLISH]))
        # The other message is the evaluator's task, marked as done, as before.
        messages = self._history(interview, mine.action_submit).filtered('tracking_value_ids')
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages.body.count('<li>'), 7)
        self.assertEqual(messages.tracking_value_ids.field_id.name, 'state')

    def test_scores_are_tracked_after_a_reopening_and_when_the_team_changes_them(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        team = self._history(interview, lambda: interview.with_user(self.erasmus_user).write({'motivation': '1'}))
        self.assertEqual(team.tracking_value_ids.field_id.name, 'motivation')
        score_interview(interview.with_user(self.evaluator_1), 3, 3)
        interview.with_user(self.evaluator_1).action_reopen()
        again = self._history(interview, lambda: interview.with_user(self.evaluator_1).write({'motivation': '5'}))
        self.assertEqual(again.tracking_value_ids.field_id.name, 'motivation')

    def test_no_submission_twice_nor_of_another_evaluators_interview(self):
        application = self._admitted()
        mine, other = self._interview(application, self.evaluator_1), self._interview(application, self.evaluator_2)
        score_interview(mine.with_user(self.evaluator_1), 3, 3)
        submitted = mine.submit_date
        with self.assertRaises(UserError):
            mine.with_user(self.evaluator_1).action_submit()
        self.assertEqual(mine.submit_date, submitted)
        with self.assertRaises(AccessError):
            other.with_user(self.evaluator_1).read(['motivation'])
        with self.assertRaises(AccessError):
            other.with_user(self.evaluator_1).write({'motivation': '5'})
        with self.assertRaises(AccessError):
            other.with_user(self.evaluator_1).action_submit()

    def test_evaluator_only_sees_their_own_interview(self):
        application = self._admitted()
        mine = self._interview(application, self.evaluator_1)
        self._interview(application, self.evaluator_2)
        visible = self.env['ems.erasmus.interview'].with_user(self.evaluator_1).search([])
        self.assertEqual(visible, mine)
        with self.assertRaises(AccessError):
            application.with_user(self.evaluator_1).read(['state'])

    def test_assignment_manages_the_evaluator_group(self):
        group = self.env.ref('ems.group_erasmus_evaluator')
        interview = self._interview(self._admitted(), self.evaluator_1)
        self.assertIn(group, self.evaluator_1.groups_id)
        self.assertFalse(self.evaluator_1.has_group('ems.group_erasmus_panel'),
                         "An interview evaluator never sees the panel's entry, with nothing in it.")
        interview.evaluator_id = self.evaluator_2
        self.assertNotIn(group, self.evaluator_1.groups_id)
        self.assertIn(group, self.evaluator_2.groups_id)
        interview.unlink()
        self.assertNotIn(group, self.evaluator_2.groups_id)

    def test_assignment_creates_an_activity_done_on_submit(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        self.assertEqual(interview.activity_ids.user_id, self.evaluator_1)
        score_interview(interview.with_user(self.evaluator_1), 5, 5)
        self.assertFalse(interview.activity_ids)

    def test_the_task_follows_the_interview(self):
        """Issue #1043: the task is the evaluator's reminder on the day, so moving the interview
        moves it, with its time and place, for both evaluators."""
        application = self._admitted()
        application.write({'interview_date': datetime(2030, 1, 14, 9, 25), 'interview_place': 'Room 12'})
        interviews = self._interview(application, self.evaluator_1) | self._interview(application, self.evaluator_2)
        self.assertEqual(interviews.activity_ids.mapped('date_deadline'), [date(2030, 1, 14)] * 2)
        application.interview_date = datetime(2030, 1, 21, 11, 5)
        self.assertEqual(interviews.activity_ids.mapped('date_deadline'), [date(2030, 1, 21)] * 2)
        application.interview_place = 'Room 7'
        for activity in interviews.activity_ids:
            self.assertTrue(activity.summary.endswith('(12:05 - Room 7)'), activity.summary)
            self.assertIn(application.partner_id.name, activity.summary)
        application.write({'interview_date': False, 'interview_place': False})
        self.call.interview_deadline = datetime(2030, 2, 1, 12, 0)
        self.assertEqual(interviews.activity_ids.mapped('date_deadline'), [date(2030, 2, 1)] * 2,
                         "With no date yet, the call's deadline.")
        self.assertTrue(interviews.activity_ids[0].summary.endswith(application.partner_id.name))

    def test_moving_the_interview_leaves_other_tasks_alone(self):
        application = self._admitted()
        interview = self._interview(application, self.evaluator_1)
        score_interview(interview.with_user(self.evaluator_1), 5, 5)
        pending = self._interview(application, self.evaluator_2)
        own = pending.activity_schedule('mail.mail_activity_data_todo', user_id=self.evaluator_2.id,
                                        date_deadline=date(2030, 1, 2), summary='Print the rubric')
        own.automated = False  # added by hand
        application.interview_date = datetime(2030, 1, 14, 9, 25)
        self.assertFalse(interview.activity_ids, "A submitted interview gets no task back.")
        self.assertEqual((own.date_deadline, own.summary), (date(2030, 1, 2), 'Print the rubric'))
        self.assertEqual((pending.activity_ids - own).date_deadline, date(2030, 1, 14))

    def test_the_task_is_in_the_evaluators_language(self):
        self.env['res.lang']._activate_lang('ca_ES')
        self.evaluator_1.lang = 'ca_ES'
        self.evaluator_2.lang = 'en_US'
        application = self._admitted()
        catalan = self._interview(application, self.evaluator_1)
        english = self._interview(application, self.evaluator_2)
        application.interview_date = datetime(2030, 1, 14, 9, 25)
        self.assertTrue(catalan.activity_ids.summary.startswith('Puntuar'))
        self.assertTrue(english.activity_ids.summary.startswith('Score'))

    def test_submit_needs_every_criterion(self):
        interview = self._interview(self._admitted(), self.evaluator_1).with_user(self.evaluator_1)
        interview.write({name: '3' for name in GENERAL})
        with self.assertRaises(UserError):
            interview.action_submit()
        interview.write({'comprehension': '0', 'fluency': '3', 'accuracy': '1'})
        interview.action_submit()
        self.assertEqual((interview.general_score, interview.english_score), (12, 4))

    def test_submit_only_from_the_start_of_the_interview(self):
        """Issue #969: neither the evaluator nor the Erasmus team submits an interview that has not
        started yet; from its start time on, it can be submitted (the same morning, with Submit and
        next), not only the day after."""
        application = self._admitted()
        start = fields.Datetime.now().replace(microsecond=0) + timedelta(hours=2)
        application.interview_date = start
        interview = self._interview(application, self.evaluator_1)
        interview.with_user(self.evaluator_1).write({name: '3' for name in GENERAL + ENGLISH})
        Call = type(self.env['ems.erasmus.call'])
        with patch.object(Call, '_ems_now', return_value=start - timedelta(seconds=1)):
            for user in (self.evaluator_1, self.erasmus_user):
                with self.assertRaises(UserError):
                    interview.with_user(user).action_submit()
                with self.assertRaises(UserError):
                    interview.with_user(user).action_submit_next()
        self.assertEqual(interview.state, 'draft')
        with patch.object(Call, '_ems_now', return_value=start):
            interview.with_user(self.evaluator_1).action_submit()
        self.assertEqual(interview.state, 'submitted')

    def test_submit_needs_the_interview_date(self):
        """Issue #969: an interview added by hand, with no date, is not submitted."""
        application = self._admitted()
        interview = self._interview(application, self.evaluator_1).with_user(self.evaluator_1)
        application.interview_date = False
        interview.write({name: '3' for name in GENERAL + ENGLISH})
        with self.assertRaises(UserError):
            interview.action_submit()
        self.assertEqual(interview.state, 'draft')

    def test_schedule_warns_of_slots_after_the_deadline(self):
        """Issue #969: scheduling warns when a slot ends after the call's interview/evaluation
        deadline (its evaluators could not score it), without stopping it."""
        first, second = self._admitted(), self._admitted(self.second)
        self.call.action_close()
        start = fields.Datetime.now().replace(microsecond=0) + timedelta(days=3)
        self.call.interview_deadline = start + timedelta(minutes=30)
        wizard = self.env['ems.erasmus.interview.schedule'].with_user(self.erasmus_user).with_context(
            active_id=self.call.id).create({'date_start': start, 'duration': 20, 'place': 'Room 12',
                                            'evaluator_ids': [(6, 0, self.evaluator_1.ids)]})
        applications = wizard._ems_applications_in_order()
        self.assertEqual(applications, first | second)
        on_time, late = applications
        self.assertTrue(wizard.deadline_warning, "The second slot ends at +40 minutes, after the deadline (+30).")
        self.assertIn(late.partner_id.name, wizard.deadline_warning)
        self.assertNotIn(on_time.partner_id.name, wizard.deadline_warning)
        wizard.duration = 15
        self.assertFalse(wizard.deadline_warning, "Both slots end by the deadline.")
        wizard.duration = 20
        # Dragging the late one to the top moves the warning to the other.
        wizard.line_ids.filtered(lambda line: line.application_id == late).sequence = -1
        self.assertIn(on_time.partner_id.name, wizard.deadline_warning)
        self.assertNotIn(late.partner_id.name, wizard.deadline_warning)
        wizard.action_confirm()
        self.assertEqual(on_time.interview_date, start + timedelta(minutes=20), "A warning, not a block.")

    def test_rubric_has_three_levels_and_no_answer(self):
        """Issue #970: 0 (no answer), 1, 3 or 5 per criterion; the maximums stay 20 and 15."""
        interview = self._interview(self._admitted(), self.evaluator_1).with_user(self.evaluator_1)
        for value in ('2', '4'):
            with self.assertRaises(ValueError):
                interview.write({'motivation': value})
        score_interview(interview, 5, 5)
        self.assertEqual((interview.general_score, interview.english_score), (20, 15))

    def test_evaluator_only_writes_the_rubric(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        with self.assertRaises(AccessError):
            interview.with_user(self.evaluator_1).evaluator_id = self.evaluator_2

    def test_interview_score_is_the_mean_of_both(self):
        application = self._admitted()
        score_interview(self._interview(application, self.evaluator_1).with_user(self.evaluator_1), 5, 5)
        self.assertFalse(application.interview_complete)
        score_interview(self._interview(application, self.evaluator_2).with_user(self.evaluator_2), 3, 3)
        self.assertTrue(application.interview_complete)
        self.assertAlmostEqual(application.interview_general, 16.0)
        self.assertAlmostEqual(application.interview_english, 12.0)

    def test_schedule_many_interviews_at_once(self):
        """The issue-#682 review: consecutive slots, the same place and evaluators, and the calls sent."""
        first, second = self._admitted(), self._admitted(self.second)
        self.call.action_close()
        start = fields.Datetime.now().replace(microsecond=0) + timedelta(days=3)
        wizard = self.env['ems.erasmus.interview.schedule'].with_user(self.erasmus_user).with_context(
            active_id=self.call.id).create({'date_start': start, 'duration': 20, 'place': 'Room 12',
                                            'evaluator_ids': [(6, 0, (self.evaluator_1 | self.evaluator_2).ids)]})
        self.assertEqual(wizard.line_ids.application_id, first | second)
        wizard.action_confirm()
        dates = wizard.line_ids.application_id.mapped('interview_date')
        self.assertEqual(dates, [start, start + timedelta(minutes=20)])
        self.assertEqual(set((first | second).mapped('interview_place')), {'Room 12'})
        self.assertEqual(first.interview_ids.evaluator_id, self.evaluator_1 | self.evaluator_2)
        self.assertTrue(first.interview_call_date and second.interview_call_date)
        # One task per interview, but a single notice per evaluator with the whole list (the
        # 2026-11-03 review), not an "activity assigned" email for each one.
        own = (first | second).interview_ids.filtered(lambda interview: interview.evaluator_id == self.evaluator_1)
        self.assertEqual(len(own.activity_ids), 2)
        Message = self.env['mail.message']
        self.assertFalse(Message.search([('model', '=', 'ems.erasmus.interview'), ('res_id', 'in', own.ids),
                                         ('partner_ids', 'in', self.evaluator_1.partner_id.ids)]))
        self.assertFalse(Message.search([('model', '=', 'ems.erasmus.call'), ('res_id', '=', self.call.id),
                                         ('partner_ids', 'in', self.evaluator_1.partner_id.ids)]),
                         "Not urgent: no email on the spot, the list waits for the daily summary.")
        notices = self.env['ems.info_notice'].sudo().search([('res_model', '=', 'ems.erasmus.call'),
                                                             ('res_id', '=', self.call.id)])
        self.assertEqual(notices.user_id, self.evaluator_1 | self.evaluator_2, "One notice per evaluator.")
        own_notice = notices.filtered(lambda notice: notice.user_id == self.evaluator_1)
        self.assertEqual(len(own_notice), 1)
        self.assertIn('Room 12', own_notice.body)
        self.assertIn(first.partner_id.name, own_notice.body)
        self.assertIn(second.partner_id.name, own_notice.body)
        # Issue #1043: the list comes once; the summary brings each interview back on its day.
        self.assertIn('on the day of each interview', own_notice.body)
        notices.sent_date = fields.Datetime.now()
        self.assertFalse(self.evaluator_1._ems_daily_summary_content(), "Nothing until the day of the interviews.")
        with patch.object(fields.Datetime, 'now', return_value=dates[-1]):  # the second one may be past midnight
            body = self.evaluator_1._ems_daily_summary_content()['body']
        self.assertEqual(str(body).count('Room 12'), 2)
        wizard = self.env['ems.erasmus.interview.schedule'].with_context(active_id=self.call.id).create({
            'date_start': start, 'place': 'Room 12'})
        self.assertFalse(wizard.line_ids, "Who already has an interview date is not proposed again.")

    def test_schedule_keeps_the_order_of_the_list(self):
        """The slots follow the list as the team left it, not the applications' own order (latest
        submitted first): the 2026-12-10 plan put each student at a chosen time."""
        first, second = self._admitted(), self._admitted(self.second)
        self.call.action_close()
        start = fields.Datetime.now().replace(microsecond=0) + timedelta(days=3)
        wizard = self.env['ems.erasmus.interview.schedule'].with_user(self.erasmus_user).with_context(
            active_id=self.call.id).create({'date_start': start, 'duration': 15, 'place': 'Room 12',
                                            'send_call': False})
        # What the dialog saves when the rows are dragged into this order: first, then second.
        wizard.line_ids = [Command.clear(),
                           Command.create({'sequence': 1, 'application_id': first.id}),
                           Command.create({'sequence': 2, 'application_id': second.id})]
        self.env.invalidate_all()  # the button runs in a new request, reading the list back
        wizard.action_confirm()
        self.assertEqual(first.interview_date, start)
        self.assertEqual(second.interview_date, start + timedelta(minutes=15))

    def test_one_interview_only_with_a_reason(self):
        application = self._admitted()
        score_interview(self._interview(application, self.evaluator_1).with_user(self.evaluator_1), 5, 5)
        self.assertFalse(application.interview_complete)
        application.single_interview_reason = 'Second evaluator on sick leave'
        self.assertTrue(application.interview_complete)
        self.assertAlmostEqual(application.interview_general, 20.0)

    def test_evaluator_reopens_only_until_the_deadline(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        self.call.interview_deadline = fields.Datetime.now() + timedelta(days=1)
        score_interview(interview.with_user(self.evaluator_1), 3, 3)
        interview.with_user(self.evaluator_1).action_reopen()
        self.assertEqual(interview.state, 'draft')
        interview.with_user(self.evaluator_1).action_submit()
        self.call.interview_deadline = fields.Datetime.now() - timedelta(hours=1)
        with self.assertRaises(UserError):
            interview.with_user(self.evaluator_1).action_reopen()
        with self.assertRaises(UserError):
            interview.with_user(self.erasmus_user).action_reopen()
        interview.with_user(self.erasmus_user).rectification_note = 'Material error in fluency'
        interview.with_user(self.erasmus_user).action_reopen()
        self.assertEqual(interview.state, 'draft')

    def test_submitted_interview_is_read_only_for_the_evaluator(self):
        interview = self._interview(self._admitted(), self.evaluator_1)
        score_interview(interview.with_user(self.evaluator_1), 3, 3)
        with self.assertRaises(UserError):
            interview.with_user(self.evaluator_1).motivation = '5'

    def test_one_interview_per_evaluator(self):
        application = self._admitted()
        self._interview(application, self.evaluator_1)
        with self.assertRaises(Exception), self.cr.savepoint():
            self._interview(application, self.evaluator_1)

    def test_interview_call_at_least_24_hours_ahead(self):
        application = self._admitted()
        with self.assertRaises(UserError):
            application.action_send_interview_call()
        application.write({'interview_date': fields.Datetime.now() + timedelta(hours=10),
                           'interview_place': 'Room 12'})
        with self.assertRaises(UserError):
            application.action_send_interview_call()
        application.interview_date = fields.Datetime.now() + timedelta(days=2)
        application.action_send_interview_call()
        mail = self.env['mail.mail'].search([('model', '=', application._name), ('res_id', '=', application.id),
                                             ('body_html', 'ilike', 'Room 12')])
        self.assertEqual(len(mail), 1)
        self.assertIn('Room 12', mail.body_html)
        self.assertTrue(application.interview_call_date)

    def test_no_show_excludes_an_admitted_application(self):
        application = self._admitted()
        application.exclusion_reason = 'Did not attend the interview'
        application.action_exclude()
        self.assertEqual(application.state, 'excluded')


@tagged('post_install', '-at_install')
class TestErasmusAutomaticCriteria(ErasmusScoringCase):
    """Issue #982: criteria C, D and E from what the applicant declares and the team validates;
    whatever the team sets by hand prevails."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.certificate.requirement = 'language_declared'
        cls.evidence.requirement = 'fewer_opportunities'

    def _submitted(self, partner=None, answers=None, files=(), modality=None):
        """An application of `partner` (the test student by default) with `answers` from the portal,
        the CV and `files` handed in, every file marked valid and the application admitted."""
        partner = partner or self.student
        Application = self.env['ems.erasmus.application']
        application = Application.create({'call_id': self.call.id, 'partner_id': partner.id,
                                          'modality_id': modality.id}) if modality \
            else Application._ems_portal_get_or_create(self.call, partner)
        application._ems_portal_save(answers or {}, {})
        for document in (self.cv, *files):
            upload(application, document)
        application.action_submit()
        application.document_ids.filtered('attachment_ids').action_mark_valid()
        application.action_admit()
        return application

    def _previous_mobility(self, partner, project, start):
        """An individual mobility of `partner` in an earlier call of `project`, starting on `start`."""
        level = self.env.ref('ems.level_cfgs') if project == 'ka131_hed' else self.level
        call = self.env['ems.erasmus.call'].create({
            'name': f'Earlier call {project} {start}', 'date_open': fields.Datetime.now() - timedelta(days=400),
            'date_close': fields.Datetime.now() - timedelta(days=390),
            'modality_ids': [(0, 0, {'name': 'Earlier', 'level_ids': [(6, 0, level.ids)]})]})
        application = self.env['ems.erasmus.application'].create({
            'call_id': call.id, 'partner_id': partner.id, 'modality_id': call.modality_ids.id})
        return self.env['ems.erasmus.mobility'].create({'application_id': application.id, 'date_start': start})

    def _hed_modality(self):
        return self.env['ems.erasmus.call.modality'].create({
            'call_id': self.call.id, 'name': 'TGS', 'level_ids': [(6, 0, self.env.ref('ems.level_cfgs').ids)]})

    def _missing(self, application):
        """The team fields of C, D and E still keeping the score incomplete."""
        names = {'language_level': 'C', 'fewer_opportunities_check': 'D', 'first_mobility': 'E'}
        missing = application._ems_score_missing_keys()
        return {criterion for name, criterion in names.items() if name in missing}

    # --- D. Fewer opportunities -----------------------------------------------------------------

    def test_validated_evidence_scores_fewer_opportunities(self):
        application = self._submitted(answers={'fewer_opportunities': True}, files=[self.evidence])
        self.call.action_close()
        self.assertEqual(application.score_d, 10.0)
        self.assertFalse(application.fewer_opportunities_check, "The team's field stays empty")
        self.assertNotIn('D', self._missing(application))

    def test_evidence_pending_review_leaves_fewer_opportunities_pending(self):
        application = self._submitted(answers={'fewer_opportunities': True}, files=[self.evidence])
        application.document_ids.filtered(lambda line: line.call_document_id == self.evidence).review_state = \
            'pending'
        self.call.action_close()
        self.assertEqual(application.score_d, 0.0)
        self.assertIn('D', self._missing(application))

    def test_nothing_declared_is_zero_and_complete(self):
        application = self._submitted()
        self.call.action_close()
        self.assertEqual(application.score_d, 0.0)
        self.assertNotIn('D', self._missing(application))

    def test_team_decision_on_fewer_opportunities_prevails(self):
        application = self._submitted(answers={'fewer_opportunities': True}, files=[self.evidence])
        undeclared = self._submitted(self.second)
        self.call.action_close()
        application.fewer_opportunities_check = 'no'
        self.assertEqual(application.score_d, 0.0)
        undeclared.fewer_opportunities_check = 'yes'
        self.assertEqual(undeclared.score_d, 10.0)

    # --- E. First mobility --------------------------------------------------------------------------

    def test_first_mobility_without_history(self):
        application = self._submitted()
        self.assertFalse(application.first_mobility_ems, "Worked out when the call closes")
        self.call.action_close()
        self.assertEqual(application.first_mobility_ems, 'yes')
        self.assertEqual(application.score_e, 5.0)
        self.assertFalse(application.first_mobility)
        self.assertNotIn('E', self._missing(application))

    def test_any_earlier_mobility_counts_in_gm(self):
        self._previous_mobility(self.student, 'ka121_vet', fields.Date.today() - timedelta(days=300))
        application = self._submitted()
        self.call.action_close()
        self.assertEqual(application.first_mobility_ems, 'no')
        self.assertEqual(application.score_e, 0.0)

    def test_only_higher_education_mobilities_count_in_gs(self):
        modality = self._hed_modality()
        self._previous_mobility(self.student, 'ka121_vet', fields.Date.today() - timedelta(days=300))
        self._previous_mobility(self.second, 'ka131_hed', fields.Date.today() - timedelta(days=300))
        after_gm = self._submitted(modality=modality)
        after_gs = self._submitted(self.second, modality=modality)
        self.call.action_close()
        self.assertEqual((after_gm.first_mobility_ems, after_gs.first_mobility_ems), ('yes', 'no'))

    def test_a_mobility_starting_after_the_closing_date_does_not_count(self):
        self._previous_mobility(self.student, 'ka121_vet', fields.Date.today() + timedelta(days=60))
        application = self._submitted()
        self.call.action_close()
        self.assertEqual(application.first_mobility_ems, 'yes')

    def test_team_decision_on_first_mobility_prevails(self):
        application = self._submitted()
        self.call.action_close()
        application.first_mobility = 'no'
        self.assertEqual(application.score_e, 0.0)

    # --- C. Language certificate ------------------------------------------------------------------

    def test_declared_level_scores_once_the_certificate_is_valid(self):
        application = self._submitted(answers={'declared_language_level': 'b2'}, files=[self.certificate])
        self.call.action_close()
        self.assertEqual(application.score_c, 5.0)
        self.assertFalse(application.language_level, "The team's field stays empty")
        self.assertNotIn('C', self._missing(application))

    def test_declared_level_needs_the_certificate_to_submit(self):
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        application._ems_portal_save({'declared_language_level': 'b1'}, {})
        upload(application, self.cv)
        with self.assertRaises(UserError):
            application.action_submit()
        upload(application, self.certificate)
        application.action_submit()

    def test_declared_level_with_the_certificate_pending_is_pending(self):
        application = self._submitted(answers={'declared_language_level': 'c1'}, files=[self.certificate])
        application.document_ids.filtered(lambda line: line.call_document_id == self.certificate).review_state = \
            'needs_change'
        self.call.action_close()
        self.assertEqual(application.score_c, 0.0)
        self.assertIn('C', self._missing(application))

    def test_no_certificate_is_zero_and_complete(self):
        application = self._submitted(answers={'declared_language_level': 'none'})
        self.call.action_close()
        self.assertEqual(application.score_c, 0.0)
        self.assertNotIn('C', self._missing(application))

    def test_team_correction_of_the_language_level_prevails(self):
        application = self._submitted(answers={'declared_language_level': 'c2'}, files=[self.certificate])
        self.call.action_close()
        application.language_level = 'b1'
        self.assertEqual(application.score_c, 2.5)

    def test_staff_cannot_declare_b1(self):
        Application = self.env['ems.erasmus.application']
        self.assertIn('b1', Application._ems_language_levels('student'))
        self.assertNotIn('b1', Application._ems_language_levels('staff'))
        staff = Application.new({'audience': 'staff'})
        with self.assertRaises(UserError):
            staff._ems_check_language_level('b1')

    def test_old_calls_without_the_new_requirement_keep_c_pending(self):
        """Issue #982, D4: a call whose certificate is still optional never scores a declared level
        by itself, and nothing changes in an application the team already scored by hand."""
        self.certificate.requirement = 'optional'
        application = self._submitted(answers={'declared_language_level': 'b2'}, files=[self.certificate])
        self.call.action_close()
        self.assertIn('C', self._missing(application))
        application.write({'fewer_opportunities_check': 'no', 'first_mobility': 'no'})
        self.assertEqual((application.score_c, application.score_d, application.score_e), (0.0, 0.0, 0.0))
