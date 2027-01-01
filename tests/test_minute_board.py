from odoo import Command, fields
import re
from datetime import date, timedelta
from unittest.mock import patch

from odoo.addons.ems.models.shared.server_flag import SERVER_FLAG
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, next_student_id, write_grade_analysis, start_board
from .test_grade_claim import build_claim_fixture


class TestMinuteBoard(TransactionCase):
    """Issue #880: the evaluation board minute, created when a group's sessions reach the board."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        write_grade_analysis(cls.grade_subject)
        cls.Minute = cls.env['ems.minute']
        cls.board_type = cls.env.ref('__import__.minute_type_board')

    def _to_board(self):
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        start_board(self.grade_subject)
        return self.Minute.search([('type_id', '=', self.board_type.id), ('group_id', '=', self.group.id),
                                   ('grade_round', '=', '1')])

    def test_minute_created_once_when_the_sessions_reach_the_board(self):
        minute = self._to_board()
        self.assertEqual(len(minute), 1)
        self.assertEqual(minute.redactor_employee_id.id, self.tutor.id)
        self.assertEqual(minute.board_difficulty_ids.mapped('area'), ['a', 'b', 'c', 'd'])
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        # RA1 graded 4 (failed), RA2 not graded.
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 1))
        self.assertEqual(minute.activity_ids.user_id, self.tutor_user)
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'open'})
        self.assertEqual(self._to_board(), minute)

    def test_pdf_prints_everything_recorded_at_the_board(self):
        minute = self._to_board()
        minute.board_difficulty_ids.filtered(lambda line: line.area == 'a').write(
            {'tests': 'Initial questionnaire', 'diagnosis': 'fair', 'priority': 'high'})
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        line.write({'comments': 'Team comment on the student', 'family_comment': 'Comment for the family', 'works': True})
        html = self.env['ir.actions.report']._render_qweb_html('ems.report_minute', minute.ids)[0].decode()
        # The ratings' labels, in whatever language the PDF came out in.
        env = self.env(context=dict(self.env.context, lang=re.search(r'data-oe-lang="(\w+)"', html).group(1)))
        Difficulty = env['ems.minute.board.difficulty']
        self.assertIn('Initial questionnaire', html)
        self.assertIn(f"<td>{dict(Difficulty._fields['diagnosis']._description_selection(env))['fair']}</td>", html)
        self.assertIn(f"<td>{dict(Difficulty._fields['priority']._description_selection(env))['high']}</td>", html)
        self.assertIn('Team comment on the student', html)
        self.assertIn(f'<td>{minute.board_outcomes_passed} / {minute.board_outcomes_evaluated} (', html)
        self.assertIn('Comment for the family', html)

    def test_another_tutor_is_like_any_other_teacher(self):
        """Issue #883: the minute type's approver post (Tutor/a) is held by every tutor; once the
        minute names its group's tutor, the others neither read it, nor its lines, nor write it."""
        minute = self._to_board()
        other_user = create_role_user(self, 'tutor', 'board_other_tutor', name='Board Other Tutor')
        other = create_role_employee(self, other_user)
        if minute.approver_role_id:
            minute.approver_role_id.sudo().with_context(ems_syncing_roles=True).write({'employee_ids': [(4, other.id)]})
        self.assertTrue(minute.approver_employee_id)
        self.assertFalse(self.Minute.with_user(other_user).search([('id', '=', minute.id)]))
        self.assertFalse(self.env['ems.minute.board.student'].with_user(other_user).search([('minute_id', '=', minute.id)]))
        self.assertFalse(self.env['ems.minute.board.difficulty'].with_user(other_user).search([('minute_id', '=', minute.id)]))
        with self.assertRaises(AccessError):
            minute.with_user(other_user).write({'abstract': 'not my group'})
        self.assertTrue(self.Minute.with_user(self.tutor_user).search([('id', '=', minute.id)]))

    def test_the_groups_teachers_read_the_board_minute_but_do_not_write_it(self):
        """Issue #958: whoever teaches something to the group sees what the tutor sees in the board view,
        read only (who sees nothing: test_grade_evaluation_access)."""
        minute = self._to_board()
        teacher_user = create_role_user(self, 'teacher', 'board_group_teacher', name='Board Group Teacher')
        teacher = create_role_employee(self, teacher_user)
        self.env['ems.teaching'].create({'teacher_id': teacher.id, 'group_id': self.group.id, 'subject_id': self.grade_subject.subject_id.id})
        self.assertTrue(self.Minute.with_user(teacher_user).search([('id', '=', minute.id)]))
        self.assertTrue(self.env['ems.minute.board.student'].with_user(teacher_user).search([('minute_id', '=', minute.id)]))
        self.assertTrue(self.Minute.with_user(teacher_user).browse(minute.id).board_student_ids)
        self.assertFalse(self.Minute.with_user(teacher_user).browse(minute.id).can_edit_board)
        with self.assertRaises(AccessError):
            minute.with_user(teacher_user).write({'abstract': 'not mine'})

    def test_who_sees_every_minute_sees_its_board_lines(self):
        """The administrator and the quality coordinator open and correct a board minute of a group
        they have nothing to do with, lines included."""
        minute = self._to_board()
        for role in ('academic_admin', 'quality_admin'):
            user = create_role_user(self, role, f'board_{role}', name=f'Board {role}')
            if role == 'quality_admin':   # the coordination is held by a teacher
                user.groups_id = [(4, self.env.ref('ems.group_teacher').id)]
            create_role_employee(self, user)
            seen = minute.with_user(user)
            self.assertEqual(seen.board_student_ids.student_id, minute.board_student_ids.student_id, role)
            self.assertEqual(len(seen.board_difficulty_ids.mapped('area')), 4, role)
            seen.board_student_ids[:1].write({'comments': f'Seen by {role}'})
            seen.board_difficulty_ids[:1].write({'tests': f'Seen by {role}'})

    def test_only_who_writes_the_minute_updates_it_from_the_grades(self):
        """A teacher who only attends the board reads it: no "Update the outcomes" button, and
        the board's tables are read-only for them."""
        minute = self._to_board()
        minute.sudo().attendee_ids = [(4, self.other_teacher_user.employee_id.id)]
        self.assertTrue(minute.with_user(self.tutor_user).can_edit_board)
        attendee = minute.with_user(self.other_teacher_user)
        self.assertFalse(attendee.can_edit_board)
        with self.assertRaises(AccessError):
            attendee.action_board_refresh_grades()

    def test_difficulties_start_with_the_default_texts(self):
        Default = self.env['ems.minute.board.difficulty.default']
        default = Default.search([('area', '=', 'b')]) or Default.create({'area': 'b'})
        default.write({'tests': 'Default tests', 'objectives': 'Default objectives'})
        minute = self._to_board()
        area_b = minute.board_difficulty_ids.filtered(lambda line: line.area == 'b')
        self.assertEqual((area_b.tests, area_b.objectives), ('Default tests', 'Default objectives'))
        # Each minute keeps its own copy.
        default.tests = 'Changed later'
        self.assertEqual(area_b.tests, 'Default tests')

    def test_group_outcome_totals_follow_the_students(self):
        minute = self._to_board()
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        line.write({'passed_count': 3, 'evaluated_count': 4})
        others = sum((minute.board_student_ids - line).mapped('passed_count')), \
            sum((minute.board_student_ids - line).mapped('evaluated_count'))
        self.assertEqual((minute.board_outcomes_passed, minute.board_outcomes_evaluated), (3 + others[0], 4 + others[1]))
        self.assertAlmostEqual(minute.board_outcomes_passed_rate,
                               minute.board_outcomes_passed / minute.board_outcomes_evaluated)
        minute.board_student_ids.write({'passed_count': 0, 'evaluated_count': 0})
        self.assertEqual(minute.board_outcomes_passed_rate, 0.0)

    def test_a_subject_left_at_the_board_leaves_the_counts(self):
        """Issue #936: a graded subject the student stops taking while the board is held leaves the grid
        and the minute's counts."""
        minute = self._to_board()
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        line.write({'comments': 'Talked about', 'works': True})
        self.assertEqual(line.evaluated_count, 1)
        self.assertEqual(minute._ems_board_students_to_see(), line)
        self.env['ems.enrollment'].search([('student_id', '=', self.student.id), ('subject_id', '=', self.subject.id)]
                                          ).with_context(ems_bypass_grade_guard=SERVER_FLAG).unlink()
        self.assertFalse(self.grade_subject.grade_outcome_line_ids | self.line1.exists())
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 0))
        self.assertEqual((line.exists().comments, line.works), ('Talked about', True))
        self.assertFalse(minute._ems_board_students_to_see())

    def test_refresh_reads_the_grades_again(self):
        minute = self._to_board()
        self.line2.sudo().write({'score': 7, 'is_scored': True})
        minute.action_board_refresh_grades()
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        self.assertEqual((line.passed_count, line.evaluated_count), (1, 2))

    def test_writing_task_done_once_sent_for_approval(self):
        minute = self._to_board()
        minute.sudo().state = 'to_approve'
        self.assertFalse(minute.activity_ids.filtered(
            lambda activity: activity.activity_type_id == self.env.ref('ems.mail_activity_board_minute_write')))

    def _classmate(self, name, **vals):
        """Another student of the group, enrolled in its subject."""
        student = self.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group.id, **vals})
        self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        return student

    def _leave(self, student, reason=False, kind='withdrawal', days_ago=0):
        """The exit as the withdrawal wizard registers it: it deletes the enrollments."""
        student._ems_register_exit(kind, self.today - timedelta(days=days_ago), reason)

    def _centre_text(self, text):
        return self.env['res.company']._ems_centre_env()._(text)

    def _set_current_course(self):
        self.env.company.current_course_id = self.Minute._ems_board_course()

    def test_withdrawals_are_filled_from_the_registered_exits(self):
        """Issue #1026: the exit takes the student off the group and its enrollments, so they are read
        from the academic history; without a reason, the kind of exit."""
        self._set_current_course()
        students = {name: self._classmate(name) for name in ('Exit A', 'Exit B', 'Exit C', 'Exit D', 'Exit E')}
        self._leave(students['Exit A'], reason='Moved to\nanother town')
        self._leave(students['Exit B'])
        self._leave(students['Exit C'], kind='expulsion')
        self._leave(students['Exit D'])
        students['Exit D'].withdrawal_mode = 'ex_officio'   # its case file (TestExOfficioWithdrawal) sets it
        self._leave(students['Exit E'])
        students['Exit E'].withdrawal_mode = False   # those registered before issue #726
        minute = self._to_board()
        self.assertEqual(minute.board_withdrawals.split('\n'), [
            'Exit A: Moved to another town',
            f"Exit B: {self._centre_text('Voluntary withdrawal')}",
            f"Exit C: {self._centre_text('Expulsion')}",
            f"Exit D: {self._centre_text('Ex officio withdrawal')}",
            f"Exit E: {self._centre_text('Withdrawal')}"])

    def test_calculated_data_is_only_ems_to_write(self):
        """Neither on the screens nor by RPC, the administrator included."""
        minute = self._to_board()
        line = minute.board_student_ids[:1]
        calculated = {minute: {'board_withdrawals': 'By hand', 'board_absence_count': 3, 'board_unjustified_count': 3,
                               'board_period_from': '2020-01-01', 'board_period_to': '2020-01-01'},
                      line: {'passed_count': 9, 'evaluated_count': 9}}
        for user in (self.tutor_user, self.head_of_studies, self.env.ref('base.user_admin')):
            for record, vals in calculated.items():
                for name, value in vals.items():
                    with self.subTest(user=user.login, field=name), self.assertRaisesRegex(UserError, 'calculated by EMS'):
                        record.with_user(user).with_context(lang='en_US').write({name: value})
        for record, vals in calculated.items():
            fields_info = record.fields_get(list(vals), ['readonly'])
            self.assertTrue(all(info['readonly'] for info in fields_info.values()))
        with self.assertRaisesRegex(UserError, 'calculated by EMS'):
            line.with_user(self.tutor_user).with_context(lang='en_US').create(
                {'minute_id': minute.id, 'student_id': self.student.id, 'passed_count': 9})

    def test_withdrawals_are_kept_up_to_date_until_the_minute_is_approved(self):
        self._set_current_course()
        students = [self._classmate(f'Up To Date {letter}') for letter in 'ABC']
        self._leave(students[0], reason='First reason')
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        minute = self.grade_subject.evaluation_id._ems_board_minutes()
        self.assertEqual(minute.board_withdrawals, 'Up To Date A: First reason')
        # The session starts, maybe days later.
        students[0].exit_reason = 'Corrected reason'
        self._leave(students[1], reason='Before the session')
        minute.with_user(self.tutor_user).action_board_start_session()
        self.assertEqual(minute.board_withdrawals, 'Up To Date A: Corrected reason\nUp To Date B: Before the session')
        # On request, with an exit undone.
        students[1]._ems_convert_to_student()
        minute.with_user(self.tutor_user).action_board_refresh_grades()
        self.assertEqual(minute.board_withdrawals, 'Up To Date A: Corrected reason')
        # The absences too, over the same term.
        term = (minute.board_period_from, minute.board_period_to)
        with patch.object(type(minute), '_ems_board_absences', return_value=(3, 4)) as absences:
            minute.with_user(self.tutor_user).action_board_refresh_grades()
        self.assertEqual((minute.board_absence_count, minute.board_unjustified_count), (3, 4))
        self.assertEqual(absences.call_args.args[1:], term)
        # Finished: the draft says what is registered then, and an approved minute is not touched.
        self._leave(students[2], reason='During the board')
        minute._ems_board_submit()
        self.assertEqual(minute.board_withdrawals, 'Up To Date A: Corrected reason\nUp To Date C: During the board')
        minute.state = 'approved'
        students[0].exit_reason = 'Too late'
        minute._ems_board_refresh_statistics()
        self.assertIn('Corrected reason', minute.board_withdrawals)
        # Up To Date C was in this minute's table and is listed: not again in the next.
        self.assertFalse(self._next_board(minute, '2').board_withdrawals)

    def test_withdrawals_leave_out_who_is_not_the_boards(self):
        """Neither another group's students, nor who graduated, nor who came back."""
        self._set_current_course()
        other_group = self.group.copy({'acronym': 'Z', 'tutor_id': False})
        self._leave(self._classmate('Other Group Student', main_group_id=other_group.id))
        graduate = self._classmate('Graduate Student')
        graduate.write({'exit_type': 'graduation', 'exit_date': self.today,
                        'exit_course_id': self.env.company.current_course_id.id})
        back = self._classmate('Back Student')
        self._leave(back)
        back._ems_convert_to_student()
        self.assertFalse(self._to_board().board_withdrawals)

    def test_expected_withdrawals_are_marked_apart(self):
        """A withdrawal being processed: said so, with the tutor's note, after the registered ones."""
        self._set_current_course()
        self._leave(self._classmate('Registered Student'), reason='Found a job')
        self._classmate('Expected Student').write({'withdrawal_expected': True, 'withdrawal_expected_note': 'Changes centre'})
        self._classmate('Another Expected Student').withdrawal_expected = True
        minute = self._to_board()
        in_process = self._centre_text('%s: withdrawal in process')
        self.assertEqual(minute.board_withdrawals.split('\n'), [
            'Registered Student: Found a job',
            in_process % 'Another Expected Student',
            in_process % 'Expected Student' + ' (Changes centre)'])
        self.assertIn('Expected Student', minute.board_student_ids.student_id.mapped('name'))

    def _next_board(self, minute, grade_round):
        following = minute.copy({'grade_round': grade_round})
        following._ems_board_prefill()
        return following

    def test_each_withdrawal_is_in_one_minute(self):
        """The next board lists whoever is in no minute yet, those registered late with an earlier exit
        date included, and not those the previous minute already listed."""
        self._set_current_course()
        self._leave(self._classmate('Listed Student'))
        late = self._classmate('Late Student')
        first = self._to_board()
        self.assertEqual(first.board_withdrawals, f"Listed Student: {self._centre_text('Voluntary withdrawal')}")
        self._leave(late, reason='Registered late', days_ago=10)
        self._leave(self._classmate('Joined Student'), reason='Joined after the first board')
        second = self._next_board(first, '2')
        self.assertEqual(second.board_withdrawals.split('\n'),
                         ['Joined Student: Joined after the first board', 'Late Student: Registered late'])
        self.assertFalse(self._next_board(second, '3').board_withdrawals)

    def test_a_withdrawal_missing_from_the_previous_minute_is_in_the_next(self):
        """The 1st evaluation's minutes of 2026 came out without theirs."""
        self._set_current_course()
        self._leave(self._classmate('Missing Student'), reason='Left out')
        first = self._to_board()
        first.sudo().write({'board_withdrawals': False, 'board_withdrawn_student_ids': [(5, 0, 0)]})
        self.assertEqual(self._next_board(first, '2').board_withdrawals, 'Missing Student: Left out')

    def test_an_exit_undone_and_registered_again_is_listed_again(self):
        self._set_current_course()
        student = self._classmate('Back Again Student')
        self._leave(student)
        first = self._to_board()
        student._ems_convert_to_student()
        student.main_group_id = self.group
        second = self._next_board(first, '2')
        self.assertFalse(second.board_withdrawals)
        self._leave(student, reason='For good')
        self.assertEqual(self._next_board(second, '3').board_withdrawals, 'Back Again Student: For good')

    def test_absence_statistics(self):
        # One student misses 2 of 4 hours (50%: above 25% and, unjustified, above 5%); another one
        # misses 1 of 10 hours, justified (10%: neither).
        other = self.env['res.partner'].create({
            'name': 'Claim Other Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id})
        self.env.company.attendance_manual_justified = True
        space = self.env['ems.space'].create({
            'code': 'TMB-A', 'name': 'Board Space', 'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id})
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, self.teacher.ids)], 'study_ids': [(6, 0, self.study.ids)],
            'subject_id': self.subject.id, 'group_ids': [(6, 0, self.group.ids)],
            'start_date': date(2040, 1, 1), 'end_date': date(2040, 12, 31)})
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': '0', 'start_time': 8, 'end_time': 9,
            'space_id': space.id, 'student_ids': [(6, 0, (self.student | other).ids)]})
        statuses = {self.student: ['miss', 'miss', 'attended', 'attended'],
                    other: ['justified'] + ['attended'] * 9}
        monday = date(2040, 1, 2)
        for week in range(10):
            lines = [(0, 0, {'student_id': student.id, 'status_id': self.env.ref(f'ems.attendance_status_{marks[week]}').id})
                     for student, marks in statuses.items() if week < len(marks)]
            self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': schedule.id, 'date': monday + timedelta(weeks=week), 'mode': 'scheduled',
                'session_teacher_id': self.teacher.id, 'attendance_session_line_ids': lines})
        minute = self.Minute.new({'type_id': self.board_type.id, 'group_id': self.group.id})
        counts = minute._ems_board_absences(self.student | other, date(2040, 1, 1), date(2040, 6, 30))
        self.assertEqual(counts, (1, 1))

    def test_tutor_comment_shown_in_the_portal_once_published(self):
        minute = self._to_board()
        minute.board_student_ids.filtered(lambda line: line.student_id == self.student).family_comment = 'Keep working on RA2.'
        self.assertEqual(self.student._ems_portal_grade_rounds(), [])
        for state in ('ready', 'published'):
            self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': state})
        self.assertEqual(self.student._ems_portal_grade_rounds()[0]['tutor_comment'], 'Keep working on RA2.')

    def test_family_comment_frozen_while_ready_to_publish(self):
        """Issue #921: once the evaluation is ready to publish, the tutor changes nothing the
        student and the family will read."""
        minute = self._to_board()
        line = minute.board_student_ids.filtered(lambda line: line.student_id == self.student)
        line.with_user(self.tutor_user).family_comment = 'Before'
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'ready'})
        self.env.invalidate_all()  # a later request: the compute is not stored
        self.assertTrue(minute.with_user(self.tutor_user).board_family_comment_frozen)
        with self.assertRaises(UserError):
            line.with_user(self.tutor_user).write({'family_comment': 'Late'})
        # The rest of the minute is still the tutor's to finish.
        line.with_user(self.tutor_user).write({'comments': 'Team comment'})
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        self.env.invalidate_all()
        line.with_user(self.tutor_user).family_comment = 'After going back'
        self.assertEqual(line.family_comment, 'After going back')

    def test_nothing_changed_after_the_draft(self):
        minute = self._to_board()
        for state in ('ready', 'published'):
            self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': state})
        self.assertTrue(minute.board_draft_snapshot)
        self.assertEqual(minute._ems_changes_since_draft(), [])

    def test_changes_after_the_draft_are_told_in_the_approved_minute_email(self):
        """Issue #958: what is changed once the draft is out is listed in the approved minute's email."""
        minute = self._to_board()
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'ready'})
        self.line2.with_user(self.head_of_studies).write({'score': 6, 'is_scored': True})
        self._student_line(minute).sudo().write({'works': True, 'family_comment': 'Added later'})
        minute.board_difficulty_ids[0].sudo().tests = 'Added later'
        changes = minute._ems_changes_since_draft()
        text = '\n'.join(changes)
        self.assertIn('Claim Student - TGCS: Test Claim Subject, RA2: - \u2192 6', text)
        # The grade, the final it changes, the two data of the student and the difficulties' block.
        self.assertEqual(len(changes), 5, text)
        self.assertNotIn('Added later', text)
        body = str(self.env['ir.qweb']._render('ems.minute_approved_email', {
            'minute': minute, 'changes': changes, 'pdf_url': False, 'date_label': '', 'approver_name': '',
            'approval_label': ''}))
        self.assertIn('RA2: - \u2192 6', body)
        # The sending itself, without the PDF engine nor real recipients.
        minute.sudo().write({
            'approver_employee_id': self.tutor.id, 'approval_date': self.today,
            'pdf_attachment_id': self.env['ir.attachment'].create({'name': 'minute.pdf', 'raw': b'%PDF'}).id})
        Minute = type(self.env['ems.minute'])
        with patch.object(Minute, '_ems_draft_recipients', return_value=(self.tutor, [])), \
                patch.object(Minute, '_ems_mail_people', return_value=1) as send:
            minute.sudo()._ems_send_approved()
        self.assertEqual(len(send.call_args.args[2]['changes']), 5)
        self.assertTrue(minute.evaluation_id.message_ids.filtered(lambda message: 'RA2' in (message.body or '')))

    def test_board_minute_is_not_approved_by_hand_before_publication(self):
        """Issue #958: it is approved by publishing the grades. Approving it before would send it
        early and freeze it while the grades can still be corrected."""
        minute = self._to_board()
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'ready'})
        self.assertEqual(minute.state, 'to_approve')
        self.env.invalidate_all()
        for user in (self.tutor_user, self.head_of_studies):
            self.assertFalse(minute.with_user(user).can_approve)
            with self.assertRaises(UserError):
                minute.with_user(user).action_approve()
        admin = create_role_user(self, 'academic_admin', 'board_approve_admin', name='Board Approve Admin')
        self.assertTrue(minute.with_user(admin).can_approve)
        # Published but not approved (the job could not): by hand again.
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'published'})
        self.env.invalidate_all()
        self.assertTrue(minute.with_user(self.tutor_user).can_approve)

    def test_board_minute_is_moved_by_its_evaluation_only(self):
        """Issue #958: what the evaluation does for it, only the administrator does by hand."""
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        minute = self.grade_subject.evaluation_id._ems_board_minutes()
        self.env.invalidate_all()
        for user in (self.tutor_user, self.head_of_studies):
            mine = minute.with_user(user)
            self.assertTrue(mine.board_flow_locked)
            for action in ('action_send_call', 'action_start_meeting', 'action_submit', 'action_send_draft', 'unlink'):
                with self.assertRaises(UserError):
                    getattr(mine, action)()
        admin = create_role_user(self, 'academic_admin', 'board_flow_admin', name='Board Flow Admin')
        self.assertFalse(minute.with_user(admin).board_flow_locked)
        # The board's own step still starts the meeting for the tutor.
        minute.with_user(self.tutor_user).action_board_start_session()
        self.assertEqual(minute.state, 'meeting')

    def test_moving_to_the_board_sends_the_call_with_the_given_date(self):
        when = fields.Datetime.now().replace(second=0, microsecond=0) + timedelta(days=3)
        wizard = self.env['ems.grade_evaluation_state_wizard'].with_user(self.head_of_studies).create(
            {'mode': 'group', 'group_ids': [(6, 0, self.group.ids)], 'target_state': 'board'})
        self.assertEqual(wizard.meeting_ids.group_id, self.group)
        with self.assertRaises(UserError):
            wizard.action_apply_state()
        wizard.meeting_ids.start_datetime = when
        self.tutor.work_email = 'board.tutor@example.com'
        Minute = type(self.env['ems.minute'])
        with patch.object(Minute, 'action_send_call') as send:
            wizard.with_context(queue_job__no_delay=True).action_apply_state()
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '1')])
        self.assertEqual(minute.start_datetime, when)
        send.assert_called_once()

    def test_minute_outlives_its_evaluation(self):
        """Issue #958: an evaluation may go in the very request that linked the minute to it."""
        write_grade_analysis(self.grade_subject)
        self.grade_subject.evaluation_id.sudo().write({'state': 'board'})
        start_board(self.grade_subject)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '1')])
        self.grade_subject.evaluation_id.sudo().write({'state': 'open'})
        self.grade_subject.sudo().write({'round': '3'})
        self.env.flush_all()
        self.assertTrue(minute.exists())
        self.assertFalse(minute.evaluation_id)

    def test_board_lines_follow_the_minute(self):
        minute = self._to_board()
        Lines = self.env['ems.minute.board.student']
        self.assertTrue(Lines.with_user(self.tutor_user).search([('minute_id', '=', minute.id)]))
        self.assertFalse(Lines.with_user(self.other_teacher_user).search([('minute_id', '=', minute.id)]))

    # --- Issue #898: the two comments written from the tutors' evaluation view ----------------------

    def _student_line(self, minute):
        return minute.board_student_ids.filtered(lambda line: line.student_id == self.student)

    def _apply(self, user, board_vals, loaded=None, outcome_vals=None):
        return self.env['ems.grade_subject'].with_user(user).apply_grade_changes(
            outcome_vals or {}, {}, {}, loaded, board_vals=board_vals)

    def test_tutor_view_writes_the_board_comments_with_the_grades(self):
        minute = self._to_board()
        line = self._student_line(minute)
        seen = line.with_user(self.tutor_user)
        self.assertEqual((seen.can_edit_line, seen.can_edit_family_comment), (True, True))
        result = self._apply(self.tutor_user, {str(line.id): {'comments': 'Team', 'family_comment': 'Family'}},
                             loaded={'board': {str(line.id): {'comments': '', 'family_comment': ''}}},
                             outcome_vals={str(self.line2.id): {'score': 6, 'is_scored': True, 'is_pdac': False}})
        self.assertIs(result, True)
        self.assertEqual((line.comments, line.family_comment), ('Team', 'Family'))
        self.assertEqual(self.line2.score, 6)
        # Emptying a box empties the comment.
        self._apply(self.tutor_user, {str(line.id): {'family_comment': ''}})
        self.assertFalse(line.family_comment)
        # Only what the tutor types: the outcome counts come from the grades.
        self._apply(self.tutor_user, {str(line.id): {'comments': 'Again', 'passed_count': 99}})
        self.assertEqual(line.comments, 'Again')
        self.assertNotEqual(line.passed_count, 99)

    def test_tutor_view_reports_a_comment_changed_in_the_minute_meanwhile(self):
        minute = self._to_board()
        line = self._student_line(minute)
        line.with_user(self.tutor_user).comments = 'Written in the minute'
        loaded = {'board': {str(line.id): {'comments': '', 'family_comment': ''}}}
        result = self._apply(self.tutor_user, {str(line.id): {'comments': 'From the view'}}, loaded=loaded,
                             outcome_vals={str(self.line2.id): {'score': 6, 'is_scored': True, 'is_pdac': False}})
        self.assertEqual([(conflict['theirs'], conflict['yours']) for conflict in result['conflicts']],
                         [('Written in the minute', 'From the view')])
        # Nothing written, the grade either.
        self.assertEqual(line.comments, 'Written in the minute')
        self.assertFalse(self.line2.is_scored)
        # Overwriting (no `loaded`) writes it; the same text typed in both places is no conflict.
        self._apply(self.tutor_user, {str(line.id): {'comments': 'From the view'}})
        self.assertEqual(line.comments, 'From the view')
        line.with_user(self.tutor_user).family_comment = 'Same'
        self.assertIs(self._apply(self.tutor_user, {str(line.id): {'family_comment': 'Same'}},
                                  loaded={'board': {str(line.id): {'family_comment': ''}}}), True)

    def test_tutor_view_writes_the_job_and_reports_their_conflicts(self):
        minute = self._to_board()
        line = self._student_line(minute)
        self.assertIs(self._apply(self.tutor_user, {str(line.id): {'works': True}},
                                  loaded={'board': {str(line.id): {'works': False}}}), True)
        self.assertTrue(line.works)
        # Unticked meanwhile in the minute: reported in words, nothing written.
        line.with_user(self.tutor_user).works = False
        result = self._apply(self.tutor_user, {str(line.id): {'works': True, 'comments': 'Mine'}},
                             loaded={'board': {str(line.id): {'works': True, 'comments': ''}}})
        no, yes = line._ems_value_text('works', False), line._ems_value_text('works', True)
        self.assertEqual([(conflict['theirs'], conflict['yours']) for conflict in result['conflicts']], [(no, yes)])
        self.assertFalse(line.comments)

    def test_grades_applied_update_the_outcome_counts_of_the_open_minute(self):
        """Issue #898: the summary the tutors' view shows follows the grades applied from any grid;
        nothing else of the line changes, and an approved minute keeps its figures."""
        minute = self._to_board()
        line = self._student_line(minute)
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 1))
        line.with_user(self.tutor_user).comments = 'Kept'
        self._apply(self.tutor_user, {}, outcome_vals={str(self.line2.id): {'score': 7, 'is_scored': True, 'is_pdac': False}})
        self.assertEqual((line.passed_count, line.evaluated_count, line.comments), (1, 2, 'Kept'))
        minute.sudo().state = 'approved'
        self._apply(self.tutor_user, {}, outcome_vals={str(self.line1.id): {'score': 8, 'is_scored': True, 'is_pdac': False}})
        self.assertEqual((line.passed_count, line.evaluated_count), (1, 2))

    def test_tutor_view_comments_follow_the_minute_rights(self):
        """Read only for whoever only attends the board; the comment for the family not while the
        evaluation is ready to publish (issue #921); nothing once the minute is approved."""
        minute = self._to_board()
        line = self._student_line(minute)
        minute.sudo().attendee_ids = [(4, self.other_teacher_user.employee_id.id)]
        attendee = line.with_user(self.other_teacher_user)
        self.assertEqual((attendee.can_edit_line, attendee.can_edit_family_comment), (False, False))
        with self.assertRaises(AccessError):
            self._apply(self.other_teacher_user, {str(line.id): {'comments': 'Not mine to write'}})

        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'ready'})
        self.env.invalidate_all()
        tutor = line.with_user(self.tutor_user)
        self.assertEqual((tutor.can_edit_line, tutor.can_edit_family_comment), (True, False))
        with self.assertRaises(UserError):
            self._apply(self.tutor_user, {str(line.id): {'family_comment': 'Late'}})
        self._apply(self.tutor_user, {str(line.id): {'comments': 'Still the tutor'}})
        self.assertEqual(line.comments, 'Still the tutor')

        minute.sudo().state = 'approved'
        self.env.invalidate_all()
        self.assertFalse(line.with_user(self.tutor_user).can_edit_line)


class TestMinuteBoardDecisions(TransactionCase):
    """Issue #881: the board's decision per student (3rd evaluation and second sitting), the second
    sitting's students, and where the decision goes (enrollment proposal, course transition,
    academic record)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        write_grade_analysis(cls.grade_subject)
        cls.board_type = cls.env.ref('__import__.minute_type_board')
        cls.course = cls.env.company.current_course_id
        cls.final_session = cls._session('4')

    @classmethod
    def _session(cls, grade_round):
        session = cls.env['ems.grade_subject'].create({
            'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': grade_round, 'teacher_id': cls.teacher.id})
        session.fill_students()
        write_grade_analysis(session)
        return session

    def _second_year(self):
        return self.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': self.level.id, 'study_id': self.study.id})

    def _minute(self, session):
        session.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        start_board(session)
        return self.env['ems.minute'].search([('type_id', '=', self.board_type.id), ('group_id', '=', self.group.id),
                                              ('grade_round', '=', session.round)])

    def _board_line(self, session):
        return self._minute(session).board_student_ids.filtered(lambda line: line.student_id == self.student)

    def _pass_everything(self):
        (self.line1 | self.line2).write({'score': 7, 'is_scored': True})

    def test_decisions_offered_per_round_and_course(self):
        self.assertFalse(self._board_line(self.grade_subject).allowed_decisions)
        self.assertEqual(self._board_line(self._session('2')).allowed_decisions, 'repeat_risk,graduate_expected')
        third = self._board_line(self._session('3'))
        final = self._board_line(self.final_session)
        # The group is the study's last course: its students graduate.
        self.assertEqual((third.allowed_decisions, final.allowed_decisions), ('graduate,repeat', 'graduate,repeat'))
        self._second_year()
        final.invalidate_recordset(['allowed_decisions'])
        self.assertEqual(final.allowed_decisions, 'promote,repeat')

    def test_tutor_view_sets_the_decision_and_keeps_it(self):
        """Issue #898: the decision and "Drops out" written from the tutors' view; grades applied
        afterwards update the outcome counts but never replace the tutor's decision."""
        session = self._session('3')
        line = self._board_line(session)
        Session = self.env['ems.grade_subject'].with_user(self.tutor_user)
        Session.apply_grade_changes({}, {}, {}, None, board_vals={str(line.id): {'decision': 'repeat', 'dropout': True}})
        self.assertEqual((line.decision, line.dropout), ('repeat', True))
        outcome = session.grade_outcome_line_ids.filtered(lambda grade: grade.student_id == self.student)[:1]
        Session.apply_grade_changes({str(outcome.id): {'score': 9, 'is_scored': True, 'is_pdac': False}}, {}, {})
        self.assertEqual((line.decision, line.evaluated_count), ('repeat', 1))
        # A decision changed meanwhile in the minute is reported with its label, not its code.
        result = Session.apply_grade_changes(
            {}, {}, {}, {'board': {str(line.id): {'decision': False}}}, board_vals={str(line.id): {'decision': 'promote'}})
        self.assertEqual([(conflict['theirs'], conflict['yours']) for conflict in result['conflicts']],
                         [(line._ems_value_text('decision', 'repeat'), line._ems_value_text('decision', 'promote'))])
        self.assertNotIn(result['conflicts'][0]['theirs'], ('repeat', '-'))
        # The round's options hold here too.
        with self.assertRaises(ValidationError):
            Session.apply_grade_changes({}, {}, {}, None, board_vals={str(line.id): {'decision': 'repeat_risk'}})

    def test_a_decision_of_another_round_is_refused(self):
        with self.assertRaises(ValidationError):
            self._board_line(self.grade_subject).decision = 'repeat'
        with self.assertRaises(ValidationError):
            self._board_line(self.final_session).decision = 'repeat_risk'

    def test_third_evaluation_decides_only_who_passed_everything(self):
        third = self._session('3')
        # RA1 failed: the student goes to the second sitting, nothing is proposed yet.
        self.assertFalse(self._board_line(third).decision)
        self.env['ems.grade_outcome_line'].sudo().search([('grade_subject_id', '=', third.id)]).write(
            {'score': 7, 'is_scored': True})
        third.evaluation_id.with_user(self.head_of_studies).write({'state': 'open'})
        line = self._board_line(third)
        line.minute_id.action_board_refresh_grades()
        self.assertEqual(line.decision, 'graduate')
        self._second_year()
        line.invalidate_recordset(['allowed_decisions'])
        line.minute_id.action_board_refresh_grades()
        self.assertEqual(line.decision, 'promote')

    def test_second_sitting_only_for_the_modules_pending(self):
        # RA1 failed: the student sits the module; the failed outcome starts ungraded.
        self.assertFalse(self.final_session.grade_outcome_line_ids.filtered('is_scored'))
        self._pass_everything()
        self.final_session.unlink()
        session = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '4', 'teacher_id': self.teacher.id})
        session.evaluation_id.write({
            'claim_date_from': fields.Datetime.now(), 'claim_date_to': fields.Datetime.now()})
        session.fill_students()
        self.assertFalse(session.grade_subject_line_ids)
        # Nobody left to sit it: the second sitting's board does not list the student.
        session.evaluation_id.with_user(self.head_of_studies).write({'state': 'board'})
        start_board(session)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '4')])
        self.assertFalse(minute.board_student_ids)

    def test_a_provisional_pass_still_sits_the_second_sitting(self):
        # Issue #917: only a definitive pass leaves a student out (and locks the grade).
        self._pass_everything()
        self.line2.grade_subject_id.provisional_outcome_ids = self.line2.outcome_id
        self.final_session.unlink()
        session = self._session('4')
        lines = session.grade_outcome_line_ids
        self.assertEqual(lines.student_id, self.student)
        self.assertEqual(sorted((line.score, line.is_provisional, line.is_locked) for line in lines),
                         [(7, False, True), (7, True, False)])

    def test_only_the_latest_grade_says_whether_it_is_provisional(self):
        self._pass_everything()
        self.line2.grade_subject_id.provisional_outcome_ids = self.line2.outcome_id
        third = self._session('3')
        third.provisional_outcome_ids = [Command.clear()]
        self.final_session.unlink()
        self.assertFalse(self._session('4').grade_subject_line_ids)

    def test_a_convalidated_module_is_not_sat_whatever_was_provisional(self):
        self._pass_everything()
        self.line2.grade_subject_id.provisional_outcome_ids = self.line2.outcome_id
        self.grade_subject.grade_subject_line_ids.is_convalidated = True
        self.final_session.unlink()
        self.assertFalse(self._session('4').grade_subject_line_ids)

    def test_the_wizard_leaves_no_second_sitting_nobody_sits(self):
        self._pass_everything()
        self.final_session.unlink()
        # The previous evaluations finalised, or the next one cannot be opened at all (issue #916).
        self._session('3')
        self.env['ems.grade_subject'].search([('group_id', '=', self.group.id)]).evaluation_id.state = 'final'
        wizard = self.env['ems.grade_evaluation_wizard'].with_user(self.head_of_studies).create({
            'mode': 'study', 'study_ids': [(6, 0, self.study.ids)]})
        wizard.line_ids.action = '4'
        # The only module was passed by its only student: no session, nothing created.
        with self.assertRaises(UserError):
            wizard.action_create_sessions()
        self.assertFalse(self.env['ems.grade_subject'].search([('group_id', '=', self.group.id), ('round', '=', '4')]))

    def test_a_module_not_sat_counts_nothing_but_still_fails(self):
        # The student did not sit the second sitting (no outcome graded in it): the board counts
        # only what was sat, and the module is still pending.
        line = self._board_line(self.final_session)
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 0))
        self.assertEqual(line.decision, 'repeat')

    def test_the_second_sitting_counts_only_the_outcomes_sat_in_it(self):
        # Issue #936: one outcome comes passed from the 3rd evaluation, the other is sat and failed.
        third = self._session('3')
        passed, failed = third.grade_outcome_line_ids.filtered(lambda grade: grade.student_id == self.student).sorted('outcome_id')
        passed.write({'score': 8, 'is_scored': True})
        failed.write({'score': 3, 'is_scored': True})
        self.final_session.fill_students()
        line = self._board_line(self.final_session)
        line.minute_id.action_board_refresh_grades()
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 0))
        self.final_session.grade_outcome_line_ids.filtered(
            lambda grade: grade.outcome_id == failed.outcome_id).write({'score': 4, 'is_scored': True})
        line.minute_id.action_board_refresh_grades()
        self.assertEqual((line.passed_count, line.evaluated_count), (0, 1))

    def test_last_course_decision_proposed_from_the_grades(self):
        line = self._board_line(self.final_session)
        self.assertEqual(line.decision, 'repeat')
        # Everything passed and the grades read again: graduates.
        self.final_session.grade_outcome_line_ids.sudo().write({'score': 7, 'is_scored': True})
        line.minute_id.action_board_refresh_grades()
        self.assertEqual(line.decision, 'graduate')

    def test_the_outcomes_alone_pass_a_module(self):
        # Every outcome at 5 or more passes the module, as in the academic record, even without a
        # final grade (the external part, the work placement, never fails a module).
        self.final_session.planning_id.write({'internal_ponderation': 90.0, 'external_ponderation': 10.0})
        self.final_session.grade_outcome_line_ids.sudo().write({'score': 6, 'is_scored': True})
        self.assertEqual(self._board_line(self.final_session).decision, 'graduate')

    def test_no_proposal_nor_count_with_a_requested_convalidation(self):
        """Issue #1091: its hidden grades count for nothing and the board decides by itself."""
        line = self._board_line(self.final_session)
        self.final_session.grade_outcome_line_ids.sudo().write({'score': 7, 'is_scored': True})
        self.final_session.grade_subject_line_ids.with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        line.minute_id.action_board_refresh_grades()
        self.assertEqual((line.decision, line.passed_count, line.evaluated_count), (False, 0, 0))

    def test_no_proposal_without_grades(self):
        self.final_session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student).sudo().unlink()
        self.line1.sudo().unlink()
        self.line2.sudo().unlink()
        self.assertFalse(self._board_line(self.final_session).decision)

    def test_promotion_proposed_from_the_hours_passed(self):
        self._second_year()
        self.subject.sudo().internal_hours = 60
        line = self._board_line(self.final_session)
        # 0 of 60 hours passed, below the default 60%: repeats.
        self.assertEqual(line.decision, 'repeat')
        self.env['ems.board_settings_wizard'].with_user(self.head_of_studies).create({'promotion_rate': 0}).action_save()
        self.assertEqual(self.env.company.ems_board_promotion_rate, 0)
        line.minute_id.action_board_refresh_grades()
        self.assertEqual(line.decision, 'promote')

    def test_only_the_head_of_studies_changes_the_board_settings(self):
        wizard = self.env['ems.board_settings_wizard'].with_user(self.tutor_user)
        with self.assertRaises(AccessError):
            wizard.create({'promotion_rate': 50}).action_save()
        with self.assertRaises(ValidationError):
            self.env['ems.board_settings_wizard'].with_user(self.head_of_studies).create({'promotion_rate': 120})

    def test_dropout_is_a_mark_apart(self):
        line = self._board_line(self.final_session)
        line.dropout = True
        # Not a decision: the decision, and so the enrollment proposal, stay; reading the grades
        # again keeps the mark.
        line.minute_id.action_board_refresh_grades()
        self.assertEqual((line.decision, line.dropout), ('repeat', True))

    def test_academic_record_keeps_the_decision(self):
        self._board_line(self.final_session).decision = 'repeat'
        record = self.env['ems.student.year_record'].sudo()._generate_one(self.student, self.course)
        self.assertEqual(record.board_decision, 'repeat')

    def test_the_second_sitting_decision_prevails_over_the_third_evaluation(self):
        self._board_line(self._session('3')).decision = 'graduate'
        self._board_line(self.final_session).decision = 'repeat'
        decisions = self.env['ems.minute.board.student']._ems_final_decisions(self.student, self.course)
        self.assertEqual(decisions[self.student.id].decision, 'repeat')

    def _templates(self):
        self.env.company.enrollment_course_id = self.env['ems.course'].create({'start': 2098, 'end': 2099})
        tutorship, other = self.env['ems.subject'].create([
            {'code': 'TGCTUT', 'acronym': 'TGCT', 'name': 'Claim Tutorship', 'is_tutorship': True,
             'study_ids': [(4, self.study.id)]},
            {'code': 'TGCOTH', 'acronym': 'TGCO', 'name': 'Claim Other Subject', 'study_ids': [(4, self.study.id)]},
        ])
        template = self.env['sale.order.template'].create({
            'name': 'Claim Template C1', 'ems_study_id': self.study.id, 'study_year': 1,
            'sale_order_template_line_ids': [(0, 0, {'product_id': subject.product_id.id})
                                             for subject in (tutorship, self.subject, other)]})
        self.env['sale.order.template'].create({'name': 'Claim Template C2', 'ems_study_id': self.study.id, 'study_year': 2})
        self._second_year()
        return template, tutorship, other

    def test_enrollment_proposal_follows_the_decision(self):
        template, tutorship, other = self._templates()
        self.assertEqual(self._board_line(self.final_session).decision, 'repeat')
        wizard = self.env['ems.enrollment_proposal_wizard'].with_context(active_ids=self.student.ids).create({})
        self.assertEqual(wizard.template_id, template)
        self.assertTrue(wizard.board_decision_info)
        wizard.action_create_enrollments()
        order = self.env['sale.order'].search([('partner_id', '=', self.student.id)])
        # Repeats: only the module pending, plus the tutorship.
        self.assertEqual(order.order_line.product_id & (tutorship | self.subject | other).product_id,
                         (tutorship | self.subject).product_id)

    def test_enrollment_proposal_generated_from_the_minute(self):
        __, tutorship, __ = self._templates()
        line = self._board_line(self.final_session).with_user(self.tutor_user)
        action = line.action_board_enrollment_proposal()
        order = self.env['sale.order'].search([('partner_id', '=', self.student.id)])
        self.assertEqual(len(order), 1)
        self.assertEqual(action['url'], f'/odoo/action-ems.action_ems_enrollments/{order.id}')
        self.assertEqual(order.order_line.product_id & (tutorship | self.subject).product_id,
                         (tutorship | self.subject).product_id)
        # Pressed again, it opens the same enrollment.
        line.invalidate_recordset(['enrollment_order_id'])
        self.assertEqual(line.action_board_enrollment_proposal()['url'], action['url'])
        self.assertEqual(len(self.env['sale.order'].search([('partner_id', '=', self.student.id)])), 1)

    def test_proposal_buttons_only_for_who_can_use_them(self):
        """A teacher who only attends the board reads the line, but cannot enroll its student: no
        button for them. The tutor's chain, the secretariat and the administrator get it, and the
        Head of Studies outside that chain only opens an enrollment that already exists."""
        self._templates()
        line = self._board_line(self.final_session)
        secretary = create_role_user(self, 'secretary', 'board_prop_secretary', name='Board Secretary')
        create_role_employee(self, secretary, employee_type='asp')
        line.minute_id.sudo().attendee_ids = [(4, user.employee_id.id) for user in (
            self.other_teacher_user, self.other_head_of_studies, secretary)]
        users = {self.tutor_user: True, self.head_of_studies: True, secretary: True,
                 self.other_teacher_user: False, self.other_head_of_studies: False}
        for user, expected in users.items():
            self.assertEqual(line.with_user(user).can_propose_enrollment, expected, user.name)
        with self.assertRaises(AccessError):
            line.with_user(self.other_teacher_user).action_board_enrollment_proposal()
        line.with_user(self.tutor_user).action_board_enrollment_proposal()
        line.invalidate_recordset()
        for user, expected in ((self.tutor_user, True), (secretary, True), (self.other_head_of_studies, True),
                               (self.other_teacher_user, False)):
            line.invalidate_recordset()
            self.assertEqual(line.with_user(user).can_open_enrollment, expected, user.name)

    def test_transition_warns_when_the_enrollment_contradicts_the_decision(self):
        group2 = self._second_year()
        line = self._board_line(self.final_session)
        line.decision = 'repeat'
        wizard = self.env['ems.course_transition_wizard'].new({
            'source_course_id': self.course.id, 'study_ids': [(6, 0, self.study.ids)]})
        order = self.env['sale.order'].new({'partner_id': self.student.id, 'ems_study_id': self.study.id,
                                            'ems_group_id': group2.id})
        self.assertEqual(len(wizard._board_mismatches({self.student.id: order})), 1)
        order.ems_group_id = self.group
        self.assertEqual(wizard._board_mismatches({self.student.id: order}), [])
