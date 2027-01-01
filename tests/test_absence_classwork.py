import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form
from odoo.tools import format_date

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
            for field, value in (('ems_classwork', 'Too late'), ('ems_private_classwork', 'Too late'),
                                 ('ems_classwork_texts', {f'{self.group_a.id}-{self.subject.id}': 'Too late'})):
                with self.subTest(user=user.name, field=field), self.assertRaises(UserError):
                    leave.with_user(user).write({field: value})

    def test_the_teacher_files_it_with_the_request(self):
        with Form(self.env['hr.leave'].with_user(self.teacher_a_user).with_context(
                default_request_date_from=str(self.day), default_request_date_to=str(self.day),
                default_ems_submitted=True)) as form:
            form.holiday_status_id = self.env.ref('ems.leave_type_justified')
            form.ems_full_day = True
            self.assertTrue(form.ems_classwork_expected)
            self.assertEqual(self._affected(form.ems_classwork_rows), {'TGDBA': '3 (Mon 08:00, 09:00, 10:00)'})
            form.ems_classwork = TEXT
            # A later change of the hours does not lose what was written.
            form.ems_full_day = False
            form.request_hour_from, form.request_hour_to = 9, 10
            self.assertEqual(self._affected(form.ems_classwork_rows), {'TGDBA': '1 (Mon 09:00)'})
            self.assertEqual(form.ems_classwork, TEXT)
            form.ems_responsible_declaration = True
        leave = form.record
        self.assertEqual(leave.sudo().ems_private_classwork, TEXT)

    # --- the classes it is for --------------------------------------------------------------

    def _affected(self, rows):
        """`{group: its classes}` of a form's rows, the affected ones."""
        names = {self.group_a.name: 'TGDBA', self.group_b.name: 'TGDBB'}
        return {names[row['group']]: row['classes'] for row in rows['rows'] if row['affected']}

    def _rows(self, employee, hour_from=0, hour_to=24, days=0):
        bounds = self.env['ems.absence_pending']._utc_bounds
        return self.env['ems.course']._get_classwork_rows(
            employee, bounds(self.day, hour_from, 24)[0], bounds(self.day + timedelta(days=days), 0, hour_to)[1])

    def test_only_classes_still_to_come_count(self):
        self.assertEqual(self._affected(self._rows(self.teacher_a)), {'TGDBA': '3 (Mon 08:00, 09:00, 10:00)'})
        self.assertEqual(self._affected(self._rows(self.teacher_a, 9, 10)), {'TGDBA': '1 (Mon 09:00)'})
        # No class then, only guard duties, or no schedule at all: nobody is asked for classwork.
        self.assertFalse(self._affected(self._rows(self.teacher_a, 12, 14)))
        self.assertFalse(self._rows(self.teacher_guard)['rows'])
        self.assertFalse(self._rows(self.env['hr.employee'].create({'name': 'TABC Janitor'}))['rows'])
        # An absence already over still says what it affected, but nothing is asked for.
        past = fields.Datetime.now() - timedelta(days=30)
        rows = self.env['ems.course']._get_classwork_rows(self.teacher_a, past, past + timedelta(days=20))
        self.assertFalse(any(row['to_come'] for row in rows['rows']))

    def test_a_public_holiday_has_no_classes(self):
        bounds = self.env['ems.absence_pending']._utc_bounds(self.day, 0, 24)
        self.env['resource.calendar.leaves'].create({
            'name': 'TABC Holiday', 'resource_id': False, 'date_from': bounds[0], 'date_to': bounds[1] - timedelta(seconds=1)})
        self.assertFalse(self._affected(self._rows(self.teacher_a)))

    def test_a_long_absence_tells_its_classes_by_the_week(self):
        """Long: more than five school days. As many rows and queries for a term as for a day."""
        self.env['resource.calendar.leaves'].search([('resource_id', '=', False)]).unlink()
        # Monday to Friday, until midnight: five school days, the next one not among them.
        self.assertFalse(self._rows(self.teacher_a, days=4)['long'])
        self.assertTrue(self._rows(self.teacher_a, days=7)['long'])
        label = self._affected(self._rows(self.teacher_a, days=69))['TGDBA']
        self.assertEqual(label, '30 (every week: Mon 08:00, 09:00, 10:00)')

        def cost(days):
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self._rows(self.teacher_a, days=days)
            return self.env.cr.sql_log_count - before
        cost(1)
        self.assertEqual(cost(1), cost(250))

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
            leave = create_absence(self.env, teacher, self.day)
            if number % 2:
                leave.ems_classwork = 'y' * 5000
            else:
                leave.ems_classwork_texts = {f'{self.group_b.id}-{self.subject.id}': 'y' * 5000}
        cost()
        many, all_marked = cost()
        self.assertEqual(all_marked, marked + 40)
        self.assertLessEqual(many, few)
        payload = json.dumps(self._board(self.guard_user), default=str)
        self.assertNotIn('xxxxx', payload)
        self.assertNotIn('yyyyy', payload)


class TestAbsenceClassworkByGroup(AbsenceCoverageCase):
    """The classwork of one group and module, instead of the text for all of them (issue #598)."""

    def setUp(self):
        super().setUp()
        # teacher_a's Monday: group_a 8-10 (a double class), both groups together in another module at
        # 10, and group_b alone in that module at 11. Tuesday: group_b in the first module at 8.
        self.module = self.env['ems.subject'].create({
            'code': 'TABCM2', 'acronym': 'TABCM2', 'name': 'TABC Second module', 'study_ids': [(6, 0, [self.study.id])]})
        self.calendar = self._new_calendar(self.teacher_a, 'TABC Calendar A')
        self._timetable([('0', 8, self.subject, self.group_a), ('0', 9, self.subject, self.group_a),
                         ('0', 10, self.module, self.group_a | self.group_b), ('0', 11, self.module, self.group_b),
                         ('1', 8, self.subject, self.group_b)])
        self._guards(self.teacher_guard, periods=((8, 9), (9, 10), (10, 11), (11, 12)))
        self.key_a = self._key(self.group_a, self.subject)
        self.key_a2 = self._key(self.group_a, self.module)
        self.key_b = self._key(self.group_b, self.subject)
        self.key_b2 = self._key(self.group_b, self.module)
        self.own = self.env['hr.leave'].with_user(self.teacher_a_user)

    def _key(self, group, subject):
        return f'{group.id}-{subject.id}'

    def _timetable(self, lessons):
        self.calendar.apply_schedule_changes([{
            'dayofweek': weekday, 'hour_from': hour, 'hour_to': hour + 1, 'day_period': 'morning', 'name': 'TABC',
            'subject_id': subject.id, 'group_ids': groups.ids} for weekday, hour, subject, groups in lessons])

    def _leave(self, texts, general=False, **vals):
        leave = create_absence(self.env, self.teacher_a, self.day, approve=False)
        leave.with_user(self.teacher_a_user).write({'ems_classwork': general, 'ems_classwork_texts': texts, **vals})
        self.env.invalidate_all()
        return leave

    def _stored(self, absence):
        lines = absence.sudo()[absence._ems_classwork_lines_field]
        return {self._key(line.group_id, line.subject_id): line.classwork for line in lines}

    def _read(self, hour_from, group, user=None):
        return self.env['ems.course'].with_user(user or self.guard_user).get_board_classwork(
            str(self.day), hour_from, hour_from + 1, self.teacher_a.id, group.id)

    def _flags(self, user=None):
        self.env.invalidate_all()
        board = self.env['ems.course'].with_user(user or self.guard_user).get_guard_duty_board_data('0', 'morning', day=str(self.day))
        return {(int(line['hour_from']), row['group_id']): row['has_classwork'] for line in board['lines']
                for row in line['absences'] if row['teacher_id'] == self.teacher_a.id}

    def _rows(self, absence, field='ems_classwork_rows'):
        return {row['key']: row for row in absence[field]['rows']}

    def _new_form(self, **defaults):
        return Form(self.own.with_context(**{
            'default_request_date_from': str(self.day), 'default_request_date_to': str(self.day),
            'default_ems_full_day': True, 'default_ems_submitted': True, 'default_ems_responsible_declaration': True,
            'default_holiday_status_id': self.env.ref('ems.leave_type_justified').id, **defaults}))

    # --- the rows ---------------------------------------------------------------------------

    def test_one_row_per_group_and_module(self):
        rows = self._rows(self._leave({}))
        self.assertEqual({key: row['classes'] for key, row in rows.items() if row['affected']}, {
            self.key_a: '2 (Mon 08:00, 09:00)', self.key_a2: '1 (Mon 10:00)', self.key_b2: '2 (Mon 10:00, 11:00)'})
        # Taught, but not that day: there for a text written for other dates.
        self.assertFalse(rows[self.key_b]['affected'])

    def test_the_day_is_told_when_the_weekday_is_not_enough(self):
        """A short absence with a holiday in between may last over a week: two Mondays apart."""
        bounds = self.env['ems.absence_pending']._utc_bounds
        monday = self.day + timedelta(days=7)
        self.env['resource.calendar.leaves'].create({
            'name': 'TABC Holidays', 'resource_id': False,
            'date_from': bounds(self.day + timedelta(days=1), 0, 24)[0],
            'date_to': bounds(self.day + timedelta(days=6), 0, 24)[1] - timedelta(seconds=1)})
        rows = self.env['ems.course']._get_classwork_rows(
            self.teacher_a, bounds(self.day, 0, 24)[0], bounds(monday, 0, 24)[1])
        self.assertFalse(rows['long'])
        dates = [format_date(self.env, day, date_format='EEE d MMM') for day in (self.day, monday)]
        label = {row['key']: row['classes'] for row in rows['rows']}[self.key_a]
        self.assertEqual(label, f'4 ({dates[0]} 08:00, 09:00, {dates[1]} 08:00, 09:00)')

    def test_a_class_without_a_module(self):
        lesson = self.calendar.attendance_ids.filtered(lambda line: line.dayofweek == '0' and line.hour_from == 8)
        lesson.subject_id = False
        leave = self._leave({f'{self.group_a.id}-0': 'No module'})
        self.assertEqual(self._rows(leave)[f'{self.group_a.id}-0']['classes'], '1 (Mon 08:00)')
        self.assertEqual(self._read(8, self.group_a), 'No module')
        self.assertFalse(self._read(9, self.group_a))
        # One per group, also without a module.
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['ems.absence_classwork'].create({'leave_id': leave.id, 'group_id': self.group_a.id, 'classwork': 'Twice'})

    # --- what the guard reads ---------------------------------------------------------------

    def test_the_guard_reads_the_text_of_the_group_or_the_general_one(self):
        self._leave({self.key_a: 'For A', self.key_b2: 'For B2'}, general='For everybody')
        self.assertEqual(self._read(8, self.group_a), 'For A')
        self.assertEqual(self._read(9, self.group_a), 'For A')
        # Together at 10: each group its own.
        self.assertEqual(self._read(10, self.group_a), 'For everybody')
        self.assertEqual(self._read(10, self.group_b), 'For B2')
        self.assertEqual(set(self._flags().values()), {True})

    def test_without_a_general_text_only_the_groups_with_their_own(self):
        self._leave({self.key_b2: 'For B2'})
        self.assertEqual(self._flags(), {
            (8, self.group_a.id): False, (9, self.group_a.id): False, (10, self.group_a.id): False,
            (10, self.group_b.id): True, (11, self.group_b.id): True})
        self.assertFalse(self._read(8, self.group_a))

    def test_a_teacher_off_duty_reads_none(self):
        self._leave({self.key_a: 'For A'})
        outsider = create_role_user(self, 'teacher', 'test_classwork_group_outsider')
        create_role_employee(self, outsider)
        self.assertEqual(set(self._flags(outsider).values()), {False})
        with self.assertRaises(AccessError):
            self._read(8, self.group_a, outsider)

    def test_the_message_to_the_guard_carries_the_one_of_the_group(self):
        leave = self._leave({self.key_a: 'For <b>A</b>'}, general='For everybody')
        leave.action_approve()
        self._assign()
        body = str(self._guard_messages(self.teacher_guard).body)
        self.assertIn('For &lt;b&gt;A&lt;/b&gt;', body)
        self.assertNotIn('For everybody', body)

    def test_two_absences_over_the_same_class(self):
        """The text of the group wins over the general one of the other absence; two alike, once."""
        self._leave({}, general='For everybody')
        pending = self.env['ems.absence_pending'].sudo()
        bounds = pending._utc_bounds(self.day, 8, 24)
        announced = pending.create({'employee_id': self.teacher_a.id, 'date_from': bounds[0], 'date_to': bounds[1],
                                    'classwork': 'For everybody', 'classwork_texts': {self.key_a: 'For A'}})
        self.assertEqual(announced.state, 'pending')
        self.assertEqual(self._read(8, self.group_a), 'For A')
        self.assertEqual(self._read(10, self.group_a), 'For everybody')

    def test_only_the_hours_of_the_absence(self):
        leave = create_absence(self.env, self.teacher_a, self.day, 8, 9, approve=False)
        leave.ems_classwork_texts = {self.key_a: 'For A'}
        self.assertEqual(self._rows(leave)[self.key_a]['classes'], '1 (Mon 08:00)')
        self.assertEqual(self._flags(), {(8, self.group_a.id): True})

    def test_a_timetable_changed_afterwards(self):
        """The text follows the group and module to their new hour; a module no longer taught keeps its
        text, out of the guards' sight, and a new one falls back on the general text."""
        leave = self._leave({self.key_a: 'For A'}, general='For everybody')
        self._timetable([('0', 8, self.module, self.group_b), ('0', 9, self.subject, self.group_a)])
        self.env.invalidate_all()
        self.assertEqual(self._read(9, self.group_a), 'For A')
        self.assertEqual(self._read(8, self.group_b), 'For everybody')
        self._timetable([('0', 8, self.module, self.group_b)])
        self.env.invalidate_all()
        self.assertFalse(self._rows(leave)[self.key_a]['affected'])
        self.assertEqual(self._stored(leave), {self.key_a: 'For A'})
        with self.assertRaises(AccessError):
            self._read(9, self.group_a)

    # --- the dates change -------------------------------------------------------------------

    def test_nothing_written_is_lost_when_the_dates_change(self):
        leave = self._leave({self.key_a: 'For A', self.key_b2: 'For B2'})
        own = leave.with_user(self.teacher_a_user)
        tuesday = self.day + timedelta(days=1)
        own.write({'request_date_from': tuesday, 'request_date_to': tuesday})
        self.env.invalidate_all()
        rows = self._rows(own)
        self.assertEqual([key for key, row in rows.items() if row['affected']], [self.key_b])
        self.assertEqual(own.ems_classwork_texts, {self.key_a: 'For A', self.key_b2: 'For B2'})
        own.write({'request_date_from': self.day, 'request_date_to': self.day})
        self.env.invalidate_all()
        self.assertEqual(self._read(8, self.group_a), 'For A')

    def test_a_new_request_keeps_what_is_written_while_its_dates_change(self):
        with self._new_form() as form:
            form.ems_classwork_texts = {self.key_a: 'For A'}
            tuesday = self.day + timedelta(days=1)
            form.request_date_to = tuesday
            form.request_date_from = tuesday
            affected = {row['key'] for row in form.ems_classwork_rows['rows'] if row['affected']}
            self.assertEqual(affected, {self.key_b})
            self.assertEqual(form.ems_classwork_texts, {self.key_a: 'For A'})
            form.ems_classwork_texts = {**form.ems_classwork_texts, self.key_b: 'For B'}
        self.assertEqual(self._stored(form.record), {self.key_a: 'For A', self.key_b: 'For B'})

    def test_what_a_write_does_not_name_stays(self):
        leave = self._leave({self.key_a: 'For A', self.key_b2: 'For B2'})
        own = leave.with_user(self.teacher_a_user)
        own.write({'ems_classwork_texts': {self.key_b2: ' '}})
        self.assertEqual(self._stored(leave), {self.key_a: 'For A'})
        own.write({'ems_classwork_texts': {}})
        own.write({'ems_classwork_texts': False})
        self.assertEqual(self._stored(leave), {self.key_a: 'For A'})
        # Nor does writing them touch the general text or the approval.
        leave.action_approve()
        own.write({'ems_classwork': 'For everybody'})
        own.write({'ems_classwork_texts': {self.key_a: 'Changed'}})
        self.assertEqual((leave.state, leave.ems_private_classwork, self._stored(leave)),
                         ('validate', 'For everybody', {self.key_a: 'Changed'}))

    # --- who writes -------------------------------------------------------------------------

    def test_only_for_the_teachers_own_groups(self):
        leave = self._leave({})
        own = leave.with_user(self.teacher_a_user)
        for key in (self._key(self.group_c, self.subject), self._key(self.group_a, self.subject2), f'{self.group_a.id}-0', '999999999-0'):
            with self.subTest(key=key), self.assertRaises(AccessError):
                own.write({'ems_classwork_texts': {key: 'Forged'}})
        for texts in ({'x': 'Forged'}, {f'{self.group_a.id}-{self.subject.id}; DROP': 'x'}, [self.key_a], 'text', {self.key_a: ['x']}):
            with self.subTest(texts=texts), self.assertRaises(ValidationError):
                own.write({'ems_classwork_texts': texts})
        other_day = str(self.day + timedelta(days=7))
        with self.assertRaises(AccessError), self._new_form(
                default_request_date_from=other_day, default_request_date_to=other_day) as form:
            form.ems_classwork_texts = {self._key(self.group_c, self.subject): 'Forged'}
        self.assertFalse(self._stored(leave))

    def test_nobody_else_writes_nor_reads_them(self):
        leave = self._leave({self.key_a: 'For A'})
        line = leave.sudo().ems_classwork_line_ids
        for user in (self.guard_user, self.department_chief):
            with self.subTest(user=user.name):
                with self.assertRaises(AccessError):
                    leave.with_user(user).with_context(ems_force=True).write({'ems_classwork_texts': {self.key_a: 'Changed'}})
                if leave.with_user(user).has_access('read'):
                    self.assertFalse(leave.with_user(user).ems_classwork_texts)
        for user in (self.guard_user, self.department_chief, self.head_of_studies, self.teacher_a_user):
            with self.subTest(user=user.name):
                with self.assertRaises(AccessError):
                    line.with_user(user).read(['classwork'])
                with self.assertRaises(AccessError):
                    line.with_user(user).write({'classwork': 'Changed'})
                with self.assertRaises(AccessError):
                    leave.with_user(user).read(['ems_classwork_line_ids'])
        self.assertEqual(leave.with_user(self.head_of_studies).ems_classwork_texts, {self.key_a: 'For A'})

    def test_the_onchange_of_somebody_elses_absence_gives_nothing_away(self):
        """Whoever asks the form's onchange over an absence that is not theirs, as if it were, gets
        neither its texts nor which groups have one."""
        general = 'Secret for everybody'
        leave = self._leave({self.key_a: 'Secret for A'}, general=general)
        announced = self._announce(classwork=general, classwork_texts={self.key_a: 'Secret for A'})
        self.env.invalidate_all()
        spec = {name: {} for name in ('ems_classwork', 'ems_classwork_texts', 'ems_classwork_rows', 'ems_classwork_editable')}
        pending_spec = {name: {} for name in ('classwork', 'classwork_texts', 'classwork_rows')}
        for user in (self.guard_user, self.department_chief):
            for absence, fields_spec in ((leave, spec), (announced, pending_spec)):
                if absence == announced and user == self.department_chief:
                    continue  # the one who announced it
                forged = absence.with_user(user)
                with self.subTest(user=user.name, model=absence._name):
                    self.env.invalidate_all()
                    form = forged.new({'employee_id': user.employee_id.id}, origin=forged)
                    self.assertFalse(form['ems_classwork_texts' if absence == leave else 'classwork_texts'])
                    if absence == leave:
                        self.assertFalse(form.ems_classwork)
                        self.assertFalse(form.ems_classwork_editable)
                    self.env.invalidate_all()
                    try:
                        answer = forged.onchange({'employee_id': user.employee_id.id}, ['employee_id'], fields_spec)
                    except AccessError:
                        continue
                    payload = json.dumps(answer, default=str)
                    self.assertNotIn('Secret', payload)
                    self.assertNotIn(self.key_a, payload)

    # --- announced on the teacher's behalf --------------------------------------------------

    def _announce(self, **vals):
        Pending = self.env['ems.absence_pending']
        bounds = Pending._utc_bounds(self.day, 8, 24)
        return Pending.with_user(self.department_chief).create({
            'employee_id': self.teacher_a.id, 'date_from': bounds[0], 'date_to': bounds[1], **vals})

    def test_an_announced_absence_hands_them_on_to_the_request(self):
        absence = self._announce(classwork='For everybody', classwork_texts={self.key_a: 'For A'})
        self.assertEqual(self._read(8, self.group_a), 'For A')
        absence.write({'classwork_texts': {self.key_b2: 'For B2'}})
        absence.with_user(self.head_of_studies).action_request_justification()
        context = absence.with_user(self.teacher_a_user).action_request_absence()['context']
        expected = {self.key_a: 'For A', self.key_b2: 'For B2'}
        self.assertEqual(context['default_ems_classwork_texts'], expected)
        with self._new_form(**{key: context[key] for key in ('default_ems_classwork', 'default_ems_classwork_texts')}) as form:
            self.assertEqual(form.ems_classwork_texts, expected)
        self.assertEqual(self._stored(form.record), expected)
        self.assertEqual(absence.state, 'linked')
        with self.assertRaises(ValidationError):
            absence.write({'classwork_texts': {self.key_a: 'Too late'}})

    def test_handed_on_to_a_request_filed_without_seeing_it(self):
        self._announce(classwork='For everybody', classwork_texts={self.key_a: 'For A'})
        leave = create_absence(self.env, self.teacher_a, self.day, approve=False)
        self.assertEqual((leave.ems_private_classwork, self._stored(leave)), ('For everybody', {self.key_a: 'For A'}))

    def test_the_requests_own_is_kept(self):
        self._announce(classwork='For everybody', classwork_texts={self.key_a: 'For A'})
        with self._new_form() as form:
            form.ems_classwork_texts = {self.key_b2: 'My own'}
        self.assertEqual(self._stored(form.record), {self.key_b2: 'My own'})
        self.assertFalse(form.record.sudo().ems_private_classwork)

    def test_the_part_left_of_an_announced_absence_keeps_them(self):
        absence = self._announce(classwork='For everybody', classwork_texts={self.key_a: 'For A'})
        create_absence(self.env, self.teacher_a, self.day, 9, 10, approve=False)
        parts = self.env['ems.absence_pending'].search([('employee_id', '=', self.teacher_a.id)])
        self.assertEqual(len(parts), 3)
        self.assertIn(absence, parts)
        self.assertEqual([(part.classwork, self._stored(part)) for part in parts], [('For everybody', {self.key_a: 'For A'})] * 3)

    def test_two_announced_absences_in_one_request(self):
        """What each one says, one after another: a group with its own text in one of them only keeps
        what the other says for all the groups."""
        bounds = self.env['ems.absence_pending']._utc_bounds
        self._announce(date_to=bounds(self.day, 8, 9)[1], classwork='General 1', classwork_texts={self.key_a: 'For A'})
        self._announce(date_from=bounds(self.day, 10, 24)[0], classwork='General 2')
        leave = create_absence(self.env, self.teacher_a, self.day, approve=False)
        self.assertEqual(leave.ems_private_classwork, 'General 1\n\nGeneral 2')
        self.assertEqual(self._stored(leave), {self.key_a: 'For A\n\nGeneral 2'})

    def test_an_announced_absence_only_for_the_teachers_groups_and_by_who_may_edit_it(self):
        with self.assertRaises(AccessError):
            self._announce(classwork_texts={self._key(self.group_c, self.subject): 'Forged'})
        absence = self._announce()
        for user in (self.guard_user, self.teacher_a_user):
            with self.assertRaises(AccessError):
                absence.with_user(user).write({'classwork_texts': {self.key_a: 'Changed'}})

    def test_another_teacher_in_the_form_drops_what_was_for_the_first(self):
        self._schedule_class(self.teacher_b, self.group_a, 'TABC Calendar B', periods=((8, 9),))
        Pending = self.env['ems.absence_pending'].with_user(self.department_chief)
        bounds = Pending._utc_bounds(self.day, 8, 24)
        with Form(Pending.with_context(default_employee_id=self.teacher_a.id, default_date_from=str(bounds[0]),
                                       default_date_to=str(bounds[1]))) as form:
            form.classwork_texts = {self.key_a: 'For A', self.key_b2: 'For B2'}
            form.employee_id = self.teacher_b
            self.assertEqual(form.classwork_texts, {self.key_a: 'For A'})
