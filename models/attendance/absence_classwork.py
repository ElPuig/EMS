# -*- coding: utf-8 -*-

from collections import defaultdict
from datetime import timedelta

from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_date

from .absence_coverage import overlaps
from .guard_duty_board import ABSENCE_STATES, WHOLE_DAY

# How far ahead the classes of an absence are looked for.
CLASSES_HORIZON_DAYS = 366
# From more school days than these, an absence is a long one: its form opens with the text for all the
# groups and the ones by group folded, and tells their classes by the week.
SHORT_ABSENCE_SCHOOL_DAYS = 5


class EmsCourseAbsenceClasswork(models.Model):
    """The classwork an absent teacher leaves for their students (issue #598), read by the guard
    teacher who covers the class: from the guard duty board and from the roll-call. The text belongs
    to the absence (hr.leave, or the detected absence until there is one); here is everything that
    crosses it with the timetable, and the one rule on who may read it. Nothing else of the absence
    is ever returned: neither its type nor its reason. See
    docs/en/developers/attendance/guard_duty_board.md, "Classwork"."""
    _inherit = 'ems.course'

    @api.model
    def _get_taught_lessons(self, employee):
        """The classes of `employee`'s timetable, in the order of the day (a guard duty is none)."""
        return self._get_guard_duty_board_attendance_ids([
            ('calendar_id.employee_id', '=', employee.id), ('group_ids', '!=', False)]).sorted('hour_from') \
            if employee else self.env['resource.calendar.attendance']

    @api.model
    def _get_classwork_rows(self, employee, start, stop, kept=None):
        """What an absence of `employee` between `start` and `stop` (naive UTC datetimes) leaves
        without a teacher, for its form: `{'long': bool, 'rows': [row]}`, one row per group and module
        they teach (a class with several groups counts in each). 'affected': the absence takes some
        class of it, told in 'classes'; 'to_come': one of those is not over yet, so classwork is still
        useful. The rows not affected are there for the texts written before the dates changed, and so
        are those of `kept` (stored ems.absence_classwork lines) no longer in the timetable.

        One query for the lessons and one for the holidays, whatever the length of the absence."""
        utils = self.env['ems.datetime_utils']
        rows, weekly = {}, defaultdict(list)
        for lesson in self._get_taught_lessons(employee):
            weekly[int(lesson.dayofweek)].append(lesson)
            for group in lesson.group_ids:
                rows.setdefault((group, lesson.subject_id), set())
        for line in kept or ():
            rows.setdefault((line.group_id, line.subject_id), set())
        school_days = set()
        if weekly and start and stop and start < stop:
            first, last = (utils.utc_datetime_to_local(UTC.localize(moment)) for moment in (start, stop))
            # An absence until midnight takes nothing of the day that begins then.
            last_day = min((last - timedelta(seconds=1)).date(), first.date() + timedelta(days=CLASSES_HORIZON_DAYS))
            school_days = self.env['resource.calendar.leaves']._ems_school_days(first.date(), last_day)
            for day in school_days:
                hour_from = utils.time_to_float(first) if day == first.date() else WHOLE_DAY[0]
                hour_to = utils.time_to_float(last) if day == last.date() else WHOLE_DAY[1]
                for lesson in weekly[day.weekday()]:
                    if overlaps(lesson.hour_from, lesson.hour_to, hour_from, hour_to):
                        for group in lesson.group_ids:
                            rows[group, lesson.subject_id].add((day, lesson.hour_from, lesson.hour_to))
        is_long = len(school_days) > SHORT_ABSENCE_SCHOOL_DAYS
        now = utils.get_local_datetime()
        moment = (now.date(), utils.time_to_float(now))
        return {'long': is_long, 'rows': [{
            'key': self.env['ems.absence_classwork']._key(group, subject),
            'group': group.name,
            'module': subject.acronym or '',
            'module_name': subject.name or '',
            'affected': bool(classes),
            'to_come': any((day, hour_to) > moment for day, _hour_from, hour_to in classes),
            'classes': self._classes_label(classes, is_long),
        } for (group, subject), classes in sorted(
            rows.items(), key=lambda row: (not row[1], row[0][0].name or '', row[0][1].acronym or ''))]}

    @api.model
    def _classes_label(self, classes, is_long):
        """How many `classes` (`{(day, hour_from, hour_to)}`) and when: one by one or, for a long
        absence, the hours of the week they are at."""
        if not classes:
            return ''
        if is_long:
            when = {(day.weekday(), hour_from): (day, hour_from) for day, hour_from, _hour_to in classes}
            listed, date_format = [when[slot] for slot in sorted(when)], 'EEE'
        else:
            listed = sorted((day, hour_from) for day, hour_from, _hour_to in classes)
            # Within a week the day of the week is enough; with a holiday or a weekend in between, not.
            date_format = 'EEE' if (listed[-1][0] - listed[0][0]).days < 7 else 'EEE d MMM'
        # Each day once, before the first of its hours: "Mon 08:00, 09:00, Wed 11:00".
        hours = defaultdict(list)
        for day, hour_from in listed:
            hours[format_date(self.env, day, date_format=date_format)].append(self._format_report_time(hour_from))
        label = ', '.join(f"{day} {', '.join(times)}" for day, times in hours.items())
        return _("%(count)s (every week: %(when)s)", count=len(classes), when=label) if is_long else f"{len(classes)} ({label})"

    @api.model
    def _get_classwork_absences(self, day, employees):
        """`[(employee id, hour_from, hour_to, record)]`: the absences of `employees` on `day` that
        carry classwork, for every group or for some, with the hours of the day they take. Two queries
        whatever the number of teachers, and none of them reads the texts. sudo: whoever asks only
        learns that there is some classwork, reading it is _get_classwork()'s."""
        found = []
        leaves = self.env['hr.leave'].sudo().search_fetch([
            ('employee_id', 'in', employees.ids), ('state', 'in', list(ABSENCE_STATES)),
            ('request_date_from', '<=', day), ('request_date_to', '>=', day),
            '|', ('ems_private_classwork', '!=', False), ('ems_classwork_line_ids', '!=', False),
        ], ['employee_id', 'request_unit_hours', 'request_date_from', 'request_date_to', 'request_hour_from', 'request_hour_to'])
        for leave in leaves:
            partial = leave.request_unit_hours and leave.request_date_from == leave.request_date_to
            hours = (leave.request_hour_from, leave.request_hour_to) if partial else WHOLE_DAY
            found.append((leave.employee_id.id, *hours, leave))
        Pending = self.env['ems.absence_pending'].sudo()
        day_start, day_end = Pending._utc_bounds(day, *WHOLE_DAY)
        for pending in Pending.search_fetch([
            ('employee_id', 'in', employees.ids), ('state', 'in', Pending._ems_unresolved_states()),
            ('date_from', '<', day_end), ('date_to', '>', day_start),
            '|', ('classwork', '!=', False), ('classwork_line_ids', '!=', False),
        ], ['employee_id', 'date_from', 'date_to']):
            hours = pending._get_local_hours(day)
            if hours:
                found.append((pending.employee_id.id, *hours, pending))
        return found

    @api.model
    def _get_classwork(self, day, hour_from, hour_to, employee, group, subjects):
        """The classwork `employee` left for their class of `group` in that period of `day`, as plain
        text, or False: the text of the group and module or, when it has none, the one for all the
        groups. `subjects`: the module or modules of the class. sudo: the caller has checked who reads
        it (_can_read_classwork), or sends it to the guard."""
        absences = [record for _employee_id, start, stop, record in self._get_classwork_absences(day, employee)
                    if overlaps(start, stop, hour_from, hour_to)]
        by_record = self.env['ems.absence_classwork']._get_texts(absences)
        texts = []
        for subject in subjects or [self.env['ems.subject']]:
            key = self.env['ems.absence_classwork']._key(group, subject)
            own = [by_record[record][key] for record in absences if key in by_record[record]]
            texts += own or [record[record._ems_classwork_field] for record in absences]
        return '\n\n'.join(dict.fromkeys(filter(None, texts))) or False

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
        return self._get_classwork(day, hour_from, hour_to, employee, group, taught.subject_id)

    def _mark_classwork(self, day, lines, managed):
        """Sets 'has_classwork' on every row of the board's `lines` (get_guard_duty_board_lines())
        whose absent teacher left some for it that the current user may read, by the same rules as
        _get_classwork() and _can_read_classwork() but from what the board has already loaded: the
        same few queries for the whole day, however many absences there are."""
        rows = [(line, row) for line in lines for row in line['absences'] if row['group']]
        found = self._get_classwork_absences(day, self.env['hr.employee'].union(*(row['teacher'] for _line, row in rows))) \
            if day and rows else []
        written = self.env['ems.absence_classwork']._get_written([record for *_span, record in found])
        by_teacher = defaultdict(list)
        for employee_id, start, stop, record in found:
            by_teacher[employee_id].append((start, stop, *written[record]))
        me = self.env.user.employee_id
        duties = [(duty.hour_from, duty.hour_to) for duty in self._get_guard_duty_board_attendance_ids([
            ('dayofweek', '=', str(day.weekday())), ('calendar_id.employee_id', '=', me.id),
            ('non_teaching_is_guard', '=', True)])] if found and me else []
        for line, row in rows:
            row['has_classwork'] = False
            teacher, group, period = row['teacher'], row['group'], (line['hour_from'], line['hour_to'])
            left = [(general, keys) for start, stop, general, keys in by_teacher.get(teacher.id, ())
                    if overlaps(start, stop, *period)]
            if not left:
                continue
            modules = {entry.subject_id.id for cell in line['cells'] if cell['group'] == group
                       for entry in cell['entries'] if entry.employee_id == teacher}
            row['has_classwork'] = any(
                general or any((group.id, module) in keys for module in modules) for general, keys in left
            ) and bool(
                any(overlaps(*duty, *period) for duty in duties)
                or (me and me in (row['covers'] | row['arrangement']).guard_employee_id)
                or teacher == me or self._is_absence_manager(teacher, group, managed))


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
        subject = schedule.attendance_template_id.subject_id.sudo(False)
        texts = {}
        for group in groups:
            found = [course._get_classwork(day, *hours, teacher, group, subject) for teacher in teachers
                     if course._can_read_classwork(day, *hours, teacher, group)]
            text = '\n\n'.join(dict.fromkeys(filter(None, found)))
            if text:
                texts.setdefault(text, []).append(group.name)
        # One text for the whole class or, when its groups have different ones, each under its groups.
        if len(texts) == 1 and len(next(iter(texts.values()))) == len(groups):
            return next(iter(texts))
        return '\n\n'.join(f"{', '.join(names)}:\n{text}" for text, names in texts.items()) or False
