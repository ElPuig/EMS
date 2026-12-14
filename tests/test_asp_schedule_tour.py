from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import create_role_employee, create_role_user


@tagged('post_install', '-at_install')
class TestAspScheduleTour(HttpCase):
    """Issue #899, browser side: the Secretary builds a staff member's winter and summer hours, who
    reads them on My Profile, and adds a summer period."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ems.summer_period'].search([]).unlink()
        # The real Secretary is a teacher holding the Secretary role.
        cls.secretary = create_role_user(cls, 'asp_schedule_manager', 'test_asp_tour_secretary')
        cls.secretary.groups_id = [(4, cls.env.ref('ems.group_teacher').id),
                                   (4, cls.env.ref('ems.group_secretary').id)]
        create_role_employee(cls, cls.secretary)
        cls.asp = cls.env['hr.employee'].create({'name': 'ASP Schedule Tour Staff', 'employee_type': 'asp'})

    def test_secretary_builds_both_seasons(self):
        self.start_tour(f"/odoo/action-ems.action_asp_kanban/{self.asp.id}",
                        "ems_asp_schedule_secretary", login=self.secretary.login)

        calendar = self.asp.resource_calendar_id
        self.assertEqual(calendar.employee_id, self.asp)
        self.assertEqual(
            sorted((block.schedule_season, block.dayofweek, block.hour_from, block.hour_to)
                   for block in calendar.attendance_ids),
            [('summer', '0', 8.0, 14.0), ('winter', '0', 8.0, 15.0)])

    def test_staff_member_reads_their_schedule(self):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'ASP Schedule Tour Reader', 'login': 'test_asp_tour_reader', 'password': 'test_asp_tour_reader',
            'lang': 'en_US', 'groups_id': [(6, 0, self.env.ref('base.group_user').ids)],
        })
        self.asp.user_id = user
        # Every weekday, so the grid shows a block whatever the day.
        self.asp.ems_apply_asp_schedule([
            {'dayofweek': str(day), 'hour_from': 8.0, 'hour_to': hour_to, 'schedule_season': season}
            for day in range(5) for season, hour_to in (('winter', 15.0), ('summer', 14.0))])

        self.start_tour("/odoo", "ems_asp_schedule_profile", login=user.login)

    def test_staff_member_reads_blocks_that_have_no_type(self):
        """Issue #992: a week saved on a calendar that predates the staff flag has no type on its
        blocks; the grid must show it, as the hours summary above it counts it."""
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'ASP Schedule Tour Untyped', 'login': 'test_asp_tour_untyped', 'password': 'test_asp_tour_untyped',
            'lang': 'en_US', 'groups_id': [(6, 0, self.env.ref('base.group_user').ids)],
        })
        self.asp.user_id = user
        self.asp.ems_apply_asp_schedule([
            {'dayofweek': str(day), 'hour_from': 8.0, 'hour_to': hour_to, 'schedule_season': season}
            for day in range(5) for season, hour_to in (('winter', 15.0), ('summer', 14.0))])
        self.env.cr.execute("UPDATE resource_calendar_attendance SET non_teaching = NULL WHERE calendar_id = %s",
                            [self.asp.resource_calendar_id.id])
        self.env.invalidate_all()

        self.start_tour("/odoo", "ems_asp_schedule_profile", login=user.login)

    def test_secretary_adds_a_summer_period(self):
        self.start_tour("/odoo/action-ems.action_summer_period_list", "ems_summer_period",
                        login=self.secretary.login)

        self.assertEqual(self.env['ems.summer_period'].search([]).mapped('date_to'), [date(2031, 9, 5)])

    def test_secretary_opens_the_schedule_frameworks(self):
        """Configuration > Schedules > Schedule frameworks: one list for both kinds, which opens on
        the staff's templates for the Secretary (a server action deciding by role, which the
        role-smoke crawlers don't open)."""
        Calendar = self.env['resource.calendar']
        Calendar.create({'name': 'ASP Tour Staff Template', 'is_framework': True, 'is_asp_schedule': True,
                         'attendance_ids': []})
        Calendar.create({'name': 'ASP Tour Teacher Framework', 'is_framework': True})

        self.start_tour("/odoo/action-ems.action_server_schedule_frameworks",
                        "ems_schedule_frameworks_secretary", login=self.secretary.login)

        created = Calendar.search([('name', '=', 'ASP Tour New Template')])
        self.assertTrue(created.is_framework and created.is_asp_schedule)
        self.assertEqual(created.get_schedule_season_hours(), {'winter': 37.5, 'summer': 36.0})

    def test_director_ticks_staff_schedule_on_a_new_framework(self):
        """As the developer did by hand: a new framework (prefilled with the teachers' 60 periods)
        ticked as a staff schedule keeps only the staff's standard 37.5-hour week."""
        director = create_role_user(self, 'director', 'test_asp_tour_director')
        create_role_employee(self, director)

        self.start_tour("/odoo/action-ems.action_server_schedule_frameworks",
                        "ems_asp_new_framework_switch", login=director.login)

        template = self.env['resource.calendar'].search([('name', '=', 'ASP Tour Switched Template')])
        self.assertTrue(template.is_asp_schedule)
        self.assertEqual(template.get_schedule_season_hours(), {'winter': 37.5, 'summer': 37.5})
        self.assertEqual(template.full_time_required_hours, 37.5)

    def test_loading_a_template_brings_both_seasons(self):
        """A staff member's Schedule tab, New, a template: its winter and its summer hours are both
        loaded and saved (developer, 2026-12-01)."""
        work = self.env.ref('ems.non_teaching_work')
        self.env['resource.calendar'].create({
            'name': 'ASP Tour Two Seasons Template', 'is_framework': True, 'is_asp_schedule': True,
            'attendance_ids': [(0, 0, {
                'name': work.name, 'dayofweek': str(day), 'hour_from': 8.0, 'hour_to': hour_to,
                'day_period': 'morning', 'non_teaching': work.id, 'schedule_season': season,
            }) for day in range(5) for season, hour_to in (('winter', 15.0), ('summer', 14.0))],
        })

        self.start_tour(f"/odoo/action-ems.action_asp_kanban/{self.asp.id}",
                        "ems_asp_schedule_load_template", login=self.secretary.login)

        self.assertEqual(self.asp.resource_calendar_id.get_schedule_season_hours(), {'winter': 35.0, 'summer': 30.0})
