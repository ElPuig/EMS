from datetime import date

from odoo.tests.common import HttpCase, tagged

from .common import create_level_study, create_role_employee, create_role_user, shift_ems_clock, next_student_id


@tagged('post_install', '-at_install')
class TestAttendanceSessionTour(HttpCase):
    """Roll-call ('Current') screen: covers what attendance_passlist_tour.js and
    attendance_status_tour.js don't - the same-day continuation (double period) banner and
    auto-copy, sorting, deleting a session, and guard mode (starting + marking a colleague's
    not-yet-started slot, with no delete button offered)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = shift_ems_clock(cls).date()
        # The tour checks the "Justified" status can't be picked by hand (issue #587).
        cls.env.company.attendance_manual_justified = False
        cls.level, cls.study = create_level_study(
            cls, 'TASG', level={'name': 'Test Level (Attendance Session Guard Tour)'},
            study={'code': 'TASG001', 'name': 'Test Study (Attendance Session Guard Tour)', 'date': cls.today},
        )
        cls.subject = cls.env['ems.subject'].create({
            'code': 'TASG001', 'acronym': 'TASG', 'name': 'Attendance Session Guard Tour Subject',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TASG', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'name': 'Attendance Session Guard Tour Group',
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'TASG-A', 'name': 'Test Space (Attendance Session Guard Tour)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })

        # Real teacher login, not admin - same reasoning as test_attendance_passlist_tour.py:
        # starting a session via the button resolves session_teacher_id from the clicking
        # user's own hr.employee (employee_type == 'teacher' required). This same teacher
        # plays double duty: owner of the two continuation periods, AND the one covering the
        # colleague's slot in Guard mode - both are genuine, independent uses of one real login.
        cls.teacher_user = create_role_user(
            cls, 'teacher', 'test_teacher_attendance_session_guard_tour',
            name='Attendance Session Guard Tour Teacher')
        cls.teacher_employee = create_role_employee(
            cls, cls.teacher_user, name='Attendance Session Guard Tour Teacher')
        # The colleague being covered in Guard mode never logs in - only their hr.employee
        # and schedule need to exist for get_guard_planned() to surface it to someone else.
        cls.other_employee = cls.env['hr.employee'].create({
            'name': 'Attendance Session Guard Tour Colleague', 'employee_type': 'teacher',
        })

        # Distinct firstname/lastname order on purpose (Zoe Aguilar / Ana Bosch) so the
        # lastname-vs-name sort actually produces two different orderings - a sort test that
        # can't tell the two apart would pass by accident either way.
        cls.student1 = cls.env['res.partner'].create({
            'name': 'Zoe Aguilar', 'firstname': 'Zoe', 'lastname': 'Aguilar',
            'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
        })
        cls.student2 = cls.env['res.partner'].create({
            'name': 'Ana Bosch', 'firstname': 'Ana', 'lastname': 'Bosch',
            'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
        })

        # Ana Bosch is justified for the whole day: the tour marks her as attending and undoes it (issue #811).
        cls.env['ems.attendance_justification'].create({
            'teacher_id': cls.teacher_employee.id, 'student_ids': [(6, 0, cls.student2.ids)], 'day': cls.today,
        })

        cls.template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.teacher_employee.id])],
            'study_ids': [(6, 0, [cls.study.id])], 'subject_id': cls.subject.id,
            'group_ids': [(6, 0, [cls.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        weekday = str(cls.today.weekday())
        # Two back-to-back periods on the same template/day, deliberately NOT started here
        # (must stay "planned" so the tour drives onStartSession() for both, exercising the
        # continuation check - which compares this period's start against the *previous*
        # period's own end_time - for real, not just at the TransactionCase level).
        cls.schedule1 = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': weekday,
            'start_time': 8.0, 'end_time': 9.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id, cls.student2.id])],
        })
        cls.schedule2 = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.template.id, 'weekday': weekday,
            'start_time': 9.0, 'end_time': 10.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id, cls.student2.id])],
        })

        cls.guard_template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.other_employee.id])],
            'study_ids': [(6, 0, [cls.study.id])], 'subject_id': cls.subject.id,
            'group_ids': [(6, 0, [cls.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        # Unlike normal/Manual mode, Guard mode has no date/time override of its own - it always
        # filters both get_guard_sessions()/get_guard_planned()'s results down to whatever
        # matches the server's clock (_isCurrentSlot() in attendance_session_view.js). That clock is
        # set to 10:00 (shift_ems_clock), inside this slot, whatever time the test runs at.
        cls.guard_schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': cls.guard_template.id, 'weekday': weekday,
            'start_time': 0.0, 'end_time': 23.0, 'space_id': cls.space.id,
            'student_ids': [(6, 0, [cls.student1.id])],
        })

    def test_attendance_session_continuation_sort_and_delete_tour(self):
        self.start_tour("/odoo", "ems_attendance_session_continuation", login="test_teacher_attendance_session_guard_tour")

        # The second period's session was deleted at the end of the tour - only the first
        # period's remains.
        sessions = self.env['ems.attendance_session_header'].search([
            ('attendance_schedule_id', 'in', [self.schedule1.id, self.schedule2.id]),
        ])
        self.assertEqual(sessions.attendance_schedule_id, self.schedule1)

        line1 = sessions.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        self.assertEqual(line1.status_id, self.env.ref('ems.attendance_status_delayed'))

    def test_attendance_session_guard_tour(self):
        self.start_tour("/odoo", "ems_attendance_session_guard", login="test_teacher_attendance_session_guard_tour")

        session = self.env['ems.attendance_session_header'].search([
            ('attendance_schedule_id', '=', self.guard_schedule.id),
        ])
        self.assertEqual(len(session), 1)
        self.assertEqual(session.session_teacher_id, self.teacher_employee)
        self.assertEqual(session.template_teacher_ids, self.other_employee)

        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_delayed'))

    def test_attendance_session_guard_cover_tour(self):
        # Created here, not in setUpClass: it would add the colleague's class to every other tour.
        self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': 9.5, 'hour_to': 10.5, 'absent_employee_id': self.other_employee.id,
            'group_id': self.group.id, 'cover_type': 'guard', 'guard_employee_id': self.teacher_employee.id,
        })
        self.start_tour("/odoo", "ems_attendance_session_guard_cover", login="test_teacher_attendance_session_guard_tour")

        session = self.env['ems.attendance_session_header'].search([
            ('attendance_schedule_id', '=', self.guard_schedule.id),
        ])
        self.assertEqual(session.session_teacher_id, self.teacher_employee)
        line = session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student1)
        self.assertEqual(line.status_id, self.env.ref('ems.attendance_status_delayed'))

    def test_attendance_session_moved_tour(self):
        """Issue #661: the teacher's 12:00 class was moved to the hour the colleague left (now)."""
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': self.template.id, 'weekday': str(self.today.weekday()),
            'start_time': 12.0, 'end_time': 13.0, 'space_id': self.space.id,
            'student_ids': [(6, 0, [self.student1.id])],
        })
        self.env['ems.absence_cover'].create({
            'date': self.today, 'hour_from': 9.5, 'hour_to': 10.5, 'absent_employee_id': self.other_employee.id,
            'group_id': self.group.id, 'cover_type': 'arrangement', 'arrangement_type': 'move',
            'guard_employee_id': self.teacher_employee.id, 'vacated_hour_from': 12.0, 'vacated_hour_to': 13.0,
        })
        login = "test_teacher_attendance_session_guard_tour"
        self.start_tour("/odoo", "ems_attendance_session_moved", login=login)

        session = self.env['ems.attendance_session_header'].search([('attendance_schedule_id', '=', schedule.id)])
        self.assertEqual((session.start_time, session.end_time), (9.5, 10.5))
        self.start_tour(
            f"/odoo/action-ems.action_attendance_session_tree/{session.id}", "ems_attendance_session_moved_form", login=login)

    def test_attendance_session_remove_line_tour(self):
        self.start_tour("/odoo", "ems_attendance_session_remove_line", login="test_teacher_attendance_session_guard_tour")

        session = self.env['ems.attendance_session_header'].search([
            ('attendance_schedule_id', '=', self.schedule1.id),
        ])
        lines = session.with_context(active_test=False).attendance_session_line_ids
        self.assertEqual(len(lines), 2)
        self.assertFalse(lines.filtered(lambda l: l.student_id == self.student2).active)
        self.assertTrue(lines.filtered(lambda l: l.student_id == self.student1).active)

    def test_attendance_session_avatar_zoom_tour(self):
        self.start_tour("/odoo", "ems_attendance_session_avatar_zoom", login="test_teacher_attendance_session_guard_tour")

    def test_attendance_session_removed_line_form_tour(self):
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': self.schedule1.id, 'date': self.today,
            'mode': 'scheduled', 'session_teacher_id': self.teacher_employee.id,
        })
        session.attendance_session_line_ids.filtered(lambda l: l.student_id == self.student2).active = False
        self.start_tour(
            f"/odoo/action-ems.action_attendance_session_tree/{session.id}",
            "ems_attendance_session_removed_line_form", login="test_teacher_attendance_session_guard_tour")

    def test_attendance_session_admin_start_tour(self):
        admin_user = create_role_user(
            self, 'academic_admin', 'test_admin_attendance_session_tour',
            name='Attendance Session Tour Admin')
        create_role_employee(self, admin_user, employee_type='asp', name='Attendance Session Tour Admin')
        self.start_tour("/odoo", "ems_attendance_session_admin_start", login="test_admin_attendance_session_tour")

        session = self.env['ems.attendance_session_header'].search([
            ('attendance_schedule_id', '=', self.schedule1.id),
        ])
        self.assertEqual(session.session_teacher_id, self.teacher_employee)

