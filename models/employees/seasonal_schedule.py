# -*- coding: utf-8 -*-
"""Issue #899: winter and summer working schedules of the staff (ASP). A block says which season it
belongs to, never its dates: summer is every day inside an ems.summer_period, winter every other day.
A calendar without summer blocks keeps its winter ones all year, and goes through Odoo's own
computation untouched. See docs/en/developers/employees/working_schedule.md."""

from datetime import datetime, time, timedelta

from pytz import timezone

from odoo import _, api, Command, fields, models
from odoo.addons.resource.models.utils import Intervals
from odoo.exceptions import AccessError, ValidationError
from odoo.osv import expression

from .employee import DAY_PERIOD_SPLIT_HOUR, WEEKDAYS

SEASONS = [('winter', 'Winter'), ('summer', 'Summer')]
SCHEDULE_AUDIENCES = [('teachers', 'Teaching staff'), ('staff', 'Administration and services staff')]
# The staff's standard week (developer, 2026-12-01): 37.5 hours, 8:00-15:30 Monday to Friday, which
# a new staff template or schedule starts from.
STAFF_DEFAULT_HOURS = (8.0, 15.5)
STAFF_FULL_TIME_HOURS = 37.5


class EmsAspScheduleUsers(models.Model):
    _inherit = 'res.users'

    def _ems_manages_asp_schedules(self):
        """Who may change the staff's schedules and the summer periods: the Secretary, the Director
        and the administrator. Also read by the record rules (security/rules/employees.xml)."""
        self.ensure_one()
        return any(self.has_group(group) for group in (
            'ems.group_asp_schedule_manager', 'ems.group_director', 'base.group_system'))

    def _ems_edits_teacher_schedules(self):
        """Who may change calendars other than the staff's, as their access rights already said (the
        record rules' other half)."""
        self.ensure_one()
        return any(self.has_group(group) for group in (
            'ems.group_department_chief', 'ems.group_head_of_studies', 'ems.group_tac', 'base.group_system'))


class EmsSeasonalCalendar(models.Model):
    # can_edit: the form is plain reading for whoever the staff-schedule record rules won't let
    # save it (the same generic check the quality forms use).
    _name = 'resource.calendar'
    _inherit = ['resource.calendar', 'ems.quality.can.edit']

    is_asp_schedule = fields.Boolean(
        string="Staff schedule",
        help="A schedule or schedule template of the administration and services staff, with winter "
             "and summer hours.")
    # What the form shows instead of the flag: who the schedule is for, as a choice.
    schedule_audience = fields.Selection(
        selection=SCHEDULE_AUDIENCES, string="Applies to", compute='_compute_schedule_audience',
        inverse='_inverse_schedule_audience')
    # The staff's blocks shown in two tabs, one per season: a line added through one gets its season
    # from the field's context (the ORM applies it to its own creates too).
    winter_attendance_ids = fields.One2many(
        'resource.calendar.attendance', 'calendar_id', string="Winter", domain=[('schedule_season', '=', 'winter')],
        context={'default_schedule_season': 'winter'})
    summer_attendance_ids = fields.One2many(
        'resource.calendar.attendance', 'calendar_id', string="Summer", domain=[('schedule_season', '=', 'summer')],
        context={'default_schedule_season': 'summer'})
    full_time_required_hours = fields.Float(string="Full-time hours")
    has_summer_blocks = fields.Boolean(string="Has summer hours", compute='_compute_has_summer_blocks', store=True)
    # Only whoever may save both kinds (the Director, the administrator) may switch a schedule from
    # one kind to the other: anybody else's save would be refused by the record rules.
    can_switch_asp_schedule = fields.Boolean(
        string="Can switch the staff schedule flag", compute='_compute_can_switch_asp_schedule')

    @api.depends('is_asp_schedule')
    def _compute_schedule_audience(self):
        for calendar in self:
            calendar.schedule_audience = 'staff' if calendar.is_asp_schedule else 'teachers'

    def _inverse_schedule_audience(self):
        for calendar in self:
            calendar.is_asp_schedule = calendar.schedule_audience == 'staff'

    @api.depends_context('uid')
    def _compute_can_switch_asp_schedule(self):
        self.can_switch_asp_schedule = self._ems_user_switches_asp_schedule()

    @api.model
    def _ems_user_switches_asp_schedule(self):
        user = self.env.user
        return user._ems_manages_asp_schedules() and user._ems_edits_teacher_schedules()

    # Odoo prefills a new calendar with the company's blocks, which here are the teachers' periods
    # (default_get, and the compute when the company changes): a staff schedule starts from the
    # staff's standard week instead.
    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        # Same as can_edit (see the mixin): no compute runs on a new record's first onchange.
        if 'can_switch_asp_schedule' in fields_list:
            defaults['can_switch_asp_schedule'] = self._ems_user_switches_asp_schedule()
        # Only when the flag itself takes its default: a create that gives the flag must not have
        # it overwritten by this field's inverse.
        if 'schedule_audience' in fields_list and 'is_asp_schedule' in fields_list:
            defaults['schedule_audience'] = 'staff' if defaults.get('is_asp_schedule') else 'teachers'
        if defaults.get('is_asp_schedule'):
            defaults.update({key: value for key, value in self._ems_staff_defaults().items() if key in fields_list})
            if 'attendance_ids' in fields_list:
                defaults['attendance_ids'] = []
        return defaults

    @api.onchange('schedule_audience')
    def _onchange_schedule_audience(self):
        """A schedule being created that is switched between staff and teacher takes the other
        kind's starting week: Odoo prefilled it with the company's (the teachers') periods."""
        is_staff = self.schedule_audience == 'staff'
        if is_staff == self.is_asp_schedule:
            return
        self.is_asp_schedule = is_staff
        if self._origin:
            return
        if is_staff:
            defaults = self._ems_staff_defaults()
            self.update({key: value for key, value in defaults.items() if key != 'summer_attendance_ids'})
            winter = self.winter_attendance_ids
            self.summer_attendance_ids = defaults['summer_attendance_ids']
            # Writing one season's field on a record being created marks the lines' calendar_id as
            # modified, which drops the other season's lines from the cache: put them back.
            self.env.cache.set(self, self._fields['winter_attendance_ids'], winter._ids)
        else:
            company_calendar = self.company_id.resource_calendar_id
            self.update({
                'attendance_ids': [Command.clear()] + [
                    Command.create(attendance._copy_attendance_vals())
                    for attendance in company_calendar.attendance_ids if not attendance.resource_id],
                'full_time_required_hours': company_calendar.full_time_required_hours,
            })

    @api.model_create_multi
    def create(self, vals_list):
        # Odoo's default_get fills a calendar created without lines with the company's (the
        # teachers') periods; a staff schedule saved from its season tabs sends none in
        # attendance_ids, so it would get them on top of its own.
        for vals in vals_list:
            if vals.get('is_asp_schedule') and 'attendance_ids' not in vals:
                vals['attendance_ids'] = []
        return super().create(vals_list)

    @api.model
    def _ems_staff_defaults(self):
        """The staff's standard week, the same in winter and in summer (developer, 2026-12-01), set on
        the season tabs' own fields: the form keeps each one2many's lines apart, so lines set on
        attendance_ids would not show in the tabs. attendance_ids, readonly on a staff schedule, is
        never saved for one: create() gives it an empty list instead of the teachers' periods."""
        work = self.env.ref('ems.non_teaching_work')
        hour_from, hour_to = STAFF_DEFAULT_HOURS

        def week(season):
            return [Command.create({
                'name': work.name, 'dayofweek': str(day), 'hour_from': hour_from, 'hour_to': hour_to,
                'day_period': 'morning' if hour_from < DAY_PERIOD_SPLIT_HOUR else 'afternoon',
                'non_teaching': work.id, 'schedule_season': season,
            }) for day in range(5)]

        return {
            'full_time_required_hours': STAFF_FULL_TIME_HOURS,
            'summer_attendance_ids': [Command.clear()] + week('summer'),
            'winter_attendance_ids': [Command.clear()] + week('winter'),
        }

    @api.depends('company_id')
    def _compute_attendance_ids(self):
        super(EmsSeasonalCalendar, self.filtered(lambda calendar: not calendar.is_asp_schedule))._compute_attendance_ids()

    @api.depends('attendance_ids.schedule_season', 'attendance_ids.active')
    def _compute_has_summer_blocks(self):
        for calendar in self:
            calendar.has_summer_blocks = 'summer' in calendar.attendance_ids.mapped('schedule_season')

    @api.model
    def action_open_schedule_frameworks(self):
        """The schedule frameworks list (Configuration > Schedules), filtered on what the user
        works with: the staff's templates for whoever may only change those (the Secretary, whose
        new templates are staff ones), the teachers' frameworks for everybody else; nothing for
        whoever changes both (the Director, the administrator)."""
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_schedule_frameworks_tree')
        user = self.env.user
        staff_only = user._ems_manages_asp_schedules() and not user._ems_edits_teacher_schedules()
        context = {'default_is_framework': True}
        if staff_only:
            context.update(search_default_staff_schedules=1, default_is_asp_schedule=True)
        elif not user._ems_manages_asp_schedules():
            context['search_default_teacher_schedules'] = 1
        action['context'] = context
        return action

    # --- Odoo's own computations, made aware of the season ----------------------------------

    def _attendance_intervals_batch(self, start_dt, end_dt, resources=None, domain=None, tz=None, lunch=False):
        """The one place every working time computation goes through (expected hours, absences,
        automatic check-out, presence): winter blocks outside the summer periods, summer ones inside."""
        parent = super()._attendance_intervals_batch
        arguments = {'resources': resources, 'tz': tz, 'lunch': lunch}
        if not self.sudo().has_summer_blocks:
            return parent(start_dt, end_dt, domain=domain, **arguments)
        winter, summer = (
            parent(start_dt, end_dt, domain=expression.AND([domain or [], [('schedule_season', '=', season)]]),
                   **arguments)
            for season, _label in SEASONS)
        periods = self._ems_summer_intervals(start_dt, end_dt, tz or timezone(self.tz))
        return {key: (intervals - periods) | (summer[key] & periods) for key, intervals in winter.items()}

    def _ems_summer_intervals(self, start_dt, end_dt, tz):
        """The summer periods touching start_dt..end_dt, as intervals of whole local days."""
        first, last = start_dt.date() - timedelta(days=1), end_dt.date() + timedelta(days=1)
        records = self.env['resource.calendar.attendance']
        return Intervals([
            (tz.localize(datetime.combine(date_from, time.min)),
             tz.localize(datetime.combine(date_to + timedelta(days=1), time.min)), records)
            for date_from, date_to in self.env['ems.summer_period']._ems_ranges()
            if date_from <= last and date_to >= first])

    def _check_overlap(self, attendance_ids):
        # Winter and summer blocks never apply on the same day.
        for season, _label in SEASONS:
            super()._check_overlap(attendance_ids.filtered(lambda block: block.schedule_season == season))

    def _get_global_attendances(self):
        # The average hours per day are the winter (ordinary) ones, not both seasons added up.
        return super()._get_global_attendances().filtered(lambda block: block.schedule_season == 'winter')

    # --- EMS's own direct reads of the blocks -----------------------------------------------

    def _ems_season_on(self, day):
        self.ensure_one()
        if self.sudo().has_summer_blocks and any(
                date_from <= day <= date_to for date_from, date_to in self.env['ems.summer_period']._ems_ranges()):
            return 'summer'
        return 'winter'

    def _ems_blocks_on(self, day):
        """The weekly blocks of the season `day` falls in."""
        season = self._ems_season_on(day)
        return self.attendance_ids.filtered(lambda block: block.schedule_season == season)

    def get_schedule_season_hours(self):
        """{season: weekly hours} of a staff schedule, Monday to Friday, breaks left out. Only the
        seasons with blocks. Not rounded, unlike the teachers' summary."""
        self.ensure_one()
        hours = {}
        for block in self.attendance_ids:
            if block.dayofweek in WEEKDAYS and not block.non_teaching.is_break:
                hours[block.schedule_season] = hours.get(block.schedule_season, 0) + block.hour_to - block.hour_from
        return {season: round(hours[season], 2) for season, _label in SEASONS if season in hours}


class EmsSeasonalAttendance(models.Model):
    _inherit = 'resource.calendar.attendance'

    schedule_season = fields.Selection(string="Season", selection=SEASONS, default='winter', required=True)

    @api.model_create_multi
    def create(self, vals_list):
        # Every staff block is a working day, however it was added (the tab, or the calendar's own
        # list): a block with neither a type nor a subject is a teacher's empty slot, never shown.
        # A staff member's own calendar counts even if it predates the staff flag (issue #992).
        staff = set(self.env['resource.calendar'].sudo().browse(
            {vals['calendar_id'] for vals in vals_list if vals.get('calendar_id')}).filtered(
                lambda calendar: calendar.is_asp_schedule or calendar.employee_id.employee_type == 'asp').ids)
        work = self.env.ref('ems.non_teaching_work')
        for vals in vals_list:
            if vals.get('calendar_id') not in staff:
                continue
            if not vals.get('non_teaching') and not vals.get('subject_id'):
                vals['non_teaching'] = work.id
            # The staff's season tabs only ask for the day and the hours.
            vals.setdefault('name', work.name)
            if 'day_period' not in vals and 'hour_from' in vals:
                vals['day_period'] = 'morning' if vals['hour_from'] < DAY_PERIOD_SPLIT_HOUR else 'afternoon'
        return super().create(vals_list)

    @api.constrains('schedule_season', 'subject_id', 'calendar_id')
    def _check_summer_block(self):
        # Summer hours are the staff's alone: a teaching block would need its roll-calls per season.
        for block in self:
            if block.schedule_season == 'summer' and (block.subject_id or not block.calendar_id.is_asp_schedule):
                raise ValidationError(_("Only a staff schedule can have summer hours, and never a class."))

    def _copy_attendance_vals(self):
        return {**super()._copy_attendance_vals(), 'schedule_season': self.schedule_season}


class EmsAspScheduleEmployeeBase(models.AbstractModel):
    _inherit = 'hr.employee.base'

    # What the Schedule tab needs to know (also bridged to My Profile, models/employees/user.py).
    is_asp_staff = fields.Boolean(string="Administration and services staff", compute='_compute_asp_schedule', compute_sudo=True)
    has_own_schedule = fields.Boolean(string="Has own schedule", compute='_compute_asp_schedule', compute_sudo=True)

    @api.depends('employee_type', 'resource_calendar_id.employee_id')
    def _compute_asp_schedule(self):
        for employee in self:
            employee.is_asp_staff = employee.employee_type == 'asp'
            employee.has_own_schedule = employee.resource_calendar_id.employee_id.id == employee.id


class EmsAspScheduleEmployee(models.AbstractModel):
    _inherit = 'hr.employee'

    def ems_apply_asp_schedule(self, cells, source_framework_id=None):
        """Saves a staff member's week, both seasons at once, from their Schedule tab: 'cells' as
        apply_schedule_changes() takes them, where only the day, the hours and the season are needed.
        Their own calendar is created the first time: until then they stay on the one they were
        given."""
        self.ensure_one()
        if not (self.env.su or self.env.user._ems_manages_asp_schedules()):
            raise AccessError(_("Only the Secretary, the Director and the administrator can change a staff schedule."))
        employee = self.sudo()
        if employee.employee_type != 'asp':
            raise ValidationError(_("Only administration and services staff have a staff schedule."))
        calendar = employee.resource_calendar_id
        if calendar.employee_id == employee:
            # An own calendar made before the staff flag existed (issue #992): without it its blocks
            # would be taken for a teacher's empty slots.
            if not calendar.is_asp_schedule:
                calendar.is_asp_schedule = True
        else:
            calendar = self.env['resource.calendar'].sudo().create({
                'employee_id': employee.id, 'is_asp_schedule': True, 'attendance_ids': [],
                'full_time_required_hours': STAFF_FULL_TIME_HOURS,
            })
            employee.resource_calendar_id = calendar
        name = self.env.ref('ems.non_teaching_work').name
        calendar.apply_schedule_changes([{
            'name': name,
            'day_period': 'morning' if cell['hour_from'] < DAY_PERIOD_SPLIT_HOUR else 'afternoon',
            **cell,
        } for cell in cells], source_framework_id)


class EmsSeasonalLeave(models.Model):
    _inherit = 'hr.leave'

    def _get_hour_from_to(self, request_date_from, request_date_to, day_period=None):
        """Odoo reads the blocks of every season together: a whole-day absence takes the hours of
        the season its first and last day fall in."""
        calendar = self.resource_calendar_id
        if not calendar.sudo().has_summer_blocks:
            return super()._get_hour_from_to(request_date_from, request_date_to, day_period)
        return (self._ems_season_bound(calendar, request_date_from, day_period, 'hour_from', min),
                self._ems_season_bound(calendar, request_date_to, day_period, 'hour_to', max))

    @staticmethod
    def _ems_season_bound(calendar, day, day_period, field, pick):
        """`pick` (min or max) of `field` over the blocks of `day`'s weekday in its season, or over
        the whole season's week when nothing is scheduled that weekday (as Odoo does)."""
        blocks = calendar.sudo()._ems_blocks_on(day)
        if day_period:
            blocks = blocks.filtered(lambda block: block.day_period == day_period)
        today = blocks.filtered(lambda block: block.dayofweek == str(day.weekday()))
        return pick((today or blocks).mapped(field), default=0)
