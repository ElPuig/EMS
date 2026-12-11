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
        cls.grade_subject.state = 'final'

    def _wizard(self, **line_vals):
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [Command.set(self.group.ids)]})
        wizard.line_ids.write(line_vals)
        return wizard

    def _create(self, **line_vals):
        line_vals.setdefault('start_datetime', self.when)
        self._wizard(**line_vals).with_context(ems_require_board_dates=True, queue_job__no_delay=True).action_create_sessions()
        self.sessions = self.env['ems.grade_subject'].search([('group_id', '=', self.group.id), ('round', '=', '2')])
        return self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])

    def _modify(self, **vals):
        return self.env['ems.grade_evaluation_state_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [Command.set(self.group.ids)], **vals})

    def _apply(self, wizard):
        return wizard.with_context(ems_require_board_dates=True, queue_job__no_delay=True).action_apply_state()

    def _to_board(self):
        write_grade_analysis(self.sessions)
        self._apply(self._modify(target_state='board'))

    def _mails(self, text):
        return self.env['mail.mail'].sudo().search([('subject', 'ilike', text), ('subject', 'ilike', self.group.name)])

    def test_the_date_is_asked_for_every_group_created(self):
        with self.assertRaisesRegex(UserError, 'date and time'):
            self._wizard().with_context(ems_require_board_dates=True).action_create_sessions()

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
        self.assertTrue(self.sessions._ems_is_unused())

    def test_a_busy_room_stops_the_creation_naming_the_group(self):
        self.env['ems.space_reservation'].create(
            {'space_id': self.room.id, 'start_datetime': self.when, 'duration': 2, 'reason': 'Taken'})
        with self.assertRaisesRegex(ValidationError, self.group.name):
            self._create(space_id=self.room.id)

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
        mail = self._mails('Cancelled')
        self.assertEqual((len(mail), mail.state, mail.model), (1, 'outgoing', False))
        self.assertIn('board.teacher@example.com', mail.email_to)

    def test_a_group_with_nothing_to_sit_has_no_board(self):
        write_grade_analysis(self.grade_subject)
        self.grade_subject.grade_outcome_line_ids.sudo().write({'score': 7, 'is_scored': True})
        for number in ('2', '3'):
            self.env['ems.grade_subject'].create(
                {'group_id': self.group.id, 'subject_id': self.subject.id, 'round': number, 'teacher_id': self.teacher.id,
                 'state': 'final'})
        with self.assertRaisesRegex(UserError, 'No grade sessions were created'):
            self._wizard(start_datetime=self.when).action_create_sessions()
        self.assertFalse(self.Minute.search([('group_id', '=', self.group.id), ('grade_round', '=', '4')]))
