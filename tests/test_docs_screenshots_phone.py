# -*- coding: utf-8 -*-
"""Regenerates the screenshots of the phone-storage manuals (issue #463): the teacher's roll-call
with the phone button in each of its states, and the administrator's setting of the levels that
store their phones.

Tagged '-standard' on purpose - see the identical NOTE in test_docs_screenshots.py. Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsPhone' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy them into
docs/assets/teachers/ and docs/assets/admin/ by hand. Every person is invented and lives in the
test's rolled-back transaction.
"""
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from .common import (
    DocsScreenshotMixin, create_level_study, create_role_employee, create_role_user,
    mock_outgoing_email, next_student_id, shift_ems_clock,
)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsPhone(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = shift_ems_clock(cls).date()
        mock_outgoing_email(cls)
        cls.level, cls.study = create_level_study(cls, 'DPH', level={'name': 'Educació Secundària Obligatòria'},
                                                  study={'date': cls.today, 'name': '1r ESO'})
        cls.env.company.phone_storage_level_ids = [(6, 0, cls.level.ids)]
        cls.teacher_user = create_role_user(cls, 'teacher', 'doc_shot_phone_teacher', lang='ca_ES',
                                            name='Professor Exemple', email='professor@example.com')
        cls.teacher = create_role_employee(cls, cls.teacher_user, name='0000 Professor Exemple')
        cls.admin_user = create_role_user(cls, 'academic_admin', 'doc_shot_phone_admin', lang='ca_ES',
                                          name='Administrador Exemple', email='admin.exemple@example.com')
        cls.admin_user.write({'groups_id': [
            (4, cls.env.ref('base.group_system').id), (4, cls.env.ref('ems.group_settings_admin').id)]})
        cls.group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'A', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'name': '1r ESO A',
        })
        cls.students = {}
        for key, name in (('pending', 'Marta Soler'), ('stored', 'Pau Vidal'), ('missing', 'Núria Camps'),
                          ('authorized', 'Jordi Ferrer'), ('absent', 'Laia Roca')):
            cls.students[key] = cls.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': cls.group.id, 'birth_date': cls.today - relativedelta(years=13),
            })
        course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2096, 'end': 2097, 'is_current': True})
        template = cls.env['ems.authorization.template'].create({
            'name': 'Declaració de no portar mòbil (exemple)', 'legal_text': '<p>Exemple</p>',
            'auth_type': 'phone', 'sendable_during_course': True, 'apply_on_enrollment': False,
        })
        authorization = cls.env['ems.authorization'].create({
            'partner_id': cls.students['authorized'].id, 'course_id': course.id, 'template_id': template.id})
        authorization.write({'status': 'yes', 'signed_document': 'ZmFrZQ==', 'signed_document_name': 'x.pdf'})

        subject = cls.env['ems.subject'].create({
            'code': 'DPH001', 'acronym': 'MAT', 'name': 'Matemàtiques', 'study_ids': [(6, 0, cls.study.ids)],
        })
        space = cls.env['ems.space'].create({
            'code': 'DPH-A', 'name': 'Aula 101',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        attendance_template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, cls.teacher.ids)], 'study_ids': [(6, 0, cls.study.ids)],
            'subject_id': subject.id, 'group_ids': [(6, 0, cls.group.ids)],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': attendance_template.id, 'weekday': str(cls.today.weekday()),
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
            'student_ids': [(6, 0, [student.id for student in cls.students.values()])],
        })
        cls.roll_call = cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': cls.today, 'mode': 'scheduled',
            'session_teacher_id': cls.teacher.id,
        })

    def _line(self, key):
        return self.roll_call.attendance_session_line_ids.filtered(lambda line: line.student_id == self.students[key])

    def test_capture_phone_screenshots(self):
        check = self.env['ems.student_phone_check'].with_user(self.teacher_user)
        check.set_state(self._line('stored').id, 'stored')
        check.set_state(self._line('missing').id, 'not_stored')
        self._line('absent').status_id = self.env.ref('ems.attendance_status_miss')

        # The roll-call with every state of the button, and the summary above it.
        self._capture(
            '/odoo/action-ems.action_attendance_passlist', '.ems-av-root', 'phone-storage-01-passlist.png',
            login='doc_shot_phone_teacher', wait_for='.ems-av-phone-btn--stored', max_height=520, viewport_width=1100,
        )
        # The two floating buttons a touch on a pending phone opens.
        self._capture(
            '/odoo/action-ems.action_attendance_passlist', '.ems-av-root', 'phone-storage-02-options.png',
            login='doc_shot_phone_teacher', wait_for='.ems-av-phone-btn--stored',
            click="mouse:.ems-av-line:has(.ems-av-name[title='Marta Soler']) .ems-av-phone-btn",
            wait_after='.ems-av-phone-options', max_height=520, viewport_width=1100,
        )
        # The administrator's setting.
        self._capture(
            '/odoo/action-base_setup.action_general_configuration',
            '#phone_storage_level_ids', 'phone-storage-03-setting.png',
            login='doc_shot_phone_admin', wait_for='a.tab[data-key="ems"]',
            run=['document.querySelector(\'a.tab[data-key="ems"]\').click()',
                 "document.querySelector('#phone_storage_level_ids').scrollIntoView({block: 'center'})"],
            wait_after='#phone_storage_level_ids', beyond_viewport=False,
        )

    def test_capture_student_form_and_strike_reason(self):
        """The student's form with the badge of the declaration, and the strike reasons with the
        option that notifies the family at once."""
        student = self.students['authorized']
        self._capture(
            '/odoo/res.partner/%d' % student.id,
            '.o_group:has(.o_form_label[title*="porta telèfon"])', 'phone-storage-04-student-badge.png',
            login='doc_shot_phone_admin', wait_for='.o_form_view',
            run="""(function () {
                var links = Array.from(document.querySelectorAll('.o_notebook .nav-link')), i = 0;
                (function next() {
                    if (document.querySelector('.o_form_label[title*="porta telèfon"]') || i >= links.length) { return; }
                    links[i++].click(); setTimeout(next, 400);
                })();
            })()""",
            wait_after='.o_form_label[title*="porta telèfon"]', beyond_viewport=False,
        )
        self._capture(
            '/odoo/action-ems.action_strike_reason_list', '.o_list_table', 'phone-storage-05-strike-reasons.png',
            login='doc_shot_phone_admin', wait_for='.o_list_renderer .o_data_row',
        )
