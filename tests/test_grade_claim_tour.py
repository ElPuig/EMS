from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import force_user_language_to_english
from .test_grade_claim import build_claim_fixture, create_sick_leave


@tagged('post_install', '-at_install')
class TestGradeClaimTour(HttpCase):
    """Issue #879: filing a claim from the portal, and answering it in the backend as the teacher."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.grade_subject.evaluation_id.state = 'published'

    def _portal_user(self):
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Claim Student', 'login': 'test_claim_student', 'password': 'test_claim_student',
            'partner_id': self.student.id, 'lang': 'en_US',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })

    def test_grade_claim_portal_tour(self):
        self._portal_user()
        self.start_tour("/my/calificaciones", "ems_grade_claim_portal", login="test_claim_student")
        claim = self.env['ems.grade_claim'].search([('student_id', '=', self.student.id)])
        self.assertEqual((claim.kind, claim.outcome_line_id, claim.state), ('outcome', self.line1, 'teacher'))

    def test_grade_claim_answer_tour(self):
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out my second project')
        self.start_tour("/odoo", "ems_grade_claim_answer", login="test_claim_teacher")
        self.assertEqual((claim.state, self.line1.score), ('accepted', 6))

    def test_previous_evaluation_keeps_its_claims(self):
        """Juan, 2026-11-30: the current evaluation stands apart, with the claim form and its claims;
        each earlier evaluation shows the claims resolved in it, and offers nothing to do."""
        self._portal_user()
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out my second project')
        claim.with_user(self.teacher_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        second = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id})
        second.evaluation_id.write({
            'claim_date_from': fields.Datetime.now() - timedelta(hours=1), 'claim_date_to': fields.Datetime.now() + timedelta(hours=1)})
        second.fill_students()
        second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome2).write(
            {'score': 6, 'is_scored': True})
        second.evaluation_id.state = 'published'
        self.authenticate('test_claim_student', 'test_claim_student')
        page = html.fromstring(self.url_open('/my/calificaciones').text)
        current = page.cssselect('.o_ems_portal_current_round')[0]
        previous = page.cssselect('.o_ems_portal_previous_rounds')[0]
        self.assertTrue(current.cssselect('.o_ems_grade_claim_form'))
        self.assertFalse(current.cssselect('.o_ems_grade_claims_table'))
        self.assertEqual(len(previous.cssselect('.o_ems_grade_claims_table tbody tr')), 1)
        self.assertFalse(previous.cssselect('.o_ems_grade_claim_escalate'))
        # Who answered each instance (Juan, 2026-11-30).
        self.assertIn('(Claim Teacher):', previous.cssselect('.o_ems_grade_claims_table tbody')[0].text_content())

    def _claim_at(self, state):
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'RA1 left out my second project')
        denial = self.env.ref('ems.grade_claim_denial_matches')
        if state == 'teacher':
            return claim
        claim.with_user(self.teacher_user).ems_deny(denial, '')
        claim.ems_escalate_from_portal(self.student, 'The shared sheet says 6')
        if state == 'tutor':
            return claim
        claim.with_user(self.tutor_user).ems_deny(denial, '')
        claim.ems_escalate_from_portal(self.student, 'Still wrong')
        return claim

    def test_tutor_asks_for_a_review_tour(self):
        claim = self._claim_at('tutor')
        self.start_tour("/odoo", "ems_grade_claim_tutor_review", login="test_claim_tutor")
        self.assertEqual((claim.state, self.line1.score), ('teacher_return', 4))

    def test_head_of_studies_decides_tour(self):
        claim = self._claim_at('head')
        self.assertEqual(claim.state, 'head')
        self.start_tour("/odoo", "ems_grade_claim_head_decides", login="test_hos_tgc")
        self.assertEqual((claim.state, self.line1.score), ('accepted', 8))

    def test_head_of_studies_defers_tour(self):
        claim = self._claim_at('teacher')
        create_sick_leave(self, self.teacher)
        self.start_tour("/odoo", "ems_grade_claim_defer", login="test_hos_tgc")
        self.assertEqual((claim.state, self.line1.is_provisional), ('deferred', True))

    def test_head_of_studies_finds_the_claims_waiting_on_leave_tour(self):
        claim = self._claim_at('tutor')
        create_sick_leave(self, self.tutor)
        force_user_language_to_english(self, self.head_of_studies)
        self.assertTrue(claim.answerer_unavailable)
        self.start_tour("/odoo", "ems_grade_claim_waiting_on_leave", login="test_hos_tgc")

    def test_portal_offers_the_next_instance(self):
        """After the teacher's denial the student can take the claim to the tutor; after the tutor's denial,
        to the Head of Studies, and nothing else."""
        self._portal_user()
        self.authenticate('test_claim_student', 'test_claim_student')
        claim = self._claim_at('tutor')
        claim.with_user(self.tutor_user).ems_deny(self.env.ref('ems.grade_claim_denial_matches'), '')
        page = html.fromstring(self.url_open('/my/calificaciones').text)
        forms = page.cssselect('.o_ems_portal_current_round .o_ems_grade_claim_escalate')
        self.assertEqual([form.get('action').rsplit('/', 1)[1] for form in forms], ['jefatura'])
        self.assertEqual(page.cssselect('.o_ems_grade_claims_table tbody tr .badge.text-bg-danger')[0].text_content(), 'Denied by the tutor')
