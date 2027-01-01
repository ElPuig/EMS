from datetime import date, datetime, time, timedelta
from unittest.mock import patch

import pytz
from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase

from .common import (
    create_absence, create_head_of_studies_branch, create_level_study, create_role_employee, create_role_user, make_working_day, mock_outgoing_email, next_student_id,
)


class TestAttendanceSessionHeader(TransactionCase):
    """models/attendance/attendance_session.py — EmsAttendanceSessionHeader.
    Zero test coverage existed before this pass. Covers computed fields
    (all derived from attendance_schedule_id -> attendance_template_id),
    the duplicate-session sql constraint, _auto_populate_lines' two
    branches (fresh session vs. same-day continuation), copy()/unlink(),
    and the guard-mode RPC endpoints. The email-sending notification
    pipeline's own models (ems.attendance_issue_tutor/_student/_status,
    models/attendance/attendance_issue.py) get their own DTON pass and
    tests — this file only verifies that pipeline's *data* gets created
    correctly (a queue.job gets queued), never lets send_notification()
    actually run (no queue_job__no_delay context is used anywhere here),
    so no real email is ever at risk of being sent."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The company's day, which the code works with: date.today() is UTC in Odoo, a day behind
        # right after local midnight (weekday and session date would then disagree with it).
        cls.today = cls.env['ems.datetime_utils'].get_local_today()
        # The automatic check-in tests take a roll call "today": it has to be a day the centre works.
        make_working_day(cls, cls.today)
        cls.level, cls.study = create_level_study(cls, 'TAS', level={'name': 'Test Level (Attendance Session)'}, study={
            'code': 'TAS001', 'name': 'Test Study (Attendance Session)', 'date': cls.today,
        })
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TAS001', 'acronym': 'TAS', 'name': 'Test Subject (Attendance Session)',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TAS', 'level_id': cls.level.id, 'study_id': cls.study.id,
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'TAS-A', 'name': 'Test Space (Attendance Session)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        cls.teacher_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Teacher User (Attendance Session)', 'login': 'test_teacher_tas',
            'groups_id': [(4, cls.env.ref('ems.group_teacher').id), (4, cls.env.ref('base.group_user').id)],
        })
        cls.teacher = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Attendance Session)', 'employee_type': 'teacher',
            'user_id': cls.teacher_user.id, 'tz': 'Europe/Madrid',
        })
        # Today: 8-14 and 16-20 (Europe/Madrid), on the personal calendar employee.create()
        # already gave the teacher, so a roll-call can be taken both inside and outside their
        # working hours.
        cls.teacher.resource_calendar_id.flexible_hours = False
        cls.env['resource.calendar.attendance'].create([{
            'calendar_id': cls.teacher.resource_calendar_id.id, 'name': 'Test Slot',
            'dayofweek': str(cls.today.weekday()), 'hour_from': hour_from, 'hour_to': hour_to,
            'day_period': period,
        } for hour_from, hour_to, period in ((8.0, 14.0, 'morning'), (16.0, 20.0, 'afternoon'))])
        cls.student1 = cls.env['res.partner'].create({'name': 'Session Student 1', 'contact_type': 'student', 'student_id': next_student_id()})
        cls.student2 = cls.env['res.partner'].create({'name': 'Session Student 2', 'contact_type': 'student', 'student_id': next_student_id()})
        cls.template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.teacher.id])], 'study_ids': [(6, 0, [cls.study.id])],
            'subject_id': cls.subject.id, 'group_ids': [(6, 0, [cls.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        # student_ids lives on the schedule line, not the template (see
        # plans/calendar_driven_attendance_templates.md, point 1).
        cls.schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': str(cls.today.weekday()),
            'start_time': 8.0, 'end_time': 9.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id, cls.student2.id])],
        })
        cls.schedule2 = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': str(cls.today.weekday()),
            'start_time': 9.0, 'end_time': 10.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id, cls.student2.id])],
        })

    # --- computed fields ---------------------------------------------------------------

    def test_computed_fields_derive_from_schedule_and_template(self):
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        self.assertEqual(session.weekday, self.schedule.weekday)
        self.assertEqual(session.start_time, 8.0)
        self.assertEqual(session.end_time, 9.0)
        self.assertEqual(session.time_range, self.schedule.time_range)
        self.assertEqual(session.level_id, self.level)
        self.assertEqual(session.study_ids, self.study)
        self.assertEqual(session.group_ids, self.group)
        self.assertEqual(session.subject_id, self.subject)
        self.assertEqual(session.space_id, self.space)
        self.assertEqual(session.template_teacher_ids, self.teacher)

    # --- auto check-in of the session's own teacher -----------------------------------

    def _today_at(self, local_hour, local_minute=0):
        """Naive UTC for today at the given Europe/Madrid wall-clock time (the ORM's own
        convention, and what fields.Datetime.now() returns)."""
        local = pytz.timezone('Europe/Madrid').localize(
            datetime.combine(self.today, time(local_hour, local_minute)))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _take_roll_call_at(self, now, schedule=None):
        # As the teacher: only whoever actually takes the roll-call gets checked in.
        with patch.object(fields.Datetime, 'now', return_value=now):
            return self.env['ems.attendance_session_header'].with_user(self.teacher_user).create({
                'attendance_schedule_id': (schedule or self.schedule).id, 'date': self.today,
                'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
            })

    def _teacher_attendances(self):
        return self.env['hr.attendance'].search([('employee_id', '=', self.teacher.id)])

    def test_auto_checkin_failure_does_not_block_the_session(self):
        """A failure auto-checking-in the teacher (e.g. an issue #422-class collision on a
        stale record from before that fix was deployed, or literally anything else) must
        never block the roll-call itself - taking attendance is the teacher's primary action,
        checking them in is only ever a side effect of it (developer feedback, 2026-09-09,
        after exactly this class of failure blocked a real teacher's roll-call in production).
        """
        self.env.company.auto_checkin_mode = 'current'

        def _boom(self, vals_list):
            self.env.cr.execute("SELECT * FROM ems_test_nonexistent_table_422")

        with patch.object(type(self.env['hr.attendance']), 'create', _boom), \
             patch.object(type(self.env['ems.attendance_session_header']),
                          '_notify_auto_checkin_failure', autospec=True) as notify_mock:
            session = self._take_roll_call_at(self._today_at(10))

        self.assertTrue(session.exists(), "the session itself must still be created")
        notify_mock.assert_called_once()
        self.assertFalse(self._teacher_attendances(),
                         "the failed check-in must not leave a half-written record behind")

    def test_auto_checkin_creates_a_real_attendance_on_success(self):
        """The success path, so the failure-isolation test above isn't the only proof this
        still actually checks the teacher in when nothing goes wrong."""
        self.env.company.auto_checkin_mode = 'current'
        now = self._today_at(10)

        self._take_roll_call_at(now)

        attendance = self._teacher_attendances()
        self.assertEqual(len(attendance), 1)
        self.assertEqual(attendance.in_mode, 'auto_check_in')
        self.assertEqual(attendance.check_in, now)

    def test_auto_checkin_is_the_employees_last_attendance(self):
        """Regression (2026-09-28): the automatic check-in used to be stored with microseconds,
        so it was a fraction of a second later than the "now" hr.employee's stored
        last_attendance_id is computed against and never became it. The kiosk then saw the
        teacher as checked out and tried a second check-in instead of the check-out, rejected
        by hr.attendance's own "hasn't checked out since" validation."""
        self.env.company.auto_checkin_mode = 'current'
        self._take_roll_call_at(self._today_at(10))
        attendance = self._teacher_attendances()

        teacher = self.teacher.sudo()
        self.assertEqual(teacher.last_attendance_id, attendance)
        self.assertEqual(teacher.attendance_state, 'checked_in')

        # What the kiosk does when the teacher leaves: must check out, not check in again.
        with patch.object(fields.Datetime, 'now', return_value=self._today_at(13)):
            teacher._attendance_action_change()
        self.assertEqual(self._teacher_attendances(), attendance)
        self.assertEqual(attendance.check_out, self._today_at(13))

    def test_auto_checkin_is_never_in_the_future(self):
        """'start' mode, roll-call opened before the session starts: the check-in is capped at
        the current time, for the same last_attendance_id reason as the test above."""
        self.env.company.auto_checkin_mode = 'start'
        now = self._today_at(8, 50)

        self._take_roll_call_at(now, schedule=self.schedule2)  # starts at 9:00

        attendance = self._teacher_attendances()
        self.assertEqual(attendance.check_in, now)
        self.assertEqual(self.teacher.sudo().last_attendance_id, attendance)

    def test_no_auto_checkin_outside_working_hours(self):
        """A roll-call taken outside the teacher's working hours (e.g. from home, before their
        shift starts) takes attendance but doesn't check the teacher in (2026-09-28)."""
        self.env.company.auto_checkin_mode = 'current'

        for local_hour in (7, 15, 21):
            with self.subTest(local_hour=local_hour):
                session = self._take_roll_call_at(self._today_at(local_hour))
                self.assertTrue(session.exists())
                self.assertFalse(self._teacher_attendances())
                session.unlink()

    def test_no_auto_checkin_without_working_schedule(self):
        """A teacher with no working schedule has no working hours, so is never checked in
        automatically."""
        self.env.company.auto_checkin_mode = 'current'
        self.teacher.resource_calendar_id = False

        self._take_roll_call_at(self._today_at(10))

        self.assertFalse(self._teacher_attendances())

    def test_space_id_comes_from_schedule_line_not_template(self):
        # Regression guard for the 2026-08-01 room-granularity change: a schedule line's own room
        # can diverge from another line's own room on the same template (e.g. a one-off room
        # reassignment) - the session must reflect THIS line's actual room. 'ems.attendance_
        # template' has no 'space_id' of its own at all any more (removed 2026-08-11, room is
        # exclusively a schedule-line concept now - see docs/en/developers/attendance/
        # attendance_template.md), so there's no template-level room left to compare against;
        # 'schedule2' (same template, its own unrelated room) is the real differentiator now.
        other_space = self.env['ems.space'].create({
            'code': 'TAS-B', 'name': 'Test Space B (Attendance Session)',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        # ems_bypass_template_lock: 'space_id' is otherwise locked on the schedule line (2026-08-11
        # refinement) - this test simulates what the sync pipeline would legitimately produce for a
        # one-off room reassignment, not a direct admin edit.
        self.schedule.with_context(ems_bypass_template_lock=True).write({'space_id': other_space.id})

        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })

        self.assertEqual(session.space_id, other_space)
        self.assertNotEqual(session.space_id, self.schedule2.space_id)

    # --- lines are only born with their session (issue #940) ---------------------------

    def test_teacher_cannot_add_a_line_to_an_existing_session(self):
        """A line added on its own would never be notified (issue #165)."""
        session = self.env['ems.attendance_session_header'].with_user(self.teacher_user).create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        self.assertEqual(session.attendance_session_line_ids.student_id, self.student1 | self.student2)
        student = self.env['res.partner'].create(
            {'name': 'Session Student 3', 'contact_type': 'student', 'student_id': next_student_id()})
        vals = {'student_id': student.id, 'status_id': self.env.ref('ems.attendance_status_miss').id}
        with self.assertRaises(AccessError):
            self.env['ems.attendance_session_line'].with_user(self.teacher_user).create(
                dict(vals, attendance_session_id=session.id))
        with self.assertRaises(AccessError):
            session.write({'attendance_session_line_ids': [(0, 0, vals)]})

    # --- by RPC, nothing the screens don't offer (issue #940) ---------------------------

    def _other_teacher(self, login):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': login, 'login': login,
            'groups_id': [(4, self.env.ref('ems.group_teacher').id), (4, self.env.ref('base.group_user').id)],
        })
        return user, self.env['hr.employee'].create({'name': login, 'employee_type': 'teacher', 'user_id': user.id})

    def _past_session(self, days=7):
        return self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today - timedelta(days=days),
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })

    def test_own_teacher_changes_status_notes_and_removal(self):
        line = self._past_session().attendance_session_line_ids[0].with_user(self.teacher_user)
        line.write({'status_id': self.env.ref('ems.attendance_status_miss').id})
        line.write({'notes': 'Late bus'})
        line.write({'active': False})
        line.write({'active': True})
        self.assertEqual(line.notes, 'Late bus')

    def test_own_teacher_cannot_change_anything_else(self):
        session = self._past_session().with_user(self.teacher_user)
        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        with self.assertRaises(AccessError):
            line.write({'student_id': self.student2.id})
        with self.assertRaises(AccessError):  # nor into another session (issue #938)
            line.write({'attendance_session_id': self._past_session(days=0).id})
        with self.assertRaises(AccessError):
            line.unlink()
        with self.assertRaises(AccessError):
            session.write({'date': self.today})

    def test_removed_student_status_and_notes_are_locked(self):
        line = self._past_session().attendance_session_line_ids[0].with_user(self.teacher_user)
        line.write({'active': False})
        with self.assertRaises(AccessError):
            line.write({'notes': 'Nope'})

    def test_tutor_cannot_edit_a_line_of_a_colleagues_session(self):
        user, tutor = self._other_teacher('test_tutor_tas_940')
        self.student1.main_group_id = self.env['ems.group'].create({
            'course': 1, 'acronym': 'TAST', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': tutor.id,
        })
        line = self._past_session().attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        with self.assertRaises(AccessError):
            line.with_user(user).write({'status_id': self.env.ref('ems.attendance_status_miss').id})

    def test_teacher_takes_only_the_roll_calls_the_screen_offers(self):
        user, teacher = self._other_teacher('test_other_tas_940')
        Header = self.env['ems.attendance_session_header']
        past = self.today - timedelta(days=7)
        with self.assertRaises(AccessError):  # a colleague's class of another day
            Header.with_user(user).create_scheduled_session(str(past), self.schedule.id)
        with self.assertRaises(AccessError):  # in a colleague's name
            Header.with_user(user).create({
                'attendance_schedule_id': self.schedule.id, 'date': self.today, 'session_teacher_id': self.teacher.id})
        with self.assertRaises(ValidationError):  # in the future
            Header.with_user(self.teacher_user).create({
                'attendance_schedule_id': self.schedule.id, 'date': self.today + timedelta(days=7),
                'session_teacher_id': self.teacher.id})
        guard = Header.with_user(user).create_scheduled_session(str(self.today), self.schedule.id)
        self.assertEqual(Header.browse(guard['id']).session_teacher_id, teacher)
        own = Header.with_user(self.teacher_user).create_scheduled_session(str(past), self.schedule.id)
        self.assertTrue(own['id'])

    def test_administrator_has_no_roll_call_limits(self):
        admin, _employee = self._other_teacher('test_admin_tas_940')
        admin.write({'groups_id': [(4, self.env.ref('ems.group_academic_admin').id)]})
        session = self._past_session()
        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        line.with_user(admin).write({'attendance_justification_id': False, 'notes': 'Fixed by hand'})
        session.with_user(admin).write({'notes': 'Reviewed'})
        self.env['ems.attendance_session_header'].with_user(admin).write_guard_session_line(line.id, {'notes': 'Again'})
        self.assertEqual((line.notes, session.notes), ('Again', 'Reviewed'))

    def test_history_form_offers_delete_to_the_administrator_only(self):
        admin, _employee = self._other_teacher('test_admin_view_tas_940')
        admin.write({'groups_id': [(4, self.env.ref('ems.group_academic_admin').id)]})

        def delete_attribute(user):
            arch = self.env['ems.attendance_session_header'].with_user(user).get_views([(False, 'form')])
            return etree.fromstring(arch['views']['form']['arch']).get('delete')

        self.assertIn(delete_attribute(self.teacher_user), ('0', 'False'))
        self.assertNotIn(delete_attribute(admin), ('0', 'False'))

    # --- sql constraint ----------------------------------------------------------------

    def test_duplicate_session_same_schedule_and_date_raises(self):
        self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        with self.assertRaises(ValidationError):
            self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': self.schedule.id, 'date': self.today,
                'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
            })

    # --- _auto_populate_lines -----------------------------------------------------------

    def test_fresh_session_populates_one_line_per_template_student(self):
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        self.assertEqual(len(session.attendance_session_line_ids), 2)
        self.assertEqual(
            set(session.attendance_session_line_ids.mapped('student_id')),
            {self.student1, self.student2},
        )

    def test_continuation_session_carries_over_previous_status(self):
        first = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        delayed = self.env.ref('ems.attendance_status_delayed')
        first_line = first.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        first_line.status_id = delayed

        second = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule2.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        second_line = second.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        # delayed carries forward as attended (a delay only applies to the first period).
        self.assertEqual(second_line.status_id, self.env.ref('ems.attendance_status_attended'))

    def test_continuation_session_carries_over_previous_status_severe_delay(self):
        first = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        delayed_severe = self.env.ref('ems.attendance_status_delayed_severe')
        first_line = first.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        first_line.status_id = delayed_severe

        second = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule2.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        second_line = second.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        # a severe delay resets to attended too, same rule as a minor one - it only
        # applies to the single period it was marked in.
        self.assertEqual(second_line.status_id, self.env.ref('ems.attendance_status_attended'))

    def test_continuation_session_justified_becomes_miss(self):
        first = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        # Marked by hand in the roll-call, which the company has to allow (issue #587).
        self.env.company.attendance_manual_justified = True
        justified = self.env.ref('ems.attendance_status_justified')
        first_line = first.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        first_line.status_id = justified

        second = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule2.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        second_line = second.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        self.assertEqual(second_line.status_id, self.env.ref('ems.attendance_status_miss'))

    def test_continuation_session_keeps_removed_students_removed(self):
        """Issue #537: a student removed from the first period's roll-call (e.g. not sitting an
        exam spanning both periods) stays removed, and restorable, in the continuation."""
        first = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        first.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1).active = False

        second = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule2.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        lines = second.with_context(active_test=False).attendance_session_line_ids
        self.assertEqual(len(lines), 2)
        self.assertFalse(lines.filtered(lambda l: l.student_id == self.student1).active)
        self.assertTrue(lines.filtered(lambda l: l.student_id == self.student2).active)

    def _other_template_session(self, teachers, subject=None, start_time=11.0):
        """A session today, at start_time, of another template teaching `subject` (this class's by
        default) to the same students, with `teachers`."""
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, teachers.ids)], 'study_ids': [(6, 0, [self.study.id])],
            'subject_id': (subject or self.subject).id, 'group_ids': [(6, 0, [self.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': str(self.today.weekday()),
            'start_time': start_time, 'end_time': start_time + 1, 'space_id': self.space.id,
            'student_ids': [(6, 0, [self.student1.id, self.student2.id])],
        })
        return self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': teachers[:1].id,
        })

    def _next_period_after(self, first, start_time=12.0, as_teacher=True):
        """Marks student1 as a miss in `first`, then self.teacher takes this class's own template
        (only them) at start_time and returns student1's line."""
        miss = self.env.ref('ems.attendance_status_miss')
        first.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1).status_id = miss
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': self.template.id, 'weekday': str(self.today.weekday()),
            'start_time': start_time, 'end_time': start_time + 1, 'space_id': self.space.id,
            'student_ids': [(6, 0, [self.student1.id, self.student2.id])],
        })
        if as_teacher:
            # As in the roll-call screen: the previous period must be readable under the teacher's
            # own record rules. At 21:00, outside their hours, so no automatic check-in.
            second = self._take_roll_call_at(self._today_at(21), schedule)
        else:
            # As someone who reads every session (an admin): only the search domain decides, not
            # the teacher's record rules.
            second = self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': schedule.id, 'date': self.today,
                'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
            })
        return second.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)

    def _co_teacher(self):
        return self.env['hr.employee'].create({'name': 'Co-teacher (Attendance Session)', 'employee_type': 'teacher'})

    def test_continuation_from_a_co_taught_period_sharing_a_teacher(self):
        """Issue #908: the first period taught by A+B and the second by A alone are two templates;
        same subject and a shared teacher, so the second still continues the first."""
        first = self._other_template_session(self.teacher | self._co_teacher())
        line = self._next_period_after(first)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_miss'))

    def test_no_continuation_without_a_shared_teacher(self):
        first = self._other_template_session(self._co_teacher())
        line = self._next_period_after(first, as_teacher=False)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_attended'))

    def test_no_continuation_from_another_subject(self):
        other_subject = self.env['ems.subject'].create({
            'code': 'TAS002', 'acronym': 'TAS2', 'name': 'Other Subject (Attendance Session)',
            'study_ids': [(6, 0, [self.study.id])],
        })
        first = self._other_template_session(self.teacher, subject=other_subject)
        line = self._next_period_after(first, as_teacher=False)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_attended'))

    def test_continuation_skips_a_later_period_already_taken(self):
        """The previous period is the last one ending before this one starts, even when a later
        period of the same class was taken first."""
        first = self._other_template_session(self.teacher | self._co_teacher())
        later = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': first.attendance_schedule_id.attendance_template_id.id,
            'weekday': str(self.today.weekday()), 'start_time': 14.0, 'end_time': 15.0,
            'space_id': self.space.id, 'student_ids': [(6, 0, [self.student1.id, self.student2.id])],
        })
        self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': later.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        line = self._next_period_after(first)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_miss'))

    # --- copy / unlink -------------------------------------------------------------------

    def test_copy_is_blocked(self):
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        with self.assertRaises(UserError):
            session.copy()

    def test_unlink_without_issues_succeeds(self):
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        session.unlink()
        self.assertFalse(session.exists())

    # --- guard mode ------------------------------------------------------------------------

    def test_guard_sessions_requires_teacher_access(self):
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Non Teacher (Attendance Session)', 'login': 'test_non_teacher_tas',
            'groups_id': [(4, self.env.ref('base.group_user').id)],
        })
        with self.assertRaises(AccessError):
            self.env['ems.attendance_session_header'].with_user(portal_user).get_guard_sessions(
                self.today.isoformat())

    def test_guard_sessions_returns_other_teachers_sessions(self):
        other_teacher_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Other Teacher User (Attendance Session)', 'login': 'test_other_teacher_tas',
            'groups_id': [(4, self.env.ref('ems.group_teacher').id), (4, self.env.ref('base.group_user').id)],
        })
        self.env['hr.employee'].create({
            'name': 'Other Teacher (Attendance Session)', 'employee_type': 'teacher',
            'user_id': other_teacher_user.id,
        })
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        result = self.env['ems.attendance_session_header'].with_user(other_teacher_user).get_guard_sessions(
            self.today.isoformat())
        # Asserting an exact system-wide count is fragile: whatever real data the test DB was
        # seeded from may already have another session dated today (found 2026-09-02 - the dev
        # DB had a genuine session for that same date). Only assert our own session is in there.
        self.assertIn(session.id, [entry['id'] for entry in result])

    def test_guard_teacher_can_remove_a_line(self):
        other_teacher_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Guard Teacher User (Attendance Session)', 'login': 'test_guard_teacher_tas',
            'groups_id': [(4, self.env.ref('ems.group_teacher').id), (4, self.env.ref('base.group_user').id)],
        })
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        line = session.attendance_session_line_ids[:1]
        self.env['ems.attendance_session_header'].with_user(other_teacher_user).write_guard_session_line(
            line.id, {'active': False})
        self.assertFalse(line.active)

    # Issue #884: the guard mode writes with elevated rights, only what its screen changes and only
    # on the day's roll-calls.

    def _guard_line(self, day=None, login='test_guard_scope_tas'):
        """A line of self.teacher's roll-call of `day` (today) and a teacher who does not own it."""
        guard_user = create_role_user(self, 'teacher', login)
        create_role_employee(self, guard_user)
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': day or self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        return session.attendance_session_line_ids[:1], guard_user

    def _write_as_guard(self, user, line, values):
        return self.env['ems.attendance_session_header'].with_user(user).write_guard_session_line(line.id, values)

    def test_guard_teacher_writes_status_and_notes_of_todays_roll_call(self):
        line, guard_user = self._guard_line()
        miss = self.env.ref('ems.attendance_status_miss')
        self._write_as_guard(guard_user, line, {'status_id': miss.id, 'notes': 'Not in class'})
        self.assertEqual((line.status_id, line.notes), (miss, 'Not in class'))

    def test_guard_mode_refuses_any_other_field(self):
        line, guard_user = self._guard_line()
        for values in ({'student_id': self.student2.id}, {'attendance_session_id': False},
                       {'notes': 'x', 'came_despite_justification': True}):
            with self.assertRaises(AccessError):
                self._write_as_guard(guard_user, line, values)
        self.assertEqual(line.student_id, self.student1)
        self.assertFalse(line.notes)

    def test_guard_mode_refuses_another_days_roll_call(self):
        line, guard_user = self._guard_line(day=self.today - timedelta(days=7))
        for values in ({'notes': 'Late edit'}, {'active': False}):
            with self.assertRaises(AccessError):
                self._write_as_guard(guard_user, line, values)
        with self.assertRaises(AccessError):
            self.env['ems.attendance_session_line'].with_user(guard_user)._roll_call_line(line.id, True)
        self.assertTrue(line.active)
        self.assertFalse(line.notes)

    def test_own_roll_call_of_another_day_stays_writable(self):
        # A class covered and started by oneself goes through the guard path too (issue #856):
        # whoever already may write the line keeps doing so, whatever the day.
        line, _guard_user = self._guard_line(day=self.today - timedelta(days=7))
        self._write_as_guard(self.teacher_user, line, {'notes': 'My own class'})
        self.assertEqual(line.notes, 'My own class')

    def test_guard_mode_needs_teacher_access(self):
        line, _guard_user = self._guard_line()
        secretary_user = create_role_user(self, 'secretary', 'test_guard_secretary_tas')
        with self.assertRaises(AccessError):
            self._write_as_guard(secretary_user, line, {'notes': 'x'})

    # Issue #938: a line only goes into a roll-call of one's own, and another teacher's class can
    # only be taken on its own day.

    def _colleague(self, login):
        user = create_role_user(self, 'teacher', login, name=login)
        create_role_employee(self, user)
        return user

    def _past_day(self):
        return self.today - timedelta(days=7)

    def test_colleague_takes_todays_class_but_not_a_past_one(self):
        colleague = self._colleague('test_past_session_tas')
        Header = self.env['ems.attendance_session_header'].with_user(colleague)
        with self.assertRaises(AccessError):
            Header.create_scheduled_session(self._past_day().isoformat(), self.schedule.id)
        with self.assertRaises(AccessError):
            Header.create({'date': self._past_day(), 'attendance_schedule_id': self.schedule.id,
                           'session_teacher_id': colleague.employee_id.id})
        session = Header.browse(Header.create_scheduled_session(self.today.isoformat(), self.schedule.id)['id'])
        self.assertTrue(session.attendance_session_line_ids)
        # Nor by moving the one they took today to another day or class.
        with self.assertRaises(AccessError):
            session.write({'date': self._past_day()})

    def test_own_past_class_can_still_be_taken(self):
        result = self.env['ems.attendance_session_header'].with_user(self.teacher_user).create_scheduled_session(
            self._past_day().isoformat(), self.schedule.id)
        self.assertTrue(result['id'])

    def test_chiefs_above_the_teacher_take_their_past_class(self):
        create_head_of_studies_branch(self, 'TASH', self.teacher)
        for day_offset, user in ((7, self.department_chief), (14, self.head_of_studies)):
            result = self.env['ems.attendance_session_header'].with_user(user).create_scheduled_session(
                (self.today - timedelta(days=day_offset)).isoformat(), self.schedule.id)
            self.assertTrue(result['id'])
        # Not a chief of another branch.
        for user in (self.other_department_chief, self.other_head_of_studies):
            with self.assertRaises(AccessError):
                self.env['ems.attendance_session_header'].with_user(user).create_scheduled_session(
                    (self.today - timedelta(days=21)).isoformat(), self.schedule.id)

    def test_administrator_takes_any_past_class(self):
        admin_user = create_role_user(self, 'academic_admin', 'test_past_admin_tas', name='Past Admin')
        result = self.env['ems.attendance_session_header'].with_user(admin_user).create_scheduled_session(
            self._past_day().isoformat(), self.schedule.id)
        self.assertTrue(result['id'])

    def test_create_scheduled_session_marks_continuation(self):
        first = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        result = self.env['ems.attendance_session_header'].with_user(self.teacher_user).create_scheduled_session(
            self.today.isoformat(), self.schedule2.id)
        self.assertTrue(result['is_continuation'])

    def test_admin_without_teaching_employee_starts_a_session_for_its_teacher(self):
        """An admin sees every slot in the roll-call screen; starting one on the teacher's behalf
        makes the slot's teacher the session's teacher, without checking them in."""
        admin_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Admin User (Attendance Session)', 'login': 'test_admin_tas',
            'groups_id': [(4, self.env.ref('ems.group_academic_admin').id), (4, self.env.ref('base.group_user').id)],
        })
        self.env['hr.employee'].create({
            'name': 'Admin Employee (Attendance Session)', 'employee_type': 'employee', 'user_id': admin_user.id,
        })
        self.env.company.auto_checkin_mode = 'current'
        with patch.object(fields.Datetime, 'now', return_value=self._today_at(9)):
            result = self.env['ems.attendance_session_header'].with_user(admin_user).create_scheduled_session(
                self.today.isoformat(), self.schedule.id)
        session = self.env['ems.attendance_session_header'].browse(result['id'])
        self.assertEqual(session.session_teacher_id, self.teacher)
        self.assertFalse(self._teacher_attendances())

    def test_create_scheduled_session_rejects_a_future_date(self):
        """The date comes from the web client, whose clock can be wrong: the server never takes a
        roll-call for a day after its own (company-timezone) today."""
        tomorrow = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        with self.assertRaises(ValidationError):
            self.env['ems.attendance_session_header'].with_user(self.teacher_user).create_scheduled_session(
                tomorrow.isoformat(), self.schedule.id)

    # --- replaced schedule slot (issue #699) -----------------------------------------------

    def _replace_schedule_after_roll_call(self):
        """Today's roll-call taken on 'schedule', then its room changed: the line already has a
        session, so the sync archives it and creates a copy with the same template, weekday and
        hours, valid from the template's start like the original."""
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        other_space = self.env['ems.space'].create({
            'code': 'TAS-B', 'name': 'Test Space B (Attendance Session)',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        replacement = self.schedule._write_or_new_version({'space_id': other_space.id})
        self.assertNotEqual(replacement, self.schedule)
        return session, replacement

    def test_replaced_slot_is_not_planned_on_a_day_it_was_taken(self):
        session, replacement = self._replace_schedule_after_roll_call()
        Header = self.env['ems.attendance_session_header'].with_user(self.teacher_user).with_context(lang='es_ES')
        result = Header.get_normal_sessions_and_planned(self.today.isoformat())
        self.assertIn(session.id, [entry['id'] for entry in result['sessions']])
        planned = {entry['id']: entry for entry in result['planned']}
        self.assertNotIn(replacement.id, planned)
        # The next hour of the same template is a different class: still offered.
        self.assertIn(self.schedule2.id, planned)
        # Labelled like the sessions, with the weekday in the reader's language.
        self.assertEqual(planned[self.schedule2.id]['display_name'],
                         self.schedule2.with_context(lang='es_ES').display_name)
        # A day without that roll-call still offers the replacement.
        last_week = Header.get_normal_sessions_and_planned((self.today - timedelta(days=7)).isoformat())
        self.assertIn(replacement.id, [entry['id'] for entry in last_week['planned']])

    def test_replaced_slot_is_not_planned_in_guard_mode(self):
        _session, replacement = self._replace_schedule_after_roll_call()
        guard_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Guard Teacher User 2 (Attendance Session)', 'login': 'test_guard_teacher2_tas',
            'groups_id': [(4, self.env.ref('ems.group_teacher').id), (4, self.env.ref('base.group_user').id)],
        })
        planned = self.env['ems.attendance_session_header'].with_user(guard_user).get_guard_planned(
            self.today.isoformat())
        planned_ids = [entry['id'] for entry in planned]
        self.assertNotIn(replacement.id, planned_ids)
        self.assertIn(self.schedule2.id, planned_ids)

    # --- a guard teacher sent to a class (issue #856) ----------------------------------------

    def _guard_with_cover(self, **cover_values):
        """A guard teacher (user + employee) and a cover sending them to self.group today 8-9."""
        guard_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Cover Guard User (Attendance Session)', 'login': 'test_cover_guard_tas',
            'groups_id': [(4, self.env.ref('ems.group_teacher').id), (4, self.env.ref('base.group_user').id)],
        })
        guard = self.env['hr.employee'].create({
            'name': 'Cover Guard (Attendance Session)', 'employee_type': 'teacher',
            'user_id': guard_user.id, 'tz': 'Europe/Madrid',
        })
        values = {
            'date': self.today, 'hour_from': 8.0, 'hour_to': 9.0, 'absent_employee_id': self.teacher.id,
            'group_id': self.group.id, 'cover_type': 'guard', 'guard_employee_id': guard.id,
        }
        values.update(cover_values)
        cover = self.env['ems.absence_cover'].create(values)
        return guard_user, cover

    def test_guard_sent_to_a_class_gets_it_in_automatic_mode(self):
        guard_user, _cover = self._guard_with_cover()
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
        })
        result = self.env['ems.attendance_session_header'].with_user(guard_user).get_normal_sessions_and_planned(
            self.today.isoformat())
        self.assertEqual([(entry['id'], entry['is_cover']) for entry in result['sessions']], [(session.id, True)])
        # Only the hour they were sent to, not the group's next lesson.
        self.assertEqual(result['planned'], [])

    def test_class_started_by_the_guard_stays_a_cover(self):
        guard_user, _cover = self._guard_with_cover()
        guard = guard_user.employee_id
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': guard.id,
        })
        result = self.env['ems.attendance_session_header'].with_user(guard_user).get_normal_sessions_and_planned(
            self.today.isoformat())
        self.assertEqual([(entry['id'], entry['is_cover']) for entry in result['sessions']], [(session.id, True)])

    def test_guard_sent_to_a_class_gets_its_planned_roll_call(self):
        guard_user, _cover = self._guard_with_cover()
        result = self.env['ems.attendance_session_header'].with_user(guard_user).get_normal_sessions_and_planned(
            self.today.isoformat())
        self.assertEqual([(entry['id'], entry['is_cover']) for entry in result['planned']], [(self.schedule.id, True)])

    def test_covered_class_of_a_past_day_can_be_taken_and_corrected(self):
        """Not only today's: the cover itself opens that class (issue #940)."""
        past = self.today - timedelta(days=7)
        guard_user, _cover = self._guard_with_cover(date=past)
        Header = self.env['ems.attendance_session_header']
        result = Header.with_user(guard_user).create_scheduled_session(str(past), self.schedule.id)
        line = Header.browse(result['id']).attendance_session_line_ids[0]
        miss = self.env.ref('ems.attendance_status_miss')
        Header.with_user(guard_user).write_guard_session_line(line.id, {'status_id': miss.id})
        self.assertEqual(line.status_id, miss)

    def test_the_guard_reads_the_classwork_in_the_roll_call(self):
        """Issue #598: before starting the session and once started; a teacher with nothing to do
        with the class gets nothing, whatever ids they send."""
        create_absence(self.env, self.teacher, self.today).ems_classwork = 'Exercises 1 to 5'
        guard_user, _cover = self._guard_with_cover()
        Header = self.env['ems.attendance_session_header']
        today = self.today.isoformat()
        self.assertEqual(Header.with_user(guard_user).get_class_classwork(today, schedule_id=self.schedule.id), 'Exercises 1 to 5')
        session = Header.with_user(guard_user).create_scheduled_session(today, self.schedule.id)['id']
        self.assertEqual(Header.with_user(guard_user).get_class_classwork(today, session_id=session), 'Exercises 1 to 5')
        # Not the group's next lesson, which they were not sent to, nor another day.
        self.assertFalse(Header.with_user(guard_user).get_class_classwork(today, schedule_id=self.schedule2.id))
        past = (self.today - timedelta(days=7)).isoformat()
        self.assertFalse(Header.with_user(guard_user).get_class_classwork(past, schedule_id=self.schedule.id))
        outsider = create_role_user(self, 'teacher', 'test_classwork_outsider_tas')
        create_role_employee(self, outsider)
        self.assertFalse(Header.with_user(outsider).get_class_classwork(today, session_id=session))
        self.assertFalse(Header.with_user(guard_user).get_class_classwork(today))

    def test_the_roll_call_shows_the_classwork_of_each_group(self):
        """A class of two groups: one text when it is the same for both, each under its group otherwise."""
        group_b = self.env['ems.group'].create({
            'course': 1, 'acronym': 'ZB', 'level_id': self.group.level_id.id, 'study_id': self.group.study_id.id})
        self.template.with_context(ems_bypass_template_lock=True).group_ids |= group_b
        leave = create_absence(self.env, self.teacher, self.today)
        leave.ems_classwork = 'For everybody'
        guard_user, _cover = self._guard_with_cover()

        def read():
            return self.env['ems.attendance_session_header'].with_user(guard_user).get_class_classwork(
                self.today.isoformat(), schedule_id=self.schedule.id)
        # Sent to the first group only: that one's.
        self.assertEqual(read(), f'{self.group.name}:\nFor everybody')
        self.env['ems.absence_classwork'].create({'leave_id': leave.id, 'group_id': self.group.id, 'subject_id': self.template.subject_id.id, 'classwork': 'Only A'})
        self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': self.schedule.start_time, 'hour_to': self.schedule.end_time,
            'absent_employee_id': self.teacher.id, 'group_id': group_b.id, 'cover_type': 'guard',
            'guard_employee_id': guard_user.employee_id.id})
        self.assertEqual(read(), f'{self.group.name}:\nOnly A\n\n{group_b.name}:\nFor everybody')
        leave.ems_classwork_line_ids.sudo().unlink()
        self.assertEqual(read(), 'For everybody')

    def test_the_roll_call_shows_what_each_of_its_absent_teachers_left(self):
        """A co-taught class whose two teachers are away: both texts, one after the other."""
        colleague = self.env['hr.employee'].create({'name': 'Colleague TAS', 'employee_type': 'teacher'})
        self.template.with_context(ems_bypass_template_lock=True).teacher_ids |= colleague
        create_absence(self.env, self.teacher, self.today).ems_classwork = 'By the first'
        create_absence(self.env, colleague, self.today).ems_classwork = 'By the second'
        guard_user, _cover = self._guard_with_cover()
        text = self.env['ems.attendance_session_header'].with_user(guard_user).get_class_classwork(
            self.today.isoformat(), schedule_id=self.schedule.id)
        self.assertEqual(sorted(text.split('\n\n')), ['By the first', 'By the second'])

    def test_cover_needs_the_teacher_group(self):
        guard_user, _cover = self._guard_with_cover()
        guard_user.write({'groups_id': [(3, self.env.ref('ems.group_teacher').id), (4, self.env.ref('ems.group_secretary').id)]})
        result = self.env['ems.attendance_session_header'].with_user(guard_user).get_normal_sessions_and_planned(
            self.today.isoformat())
        self.assertEqual(result['planned'], [])

    def test_released_support_or_other_day_cover_shows_nothing(self):
        guard_user, cover = self._guard_with_cover(state='released')
        Header = self.env['ems.attendance_session_header'].with_user(guard_user)
        self.assertEqual(Header.get_normal_sessions_and_planned(self.today.isoformat())['planned'], [])
        cover.write({'state': 'assigned'})
        yesterday = self.today - timedelta(days=1)
        self.assertEqual(Header.get_normal_sessions_and_planned(yesterday.isoformat())['planned'], [])
        # An arrangement's own teacher teaches their own class: nothing extra either.
        cover.write({'cover_type': 'arrangement', 'arrangement_type': 'manual', 'message': 'Agreed'})
        self.assertEqual(Header.get_normal_sessions_and_planned(self.today.isoformat())['planned'], [])

    def test_own_class_is_not_flagged_as_cover(self):
        _guard_user, cover = self._guard_with_cover(guard_employee_id=self.teacher.id, absent_employee_id=self.teacher.id)
        result = self.env['ems.attendance_session_header'].with_user(self.teacher_user).get_normal_sessions_and_planned(
            self.today.isoformat())
        flags = {entry['id']: entry['is_cover'] for entry in result['planned']}
        self.assertEqual(flags.get(self.schedule.id), False)

    def test_replaced_slot_cannot_get_a_second_session_the_same_day(self):
        _session, replacement = self._replace_schedule_after_roll_call()
        with self.assertRaises(ValidationError):
            self.env['ems.attendance_session_header'].with_user(self.teacher_user).create_scheduled_session(
                self.today.isoformat(), replacement.id)
        with self.assertRaises(ValidationError):
            self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': replacement.id, 'date': self.today,
                'mode': 'guard', 'session_teacher_id': self.teacher.id,
            })


class TestAttendanceSessionLine(TransactionCase):
    """ems.attendance_session_line — the per-student status row.

    status_is_notificable() (already covered by test_attendance_status.py),
    absence_rate (test_attendance_reports.py), strike_count and
    action_view_strikes() (test_strike.py) are deliberately not re-tested
    here — found duplicated verbatim during the post-DTON test-redundancy
    audit and trimmed to the file that already owns each concern."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # send_mail(force_send=True) can fire from _update_notification's queued job
        # if a test ever runs with queue_job__no_delay — none do here, but mock
        # regardless per CLAUDE.md's email-safety rule (defense in depth).
        mock_outgoing_email(cls)

        cls.level, cls.study = create_level_study(cls, 'TASL2', level={'name': 'Test Level (Attendance Session Line)'}, study={
            'code': 'TASL2', 'name': 'Test Study (Attendance Session Line)', 'date': date.today(),
        })
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TASL2', 'acronym': 'TASL2', 'name': 'Test Subject (Attendance Session Line)',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TASL2', 'level_id': cls.level.id, 'study_id': cls.study.id,
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'TASL2-A', 'name': 'Test Space (Attendance Session Line)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        cls.teacher = cls.env['hr.employee'].create({
            'name': 'Test Teacher (Attendance Session Line)', 'employee_type': 'teacher',
        })
        cls.tutor_employee = cls.env['hr.employee'].create({
            'name': 'Test Tutor (Attendance Session Line)', 'employee_type': 'teacher',
        })
        cls.tutor_group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TASL2T', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.tutor_employee.id,
        })
        cls.student = cls.env['res.partner'].create({
            'name': 'Session Line Student', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.tutor_group.id,
        })
        cls.template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.teacher.id])], 'study_ids': [(6, 0, [cls.study.id])],
            'subject_id': cls.subject.id, 'group_ids': [(6, 0, [cls.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        cls.schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': str(date.today().weekday()),
            'start_time': 8.0, 'end_time': 9.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student.id])],
        })
        cls.session = cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': cls.schedule.id, 'date': date.today(),
            'mode': 'scheduled', 'session_teacher_id': cls.teacher.id,
        })

    def _line(self):
        return self.session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student)

    def test_compute_display_name(self):
        line = self._line()
        self.assertIn(self.student.display_name, line.display_name)

    def test_marking_miss_creates_issue_tracking_data_without_sending(self):
        """Verifies the notification *data* pipeline (issue_tutor/student/status
        creation) without ever letting send_notification() actually run — no test
        here uses queue_job__no_delay, so the queued job never executes within
        the test transaction; only its data-layer side effects are asserted."""
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_miss')

        issue_tutor = self.env['ems.attendance_issue_tutor'].search([
            ('tutor_id', '=', self.tutor_employee.id), ('issue_date', '=', self.session.date),
        ])
        self.assertTrue(issue_tutor)
        issue_student = issue_tutor.attendance_issue_student_ids.filtered(
            lambda s: s.student_id == self.student)
        self.assertTrue(issue_student)
        self.assertTrue(issue_student.attendance_issue_status_ids)

    def test_marking_back_to_non_notifiable_removes_unnotified_issue(self):
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_miss')
        line.status_id = self.env.ref('ems.attendance_status_attended')

        issue_tutor = self.env['ems.attendance_issue_tutor'].search([
            ('tutor_id', '=', self.tutor_employee.id), ('issue_date', '=', self.session.date),
        ])
        # The tutor entry is cleaned up once it has no more students attached
        # (see unlink()'s own remove_if_empty() cascade — mirrored here for a
        # plain status flip back to non-notifiable).
        if issue_tutor:
            self.assertFalse(issue_tutor.attendance_issue_student_ids)

    # --- removal from the roll-call (issue #537) ------------------------------------------

    def _issue_statuses(self, line):
        return self.env['ems.attendance_issue_status'].search([('attendance_session_line_id', '=', line.id)])

    def test_removed_line_is_left_out_of_reports(self):
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_miss')
        line.active = False
        domain = [('attendance_session_id', '=', self.session.id)]
        self.assertFalse(self.env['ems.attendance_session_line'].search(domain))
        groups = self.env['ems.attendance_session_line'].read_group(domain, ['absence_rate:avg'], [])
        self.assertFalse(groups[0]['__count'])

    def test_removing_a_line_cancels_its_pending_notification(self):
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_miss')
        self.assertTrue(self._issue_statuses(line))
        line.active = False
        self.assertFalse(self._issue_statuses(line))

    def test_removing_an_already_notified_line_sends_a_rectification(self):
        # Without a recipient no family notification is ever queued, so nothing is "already notified".
        self.student.student_email = 'session.line.student@example.com'
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_miss')
        original = self._issue_statuses(line)
        original.notification_id.sudo().state = 'done'
        line.active = False

        statuses = self._issue_statuses(line)
        rectification = statuses.filtered('rectification')
        self.assertEqual(len(rectification), 1)
        # No status: the student simply wasn't required to attend.
        self.assertFalse(rectification.attendance_status_id)
        self.assertEqual(original.rectified_by, rectification)

    def test_restoring_a_removed_line_notifies_again(self):
        line = self._line()
        line.active = False
        line.status_id = self.env.ref('ems.attendance_status_miss')
        self.assertFalse(self._issue_statuses(line))
        line.active = True
        self.assertTrue(self._issue_statuses(line))

    def test_a_line_with_strikes_cannot_be_removed(self):
        line = self._line()
        self.env['ems.strike'].create({
            'student_id': self.student.id, 'teacher_id': self.teacher.id,
            'attendance_session_line_id': line.id,
        })
        with self.assertRaises(UserError):
            line.active = False

    # --- marking a justified absence by hand (issue #587) ----------------

    def test_justified_not_selectable_by_hand_by_default(self):
        justified = self.env.ref('ems.attendance_status_justified')
        self.assertFalse(self.env.company.attendance_manual_justified)
        self.assertFalse(justified.roll_call_selectable)
        self.assertTrue(self.env.ref('ems.attendance_status_miss').roll_call_selectable)
        with self.assertRaises(ValidationError):
            self._line().status_id = justified

    def test_justified_selectable_by_hand_when_allowed(self):
        self.env.company.attendance_manual_justified = True
        justified = self.env.ref('ems.attendance_status_justified')
        self.assertTrue(justified.roll_call_selectable)
        line = self._line()
        line.status_id = justified
        self.assertEqual(line.status_id, justified)

    def test_justified_line_from_before_keeps_its_status(self):
        """A line justified by hand while it was allowed is left alone once it no longer is:
        changing anything else on it still works, and so does moving it to another status."""
        self.env.company.attendance_manual_justified = True
        line = self._line()
        line.status_id = self.env.ref('ems.attendance_status_justified')
        self.env.company.attendance_manual_justified = False
        line.notes = 'Still editable'
        line.status_id = self.env.ref('ems.attendance_status_miss')
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_miss'))
