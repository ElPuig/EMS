from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import (create_head_of_studies_branch, create_level_study, create_role_employee, create_role_user,
                     mock_outgoing_email, next_student_id, write_grade_analysis)


def build_claim_fixture(cls):
    """A teacher, a tutor hung below a Department Chief and a Head of Studies (plus another
    teacher and another Head of Studies out of that chain), one subject with two outcomes and an
    adult student whose RA1 is graded 4 in an open session whose claims period is running."""
    mock_outgoing_email(cls)
    cls.today = cls.env['ems.datetime_utils'].get_local_today()
    cls.teacher_user = create_role_user(cls, 'teacher', 'test_claim_teacher', name='Claim Teacher')
    cls.teacher = create_role_employee(cls, cls.teacher_user)
    cls.other_teacher_user = create_role_user(cls, 'teacher', 'test_claim_other_teacher', name='Claim Other Teacher')
    create_role_employee(cls, cls.other_teacher_user)
    cls.tutor_user = create_role_user(cls, 'tutor', 'test_claim_tutor', name='Claim Tutor')
    cls.tutor = create_role_employee(cls, cls.tutor_user)
    create_head_of_studies_branch(cls, 'TGC', cls.tutor)

    cls.level, cls.study = create_level_study(cls, 'TGC', level={'name': 'Test Claim Level'}, study={
        'code': 'TGCSTD', 'acronym': 'TGC', 'name': 'Test Claim Study'})
    cls.subject = cls.env['ems.subject'].create({
        'code': 'TGCSUB', 'acronym': 'TGCS', 'name': 'Test Claim Subject', 'study_ids': [(4, cls.study.id)]})
    cls.outcome1, cls.outcome2 = cls.env['ems.outcome'].create([
        {'code': 'TGCSUB_01RA', 'acronym': 'RA1', 'name': 'Outcome 1', 'subject_id': cls.subject.id},
        {'code': 'TGCSUB_02RA', 'acronym': 'RA2', 'name': 'Outcome 2', 'subject_id': cls.subject.id},
    ])
    cls.env['ems.planning'].create({
        'study_id': cls.study.id, 'subject_id': cls.subject.id,
        'internal_ponderation': 100.0, 'external_ponderation': 0.0,
        'planning_outcome_ids': [(0, 0, {'outcome_id': cls.outcome1.id, 'ponderation': 50.0}),
                                 (0, 0, {'outcome_id': cls.outcome2.id, 'ponderation': 50.0})],
    })
    cls.group = cls.env['ems.group'].create({
        'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id, 'tutor_id': cls.tutor.id})
    cls.student = cls.env['res.partner'].create({
        'name': 'Claim Student', 'contact_type': 'student', 'student_id': next_student_id(),
        'birth_date': '2000-01-01', 'main_group_id': cls.group.id, 'email': 'claim.student@example.com'})
    cls.env['ems.enrollment'].create({'student_id': cls.student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
    cls.grade_subject = cls.env['ems.grade_subject'].create({
        'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': '1', 'teacher_id': cls.teacher.id})
    cls.grade_subject.evaluation_id.write({
        'claim_date_from': fields.Datetime.now() - timedelta(days=1), 'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
    cls.grade_subject.fill_students()
    cls.line1 = cls.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == cls.outcome1)
    cls.line2 = cls.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == cls.outcome2)
    cls.line1.write({'score': 4, 'is_scored': True})


def create_sick_leave(cls, employee):
    """A validated sick leave of `employee` that covers today (issue #1041). Approved straight in the
    table: the leave's own checks (working days, public holidays) depend on whatever day the suite runs
    on, and what is tested is the claim's reading of it."""
    today = cls.env['ems.datetime_utils'].get_local_today()
    leave = cls.env['hr.leave'].sudo().with_context(mail_activity_quick_update=True).create({
        'employee_id': employee.id, 'holiday_status_id': cls.env.ref('ems.leave_type_sick_leave').id,
        'request_date_from': today - timedelta(days=3), 'request_date_to': today + timedelta(days=3),
        'ems_submitted': True, 'ems_responsible_declaration': True})
    cls.env.cr.execute("UPDATE hr_leave SET state = 'validate', request_date_from = %s, request_date_to = %s WHERE id = %s",
                       [today - timedelta(days=3), today + timedelta(days=3), leave.id])
    cls.env.invalidate_all()


class TestGradeClaim(TransactionCase):
    """Issue #879: grade claims from the portal, answered by the teacher, then the tutor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.Claim = cls.env['ems.grade_claim']

    def _publish(self):
        self.grade_subject.evaluation_id.state = 'published'

    def _file(self, item=None, reason='RA1 left out my second project'):
        return self.Claim.ems_file_from_portal(self.student, self.student, item or f'outcome-{self.line1.id}', reason)

    def test_claimable_only_published_inside_the_period(self):
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])
        self._publish()
        items = self.Claim._ems_claimable_items(self.student, self.student)
        # RA1 graded; RA2 not graded, and no final grade until every outcome is evaluated.
        self.assertEqual([(kind, line) for __, kind, line, __ in items], [('outcome', self.line1)])
        self.grade_subject.evaluation_id.claim_date_to = fields.Datetime.now() - timedelta(days=1)
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])

    def test_the_claims_period_ends_at_its_time(self):
        """Issue #1031: the period is a moment, not a day: the hour it ends (or starts) counts."""
        self._publish()
        now = fields.Datetime.now()
        claimable = lambda: bool(self.Claim._ems_claimable_items(self.student, self.student))
        self.grade_subject.evaluation_id.claim_date_to = now + timedelta(minutes=5)
        self.assertTrue(claimable())
        self.grade_subject.evaluation_id.claim_date_to = now - timedelta(minutes=5)
        self.assertFalse(claimable())
        self.grade_subject.evaluation_id.write({'claim_date_from': now + timedelta(minutes=5), 'claim_date_to': now + timedelta(days=1)})
        self.assertFalse(claimable())

    def test_final_grade_claimable_once_every_outcome_is_evaluated(self):
        self.line2.write({'score': 6, 'is_scored': True})
        self._publish()
        kinds = [kind for __, kind, __, __ in self.Claim._ems_claimable_items(self.student, self.student)]
        self.assertEqual(kinds, ['outcome', 'outcome', 'final'])

    def test_a_minor_files_his_own_claim(self):
        # Unlike convalidations, a minor student files his own grade claims (developer, 2026-12-18).
        self.student.birth_date = self.today - timedelta(days=365 * 15)
        self._publish()
        self.assertTrue(self.Claim._ems_claimable_items(self.student, self.student))
        self.assertEqual(self._file().state, 'teacher')

    def test_a_stranger_cannot_claim_for_a_minor(self):
        self.student.birth_date = self.today - timedelta(days=365 * 15)
        self._publish()
        other = self.env['res.partner'].create({'name': 'Other'})
        self.assertEqual(self.Claim._ems_claimable_items(self.student, other), [])

    def test_filing_gives_the_teacher_a_quiet_task_and_once_per_grade(self):
        self._publish()
        claim = self._file()
        self.assertEqual(claim.state, 'teacher')
        self.assertEqual(claim.claimed_score, 4)
        self.assertEqual(claim.activity_ids.user_id, self.teacher_user)
        # Due the day it is filed (not at the end of the claims period), so Odoo's activity
        # counter shows it at once.
        self.assertEqual(claim.activity_ids.date_deadline, self.today)
        with self.assertRaises(UserError):
            self._file()

    def test_teacher_accepts_and_the_grade_changes(self):
        self._publish()
        claim = self._file()
        mails_before = self.env['mail.mail'].search_count([('email_to', '=', 'claim.student@example.com')])
        claim.with_user(self.teacher_user).ems_accept(6)
        self.assertEqual((claim.state, claim.new_score, self.line1.score), ('accepted', 6, 6))
        self.assertFalse(claim.activity_ids)
        self.assertEqual(self.env['mail.mail'].search_count([('email_to', '=', 'claim.student@example.com')]),
                         mails_before + 1)

    def test_a_claim_under_way_is_answered_with_the_convalidation_requested(self):
        """Issue #1091: the claim filed before keeps its circuit and writes the hidden grade."""
        self._publish()
        claim = self._file()
        self.grade_subject.grade_subject_line_ids.with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        claim.with_user(self.teacher_user).ems_accept(6)
        self.assertEqual((claim.state, self.line1.score), ('accepted', 6))

    def test_pdac_is_claimed_where_it_is_set_not_where_it_is_carried(self):
        # Issue #934: the teacher corrects it by accepting the claim; once carried over it is the
        # same grade as before, so it is not claimed again.
        self.line1.write({'is_pdac': True})
        self._publish()
        self._file().with_user(self.teacher_user).ems_accept(6)
        self.assertEqual((self.line1.score, self.line1.is_pdac), (6, False))
        self.line1.write({'is_pdac': True})
        self.grade_subject.evaluation_id.state = 'final'
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.evaluation_id.write({
            'claim_date_from': fields.Datetime.now() - timedelta(days=1), 'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
        second.fill_students()
        second.evaluation_id.state = 'published'
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])

    def test_deny_then_tutor_second_instance(self):
        self._publish()
        claim = self._file()
        reason = self.env.ref('ems.grade_claim_denial_matches')
        claim.with_user(self.teacher_user).ems_deny(reason, '')
        self.assertEqual(claim.state, 'teacher_denied')
        claim.ems_escalate_from_portal(self.student, 'The shared sheet says 6')
        self.assertEqual(claim.state, 'tutor')
        self.assertEqual(claim.activity_ids.user_id, self.tutor_user)
        self.assertEqual(claim.activity_ids.date_deadline, self.today)
        with self.assertRaises(AccessError):
            claim.with_user(self.teacher_user).ems_deny(reason, '')
        claim.with_user(self.tutor_user).ems_deny(reason, '')
        self.assertEqual(claim.state, 'tutor_denied')
        self.assertEqual(self.line1.score, 4)

    def test_only_the_current_evaluation_can_be_claimed(self):
        """Once a later evaluation is published, the earlier one is history (Juan, 2026-11-30): its
        denied claims can no longer go to the tutor, and what it already graded cannot be claimed
        again; only what the new evaluation grades for the first time."""
        self._publish()
        claim = self._file()
        claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.evaluation_id.write({
            'claim_date_from': fields.Datetime.now() - timedelta(hours=1), 'claim_date_to': fields.Datetime.now() + timedelta(hours=1)})
        second.fill_students()
        # RA1 comes over with its 4 (graded in the 1st evaluation); RA2 is graded now.
        second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome2).write(
            {'score': 6, 'is_scored': True})
        second.evaluation_id.state = 'published'
        self.assertEqual(self.student._ems_portal_current_round(), '2')
        items = self.Claim._ems_claimable_items(self.student, self.student)
        # And the module's final grade, which the 1st evaluation did not have yet.
        self.assertEqual([(session.round, kind, line.outcome_id.id if kind == 'outcome' else False)
                          for session, kind, line, __ in items],
                         [('2', 'outcome', self.outcome2.id), ('2', 'final', False)])
        second_line1 = second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome1)
        with self.assertRaises(UserError):
            self._file(f'outcome-{second_line1.id}')
        with self.assertRaises(UserError):
            claim.ems_escalate_from_portal(self.student, 'The shared sheet says 6')
        # The portal marks the carried-over grade (↺); graded again with another score, it is a new
        # grade of this evaluation, claimable (Juan, 2026-11-30).
        second_round = next(entry for entry in self.student._ems_portal_grade_rounds() if entry['round'] == '2')
        self.assertEqual([outcome['previous'] for outcome in second_round['subjects'][0]['outcomes']], [True, False])
        second_line1.with_context(ems_grade_claim_apply=True).write({'score': 5})
        self.assertIn(second_line1, [line for __, __, line, __ in self.Claim._ems_claimable_items(self.student, self.student)])

    def test_grades_pdf_one_page_per_evaluation_with_its_claims(self):
        """Juan, 2026-11-30: every evaluation on its own page, with the claims of that evaluation."""
        self._publish()
        self._file(reason='RA1 left out my second project')
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.fill_students()
        second.evaluation_id.state = 'published'
        html = self.env['ir.actions.report']._render_qweb_html('ems.report_student_grades', self.student.ids)[0].decode()
        pages = html.split('o_ems_grades_pdf_round')[1:]
        self.assertEqual(len(pages), 2)
        self.assertIn('page-break-before: always', pages[1])
        # Newest first: the claim, filed in the 1st evaluation, is on the second page only.
        self.assertNotIn('o_ems_grade_claims_table', pages[0])
        self.assertIn('o_ems_grade_claims_table', pages[1])

    def test_escalation_deadline_two_school_days_after_a_late_denial(self):
        self._publish()
        claim = self._file()
        self.assertEqual(claim.escalation_deadline, self.grade_subject.claim_date_to)
        claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        self.grade_subject.evaluation_id.claim_date_to = fields.Datetime.now()
        claim.invalidate_recordset(['escalation_deadline'])
        # The last second of the second school day after the denial, in the centre's timezone.
        expected = self.env['ems.datetime_utils'].end_of_local_day(
            self.env['resource.calendar.leaves']._ems_nth_school_day(self.today, 2))
        self.assertEqual(claim.escalation_deadline, expected)

    def test_other_denial_reason_needs_details(self):
        self._publish()
        claim = self._file()
        with self.assertRaises(UserError):
            claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_other'), ' ')

    def test_who_answers(self):
        # Another teacher cannot; the Head of Studies of the tutor's chain cannot either (the teacher is
        # available), nor one from another branch; an administrator can.
        self._publish()
        claim = self._file()
        for user in (self.other_teacher_user, self.other_head_of_studies, self.head_of_studies):
            with self.assertRaises(AccessError):
                claim.with_user(user).ems_accept(6)
        claim.with_user(self.env.ref('base.user_admin')).ems_accept(7)
        self.assertEqual(self.line1.score, 7)

    def test_final_grade_claim_overrides_the_internal_grade(self):
        self.line2.write({'score': 6, 'is_scored': True})
        self._publish()
        subject_line = self.grade_subject.grade_subject_line_ids
        claim = self._file(item=f'final-{subject_line.id}')
        claim.with_user(self.teacher_user).ems_accept(7)
        self.assertTrue(subject_line.is_overridden)
        self.assertEqual(subject_line.final_score, 7)

    def test_session_cannot_be_finalised_with_pending_claims(self):
        self._publish()
        claim = self._file()
        head = self.head_of_studies
        with self.assertRaises(UserError):
            self.grade_subject.evaluation_id.with_user(head).write({'state': 'final'})
        claim.with_user(self.teacher_user).ems_accept(5)
        write_grade_analysis(self.grade_subject)
        self.grade_subject.evaluation_id.with_user(head).write({'state': 'final'})
        self.assertEqual(self.grade_subject.state, 'final')

    def test_the_apply_flag_alone_does_not_open_a_published_grade(self):
        # Only the accepted claim (in sudo, after checking who answers) writes a published grade.
        self._publish()
        with self.assertRaises(UserError):
            self.line1.with_user(self.teacher_user).with_context(ems_grade_claim_apply=True).write({'score': 9})

    def test_teacher_reads_only_claims_of_their_sessions_or_chain(self):
        self._publish()
        claim = self._file()
        self.assertEqual(self.Claim.with_user(self.teacher_user).search([('id', '=', claim.id)]), claim)
        self.assertEqual(self.Claim.with_user(self.head_of_studies).search([('id', '=', claim.id)]), claim)
        self.assertFalse(self.Claim.with_user(self.other_teacher_user).search([('id', '=', claim.id)]))
        self.assertFalse(self.Claim.with_user(self.other_head_of_studies).search([('id', '=', claim.id)]))

    def test_answer_wizard(self):
        self._publish()
        claim = self._file()
        action = claim.with_user(self.teacher_user).action_deny()
        wizard = self.env['ems.grade_claim.answer_wizard'].with_user(self.teacher_user).with_context(action['context']).create({
            'reason_id': self.env.ref('ems.grade_claim_denial_evidence').id})
        self.assertEqual(wizard.decision, 'deny')
        wizard.action_confirm()
        self.assertEqual(claim.teacher_reason_id, self.env.ref('ems.grade_claim_denial_evidence'))
        self.assertEqual(claim.teacher_answered_by_id, self.teacher_user)


class TestGradeClaimCircuit(TransactionCase):
    """Issue #1041: the tutor reviews (never changes the grade), a third instance, the Head of Studies,
    does; a claim waiting for a teacher on sick leave is deferred, and the grade of one student can be
    orientative apart from its column."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.Claim = cls.env['ems.grade_claim']
        cls.denial = cls.env.ref('ems.grade_claim_denial_matches')
        cls.admin = cls.env.ref('base.user_admin')

    def _claim(self):
        self.grade_subject.evaluation_id.state = 'published'
        return self.Claim.ems_file_from_portal(self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out my project')

    def _to_tutor(self):
        claim = self._claim()
        claim.with_user(self.teacher_user).ems_deny(self.denial, '')
        claim.ems_escalate_from_portal(self.student, 'The sheet says 6')
        return claim

    def _sick_leave(self, employee):
        create_sick_leave(self, employee)

    def test_tutor_asks_the_teacher_to_review_and_the_teacher_accepts(self):
        claim = self._to_tutor()
        with self.assertRaises(UserError):
            claim.with_user(self.tutor_user).ems_accept(6)
        with self.assertRaises(UserError):
            claim.with_user(self.tutor_user).ems_request_review(' ')
        claim.with_user(self.tutor_user).ems_request_review('Check it again, I think they are right')
        self.assertEqual(claim.state, 'teacher_return')
        self.assertEqual(claim.activity_ids.user_id, self.teacher_user)
        self.assertEqual(self.line1.score, 4)
        with self.assertRaises(AccessError):
            claim.with_user(self.tutor_user).ems_accept(6)
        claim.with_user(self.teacher_user).ems_accept(6)
        self.assertEqual((claim.state, self.line1.score, claim.review_answered_by_id), ('accepted', 6, self.teacher_user))
        self.assertEqual([answer[0] for answer in claim._ems_portal_answers()][-1], 'Teacher (after the review)')

    def test_teacher_denies_again_then_the_head_of_studies_decides(self):
        claim = self._to_tutor()
        claim.with_user(self.tutor_user).ems_request_review('Check it again')
        claim.with_user(self.teacher_user).ems_deny(self.denial, '')
        self.assertEqual(claim.state, 'teacher_denied_final')
        claim.invalidate_recordset(['escalation_deadline'])
        self.assertTrue(claim.escalation_deadline)
        claim.ems_escalate_from_portal(self.student, 'Still wrong')
        self.assertEqual(claim.state, 'head')
        self.assertIn(self.head_of_studies, claim.activity_ids.user_id)
        for user in (self.teacher_user, self.tutor_user, self.other_head_of_studies):
            with self.assertRaises(AccessError):
                claim.with_user(user).ems_accept(8)
        # They must have talked to the teacher and say so.
        with self.assertRaises(UserError):
            claim.with_user(self.head_of_studies).ems_accept(8, False, 'Agreed with the teacher')
        with self.assertRaises(UserError):
            claim.with_user(self.head_of_studies).ems_accept(8, True, '')
        claim.with_user(self.head_of_studies).ems_accept(8, True, 'Agreed with the teacher')
        self.assertEqual((claim.state, self.line1.score, claim.head_talked_teacher), ('accepted', 8, True))
        self.assertTrue(self.env['ems.info_notice'].sudo().search([('res_model', '=', 'ems.grade_claim'), ('res_id', '=', claim.id)]))

    def test_the_tutor_denial_goes_to_the_head_of_studies_who_can_deny(self):
        claim = self._to_tutor()
        claim.with_user(self.tutor_user).ems_deny(self.denial, '')
        claim.ems_escalate_from_portal(self.student, 'Still wrong')
        self.assertEqual(claim.state, 'head')
        claim.with_user(self.head_of_studies).ems_deny(self.denial, '')
        self.assertEqual((claim.state, claim.head_reason_id), ('denied', self.denial))

    def test_the_student_cannot_skip_an_instance(self):
        claim = self._claim()
        with self.assertRaises(UserError):
            claim.ems_escalate_from_portal(self.student, 'Straight to the Head of Studies')
        claim.with_user(self.teacher_user).ems_deny(self.denial, '')
        claim.ems_escalate_from_portal(self.student, 'To the tutor')
        with self.assertRaises(UserError):
            claim.ems_escalate_from_portal(self.student, 'Again')

    def test_orientative_is_shown_and_follows_the_column(self):
        claim = self._claim()
        self.assertFalse(claim.grade_is_provisional)
        self.grade_subject.provisional_outcome_ids = self.outcome1
        claim.invalidate_recordset()
        self.assertTrue(claim.grade_is_provisional)

    def test_mark_one_student_orientative_only(self):
        other = self.env['res.partner'].create({
            'name': 'Claim Other Student', 'contact_type': 'student', 'student_id': next_student_id(), 'birth_date': '2000-01-01',
            'main_group_id': self.group.id})
        self.env['ems.enrollment'].create({'student_id': other.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.grade_subject.fill_students()
        lines = self.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome1)
        lines.write({'score': 4, 'is_scored': True})
        mine = lines.filtered(lambda line: line.student_id == self.student)
        self.grade_subject.evaluation_id.state = 'published'
        claim = self.Claim.ems_file_from_portal(self.student, self.student, f'outcome-{mine.id}', 'RA1 left out my project')
        # Only who answers it, and only through the claim: a client cannot send the mark.
        with self.assertRaises(AccessError):
            claim.with_user(self.other_teacher_user).action_mark_provisional()
        # Whatever a client sends is dropped, even where it may write (an open session, before the claim).
        self.grade_subject.evaluation_id.state = 'open'
        mine.with_user(self.teacher_user).write({'is_provisional_student': True})
        mine.invalidate_recordset()
        self.assertFalse(mine.is_provisional_student)
        self.grade_subject.evaluation_id.state = 'published'
        claim.with_user(self.teacher_user).action_mark_provisional()
        self.assertEqual((mine.is_provisional, (lines - mine).is_provisional, claim.provisional_marked), (True, False, True))
        self.assertTrue(self.grade_subject.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student).internal_is_provisional)
        claim.with_user(self.teacher_user).action_unmark_provisional()
        self.assertFalse(mine.is_provisional)

    def test_cannot_mark_when_the_session_does_not_allow_orientative_grades(self):
        claim = self._claim()
        self.grade_subject.evaluation_id.allow_provisional = False
        with self.assertRaises(UserError):
            claim.with_user(self.teacher_user).action_mark_provisional()

    def test_defer_when_the_teacher_is_on_sick_leave(self):
        claim = self._claim()
        self.assertFalse(claim.teacher_unavailable)
        with self.assertRaises(UserError):
            claim.with_user(self.head_of_studies).action_defer()
        self._sick_leave(self.teacher)
        claim.invalidate_recordset()
        self.assertTrue(claim.teacher_unavailable)
        # The Head of Studies above the tutor (not the Department Chief, not the tutor, not the teacher) defers or answers.
        self.assertTrue(claim.with_user(self.head_of_studies).can_defer)
        for user in (self.department_chief, self.tutor_user, self.teacher_user):
            self.assertFalse(claim.with_user(user).can_defer)
        # One from another branch cannot even read it.
        for user in (self.department_chief, self.tutor_user, self.teacher_user, self.other_head_of_studies):
            with self.assertRaises(Exception):
                claim.with_user(user).action_defer()
        claim.with_user(self.head_of_studies).action_defer()
        self.assertEqual(claim.state, 'deferred')
        self.assertTrue(self.line1.is_provisional and self.line1.is_provisional_student)
        self.assertFalse(claim.activity_ids.filtered(lambda activity: not activity.date_done and activity.user_id == self.teacher_user))
        # A deferred claim does not hold up the end of the evaluation.
        write_grade_analysis(self.grade_subject)
        self.grade_subject.evaluation_id.with_user(self.head_of_studies).write({'state': 'final'})
        self.assertEqual(self.grade_subject.state, 'final')

    def test_a_substitute_means_the_teacher_is_not_unavailable(self):
        claim = self._claim()
        self._sick_leave(self.teacher)
        substitute = create_role_employee(self, create_role_user(self, 'teacher', 'test_claim_substitute', name='Claim Substitute'))
        substitute.sudo().substitute_of_id = self.teacher
        claim.invalidate_recordset()
        self.assertFalse(claim.teacher_unavailable)

    def test_the_head_of_studies_answers_for_the_teacher_when_nothing_can_be_deferred(self):
        claim = self._claim()
        self.grade_subject.evaluation_id.allow_provisional = False
        self._sick_leave(self.teacher)
        claim.invalidate_recordset()
        self.assertTrue(claim.teacher_unavailable)
        self.assertFalse(claim.with_user(self.head_of_studies).can_defer)
        self.assertTrue(claim.with_user(self.head_of_studies).can_answer)
        claim._ems_sync_answer_task()
        self.assertIn(self.head_of_studies, claim.activity_ids.user_id)
        claim.with_user(self.head_of_studies).ems_accept(6)
        self.assertEqual(self.line1.score, 6)

    def _open_tasks(self, claim):
        return claim.activity_ids.filtered(lambda activity: not activity.date_done)

    def test_a_leave_validated_after_filing_gives_the_head_of_studies_the_task(self):
        # Issue #1038: the task is first created when the claim is filed, so a leave that starts later
        # reaches the Head of Studies through the scheduled action, and a task keeps its due date.
        claim = self._claim()
        self.assertEqual(self._open_tasks(claim).user_id, self.teacher_user)
        self.Claim._cron_ems_sync_answer_tasks()
        self.assertEqual(self._open_tasks(claim).user_id, self.teacher_user)
        self._sick_leave(self.teacher)
        self.Claim._cron_ems_sync_answer_tasks()
        owners = self._open_tasks(claim).user_id
        self.assertTrue({self.teacher_user, self.head_of_studies} <= set(owners))
        self.assertNotIn(self.other_head_of_studies, owners)
        deadlines = self._open_tasks(claim).mapped('date_deadline')
        self.Claim._cron_ems_sync_answer_tasks()
        self.assertEqual(self._open_tasks(claim).mapped('date_deadline'), deadlines)
        self.assertIn(claim, self.Claim.search([('answerer_unavailable', '=', True)]))
        self.assertNotIn(claim, self.Claim.search([('answerer_unavailable', '!=', True)]))

    def test_the_head_of_studies_loses_the_task_when_the_leave_ends(self):
        claim = self._claim()
        self._sick_leave(self.teacher)
        self.Claim._cron_ems_sync_answer_tasks()
        self.assertIn(self.head_of_studies, self._open_tasks(claim).user_id)
        self.env.cr.execute("UPDATE hr_leave SET state = 'refuse' WHERE employee_id = %s", [self.teacher.id])
        self.env.invalidate_all()
        self.Claim._cron_ems_sync_answer_tasks()
        self.assertEqual(self._open_tasks(claim).user_id, self.teacher_user)
        self.assertFalse(self.Claim.search([('answerer_unavailable', '=', True)]))

    def test_a_tutor_on_sick_leave_is_answered_for_by_the_head_of_studies(self):
        claim = self._to_tutor()
        self.assertFalse(claim.answerer_unavailable)
        self.assertEqual(self._open_tasks(claim).user_id, self.tutor_user)
        self._sick_leave(self.tutor)
        claim.invalidate_recordset()
        self.assertTrue(claim.answerer_unavailable)
        # The teacher's instance is not what the tutor's leave touches.
        self.assertFalse(claim.teacher_unavailable)
        self.Claim._cron_ems_sync_answer_tasks()
        owners = self._open_tasks(claim).user_id
        self.assertTrue({self.tutor_user, self.head_of_studies} <= set(owners))
        self.assertNotIn(self.other_head_of_studies, owners)
        self.assertTrue(claim.with_user(self.head_of_studies).can_answer)
        self.assertFalse(claim.with_user(self.other_head_of_studies).can_answer)
        # The filter works for every role, and each one only gets what their record rules let them read.
        for user, found in ((self.head_of_studies, claim), (self.tutor_user, claim), (self.teacher_user, claim),
                            (self.other_head_of_studies, self.Claim)):
            self.assertEqual(self.Claim.with_user(user).search([('answerer_unavailable', '=', True)]), found, user.login)
        claim.with_user(self.head_of_studies).ems_request_review('Please check it again')
        self.assertEqual(claim.state, 'teacher_return')
        self.assertEqual(self._open_tasks(claim).user_id, self.teacher_user)

    def test_a_substitute_of_the_tutor_answers_instead_of_the_head_of_studies(self):
        claim = self._to_tutor()
        self._sick_leave(self.tutor)
        substitute = create_role_employee(self, create_role_user(self, 'tutor', 'test_claim_tutor_substitute', name='Claim Tutor Substitute'))
        substitute.sudo().substitute_of_id = self.tutor
        self.Claim._cron_ems_sync_answer_tasks()
        claim.invalidate_recordset()
        self.assertFalse(claim.answerer_unavailable)
        self.assertEqual(self._open_tasks(claim).user_id, self.tutor_user | substitute.user_id)

    def test_nothing_is_deferred_in_the_third_evaluation(self):
        # Issue #936: it closes with definitive grades, so the Head of Studies answers.
        self.grade_subject.write({'round': '3'})
        self.grade_subject.evaluation_id.write({
            'claim_date_from': fields.Datetime.now() - timedelta(days=1), 'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
        claim = self._claim()
        self._sick_leave(self.teacher)
        claim.invalidate_recordset()
        self.assertFalse(claim.with_user(self.head_of_studies).can_defer)
        with self.assertRaises(UserError):
            claim.with_user(self.head_of_studies).action_defer()
        self.assertTrue(claim.with_user(self.head_of_studies).can_answer)

    def test_a_deferred_claim_is_answered_in_the_next_evaluation(self):
        claim = self._claim()
        self._sick_leave(self.teacher)
        claim.with_user(self.head_of_studies).action_defer()
        self.grade_subject.evaluation_id.state = 'final'
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.fill_students()
        self.assertEqual((claim.state, claim.target_session_id), ('teacher', second))
        second_line = second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome1)
        # The grade came over still orientative for this student, and the claim is the teacher's again.
        self.assertTrue(second_line.is_provisional)
        self.assertIn(self.teacher_user, claim.activity_ids.user_id)
        self.assertEqual(self.Claim.with_user(self.teacher_user).search([('id', '=', claim.id)]), claim)
        claim.with_user(self.teacher_user).ems_accept(7)
        self.assertEqual((claim.state, second_line.score, self.line1.score), ('accepted', 7, 4))
        self.assertFalse(second_line.is_provisional)
        with self.assertRaises(UserError):
            second.evaluation_id.with_user(self.head_of_studies).write({'state': 'final'})
