from odoo.tests import tagged, HttpCase

from .common import create_level_study_group, create_role_user


@tagged('post_install', '-at_install')
class TestTeachingTour(HttpCase):

    def test_teaching_form_renders_tour(self):
        # To observe this tour in a real browser during development:
        #   self.start_tour("/odoo", "ems_teaching_form_renders", login="admin", watch=True)
        self.start_tour("/odoo", "ems_teaching_form_renders", login="admin")

    def test_teaching_read_only_tour(self):
        """Issue #891: the Head of Studies consults the screen, but is offered no way to edit it."""
        teacher = self.env['hr.employee'].create({
            'name': '0000 Test Teaching Tour Teacher', 'employee_type': 'teacher',
        })
        subject = self.env['ems.subject'].create({
            'code': 'TST_TCH_TOUR', 'acronym': 'TTCT', 'name': 'Test Subject (Teaching Tour)',
        })
        _level, _study, group = create_level_study_group(self, 'TSTCT', level={'name': 'Test Level (Teaching Tour)'}, study={
            'code': 'TSTCT01', 'name': 'Test Study (Teaching Tour)',
        }, group={'acronym': 'TCT'})
        self.env['ems.teaching'].create({'teacher_id': teacher.id, 'group_id': group.id, 'subject_id': subject.id})
        create_role_user(self, 'head_of_studies', 'test_teaching_tour_hos')
        self.start_tour("/odoo", "ems_teaching_read_only", login="test_teaching_tour_hos")
