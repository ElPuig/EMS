from odoo.exceptions import AccessError, UserError
from odoo.tests import Form
from odoo.tests.common import TransactionCase

from .common import as_modify_evaluation, create_role_user, next_student_id
from .test_grade_claim import build_claim_fixture


class TestGradeChangeRequest(TransactionCase):
    """Issue #1051: a teacher or a tutor asks the Head of Studies to change a grade they can no
    longer change themselves."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.Request = cls.env['ems.grade_change_request']
        cls.grade_subject.evaluation_id.state = 'published'
        cls.evaluation = cls.grade_subject.evaluation_id

    def _file(self, user=None, changes=None, reason='The second project was left out'):
        return self.Request.with_user(user or self.teacher_user)._ems_file(
            self.grade_subject, self.student, changes or {self.line1.id: 6}, reason)

    def _notices(self, record):
        return self.env['ems.info_notice'].search([('res_model', '=', record._name), ('res_id', '=', record.id)]).user_id

    def _mails(self):
        return self.env['mail.mail'].search([('email_to', '=', 'claim.student@example.com')])

    # --- filing ------------------------------------------------------------------------------------

    def test_the_teacher_files_and_the_head_of_studies_gets_a_quiet_task(self):
        request = self._file(changes={self.line1.id: 6, self.line2.id: 7})
        self.assertEqual((request.state, request.requested_by_id), ('pending', self.teacher_user))
        self.assertEqual(
            sorted(request.line_ids.mapped(lambda line: (line.outcome_id.acronym, line.old_grade, line.new_score))),
            [('RA1', '4', 6), ('RA2', False, 7)])
        # And whoever else holds the role above them (this centre's Director).
        self.assertIn(self.head_of_studies, request.activity_ids.user_id)
        self.assertFalse(request.activity_ids.user_id & (self.teacher_user | self.tutor_user | self.department_chief | self.other_head_of_studies))
        self.assertEqual(set(request.activity_ids.mapped('date_deadline')), {self.today})
        self.assertEqual(request.activity_ids[:1].date_deadline, self.today)
        self.assertEqual(self.line1.score, 4)
        self.assertFalse(self._notices(request))

    def test_the_tutor_files_for_any_subject_and_the_teacher_is_told(self):
        request = self._file(user=self.tutor_user)
        self.assertEqual(self._notices(request), self.teacher_user)

    def test_only_while_ready_or_published(self):
        for state in ('open', 'board', 'final'):
            self.grade_subject.evaluation_id.state = state
            with self.assertRaises(UserError, msg=state):
                self._file()
        self.grade_subject.evaluation_id.state = 'ready'
        self.assertEqual(self._file().state, 'pending')

    def test_who_cannot_file(self):
        with self.assertRaises(UserError):
            self._file(user=self.other_teacher_user)
        admin = create_role_user(self, 'academic_admin', 'test_change_admin')
        with self.assertRaises(UserError):
            self._file(user=admin)

    def test_the_head_of_studies_files_only_what_they_cannot_change(self):
        self.assertEqual(self._file(user=self.head_of_studies).state, 'pending')
        self.grade_subject.evaluation_id.state = 'ready'
        with self.assertRaises(UserError):
            self._file(user=self.head_of_studies, changes={self.line2.id: 6})

    def test_what_a_request_needs(self):
        for changes, reason in (({}, 'Why'), ({self.line1.id: 4}, 'Why'), ({self.line1.id: 11}, 'Why'), ({self.line1.id: 6}, '  ')):
            with self.assertRaises(UserError):
                self.Request.with_user(self.teacher_user)._ems_file(self.grade_subject, self.student, changes, reason)

    def test_one_pending_request_per_grade(self):
        self._file()
        with self.assertRaises(UserError):
            self._file(user=self.tutor_user)
        self.assertEqual(self._file(changes={self.line2.id: 5}).state, 'pending')

    def test_a_claimed_grade_is_settled_in_its_claim(self):
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'Missing project')
        with self.assertRaises(UserError):
            self._file()
        self.assertEqual(self._file(changes={self.line2.id: 5}).state, 'pending')
        claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        self.assertEqual(self._file().state, 'pending')

    def test_a_convalidated_subject_and_another_student_are_refused(self):
        other = self.env['res.partner'].create({
            'name': 'Other Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group.id})
        with self.assertRaises(UserError):
            self.Request.with_user(self.teacher_user)._ems_file(self.grade_subject, other, {self.line1.id: 6}, 'Why')
        self.env.cr.execute("UPDATE ems_grade_subject_line SET is_convalidated = true WHERE grade_subject_id = %s", [self.grade_subject.id])
        self.env.invalidate_all()
        with self.assertRaises(UserError):
            self._file()

    def test_no_change_is_asked_while_the_convalidation_is_requested(self):
        """Issue #1091."""
        self.grade_subject.grade_subject_line_ids.with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        with self.assertRaises(UserError):
            self._file()

    def test_an_outcome_passed_in_an_earlier_evaluation_is_locked(self):
        self.grade_subject.evaluation_id.state = 'open'
        self.line1.write({'score': 7})
        self.grade_subject.evaluation_id.state = 'final'
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.fill_students()
        second.evaluation_id.state = 'published'
        lines = {line.outcome_id: line for line in second.grade_outcome_line_ids}
        requestable = self.Request._ems_requestable_lines(second, self.student)
        self.assertEqual(requestable, lines[self.outcome2])

    # --- answering ---------------------------------------------------------------------------------

    def test_accepting_writes_the_grades_and_tells_everybody(self):
        request = self._file(user=self.tutor_user, changes={self.line1.id: 6, self.line2.id: 7})
        self.env['ems.info_notice'].search([]).unlink()
        messages, mails = self.evaluation.message_ids, self._mails()
        request.with_user(self.head_of_studies).action_accept()
        self.assertEqual((request.state, request.answered_by_id, request.answer_date), ('accepted', self.head_of_studies, self.today))
        self.assertEqual((self.line1.score, self.line2.score, self.line2.is_scored), (6, 7, True))
        self.assertFalse(request.activity_ids)
        self.assertEqual(self._notices(request), self.teacher_user | self.tutor_user)
        self.assertEqual(self.grade_subject.state, 'published')
        note = self.evaluation.message_ids - messages
        self.assertIn('Claim Student', note.body)
        self.assertIn('RA1', note.body)
        mail = self._mails() - mails
        self.assertEqual(len(mail), 1)

    def test_no_email_before_the_grades_are_published(self):
        self.grade_subject.evaluation_id.state = 'ready'
        request, mails = self._file(), self._mails()
        request.with_user(self.head_of_studies).action_accept()
        self.assertEqual(self.line1.score, 6)
        self.assertEqual(self._mails(), mails)

    def test_denying_needs_a_reason_and_changes_nothing(self):
        request, mails = self._file(), self._mails()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).ems_deny(' ')
        request.with_user(self.head_of_studies).ems_deny('The project was late')
        self.assertEqual((request.state, request.answer_note, self.line1.score), ('denied', 'The project was late', 4))
        self.assertEqual(self._mails(), mails)
        self.assertEqual(self._notices(request), self.teacher_user | self.tutor_user)
        # Denied, it can be asked again.
        self.assertEqual(self._file().state, 'pending')

    def test_only_the_head_of_studies_above_the_tutor_answers(self):
        outsider = self.other_head_of_studies
        request = self._file()
        for user in (self.teacher_user, self.tutor_user, outsider):
            with self.assertRaises(AccessError):
                request.with_user(user).action_accept()
        self.assertTrue(request.with_user(self.head_of_studies).can_answer)
        admin = create_role_user(self, 'academic_admin', 'test_change_admin')
        request.with_user(admin).action_accept()
        self.assertEqual(request.state, 'accepted')

    def test_answered_once_and_never_after_finalising(self):
        request = self._file()
        self.grade_subject.evaluation_id.sudo().state = 'final'
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_accept()
        self.grade_subject.evaluation_id.sudo().state = 'published'
        request.with_user(self.head_of_studies).action_accept()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).ems_deny('Late')

    def test_a_grade_changed_or_claimed_meanwhile(self):
        request = self._file()
        self.assertFalse(request.has_changed)
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'Missing project')
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_accept()
        claim.with_user(self.teacher_user).ems_accept(5)
        self.assertTrue(request.has_changed)
        request.with_user(self.head_of_studies).action_accept()
        self.assertEqual(self.line1.score, 6)

    def test_only_the_requester_withdraws(self):
        request = self._file()
        with self.assertRaises(AccessError):
            request.with_user(self.tutor_user).action_withdraw()
        request.with_user(self.teacher_user).action_withdraw()
        self.assertEqual(request.state, 'withdrawn')
        self.assertFalse(request.activity_ids)
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_accept()

    def test_a_pending_request_holds_up_finalising(self):
        write_state = as_modify_evaluation(self.grade_subject.evaluation_id, self.head_of_studies)
        for text in ('analysis_results', 'analysis_improvements', 'analysis_planning', 'analysis_harmonization'):
            self.grade_subject[text] = 'Done'
        request = self._file()
        with self.assertRaisesRegex(UserError, 'grade change request'):
            write_state._ems_check_state_change('final')
        request.with_user(self.head_of_studies).ems_deny('No')
        write_state._ems_check_state_change('final')

    # --- the server refuses what the screens do not offer ------------------------------------------

    def test_nobody_writes_it_directly(self):
        request = self._file()
        for user in (self.teacher_user, self.head_of_studies):
            with self.assertRaises(AccessError):
                request.with_user(user).write({'state': 'accepted'})
            with self.assertRaises(AccessError):
                request.line_ids.with_user(user).write({'new_score': 10})
            with self.assertRaises(AccessError):
                self.Request.with_user(user).create({
                    'grade_subject_id': self.grade_subject.id, 'student_id': self.student.id, 'reason': 'x'})
        with self.assertRaises(UserError):
            self.line1.with_user(self.head_of_studies).with_context(ems_grade_claim_apply=True).write({'score': 9})

    def test_the_box_tells_nothing_about_a_grade_the_user_cannot_ask_for(self):
        def box(user):
            return self.env['ems.grade_change_request.wizard'].with_user(user).create({
                'evaluation_id': self.evaluation.id, 'student_id': self.student.id, 'subject_id': self.subject.id, 'reason': 'Why',
                'line_ids': [(0, 0, {'outcome_line_id': self.line1.id, 'new_grade': '6'})]})
        own, foreign = box(self.teacher_user), box(self.other_teacher_user)
        self.assertEqual(own.line_ids.current_grade, '4')
        self.assertEqual((foreign.line_ids.current_grade, foreign.line_ids.outcome_name), (False, False))
        with self.assertRaises(UserError):
            foreign.action_send()
        for record in (own, own.line_ids):
            with self.assertRaises(AccessError):
                record.with_user(self.other_teacher_user).read(['display_name'])

    def test_who_reads_it(self):
        request = self._file()
        for user, count in ((self.teacher_user, 1), (self.tutor_user, 1), (self.head_of_studies, 1), (self.other_teacher_user, 0)):
            self.assertEqual(self.Request.with_user(user).search_count([('id', '=', request.id)]), count, user.name)
            self.assertEqual(self.env['ems.grade_change_request.line'].with_user(user).search_count(
                [('request_id', '=', request.id)]), count, user.name)

    # --- the screen and its box --------------------------------------------------------------------

    def _offered(self, user):
        view = self.env['ems.grade_evaluation'].with_user(user).get_evaluation_view(self.group.id, '1')
        return view and view['can_request_change']

    def test_when_the_evaluation_screen_offers_it(self):
        self.assertTrue(self._offered(self.teacher_user))
        self.assertTrue(self._offered(self.tutor_user))
        self.assertTrue(self._offered(self.head_of_studies))
        self.grade_subject.evaluation_id.state = 'ready'
        self.assertTrue(self._offered(self.teacher_user))
        self.assertFalse(self._offered(self.head_of_studies))
        self.grade_subject.evaluation_id.state = 'final'
        self.assertFalse(self._offered(self.teacher_user))

    def test_the_box_leaves_out_a_student_the_user_cannot_ask_about(self):
        stranger = self.env['res.partner'].create({
            'name': 'Stranger', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group.id})
        defaults = self.env['ems.grade_change_request.wizard'].with_user(self.teacher_user).with_context(
            default_evaluation_id=self.evaluation.id, default_student_id=stranger.id).default_get(['evaluation_id', 'student_id'])
        self.assertEqual(defaults['student_id'], self.student.id)

    def test_the_box_offers_the_students_and_subjects_of_each_one(self):
        for user in (self.teacher_user, self.tutor_user):
            form = Form(self.env['ems.grade_change_request.wizard'].with_user(user).with_context(default_evaluation_id=self.evaluation.id))
            self.assertEqual((form.student_id, form.subject_id), (self.student, self.subject))
            self.assertEqual(form.available_student_ids[:], self.student)
            self.assertEqual([(line['current_grade'], line['new_grade']) for line in form.line_ids._records],
                             [('4', 'keep'), ('Not graded', 'keep')])
        with form.line_ids.edit(0) as line:
            self.assertEqual(line.current_grade, '4')
            line.new_grade = '6'
        form.reason = 'The second project was left out'
        form.save().action_send()
        request = self.Request.search([('student_id', '=', self.student.id)])
        self.assertEqual((request.requested_by_id, request.line_ids.outcome_line_id, request.line_ids.new_score),
                         (self.tutor_user, self.line1, 6))
