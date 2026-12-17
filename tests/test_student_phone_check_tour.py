from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from .common import (
    create_level_study, create_role_employee, create_role_user, mock_outgoing_email, next_student_id,
    shift_ems_clock,
)


@tagged('post_install', '-at_install')
class TestStudentPhoneCheckTour(HttpCase):
    """Issue #463. The teacher marks the phones from the roll-call; the least-privileged role that
    takes a roll-call is a teacher, so that is who logs in."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = shift_ems_clock(cls).date()
        mock_outgoing_email(cls)
        cls.level, cls.study = create_level_study(cls, 'TPT', study={'date': cls.today})
        cls.env.company.phone_storage_level_ids = [(6, 0, cls.level.ids)]
        cls.teacher_user = create_role_user(cls, 'teacher', 'test_teacher_phone_tour', name='Phone Tour Teacher')
        cls.teacher = create_role_employee(cls, cls.teacher_user, name='Phone Tour Teacher')
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'TPT', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'name': 'Phone Tour Group',
        })
        cls.students = {}
        for key in ('Stored', 'Missing', 'Authorized'):
            cls.students[key] = cls.env['res.partner'].create({
                'name': f'Phone Tour {key}', 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': cls.group.id, 'birth_date': cls.today - relativedelta(years=15),
            })
        course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2096, 'end': 2097, 'is_current': True})
        template = cls.env['ems.authorization.template'].create({
            'name': 'Test No Phone (Tour)', 'legal_text': '<p>No phone</p>', 'auth_type': 'phone',
            'sendable_during_course': True, 'apply_on_enrollment': False,
        })
        authorization = cls.env['ems.authorization'].create({
            'partner_id': cls.students['Authorized'].id, 'course_id': course.id, 'template_id': template.id})
        authorization.write({'status': 'yes', 'signed_document': 'ZmFrZQ==', 'signed_document_name': 'x.pdf'})

        subject = cls.env['ems.subject'].create({
            'code': 'TPT001', 'acronym': 'TPT', 'name': 'Test Subject (Phone Tour)',
            'study_ids': [(6, 0, cls.study.ids)],
        })
        space = cls.env['ems.space'].create({
            'code': 'TPT-A', 'name': 'Test Space (Phone Tour)',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        attendance_template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, cls.teacher.ids)], 'study_ids': [(6, 0, cls.study.ids)],
            'subject_id': subject.id, 'group_ids': [(6, 0, cls.group.ids)],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        # The clock is at 10:00 (shift_ems_clock), inside this slot, whatever time the suite runs.
        cls.schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': attendance_template.id, 'weekday': str(cls.today.weekday()),
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
            'student_ids': [(6, 0, [student.id for student in cls.students.values()])],
        })
        cls.roll_call = cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': cls.schedule.id, 'date': cls.today, 'mode': 'scheduled',
            'session_teacher_id': cls.teacher.id,
        })

    def test_phone_check_tour(self):
        self.start_tour("/odoo", "ems_student_phone_check", login="test_teacher_phone_tour")
        checks = self.env['ems.student_phone_check'].search([('date', '=', self.today)])
        self.assertEqual(
            {check.student_id: check.state for check in checks},
            {self.students['Stored']: 'stored', self.students['Missing']: 'not_stored'})
        issues = self.env['ems.attendance_issue_status'].search([('issue_kind', '=', 'phone')])
        self.assertEqual(issues.attendance_issue_student_id.student_id, self.students['Missing'])
