from datetime import timedelta
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.ems.models.attendance.uncovered_duty import MAX_LISTED
from .common import create_role_employee, create_role_user, make_working_day, shift_ems_clock
from .test_guard_duty_board import GuardDutyBoardCase


class UncoveredDutyCase(GuardDutyBoardCase):
    """An area of a Deputy Head of Studies and one of a Head of Studies, each with a department and its
    chiefs, on a Monday at 10:00. Shared with the screenshots (test_docs_screenshots_uncovered_duty.py)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Monday 10:00: a school day followed by another one.
        cls.today = shift_ems_clock(cls, weekdays=(0,)).date()
        cls.tomorrow = cls.today + timedelta(days=1)
        make_working_day(cls, cls.today, until=cls.tomorrow)
        cls.Warning = cls.env['ems.uncovered_duty_warning']
        # The database's own absences would warn its own people.
        cls.env.cr.execute("UPDATE hr_leave SET state = 'refuse' WHERE request_date_to >= %s", [cls.today])
        cls.env.invalidate_all()
        cls.env['ems.absence_pending'].sudo().search([]).unlink()
        cls.env['ems.absence_cover'].search([('date', '>=', cls.today)]).unlink()

        # Posts only one person holds, taken in this database.
        posts = cls.env.ref('ems.role_hos') | cls.env.ref('ems.role_dhos') | cls.env.ref('ems.role_director')
        posts.sudo().with_context(ems_syncing_roles=True).write({'employee_ids': [(5, 0, 0)]})

        def staff(role, name):
            user = create_role_user(cls, role, f'test_uncovered_{name}', email=f'{name}@example.com', lang='en_US',
                                    notification_type='inbox')
            return create_role_employee(cls, user, name=f'TUD {name}')

        cls.deputy = staff('head_of_studies', 'deputy')
        cls.chief = staff('department_chief', 'chief')
        cls.seminar = staff('department_chief', 'seminar')
        cls.head = staff('head_of_studies', 'head')
        cls.other_chief = staff('department_chief', 'other_chief')
        cls.director = staff('director', 'director')
        cls.env.company.director_id = cls.director
        cls.area.write({'manager_id': cls.deputy.id, 'top_level_role': 'dhos'})
        cls.area2.write({'manager_id': cls.head.id, 'top_level_role': 'hos'})
        Department = cls.env['hr.department']
        cls.department = Department.create({'name': 'TUD Department', 'parent_id': cls.area.id,
                                            'manager_id': cls.chief.id, 'seminar_chief_id': cls.seminar.id})
        cls.department2 = Department.create({'name': 'TUD Department 2', 'parent_id': cls.area2.id,
                                             'manager_id': cls.other_chief.id})
        (cls.teacher_a | cls.teacher_guard).department_id = cls.department
        cls.teacher_c.department_id = cls.department2
        cls._set_areas(cls)

    def _run(self):
        """The scheduled action, at the shifted time. Returns {user: messages they got}."""
        last = self.env['mail.message'].sudo().search([], order='id desc', limit=1).id
        self.Warning._cron_ems_uncovered_duties()
        messages = self.env['mail.message'].sudo().search([('id', '>', last), ('message_type', '=', 'user_notification')])
        return {user: messages.filtered(lambda message, user=user: user.partner_id in message.notified_partner_ids)
                for user in messages.notified_partner_ids.user_ids}

    def _notices(self):
        return self.env['ems.info_notice'].sudo().search([('res_model', '=', 'hr.employee.public'), ('sent_date', '=', False)])

    def _users(self, *employees):
        return self.env['hr.employee'].union(*employees).user_id

    def _class_today(self, periods=((11, 12),)):
        self._schedule_class(self.teacher_a, self.group_a, 'TUD Calendar A', periods=periods)
        return self._absence(self.teacher_a, self.today)

    def _cover(self, day=None, hour_from=11, hour_to=12):
        return self.env['ems.absence_cover'].create({
            'date': day or self.today, 'hour_from': hour_from, 'hour_to': hour_to, 'absent_employee_id': self.teacher_a.id,
            'group_id': self.group_a.id, 'guard_employee_id': self.teacher_guard.id})


@tagged('post_install', '-at_install')
class TestUncoveredDuty(UncoveredDutyCase):
    """Issue #1030: whoever each area chose is told about the classes and guard duties nobody
    covers: today's at once, the next school day's in the daily summary, each one once."""

    # Who

    def test_an_area_starts_with_its_managers_position(self):
        self.assertTrue(self.area.ems_uncovered_warn_manager and self.area.ems_uncovered_warn_chiefs, 'Deputy: with the chiefs')
        self.assertTrue(self.area2.ems_uncovered_warn_manager)
        self.assertFalse(self.area2.ems_uncovered_warn_chiefs, 'Head of Studies: alone')
        self.assertFalse(self.department.ems_uncovered_warn_manager or self.department.ems_uncovered_warn_chiefs)

    def test_recipients_follow_the_teachers_own_chain(self):
        self.assertEqual(self.teacher_a._ems_uncovered_duty_users(), self._users(self.deputy, self.chief, self.seminar))
        self.assertEqual(self.teacher_c._ems_uncovered_duty_users(), self.head.user_id)
        self.area.ems_uncovered_warn_manager = False
        self.assertEqual(self.teacher_a._ems_uncovered_duty_users(), self._users(self.chief, self.seminar))
        self.area.ems_uncovered_warn_chiefs = False
        self.assertFalse(self.teacher_a._ems_uncovered_duty_users(), 'the area is switched off')

    def test_recipients_when_the_absent_one_would_be_told(self):
        self.chief.department_id = self.department
        self.assertEqual(self.chief._ems_uncovered_duty_users(), self._users(self.deputy, self.seminar))
        self.head.department_id = self.area2
        self.assertEqual(self.head._ems_uncovered_duty_users(), self.director.user_id, 'nobody else is left in their area')

    def test_recipients_with_the_management_transferred(self):
        self.teacher_a.transferred_area_id = self.area2
        self.assertEqual(self.teacher_a._ems_uncovered_duty_users(), self.head.user_id)

    def test_a_user_who_cannot_open_the_board_is_not_told(self):
        self.seminar.user_id.groups_id = [(6, 0, self.env.ref('base.group_user').ids)]
        self.assertEqual(self.teacher_a._ems_uncovered_duty_users(), self._users(self.deputy, self.chief))

    # Today

    def test_today_is_told_at_once_and_only_once(self):
        self._class_today(periods=((11, 12), (12, 13)))
        told = self._run()
        self.assertEqual(set(told), set(self._users(self.deputy, self.chief, self.seminar)))
        message = told[self.chief.user_id]
        self.assertEqual(len(message), 1, 'both classes in one message')
        self.assertIn('2 classes or guard duties', message.subject)
        self.assertIn('11:00-12:00: %s, TGDB, %s' % (self.group_a.name, self.space.display_name), message.body)
        self.assertIn(self.teacher_a.name, message.body)
        self.assertIn(f'action_guard_duty_board?date={self.today}&amp;shift=morning', message.body)
        self.assertFalse(self._notices(), 'nothing waits for the summary')
        self.assertFalse(self._run(), 'never twice')

    def test_covered_or_past_is_not_told(self):
        self._class_today(periods=((8, 9), (11, 12)))
        self._cover()
        self.assertFalse(self._run(), 'one is over, the other covered')

    def test_a_part_left_uncovered(self):
        self._class_today()
        self._cover(hour_to=11.5)
        message = self._run()[self.chief.user_id]
        self.assertIn('11:30-12:00', message.subject)

    def test_the_part_left_is_already_over(self):
        self._class_today()
        self._cover(hour_from=11.5)
        with patch.object(type(self.course), '_board_day_hour', lambda self, day: 11.6):
            self.assertFalse(self._run(), '11:00-11:30 has already gone by')

    def test_uncovered_again_is_told_again(self):
        self._class_today()
        cover = self._cover()
        self.assertFalse(self._run())
        cover.state = 'released'
        self.assertTrue(self._run())
        cover = self._cover()
        self.assertFalse(self._run())
        self.assertFalse(self.Warning.search([]), 'it is covered: nothing is remembered')
        cover.state = 'released'
        self.assertTrue(self._run())

    def test_a_guard_duty_that_is_not_regular(self):
        """A WC guard needs somebody; a regular guard who is away is only one fewer to send."""
        for guard, told in ((self.non_teaching_guard_wc, True), (self.non_teaching_guard, False)):
            with self.subTest(guard=guard.name):
                self._new_calendar(self.teacher_a, f'TUD {guard.code}').apply_schedule_changes([{
                    'dayofweek': '0', 'hour_from': 11, 'hour_to': 12, 'day_period': 'morning', 'non_teaching': guard.id, 'name': 'Guard'}], [])
                leave = self._absence(self.teacher_a, self.today)
                messages = self._run()
                self.assertEqual(bool(messages), told)
                if told:
                    self.assertIn(guard.name, messages[self.chief.user_id].subject)
                leave.sudo().action_refuse()

    def test_a_teacher_not_checked_in_is_not_told(self):
        """They may well be in class: the board shows it, nobody is written to."""
        self._schedule_class(self.teacher_a, self.group_a, 'TUD Calendar A', periods=((9.5, 10.5),))
        rows = self.course.get_guard_duty_board_lines('0', 'morning', day=self.today)['lines']
        self.assertIn('unchecked', [row['state'] for line in rows for row in line['absences'] if row['teacher'] == self.teacher_a])
        self.assertFalse(self._run())

    def test_co_taught_class_is_not_told(self):
        self._class_today()
        self._schedule_class(self.teacher_b, self.group_a, 'TUD Calendar B', periods=((11, 12),))
        self.assertFalse(self._run(), 'a co-teacher is in the class, checked in or not')

    def test_nothing_on_a_public_holiday(self):
        self._class_today()
        utils = self.env['ems.datetime_utils']
        self.env['resource.calendar.leaves'].create({
            'name': 'TUD Holiday', 'date_from': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(self.today, 0.0)),
            'date_to': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(self.today, 23.0))})
        self.assertFalse(self._run())

    def test_not_before_the_first_hour(self):
        self._class_today()
        with patch.object(type(self.course), '_board_day_hour', lambda self, day: 6.5):
            self.assertFalse(self._run())
        self.assertTrue(self._run())

    def test_a_failure_with_one_person_does_not_stop_the_rest(self):
        self._class_today()
        warn_now = type(self.Warning)._ems_warn_now

        def broken(model, user, *args):
            if user == self.chief.user_id:
                raise ValueError("TUD")
            return warn_now(model, user, *args)

        with patch.object(type(self.Warning), '_ems_warn_now', broken), \
                self.assertLogs('odoo.addons.ems.models.attendance.uncovered_duty', 'ERROR'):
            self.assertEqual(set(self._run()), set(self._users(self.deputy, self.seminar)))
        self.assertEqual(set(self._run()), {self.chief.user_id}, 'told on the next run')

    # The next school day

    def _class_tomorrow(self):
        self._schedule_class(self.teacher_a, self.group_a, 'TUD Calendar A', periods=((11, 12),), dayofweek='1')
        return self._absence(self.teacher_a, self.tomorrow)

    def test_the_next_day_waits_for_the_summary(self):
        self._class_tomorrow()
        self.assertFalse(self._run())
        notices = self._notices()
        self.assertEqual(notices.user_id, self._users(self.deputy, self.chief, self.seminar))
        self.assertEqual(notices.mapped('res_id'), [self.teacher_a.id] * 3)
        self.assertIn('11:00-12:00: %s' % self.group_a.name, notices[0].body)
        self._run()
        self.assertEqual(self._notices(), notices, 'never twice')
        self.assertIn('not covered yet:', self.chief.user_id._ems_daily_summary_content()['body'])

    def test_the_next_day_covered_before_the_summary(self):
        self._class_tomorrow()
        self._run()
        self._cover(day=self.tomorrow)
        self._run()
        self.assertFalse(self._notices(), 'taken back')

    def test_the_day_comes_before_the_summary_took_it(self):
        """The chief already read it in their summary and is not told again; the others are, at once."""
        self._class_today()
        duty = self.course._get_uncovered_duties(self.today)[0]
        self.Warning._ems_queue_warnings({
            (user, duty['teacher'], self.today): [(self.Warning._ems_warning_vals(user, self.today, duty), duty, self.Warning)]
            for user in self._users(self.deputy, self.chief, self.seminar)}, self.Warning)
        self._notices().filtered(lambda notice: notice.user_id == self.chief.user_id).sent_date = self.today
        self.assertEqual(set(self._run()), set(self._users(self.deputy, self.seminar)))
        self.assertFalse(self._notices())
        self.assertFalse(self._run())

    def test_the_next_school_day_skips_weekends_and_holidays(self):
        friday = self.today + timedelta(days=4)
        monday = self.today + timedelta(days=7)
        make_working_day(self, friday, until=monday + timedelta(days=1))
        self.assertEqual(self.Warning._ems_next_school_day(friday), monday)
        utils = self.env['ems.datetime_utils']
        self.env['resource.calendar.leaves'].create({
            'name': 'TUD Holiday', 'date_from': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(monday, 0.0)),
            'date_to': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(monday, 23.0))})
        self.assertEqual(self.Warning._ems_next_school_day(friday), monday + timedelta(days=1))

    def _chief_notice(self):
        return self._notices().filtered(lambda notice: notice.user_id == self.chief.user_id)

    def test_one_notice_per_absent_teacher_kept_up_to_date(self):
        self._schedule_class(self.teacher_a, self.group_a, 'TUD Calendar A', periods=((9, 10), (11, 12)), dayofweek='1')
        leave = self._absence(self.teacher_a, self.tomorrow, hour_from=8, hour_to=10)
        self._run()
        notice = self._chief_notice()
        self.assertIn('09:00-10:00', notice.body)
        self.assertNotIn('11:00-12:00', notice.body)
        self._absence(self.teacher_a, self.tomorrow, hour_from=10.5, hour_to=13)
        self._run()
        self.assertEqual(self._chief_notice(), notice, 'one more class, the same notice')
        self.assertIn('09:00-10:00', notice.body)
        self.assertIn('11:00-12:00', notice.body)
        self._cover(day=self.tomorrow, hour_from=9, hour_to=10)
        self._run()
        self.assertEqual(self._chief_notice(), notice)
        self.assertNotIn('09:00-10:00', notice.body, 'covered')
        self.assertIn('11:00-12:00', notice.body)
        notice.sent_date = self.today
        leave.sudo().action_refuse()
        self.env['ems.absence_cover'].search([('date', '=', self.tomorrow)]).state = 'released'
        self._absence(self.teacher_a, self.tomorrow, hour_from=8, hour_to=10)
        self._run()
        told_later = self._chief_notice()
        self.assertIn('09:00-10:00', told_later.body)
        self.assertNotIn('11:00-12:00', told_later.body, 'they read that one already')

    # Many teachers away

    def _teachers_with_classes(self, count, hours=(11,), days=('0',)):
        """`count` teachers of the Deputy's area, each with a class of a group of their own at each hour."""
        teachers = self.env['hr.employee'].create([
            {'name': f'TUD Many {i}', 'employee_type': 'teacher', 'department_id': self.department.id} for i in range(count)])
        for i, teacher in enumerate(teachers):
            room = self.space.copy({'code': f'TUDM{i}', 'name': f'TUD Room {i}'})
            group = self.env['ems.group'].create({
                'course': 1, 'acronym': f'TUDM{i}', 'level_id': self.level.id, 'study_id': self.study.id,
                'space_id': room.id, 'shift': 'morning'})
            self._new_calendar(teacher, f'TUD Many {i}').apply_schedule_changes([{
                'dayofweek': day, 'hour_from': hour, 'hour_to': hour + 1, 'day_period': 'morning',
                'subject_id': self.subject.id, 'group_ids': [group.id], 'name': 'TUD'} for day in days for hour in hours], [])
        return teachers

    def _queries(self, call):
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        call()
        self.env.flush_all()
        return self.env.cr.sql_log_count - before

    def test_queries_do_not_grow_with_the_absences(self):
        """The worst day, dozens of teachers away, asks the database as much as one with a few."""
        teachers = self._teachers_with_classes(16, days=('0', '1'))
        Cover = self.env['ems.absence_cover']

        def measure(absent):
            queries = {'first run': self._queries(self.Warning._cron_ems_uncovered_duties)}
            self.assertEqual(len(self.Warning.search([('absent_employee_id', 'in', absent.ids)])), len(absent) * 2 * 3)
            queries['nothing new'] = self._queries(self.Warning._cron_ems_uncovered_duties)
            self._triggers().unlink()
            for teacher in absent:
                for day in (self.today, self.tomorrow):
                    Cover.create({'date': day, 'hour_from': 11, 'hour_to': 12, 'absent_employee_id': teacher.id,
                                  'group_id': teacher.resource_calendar_id.attendance_ids.group_ids.id,
                                  'guard_employee_id': self.teacher_guard.id})
            self.assertEqual(len(self._triggers()), 1, 'one check for all the changes')
            queries['all covered'] = self._queries(self.Warning._cron_ems_uncovered_duties)
            self.assertFalse(self.Warning.search([('absent_employee_id', 'in', absent.ids)]))
            queries['the board, all covered'] = self._queries(
                lambda: self.course.get_guard_duty_board_data('0', 'morning', day=str(self.today)))
            Cover.search([('date', '>=', self.today)]).unlink()
            return queries

        for teacher in teachers[:2]:
            self._absence(teacher, self.today)
            self._absence(teacher, self.tomorrow)
        measure(teachers[:2])  # whatever is only read the first time
        few = measure(teachers[:2])
        for teacher in teachers[2:]:
            self._absence(teacher, self.today)
            self._absence(teacher, self.tomorrow)
        many = measure(teachers)
        for step, queries in few.items():
            with self.subTest(step=step):
                self.assertLess(many[step], queries + len(teachers) - 2, f'{few} with 2 teachers away, {many} with {len(teachers)}')

    def test_dozens_of_gaps_are_one_readable_message(self):
        teachers = self._teachers_with_classes(MAX_LISTED // 2 + 2, hours=(12, 11))
        for teacher in teachers:
            self._absence(teacher, self.today)
        message = self._run()[self.chief.user_id]
        self.assertEqual(len(message), 1)
        self.assertIn(f'{MAX_LISTED + 4} classes or guard duties', message.subject)
        self.assertEqual(message.body.count('<li>'), MAX_LISTED + 1)
        self.assertEqual(message.body.count('11:00-12:00'), len(teachers), 'the soonest first')
        self.assertIn('... and 4 more, on the guard schedule', message.body)
        self.assertFalse(self._run(), 'those left out of the list are not told later either')

    # When it is checked

    def _triggers(self):
        return self.env['ir.cron.trigger'].sudo().search([('cron_id', '=', self.env.ref('ems.ir_cron_uncovered_duties').id)])

    def test_a_change_on_the_board_asks_for_a_check(self):
        self._triggers().unlink()
        leave = self._class_today()
        self.assertEqual(len(self._triggers()), 1, 'one check for any number of changes')
        self._triggers().unlink()
        leave.sudo().action_refuse()
        self.assertEqual(len(self._triggers()), 1)
        self._triggers().unlink()
        self._cover(day=self.today - timedelta(days=7))
        self.env['hr.attendance'].create({'employee_id': self.teacher_b.id, 'check_in': '2026-11-02 08:00:00',
                                          'check_out': '2026-11-02 09:00:00'})
        self.assertFalse(self._triggers(), 'a day already over and a check-in change nothing')

    # Settings

    def test_settings_choose_who_is_told_in_each_area(self):
        settings_admin = create_role_user(self, 'settings_admin', 'test_uncovered_settings_admin')
        wizard = self.env['ems.uncovered_duty_settings'].with_user(settings_admin).create({})
        line = wizard.line_ids.filtered(lambda line: line.area_id == self.area)
        self.assertEqual((line.manager_id, line.ems_uncovered_warn_manager, line.ems_uncovered_warn_chiefs), (self.deputy, True, True))
        line.ems_uncovered_warn_chiefs = False
        wizard.action_save()
        self.assertEqual((self.area.ems_uncovered_warn_manager, self.area.ems_uncovered_warn_chiefs), (True, False))
        self.assertFalse(self.area2.ems_uncovered_warn_chiefs)

    def test_settings_are_the_administrators_alone(self):
        wizard = self.env['ems.uncovered_duty_settings'].create({})
        for employee in (self.deputy, self.director):
            self.env.invalidate_all()
            with self.assertRaises(AccessError):
                wizard.with_user(employee.user_id).action_save()
            with self.assertRaises(AccessError):
                self.env['ems.uncovered_duty_settings'].with_user(employee.user_id).create({})
            with self.assertRaises(AccessError):
                self.area.with_user(employee.user_id).write({'ems_uncovered_warn_chiefs': False})
