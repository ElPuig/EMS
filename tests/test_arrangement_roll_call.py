import sys
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from odoo.exceptions import ValidationError

from odoo.addons.ems.models.shared.attendance_mixin import EMS_BYPASS_TEMPLATE_LOCK_KEY
from odoo.sql_db import Cursor

from .common import create_role_user, next_student_id, shift_ems_clock
from .test_absence_coverage import AbsenceCoverageCase


class TestArrangementRollCall(AbsenceCoverageCase):
    """Issue #661: the roll-call offers a class at the time an internal arrangement of the guard duty
    board gave it that day, and its session records that time. The clock is at 7:30 of the Monday
    the arrangements are made for: every class is still to come."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.teacher_b_user = create_role_user(cls, 'teacher', 'test_teacher_b_tarc', name='TARC Teacher B')
        cls.teacher_b.user_id = cls.teacher_b_user
        cls.Session = cls.env['ems.attendance_session_header']
        cls.Schedule = cls.env['ems.attendance_schedule']

    def setUp(self):
        super().setUp()
        self.day = shift_ems_clock(self, 7.5, weekdays=[0]).date()

    # Helpers

    def _schedule_class(self, *args, **kwargs):
        calendar = super()._schedule_class(*args, **kwargs)
        self._in_force()
        return calendar

    def _calendar_rows(self, *args):
        super()._calendar_rows(*args)
        self._in_force()

    def _in_force(self):
        """A timetable edited by hand starts counting when it is edited: these ones already did."""
        self.env['ems.attendance_template'].search([('group_ids', 'in', (self.group_a | self.group_b).ids)]).with_context(
            **{EMS_BYPASS_TEMPLATE_LOCK_KEY: True}).write(
                {'start_date': self.day - timedelta(days=60), 'end_date': self.day + timedelta(days=60)})

    def _entries(self, user, key='planned', day=None):
        return self.Session.with_user(user).get_normal_sessions_and_planned(str(day or self.day))[key]

    def _hours(self, user, key='planned', day=None):
        return [(entry['start_time'], entry['end_time']) for entry in self._entries(user, key, day)]

    def _line(self, teacher, hour, group=None):
        """The weekly slot of `teacher` starting at `hour`."""
        return self.Schedule.search([
            ('attendance_template_id.teacher_ids', 'in', teacher.ids), ('weekday', '=', '0'), ('start_time', '=', hour),
            ('attendance_template_id.group_ids', 'in', (group or self.group_a).ids)])

    def _take(self, user, line):
        return self.Session.browse(self.Session.with_user(user).create_scheduled_session(str(self.day), line.id)['id'])

    def _swap(self):
        """teacher_b's 11:00 lesson at 8:00, and teacher_a's 8:00 one at 11:00."""
        self._morning()
        self._absence(self.teacher_a, self.day, hour_from=8, hour_to=9)
        return self._apply(self._plans()[0])[0]

    def _sent_move(self):
        """teacher_b's 11:00 lesson at 10:00, teacher_a away then, the families told."""
        covers, notice_action = self._apply(self._moved_lesson_plan())
        self.Notice.browse(notice_action['res_id']).state = 'scheduled'
        return covers

    def _cover(self, **values):
        return self.Cover.create({
            'date': self.day, 'group_id': self.group_a.id, 'cover_type': 'arrangement', 'arrangement_type': 'move', **values})

    # What is offered

    def test_a_swapped_lesson_is_offered_at_its_new_time(self):
        self._swap()

        self.assertEqual(self._hours(self.teacher_b_user), [(8, 9)])
        self.assertEqual(self._hours(self.teacher_a_user), [(9, 10), (10, 11), (11, 12)], "sorted by the new time")
        entry = self._entries(self.teacher_b_user)[0]
        self.assertEqual((entry['time_range'], entry['moved_from']), ('08:00 - 09:00', '11:00 - 12:00'))
        self.assertIn('08:00 - 09:00', entry['display_name'])
        self.assertNotIn('11:00', entry['display_name'])
        self.assertEqual([bool(entry['moved_from']) for entry in self._entries(self.teacher_a_user)], [False, False, True])

    def test_only_that_day_and_never_the_timetable(self):
        self._swap()

        for day in (self.day - timedelta(days=7), self.day + timedelta(days=7)):
            self.assertEqual(self._hours(self.teacher_b_user, day=day), [(11, 12)])
        self.assertEqual(self._line(self.teacher_b, 11).start_time, 11)

    def test_guard_mode_offers_the_new_time_too(self):
        self._swap()

        planned = self.Session.with_user(self.guard_user).get_guard_planned(str(self.day))
        lines = self._line(self.teacher_a, 8) | self._line(self.teacher_b, 11)
        self.assertEqual({entry['id']: entry['start_time'] for entry in planned if entry['id'] in lines.ids},
                         {self._line(self.teacher_a, 8).id: 11, self._line(self.teacher_b, 11).id: 8})
        self.assertEqual([entry['start_time'] for entry in planned], sorted(entry['start_time'] for entry in planned))

    def test_a_move_counts_once_its_notice_is_sent(self):
        covers, notice_action = self._apply(self._moved_lesson_plan())
        self.assertEqual(self._hours(self.teacher_b_user), [(11, 12)], "still a draft: nothing has changed yet")
        self.assertEqual(self._hours(self.teacher_a_user), [(8, 9), (9, 10), (10, 11)])

        self.Notice.browse(notice_action['res_id']).state = 'scheduled'
        self.assertEqual(self._hours(self.teacher_b_user), [(10, 11)])
        self.assertEqual(self._hours(self.teacher_a_user), [(8, 9), (9, 10)], "the lesson it replaces is not held")

        self.Cover.with_user(self.department_chief).board_release(covers.id)
        self.assertEqual(self._hours(self.teacher_b_user), [(11, 12)], "withdrawn: the usual timetable is back")
        self.assertEqual(self._hours(self.teacher_a_user), [(8, 9), (9, 10), (10, 11)])

    def test_the_replaced_lesson_cannot_be_started(self):
        """A screen loaded before the arrangement still shows it."""
        self._sent_move()
        with self.assertRaises(ValidationError):
            self._take(self.teacher_a_user, self._line(self.teacher_a, 10))

    def test_a_plan_moving_several_lessons(self):
        """A chain: teacher_c's 9:00 lesson fills 8:00, teacher_b's 10:00 one the hour it leaves."""
        self._schedule_class(self.teacher_a, self.group_a, 'TARC A', periods=((8, 9),))
        self._schedule_class(self.teacher_c, self.group_a, 'TARC C', periods=((9, 10),))
        self._schedule_class(self.teacher_b, self.group_a, 'TARC B', periods=((10, 11),))
        self._cover(hour_from=8, hour_to=9, absent_employee_id=self.teacher_a.id, guard_employee_id=self.teacher_c.id,
                    vacated_hour_from=9, vacated_hour_to=10)
        self._cover(hour_from=9, hour_to=10, absent_employee_id=self.teacher_c.id, guard_employee_id=self.teacher_b.id,
                    vacated_hour_from=10, vacated_hour_to=11)

        lessons = self.Cover._get_day_lessons(self.day)

        self.assertEqual(lessons['hours'], {
            self._line(self.teacher_c, 9).id: (8, 9), self._line(self.teacher_b, 10).id: (9, 10),
            self._line(self.teacher_a, 8).id: False})

    def test_a_shared_lesson_replaced_for_one_group_is_still_held(self):
        both = self.group_a | self.group_b
        self._calendar_rows(self.teacher_a, ((8, 9, both),))
        self._schedule_class(self.teacher_b, self.group_a, 'TARC B', periods=((11, 12),))
        values = {'hour_from': 8, 'hour_to': 9, 'absent_employee_id': self.teacher_a.id, 'guard_employee_id': self.teacher_b.id,
                  'vacated_hour_from': 11, 'vacated_hour_to': 12}
        self._cover(**values)

        self.assertEqual(self.Cover._get_day_lessons(self.day)['hours'], {self._line(self.teacher_b, 11).id: (8, 9)})

        self._cover(**{**values, 'group_id': self.group_b.id})
        self.assertIs(self.Cover._get_day_lessons(self.day)['hours'][self._line(self.teacher_a, 8).id], False)

    def test_a_co_teacher_left_on_guard_is_not_offered_it(self):
        self._co_taught_last_lesson((8, 9, self.group_b))
        teacher_c_user = create_role_user(self, 'teacher', 'test_teacher_c_tarc', name='TARC Teacher C')
        self.teacher_c.user_id = teacher_c_user
        self._absence(self.teacher_a, self.day, hour_from=8, hour_to=9)
        plan = next(plan for plan in self._plans() if plan['steps'][0]['kind'] == 'swap')
        covers, _notice_action = self._apply(plan)
        self.assertEqual(covers.stayed_employee_ids, self.teacher_c)

        self.assertEqual(self._hours(self.teacher_b_user), [(8, 9)])
        self.assertEqual(self._hours(teacher_c_user), [(8, 9)], "only their own class with the other group")
        self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        self.assertEqual(self._hours(teacher_c_user, 'sessions'), [])

    def test_the_guard_of_the_hour_left_free_takes_the_replaced_lesson(self):
        """Nobody else gives the absent teacher's class: it is the one lost, held with the guard."""
        self._sent_move()
        self._cover(cover_type='guard', arrangement_type=False, hour_from=11, hour_to=12,
                    absent_employee_id=self.teacher_b.id, guard_employee_id=self.teacher_guard.id)

        entries = self._entries(self.guard_user)
        line = self._line(self.teacher_a, 10)
        self.assertEqual([(entry['id'], entry['start_time'], entry['is_cover']) for entry in entries], [(line.id, 11, True)])
        session = self._take(self.guard_user, line)
        self.assertEqual((session.start_time, session.end_time), (11, 12))
        self.assertEqual([(entry['id'], entry['is_cover']) for entry in self._entries(self.guard_user, 'sessions')],
                         [(session.id, True)])

    # The session

    def test_the_session_records_the_time_it_was_held(self):
        self._swap()
        line = self._line(self.teacher_b, 11)

        session = self._take(self.teacher_b_user, line)

        utils = self.env['ems.datetime_utils']
        self.assertEqual((session.start_time, session.end_time, session.time_range), (8, 9, '08:00 - 09:00'))
        self.assertEqual(utils.format_local_datetime(session.start_date)[-5:], '08:00')
        self.assertEqual(utils.format_local_datetime(session.end_date)[-5:], '09:00')
        self.assertIn('08:00 - 09:00', session.display_name)
        self.assertEqual(session.moved_from, '11:00 - 12:00')
        self.assertEqual(self._hours(self.teacher_b_user), [], "taken: not offered again")
        self.assertEqual(self._entries(self.teacher_b_user, 'sessions')[0]['class_label'], session.class_label)

    def test_a_justification_at_the_new_time_applies(self):
        self._swap()
        student = self.env['res.partner'].create({
            'name': 'TARC Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group_a.id})
        line = self._line(self.teacher_b, 11)
        line.sudo().student_ids = student
        utils = self.env['ems.datetime_utils']
        start, end = (utils.datetime_to_odoo(utils.time_float_to_utc_datetime(self.day, hour)) for hour in (8, 9))
        self.env['ems.attendance_justification'].create({
            'teacher_id': self.teacher_a.id, 'student_ids': [(6, 0, student.ids)], 'start_date': start, 'end_date': end})

        session = self._take(self.teacher_b_user, line)

        self.assertEqual(session.attendance_session_line_ids.status_id, self.env.ref('ems.attendance_status_justified'))

    def test_a_session_taken_ahead_follows_the_arrangement(self):
        """A roll-call started before the arrangement was made: the class is still to come."""
        self._morning()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        self.assertEqual((session.start_time, session.moved_from), (11, False))
        self._absence(self.teacher_a, self.day, hour_from=8, hour_to=9)

        covers, _notice_action = self._apply(self._plans()[0])
        self.assertEqual((session.start_time, session.moved_from), (8, '11:00 - 12:00'))
        self.assertEqual(self._hours(self.teacher_b_user), [])

        self.Cover.with_user(self.department_chief).board_release(covers.id)
        self.assertEqual((session.start_time, session.time_range), (11, '11:00 - 12:00'))

    def test_a_session_waiting_for_the_notice_follows_it(self):
        self._morning()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        self._absence(self.teacher_a, self.day, hour_from=10, hour_to=12)
        _covers, notice_action = self._apply(self._plans()[0])
        self.assertEqual(session.start_time, 11)

        self.Notice.browse(notice_action['res_id']).state = 'scheduled'
        self.assertEqual(session.start_time, 10)

    def test_a_guard_who_takes_a_double_period_continues_it(self):
        """The second hour carries on the first one for whoever took it, its teacher or not."""
        self._morning()
        student = self.env['res.partner'].create({
            'name': 'TARC Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group_a.id})
        lines = self._line(self.teacher_a, 8), self._line(self.teacher_a, 9)
        for line in lines:
            line.sudo().student_ids = student

        first, second = (self._take(self.guard_user, line) for line in lines)

        self.assertEqual(second.with_user(self.guard_user)._previous_period(), first)
        self.assertFalse(first.with_user(self.guard_user)._previous_period())

    def test_a_class_already_held_keeps_its_time(self):
        covers = self._swap()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        shift_ems_clock(self, 10.5, weekdays=[0])

        covers._board_withdraw()

        self.assertEqual(session.start_time, 8, "it was held at 8")
        self.assertEqual(self._hours(self.teacher_b_user), [], "and is not offered again at 11")

    # Volume: nothing may cost more because the centre has more arrangements, classes or courses behind.

    def _busy_day(self, start, count):
        """`count` more groups, each with its first lesson's teacher away, the 11:00 one moved there
        and a guard at 11:00: the most that _get_day_lessons has to work out for a group. Returns
        the lines of the moved lessons."""
        numbers = range(start, start + count)
        groups = self.env['ems.group'].create([{
            'course': 1, 'acronym': f'TARC{number}', 'level_id': self.level.id, 'study_id': self.study.id,
            'space_id': self.space.id, 'shift': 'morning'} for number in numbers])
        teachers = self.env['hr.employee'].create([
            {'name': f'TARC Teacher {number}-{hour}', 'employee_type': 'teacher'} for number in numbers for hour in (8, 11)])
        away, movers = teachers[::2], teachers[1::2]
        lines = self.Schedule
        for hour, line_teachers in ((8, away), (11, movers)):
            templates = self.env['ems.attendance_template'].create([{
                'teacher_ids': [(6, 0, teacher.ids)], 'study_ids': [(6, 0, self.study.ids)], 'subject_id': self.subject.id,
                'group_ids': [(6, 0, group.ids)], 'start_date': self.day - timedelta(days=60),
                'end_date': self.day + timedelta(days=60)} for teacher, group in zip(line_teachers, groups)])
            spaces = self.env['ems.space'].create([{
                'code': f'TARC-{number}-{hour}', 'name': f'TARC Room {number}-{hour}',
                'space_type_id': self.space.space_type_id.id, 'work_location_id': self.space.work_location_id.id}
                for number in numbers])
            lines |= self.Schedule.create([{
                'attendance_template_id': template.id, 'weekday': '0', 'start_time': hour, 'end_time': hour + 1,
                'space_id': space.id} for template, space in zip(templates, spaces)])
        for group, absent, mover in zip(groups, away, movers):
            self._cover(group_id=group.id, hour_from=8, hour_to=9, absent_employee_id=absent.id,
                        guard_employee_id=mover.id, vacated_hour_from=11, vacated_hour_to=12)
            self._cover(group_id=group.id, cover_type='guard', arrangement_type=False, hour_from=11, hour_to=12,
                        absent_employee_id=mover.id, guard_employee_id=self.teacher_guard_2.id)
        return lines.filtered(lambda line: line.start_time == 11)

    def _queries(self, function, *args):
        """How many queries `function` makes with no record in memory (but the registry's own caches
        warm: creating records empties them)."""
        function(*args)
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.cr.sql_log_count
        function(*args)
        self.env.flush_all()
        return self.cr.sql_log_count - before

    @contextmanager
    def _sql(self):
        """The text of every query made meanwhile."""
        queries, execute = [], Cursor.execute

        def spy(cursor, query, params=None, log_exceptions=True):
            queries.append(getattr(query, 'code', query))
            return execute(cursor, query, params, log_exceptions)

        with patch.object(Cursor, 'execute', spy):
            yield queries

    def _python_calls(self, function, *args):
        """How many calls to absence_coverage.py's own functions `function` makes: its work in
        memory, whatever the machine."""
        calls = 0

        def count(frame, event, _arg):
            nonlocal calls
            calls += event == 'call' and frame.f_code.co_filename.endswith('absence_coverage.py')

        previous = sys.getprofile()
        sys.setprofile(count)
        try:
            function(*args)
        finally:
            sys.setprofile(previous)
        return calls

    def test_queries_do_not_grow_with_the_arrangements_of_the_day(self):
        self._sent_move()
        loads = {
            'teacher': lambda: self._entries(self.teacher_b_user),
            'guard': lambda: self.Session.with_user(self.guard_user).get_guard_planned(str(self.day)),
            'day lessons': lambda: self.Cover._get_day_lessons(self.day),
        }
        self._busy_day(0, 2)
        few = {name: self._queries(load) for name, load in loads.items()}

        self._busy_day(2, 18)

        self.assertEqual(len(self.Cover._get_day_lessons(self.day)['hours']), 42)
        # 2 more at most: the groups of the arrangements and the other ones may be read apart or not.
        for name, load in loads.items():
            self.assertLessEqual(self._queries(load), few[name] + 2, name)

    def test_the_work_grows_in_step_with_the_arrangements(self):
        """10 times the arrangements, about 10 times the work, not 100."""
        self._busy_day(0, 3)
        few = self._python_calls(self.Cover._get_day_lessons, self.day)
        self._busy_day(3, 27)
        self.assertLess(self._python_calls(self.Cover._get_day_lessons, self.day), 12 * few)

    def test_a_change_only_reaches_the_roll_calls_of_its_groups(self):
        """However many roll-calls were started ahead, an arrangement neither recomputes nor writes
        on those of other groups."""
        def start(lines):
            return self.Session.create([{
                'date': self.day, 'attendance_schedule_id': line.id, 'mode': 'scheduled',
                'session_teacher_id': line.attendance_template_id.teacher_ids.id} for line in lines])

        covers = self._swap()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        others = start(self._busy_day(0, 1))
        few = self._queries(covers._ems_update_roll_calls)
        others |= start(self._busy_day(1, 10))
        others.flush_recordset()
        self.cr.execute("UPDATE ems_attendance_session_header SET start_time = 5 WHERE id IN %s", [tuple(others.ids)])

        self.assertEqual(self._queries(covers._ems_update_roll_calls), few)
        self.Cover.with_user(self.department_chief).board_release(covers.id)

        self.assertEqual(session.start_time, 11)
        others.invalidate_recordset()
        self.assertEqual(set(others.mapped('start_time')), {5})

    def test_a_roll_call_whose_time_does_not_change_is_not_written(self):
        covers = self._swap()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        self.env.flush_all()
        with self._sql() as queries:
            covers._ems_update_roll_calls()
            self.env.flush_all()
        self.assertFalse([query for query in queries if query.startswith('UPDATE')])
        self.assertEqual(session.start_time, 8)

    def test_many_roll_calls_created_at_once_read_the_arrangements_once(self):
        self._sent_move()
        lines = self._busy_day(0, 6)
        values = [{'date': self.day, 'attendance_schedule_id': line.id, 'mode': 'scheduled',
                   'session_teacher_id': self.teacher_b.id} for line in lines]
        sessions = self.Session.create(values)
        Cover = type(self.Cover)
        with patch.object(Cover, '_get_day_lessons', autospec=True, side_effect=Cover._get_day_lessons) as read:
            sessions.with_user(self.teacher_b_user)._ems_check_roll_call_offered()
        self.assertEqual(read.call_count, 1)

    def test_the_screen_never_goes_through_every_past_roll_call(self):
        """The record rule that lets a teacher read the schedule lines of the sessions they gave
        reads the whole history of sessions, whatever the day: neither loading the screen nor looking
        for the previous period may pay for it, since both only want one day's classes."""
        self._sent_move()
        session = self._take(self.teacher_b_user, self._line(self.teacher_b, 11))
        self.env.flush_all()
        self.env.invalidate_all()
        with self._sql() as queries:
            self._entries(self.teacher_b_user)
            session.with_user(self.teacher_b_user)._previous_period()
        undated = [query for query in queries if 'FROM "ems_attendance_session_header"' in query
                   and '"ems_attendance_session_header"."date"' not in query
                   and '"ems_attendance_session_header"."id" IN' not in query]
        self.assertFalse(undated)
