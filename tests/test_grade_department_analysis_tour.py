from odoo.tests.common import HttpCase, tagged

from .test_grade_department_analysis import build_department_analysis_fixture


@tagged('post_install', '-at_install')
class TestGradeDepartmentAnalysisTour(HttpCase):
    """Issue #924: a Department Chief opens the figures and writes the two texts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_department_analysis_fixture(cls)
        cls.sessions.state = 'ready'

    def test_chief_tour(self):
        self.start_tour("/odoo/action-ems.action_grade_department_analysis",
                        "ems_grade_department_analysis_chief", login="test_da_chief")
        analysis = self.env['ems.grade_department_analysis'].search(
            [('study_id', '=', self.study.id), ('department_id', '=', self.department.id)])
        self.assertEqual((analysis.results_analysis, analysis.improvement_proposals), ('Half passed', 'More practice'))
        self.assertFalse(analysis.activity_ids)
