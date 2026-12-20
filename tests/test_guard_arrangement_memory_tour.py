from datetime import date

from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests import HttpCase, tagged

from .common import (
    create_level_study, create_role_employee, create_role_user, make_working_day, shift_ems_clock,
)


@tagged('post_install', '-at_install')
class TestGuardArrangementMemoryTour(HttpCase):
    """Issue #991 in the browser: the guard duty board's "Changes of the day" tab shows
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
        self.subject = subject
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

    def _swap(self):
        return self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': 8, 'hour_to': 9, 'absent_employee_id': self.absent.id,
            'group_id': self.group.id, 'cover_type': 'arrangement', 'arrangement_type': 'swap',
            'guard_employee_id': self.mover.id, 'vacated_hour_from': 9, 'vacated_hour_to': 10,
        })

    def test_the_board_shows_the_memory_of_the_days_changes(self):
        """A swap in effect: both lessons move, so two arrows."""
        self._swap()
        memory = self.env['ems.arrangement_diagram']._day_memory(self.today)
        self.assertEqual([group['name'] for group in memory['groups']], [self.group.name])
        self.assertEqual(len(memory['groups'][0]['arrows']), 2)
        self.assertEqual(memory['summary']['moves'], 1)
        # Issue #1033: and a guard for a third lesson, and the permission told to the families.
        third = self._teacher('Tour Memory Third', 10, 11, self.subject)
        self._guard(10, 11, third)
        self._teacher('Tour Memory Fourth', 11, 12, self.subject)
        self._notice(self.group, [['early_leave', 11.0]])

        self.start_tour("/odoo", "ems_guard_arrangement_memory", login=self.viewer_user.login)

    def test_the_memory_follows_the_boards_shift_and_areas(self):
        self._swap()
        diagram = self.env['ems.arrangement_diagram']
        self.assertTrue(diagram._day_memory(self.today, 'morning'))
        self.assertFalse(diagram._day_memory(self.today, 'afternoon'))
        # Two areas of this test's own: the group's and another one.
        area, other = self.env['hr.department'].create([
            {'name': f'Tour Memory Area {number}', 'is_top_level': True, 'top_level_area': 'academic'} for number in (1, 2)])
        self.group.study_id.managing_department_id = area
        # A study of each area besides the group's: on a clean database these are the only areas.
        self.env['ems.study'].create([{
            'code': f'TGAMT00{number}', 'acronym': f'TGAM{number}', 'name': f'Tour Memory Study {number}',
            'date': date.today(), 'level_id': self.group.level_id.id, 'managing_department_id': department.id,
        } for number, department in ((2, area), (3, other))])
        self.assertTrue(diagram._day_memory(self.today, 'morning', [area.id]))
        self.assertFalse(diagram._day_memory(self.today, 'morning', [other.id]))
        # Every area checked narrows nothing: a group of no area shows too.
        self.group.study_id.managing_department_id = False
        every = self.env['ems.course']._get_guard_duty_board_area_records().ids
        self.assertFalse(diagram._day_memory(self.today, 'morning', [other.id]))
        self.assertTrue(diagram._day_memory(self.today, 'morning', every))
        # The board's own payload passes its filters on.
        board = self.env['ems.course'].with_user(self.viewer_user).get_guard_duty_board_data(
            str(self.today.weekday()), 'afternoon', day=self.today.isoformat())
        self.assertFalse(board['memory'])

    def test_the_changes_tab_prints_its_drawings(self):
        self._swap()
        course = self.env.company.current_course_id

        def printed(shift):
            return self.env['ir.actions.report'].with_context(
                guard_duty_view='changes', guard_duty_weekday=str(self.today.weekday()), guard_duty_shift=shift,
                guard_duty_date=self.today.isoformat(),
            )._render_qweb_html('ems.report_guard_duty_board', course.ids)[0].decode()

        # Not "no image at all": the page's header carries the company's logo as one.
        self.assertIn('class="gdb-changes-group"', printed('morning'))
        empty = printed('afternoon')
        self.assertNotIn('class="gdb-changes-group"', empty)
        self.assertNotIn('gdb-table', empty.split('</style>')[-1], "only the changes are printed")

    def test_long_texts_of_the_picture_wrap_instead_of_being_cut(self):
        diagram = self.env['ems.arrangement_diagram']
        font = diagram._fonts()['bold']
        text = '08:00 · Operacions administratives de compravenda i tresoreria'
        lines = diagram._wrap(text, font, 276 * 2)
        self.assertEqual(len(lines), 2)
        self.assertEqual(' '.join(lines), text)

    def _notice(self, group, changes, state='sent'):
        return self.env['ems.notice'].with_context(mail_notrack=True).create({
            'subject': 'Tour Memory Notice', 'message': 'x', 'group_ids': [(6, 0, group.ids)],
            'absence_date': self.today, 'absence_group_id': group.id, 'absence_changes': changes,
            'state': state,
        })

    def _guard(self, hour_from=8, hour_to=9, absent=None):
        guard = self.env['hr.employee'].create({'name': 'Tour Memory Guard', 'employee_type': 'teacher'})
        return self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': hour_from, 'hour_to': hour_to, 'absent_employee_id': (absent or self.absent).id,
            'group_id': self.group.id, 'cover_type': 'guard', 'guard_employee_id': guard.id,
        })

    def test_a_group_with_only_a_guard_or_a_permission_is_in_the_memory(self):
        """Issue #1033: no arrangement needed. The assigned guard is a card of the new timetable;
        the lessons before a late entry or from an early leave on (the latest sent notice per side,
        never a draft or a back-to-usual one) are not drawn, and the permission takes the place of
        the first of them - absent in the original timetable, which is why they are empty."""
        diagram = self.env['ems.arrangement_diagram']
        self._teacher('Tour Memory Late', 10, 11, self.subject)
        self._guard(9, 10, self.mover)
        self._notice(self.group, [['late_entry', 9.0]], state='draft')

        def day():
            memory = diagram._day_memory(self.today)
            group, = memory['groups']
            return memory, group, [row['after']['state'] for row in group['rows']]

        _memory, group, states = day()
        self.assertEqual((states, group['arrows']), (['', 'guard', ''], []), "a draft told nobody")

        self._notice(self.group, [['late_entry', 9.0]])
        self._notice(self.group, [['early_leave', 10.0]])
        memory, group, states = day()
        self.assertEqual(states, ['skipped', 'guard', 'skipped'])
        self.assertEqual([row['after']['title'] for row in group['rows']], ['↓ Starts at 09:00', '09:00-10:00 · Tour Memory Subject', '↑ Leaves at 10:00'])
        self.assertEqual([row['before']['state'] for row in group['rows']], ['absent', 'absent', 'absent'])
        self.assertEqual((memory['summary']['permissions'], memory['summary']['guards']), (2, 1))

        self._notice(self.group, [['normal_entry', 0.0]])
        _memory, _group, states = day()
        self.assertEqual(states, ['', 'guard', 'skipped'], "the rectification to the usual timetable replaces the entry")

    def test_a_group_with_only_a_permission_shows_its_day(self):
        """Without a single cover the group's timetable is still there for the permission to sit on."""
        self._notice(self.group, [['late_entry', 9.0]])
        group, = self.env['ems.arrangement_diagram']._day_memory(self.today)['groups']
        self.assertEqual(([row['after']['state'] for row in group['rows']], group['arrows']), (['skipped', ''], []))

    def test_the_permissions_follow_the_boards_shift_and_the_pdf_prints_them(self):
        self._notice(self.group, [['late_entry', 9.0]])
        diagram = self.env['ems.arrangement_diagram']
        self.assertTrue(diagram._day_memory(self.today, 'morning'))
        self.assertFalse(diagram._day_memory(self.today, 'afternoon'))
        images = diagram._day_images(self.today, 'morning')
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0].startswith('data:image/png;base64,'))

    def test_a_day_without_arrangements_has_no_memory(self):
        self.assertFalse(self.env['ems.arrangement_diagram']._day_memory(self.today))

    def test_the_memory_cannot_be_read_by_rpc(self):
        """Only the board's own payload carries it: the model's methods are private."""
        for method in ('_day_memory', '_build_days'):
            with self.assertRaises(AccessError):
                get_public_method(self.env['ems.arrangement_diagram'].with_user(self.viewer_user), method)
