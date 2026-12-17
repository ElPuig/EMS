from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .test_grade_claim import build_claim_fixture


@tagged('post_install', '-at_install')
class TestGradeClaimTour(HttpCase):
    """Issue #879: filing a claim from the portal, and answering it in the backend as the teacher."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.grade_subject.state = 'published'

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
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '2', 'teacher_id': self.teacher.id,
            'claim_date_from': fields.Datetime.now() - timedelta(hours=1), 'claim_date_to': fields.Datetime.now() + timedelta(hours=1)})
        second.fill_students()
        second.grade_outcome_line_ids.filtered(lambda line: line.outcome_id == self.outcome2).write(
            {'score': 6, 'is_scored': True})
        second.state = 'published'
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
