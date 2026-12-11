from datetime import date

from odoo import Command
from odoo.tests import tagged, HttpCase

from .common import create_level_study_group, create_role_user, mock_outgoing_email, next_student_id


@tagged('post_install', '-at_install')
class TestGradeSubjectTour(HttpCase):

    def test_grade_subject_ui_tour(self):
        # To observe this tour in a real browser during development:
        #   self.start_tour("/odoo", "ems_grade_subject_ui", login="admin", watch=True)
        mock_outgoing_email(self)
        # Two groups of two modules: the first one already has its 1st evaluation, not finalised.
        _level, study, group = create_level_study_group(
            self, 'TGSUI', study={'code': 'TGSUI001', 'name': 'Test Study (Grade Session Tour)'})
        other = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': group.level_id.id, 'study_id': study.id})
        subjects = self.env['ems.subject'].create([{
            'code': f'TGSUI00{index}', 'acronym': f'TGSUI{index}', 'name': f'Test Subject {index} (Grade Session Tour)',
            'study_ids': [Command.link(study.id)],
        } for index in (1, 2)])
        student = self.env['res.partner'].create({
            'name': 'Test Student (Grade Session Tour)', 'contact_type': 'student', 'student_id': next_student_id()})
        for subject in subjects:
            for enrolled in (group, other):
                self.env['ems.enrollment'].create({'student_id': student.id, 'group_id': enrolled.id, 'subject_id': subject.id})
        self.env['ems.grade_subject'].create({'group_id': group.id, 'subject_id': subjects[0].id, 'round': '1'})
        # The Head of Studies creates the sessions (issue #878), the least-privileged role allowed.
        create_role_user(self, 'head_of_studies', 'tour_hos_grade_subject')

        self.start_tour("/odoo/action-ems.action_grade_evaluation_list", "ems_grade_subject_ui", login="tour_hos_grade_subject")

        Session = self.env['ems.grade_subject']
        self.assertEqual(Session.search_count([('group_id', '=', group.id)]), 1)
        self.assertEqual(Session.search([('group_id', '=', other.id)]).mapped('round'), ['1', '1'])
        minute = self.env['ems.minute'].search([('group_id', '=', other.id), ('grade_round', '=', '1')])
        self.assertEqual(minute.date, date(2030, 12, 20))
