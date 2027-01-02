from contextlib import contextmanager
from datetime import date, datetime
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.ems.models.shared.datetime_utils import EmsDatetimeUtils

from .common import create_level_study, create_role_employee, create_role_user


class TestScheduleSyncCourseDates(TransactionCase):
    """Issue #1096: the classes a timetable change creates are dated in the course being taught,
    whatever the month, so the roll-call offers them. Follows the real path: the Schedule tab's save
    (as a Head of Studies) and the roll-call screen's list (as the teacher)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.level, cls.study = create_level_study(cls, 'TSCD')
        cls.subject, cls.other_subject = cls.env['ems.subject'].create([{
            'code': f'TSCD00{number}', 'acronym': f'TSCD{number}', 'name': f'Test Subject {number} (Course Dates)',
            'study_ids': [(6, 0, cls.study.ids)],
        } for number in (1, 2)])
        cls.space, cls.other_space = cls.env['ems.space'].create([{
            'code': f'TSCD-{letter}', 'name': f'Test Space {letter} (Course Dates)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        } for letter in 'AB'])
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TSCD', 'level_id': cls.level.id, 'study_id': cls.study.id, 'space_id': cls.space.id,
        })
        cls.course, cls.next_course = (cls._course(start) for start in (2026, 2027))
        cls.env.company.current_course_id = cls.course
        cls.teacher, cls.colleague = (
            create_role_employee(cls, create_role_user(cls, 'teacher', f'test_tscd_{name}', name=f'Test {name} (Course Dates)')) for name in ('teacher', 'colleague'))
        cls.head_of_studies = create_role_user(cls, 'head_of_studies', 'test_tscd_hos')
        create_role_employee(cls, cls.head_of_studies)

    @classmethod
    def _course(cls, start):
        Course = cls.env['ems.course']
        return Course.search([('start', '=', start)], limit=1) or Course.create({'start': start, 'end': start + 1})

    @contextmanager
    def _today(self, *day):
        now = datetime(*day, 10, tzinfo=self.env['ems.datetime_utils'].current_tz())
        with patch.object(EmsDatetimeUtils, 'get_local_datetime', lambda utils: now):
            yield

    def _cell(self, hour_from=8.0, subject=None, space=None, **extra):
        subject = subject or self.subject
        return {
            'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_from + 1, 'day_period': 'morning',
            'subject_id': subject.id, 'group_ids': self.group.ids, 'space_id': (space or self.space).id,
            'name': subject.acronym, **extra,
        }

    def _save(self, cells, teacher=None):
        calendar = (teacher or self.teacher).resource_calendar_id
        calendar.with_user(self.head_of_studies).apply_schedule_changes(cells)

    def _templates(self, subject=None, teacher=None):
        return self.env['ems.attendance_template'].search([
            ('teacher_ids', 'in', (teacher or self.teacher).ids), ('subject_id', '=', (subject or self.subject).id)])

    def _offered(self, day, teacher=None):
        """The start times of the classes the roll-call screen offers the teacher on `day`."""
        Session = self.env['ems.attendance_session_header'].with_user((teacher or self.teacher).user_id)
        return [entry['start_time'] for entry in Session.get_normal_sessions_and_planned(day)['planned']]

    def _assert_dates(self, templates, start, end):
        self.assertTrue(templates)
        for template in templates:
            self.assertEqual((template.start_date, template.end_date), (date(*start), date(*end)))

    # --- From January on: the current course -------------------------------------------------

    def test_new_class_in_january_is_offered(self):
        with self._today(2027, 1, 11):
            self._save([self._cell()])
            self.assertEqual(self._offered('2027-01-11'), [8.0])
            self._assert_dates(self._templates(), (2026, 9, 1), (2027, 6, 30))

    def test_changes_to_an_existing_class_in_january_keep_its_dates(self):
        with self._today(2026, 9, 7):
            self._save([self._cell(), self._cell(9.0, self.other_subject)])
        template, untouched = self._templates(), self._templates(self.other_subject)
        with self._today(2027, 1, 11):
            # Another hour and another classroom for the first class, nothing for the second.
            self._save([self._cell(10.0, space=self.other_space), self._cell(9.0, self.other_subject)])
            self.assertEqual(self._templates(), template)
            self.assertEqual(self._templates(self.other_subject), untouched)
            self._assert_dates(template | untouched, (2026, 9, 1), (2027, 6, 30))
            self.assertEqual(self._offered('2027-01-11'), [9.0, 10.0])

    def test_class_split_between_two_teachers_in_january_is_offered_to_both(self):
        with self._today(2026, 9, 7):
            self._save([self._cell(), self._cell(9.0)])
        with self._today(2027, 1, 11):
            self._save([self._cell(9.0)], self.colleague)
            self._assert_dates(self._templates(), (2026, 9, 1), (2027, 6, 30))
            self.assertEqual(self._offered('2027-01-11'), [8.0, 9.0])
            self.assertEqual(self._offered('2027-01-11', self.colleague), [9.0])

    def test_class_with_only_one_of_its_dates_set(self):
        with self._today(2027, 1, 11):
            self._save([
                self._cell(date_to=date(2027, 2, 28)),
                self._cell(subject=self.other_subject, date_from=date(2027, 3, 1)),
            ])
            self._assert_dates(self._templates(), (2026, 9, 1), (2027, 2, 28))
            self._assert_dates(self._templates(self.other_subject), (2027, 3, 1), (2027, 6, 30))

    def test_conflicts_between_dated_and_undated_classes_in_january(self):
        Template = self.env['ems.attendance_template']
        undated, dated = {}, {'date_to': date(2027, 2, 28)}
        with self._today(2027, 1, 11):
            self.assertTrue(Template._entry_dates_overlap(self.teacher, undated, self.colleague, dated))

    def test_class_is_offered_from_its_first_day_to_its_last(self):
        with self._today(2027, 1, 11):
            self._save([self._cell(date_from=date(2027, 1, 11), date_to=date(2027, 1, 18))])
        self.assertEqual(
            [self._offered(day) for day in ('2027-01-04', '2027-01-11', '2027-01-18', '2027-01-25')],
            [[], [8.0], [8.0], []])

    # --- Around the end of a course and the beginning of the next one ------------------------

    def test_june_and_the_last_day_belong_to_the_current_course(self):
        for index, day in enumerate(((2027, 6, 14), (2027, 6, 30))):
            with self.subTest(day=day), self._today(*day):
                self._save([self._cell(8.0 + index)])
                self._assert_dates(self._templates(), (2026, 9, 1), (2027, 6, 30))
                self._save([])

    def test_june_schedule_already_in_the_next_course(self):
        """A study moved to the next course before the rest: its teachers' schedules already belong
        to that course while the centre's current one is still the outgoing one."""
        self.teacher.resource_calendar_id.course_id = self.next_course
        with self._today(2027, 6, 28):
            self._save([self._cell()])
            self._assert_dates(self._templates(), (2027, 9, 1), (2028, 6, 30))

    def test_summer_schedules_are_for_the_next_course(self):
        for current in (self.course, self.next_course):
            self.env.company.current_course_id = current
            for day in ((2027, 7, 2), (2027, 8, 30), (2027, 9, 6)):
                with self.subTest(current=current.name, day=day), self._today(*day):
                    self._save([self._cell()])
                    self._assert_dates(self._templates(), (2027, 9, 1), (2028, 6, 30))
                    self.assertEqual(self._offered('2027-09-06'), [8.0])
                    self._save([])

    def test_without_a_current_course(self):
        self.env.company.current_course_id = False
        self.teacher.resource_calendar_id.course_id = False
        for day, start in (((2026, 9, 1), 2026), ((2026, 12, 31), 2026), ((2027, 1, 1), 2026), ((2027, 8, 1), 2027)):
            with self.subTest(day=day), self._today(*day):
                self._save([self._cell()])
                self._assert_dates(self._templates(), (start, 9, 1), (start + 1, 6, 30))
                self._save([])

    def test_the_dates_are_the_ones_of_the_settings(self):
        self.env.company.write({'course_start_month': '9', 'course_start_day': 12,
                                'course_end_month': '6', 'course_end_day': 19})
        courses = self.env['ems.course']
        for day, start in (((2027, 1, 11), 2026), ((2027, 9, 11), 2026), ((2027, 9, 12), 2027)):
            with self.subTest(day=day), self._today(*day):
                self.assertEqual(courses._ems_course_start_year(), start)
        with self._today(2027, 1, 11):
            self._save([self._cell()])
            self._assert_dates(self._templates(), (2026, 9, 12), (2027, 6, 19))

    def test_the_course_dates_must_exist_and_span_two_years(self):
        for values in ({'course_end_day': 31}, {'course_end_month': '10'}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self.env.company.write(values)

    # --- Correcting what was already created (the migration's helper) ------------------------

    def _misdate(self, templates, created='2027-01-12', **dates):
        """Leaves `templates` as a timetable change of January 2027 did before the fix."""
        values = {'start_date': '2027-09-01', 'end_date': '2028-07-01', **dates, 'create_date': created}
        self.env.flush_all()
        self.env.cr.execute(
            f"UPDATE ems_attendance_template SET {', '.join(f'{name} = %s' for name in values)} WHERE id IN %s",
            (*values.values(), templates._ids))
        templates.invalidate_recordset()
        templates.modified(['start_date', 'end_date'])
        self.env.flush_all()

    def _correct(self):
        return self.env['ems.attendance_template']._ems_correct_next_course_dates()

    def test_correction_brings_the_class_back_to_the_roll_call(self):
        with self._today(2027, 1, 11):
            self._save([self._cell(), self._cell(9.0, self.other_subject, date_from=date(2027, 1, 11))])
            template, dated = self._templates(), self._templates(self.other_subject)
            self._misdate(template)
            self._misdate(dated, start_date='2027-01-11')
            self.assertEqual(self._offered('2027-01-18'), [9.0])

            self.assertEqual(self._correct(), template | dated)
            self._assert_dates(template, (2026, 9, 1), (2027, 6, 30))
            self._assert_dates(dated, (2027, 1, 11), (2027, 6, 30))
            self.assertEqual(self._offered('2027-01-18'), [8.0, 9.0])
            self.assertFalse(self._correct())

    def test_correction_leaves_the_rest_alone(self):
        with self._today(2027, 1, 11):
            self._save([
                self._cell(),
                self._cell(9.0, self.other_subject, date_from=date(2027, 9, 1), date_to=date(2028, 6, 30)),
            ])
            self.assertFalse(self._correct(), "a right class, and one dated by hand in the next course")
            template = self._templates()
            self._misdate(template, created='2026-12-15')
            self.assertFalse(self._correct(), "not created since January")
            self._misdate(template)
            self.teacher.resource_calendar_id.course_id = self.next_course
            self.assertFalse(self._correct(), "of a schedule that already belongs to the next course")
        self.teacher.resource_calendar_id.course_id = self.course
        with self._today(2027, 7, 5):
            self.assertFalse(self._correct(), "the next course is the one being prepared")

    def test_correction_logs_the_classrooms_it_finds_taken_twice(self):
        with self._today(2027, 1, 11):
            self._save([self._cell()])
            template = self._templates()
            self._misdate(template)
            self._save([self._cell(subject=self.other_subject)], self.colleague)
            with self.assertLogs('odoo.addons.ems.models.attendance.attendance_template', 'WARNING') as logs:
                self.assertEqual(self._correct(), template)
            self.assertEqual(len(logs.output), 1)
            self._assert_dates(template, (2026, 9, 1), (2027, 6, 30))
            self.assertEqual(self._offered('2027-01-18'), [8.0])
