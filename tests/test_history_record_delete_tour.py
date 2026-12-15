# -*- coding: utf-8 -*-

from odoo.tests.common import HttpCase, tagged

from .common import create_level_study, create_role_user, next_student_id


@tagged('post_install', '-at_install')
class TestHistoryRecordDeleteTour(HttpCase):
    """A record added to the academic history by mistake deleted by the secretariat (issue #984),
    the least-privileged role allowed: from the record opened on the student's history, and from
    the Previous curricula list."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Course = cls.env['ems.course']
        cls.past_course = Course.create({'start': 2076, 'end': 2077})
        cls.env.company.current_course_id = Course.create({'start': 2077, 'end': 2078})
        cls.level, cls.study = create_level_study(cls, 'HRDT', study={'name': 'History Delete Tour Study'})
        cls.student = cls.env['res.partner'].create({
            'name': 'History Delete Tour Student', 'contact_type': 'student',
            'student_id': next_student_id()})
        cls.external = cls.env['ems.student.year_record'].create({
            'student_id': cls.student.id, 'course_id': cls.past_course.id,
            'study_id': cls.study.id, 'study_name': cls.study.display_name,
            'is_external': True, 'origin_centre_name': 'Institut Equivocat Tour'})
        cls.previous = cls.env['ems.student.previous_curriculum_record'].create({
            'student_id': cls.student.id, 'curriculum_code': 'CFPS HRDT',
            'curriculum_name': 'History Delete Tour Curriculum', 'start_year': 2011, 'end_year': 2013})
        # create_role_user sets lang to en_US, which the English selectors of the tour need.
        cls.secretary = create_role_user(cls, 'secretary', 'test_secretary_history_delete_tour')

    def test_history_record_delete_tour(self):
        self.start_tour(f"/odoo/action-ems.action_student_kanban/{self.student.id}",
                        "ems_history_record_delete", login=self.secretary.login)
        self.assertFalse(self.external.exists())
        self.assertTrue(self.previous.exists())

    def test_imported_record_delete_tour(self):
        # Issue #998: a record imported from a file offers the same deletion.
        self.external.write({'is_external': False, 'is_imported': True})
        self.start_tour(f"/odoo/action-ems.action_student_kanban/{self.student.id}",
                        "ems_history_record_delete", login=self.secretary.login)
        self.assertFalse(self.external.exists())

    def test_previous_curriculum_delete_tour(self):
        self.start_tour("/odoo/action-ems.action_previous_curriculum_record_list",
                        "ems_previous_curriculum_delete", login=self.secretary.login)
        self.assertFalse(self.previous.exists())
        self.assertTrue(self.external.exists())
