from datetime import date

from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests import HttpCase, tagged

from .common import (
    create_level_study, create_role_employee, create_role_user, make_working_day, shift_ems_clock,
)


@tagged('post_install', '-at_install')
class TestGuardArrangementMemoryTour(HttpCase):
    """Issue #991 in the browser: under the guard duty board, the memory of the day's changes shows
    the group's timetable before and after with an arrow per lesson that moves, to a plain teacher
    (the least-privileged role that opens the board)."""

    def setUp(self):
        super().setUp()
        now = shift_ems_clock(self, hour=10.5, weekdays=range(5))
        self.today = now.date()
        make_working_day(self, self.today)
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1996, 'end': 1997})
        level, study = create_level_study(self, 'TGAMT', level={'name': 'Tour Memory Level'}, study={
            'code': 'TGAMT001', 'name': 'Tour Memory Study', 'date': date.today(),
        })
        subject = self.env['ems.subject'].create({
            'code': 'TGAMT001', 'acronym': 'TGAMT', 'name': 'Tour Memory Subject', 'study_ids': [(6, 0, [study.id])],
        })
        self.group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'TGAMT', 'level_id': level.id, 'study_id': study.id, 'shift': 'morning',
        })
        self.viewer_user = create_role_user(self, 'teacher', 'test_tour_memory_viewer', name='Tour Memory Viewer')
        create_role_employee(self, self.viewer_user, name='Tour Memory Viewer')
        self.absent = self._teacher('Tour Memory Absent', 8, 9, subject)
        self.mover = self._teacher('Tour Memory Mover', 9, 10, subject)

    def _teacher(self, name, hour_from, hour_to, subject):
        employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
        calendar = self.env['resource.calendar'].create({'name': f'{name} calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
        employee.resource_calendar_id = calendar
        calendar.apply_schedule_changes([{
            'dayofweek': str(self.today.weekday()), 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning',
            'subject_id': subject.id, 'group_ids': [self.group.id], 'name': 'TGAMT: TGAMT',
        }])
        return employee

    def test_the_board_shows_the_memory_of_the_days_changes(self):
        """A swap in effect: both lessons move, so two arrows."""
        self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': 8, 'hour_to': 9, 'absent_employee_id': self.absent.id,
            'group_id': self.group.id, 'cover_type': 'arrangement', 'arrangement_type': 'swap',
            'guard_employee_id': self.mover.id, 'vacated_hour_from': 9, 'vacated_hour_to': 10,
        })

        memory = self.env['ems.arrangement_diagram']._day_memory(self.today)
        self.assertEqual([group['name'] for group in memory['groups']], [self.group.name])
        self.assertEqual(len(memory['groups'][0]['arrows']), 2)
        self.assertEqual(memory['summary']['moves'], 1)

        self.start_tour("/odoo", "ems_guard_arrangement_memory", login=self.viewer_user.login)

    def test_a_day_without_arrangements_has_no_memory(self):
        self.assertFalse(self.env['ems.arrangement_diagram']._day_memory(self.today))

    def test_the_memory_cannot_be_read_by_rpc(self):
        """Only the board's own payload carries it: the model's methods are private."""
        for method in ('_day_memory', '_build_days'):
            with self.assertRaises(AccessError):
                get_public_method(self.env['ems.arrangement_diagram'].with_user(self.viewer_user), method)
