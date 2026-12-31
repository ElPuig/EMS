# -*- coding: utf-8 -*-

from datetime import timedelta

from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_date

from .absence_coverage import overlaps
from .guard_duty_board import ABSENCE_STATES, WHOLE_DAY

# How many of the classes an absence leaves uncovered its form lists one by one, and how far ahead
# they are looked for: a leave of months is told by its first classes.
LISTED_CLASSES = 8
CLASSES_HORIZON_DAYS = 366


class EmsCourseAbsenceClasswork(models.Model):
    """The classwork an absent teacher leaves for their students (issue #598), read by the guard
    teacher who covers the class: from the guard duty board and from the roll-call. The text belongs
    to the absence (hr.leave, or the detected absence until there is one); here is everything that
    crosses it with the timetable, and the one rule on who may read it. Nothing else of the absence
    is ever returned: neither its type nor its reason. See
    docs/en/developers/attendance/guard_duty_board.md, "Classwork"."""
    _inherit = 'ems.course'

    @api.model
    def _get_classes_left(self, employee, start, stop):
        """The classes of `employee` between `start` and `stop` (naive UTC datetimes) that are not
        over yet, as text, one per line, or False: what they may leave classwork for. The first
        LISTED_CLASSES, then how many more there are. Empty for whoever teaches nothing then (a
        guard duty is no class), so nobody is asked for classwork without students.

        One query for the lessons and one for the holidays, whatever the length of the absence."""
        start = max(start, fields.Datetime.now()) if start else start
        if not employee or not stop or start >= stop:
            return False
        utils = self.env['ems.datetime_utils']
        first, last = (utils.utc_datetime_to_local(UTC.localize(moment)) for moment in (start, stop))
        lessons = self._get_guard_duty_board_attendance_ids([
            ('calendar_id.employee_id', '=', employee.id), ('group_ids', '!=', False)]).sorted('hour_from')
        if not lessons:
            return False
        last_day = min(last.date(), first.date() + timedelta(days=CLASSES_HORIZON_DAYS))
        school_days = self.env['resource.calendar.leaves']._ems_school_days(first.date(), last_day)
        lines, count = [], 0
        for day in sorted(school_days):
            hour_from = utils.time_to_float(first) if day == first.date() else WHOLE_DAY[0]
            hour_to = utils.time_to_float(last) if day == last.date() else WHOLE_DAY[1]
            for lesson in lessons:
                if lesson.dayofweek != str(day.weekday()) or not overlaps(lesson.hour_from, lesson.hour_to, hour_from, hour_to):
                    continue
                count += 1
                if count <= LISTED_CLASSES:
                    lines.append(' · '.join(filter(None, (
                        f"{format_date(self.env, day, date_format='EEE d MMM')} "
                        f"{self._period_label(lesson.hour_from, lesson.hour_to)}",
                        ', '.join(lesson.group_ids.mapped('name')), lesson.subject_id.acronym))))
        if count > LISTED_CLASSES:
            lines.append(_("... and %s more", count - LISTED_CLASSES))
        return '\n'.join(lines) or False

    @api.model
    def _get_classwork_absences(self, day, employees):
        """`[(employee id, hour_from, hour_to, record, field)]`: the absences of `employees` on
        `day` that carry classwork, with the hours of the day they take. Two queries whatever the
        number of teachers, and none of them reads the texts. sudo: whoever asks only learns that
        there is some classwork, reading it is _get_classwork()'s."""
        found = []
        leaves = self.env['hr.leave'].sudo().search_fetch([
            ('employee_id', 'in', employees.ids), ('state', 'in', list(ABSENCE_STATES)),
            ('request_date_from', '<=', day), ('request_date_to', '>=', day),
            ('ems_private_classwork', '!=', False),
        ], ['employee_id', 'request_unit_hours', 'request_date_from', 'request_date_to', 'request_hour_from', 'request_hour_to'])
        for leave in leaves:
            partial = leave.request_unit_hours and leave.request_date_from == leave.request_date_to
            hours = (leave.request_hour_from, leave.request_hour_to) if partial else WHOLE_DAY
            found.append((leave.employee_id.id, *hours, leave, 'ems_private_classwork'))
        Pending = self.env['ems.absence_pending'].sudo()
        day_start, day_end = Pending._utc_bounds(day, *WHOLE_DAY)
        for pending in Pending.search_fetch([
            ('employee_id', 'in', employees.ids), ('state', 'in', Pending._ems_unresolved_states()),
            ('date_from', '<', day_end), ('date_to', '>', day_start), ('classwork', '!=', False),
        ], ['employee_id', 'date_from', 'date_to']):
            hours = pending._get_local_hours(day)
            if hours:
                found.append((pending.employee_id.id, *hours, pending, 'classwork'))
        return found

    @api.model
    def _get_classwork(self, day, hour_from, hour_to, employee):
        """The classwork `employee` left for that period of `day`, as plain text, or False. sudo:
        the caller has checked who reads it (_can_read_classwork), or sends it to the guard."""
        texts = [record[field] for _employee_id, start, stop, record, field in self._get_classwork_absences(day, employee)
                 if overlaps(start, stop, hour_from, hour_to)]
        return '\n\n'.join(dict.fromkeys(texts)) or False

    @api.model
    def _can_read_classwork(self, day, hour_from, hour_to, employee, group):
        """Whether the current user may read what `employee` left for their class of `group`: the
        teacher themselves, whoever organises that absence (_is_absence_manager), the guard sent to
        the group then (whichever of its teachers they replace), and the guards on duty at that time,
        who take the class when nobody was sent."""
        user = self.env.user
        if employee.sudo().user_id == user or self._is_absence_manager(employee, group):
            return True
        me = user.employee_id
        return bool(me) and (self._is_on_guard(day, me, hour_from, hour_to) or bool(
            self.env['ems.absence_cover'].sudo().search_count([
                ('date', '=', day), ('state', '=', 'assigned'), ('guard_employee_id', '=', me.id),
                ('group_id', '=', group.id),
                ('hour_from', '<', hour_to), ('hour_to', '>', hour_from)], limit=1)))

    @api.model
    def get_board_classwork(self, day, hour_from, hour_to, absent_employee_id, group_id):
        """The classwork of one class of the guard duty board, asked for when its tag is clicked:
        the board itself only carries that there is some, so it weighs the same however long the
        texts are."""
        day = fields.Date.to_date(day)
        employee = self.env['hr.employee'].browse(absent_employee_id).exists()
        group = self.env['ems.group'].browse(group_id).exists()
        # The group and the hours come from the client: only for a class the teacher really has then.
        taught = employee and group and self._get_guard_duty_board_attendance_ids([
            ('dayofweek', '=', str(day.weekday())), ('calendar_id.employee_id', '=', employee.id),
            ('group_ids', 'in', group.ids), ('hour_from', '<', hour_to), ('hour_to', '>', hour_from)])
        if not taught or not self._can_read_classwork(day, hour_from, hour_to, employee, group):
            raise AccessError(_("Only the guard teachers of this class and whoever organises the absence can read its classwork."))
        return self._get_classwork(day, hour_from, hour_to, employee)

    def _mark_classwork(self, day, lines, managed):
        """Sets 'has_classwork' on every row of the board's `lines` (get_guard_duty_board_lines())
        whose absent teacher left some for it that the current user may read, by the same rule as
        _can_read_classwork() but from what the board has already loaded: at most three queries for
        the whole day."""
        rows = [(line, row) for line in lines for row in line['absences'] if row['group']]
        found = self._get_classwork_absences(day, self.env['hr.employee'].union(*(row['teacher'] for _line, row in rows))) \
            if day and rows else []
        by_teacher = {}
        for employee_id, start, stop, _record, _field in found:
            by_teacher.setdefault(employee_id, []).append((start, stop))
        me = self.env.user.employee_id
        duties = [(duty.hour_from, duty.hour_to) for duty in self._get_guard_duty_board_attendance_ids([
            ('dayofweek', '=', str(day.weekday())), ('calendar_id.employee_id', '=', me.id),
            ('non_teaching_is_guard', '=', True)])] if found and me else []
        for line, row in rows:
            period = (line['hour_from'], line['hour_to'])
            row['has_classwork'] = any(
                overlaps(*span, *period) for span in by_teacher.get(row['teacher'].id, ())
            ) and bool(
                any(overlaps(*duty, *period) for duty in duties)
                or (me and me in (row['covers'] | row['arrangement']).guard_employee_id)
                or row['teacher'] == me or self._is_absence_manager(row['teacher'], row['group'], managed))


class EmsAttendanceSessionClasswork(models.Model):
    _inherit = 'ems.attendance_session_header'

    @api.model
    def get_class_classwork(self, date, session_id=False, schedule_id=False):
        """The classwork left for a class the user takes the roll-call of without teaching it: a
        session, or a class still to start (its schedule line). False when there is none or it is
        not theirs to read: the roll-call goes on either way. sudo: a guard does not reach another
        teacher's sessions (see get_guard_sessions()); what is returned has its own check."""
        session = self.sudo().browse(session_id or []).exists()
        schedule = session.attendance_schedule_id or self.env['ems.attendance_schedule'].sudo().browse(schedule_id or []).exists()
        if not schedule:
            return False
        day = session.date or fields.Date.to_date(date)
        course = self.env['ems.course']
        hours = (schedule.start_time, schedule.end_time)
        teachers, groups = (records.sudo(False) for records in (
            schedule.attendance_template_id.teacher_ids, schedule.attendance_template_id.group_ids))
        texts = [course._get_classwork(day, *hours, teacher) for teacher in teachers
                 if any(course._can_read_classwork(day, *hours, teacher, group) for group in groups)]
        return '\n\n'.join(filter(None, texts)) or False
