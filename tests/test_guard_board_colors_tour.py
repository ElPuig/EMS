import re
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tools import file_open

from .common import create_level_study, create_role_employee, create_role_user, mock_outgoing_email, next_open_monday


@tagged('post_install', '-at_install')
class TestGuardBoardColorsTour(HttpCase):
    """Issue #1104: the colours pairing each guard with the classes they cover, and the board's other
    marks, as the browser shows them, with the centre's style and without it. Seen by a plain teacher
    on guard duty, who only reads the board."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        if not cls.env.company.current_course_id:
            cls.env.company.current_course_id = cls.env['ems.course'].create({'start': 1997, 'end': 1998})
        level, study = create_level_study(cls, 'T1104', study={'acronym': 'GBC'})
        cls.subject = cls.env['ems.subject'].create({
            'code': 'T1104', 'acronym': 'GBC', 'name': 'Guard board colours', 'study_ids': [(6, 0, study.ids)]})
        groups = cls.env['ems.group'].create([{
            'course': 1, 'acronym': acronym, 'level_id': level.id, 'study_id': study.id, 'shift': 'morning',
        } for acronym in 'ABCDEF'])
        cls.day = next_open_monday(cls.env)
        user = create_role_user(cls, 'teacher', 'guard_board_colors_teacher')
        guard_one = create_role_employee(cls, user, name='Guard One')
        duty = {'non_teaching': cls.env.ref('ems.non_teaching_g').id, 'name': 'G'}
        cls._timetable(guard_one, 10, 11, **duty)
        guards = [guard_one] + [cls._teacher(f'Guard {name}', *hours, **duty) for name, hours in (
            ('Two', (10, 11)), ('Three', (10, 11)), ('Four', (10.5, 11.5)))]
        away = cls._teacher('Guard Away', 10, 11, **duty)
        absent = [cls._teacher(name, 10, 11, subject_id=cls.subject.id, group_ids=group.ids, name='GBC')
                  for name, group in zip(('Marta', 'Jordi', 'Laura', 'Anna', 'Pere', 'Rosa'), groups)]
        in_class = cls._teacher('Colleague', 10, 11, subject_id=cls.subject.id, group_ids=groups[5].ids, name='GBC')
        for teacher in [*absent, away]:
            cls.env['hr.leave'].create({
                'employee_id': teacher.id, 'holiday_status_id': cls.env.ref('ems.leave_type_justified').id,
                'request_date_from': cls.day, 'request_date_to': cls.day, 'ems_full_day': True,
                'ems_submitted': True, 'ems_responsible_declaration': True,
            }).action_approve()
        cls.fixture_ids = {employee.id for employee in [*guards, away, *absent, in_class]}
        cls._show_only_fixture()
        for teacher, group, guard in zip(absent, groups, guards):
            cls.env['ems.absence_cover'].board_assign(str(cls.day), 10, 11, teacher.id, group.id, guard.id, '')

    @classmethod
    def _show_only_fixture(cls):
        """The board with this fixture's people only, never the database's real timetable."""
        course_model = type(cls.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        cls.startClassPatcher(patch.object(
            course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
                lambda attendance: attendance.calendar_id.employee_id.id in cls.fixture_ids)))

    @classmethod
    def _teacher(cls, teacher_name, hour_from, hour_to, **vals):
        employee = cls.env['hr.employee'].create({'name': teacher_name, 'employee_type': 'teacher'})
        cls._timetable(employee, hour_from, hour_to, **vals)
        return employee

    @classmethod
    def _timetable(cls, employee, hour_from, hour_to, **vals):
        calendar = cls.env['resource.calendar'].create({
            'name': f'{employee.name} calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
        employee.resource_calendar_id = calendar
        calendar.apply_schedule_changes([{
            'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning', **vals}])

    def _check_colors(self, custom_style):
        self.env.company.write({'ems_custom_style_enabled': custom_style, 'ems_custom_style_css': False})
        url = f'/odoo/action-ems.action_guard_duty_board?date={self.day}&shift=morning&view='
        self.start_tour(f'{url}table', 'ems_guard_board_cover_colors', login='guard_board_colors_teacher')
        self.start_tour(f'{url}schedule', 'ems_guard_board_absent_guard_color', login='guard_board_colors_teacher')

    def test_colors_with_the_centre_style(self):
        self._check_colors(True)

    def test_colors_without_it(self):
        self._check_colors(False)

    def test_pdf_has_the_same_colors(self):
        """wkhtmltopdf knows no custom properties, so the PDF repeats the palette."""
        with file_open('ems/static/src/css/backend/guard_duty_board.css') as sheet:
            screen = re.findall(r'o_guard_board_cover_(\d) { --guard-cover-fill: (#\w+); --guard-cover-color: (#\w+);', sheet.read())
        with file_open('ems/reports/attendance/report_guard_duty_board.xml') as report:
            pdf = re.findall(r'gdb-cover-(\d) { background-color: (#\w+); border-left: 3px solid (#\w+);', report.read())
        self.assertEqual(len(screen), 8)
        self.assertEqual(pdf, screen)
