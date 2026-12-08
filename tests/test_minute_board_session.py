from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestMinuteBoardSession(TransactionCase):
    """Issue #949: the board session started and finished from the tutors' view, and the board minute
    following the state of the evaluation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        write_grade_analysis(cls.grade_session)
        # The jobs (draft email, approval) run right away.
        cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
        cls.grade_session = cls.grade_session.with_env(cls.env)
        cls.head_of_studies = cls.head_of_studies.with_env(cls.env)

    def _to_board(self):
        self.grade_session.with_user(self.head_of_studies).write({'state': 'board'})
        return self.grade_session._ems_board_minutes()

    def _move(self, state):
        self.grade_session.with_user(self.head_of_studies).write({'state': state})

    def _mails(self, minute):
        return self.env['mail.message'].search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)]).mapped('body')

    def test_start_session_holds_the_meeting_now(self):
        minute = self._to_board()
        minute.sudo().start_datetime = '2020-01-01 10:00:00'
        with self.assertRaises(AccessError):
            minute.with_user(self.other_teacher_user).action_board_start_session()
        minute.with_user(self.tutor_user).action_board_start_session()
        self.assertEqual(minute.state, 'meeting')
        self.assertEqual(minute.date, self.today)

    def test_finishing_moves_the_evaluation_and_sends_the_minute(self):
        minute = self._to_board()
        minute.with_user(self.tutor_user).action_board_start_session()
        self.assertEqual(minute.board_sessions_state, 'board')
        with self.assertRaises(AccessError):
            minute.with_user(self.other_teacher_user).action_board_finish_session()
        with patch.object(type(minute), 'action_send_draft', autospec=True) as send_draft:
            minute.sudo().attendee_ids = [(4, self.teacher.id)]
            self.teacher.sudo().work_email = 'board.teacher@example.com'
            minute.with_user(self.tutor_user).action_board_finish_session()
        self.assertEqual(self.grade_session.state, 'ready')
        self.assertEqual(minute.state, 'to_approve')
        self.assertEqual(send_draft.call_count, 1)
        self.assertEqual(minute.submitted_by_id, self.tutor_user)

    def test_only_a_session_being_held_is_finished(self):
        minute = self._to_board()
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session()

    def test_a_missing_analysis_stops_the_tutor_not_the_head_of_studies(self):
        minute = self._to_board()
        minute.with_user(self.tutor_user).action_board_start_session()
        self.grade_session.sudo().analysis_results = False
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session()
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session(force=True)
        self.assertEqual(self.grade_session.state, 'board')
        minute.with_user(self.head_of_studies).action_board_finish_session(force=True)
        self.assertEqual((self.grade_session.state, minute.state), ('ready', 'to_approve'))

    def test_the_minute_follows_the_evaluation_both_ways(self):
        minute = self._to_board()
        # Never started: sent all the same.
        self._move('ready')
        self.assertEqual(minute.state, 'to_approve')
        self._move('published')
        self.assertEqual(minute.state, 'approved')
        self.assertTrue(minute.pdf_attachment_id)
        self.assertEqual(minute.approver_employee_id.user_id, self.head_of_studies)
        self._move('ready')
        self.assertEqual(minute.state, 'to_approve')
        self._move('board')
        self.assertEqual(minute.state, 'meeting')

    def test_no_approval_task_for_a_board_minute(self):
        minute = self._to_board()
        self._move('ready')
        self.assertFalse(minute.activity_ids.filtered(
            lambda activity: activity.activity_type_id == self.env.ref('ems.mail_activity_minute_approval')))

    def test_without_a_writer_the_grades_are_published_and_the_minute_is_not_approved(self):
        minute = self._to_board()
        self._move('ready')
        minute.sudo().redactor_employee_id = False
        self._move('published')
        self.assertEqual(self.grade_session.state, 'published')
        self.assertEqual(minute.state, 'to_approve')

    def test_a_minute_of_an_earlier_course_is_left_alone(self):
        """The group keeps its minutes from one course to the next: only the minute created for the
        evaluation being held follows it."""
        old = self._to_board()
        self._move('open')
        self.env.cr.execute("UPDATE ems_minute SET create_date = create_date - interval '1 year' WHERE id = %s", [old.id])
        old.invalidate_recordset(['create_date'])
        new = self._to_board()
        self.assertEqual(len(new), 1)
        self.assertNotEqual(new, old)
        self._move('ready')
        self.assertEqual((old.state, new.state), ('draft', 'to_approve'))
