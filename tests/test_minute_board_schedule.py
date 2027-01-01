from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, next_student_id, write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestMinuteBoardSchedule(TransactionCase):
    """Issue #976: each group's evaluation board is dated, and its teaching team called, when the
    evaluation is created."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.tutor.work_email = 'board.tutor@example.com'
        cls.teacher.work_email = 'board.teacher@example.com'
        cls.env['ems.teaching'].create({'teacher_id': cls.teacher.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
        cls.Minute = cls.env['ems.minute']
        cls.when = fields.Datetime.now().replace(second=0, microsecond=0) + timedelta(days=30)
        cls.room, cls.other_room = cls.env['ems.space'].create([{
            'code': f'T976-{letter}', 'name': f'Board room {letter}', 'reservable': True,
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        } for letter in 'AB'])
        # The fixture's evaluation is finalised, so that the wizard opens the next one.
        write_grade_analysis(cls.grade_subject)
        cls.grade_subject.evaluation_id.state = 'final'

    def _wizard(self, **line_vals):
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [Command.set(self.group.ids)]})
        wizard.line_ids.write(line_vals)
        return wizard

    def _create(self, **line_vals):
        line_vals.setdefault('start_datetime', self.when)
        self._wizard(**line_vals).with_context(queue_job__no_delay=True).action_create_sessions()
        self.sessions = self.env['ems.grade_subject'].search([('group_id', '=', self.group.id), ('round', '=', '2')])
        return self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])

    def _modify(self, **vals):
        return self.env['ems.grade_evaluation_state_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [Command.set(self.group.ids)], **vals})

    def _apply(self, wizard):
        return wizard.with_context(queue_job__no_delay=True).action_apply_state()

    def _to_board(self):
        write_grade_analysis(self.sessions)
        self._apply(self._modify(target_state='board'))

    def _cancellations(self):
        # Linked to no record, unlike every other message about a meeting. Their subject is in the centre's language.
        return self.env['mail.mail'].sudo().search([('model', '=', False), ('subject', 'ilike', self.group.name)])

    def test_the_date_is_asked_for_every_group_created(self):
        with self.assertRaisesRegex(UserError, 'date and time'):
            self._wizard().action_create_sessions()

    def test_creating_schedules_the_board_and_calls_the_team(self):
        minute = self._create(space_id=self.room.id)
        self.assertEqual((minute.state, minute.start_datetime, minute.space_id), ('draft', self.when, self.room))
        self.assertTrue(minute.call_sent_datetime)
        self.assertIn(self.teacher.id, minute.attendee_ids.ids)
        self.assertTrue(minute.space_reservation_ids)
        self.assertTrue(minute.evaluation_id)
        # Only scheduled: nothing of the evaluation in it, no task for the tutor.
        self.assertFalse(minute.board_student_ids)
        self.assertFalse(minute.board_period_from)
        self.assertFalse(minute.activity_ids)
        # The evaluation is as open as any other: graded by its teachers and deletable.
        self.assertTrue(self.sessions.with_user(self.teacher_user).can_edit)
        self.assertTrue(self.sessions.evaluation_id._ems_is_unused())
        self.assertFalse(self.Minute._ems_unstarted_boards(self.group.ids, ['2']))

    def test_a_busy_room_stops_the_creation_naming_the_group(self):
        self.env['ems.space_reservation'].create(
            {'space_id': self.room.id, 'start_datetime': self.when, 'duration': 2, 'reason': 'Taken'})
        with self.assertRaisesRegex(ValidationError, self.group.name):
            self._create(space_id=self.room.id)

    # --- issue #1015: start and end of each board, and the user's own reservations -----------------

    def test_the_end_sets_how_long_the_room_is_reserved(self):
        minute = self._create(space_id=self.room.id, end_datetime=self.when + timedelta(minutes=30))
        self.assertEqual((minute.duration, minute.space_reservation_ids.duration), (0.5, 0.5))
        called = self.when - timedelta(days=60)
        minute.call_sent_datetime = called
        wizard = self._modify()
        self.assertEqual(wizard.meeting_ids.end_datetime, self.when + timedelta(minutes=30))
        # A later start keeps the length.
        wizard.meeting_ids.start_datetime = self.when + timedelta(days=1)
        self.assertEqual(wizard.meeting_ids.end_datetime, self.when + timedelta(days=1, minutes=30))
        # Only the end: saved, and the team is not called again.
        wizard = self._modify()
        wizard.meeting_ids.end_datetime = self.when + timedelta(minutes=90)
        self._apply(wizard)
        self.assertEqual((minute.duration, minute.space_reservation_ids.duration), (1.5, 1.5))
        self.assertEqual(minute.call_sent_datetime, called)

    def test_the_board_ends_after_it_starts(self):
        with self.assertRaisesRegex(ValidationError, 'after its start'):
            self._create(end_datetime=self.when - timedelta(minutes=30))

    def test_the_board_takes_over_the_own_reservation_of_the_room(self):
        own = self.env['ems.space_reservation'].with_user(self.head_of_studies).create(
            {'space_id': self.room.id, 'start_datetime': self.when, 'duration': 1, 'reason': 'Evaluation'})
        minute = self._create(space_id=self.room.id, end_datetime=self.when + timedelta(minutes=30))
        self.assertEqual(minute.space_reservation_ids.start_datetime, self.when)
        # The rest stays reserved, for the board that follows.
        self.assertEqual((own.start_datetime, own.duration), (self.when + timedelta(minutes=30), 0.5))

    def test_whoever_reschedules_the_board_uses_their_own_reservation_too(self):
        minute = self._create()
        deputy = create_role_user(self, 'head_of_studies', 'board_deputy', name='Board Deputy')
        own = self.env['ems.space_reservation'].with_user(deputy).create(
            {'space_id': self.room.id, 'start_datetime': self.when, 'duration': 1})
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(deputy).create(
            {'mode': 'group', 'group_ids': [Command.set(self.group.ids)]})
        wizard.meeting_ids.space_id = self.room
        self._apply(wizard)
        self.assertEqual(minute.space_id, self.room)
        self.assertFalse(own.exists())

    def test_reaching_the_board_fills_the_scheduled_minute_once(self):
        minute = self._create()
        newcomer = create_role_employee(self, create_role_user(self, 'teacher', 'board_newcomer', name='Board Newcomer'))
        self.env['ems.teaching'].create({'teacher_id': newcomer.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self._to_board()
        self.assertEqual(self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '2')]), minute)
        self.assertEqual(minute.board_student_ids.student_id, self.student)
        self.assertTrue(minute.board_period_from)
        self.assertIn(newcomer.id, minute.attendee_ids.ids)
        self.assertEqual(minute.activity_ids.user_id, self.tutor_user)
        self.assertEqual(minute.start_datetime, self.when)
        # Back and forth: what was written stays.
        minute.board_student_ids.sudo().comments = 'Written at the board'
        self._apply(self._modify(target_state='open'))
        self._to_board()
        self.assertEqual(minute.board_student_ids.comments, 'Written at the board')

    def test_the_board_is_not_started_before_the_evaluation_reaches_it(self):
        minute = self._create()
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_start_session()

    def test_only_modify_evaluation_and_the_administrator_change_date_and_room(self):
        minute = self._create()
        by_tutor = minute.with_user(self.tutor_user)
        self.assertTrue(by_tutor.board_flow_locked)
        changes = ({'start_datetime': self.when + timedelta(days=1)}, {'space_id': self.other_room.id})
        for vals in changes:
            with self.subTest(vals), self.assertRaisesRegex(UserError, 'Modify evaluation'):
                by_tutor.write(vals)
        # Starting the session stamps the time itself, and they stay locked afterwards.
        self._to_board()
        by_tutor.action_board_start_session()
        for vals in changes:
            with self.subTest(vals), self.assertRaisesRegex(UserError, 'Modify evaluation'):
                by_tutor.write(vals)
        by_admin = minute.with_user(self.env.ref('base.user_admin'))
        by_admin.write({'start_datetime': self.when, 'space_id': self.other_room.id})
        self.assertEqual((minute.start_datetime, minute.space_id), (self.when, self.other_room))

    def test_the_length_of_a_board_not_started_is_part_of_its_planning(self):
        minute = self._create(space_id=self.room.id)
        with self.assertRaisesRegex(UserError, 'Modify evaluation'):
            minute.with_user(self.tutor_user).write({'duration': 3})
        self._to_board()
        minute.with_user(self.tutor_user).action_board_start_session()
        # Held: the minute records what really happened, the reservation stays.
        minute.with_user(self.tutor_user).write({'duration': 3})
        self.assertEqual((minute.duration, minute.space_reservation_ids.duration), (3, 1))

    def test_a_dated_group_is_not_asked_again_at_the_board(self):
        self._create()
        self.assertFalse(self._modify(target_state='board').meeting_ids)

    def test_the_board_is_rescheduled_until_it_starts(self):
        minute = self._create(space_id=self.room.id)
        wizard = self._modify()
        self.assertEqual((wizard.meeting_ids.start_datetime, wizard.meeting_ids.space_id), (self.when, self.room))
        with self.assertRaisesRegex(UserError, 'Choose what to change'):
            self._apply(wizard)
        minute.call_sent_datetime = self.when - timedelta(days=60)
        wizard = self._modify()
        wizard.meeting_ids.space_id = self.other_room
        self._apply(wizard)
        self.assertEqual(minute.space_id, self.other_room)
        self.assertGreater(minute.call_sent_datetime, self.when - timedelta(days=60))
        # Also once at the board, while its session has not started.
        self._to_board()
        wizard = self._modify()
        wizard.meeting_ids.start_datetime = self.when + timedelta(days=1)
        self._apply(wizard)
        self.assertEqual(minute.start_datetime, self.when + timedelta(days=1))
        minute.sudo().action_start_meeting()
        self.assertFalse(self._modify().meeting_ids)

    def test_an_open_evaluation_without_a_board_gets_it_from_modify(self):
        self.sessions = self.env['ems.grade_subject'].create(
            {'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        self.sessions.fill_students()
        wizard = self._modify()
        self.assertFalse(wizard.meeting_ids.start_datetime)
        wizard.meeting_ids.start_datetime = self.when
        self._apply(wizard)
        minute = self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])
        self.assertEqual(minute.start_datetime, self.when)
        self.assertTrue(minute.call_sent_datetime)
        self.assertFalse(minute.board_student_ids)

    def test_deleting_the_evaluation_cancels_the_board(self):
        minute = self._create(space_id=self.room.id)
        reservation = minute.space_reservation_ids
        wizard = self._modify()
        self.assertTrue(wizard.can_delete)
        wizard.delete_evaluation = True
        self._apply(wizard)
        self.assertFalse(minute.exists())
        self.assertFalse(reservation.exists())
        self.assertFalse(self.sessions.exists())
        # One each to the teacher and the tutor (issue #1009).
        mails = self._cancellations()
        self.assertEqual([(mail.state, mail.model) for mail in mails], [('outgoing', False)] * 2)
        self.assertCountEqual(mails.mapped('email_to'), ['board.teacher@example.com', 'board.tutor@example.com'])

    def test_a_group_with_nothing_to_sit_has_no_board(self):
        other = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        failing = self.env['res.partner'].create(
            {'name': 'Failing Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': other.id})
        self.env['ems.enrollment'].create({'student_id': failing.id, 'group_id': other.id, 'subject_id': self.subject.id})
        # The first group passed everything; both have their three evaluations finalised.
        self.grade_subject.grade_outcome_line_ids.sudo().write({'score': 7, 'is_scored': True})
        for group, numbers in ((self.group, ('2', '3')), (other, ('1', '2', '3'))):
            for number in numbers:
                session = self.env['ems.grade_subject'].create(
                    {'group_id': group.id, 'subject_id': self.subject.id, 'round': number, 'teacher_id': self.teacher.id})
                session.fill_students()
                session.evaluation_id.state = 'final'
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [Command.set((self.group | other).ids)]})
        wizard.line_ids.start_datetime = self.when
        wizard.action_create_sessions()
        minutes = self.Minute.search([('group_id', 'in', (self.group | other).ids), ('grade_round', '=', '4')])
        self.assertEqual(minutes.group_id, other)

    def test_what_was_typed_survives_a_change_of_scope(self):
        wizard = self._wizard(start_datetime=self.when, space_id=self.room.id)
        wizard.write({'mode': 'study', 'study_ids': [Command.set(self.study.ids)]})
        line = wizard.line_ids.filtered(lambda line: line.group_id == self.group)
        self.assertEqual((line.start_datetime, line.space_id), (self.when, self.room))
        self._create()
        state = self._modify()
        state.meeting_ids.start_datetime = self.when + timedelta(days=2)
        state.write({'mode': 'study', 'study_ids': [Command.set(self.study.ids)]})
        line = state.meeting_ids.filtered(lambda line: line.group_id == self.group)
        self.assertEqual(line.start_datetime, self.when + timedelta(days=2))

    def test_an_emptied_room_is_removed(self):
        minute = self._create(space_id=self.room.id)
        wizard = self._modify()
        wizard.meeting_ids.space_id = False
        self._apply(wizard)
        self.assertFalse(minute.space_id)
        self.assertFalse(minute.space_reservation_ids)

    def test_a_board_never_called_is_dated_at_the_board_keeping_its_room(self):
        # Reached without a date (as an imported evaluation), then taken back and moved again.
        self.sessions = self.env['ems.grade_subject'].create(
            {'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        self.sessions.fill_students()
        write_grade_analysis(self.sessions)
        self.sessions.evaluation_id.state = 'board'
        minute = self.sessions.evaluation_id._ems_board_minutes()
        minute.space_id = self.room
        self.sessions.evaluation_id.state = 'open'
        wizard = self._modify(target_state='board')
        self.assertEqual(wizard.meeting_ids.group_id, self.group)
        self.assertFalse(wizard.meeting_ids.start_datetime)
        wizard.meeting_ids.start_datetime = self.when
        self._apply(wizard)
        self.assertEqual((minute.start_datetime, minute.space_id), (self.when, self.room))
        self.assertTrue(minute.call_sent_datetime)

    def test_the_board_goes_to_the_tutor_of_the_moment(self):
        minute = self._create()
        self.assertEqual(minute.redactor_employee_id.id, self.tutor.id)
        new_user = create_role_user(self, 'tutor', 'board_new_tutor', name='Board New Tutor')
        new_tutor = create_role_employee(self, new_user)
        self.group.tutor_id = new_tutor
        self._to_board()
        self.assertEqual(minute.redactor_employee_id.id, new_tutor.id)
        self.assertEqual(minute.approver_employee_id.id, new_tutor.id)
        self.assertEqual(minute.activity_ids.user_id, new_user)

    def test_analyses_are_copied_once_the_board_is_reached(self):
        minute = self._create()
        self.sessions.analysis_results = 'Fine'
        self.assertFalse(minute.board_analysis_ids)
        self._to_board()
        self.assertTrue(minute.board_analysis_ids)

    def test_guests_are_told_too_and_a_board_never_called_goes_silently(self):
        minute = self._create()
        minute.sudo().guest_ids = [Command.create(
            {'name': 'Ana', 'surname': 'Guest', 'email': 'ana.guest@example.com', 'send_call': True})]
        wizard = self._modify(delete_evaluation=True)
        self._apply(wizard)
        recipients = self._cancellations().mapped('email_to')
        self.assertEqual(len(recipients), 3)
        self.assertTrue(any('ana.guest@example.com' in to for to in recipients))
        # Dated but with nobody called yet: nothing to cancel, and its pending job does nothing.
        self._wizard(start_datetime=self.when).action_create_sessions()
        pending = self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])
        self.assertFalse(pending.call_sent_datetime)
        self._apply(self._modify(delete_evaluation=True))
        self.assertEqual(len(self._cancellations()), 3)
        pending._ems_board_send_call()
        self.assertFalse(pending.exists())
