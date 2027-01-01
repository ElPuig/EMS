from odoo.tests.common import HttpCase, tagged

from .common import create_role_user
from .test_grade_claim import build_claim_fixture


@tagged('post_install', '-at_install')
class TestGradeAnalysisTour(HttpCase):
    """Issue #917: the evaluation analysis on screen, each step with the least privileged role."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)
        cls.hos_user = cls.tutor.parent_id.parent_id.user_id
        cls.env['ems.teaching'].create({'teacher_id': cls.teacher.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})

    def test_teacher_tour(self):
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_analysis_teacher", login="test_claim_teacher")
        self.assertEqual(self.line1.score, 5)
        self.assertEqual(self.grade_subject.analysis_results, 'Half passed')
        self.assertFalse(self.grade_subject.analysis_pending)

    def test_state_wizard_tour(self):
        self.hos_user.lang = 'en_US'
        self.hos_user.password = self.hos_user.login
        self.start_tour("/odoo/action-ems.action_grade_evaluation_list",
                        "ems_grade_analysis_state_wizard", login=self.hos_user.login)
        self.assertEqual(self.grade_subject.state, 'board')

    def test_teacher_board_tour(self):
        self.grade_subject.evaluation_id.with_context(ems_skip_analysis_check=True).state = 'board'
        self.start_tour(f"/odoo/ems.grade_subject/{self.grade_subject.id}",
                        "ems_grade_analysis_teacher_board", login="test_claim_teacher")

    def test_minute_tour(self):
        self.grade_subject.evaluation_id.with_context(ems_skip_analysis_check=True).state = 'board'
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '1')])
        minute.with_user(self.tutor_user).action_board_start_session()
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_grade_analysis_minute", login="test_claim_tutor")
        self.assertEqual(minute.state, 'meeting')
        self.assertEqual(self.grade_subject.analysis_results, 'Half passed')
        self.assertFalse(minute.board_analysis_ids.status)

    def test_archive_tour(self):
        self.grade_subject.analysis_results = 'Archived text'
        self.grade_subject._ems_archive_analysis(self.env['ems.course'].search([], limit=1))
        # The Quality coordination reads every analysis and nothing else of the grades.
        create_role_user(self, 'quality', 'test_analysis_quality')
        self.start_tour("/odoo/action-ems.action_grade_analysis_record",
                        "ems_grade_analysis_archive", login="test_analysis_quality")
