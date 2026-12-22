# -*- coding: utf-8 -*-

from datetime import timedelta
from unittest.mock import patch

from pytz import UTC

from odoo.tests import tagged
from odoo.tests.common import HttpCase

from .common import create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email, shift_ems_clock


@tagged('post_install', '-at_install')
class TestQualityMinuteTour(HttpCase):
    """Browser coverage for the staff-facing minute screen.

    Logged in as a department head, which is the least-privileged role expected to write a
    department minute - not as an administrator, so a missing access row or an unreadable field
    shows up here rather than in production (the failure class of issue #434)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department = cls.env['hr.department'].create({'name': '0000 Minute Tour Department'})
        cls.user = create_role_user(cls, 'department_chief', 'minute.tour@example.com')
        employee = create_role_employee(cls, cls.user, department_id=cls.department.id)
        # The draft is emailed to whoever attended (issue #755): nothing leaves this box from a test.
        employee.work_email = 'minute.tour@example.com'
        cls.mail_transport = mock_outgoing_email(cls)
        # Only the department's own chiefs start its minutes (ems.minute.type.starter_scope).
        cls.department.manager_id = employee

    def test_write_a_minute_tour(self):
        holders = self.env['hr.employee.public']
        for key in ('one', 'two'):
            user = create_role_user(self, 'teacher', f'minute.post.{key}@example.com', name=f'Post Tour {key.title()}')
            holders |= self.env['hr.employee.public'].browse(create_role_employee(self, user).id)
        self.env['ems.role'].create({'name': '0000 Tour Shared Post', 'employee_type': 'teacher', 'unipersonal': False,
                                     'employee_ids': [(6, 0, holders.ids)]})
        self.start_tour("/odoo", "ems_minute_write", login="minute.tour@example.com")
        minute = self.env['ems.minute'].search([('department_id', '=', self.department.id)])
        self.assertEqual(minute.annex_attachment_ids.mapped('name'), ['Budget 2026.pdf'])
        self.assertEqual(minute.annex_attachment_ids.res_id, minute.id)

    def test_attendee_reads_a_minute_tour(self):
        """A teacher who attended a meeting of another department opens its minute: they may read
        it but not write it, so the form opens read-only, with no action that would change it."""
        reader = create_role_user(self, 'teacher', 'minute.reader@example.com', name='Minute Tour Reader')
        reader_employee = create_role_employee(self, reader)
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendee_ids': [(6, 0, [reader_employee.id])],
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
        })
        minute.annex_attachment_ids = self.env['ir.attachment'].create({
            'name': 'Annex.pdf', 'raw': b'%PDF-1.4', 'mimetype': 'application/pdf', 'res_model': 'ems.minute', 'res_id': minute.id})
        minute.action_start_meeting()
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_read_only", login="minute.reader@example.com")

    def test_previous_minute_the_writer_cannot_read_tour(self):
        """Issue #912: a teacher writing a minute whose previous one they cannot read sees which one
        it is, with no button to a PDF they could not open."""
        writer, other = (
            create_role_employee(self, create_role_user(self, 'teacher', f'minute.previous.{key}@example.com', name=f'Previous Tour {key}'))
            for key in ('writer', 'other'))
        scope = {'type_id': self.env.ref('__import__.minute_type_teaching_team').id,
                 'group_id': create_level_study_group(self, 'MPT')[2].id, 'approver_employee_id': other.id}
        previous = self.env['ems.minute'].create({
            **scope, 'redactor_employee_id': other.id, 'attendee_ids': [(6, 0, other.ids)]})
        minute = self.env['ems.minute'].create({
            **scope, 'redactor_employee_id': writer.id, 'attendee_ids': [(6, 0, writer.ids)]})
        self.assertEqual(minute.previous_minute_id, previous)
        url = f"/odoo/action-ems.action_minute/{minute.id}"
        self.start_tour(url, "ems_minute_previous_unreadable", login="minute.previous.writer@example.com")
        self.start_tour(url, "ems_minute_previous_readable", login="minute.previous.other@example.com")

    def test_attendance_lists_exclude_each_other_tour(self):
        alpha, beta = (
            create_role_employee(self, create_role_user(self, 'teacher', f'minute.drag.{key}@example.com', name=f'Drag Tour {key.title()}'))
            for key in ('alpha', 'beta'))
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendance_mode': 'manual',
            'attendee_ids': [(6, 0, [writer.id, alpha.id, beta.id])],
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
        })
        minute.action_start_meeting()
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_attendance_lists", login="minute.tour@example.com")
        self.assertEqual(set(minute.absentee_ids.ids), {alpha.id, beta.id})
        self.assertEqual(minute.attendee_ids.ids, [writer.id])

    def test_reorder_the_items_to_discuss_tour(self):
        """The drag handle of the items to discuss really moves them (it showed but did nothing)."""
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'redactor_employee_id': writer.id,
            'agenda_ids': [(0, 0, {'sequence': 10, 'name': 'Reorder Tour First'}),
                           (0, 0, {'sequence': 20, 'name': 'Reorder Tour Second'})],
        })
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_reorder_items", login="minute.tour@example.com")
        self.assertEqual(minute.agenda_ids.sorted('sequence').mapped('name'), ['Reorder Tour Second', 'Reorder Tour First'])

    def test_autosave_keeps_the_focus_tour(self):
        """Issue #755: the save the minute does by itself while it is being written must not take
        the cursor out of the text box, for an item already saved and for one just added."""
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendance_mode': 'manual',
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
            'agenda_ids': [(0, 0, {'name': 'First item'})],
        })
        minute.action_start_meeting()
        Minute = type(self.env['ems.minute'])
        saves = []
        web_save = Minute.web_save

        def counted_web_save(records, *args, **kwargs):
            saves.append(records.id)
            return web_save(records, *args, **kwargs)

        with patch.object(Minute, 'web_save', counted_web_save):
            self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_autosave_keeps_focus", login="minute.tour@example.com")
        self.assertGreaterEqual(len(saves), 3, "the form saved by itself twice (an existing item, a new one), then by hand")
        self.assertEqual(minute.agenda_ids.mapped('name'), ['First item', 'Second item'])
        self.assertIn('First words and more', minute.agenda_ids[0].notes)
        self.assertIn('New words and more', minute.agenda_ids[1].notes)

    def test_the_lists_follow_the_kiosk_tour(self):
        """Issue #1059: during a meeting with attendance by tag, every tag passed at the kiosk reaches
        the minute's lists and the open form shows it by itself, without anything to save and
        without taking the cursor out of the notes being written."""
        now = shift_ems_clock(self, hour=12.0)
        writer_employee = self.user.employee_id
        colleague = create_role_employee(
            self, create_role_user(self, 'teacher', 'minute.live.colleague@example.com', name='Live Tour Colleague'),
            department_id=self.department.id)
        writer_employee.barcode, colleague.barcode = 'TESTLIVETOUR1', 'TESTLIVETOUR2'
        writer = self.env['hr.employee.public'].browse(writer_employee.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendance_mode': 'nfc',
            'start_datetime': (now - timedelta(minutes=5)).astimezone(UTC).replace(tzinfo=None),
            'duration': 2.0,
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
            'agenda_ids': [(0, 0, {'name': 'First item'})],
        })
        minute.action_start_meeting()
        presence = minute.presence_id.sudo()
        self.assertEqual(presence._ems_kiosk_status(), 'open')
        presence.access_token = 'ems-live-lists-tour'
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_kiosk_lists_live", login="minute.tour@example.com")
        self.assertEqual(set(minute.attendee_ids.ids), {writer.id, colleague.id})
        self.assertFalse(minute.absentee_ids)
        self.assertIn('Notes taken live and more', minute.agenda_ids.notes)

    def test_send_for_approval_with_the_draft_tour(self):
        """Issue #755: sending a minute for approval offers to send its draft to everybody convened;
        afterwards it can be sent again from the Actions."""
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendance_mode': 'manual',
            'attendee_ids': [(6, 0, writer.ids)],
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
        })
        minute.section_value_ids.filtered('required').content = "<p>Discussed.</p>"
        minute.action_start_meeting()
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_submit_with_draft", login="minute.tour@example.com")
        self.assertEqual(minute.state, 'to_approve')
        # Written in the centre's language: found by the minute, the only mail it sends here.
        drafts = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)])
        self.assertEqual(len(drafts), 2, "with the approval, and again from the Actions")
        self.assertIn('minute.tour@example.com', drafts[0].email_to)

    def test_undo_the_approval_to_change_the_minute_tour(self):
        """Issue #756: whoever approved a minute undoes the approval to change it, and approves
        it again."""
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_dep').id,
            'department_id': self.department.id,
            'attendance_mode': 'manual',
            'attendee_ids': [(6, 0, writer.ids)],
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
        })
        minute.section_value_ids.filtered('required').content = "<p>Discussed.</p>"
        minute.action_start_meeting()
        minute.action_submit()
        minute.action_approve()
        first_pdf = minute.pdf_attachment_id
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_undo_approval", login="minute.tour@example.com")
        self.assertEqual(minute.state, 'approved')
        self.assertEqual(minute.absence_notes, 'Corrected after undoing the approval')
        self.assertNotEqual(minute.pdf_attachment_id, first_pdf, "a new PDF, with the change")

    def test_team_constitution_tour(self):
        """Issues #906 and #907: an improvement team's constitution is filled in from the form
        (facilitator among the workgroup's members, objectives, meeting calendar) and approved."""
        member = create_role_employee(self, create_role_user(self, 'teacher', 'team.tour.member@example.com', name='Team Tour Member'))
        writer = self.env['hr.employee.public'].browse(self.user.employee_id.id)
        minute = self.env['ems.minute'].create({
            'type_id': self.env.ref('__import__.minute_type_team_const').id,
            'workgroup_id': self.env['ems.workgroup'].create({'name': '0000 Minute Tour Team', 'employee_ids': [(6, 0, member.ids)]}).id,
            'attendance_mode': 'manual',
            'attendee_ids': [(6, 0, writer.ids)],
            'redactor_employee_id': writer.id,
            'approver_employee_id': writer.id,
        })
        minute.action_start_meeting()
        self.start_tour(f"/odoo/action-ems.action_minute/{minute.id}", "ems_minute_team_constitution", login="minute.tour@example.com")
        self.assertEqual(minute.state, 'approved')
        self.assertEqual(minute.member_line_ids.employee_id.name, '0000 Team Tour Member')
        self.assertEqual(minute.member_line_ids.team_role, 'facilitator')
        self.assertEqual(minute.objective_line_ids.name, 'Staff check in with EMS')
        self.assertIn('Releases every week or fortnight.',
                      minute.section_value_ids.filtered(lambda value: value.kind == 'meeting_calendar').content)
