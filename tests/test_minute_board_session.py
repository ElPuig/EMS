import importlib.util
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase
from odoo.tools import file_path

from .common import next_student_id, previous_course, write_grade_analysis
from .test_grade_claim import build_claim_fixture


class TestMinuteBoardSession(TransactionCase):
    """Issue #949: the board session started and finished from the tutors' view, and the board minute
    following the state of the evaluation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        write_grade_analysis(cls.grade_subject)
        # The jobs (draft email, approval) run right away.
        cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
        cls.grade_subject = cls.grade_subject.with_env(cls.env)
        cls.head_of_studies = cls.head_of_studies.with_env(cls.env)

    def _to_board(self):
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        return self.grade_subject.evaluation_id._ems_board_minutes()

    def _see_everybody(self, minute):
        minute.board_student_ids.with_user(self.tutor_user).ems_mark_seen()

    def _move(self, state):
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': state})

    def _mails(self, minute):
        return self.env['mail.message'].search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)]).mapped('body')

    def test_nothing_is_written_until_the_session_starts(self):
        """The tutor, and whoever is above, only reads the board until the session is started; the
        call stays theirs to prepare, and the administrator is never stopped."""
        minute = self._to_board()
        session = self.grade_subject.with_user(self.tutor_user)
        grade = self.grade_subject.grade_outcome_line_ids[0].with_user(self.tutor_user)
        comment = self.grade_subject.grade_subject_line_ids[0].with_user(self.tutor_user)
        line = minute.board_student_ids[0].with_user(self.tutor_user)
        tutor_minute = minute.with_user(self.tutor_user)
        writes = {
            'grade': lambda: grade.write({'score': 7, 'is_scored': True}),
            'comment': lambda: comment.write({'notes': 'Not yet'}),
            'analysis': lambda: session.write({'analysis_results': 'Not yet'}),
            'student line': lambda: line.write({'comments': 'Not yet'}),
            'group data': lambda: tutor_minute.write({'previous_approval_notes': 'Not yet'}),
            'difficulty': lambda: tutor_minute.board_difficulty_ids[0].write({'tests': 'Not yet'}),
            'outcomes button': lambda: tutor_minute.action_board_refresh_grades(),
        }
        self.assertFalse(session.can_edit or session.can_edit_analysis or line.can_edit_line)
        self.assertTrue(tutor_minute.board_content_locked)
        view = self.env['ems.grade_evaluation'].with_user(self.tutor_user).get_evaluation_view(
            session.group_id.id, session.round)
        self.assertEqual((view['students_readonly'], view['editable_states']), (True, []))
        for label, write in writes.items():
            with self.subTest(label), self.assertRaisesRegex(UserError, 'has not been started'):
                write()
        self.assertFalse(minute.with_user(self.env.ref('base.user_admin')).board_content_locked)

        tutor_minute.action_board_start_session()
        self.env.invalidate_all()
        self.assertTrue(session.can_edit and session.can_edit_analysis and line.can_edit_line)
        for label, write in writes.items():
            with self.subTest(label):
                write()
        view = self.env['ems.grade_evaluation'].with_user(self.tutor_user).get_evaluation_view(
            session.group_id.id, session.round)
        self.assertEqual((view['students_readonly'], view['editable_states']), (False, ['open', 'board']))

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
            self._see_everybody(minute)
            minute.with_user(self.tutor_user).action_board_finish_session()
        self.assertEqual(self.grade_subject.state, 'ready')
        self.assertEqual(minute.state, 'to_approve')
        self.assertEqual(send_draft.call_count, 1)
        self.assertEqual(minute.submitted_by_id, self.tutor_user)

    def test_only_a_session_being_held_is_finished(self):
        minute = self._to_board()
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session()

    def _room(self):
        # A room of its own: a real one may be taken at the hour the suite runs.
        return self.env['ems.space'].create({
            'code': 'TMBS-A', 'name': 'Test Board Room', 'reservable': True,
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id})

    def test_holding_a_board_never_touches_its_room_reservation(self):
        """Issue #1015: the room is reserved as planned. Starting late, over what comes next in it,
        and running long neither move the reservation nor fail."""
        minute = self._to_board()
        room = self._room()
        planned = fields.Datetime.now().replace(second=0, microsecond=0) + timedelta(days=3)
        minute.sudo().write({'space_id': room.id, 'start_datetime': planned, 'duration': 0.5})
        reservation = minute.space_reservation_ids
        now = fields.Datetime.now().replace(second=0, microsecond=0)
        self.env['ems.space_reservation'].create(
            {'space_id': room.id, 'start_datetime': now + timedelta(minutes=30), 'duration': 1, 'reason': 'Next one'})
        minute.with_user(self.tutor_user).action_board_start_session()
        self.assertGreaterEqual(minute.start_datetime, now)
        self.assertEqual((reservation.start_datetime, reservation.duration), (planned, 0.5))
        self._see_everybody(minute)
        later = minute.start_datetime + timedelta(minutes=90)
        with patch.object(fields.Datetime, 'now', return_value=later):
            minute.with_user(self.tutor_user).action_board_finish_session()
        self.assertEqual((minute.state, minute.duration), ('to_approve', 1.5))
        self.assertEqual(minute.space_reservation_ids, reservation)
        self.assertEqual((reservation.start_datetime, reservation.duration), (planned, 0.5))

    # --- issue #1019: a reinforcement group follows the boards of its students' main groups ---------

    def _reinforced(self):
        """A reinforcement group of two main groups with a student each, everything in the board.
        Returns its session and the second main group's."""
        other = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id, 'tutor_id': self.tutor.id})
        student = self.env['res.partner'].create({
            'name': 'Second Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': other.id})
        reinforcement = self.env['ems.group'].create({
            'name': 'T1019 Reinforcement', 'group_type': 'reinforcement', 'acronym': 'TR',
            'parent_group_ids': [(6, 0, (self.group | other).ids)]})
        sessions = self.env['ems.grade_subject']
        for group in (other, reinforcement):
            for enrolled in (student if group == other else student | self.student):
                self.env['ems.enrollment'].create({'student_id': enrolled.id, 'group_id': group.id, 'subject_id': self.subject.id})
            session = self.env['ems.grade_subject'].create(
                {'group_id': group.id, 'subject_id': self.subject.id, 'round': '1', 'teacher_id': self.teacher.id})
            session.fill_students()
            sessions |= session
        write_grade_analysis(sessions)
        (sessions | self.grade_subject).evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        return sessions[1], sessions[0]

    def _hold(self, session):
        minute = session.evaluation_id._ems_board_minutes()
        minute.with_user(self.tutor_user).action_board_start_session()
        self._see_everybody(minute)
        minute.with_user(self.tutor_user).action_board_finish_session()

    def test_the_reinforcement_is_ready_once_all_its_students_boards_are(self):
        reinforcement, second = self._reinforced()
        self._hold(self.grade_subject)
        self.assertEqual((self.grade_subject.state, reinforcement.state), ('ready', 'board'))
        self._hold(second)
        self.assertEqual(reinforcement.state, 'ready')
        # One of them reopened: back to the board, and forwards again with it.
        second.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        self.assertEqual(reinforcement.state, 'board')
        second.evaluation_id.with_user(self.head_of_studies).write({'state': 'ready'})
        self.assertEqual(reinforcement.state, 'ready')

    def test_the_migration_moves_a_reinforcement_left_in_the_board(self):
        reinforcement, second = self._reinforced()
        # As before this fix: the boards finished, the reinforcement behind.
        self.env.flush_all()
        evaluations = (self.grade_subject | second).evaluation_id
        self.env.cr.execute("UPDATE ems_grade_evaluation SET state = 'ready' WHERE id IN %s", [tuple(evaluations.ids)])
        self.env.invalidate_all()
        self._migrate()
        self.assertEqual(reinforcement.state, 'ready')

    def test_modify_evaluation_of_a_main_group_moves_its_reinforcement(self):
        """The way out by hand: the reinforcement group is not listed, its main group takes it along."""
        reinforcement, second = self._reinforced()
        self._hold(self.grade_subject)
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [(6, 0, self.group.ids)]})
        wizard.target_state = 'ready'
        self.assertIn('T1019 Reinforcement', wizard.summary)
        wizard.action_apply_state()
        self.assertEqual((reinforcement.state, second.state), ('ready', 'board'))

    def _migrate(self):
        path = file_path('ems/migrations/18.0.0.57.0/post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_migration_57_0', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, '18.0.0.56.0')
        self.env.invalidate_all()

    def test_migration_puts_online_boards_back_in_person(self):
        minute = self._to_board()
        minute.sudo().modality = 'online'
        self.env.flush_all()
        self._migrate()
        self.assertEqual(minute.modality, 'in-person')
        self.assertFalse(minute.space_reservation_ids)

    def test_not_finished_once_the_evaluation_left_the_board(self):
        minute = self._to_board()
        minute.with_user(self.tutor_user).action_board_start_session()
        self._see_everybody(minute)
        self._move('open')
        with self.assertRaisesRegex(UserError, 'while the evaluation is in the board'):
            minute.with_user(self.tutor_user).action_board_finish_session()

    def test_ready_to_publish_closes_the_attendance(self):
        minute = self._to_board()
        minute.sudo().attendance_mode = 'nfc'
        minute.with_user(self.tutor_user).action_board_start_session()
        minute.presence_id.sudo().state = 'open'
        self._move('ready')
        self.assertEqual(minute.presence_id.sudo().state, 'closed')

    def test_no_draft_once_the_evaluation_went_back(self):
        """The job runs later: it looks at the minute again."""
        minute = self._to_board()
        minute.sudo().attendee_ids = [(4, self.teacher.id)]
        self.teacher.sudo().work_email = 'board.teacher@example.com'
        minute.with_user(self.tutor_user).action_board_start_session()
        with patch.object(type(minute), 'action_send_draft', autospec=True) as send_draft:
            minute._ems_board_send_draft()
        self.assertFalse(send_draft.call_count)

    def test_a_missing_analysis_stops_the_tutor_not_the_head_of_studies(self):
        minute = self._to_board()
        minute.with_user(self.tutor_user).action_board_start_session()
        self._see_everybody(minute)
        self.grade_subject.sudo().analysis_results = False
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session()
        with self.assertRaises(UserError):
            minute.with_user(self.tutor_user).action_board_finish_session(force=True)
        self.assertEqual(self.grade_subject.state, 'board')
        minute.with_user(self.head_of_studies).action_board_finish_session(force=True)
        self.assertEqual((self.grade_subject.state, minute.state), ('ready', 'to_approve'))

    def _closing_gaps(self, minute, user):
        return minute.with_user(user).with_context(lang='en_US').ems_board_step_data()['closing_gaps']

    def test_the_tutor_is_told_what_the_third_evaluation_lacks(self):
        """Issue #936: a warning only, over the group's students and sessions, with what each may read."""
        self.grade_subject.sudo().round = '3'
        # The group's student takes a module with another group, where another student is graded too.
        other_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        foreigner = self.env['res.partner'].create({
            'name': 'Other Group Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': other_group.id})
        subject = self.env['ems.subject'].create({
            'code': 'TGCSUB2', 'acronym': 'TGC2', 'name': 'Second', 'study_ids': [(4, self.study.id)]})
        self.env['ems.outcome'].create({'code': 'TGCSUB2_01RA', 'acronym': 'RA1', 'name': 'Outcome', 'subject_id': subject.id})
        self.env['ems.enrollment'].create([
            {'student_id': student.id, 'group_id': other_group.id, 'subject_id': subject.id} for student in (self.student, foreigner)])
        self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '3',
            'teacher_id': self.teacher.id}).fill_students()
        self.grade_subject.provisional_outcome_ids = self.outcome1
        minute = self._to_board()
        own, elsewhere = f'{self.group.name}: 1 without a grade, 1 orientative (TGCS)', f'{other_group.name}: 1 without a grade (TGC2)'
        self.assertEqual(self._closing_gaps(minute, self.tutor_user), f'{own}\n{elsewhere}')
        self.assertEqual(self._closing_gaps(minute, self.head_of_studies), f'{own}\n{elsewhere}')
        minute.with_user(self.tutor_user).action_board_start_session()
        self._see_everybody(minute)
        minute.with_user(self.tutor_user).action_board_finish_session()
        self.assertEqual(self.grade_subject.state, 'ready')

    def test_nothing_is_said_of_other_rounds_or_a_complete_group(self):
        minute = self._to_board()
        self.assertEqual(self._closing_gaps(minute, self.tutor_user), '')
        self._move('open')
        self.grade_subject.sudo().round = '3'
        self.line2.sudo().write({'score': 0, 'is_scored': True})
        self.assertEqual(self._closing_gaps(self._to_board(), self.tutor_user), '')

    def test_students_not_seen_stop_the_tutor_not_the_head_of_studies(self):
        minute = self._to_board()
        line = minute.board_student_ids
        # Before the session starts, showing a student does not count.
        line.with_user(self.tutor_user).ems_mark_seen()
        self.assertFalse(line.reviewed)
        minute.with_user(self.tutor_user).action_board_start_session()
        with self.assertRaises(AccessError):
            line.with_user(self.other_teacher_user).ems_mark_seen()
        data = minute.with_user(self.tutor_user).ems_board_step_data()
        self.assertEqual((data['seen'], data['students'], data['unseen'], data['can_force']),
                         (0, 1, [self.student.name], False))
        with self.assertRaisesRegex(UserError, self.student.name):
            minute.with_user(self.tutor_user).action_board_finish_session()
        self.assertTrue(minute.with_user(self.head_of_studies).ems_board_step_data()['can_force'])
        minute.with_user(self.head_of_studies).action_board_finish_session(force=True)
        self.assertEqual(self.grade_subject.state, 'ready')

    def test_a_student_without_subjects_is_not_waited_for(self):
        """Nobody can be shown a student the tutors' view does not list."""
        minute = self._to_board()
        other = self.env['res.partner'].create({'name': 'No Subjects Student', 'contact_type': 'student',
                                                'student_id': next_student_id(), 'main_group_id': self.group.id})
        minute.sudo().board_student_ids = [(0, 0, {'student_id': other.id})]
        self.assertEqual(minute.ems_board_step_data()['unseen'], [self.student.name])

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
        self.assertEqual(self.grade_subject.state, 'published')
        self.assertEqual(minute.state, 'to_approve')

    def test_a_minute_of_an_earlier_course_is_left_alone(self):
        """Only the current course's minute follows the evaluation (issue #947)."""
        old = self._to_board()
        self._move('open')
        course = self.env['ems.minute']._ems_board_course()
        old.sudo().course_id = previous_course(self.env, course)
        new = self._to_board()
        self.assertNotEqual(new, old)
        self.assertFalse(old.board_sessions_state)
        self._move('ready')
        self.assertEqual((old.state, new.state), ('draft', 'to_approve'))
