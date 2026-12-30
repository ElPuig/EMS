from odoo.tests.common import HttpCase, tagged

from .test_grade_claim import build_claim_fixture


@tagged('post_install', '-at_install')
class TestGradeChangeRequestTour(HttpCase):
    """Issue #1051: asked from the evaluation screen by the teacher or the tutor, answered by the Head
    of Studies."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.grade_subject.evaluation_id.state = 'published'

    def _request(self):
        return self.env['ems.grade_change_request'].search([('student_id', '=', self.student.id)])

    def test_the_teacher_asks_and_the_head_of_studies_accepts(self):
        self.start_tour("/odoo", "ems_grade_change_request_file", login="test_claim_teacher")
        request = self._request()
        self.assertEqual((request.state, request.requested_by_id, request.line_ids.new_score), ('pending', self.teacher_user, 6))
        self.start_tour("/odoo", "ems_grade_change_request_accept", login="test_hos_tgc")
        self.assertEqual((request.state, self.line1.score), ('accepted', 6))

    def test_the_tutor_asks_and_the_head_of_studies_denies(self):
        self.start_tour("/odoo", "ems_grade_change_request_file", login="test_claim_tutor")
        request = self._request()
        self.assertEqual(request.requested_by_id, self.tutor_user)
        self.start_tour("/odoo", "ems_grade_change_request_deny", login="test_hos_tgc")
        self.assertEqual((request.state, request.answer_note, self.line1.score), ('denied', 'The project was late', 4))
