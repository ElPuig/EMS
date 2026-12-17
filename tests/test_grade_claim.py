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
        'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': '1', 'teacher_id': cls.teacher.id,
        'claim_date_from': fields.Datetime.now() - timedelta(days=1), 'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
    cls.grade_subject.fill_students()
    cls.line1 = cls.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == cls.outcome1)
    cls.line2 = cls.grade_subject.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == cls.outcome2)
    cls.line1.write({'score': 4, 'is_scored': True})


class TestGradeClaim(TransactionCase):
    """Issue #879: grade claims from the portal, answered by the teacher, then the tutor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.Claim = cls.env['ems.grade_claim']

    def _publish(self):
        self.grade_subject.state = 'published'

    def _file(self, item=None, reason='RA1 left out my second project'):
        return self.Claim.ems_file_from_portal(self.student, self.student, item or f'outcome-{self.line1.id}', reason)

    def test_claimable_only_published_inside_the_period(self):
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])
        self._publish()
        items = self.Claim._ems_claimable_items(self.student, self.student)
        # RA1 graded; RA2 not graded, and no final grade until every outcome is evaluated.
        self.assertEqual([(kind, line) for __, kind, line, __ in items], [('outcome', self.line1)])
        self.grade_subject.claim_date_to = fields.Datetime.now() - timedelta(days=1)
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])

    def test_the_claims_period_ends_at_its_time(self):
        """Issue #1031: the period is a moment, not a day: the hour it ends (or starts) counts."""
        self._publish()
        now = fields.Datetime.now()
        claimable = lambda: bool(self.Claim._ems_claimable_items(self.student, self.student))
        self.grade_subject.claim_date_to = now + timedelta(minutes=5)
        self.assertTrue(claimable())
        self.grade_subject.claim_date_to = now - timedelta(minutes=5)
        self.assertFalse(claimable())
        self.grade_subject.write({'claim_date_from': now + timedelta(minutes=5), 'claim_date_to': now + timedelta(days=1)})
        self.assertFalse(claimable())

    def test_final_grade_claimable_once_every_outcome_is_evaluated(self):
        self.line2.write({'score': 6, 'is_scored': True})
        self._publish()
        kinds = [kind for __, kind, __, __ in self.Claim._ems_claimable_items(self.student, self.student)]
        self.assertEqual(kinds, ['outcome', 'outcome', 'final'])

    def test_a_minor_without_family_cannot_claim(self):
        # The convalidations' rule: a minor never files it himself, only his family.
        self.student.birth_date = self.today - timedelta(days=365 * 15)
        self._publish()
        self.assertEqual(self.Claim._ems_claimable_items(self.student, self.student), [])
        with self.assertRaises(UserError):
            self._file()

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

    def test_pdac_is_claimed_where_it_is_set_not_where_it_is_carried(self):
        # Issue #934: the teacher corrects it by accepting the claim; once carried over it is the
        # same grade as before, so it is not claimed again.
        self.line1.write({'is_pdac': True})
        self._publish()
        self._file().with_user(self.teacher_user).ems_accept(6)
        self.assertEqual((self.line1.score, self.line1.is_pdac), (6, False))
        self.line1.write({'is_pdac': True})
        self.grade_subject.state = 'final'
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id,
            'claim_date_from': fields.Datetime.now() - timedelta(days=1), 'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
        second.fill_students()
        second.state = 'published'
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
        self.assertEqual(claim.state, 'denied')
        self.assertEqual(self.line1.score, 4)

    def test_only_the_current_evaluation_can_be_claimed(self):
        """Once a later evaluation is published, the earlier one is history (Juan, 2026-11-30): its
        denied claims can no longer go to the tutor, and what it already graded cannot be claimed
        again; only what the new evaluation grades for the first time."""
        self._publish()
        claim = self._file()
        claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id,
            'claim_date_from': fields.Datetime.now() - timedelta(hours=1), 'claim_date_to': fields.Datetime.now() + timedelta(hours=1)})
        second.fill_students()
        # RA1 comes over with its 4 (graded in the 1st evaluation); RA2 is graded now.
        second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome2).write(
            {'score': 6, 'is_scored': True})
        second.state = 'published'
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
        second.state = 'published'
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
        self.grade_subject.claim_date_to = fields.Datetime.now()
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
        # Another teacher cannot; the Head of Studies of the tutor's chain can (either instance);
        # one from another branch cannot.
        self._publish()
        claim = self._file()
        with self.assertRaises(AccessError):
            claim.with_user(self.other_teacher_user).ems_accept(6)
        with self.assertRaises(AccessError):
            claim.with_user(self.other_head_of_studies).ems_accept(6)
        claim.with_user(self.head_of_studies).ems_accept(7)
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
            self.grade_subject.with_user(head).write({'state': 'final'})
        claim.with_user(self.teacher_user).ems_accept(5)
        write_grade_analysis(self.grade_subject)
        self.grade_subject.with_user(head).write({'state': 'final'})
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
