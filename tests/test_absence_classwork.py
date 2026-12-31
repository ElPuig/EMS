import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form

from .common import create_absence, create_role_employee, create_role_user
from .test_absence_coverage import AbsenceCoverageCase

TEXT = "TGDBA: exercises 3 to 6 <b>page 40</b>\nIn the notebook"
REASON = "Very private reason"


class TestAbsenceClasswork(AbsenceCoverageCase):
    """The classwork an absent teacher leaves for the guard teachers (issue #598)."""

    def setUp(self):
        super().setUp()
        self._morning()
        self.outsider = create_role_user(self, 'teacher', 'test_classwork_outsider', name='TABC Outsider')
        create_role_employee(self, self.outsider)

    def _leave(self, text=TEXT, approve=True, **vals):
        leave = create_absence(self.env, self.teacher_a, self.day, approve=False)
        leave.write({'name': REASON, 'ems_classwork': text, **vals})
        if approve:
            leave.action_approve()
        self.env.invalidate_all()
        return leave

    def _announce(self, **vals):
        Pending = self.env['ems.absence_pending']
        return Pending.with_user(vals.pop('user', self.department_chief)).create({
            'employee_id': self.teacher_a.id, 'date_from': Pending._utc_bounds(self.day, 8, 9)[0],
            'date_to': Pending._utc_bounds(self.day, 8, 11)[1], 'classwork': TEXT, **vals})

    def _read(self, user, hour_from=8, hour_to=9, group=None):
        return self.env['ems.course'].with_user(user).get_board_classwork(
            str(self.day), hour_from, hour_to, self.teacher_a.id, (group or self.group_a).id)

    def _board(self, user):
        self.env.invalidate_all()
        return self.env['ems.course'].with_user(user).get_guard_duty_board_data('0', 'morning', day=str(self.day))

    def _flags(self, user):
        return [row['has_classwork'] for line in self._board(user)['lines'] for row in line['absences']
                if row['teacher_id'] == self.teacher_a.id]

    # --- who reads it -----------------------------------------------------------------------

    def test_who_reads_it_on_the_board(self):
        self._leave()
        # The guards on duty then, whoever organises the absence and the teacher themselves.
        for user in (self.guard_user, self.department_chief, self.head_of_studies, self.teacher_a_user):
            with self.subTest(user=user.name):
                self.assertEqual(self._flags(user), [True] * 3)
                self.assertEqual(self._read(user), TEXT)
        # The others see the absence, as always, but neither the text nor that there is one.
        self.assertEqual(self._flags(self.outsider), [False] * 3)
        with self.assertRaises(AccessError):
            self._read(self.outsider)

    def test_the_guard_sent_reads_it_without_being_on_duty(self):
        """Only the class they were sent to."""
        self._leave()
        guard = self.outsider.employee_id
        self._guards(guard, periods=((8, 9),))
        self._assign(guard)
        guard.resource_calendar_id.attendance_ids.unlink()
        self.assertEqual(self._flags(self.outsider), [True, False, False])
        self.assertEqual(self._read(self.outsider), TEXT)
        with self.assertRaises(AccessError):
            self._read(self.outsider, 9, 10)

    def test_a_class_the_teacher_does_not_have_gives_nothing(self):
        self._leave()
        for period, group in (((8, 9), self.group_b), ((11, 12), self.group_a)):
            with self.assertRaises(AccessError):
                self._read(self.guard_user, *period, group=group)

    def test_neither_the_reason_nor_the_type_reach_the_guard(self):
        leave = self._leave()
        payload = json.dumps(self._board(self.guard_user), default=str)
        self.assertNotIn(REASON, payload)
        self.assertNotIn(leave.holiday_status_id.name, payload)
        # Nor does the text itself travel with the board, however long it is.
        self.assertNotIn('exercises 3 to 6', payload)
        self.assertNotIn(REASON, self._read(self.guard_user))

    def test_the_request_does_not_give_it_away(self):
        """A chief is informed of the request, whose text is only its manager's, like the reason."""
        leave = self._leave(approve=False)
        for user, expected in ((self.teacher_a_user, TEXT), (self.head_of_studies, TEXT), (self.department_chief, False)):
            with self.subTest(user=user.name):
                self.env.invalidate_all()
                reader = leave.with_user(user)
                if user == self.department_chief and not reader.has_access('read'):
                    continue
                self.assertEqual(reader.ems_classwork, expected)
        for user in (self.guard_user, self.department_chief, self.teacher_a_user):
            with self.assertRaises(AccessError):
                self.env['hr.leave'].with_user(user).search_read([('id', '=', leave.id)], ['ems_private_classwork'])
            with self.assertRaises(Exception):
                self.env['hr.leave'].with_user(user).search([('ems_private_classwork', 'ilike', 'exercises')])

    # --- writing it -------------------------------------------------------------------------

    def test_it_can_be_changed_until_the_absence_ends_without_reopening_it(self):
        leave = self._leave(text=False)
        self.assertEqual(leave.state, 'validate')
        own = leave.with_user(self.teacher_a_user)
        status = leave.ems_status
        self.assertTrue(own.ems_classwork_editable)

        own.write({'ems_classwork': '  Read chapter 2\n'})

        self.assertEqual(self._read(self.guard_user), 'Read chapter 2')
        self.assertEqual((leave.state, leave.ems_status), ('validate', status))
        # Anything else on an approved request is still refused, also next to the classwork.
        with self.assertRaises(AccessError):
            own.write({'ems_classwork': 'Other', 'request_date_to': self.day + timedelta(days=1)})
        # Blank is empty.
        own.write({'ems_classwork': '  \n '})
        self.assertFalse(leave.ems_private_classwork)

    def test_only_the_teacher_and_their_manager_write_it(self):
        leave = self._leave()
        for user in (self.guard_user, self.department_chief, self.outsider):
            for field in ('ems_classwork', 'ems_private_classwork'):
                with self.subTest(user=user.name, field=field), self.assertRaises(AccessError):
                    leave.with_user(user).with_context(leave_fast_create=True, ems_force=True).write({field: 'Changed'})
        leave.with_user(self.head_of_studies).write({'ems_classwork': 'By the manager'})
        self.assertEqual(leave.ems_private_classwork, 'By the manager')

    def test_an_absence_already_over_is_closed(self):
        leave = self._leave()
        # Moved by SQL: no request may be moved to the past once approved.
        self.env.cr.execute("UPDATE hr_leave SET request_date_from = %s, request_date_to = %s WHERE id = %s",
                            (self.day - timedelta(days=700), self.day - timedelta(days=700), leave.id))
        self.env.invalidate_all()
        for user in (self.teacher_a_user, self.head_of_studies):
            self.assertFalse(leave.with_user(user).ems_classwork_editable)
            for field in ('ems_classwork', 'ems_private_classwork'):
                with self.assertRaises(UserError):
                    leave.with_user(user).write({field: 'Too late'})

    def test_the_teacher_files_it_with_the_request(self):
        with Form(self.env['hr.leave'].with_user(self.teacher_a_user).with_context(
                default_request_date_from=str(self.day), default_request_date_to=str(self.day),
                default_ems_submitted=True)) as form:
            form.holiday_status_id = self.env.ref('ems.leave_type_justified')
            form.ems_full_day = True
            self.assertEqual(len(form.ems_classwork_classes.splitlines()), 3)
            form.ems_classwork = TEXT
            # A later change of the hours does not lose what was written.
            form.ems_full_day = False
            form.request_hour_from, form.request_hour_to = 9, 10
            self.assertIn('09:00-10:00', form.ems_classwork_classes)
            self.assertEqual(len(form.ems_classwork_classes.splitlines()), 1)
            self.assertEqual(form.ems_classwork, TEXT)
            form.ems_responsible_declaration = True
        leave = form.record
        self.assertEqual(leave.sudo().ems_private_classwork, TEXT)

    # --- the classes it is for --------------------------------------------------------------

    def _classes(self, employee, hour_from=0, hour_to=24, days=0):
        bounds = self.env['ems.absence_pending']._utc_bounds
        return (self.env['ems.course']._get_classes_left(
            employee, bounds(self.day, hour_from, 24)[0], bounds(self.day + timedelta(days=days), 0, hour_to)[1])
            or '').splitlines()

    def test_only_classes_still_to_come_count(self):
        self.assertEqual(len(self._classes(self.teacher_a)), 3)
        self.assertEqual(len(self._classes(self.teacher_a, 9, 10)), 1)
        # No class then, only guard duties, or no schedule at all: nobody is asked for classwork.
        self.assertFalse(self._classes(self.teacher_a, 12, 14))
        self.assertFalse(self._classes(self.teacher_guard))
        self.assertFalse(self._classes(self.env['hr.employee'].create({'name': 'TABC Janitor'})))
        past = fields.Datetime.now() - timedelta(days=30)
        self.assertFalse(self.env['ems.course']._get_classes_left(self.teacher_a, past, past + timedelta(days=20)))

    def test_a_public_holiday_has_no_classes(self):
        bounds = self.env['ems.absence_pending']._utc_bounds(self.day, 0, 24)
        self.env['resource.calendar.leaves'].create({
            'name': 'TABC Holiday', 'resource_id': False, 'date_from': bounds[0], 'date_to': bounds[1] - timedelta(seconds=1)})
        self.assertFalse(self._classes(self.teacher_a))

    def test_a_long_absence_lists_the_first_classes_only(self):
        lines = self._classes(self.teacher_a, days=70)
        self.assertEqual(len(lines), 9)
        self.assertIn('more', lines[-1])

        def cost(days):
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self._classes(self.teacher_a, days=days)
            return self.env.cr.sql_log_count - before
        # As many queries for two months as for most of a course.
        cost(70)
        self.assertEqual(cost(70), cost(250))

    # --- announced on the teacher's behalf --------------------------------------------------

    def test_announced_absence_hands_it_on_to_the_request(self):
        absence = self._announce()
        self.assertEqual(self._flags(self.guard_user), [True] * 3)
        self.assertEqual(self._read(self.guard_user), TEXT)
        absence.with_user(self.head_of_studies).action_request_justification()
        context = absence.with_user(self.teacher_a_user).action_request_absence()['context']
        self.assertEqual(context['default_ems_classwork'], TEXT)

        # Requested on their own, without having seen it: it still goes on with the request.
        leave = create_absence(self.env, self.teacher_a, self.day, approve=False)

        self.assertEqual(absence.state, 'linked')
        self.assertEqual(leave.ems_private_classwork, TEXT)
        self.assertEqual(self._read(self.guard_user), TEXT)
        with self.assertRaises(ValidationError):
            absence.with_user(self.department_chief).write({'classwork': 'Too late'})

    def test_the_requests_own_classwork_is_kept(self):
        self._announce()
        leave = self.env['hr.leave'].create({
            'employee_id': self.teacher_a.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': self.day, 'request_date_to': self.day, 'ems_full_day': True, 'ems_submitted': True,
            'ems_responsible_declaration': True, 'ems_classwork': 'My own'})
        self.assertEqual(leave.ems_private_classwork, 'My own')

    def test_the_part_left_of_an_announced_absence_keeps_it(self):
        absence = self._announce()
        create_absence(self.env, self.teacher_a, self.day, 9, 10, approve=False)
        parts = self.env['ems.absence_pending'].search([('employee_id', '=', self.teacher_a.id)])
        self.assertEqual(len(parts), 3)
        self.assertEqual(set(parts.mapped('classwork')), {TEXT})
        self.assertIn(absence, parts)

    def test_the_teacher_cannot_write_on_the_announced_absence(self):
        absence = self._announce()
        absence.with_user(self.head_of_studies).action_request_justification()
        with self.assertRaises(AccessError):
            absence.with_user(self.teacher_a_user).write({'classwork': 'Changed'})

    # --- the message to the guard -----------------------------------------------------------

    def test_the_guard_sent_gets_it_in_their_message(self):
        self._leave()
        self._assign()
        body = str(self._guard_messages(self.teacher_guard).body)
        self.assertIn('Exercises on page 12', body)
        # Escaped: what the teacher wrote is text, never markup.
        self.assertIn('&lt;b&gt;page 40&lt;/b&gt;', body)
        self.assertNotIn(REASON, body)

    # --- volume -----------------------------------------------------------------------------

    def test_the_board_does_not_ask_more_with_more_absences(self):
        """The queries of the classwork are the same for one absent teacher as for twenty, and the
        texts never travel with the board."""
        self._leave(text='x' * 50000)
        course = self.env['ems.course'].with_user(self.guard_user)

        def cost():
            data = self.env.company.current_course_id.with_user(self.guard_user).get_guard_duty_board_lines(
                '0', 'morning', day=self.day)
            course.env.flush_all()
            before = self.env.cr.sql_log_count
            course._mark_classwork(self.day, data['lines'], data['managers'])
            return self.env.cr.sql_log_count - before, sum(
                row.get('has_classwork', False) for line in data['lines'] for row in line['absences'])

        cost()
        few, marked = cost()
        for number in range(20):
            teacher = self.env['hr.employee'].create({'name': f'TABC Volume {number}', 'employee_type': 'teacher'})
            self._schedule_class(teacher, self.group_b, f'TABC Volume Calendar {number}', periods=((8, 9), (9, 10)))
            create_absence(self.env, teacher, self.day).ems_classwork = 'y' * 5000
        cost()
        many, all_marked = cost()
        self.assertEqual(all_marked, marked + 40)
        self.assertLessEqual(many, few)
        payload = json.dumps(self._board(self.guard_user), default=str)
        self.assertNotIn('xxxxx', payload)
        self.assertNotIn('yyyyy', payload)
