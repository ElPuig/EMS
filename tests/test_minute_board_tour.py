from odoo.tests.common import HttpCase, tagged

from .common import as_modify_evaluation, write_grade_analysis, start_board
from .test_grade_claim import build_claim_fixture


@tagged('post_install', '-at_install')
class TestMinuteBoardTour(HttpCase):
    """Issues #880 and #881: the tutor fills in the evaluation board minute EMS created for the group
    and records the board's decisions."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        build_claim_fixture(cls)

    def test_minute_board_tour(self):
        write_grade_analysis(self.grade_subject)
        as_modify_evaluation(self.grade_subject.evaluation_id, self.head_of_studies).write({'state': 'board'})
        start_board(self.grade_subject)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '1')])
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_board", login="test_claim_tutor")
        self.assertEqual(minute.board_student_ids[:1].family_comment, 'Keep working on RA2.')

    def test_minute_board_decision_tour(self):
        final_session = self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': self.subject.id, 'round': '4', 'teacher_id': self.teacher.id})
        final_session.fill_students()
        write_grade_analysis(final_session)
        as_modify_evaluation(final_session.evaluation_id, self.head_of_studies).write({'state': 'board'})
        start_board(final_session)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '4')])
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_board_decision", login="test_claim_tutor")
        line = minute.board_student_ids[:1]
        self.assertEqual((line.decision, line.dropout), ('graduate', True))
