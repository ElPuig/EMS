from odoo.addons.ems.models.shared.server_flag import SERVER_FLAG
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import as_modify_evaluation, create_role_employee, create_role_user, start_board
from .test_grade_claim import build_claim_fixture

TEXTS = {'analysis_results': 'Half passed', 'analysis_improvements': 'More practice', 'analysis_planning': 'Complete'}


class TestGradeAnalysis(TransactionCase):
    """Issue #917: the evaluation analysis, mandatory before the board and the finalisation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.hos_user = cls.tutor.parent_id.parent_id.user_id
        cls.env['ems.teaching'].create({'teacher_id': cls.teacher.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
        cls.session = cls.grade_subject

    def _as(self, user, record=None):
        return (record or self.session).with_user(user)

    def _tasks(self, xmlid='ems.mail_activity_grade_analysis'):
        return self.session.activity_ids.filtered(lambda activity: activity.activity_type_id == self.env.ref(xmlid))

    def _send_tasks(self):
        return self._tasks('ems.mail_activity_grade_analysis_to_tutor')

    def _other_group_taught_by(self, teacher):
        group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': self.level.id, 'study_id': self.study.id})
        self.env['ems.teaching'].create({'teacher_id': teacher.id, 'group_id': group.id, 'subject_id': self.subject.id})
        return group

    def test_three_texts_are_required(self):
        self.assertTrue(self.session.analysis_pending)
        self.assertIn('0 of 3', self.session.analysis_notice)
        self.session.write(TEXTS)
        self.assertFalse(self.session.analysis_pending)
        self.assertFalse(self.session.analysis_notice)

    def test_blank_text_does_not_count(self):
        self.session.write(dict(TEXTS, analysis_planning='   '))
        self.assertTrue(self.session.analysis_pending)

    def test_harmonization_only_with_another_team_in_another_group(self):
        co_teacher = create_role_employee(self, create_role_user(self, 'teacher', 'test_analysis_co', name='Analysis Co'))
        self.env['ems.teaching'].create({'teacher_id': co_teacher.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.session.write(TEXTS)
        self.assertFalse(self.session.analysis_pending, "Co-teaching alone asks for no harmonization")
        other = self._other_group_taught_by(self.teacher)
        self.env['ems.teaching'].create({'teacher_id': co_teacher.id, 'group_id': other.id, 'subject_id': self.subject.id})
        self.session.invalidate_recordset()
        self.assertFalse(self.session.analysis_pending, "The same team in both groups")
        other_user = create_role_user(self, 'teacher', 'test_analysis_other', name='Analysis Other')
        self._other_group_taught_by(create_role_employee(self, other_user)).acronym = 'C'
        self.session.invalidate_recordset()
        self.assertTrue(self.session.analysis_pending)
        self.assertIn('Harmonization analysis', self.session.analysis_notice)

    def test_nothing_required_without_students(self):
        self.session.grade_subject_line_ids.unlink()
        self.assertFalse(self.session.analysis_pending)

    def test_search_pending(self):
        pending = self.env['ems.grade_subject'].search([('analysis_pending', '=', True)])
        self.assertIn(self.session, pending)
        self.session.write(TEXTS)
        self.assertNotIn(self.session, self.env['ems.grade_subject'].search([('analysis_pending', '=', True)]))

    def test_who_writes_it_and_until_when(self):
        self._as(self.teacher_user).write({'analysis_results': 'While open'})
        # Issue #973: while open, not the tutor of a subject they do not teach.
        for user in (self.other_teacher_user, self.tutor_user):
            with self.assertRaises(UserError):
                self._as(user).write({'analysis_results': 'No'})
        # Issue #951: in the board only the tutor's chain writes it.
        self.session.evaluation_id.state = 'board'
        # The tutor's chain too waits for the board's session to start.
        with self.assertRaisesRegex(UserError, 'has not been started'):
            self._as(self.tutor_user).write({'analysis_results': 'Not yet'})
        start_board(self.session)
        self.assertFalse(self._as(self.teacher_user).can_edit_analysis)
        with self.assertRaises(UserError):
            self._as(self.teacher_user).write({'analysis_results': 'Written in the board'})
        for user in (self.tutor_user, self.hos_user):
            self._as(user).write({'analysis_results': user.login})
        self.session.evaluation_id.state = 'ready'
        with self.assertRaises(UserError):
            self._as(self.tutor_user).write({'analysis_results': 'Frozen'})
        self.session.evaluation_id.state = 'published'
        self._as(self.teacher_user).write({'analysis_results': 'After publishing'})
        self.session.evaluation_id.state = 'final'
        with self.assertRaises(UserError):
            self._as(self.teacher_user).write({'analysis_results': 'Too late'})

    def test_task_from_the_first_grade_until_complete(self):
        self.assertFalse(self._tasks())
        self.env['ems.grade_subject'].with_user(self.teacher_user).apply_grade_changes(
            {str(self.line2.id): {'score': 6, 'is_scored': True}}, {})
        self.assertEqual(self._tasks().user_id, self.teacher_user)
        self._as(self.teacher_user).write(TEXTS)
        self.assertFalse(self._tasks())

    def test_board_needs_it_unless_told_otherwise(self):
        with self.assertRaisesRegex(UserError, 'evaluation analysis is missing'):
            as_modify_evaluation(self.session.evaluation_id, self.hos_user).write({'state': 'board'})
        # A caller sending the flag itself lifts nothing (issue #976).
        with self.assertRaisesRegex(UserError, 'evaluation analysis is missing'):
            as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=True).write({'state': 'board'})
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=SERVER_FLAG).write({'state': 'board'})
        self.assertEqual(self.session.state, 'board')

    def test_task_asks_to_send_it_to_the_tutor_in_the_board(self):
        """Issue #951: whoever cannot write it in the board is asked to send it to the tutor."""
        tutor_teaches = {'teacher_id': self.tutor.id, 'group_id': self.group.id, 'subject_id': self.subject.id}
        self.env['ems.teaching'].create(tutor_teaches)
        self.session.invalidate_recordset()
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=SERVER_FLAG).write({'state': 'board'})
        start_board(self.session)
        self.assertEqual(self._send_tasks().user_id, self.teacher_user)
        self.assertEqual(self._tasks().user_id, self.tutor_user, "A tutor who teaches it writes it")
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).write({'state': 'open'})
        self.assertFalse(self._send_tasks())
        self.assertEqual(self._tasks().user_id, self.teacher_user | self.tutor_user)
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=SERVER_FLAG).write({'state': 'board'})
        self._as(self.tutor_user).write(TEXTS)
        self.assertFalse(self._send_tasks() | self._tasks())

    def test_no_task_while_ready_to_publish(self):
        """Nobody asked can write it then; the task comes back with the publication."""
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=SERVER_FLAG).write({'state': 'board'})
        self.session.evaluation_id.state = 'ready'
        self.assertFalse(self._send_tasks() | self._tasks())
        self.session.evaluation_id.state = 'published'
        self.assertEqual(self._tasks().user_id, self.teacher_user)

    def test_finalising_always_needs_it(self):
        self.session.evaluation_id.state = 'published'
        with self.assertRaisesRegex(UserError, 'evaluation analysis is missing'):
            as_modify_evaluation(self.session.evaluation_id, self.hos_user).with_context(ems_skip_analysis_check=True).write({'state': 'final'})
        self.session.write(TEXTS)
        as_modify_evaluation(self.session.evaluation_id, self.hos_user).write({'state': 'final'})

    def test_state_wizard_warns_and_lets_force(self):
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self.hos_user).create({
            'mode': 'group', 'group_ids': [(6, 0, self.group.ids)]})
        wizard.target_state = 'board'
        self.assertIn('Results analysis', wizard.analysis_warning)
        with self.assertRaises(UserError):
            wizard.action_apply_state()
        wizard.meeting_ids.start_datetime = '2030-12-20 10:00:00'
        wizard.action_force_state()
        self.assertEqual(self.session.state, 'board')

    def test_a_text_written_meanwhile_is_not_overwritten(self):
        loaded = {'analysis_results': ''}
        self.assertFalse(self.session.ems_analysis_conflict(loaded, {'analysis_results': 'Mine'}))
        self.session.analysis_results = 'Theirs'
        self.assertIn('Theirs', self.session.ems_analysis_conflict(loaded, {'analysis_results': 'Mine'}))
        self.assertFalse(self.session.ems_analysis_conflict(loaded, {'analysis_results': 'Theirs'}))

    def test_archived_before_the_sessions_are_deleted(self):
        self.session.write(TEXTS)
        course = self.env.company.current_course_id
        self.session._ems_archive_analysis(course)
        self.session.unlink()
        record = self.env['ems.grade_analysis_record'].search([('group_id', '=', self.group.id)])
        self.assertEqual((record.course_id, record.analysis_results, record.teacher_ids), (course, 'Half passed', self.teacher))
        Record = self.env['ems.grade_analysis_record']
        for user in (self.teacher_user, self.hos_user):
            self.assertTrue(Record.with_user(user).search([('id', '=', record.id)]))
        self.assertFalse(Record.with_user(self.other_teacher_user).search([('id', '=', record.id)]))


class TestGradeAnalysisBoardMinute(TransactionCase):
    """Issue #917: the analyses in the evaluation board's minute."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.hos_user = cls.tutor.parent_id.parent_id.user_id
        cls.session = cls.grade_subject
        cls.session.evaluation_id.state = 'board'
        cls.minute = cls.env['ems.minute'].search([('group_id', '=', cls.group.id), ('grade_round', '=', '1')])

    def _minute(self, user):
        return self.minute.with_user(user)

    def test_the_minute_lists_what_is_missing(self):
        self.assertEqual(self.minute.board_analysis_ids.subject_id, self.subject)
        self.assertIn('Results analysis', self.minute.board_analysis_ids.with_context(lang='en_US').status)
        self.assertIn('Anàlisi dels resultats', self.minute.board_analysis_ids.with_context(lang='ca_ES').status)
        self.assertIn('Results analysis', self.minute.board_analysis_warning)

    def test_the_copy_follows_the_session_while_the_minute_is_written(self):
        self.session.write(TEXTS)
        line = self.minute.board_analysis_ids
        self.assertEqual((line.analysis_results, line.status), ('Half passed', False))
        self.minute.state = 'to_approve'
        self.session.analysis_results = 'Later'
        self.assertEqual(line.analysis_results, 'Half passed')
        self.minute.state = 'meeting'
        self.assertEqual(line.analysis_results, 'Later')

    def test_the_tutor_writes_it_from_the_minute(self):
        """Issue #959: a line opens its session's analysis for whoever may write it, while the
        minute is being written."""
        self.minute.state = 'meeting'
        line = self.minute.board_analysis_ids
        self.assertTrue(line.with_user(self.tutor_user).can_edit)
        self.assertFalse(line.with_user(self.other_teacher_user).can_edit)
        action = line.with_user(self.tutor_user).action_open_analysis()
        self.assertEqual((action['res_model'], action['res_id']), ('ems.grade_subject', self.session.id))
        self.assertEqual(action['views'], [(self.env.ref('ems.view_grade_subject_analysis_form').id, 'form')])
        self.session.with_user(self.tutor_user).write(TEXTS)
        self.assertEqual((line.analysis_results, line.status), ('Half passed', False))
        self.minute.state = 'to_approve'
        line.invalidate_recordset(['can_edit'])
        self.assertFalse(line.with_user(self.tutor_user).can_edit, "The copy is frozen once sent")

    def _past_the_board(self):
        """While the board is open the minute is only sent by finishing its session: by hand it is
        offered once the evaluation has left it, with the minute back in the meeting."""
        self.session.evaluation_id.with_context(ems_skip_analysis_check=True).state = 'ready'
        self.minute.state = 'meeting'

    def _admin(self):
        return create_role_user(self, 'academic_admin', 'analysis_minute_admin', name='Analysis Minute Admin')

    def test_it_is_not_sent_by_hand_while_missing(self):
        """Issue #958: the evaluation sends a board's minute; by hand only the administrator, and
        still not without every analysis."""
        self.minute.state = 'meeting'
        admin = self._minute(self._admin())
        with self.assertRaisesRegex(UserError, 'finishing its session'):
            admin.action_submit()
        self._past_the_board()
        for user in (self.tutor_user, self.hos_user):
            for method in ('action_open_submit_dialog', 'action_submit', 'action_submit_without_analysis'):
                with self.assertRaisesRegex(UserError, 'advancing the evaluation'):
                    getattr(self._minute(user), method)()
        for method in ('action_open_submit_dialog', 'action_submit'):
            with self.assertRaisesRegex(UserError, 'evaluation analysis is missing'):
                getattr(admin, method)()
        self.session.write(TEXTS)
        admin.action_open_submit_dialog()

    def test_the_administrator_can_send_it_anyway(self):
        self._past_the_board()
        minute = self._minute(self._admin())
        self.assertTrue(minute.can_force_analysis)
        minute.action_submit_without_analysis()
        self.assertEqual(self.minute.state, 'to_approve')
        self.assertTrue(self.minute.board_analysis_ids.status)
