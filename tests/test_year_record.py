from datetime import date
from types import SimpleNamespace

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from .common import create_level_study, shift_ems_clock, next_student_id


class TestYearRecord(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Course = cls.env['ems.course']
        # The current course is driven by the "Current course" setting
        # (company.current_course_id), which syncs ems.course.is_current.
        cls.current_course = Course.create({'start': 2098, 'end': 2099})
        cls.env.company.current_course_id = cls.current_course
        cls.next_course = Course.search([('is_enrollment_default', '=', True)], limit=1) \
            or Course.create({'start': 2099, 'end': 2100, 'is_enrollment_default': True})

        # Users / employees
        cls.tutor_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Tutor (Year Record)',
            'login': 'test_tutor_for_year_record',
            'groups_id': [(4, cls.env.ref('base.group_user').id), (4, cls.env.ref('ems.group_teacher').id)],
        })
        cls.tutor_employee = cls.env['hr.employee'].create({
            'name': 'Test Tutor (Year Record) Employee',
            'user_id': cls.tutor_user.id,
            'employee_type': 'teacher',
        })
        cls.other_teacher_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Other Teacher (Year Record)',
            'login': 'test_other_teacher_for_year_record',
            'groups_id': [(4, cls.env.ref('base.group_user').id), (4, cls.env.ref('ems.group_teacher').id)],
        })
        # Also a teacher: like real secretariat staff, and the regression case for
        # the tutor rule shadowing the secretary's all-data access.
        cls.secretary_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Secretary (Year Record)',
            'login': 'test_secretary_for_year_record',
            'groups_id': [(4, cls.env.ref('base.group_user').id), (4, cls.env.ref('ems.group_secretary').id),
                          (4, cls.env.ref('ems.group_teacher').id)],
        })

        # Curriculum: one study with two subjects. Subject 1 has a work placement
        # weight (90/10), subject 2 is internal-only (100/0).
        cls.level, cls.study = create_level_study(cls, 'YRL', level={'name': 'Year Record Level'}, study={
            'code': 'YRSTD1', 'acronym': 'YRS', 'name': 'Year Record Study',
        })
        cls.study_no_flow = cls.env['ems.study'].create({
            'code': 'YRSTD2', 'acronym': 'YRNF', 'name': 'Year Record Study No Flow',
            'date': date.today(), 'deprecated': False, 'level_id': cls.level.id,
        })
        cls.subject1 = cls.env['ems.subject'].create({
            'code': 'YRSUB1', 'acronym': 'YRS1', 'name': 'Year Record Subject 1',
            'study_ids': [(4, cls.study.id)],
        })
        cls.subject2 = cls.env['ems.subject'].create({
            'code': 'YRSUB2', 'acronym': 'YRS2', 'name': 'Year Record Subject 2',
            'study_ids': [(4, cls.study.id)],
        })
        cls.outcome1 = cls.env['ems.outcome'].create({
            'code': 'YRSUB1_01RA', 'acronym': 'RA1', 'name': 'Outcome 1', 'subject_id': cls.subject1.id,
        })
        cls.outcome2 = cls.env['ems.outcome'].create({
            'code': 'YRSUB1_02RA', 'acronym': 'RA2', 'name': 'Outcome 2', 'subject_id': cls.subject1.id,
        })
        cls.outcome3 = cls.env['ems.outcome'].create({
            'code': 'YRSUB2_01RA', 'acronym': 'RA1', 'name': 'Outcome 3', 'subject_id': cls.subject2.id,
        })
        cls.planning1 = cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': cls.subject1.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': cls.outcome1.id, 'ponderation': 60.0}),
                (0, 0, {'outcome_id': cls.outcome2.id, 'ponderation': 40.0}),
            ],
        })
        cls.planning2 = cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': cls.subject2.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [
                (0, 0, {'outcome_id': cls.outcome3.id, 'ponderation': 100.0}),
            ],
        })

        # Groups (tutored first year + a second year for promotion scenarios)
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.tutor_employee.id, 'shift': 'morning',
        })
        cls.group2 = cls.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id,
        })
        cls.group_no_flow = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study_no_flow.id,
        })
        # Enrollment template makes cls.study a "flow" study.
        cls.template = cls.env['sale.order.template'].create({
            'name': 'Year Record Enrollment Template', 'ems_study_id': cls.study.id,
            'study_year': 1,
        })

    # --- helpers -------------------------------------------------------------

    def _student(self, name, **vals):
        return self.env['res.partner'].create(dict(
            {'name': name, 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': self.group.id}, **vals))

    def _frozen(self, student, course=None):
        return self.env['ems.student.year_record'].search([
            ('student_id', '=', student.id),
            ('course_id', '=', (course or self.current_course).id)])

    def _enroll(self, student, subject):
        self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})

    def _session(self, subject, grade_round="1"):
        return self.env['ems.grade_subject'].create({
            'group_id': self.group.id, 'subject_id': subject.id, 'round': grade_round})

    def _score(self, session, student, scores):
        """Write {outcome: score} on the session's lines for the student."""
        for outcome, score in scores.items():
            line = session.grade_outcome_line_ids.filtered(
                lambda l: l.student_id == student and l.outcome_id == outcome)
            line.write({'score': score, 'is_scored': True})

    def _generate(self, student, course=None):
        return self.env['ems.student.year_record'].generate_for_students(
            student, course or self.current_course)

    def _graded_student(self, name='Graded Student'):
        """A student with subject1 scored over two rounds (RA1=6 r1; RA2=4 r1, 5 r2)
        and subject2 fully passed (RA3=7 r1)."""
        student = self._student(name)
        self._enroll(student, self.subject1)
        self._enroll(student, self.subject2)
        session1 = self._session(self.subject1, grade_round="1")
        session1.fill_students()
        self._score(session1, student, {self.outcome1: 6, self.outcome2: 4})
        session2 = self._session(self.subject1, grade_round="2")
        session2.fill_students()
        self._score(session2, student, {self.outcome2: 5})
        session3 = self._session(self.subject2, grade_round="1")
        session3.fill_students()
        self._score(session3, student, {self.outcome3: 7})
        return student

    # --- model basics --------------------------------------------------------

    def test_create_valid_and_display_name(self):
        student = self._student('Basic Student')
        record = self.env['ems.student.year_record'].create({
            'student_id': student.id, 'course_id': self.current_course.id})
        self.assertTrue(record)
        self.assertIn('Basic Student', record.display_name)
        self.assertIn(self.current_course.name, record.display_name)

    def test_required_fields(self):
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['ems.student.year_record'].create({'course_id': self.current_course.id})
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['ems.student.year_record'].create({'student_id': self._student('R').id})

    def test_unique_student_course(self):
        student = self._student('Unique Student')
        self.env['ems.student.year_record'].create({
            'student_id': student.id, 'course_id': self.current_course.id})
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['ems.student.year_record'].create({
                'student_id': student.id, 'course_id': self.current_course.id})

    def test_legacy_grade_outcome_removed(self):
        self.assertNotIn('ems.grade_outcome', self.env)

    # --- generation: header --------------------------------------------------

    def test_generate_header_snapshot(self):
        student = self._student('Header Student')
        record = self._generate(student)
        self.assertEqual(record.student_id, student)
        self.assertEqual(record.course_id, self.current_course)
        self.assertEqual(record.study_id, self.study)
        self.assertEqual(record.study_name, self.study.display_name)
        self.assertEqual(record.level_id, self.level)
        self.assertEqual(record.group_id, self.group)
        self.assertEqual(record.group_name, self.group.name)
        self.assertEqual(record.tutor_id, self.tutor_employee)
        self.assertEqual(record.tutor_name, self.tutor_employee.name)
        self.assertEqual(record.shift, 'morning')
        self.assertIn(record, student.year_record_ids)

    def test_generate_is_idempotent(self):
        student = self._graded_student('Idempotent Student')
        record1 = self._generate(student)
        subjects1 = len(record1.subject_record_ids)
        record2 = self._generate(student)
        self.assertEqual(record1, record2)
        self.assertEqual(self.env['ems.student.year_record'].search_count(
            [('student_id', '=', student.id), ('course_id', '=', self.current_course.id)]), 1)
        self.assertEqual(len(record2.subject_record_ids), subjects1)

    def test_regenerate_refreshes_copied_values(self):
        student = self._graded_student('Refresh Student')
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject2)
        self.assertEqual(subject_rec.internal_grade, 7)
        # The teacher rectifies the grade; regeneration picks up the new value.
        session = self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', self.subject2.id)])
        self._score(session, student, {self.outcome3: 9})
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject2)
        self.assertEqual(subject_rec.internal_grade, 9)

    # --- generation: subjects and outcomes ------------------------------------

    def test_generate_copies_last_round_subject_line(self):
        student = self._graded_student()
        record = self._generate(student)
        self.assertEqual(len(record.subject_record_ids), 2)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        # Frozen weights from the planning.
        self.assertEqual(subject_rec.internal_weight, 90.0)
        self.assertEqual(subject_rec.external_weight, 10.0)
        # Last round (2): RA1=6 (carried), RA2=5 -> internal = (6*60 + 5*40) / 100 = 5.6 -> 6
        self.assertEqual(subject_rec.internal_grade, 6)
        self.assertEqual(subject_rec.subject_name, self.subject1.display_name)
        self.assertEqual(subject_rec.group_name, self.group.name)

    def test_generate_copies_the_optative_group_name(self):
        """A subject graded in an optative group (a generic 'Optativa 1r ESO' subject shared by
        every optative offered) keeps which optative it was, through the group's name."""
        student = self._student('Optative Student')
        optative_group = self.env['ems.group'].create({
            'group_type': 'reinforcement', 'name': 'YR Optative Theatre',
        })
        self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': optative_group.id, 'subject_id': self.subject2.id})
        session = self.env['ems.grade_subject'].create({
            'group_id': optative_group.id, 'subject_id': self.subject2.id, 'round': '1'})
        session.fill_students()
        self._score(session, student, {self.outcome3: 7})
        record = self._generate(student)
        self.assertEqual(record.subject_record_ids.group_name, 'YR Optative Theatre')
        optative_group.name = 'YR Optative Renamed'
        self.assertEqual(record.subject_record_ids.group_name, 'YR Optative Theatre')

    def test_generate_state_passed_and_final_pending(self):
        student = self._graded_student()
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        # All RAs resolved >= 5 -> passed, even though the EM is not scored yet.
        self.assertEqual(subject_rec.state, 'passed')
        self.assertFalse(subject_rec.has_final)
        self.assertTrue(subject_rec.final_pending)

    def test_generate_no_external_weight_final_complete(self):
        student = self._graded_student()
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject2)
        self.assertEqual(subject_rec.state, 'passed')
        self.assertEqual(subject_rec.external_weight, 0.0)
        self.assertTrue(subject_rec.has_final)
        self.assertEqual(subject_rec.final_grade, 7)
        self.assertFalse(subject_rec.final_pending)

    def test_generate_state_failed(self):
        student = self._student('Failed Student')
        self._enroll(student, self.subject1)
        session = self._session(self.subject1, grade_round="1")
        session.fill_students()
        self._score(session, student, {self.outcome1: 3, self.outcome2: 6})
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        self.assertEqual(subject_rec.state, 'failed')
        # The failed outcome makes the grade definitive; only the placement stays to be done.
        self.assertEqual((subject_rec.has_final, subject_rec.final_grade), (True, 4))
        self.assertTrue(subject_rec.final_pending)

    def test_generate_state_failed_when_unscored(self):
        student = self._student('Unscored Student')
        self._enroll(student, self.subject1)
        session = self._session(self.subject1, grade_round="1")
        session.fill_students()
        self._score(session, student, {self.outcome1: 6})  # outcome2 never scored
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        self.assertEqual(subject_rec.state, 'failed')

    def test_generate_outcome_rounds(self):
        student = self._graded_student()
        record = self._generate(student)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        self.assertEqual(len(subject_rec.outcome_record_ids), 2)
        ra2 = subject_rec.outcome_record_ids.filtered(lambda o: o.outcome_id == self.outcome2)
        self.assertEqual(ra2.round1_score, 4)
        self.assertTrue(ra2.round1_is_scored)
        self.assertEqual(ra2.round2_score, 5)
        self.assertTrue(ra2.round2_is_scored)
        self.assertFalse(ra2.round3_is_scored)
        # Resolved grade = last scored round.
        self.assertEqual(ra2.final_score, 5)
        self.assertTrue(ra2.final_is_scored)
        self.assertEqual(ra2.weight, 40.0)
        self.assertEqual(ra2.outcome_name, self.outcome2.display_name)

    # --- generation: attendance ------------------------------------------------

    def test_generate_attendance(self):
        today = shift_ems_clock(self).date()
        student = self._student('Attendance Student')
        # A graded subject, so the record gets a subject line to carry the per-subject rate.
        self._enroll(student, self.subject1)
        grade_subject = self._session(self.subject1, grade_round="1")
        grade_subject.fill_students()
        self._score(grade_subject, student, {self.outcome1: 6, self.outcome2: 6})
        space_type = self.env['ems.space_type'].create({'name': 'Year Record Space Type'})
        work_location = self.env['hr.work.location'].create({
            'name': 'Year Record Work Location', 'address_id': self.env.company.partner_id.id})
        space = self.env['ems.space'].create({
            'code': 'YRS-SPACE', 'name': 'Year Record Space',
            'space_type_id': space_type.id, 'work_location_id': work_location.id})
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [self.tutor_employee.id])],
            'study_ids': [(6, 0, [self.study.id])], 'subject_id': self.subject1.id,
            'group_ids': [(6, 0, [self.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2098, 12, 31),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': str(today.weekday()),
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
        })
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': today,
            'mode': 'manual', 'session_teacher_id': self.tutor_employee.id,
        })
        for xmlid in ('attendance_status_attended', 'attendance_status_delayed', 'attendance_status_issue', 'attendance_status_miss'):
            self.env['ems.attendance_session_line'].create({
                'attendance_session_id': session.id, 'student_id': student.id,
                'status_id': self.env.ref(f'ems.{xmlid}').id})
        self.env['ems.attendance_issue_student'].create({'student_id': student.id})
        record = self._generate(student)
        # 3 of 4 lines count as assistance ('a_' prefix).
        self.assertEqual(record.attendance_rate, 75.0)
        self.assertEqual(record.attendance_issue_count, 1)
        subject_rec = record.subject_record_ids.filtered(lambda s: s.subject_id == self.subject1)
        self.assertEqual(subject_rec.attendance_rate, 75.0)

    # --- generation: academic result -------------------------------------------

    def test_academic_result_withdrawn(self):
        student = self._student('Withdrawn Student', exit_type='withdrawal',
                                exit_course_id=self.current_course.id,
                                exit_date=date.today())
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'withdrawn')
        self.assertEqual(record.exit_type, 'withdrawal')
        self.assertFalse(record.title_obtained)

    def test_academic_result_graduated(self):
        student = self._student('Graduated Student', has_graduated=True,
                                exit_type='graduation',
                                exit_course_id=self.current_course.id)
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'full')
        self.assertTrue(record.title_obtained)

    def test_academic_result_promotes_full(self):
        student = self._graded_student('Promoted Student')
        order = self.env['sale.order'].create({
            'partner_id': student.id, 'ems_course_id': self.next_course.id,
            'ems_study_id': self.study.id, 'ems_group_id': self.group2.id})
        order.write({'state': 'sale'})
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'full')
        self.assertFalse(record.title_obtained)

    def test_academic_result_promotes_partial(self):
        student = self._student('Partial Student')
        self._enroll(student, self.subject1)
        session = self._session(self.subject1, grade_round="1")
        session.fill_students()
        self._score(session, student, {self.outcome1: 3, self.outcome2: 6})
        order = self.env['sale.order'].create({
            'partner_id': student.id, 'ems_course_id': self.next_course.id,
            'ems_study_id': self.study.id, 'ems_group_id': self.group2.id})
        order.write({'state': 'sale'})
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'partial')

    def test_academic_result_repeating_same_year(self):
        student = self._graded_student('Repeating Student')
        order = self.env['sale.order'].create({
            'partner_id': student.id, 'ems_course_id': self.next_course.id,
            'ems_study_id': self.study.id, 'ems_group_id': self.group.id})
        order.write({'state': 'sale'})
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'repeating')

    def test_academic_result_repeating_no_enrollment_flow_study(self):
        student = self._student('Missing Student')
        record = self._generate(student)
        self.assertEqual(record.academic_result, 'repeating')

    def test_academic_result_empty_without_flow(self):
        student = self.env['res.partner'].create({
            'name': 'No Flow Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group_no_flow.id})
        record = self._generate(student)
        self.assertFalse(record.academic_result)

    # --- withdrawal wizard integration ------------------------------------------

    def test_withdrawal_generates_year_record(self):
        student = self._graded_student('Withdrawal Wizard Student')
        wizard = self.env['ems.withdrawal_wizard'].with_context(
            active_ids=[student.id]).create({'exit_date': date.today()})
        wizard.action_apply()
        self.assertEqual(student.contact_type, 'withdrawal')
        self.assertFalse(student.main_group_id)
        record = self.env['ems.student.year_record'].search([
            ('student_id', '=', student.id), ('course_id', '=', self.current_course.id)])
        self.assertEqual(len(record), 1)
        # The record kept the group snapshot even though the student was detached.
        self.assertEqual(record.group_id, self.group)
        self.assertEqual(record.study_id, self.study)
        self.assertEqual(record.academic_result, 'withdrawn')
        self.assertEqual(record.exit_type, 'withdrawal')
        self.assertEqual(len(record.subject_record_ids), 2)

    # --- access ------------------------------------------------------------------

    # --- a frozen record is never overwritten with nothing ------------------

    def test_regenerating_without_a_group_keeps_the_frozen_record(self):
        """The transition detaches the student and deletes the live grades, so a later
        regeneration would read an empty group and wipe what it had just frozen. It is
        the withdrawal wizard's normal path: the manual tells you to register the
        leavers AFTER applying the transition."""
        student = self._student('YR Frozen')
        self._enroll(student, self.subject1)
        session = self._session(self.subject1)
        session.fill_students()
        self._score(session, student, {self.outcome1: 8, self.outcome2: 8})
        Record = self.env['ems.student.year_record']
        Record.generate_for_students(student, self.current_course)
        before = self._frozen(student)
        self.assertEqual(before.group_id, self.group)
        self.assertTrue(before.subject_record_ids)

        # What the transition leaves behind: no group, no live grade lines.
        student.main_group_id = False
        self.env['ems.grade_outcome_line'].search([('student_id', '=', student.id)]).unlink()
        self.env['ems.grade_subject_line'].search([('student_id', '=', student.id)]).unlink()

        Record.generate_for_students(student, self.current_course)
        after = self._frozen(student)
        self.assertEqual(after, before)
        self.assertEqual(after.group_id, self.group)
        self.assertTrue(after.subject_record_ids)

    def test_a_student_with_no_group_and_no_record_still_gets_one(self):
        """Refusing to overwrite must not turn into refusing to record an exit."""
        student = self._student('YR No Group', main_group_id=False)
        record = self.env['ems.student.year_record'].generate_for_students(student, self.current_course)
        self.assertTrue(record)
        self.assertFalse(record.group_id)

    def test_an_explicit_group_still_refreshes_the_record(self):
        """freeze_on_leaving() passes the origin group, so the guard must not stop it."""
        student = self._student('YR Explicit')
        Record = self.env['ems.student.year_record']
        Record.generate_for_students(student, self.current_course)
        student.main_group_id = False
        Record.generate_for_students(student, self.current_course, group=self.group)
        self.assertEqual(self._frozen(student).group_id, self.group)

    # --- a saved year is not replaced by one with less data (issue #1106) -------

    def _scored_record(self, name):
        """A student with a graded subject, and the record frozen from it."""
        student = self._student(name)
        self._enroll(student, self.subject1)
        session = self._session(self.subject1)
        session.fill_students()
        self._score(session, student, {self.outcome1: 8, self.outcome2: 8})
        return student, self._generate(student)

    def _clear_live_grades(self, student):
        for model in ('ems.grade_outcome_line', 'ems.grade_subject_line'):
            self.env[model].search([('student_id', '=', student.id)]).unlink()

    def test_a_closed_year_is_not_regenerated(self):
        """Closed: the course is not the current one any more, or its study has transitioned."""
        student, record = self._scored_record('YR Closed')
        subjects = record.subject_record_ids
        self._clear_live_grades(student)
        self.group.study_id.transition_state = 'transitioned'
        self.assertEqual(self._generate(student), record)
        self.assertEqual(record.subject_record_ids, subjects)
        self.group.study_id.transition_state = 'active'
        self.env.company.current_course_id = self.env['ems.course'].create({'start': 2190, 'end': 2191})
        self.assertEqual(self._generate(student), record)
        self.assertEqual(record.subject_record_ids, subjects)

    def test_a_running_year_is_refreshed(self):
        student, record = self._scored_record('YR Running')
        lines = self.env['ems.grade_outcome_line'].search([('student_id', '=', student.id)])
        lines.write({'score': 9})
        self._generate(student)
        self.assertEqual(set(record.subject_record_ids.outcome_record_ids.mapped('final_score')), {9})

    def test_grades_with_nothing_live_behind_are_kept(self):
        student, record = self._scored_record('YR Nothing Live')
        subjects, group = record.subject_record_ids, record.group_id
        self._clear_live_grades(student)
        self._generate(student)
        self.assertEqual(record.subject_record_ids, subjects)
        self.assertEqual(record.group_id, group)

    def test_a_student_back_after_leaving_keeps_the_earlier_grades(self):
        """Withdrawn and enrolled again in the same course: the withdrawal deleted the grades of
        the first months, which only the record has, and the rest of the year adds to them."""
        student, record = self._scored_record('YR Back')
        student.write({'exit_type': 'withdrawal', 'exit_course_id': self.current_course.id})
        self._generate(student)
        self.assertEqual(record.academic_result, 'withdrawn')
        self._clear_live_grades(student)
        student.write({'exit_type': False, 'exit_course_id': False})
        self._enroll(student, self.subject2)
        session = self._session(self.subject2)
        session.fill_students()
        self._generate(student)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject1 | self.subject2)
        earlier = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject1)
        self.assertEqual(earlier.outcome_record_ids.mapped('final_score'), [8, 8])
        self.assertFalse(record.exit_type)
        self.assertNotEqual(record.academic_result, 'withdrawn')

    def test_access_any_teacher_reads_every_students_record(self):
        """Issue #393 widened this from tutor-scoped to centre-wide: the centre considers a
        student's academic history necessary information for the whole teaching community, so a
        teacher who tutors nobody reads it too. Writing is still refused - see
        test_access_teacher_cannot_write."""
        student = self._student('Access Student')
        record = self._generate(student)
        for user in (self.tutor_user, self.other_teacher_user):
            with self.subTest(user=user.login):
                self.assertIn(record, self.env['ems.student.year_record'].with_user(
                    user).search([]))
                self.assertTrue(record.with_user(user).read(['student_id']))

    def test_access_secretary_can_adjust_result(self):
        student = self._graded_student('Secretary Access Student')
        record = self._generate(student)
        # Reads all records even without tutoring anyone (secretary rule beats the
        # tutor restriction that would otherwise apply to a secretary-teacher).
        self.assertIn(record, self.env['ems.student.year_record'].with_user(
            self.secretary_user).search([]))
        self.assertTrue(record.subject_record_ids.with_user(self.secretary_user).read(['state']))
        record.with_user(self.secretary_user).write({'academic_result': 'partial'})
        self.assertEqual(record.academic_result, 'partial')
        with self.assertRaises(AccessError):
            record.with_user(self.secretary_user).unlink()

    def test_access_teacher_cannot_write(self):
        student = self._student('Teacher Write Student')
        record = self._generate(student)
        with self.assertRaises(AccessError):
            record.with_user(self.tutor_user).write({'academic_result': 'full'})

    # --- a module without a final grade (issue #933) --------------------------

    def _history_subject(self, scores, external_weight=10.0, **vals):
        """An archived module whose outcomes carry `scores` (None: not graded)."""
        student = self._student('Pending Grade Student')
        record = self.env['ems.student.year_record'].create({
            'student_id': student.id, 'course_id': self.current_course.id})
        graded = [score for score in scores if score is not None]
        passed = len(graded) == len(scores) and all(score >= 5 for score in graded)
        internal = int(sum(graded) / len(graded) + 0.5) if graded else 0
        if graded and not passed:
            internal = min(internal, 4)
        return self.env['ems.student.year_record.subject'].create(dict({
            'record_id': record.id, 'subject_name': 'Pending Grade Subject',
            'internal_weight': 100.0 - external_weight, 'external_weight': external_weight,
            'internal_grade': internal, 'state': 'passed' if passed else 'failed',
            'outcome_record_ids': [(0, 0, {
                'outcome_name': f'RA{index}', 'weight': 100.0 / len(scores),
                'final_score': score or 0, 'final_is_scored': score is not None,
            }) for index, score in enumerate(scores, 1)],
        }, **vals))

    def _display(self, subject_record):
        record = subject_record.with_context(lang='en_US')
        return record.result_state, record.final_display

    def test_display_placement_pending_reads_pq(self):
        self.assertEqual(self._display(self._history_subject([7, 8])), ('pending', 'PQ'))

    def test_display_incomplete_stays_not_passed_without_grade(self):
        self.assertEqual(self._display(self._history_subject([7, None])), ('failed', ''))

    def test_display_final_grade(self):
        subject_record = self._history_subject([4, 4], final_grade=4, has_final=True)
        self.assertEqual(self._display(subject_record), ('failed', '4'))

    def test_incomplete_module_gets_no_final_from_the_placement(self):
        subject_record = self._history_subject([3, None])
        subject_record.apply_external_grade(8)
        self.assertFalse(subject_record.has_final)
        self.assertEqual(subject_record.state, 'failed')

    def test_incomplete_module_gets_no_final_when_recomputed(self):
        subject_record = self._history_subject([3, None])
        subject_record._recompute_from_outcomes()
        self.assertFalse(subject_record.has_final)

    def test_complete_failed_module_is_final_with_the_placement_pending(self):
        subject_record = self._history_subject([3, 4])
        subject_record._recompute_from_outcomes()
        self.assertEqual(self._display(subject_record), ('failed', '4'))
        self.assertTrue(subject_record.final_pending)

    def test_incomplete_module_gets_no_final_when_a_convalidation_is_revoked(self):
        subject_record = self._history_subject([3, None], external_weight=0.0)
        line = SimpleNamespace(
            grade_type='grade', convalidation_id=SimpleNamespace(name='CONV'), _ems_resolved_grade=lambda: 6,
            _ems_grade_mirror=lambda: {'is_convalidated': True, 'convalidation_grade': 6})
        subject_record._ems_set_convalidated(line)
        self.assertTrue(subject_record.has_final)
        subject_record._ems_set_convalidated(self.env['ems.convalidation.line'])
        self.assertFalse(subject_record.has_final)

    def test_outcomes_are_listed_in_the_curriculum_order(self):
        # RA2 before RA10 (issue #934), which their names alone would not give.
        outcomes = self.env['ems.outcome'].create([{
            'code': f'YRSUB1_{number:02d}RA', 'acronym': f'RA{number}', 'name': 'Ordered',
            'subject_id': self.subject1.id,
        } for number in (10, 3)])
        subject_record = self._history_subject([])
        subject_record.write({'outcome_record_ids': [
            (0, 0, {'outcome_id': outcome.id, 'outcome_name': outcome.display_name}) for outcome in outcomes]})
        subject_record.invalidate_recordset(['outcome_record_ids'])
        self.assertEqual(subject_record.outcome_record_ids.outcome_id.mapped('acronym'), ['RA3', 'RA10'])

    def test_a_module_not_sat_reads_np_until_it_is_reviewed(self):
        # Issue #934: no final grade, whatever the work placement; a grade review gives it one.
        subject_record = self._history_subject([7, None], is_not_sat=True)
        self.assertEqual(self._display(subject_record), ('failed', 'NP'))
        subject_record.apply_external_grade(8)
        self.assertEqual(self._display(subject_record), ('failed', 'NP'))
        subject_record.outcome_record_ids.write({'final_score': 6, 'final_is_scored': True})
        subject_record._recompute_from_outcomes()
        self.assertFalse(subject_record.is_not_sat)
        self.assertNotEqual(subject_record.final_display, 'NP')

    def test_centre_grade_only_exists_once_something_is_graded(self):
        # Issue #934: the views leave it blank instead of showing a 0 nobody gave.
        self.assertFalse(self._history_subject([None, None]).has_internal_grade)
        self.assertTrue(self._history_subject([0, None]).has_internal_grade)
        self.assertTrue(self._history_subject([None], internal_grade=6).has_internal_grade)

    def test_display_placement_grade_pq_until_graded(self):
        # Issue #1079: "PQ" while the placement is to be graded, empty in a module without one.
        without_placement = self._history_subject([7, 8], external_weight=0).with_context(lang='en_US')
        self.assertEqual(without_placement.external_display, "")
        subject_record = self._history_subject([7, 8]).with_context(lang='en_US')
        self.assertEqual(subject_record.external_display, "PQ")
        subject_record.apply_external_grade(0)
        self.assertEqual(subject_record.external_display, "0")
