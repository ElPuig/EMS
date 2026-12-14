# -*- coding: utf-8 -*-
"""Issue #899: the staff's (ASP) winter and summer working schedules."""

from datetime import date, datetime, time
from unittest.mock import patch

import pytz

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from .common import create_role_employee, create_role_user, mock_outgoing_email

# Far enough in the future for no real summer period or public holiday of the working database to
# overlap them. 2031-06-23 is a Monday.
SUMMER_START = date(2031, 6, 23)
SUMMER_END = date(2031, 9, 5)
WINTER_MONDAY = date(2031, 6, 16)
SUMMER_MONDAY = date(2031, 6, 30)


class AspScheduleCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env['ems.summer_period'].search([]).unlink()
        cls.period = cls.env['ems.summer_period'].create({'date_from': SUMMER_START, 'date_to': SUMMER_END})
        cls.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('date_to', '>=', datetime(2031, 1, 1)),
            ('date_from', '<=', datetime(2031, 12, 31))]).unlink()
        cls.work = cls.env.ref('ems.non_teaching_work')
        cls.asp = cls.env['hr.employee'].create({'name': 'Test ASP (Summer)', 'employee_type': 'asp'})
        cls.asp.ems_apply_asp_schedule(cls._week('winter', 8.0, 15.0) + cls._week('summer', 8.0, 14.0))
        cls.calendar = cls.asp.resource_calendar_id

    @classmethod
    def _cell(cls, season, weekday, hour_from, hour_to):
        return {
            'name': 'Working day', 'dayofweek': str(weekday), 'hour_from': hour_from, 'hour_to': hour_to,
            'day_period': 'morning', 'non_teaching': cls.work.id, 'schedule_season': season,
        }

    @classmethod
    def _week(cls, season, hour_from, hour_to):
        return [cls._cell(season, weekday, hour_from, hour_to) for weekday in range(5)]

    def _hours(self, employee, day):
        """(start, end) float hours, company time, of what `employee` is expected to work on `day`."""
        utils = self.env['ems.datetime_utils']
        return [(utils.time_to_float(start.astimezone(utils.current_tz()).time()),
                 utils.time_to_float(end.astimezone(utils.current_tz()).time()))
                for start, end in employee._ems_expected_intervals(day)]


@tagged('post_install', '-at_install')
class TestAspSchedule(AspScheduleCommon):

    def test_saving_the_schedule_creates_a_personal_calendar(self):
        self.assertEqual(self.calendar.employee_id, self.asp)
        self.assertTrue(self.calendar.is_asp_schedule)
        self.assertTrue(self.calendar.has_summer_blocks)
        self.assertFalse(self.calendar.course_id)
        self.assertEqual(len(self.calendar.attendance_ids), 10)

    def test_saving_again_keeps_the_same_calendar(self):
        self.asp.ems_apply_asp_schedule(self._week('winter', 9.0, 14.0))

        self.assertEqual(self.asp.resource_calendar_id, self.calendar)
        self.assertFalse(self.calendar.has_summer_blocks)

    def test_an_own_calendar_not_flagged_as_staff_takes_summer_hours(self):
        # A staff member whose own calendar predates the flag (it was made while they were a
        # teacher, or by another path) must still be able to save summer hours (#993).
        asp = self.env['hr.employee'].create({'name': 'Test ASP Unflagged Calendar', 'employee_type': 'asp'})
        own = self.env['resource.calendar'].create({
            'name': 'Unflagged own calendar', 'employee_id': asp.id, 'attendance_ids': []})
        asp.resource_calendar_id = own
        self.assertFalse(own.is_asp_schedule)

        asp.ems_apply_asp_schedule(self._week('winter', 8.0, 15.0) + self._week('summer', 8.0, 14.0))

        self.assertEqual(asp.resource_calendar_id, own)
        self.assertTrue(own.is_asp_schedule)
        self.assertTrue(own.has_summer_blocks)

    def test_winter_hours_outside_a_summer_period(self):
        self.assertEqual(self._hours(self.asp, WINTER_MONDAY), [(8.0, 15.0)])

    def test_summer_hours_inside_a_summer_period(self):
        self.assertEqual(self._hours(self.asp, SUMMER_MONDAY), [(8.0, 14.0)])

    def test_both_ends_of_the_period_are_summer(self):
        self.assertEqual(self._hours(self.asp, SUMMER_START), [(8.0, 14.0)])
        self.assertEqual(self._hours(self.asp, SUMMER_END), [(8.0, 14.0)])
        self.assertEqual(self._hours(self.asp, date(2031, 6, 20)), [(8.0, 15.0)])
        self.assertEqual(self._hours(self.asp, date(2031, 9, 8)), [(8.0, 15.0)])

    def test_a_range_across_both_seasons(self):
        tz = pytz.timezone(self.env['ems.datetime_utils'].company_tz_name())
        intervals = self.calendar._work_intervals_batch(
            tz.localize(datetime.combine(date(2031, 6, 20), time.min)),
            tz.localize(datetime.combine(SUMMER_START, time.max)))[False]

        self.assertEqual([(start.date(), end.hour) for start, end, _records in intervals],
                         [(date(2031, 6, 20), 15), (SUMMER_START, 14)])

    def test_without_summer_blocks_winter_applies_all_year(self):
        self.asp.ems_apply_asp_schedule(self._week('winter', 8.0, 15.0))

        self.assertEqual(self._hours(self.asp, SUMMER_MONDAY), [(8.0, 15.0)])

    def test_a_new_period_changes_the_hours_without_touching_the_blocks(self):
        self.env['ems.summer_period'].create({'date_from': date(2031, 6, 2), 'date_to': date(2031, 6, 18)})

        self.assertEqual(self._hours(self.asp, WINTER_MONDAY), [(8.0, 14.0)])

    def test_moving_a_period_is_applied_at_once(self):
        self.assertEqual(self._hours(self.asp, SUMMER_MONDAY), [(8.0, 14.0)])
        self.period.date_from = date(2031, 7, 7)

        self.assertEqual(self._hours(self.asp, SUMMER_MONDAY), [(8.0, 15.0)])
        self.period.unlink()
        self.assertEqual(self._hours(self.asp, date(2031, 7, 7)), [(8.0, 15.0)])

    def test_average_hours_per_day_are_the_winter_ones(self):
        self.assertEqual(self.calendar.hours_per_day, 7.0)

    def test_winter_and_summer_blocks_may_share_the_same_hours(self):
        self.calendar.write({'attendance_ids': [(0, 0, self._cell('summer', 0, 15.0, 16.0))]})
        with self.assertRaises(ValidationError):
            self.calendar.write({'attendance_ids': [(0, 0, self._cell('summer', 0, 13.0, 16.0))]})

    def test_periods_cannot_overlap(self):
        with self.assertRaises(ValidationError):
            self.env['ems.summer_period'].create({'date_from': SUMMER_END, 'date_to': date(2031, 9, 20)})

    def test_period_cannot_end_before_it_starts(self):
        with self.assertRaises(Exception):
            self.env['ems.summer_period'].create({'date_from': date(2032, 7, 2), 'date_to': date(2032, 7, 1)})

    def test_period_name_is_its_dates(self):
        self.assertIn('2031', self.period.display_name)

    def test_summer_block_only_on_a_staff_schedule(self):
        teacher = self.env['hr.employee'].create({'name': 'Test Teacher (Summer)', 'employee_type': 'teacher'})
        with self.assertRaises(ValidationError):
            teacher.resource_calendar_id.write({'attendance_ids': [(0, 0, self._cell('summer', 0, 8.0, 9.0))]})

    def test_weekly_hours_by_season(self):
        self.assertEqual(self.calendar.get_schedule_season_hours(), {'winter': 35.0, 'summer': 30.0})

    def test_report_lines_by_season(self):
        winter = self.calendar.get_schedule_report_lines('winter')
        summer = self.calendar.get_schedule_report_lines('summer')

        self.assertEqual([line['time_label'] for line in winter], ['08:00-15:00'])
        self.assertEqual([line['time_label'] for line in summer], ['08:00-14:00'])

    def test_only_day_hours_and_season_are_needed_to_save(self):
        self.asp.ems_apply_asp_schedule([
            {'dayofweek': '0', 'hour_from': 15.0, 'hour_to': 20.0, 'schedule_season': 'winter'}])

        block = self.calendar.attendance_ids
        self.assertEqual((block.non_teaching, block.day_period), (self.work, 'afternoon'))

    def test_a_block_added_from_the_calendar_list_is_a_working_day(self):
        self.calendar.write({'attendance_ids': [(0, 0, {
            'name': 'Extra', 'dayofweek': '0', 'hour_from': 16.0, 'hour_to': 17.0, 'day_period': 'afternoon'})]})

        added = self.calendar.attendance_ids.filtered(lambda block: block.hour_from == 16.0)
        self.assertEqual(added.non_teaching, self.work)

    def _staff_member_with_unflagged_calendar(self):
        """A staff member whose own calendar predates the staff flag (issue #992): the production case
        was one created by the teachers' schedule screen."""
        staff = self.env['hr.employee'].create({'name': 'Test ASP (Legacy Calendar)', 'employee_type': 'asp'})
        calendar = self.env['resource.calendar'].create({
            'name': 'Legacy own calendar', 'employee_id': staff.id, 'attendance_ids': [], 'is_asp_schedule': False})
        staff.resource_calendar_id = calendar
        return staff, calendar

    def test_saving_the_week_flags_an_own_calendar_that_was_not_a_staff_one(self):
        staff, calendar = self._staff_member_with_unflagged_calendar()

        staff.ems_apply_asp_schedule(self._week('winter', 8.0, 15.0))

        self.assertTrue(calendar.is_asp_schedule)
        self.assertEqual(calendar.attendance_ids.non_teaching, self.work)

    def test_a_block_of_a_staff_members_own_calendar_is_a_working_day_even_if_unflagged(self):
        staff, calendar = self._staff_member_with_unflagged_calendar()

        calendar.write({'attendance_ids': [(0, 0, {
            'name': 'Extra', 'dayofweek': '0', 'hour_from': 8.0, 'hour_to': 14.5, 'schedule_season': 'winter'})]})

        self.assertEqual(calendar.attendance_ids.non_teaching, self.work)

    def test_staff_flags_of_the_schedule_tab(self):
        new_asp = self.env['hr.employee'].create({'name': 'Test ASP Without Schedule', 'employee_type': 'asp'})

        self.assertEqual((self.asp.is_asp_staff, self.asp.has_own_schedule), (True, True))
        self.assertEqual((new_asp.is_asp_staff, new_asp.has_own_schedule), (True, False))

    def test_pdf_prints_both_seasons(self):
        html = self.env['ir.actions.report']._render_qweb_html(
            'ems.report_working_schedule', self.asp.ids)[0].decode()

        self.assertIn('Winter:', html)
        self.assertIn('08:00-14:00', html)
        self.assertNotIn('Weekly teaching hours', html)

    def test_staff_blocks_stay_off_the_guard_duty_board(self):
        blocks = self.env.company.current_course_id._get_guard_duty_board_attendance_ids(
            [('calendar_id', '=', self.calendar.id)])

        self.assertFalse(blocks)

    def test_no_teacher_breaks_on_a_staff_schedule(self):
        self.assertFalse(self.asp._get_derived_break_entries())

    def test_whole_day_absence_hours_follow_the_season(self):
        leave = self.env['hr.leave'].new({'employee_id': self.asp.id})
        leave.resource_calendar_id = self.calendar

        self.assertEqual(leave._get_hour_from_to(WINTER_MONDAY, WINTER_MONDAY), (8.0, 15.0))
        self.assertEqual(leave._get_hour_from_to(SUMMER_MONDAY, SUMMER_MONDAY), (8.0, 14.0))

    def test_correction_proposes_the_season_hours(self):
        Correction = self.env['ems.attendance_correction']
        for day, hour in ((WINTER_MONDAY, 15.0), (SUMMER_MONDAY, 14.0)):
            attendance = self.env['hr.attendance'].new(
                {'employee_id': self.asp.id, 'check_in': datetime.combine(day, time(7, 0))})
            self.assertEqual(Correction._schedule_time_for(attendance, 'check_out'), hour)

    def test_auto_check_out_closes_at_the_season_end(self):
        utils = self.env['ems.datetime_utils']
        for day, hour in ((WINTER_MONDAY, 15.0), (SUMMER_MONDAY, 14.0)):
            closing = self.env['hr.attendance']._get_last_working_hour(self.asp, day)
            self.assertEqual(utils.utc_datetime_to_local(pytz.utc.localize(closing)).hour, hour)

    def test_working_now_follows_the_season(self):
        utils = self.env['ems.datetime_utils']
        for day, expected in ((WINTER_MONDAY, True), (SUMMER_MONDAY, False)):
            moment = utils.time_float_to_local_datetime(day, 14.5).astimezone(pytz.utc).replace(tzinfo=None)
            with patch.object(fields.Datetime, 'now', return_value=moment):
                self.assertEqual(self.asp.id in self.asp._get_employee_working_now(), expected)

    def test_template_blocks_are_copied_with_their_season(self):
        cells = self.calendar._ems_schedule_cells()

        self.assertEqual(sorted({cell['schedule_season'] for cell in cells}), ['summer', 'winter'])

    def test_archiving_the_staff_member_archives_the_calendar(self):
        self.asp.action_archive()
        self.assertFalse(self.calendar.active)

        self.asp.action_unarchive()
        self.assertEqual(self._hours(self.asp, SUMMER_MONDAY), [(8.0, 14.0)])


@tagged('post_install', '-at_install')
class TestAspSchedulePermissions(AspScheduleCommon):
    """Who may change the staff's schedules and the summer periods: the Secretary, the Director
    and the administrator (developer, 2026-12-01)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.managers = [
            create_role_user(cls, 'asp_schedule_manager', 'asp_sched_manager'),
            create_role_user(cls, 'director', 'asp_sched_director'),
            create_role_user(cls, 'academic_admin', 'asp_sched_admin'),
        ]
        cls.others = [
            create_role_user(cls, role, f'asp_sched_{role}')
            for role in ('teacher', 'department_chief', 'head_of_studies', 'tac', 'secretary', 'secretary_admin')
        ]
        for user in cls.managers + cls.others:
            create_role_employee(cls, user)
        cls.teacher = cls.env['hr.employee'].create({'name': 'Test Teacher (Perm)', 'employee_type': 'teacher'})

    def test_managers_may_change_a_staff_schedule(self):
        for user in self.managers:
            with self.subTest(user=user.login):
                employee = self.asp.with_user(user)
                self.assertTrue(employee.can_edit_schedule)
                employee.ems_apply_asp_schedule(self._week('winter', 9.0, 14.0))
                self.calendar.with_user(user).attendance_ids[0].hour_to = 13.0

    def test_others_may_not_change_a_staff_schedule(self):
        for user in self.others:
            with self.subTest(user=user.login):
                self.assertFalse(self.asp.with_user(user).can_edit_schedule)
                with self.assertRaises(AccessError):
                    self.asp.with_user(user).ems_apply_asp_schedule(self._week('winter', 9.0, 14.0))
                with self.assertRaises(AccessError):
                    self.calendar.with_user(user).attendance_ids[0].hour_to = 13.0

    def test_secretary_creates_the_first_schedule_of_a_staff_member(self):
        asp = self.env['hr.employee'].create({'name': 'Test New ASP', 'employee_type': 'asp'})

        asp.with_user(self.managers[0]).ems_apply_asp_schedule(self._week('winter', 9.0, 14.0))

        self.assertEqual(asp.resource_calendar_id.employee_id, asp)

    def test_apply_is_only_for_staff(self):
        with self.assertRaises(ValidationError):
            self.teacher.with_user(self.managers[0]).ems_apply_asp_schedule([])

    def test_secretary_does_not_change_a_teacher_schedule(self):
        secretary = self.managers[0]
        with self.assertRaises(AccessError):
            self.teacher.resource_calendar_id.with_user(secretary).write({'name': 'Changed by the secretary'})
        self.assertFalse(self.teacher.with_user(secretary).can_edit_schedule)

    def test_department_chief_still_changes_a_teacher_schedule(self):
        chief = self.others[1]
        self.assertTrue(self.teacher.with_user(chief).can_edit_schedule)
        self.teacher.resource_calendar_id.with_user(chief).write({'attendance_ids': [
            (0, 0, self._cell('winter', 0, 8.0, 9.0))]})

    def test_schedule_form_is_plain_reading_without_write_access(self):
        """The working schedule form offers editing only where the record rules let it save."""
        secretary, chief = self.managers[0], self.others[1]
        teacher_calendar = self.teacher.resource_calendar_id
        self.assertTrue(self.calendar.with_user(secretary).can_edit)
        self.assertFalse(teacher_calendar.with_user(secretary).can_edit)
        self.assertFalse(self.calendar.with_user(chief).can_edit)
        self.assertTrue(teacher_calendar.with_user(chief).can_edit)
        self.assertFalse(self.calendar.with_user(self.others[0]).can_edit)
        # Switching a schedule between staff and teacher: only whoever may save both kinds.
        self.assertFalse(self.calendar.with_user(secretary).can_switch_asp_schedule)
        self.assertFalse(teacher_calendar.with_user(chief).can_switch_asp_schedule)
        self.assertTrue(self.calendar.with_user(self.managers[1]).can_switch_asp_schedule)

    def test_a_new_schedule_form_is_editable_for_who_may_create(self):
        """The form's first onchange of a new record fills it from the defaults without running
        computes: can_edit and can_switch_asp_schedule must come from default_get, or the whole new
        form is locked (found by the developer as administrator)."""
        spec = {'can_edit': {}, 'can_switch_asp_schedule': {}}
        for user, switches in ((self.env.ref('base.user_admin'), True), (self.managers[1], True),
                               (self.managers[0], False), (self.others[2], False)):
            with self.subTest(user=user.login):
                context = self.env['resource.calendar'].with_user(user).action_open_schedule_frameworks()['context']
                values = self.env['resource.calendar'].with_user(user).with_context(**context).onchange(
                    {}, [], spec)['value']
                self.assertTrue(values['can_edit'])
                self.assertEqual(values['can_switch_asp_schedule'], switches)

    def test_who_is_not_a_teacher_never_lands_on_the_roll_call(self):
        """Every new account's home is the roll call, which only teachers can open: a staff member
        lands on Discuss, the Erasmus+ team on its calls, a teacher keeps it, and a home chosen on
        purpose is never changed."""
        roll_call = self.env['ir.actions.actions'].browse(self.env.ref('ems.action_attendance_passlist').id)
        staff = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Home Staff', 'login': 'test_home_staff',
            'groups_id': [(6, 0, self.env.ref('base.group_user').ids)], 'action_id': roll_call.id,
        })
        erasmus = create_role_user(self, 'erasmus', 'test_home_erasmus')
        teacher = create_role_user(self, 'teacher', 'test_home_teacher')
        (erasmus | teacher).action_id = roll_call
        Http = self.env['ir.http']
        self.assertEqual(Http._ems_home_action(staff), self.env.ref('mail.action_discuss').id)
        self.assertEqual(Http._ems_home_action(erasmus), self.env.ref('ems.action_erasmus_call').id)
        self.assertIsNone(Http._ems_home_action(teacher))
        staff.action_id = self.env['ir.actions.actions'].browse(self.env.ref('ems.action_summer_period_list').id)
        self.assertIsNone(Http._ems_home_action(staff))

    def test_secretary_creates_a_staff_template(self):
        """Configuration > Schedules > Schedule frameworks opens on the staff's templates for the
        Secretary, and what they create there is a staff template."""
        secretary = self.managers[0]
        action = self.env['resource.calendar'].with_user(secretary).action_open_schedule_frameworks()
        self.assertTrue(action['context'].get('search_default_staff_schedules'))
        template = self.env['resource.calendar'].with_user(secretary).with_context(**action['context']).create({
            'name': 'Test ASP Template', 'attendance_ids': [(0, 0, self._cell('summer', 0, 16.0, 17.0))],
        })

        self.assertTrue(template.is_asp_schedule and template.is_framework)
        self.assertIn(template, self.env['resource.calendar'].search(safe_eval(action['domain'])))

    def test_schedule_frameworks_open_on_what_each_role_works_with(self):
        """Every other role starts on the teachers' frameworks; whoever changes both kinds sees all."""
        Calendar = self.env['resource.calendar']
        for user in self.others:
            with self.subTest(user=user.login):
                context = Calendar.with_user(user).action_open_schedule_frameworks()['context']
                self.assertTrue(context.get('search_default_teacher_schedules'))
                self.assertNotIn('default_is_asp_schedule', context)
        for user in self.managers[1:]:
            with self.subTest(user=user.login):
                context = Calendar.with_user(user).action_open_schedule_frameworks()['context']
                self.assertFalse([key for key in context if key.startswith('search_default_')])

    def test_a_new_staff_template_starts_from_the_standard_week(self):
        """37.5 hours, 8:00-15:30 Monday to Friday, the same in winter and summer (developer, 2026-12-01)."""
        context = self.env['resource.calendar'].with_user(self.managers[0]).action_open_schedule_frameworks()['context']
        template = self.env['resource.calendar'].with_user(self.managers[0]).with_context(**context).create(
            {'name': 'Test Standard ASP Template'})

        self._assert_standard_week(template)

    def test_ticking_staff_schedule_on_a_new_framework_swaps_the_week(self):
        """Created as a teachers' framework (prefilled with the company's periods) and then ticked as a
        staff schedule, it takes the staff's standard week; unticked again, the periods come back."""
        director = self.managers[1]
        Calendar = self.env['resource.calendar'].with_user(director).with_context(
            **self.env['resource.calendar'].with_user(director).action_open_schedule_frameworks()['context'])
        form = Form(Calendar)
        teacher_blocks = len(form.attendance_ids)
        form.name = 'Test Switched Template'
        form.schedule_audience = 'staff'
        template = form.save()

        self._assert_standard_week(template)
        with Form(Calendar) as other:
            other.name = 'Test Switched Back'
            other.schedule_audience = 'staff'
            other.schedule_audience = 'teachers'
            self.assertEqual(len(other.attendance_ids), teacher_blocks)

    def _assert_standard_week(self, calendar):
        self.assertEqual(calendar.full_time_required_hours, 37.5)
        self.assertEqual(
            sorted((block.dayofweek, block.hour_from, block.hour_to, block.schedule_season)
                   for block in calendar.attendance_ids),
            sorted((str(day), 8.0, 15.5, season) for day in range(5) for season in ('summer', 'winter')))
        self.assertEqual(calendar.get_schedule_season_hours(), {'winter': 37.5, 'summer': 37.5})

    def test_summer_periods_are_changed_by_managers_only(self):
        for index, user in enumerate(self.managers):
            with self.subTest(user=user.login):
                period = self.env['ems.summer_period'].with_user(user).create(
                    {'date_from': date(2040 + index, 7, 1), 'date_to': date(2040 + index, 7, 31)})
                period.unlink()
        for user in self.others:
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.period.with_user(user).write({'date_to': SUMMER_END})

    def test_secretary_administrator_renames_and_archives_a_staff_member(self):
        """The calendar follows the employee even for whoever may not edit the schedule itself."""
        secretary_admin = self.others[5]
        self.asp.with_user(secretary_admin).write({'name': 'Renamed ASP'})
        self.assertEqual(self.calendar.name, 'Renamed ASP')
        self.asp.with_user(secretary_admin).action_archive()
        self.assertFalse(self.calendar.active)

    def test_staff_member_reads_their_own_schedule_in_their_profile(self):
        user = create_role_user(self, 'settings', 'asp_sched_plain')
        user.groups_id = [(6, 0, [self.env.ref('base.group_user').id])]
        self.asp.user_id = user

        profile = user.with_user(user)

        self.assertTrue(profile.can_view_schedule)
        self.assertFalse(profile.can_edit_schedule)
        self.assertEqual(len(profile.schedule_attendance_ids), 10)
        self.assertEqual(profile.schedule_attendance_ids.mapped('non_teaching.name'), [self.work.name])

    def test_secretary_role_grants_and_takes_away_the_manager_group(self):
        employee = self.others[0].employee_id
        role = self.env.ref('ems.role_secretary')
        role.sudo().with_context(ems_syncing_roles=True).write({'employee_ids': [(5, 0, 0)]})

        employee.with_context(ems_syncing_roles=True).write({'role_ids': [(4, role.id)]})

        self.assertTrue(self.others[0].has_group('ems.group_asp_schedule_manager'))
        self.assertTrue(self.others[0].has_group('ems.group_secretary'))
        employee.with_context(ems_syncing_roles=True).write({'role_ids': [(3, role.id)]})
        self.assertFalse(self.others[0].has_group('ems.group_asp_schedule_manager'))
        self.assertFalse(self.others[0].has_group('ems.group_secretary'))
