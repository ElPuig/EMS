# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from googleapiclient.errors import HttpError
from lxml import etree
from pytz import UTC

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import Form, TransactionCase
from odoo.tools.safe_eval import safe_eval

from .common import course_monday, create_absence, create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email, shift_ems_clock


class TestQualityMinute(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1)
        cls.department = cls.env['hr.department'].create({'name': 'Minute Test Department'})
        cls.type = cls.env.ref('__import__.minute_type_dep')
        cls.user = create_role_user(cls, 'teacher', 'minute.writer@example.com')
        cls.employee = create_role_employee(cls, cls.user, department_id=cls.department.id)
        cls.employee.work_email = 'minute.writer@example.com'
        # The call to a meeting is a real email: nothing leaves this box from a test.
        cls.mail_transport = mock_outgoing_email(cls)
        # The call and the PDF are written in the centre's language, which depends on what each
        # database has installed; the tests read them in the source language.
        cls.env.company.ems_lang = 'en_US'

    def _minute(self, **overrides):
        vals = {
            'type_id': self.type.id,
            'date': fields.Date.context_today(self.env['ems.minute']),
            'department_id': self.department.id,
            'course_id': self.course.id,
            'redactor_employee_id': self.env['hr.employee.public'].browse(self.employee.id).id,
        }
        vals.update(overrides)
        return self.env['ems.minute'].create(vals)

    def test_code_is_issued_per_scope(self):
        first = self._minute()
        second = self._minute()
        self.assertTrue(first.code.startswith('ACTA-'), first.code)
        self.assertIn(self.course.short_code, first.code)
        self.assertNotEqual(first.code, second.code)

    def test_sections_come_from_the_type(self):
        """The form is laid out by the type: that is what makes adding a type configuration."""
        minute = self._minute()
        self.assertEqual(len(minute.section_value_ids), len(self.type.section_ids))
        self.assertEqual(
            minute.section_value_ids.sorted('sequence').mapped('section_id'),
            self.type.section_ids.sorted('sequence').mapped('section_id'),
        )

    def test_an_evidence_record_does_not_get_a_meeting_layout(self):
        record_type = self.env['ems.minute.type'].create({
            'code': 'ZREC', 'name': 'Cash count', 'kind': 'record', 'scope_kind': 'centre',
            'section_ids': [(0, 0, {'section_id': self.env.ref('__import__.minute_section_record_data').id, 'sequence': 10}),
                            (0, 0, {'section_id': self.env.ref('__import__.minute_section_signature').id, 'sequence': 20})],
        })
        minute = self._minute(type_id=record_type.id, department_id=False, is_centre=True)
        self.assertEqual(minute.type_kind, 'record')
        self.assertEqual(len(minute.section_value_ids), 2,
                         "an evidence record shows its own sections, not a meeting's nine")

    def test_attendees_are_preloaded_from_the_department(self):
        """The single biggest saving of the feature: nobody types the attendee list again."""
        minute = self._minute()
        self.assertIn(self.employee.name, minute.attendee_ids.mapped('name'))

    def test_nobody_is_both_attendee_and_absentee(self):
        minute = self._minute()
        employee = self.env['hr.employee.public'].browse(self.employee.id)
        minute.attendee_ids = employee
        with self.assertRaises(ValidationError):
            minute.absentee_ids = employee

    def test_teaching_team_attendees_are_its_teachers_and_tutor(self):
        """Same rule as an attendance session's: whoever teaches the group, plus its tutor even
        without a subject of their own in it. The NFC session keeps the group as its scope."""
        tutor_user = create_role_user(self, 'teacher', 'minute.tutor@example.com', name='Minute Tutor')
        tutor = create_role_employee(self, tutor_user)
        _level, study, group = create_level_study_group(self, 'MTT', group={'tutor_id': tutor.id})
        subject = self.env['ems.subject'].create({
            'code': 'MTT001', 'acronym': 'MTT', 'name': 'MTT Subject', 'study_ids': [(6, 0, study.ids)]})
        self.env['ems.teaching'].create({'teacher_id': self.employee.id, 'group_id': group.id, 'subject_id': subject.id})
        minute = self._minute(type_id=self.env.ref('__import__.minute_type_teaching_team').id, department_id=False,
                              group_id=group.id, date=False, start_datetime=datetime(2027, 1, 14, 11, 30),
                              duration=1.0, attendance_mode='nfc')
        self.assertEqual(set(minute.attendee_ids.ids), {self.employee.id, tutor.id})
        presence = minute.presence_id.sudo()
        self.assertEqual((presence.scope, presence.group_id), ('group', group))
        presence.action_load_convened()
        self.assertEqual(set(presence.line_ids.employee_id.ids), {self.employee.id, tutor.id},
                         "loading the convened again finds the same people the minute preloaded")

    def test_open_agreements_of_the_previous_minute_are_carried_over(self):
        previous = self._minute()
        open_agreement = self.env['ems.quality.action'].create({
            'name': 'Still open', 'type': 'agreement', 'minute_id': previous.id,
            'course_id': self.course.id, 'department_id': self.department.id,
        })
        closed_agreement = self.env['ems.quality.action'].create({
            'name': 'Already done', 'type': 'agreement', 'minute_id': previous.id,
            'course_id': self.course.id, 'department_id': self.department.id,
        })
        self.env['ems.quality.followup'].create({
            'action_id': closed_agreement.id, 'date': fields.Date.context_today(previous),
            'state': 'closed', 'description': 'Done',
        })
        previous.pending_topic_ids = [(0, 0, {'name': 'Still to discuss'}),
                                      (0, 0, {'name': 'Already discussed', 'is_done': True})]
        current = self._minute()
        self.assertEqual(current.previous_minute_id, previous)
        self.assertIn(open_agreement, current.followed_agreement_ids)
        self.assertNotIn(closed_agreement, current.followed_agreement_ids,
                         "a closed agreement is not carried over")
        self.assertEqual(current.pending_topic_ids.mapped('name'), ['Still to discuss'])
        self.assertEqual(current.pending_topic_ids.carried_from_minute_id, previous)

    def _minute_from_form(self):
        """A minute created as the web client does: the readonly fields filled by the onchange
        (the previous minute, where each topic comes from) reach the server only if they are
        force-saved."""
        with Form(self.env['ems.minute']) as form:
            form.type_id = self.type
            form.department_id = self.department
            form.redactor_employee_id = self.env['hr.employee.public'].browse(self.employee.id)
        return form.record

    def test_pending_topics_are_carried_once_meeting_after_meeting(self):
        """Issue #755: each minute created from the form carried its pending topics twice, and the
        next one twice again."""
        first = self._minute()
        first.pending_topic_ids = [(0, 0, {'name': 'Projects jury'}), (0, 0, {'name': 'Room changes'})]
        second = self._minute_from_form()
        self.assertEqual(second.previous_minute_id, first)
        self.assertEqual(sorted(second.pending_topic_ids.mapped('name')), ['Projects jury', 'Room changes'])
        self.assertEqual(second.pending_topic_ids.carried_from_minute_id, first)
        second.pending_topic_ids.filtered(lambda topic: topic.name == 'Room changes').is_done = True
        third = self._minute_from_form()
        self.assertEqual(third.previous_minute_id, second)
        self.assertEqual(third.pending_topic_ids.mapped('name'), ['Projects jury'])

    def test_a_topic_already_written_is_not_carried_again(self):
        previous = self._minute()
        previous.pending_topic_ids = [(0, 0, {'name': 'Projects jury'})]
        current = self._minute(pending_topic_ids=[(0, 0, {'name': 'Projects jury'})], previous_minute_id=False)
        current._ems_preload_previous()
        self.assertEqual(current.pending_topic_ids.mapped('name'), ['Projects jury'])

    def test_carry_over_does_not_cross_scopes(self):
        other_department = self.env['hr.department'].create({'name': 'Minute Other Department'})
        mine = self._minute()
        theirs = self._minute(department_id=other_department.id)
        self.assertFalse(theirs.previous_minute_id,
                         "the previous minute of another department is none of this one's business")
        self.assertTrue(mine)

    def test_a_minute_without_a_scope_follows_on_from_no_other(self):
        """Issue #912: with no scope there is no series of meetings to follow on from. The latest
        minute of the type was somebody else's meeting, and its topics and agreements came along."""
        unscoped = {'type_id': self.env.ref('__import__.minute_type_generic').id, 'scope_choice': 'none', 'department_id': False}
        first = self._minute(**unscoped, pending_topic_ids=[(0, 0, {'name': 'Somebody else topic'})])
        self.env['ems.quality.action'].create({
            'name': 'Somebody else agreement', 'type': 'agreement', 'minute_id': first.id, 'course_id': self.course.id,
        })
        second = self._minute(**unscoped)
        self.assertFalse(second.previous_minute_id)
        self.assertFalse(second.pending_topic_ids)
        self.assertFalse(second.followed_agreement_ids | second.agreement_review_ids.action_id)

    def test_taking_the_scope_away_takes_away_what_it_carried_over(self):
        """Issue #912."""
        previous = self._minute(type_id=self.env.ref('__import__.minute_type_generic').id, scope_choice='department',
                                pending_topic_ids=[(0, 0, {'name': 'Department topic'})])
        with Form(self.env['ems.minute']) as form:
            form.type_id = previous.type_id
            form.redactor_employee_id = self.env['hr.employee.public'].browse(self.employee.id)
            form.scope_choice = 'department'
            form.department_id = self.department
            self.assertEqual(form.previous_minute_id, previous)
            form.scope_choice = 'none'
            self.assertFalse(form.previous_minute_id)
        self.assertFalse(form.record.previous_minute_id)
        self.assertFalse(form.record.pending_topic_ids)

    def _minute_after_one_its_writer_cannot_read(self):
        """The minute of a teaching team whose previous meeting the writer was not in."""
        group = create_level_study_group(self, 'MUP')[2]
        scope = {'type_id': self.env.ref('__import__.minute_type_teaching_team').id, 'department_id': False, 'group_id': group.id}
        other = create_role_employee(self, create_role_user(self, 'teacher', 'minute.unreadable@example.com', name='Minute Unreadable'))
        other = self.env['hr.employee.public'].browse(other.id)
        previous = self._minute(**scope, redactor_employee_id=other.id, approver_employee_id=other.id,
                                attendee_ids=[(6, 0, other.ids)])
        minute = self._minute(**scope, approver_employee_id=other.id, attendee_ids=[(6, 0, self.employee.ids)],
                              date=False, start_datetime=datetime(2027, 1, 14, 11, 30), duration=1.0)
        self.assertEqual(minute.previous_minute_id, previous)
        self.assertFalse(previous.with_user(self.user).has_access('read'))
        self.env.invalidate_all()
        return previous, minute.with_user(self.user)

    def test_the_call_is_sent_by_whoever_cannot_read_the_previous_minute(self):
        """Issue #912: it names the previous minute, with no link the sender could not open."""
        previous, minute = self._minute_after_one_its_writer_cannot_read()
        minute.action_send_call()
        mail = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)])
        self.assertIn(previous.code, mail.body_html)
        self.assertNotIn(f"/odoo/action-ems.action_minute/{previous.id}", mail.body_html)

    def test_the_draft_pdf_opens_for_whoever_cannot_read_the_previous_minute(self):
        """Issue #912."""
        previous, minute = self._minute_after_one_its_writer_cannot_read()
        html = minute.env['ir.actions.report']._render_qweb_html('ems.report_minute', minute.ids)[0]
        self.assertIn(previous.code.encode(), html)

    def test_the_previous_minute_is_offered_only_to_whoever_can_read_it(self):
        """Issue #912."""
        _previous, minute = self._minute_after_one_its_writer_cannot_read()
        self.assertFalse(minute.can_open_previous)
        self.assertTrue(minute.with_user(minute.sudo().approver_employee_id.user_id).can_open_previous)
        self.assertFalse(self._minute().can_open_previous, "nothing to open without a previous minute")

    def test_approval_needs_a_writer_and_fills_the_required_sections(self):
        minute = self._minute(redactor_employee_id=False)
        minute.action_submit()
        with self.assertRaises(UserError):
            minute.action_approve()
        minute.redactor_employee_id = self.env['hr.employee.public'].browse(self.employee.id).id
        with self.assertRaises(UserError):
            minute.action_approve()  # the 'development' section is required by this type

    def _team_constitution_minute(self, workgroup=None, type_xmlid='__import__.minute_type_team_const'):
        workgroup = workgroup or self.env['ems.workgroup'].create({'name': 'Minute Test Improvement Team'})
        return self._minute(type_id=self.env.ref(type_xmlid).id, department_id=False, workgroup_id=workgroup.id)

    def test_team_constitution_is_filled_by_its_members(self):
        """Issues #906 and #907: the constitution of the team is a table of members, not a text,
        and it names the team's facilitator: until then the minute is neither sent nor approved."""
        minute = self._team_constitution_minute()
        self.assertIn('team_constitution', minute.section_kinds.split(','))
        self.assertIn('objectives', minute.section_kinds.split(','))
        with self.assertRaises(UserError):
            minute.action_submit()
        minute.member_line_ids = [(0, 0, {'employee_id': self.employee.id})]
        with self.assertRaises(UserError):
            minute.action_open_submit_dialog()
        with self.assertRaises(UserError):
            minute.action_approve()
        minute.member_line_ids.team_role = 'facilitator'
        minute.action_submit()
        minute.action_approve()
        self.assertEqual(minute.state, 'approved')

    def test_team_members_come_from_the_workgroup_and_then_from_the_constitution(self):
        """Issue #907: the constitution starts with the workgroup's members, and the closing
        minute with the team as the constitution left it (facilitator, speciality), printing
        each member's identification number for AGAI."""
        colleague = self.env['hr.employee'].create({'name': 'Minute Test Collaborator', 'identification_id': '00000000T'})
        self.env.flush_all()  # hr.employee.public is an SQL view: it only sees what is written
        workgroup = self.env['ems.workgroup'].create({'name': 'Minute Test Improvement Team',
                                                      'employee_ids': [(6, 0, [self.employee.id, colleague.id])]})
        constitution = self._team_constitution_minute(workgroup)
        self.assertEqual(set(constitution.member_line_ids.mapped('team_role')), {'member'})
        self.assertEqual(constitution.member_line_ids.employee_id.ids, workgroup.employee_ids.ids)
        constitution.member_line_ids.filtered(lambda line: line.employee_id.id == self.employee.id).write(
            {'team_role': 'facilitator', 'speciality': 'Informàtica'})
        closing = self._team_constitution_minute(workgroup, '__import__.minute_type_team_end')
        self.assertIn('team_constitution', closing.section_kinds.split(','))
        self.assertEqual(
            sorted(closing.member_line_ids.mapped(lambda line: (line.employee_id.id, line.team_role, line.speciality or ''))),
            sorted(constitution.member_line_ids.mapped(lambda line: (line.employee_id.id, line.team_role, line.speciality or ''))))
        html = self.env['ir.actions.report']._render_qweb_html('ems.action_report_minute', closing.ids)[0].decode()
        for text in ('00000000T', 'Informàtica', 'Facilitator', 'Minute Test Collaborator'):
            self.assertIn(text, html)

    def test_team_constitution_pdf_carries_the_team(self):
        """Issue #906: the meeting calendar is written like any text, and the PDF prints it with
        the team's members, its dates and its objectives."""
        minute = self._team_constitution_minute()
        calendar = minute.section_value_ids.filtered(lambda value: value.kind == 'meeting_calendar')
        self.assertTrue(calendar.is_written)
        calendar.content = "<p>Coordinated through the team's channel.</p>"
        minute.write({
            'team_date_from': '2026-09-03',
            'member_line_ids': [(0, 0, {'employee_id': self.employee.id, 'team_role': 'facilitator', 'speciality': 'Informàtica'})],
            'objective_line_ids': [(0, 0, {'name': 'Staff check in with EMS', 'indicator': 'Share of staff checking in',
                                           'acceptance_value': '90 %', 'target_value': '100 %'})],
        })
        html = self.env['ir.actions.report']._render_qweb_html('ems.action_report_minute', minute.ids)[0].decode()
        for text in ("Coordinated through the team's channel.", 'Informàtica', 'Staff check in with EMS', '90 %', 'Team starts'):
            self.assertIn(text, html)

    def test_approval_renders_the_pdf(self):
        minute = self._minute()
        self.assertEqual(minute.template_document_id, self.type.template_document_id,
                         "the minute takes its controlled template from the type")
        minute.section_value_ids.filtered(lambda value: value.required).content = "<p>Discussed.</p>"
        minute.action_submit()
        minute.action_approve()
        self.assertEqual(minute.state, 'approved')
        self.assertTrue(minute.pdf_attachment_id, "approving renders the PDF")
        self.assertTrue(minute.approval_date)

    def test_an_approved_minute_cannot_go_back_to_draft(self):
        minute = self._minute()
        minute.section_value_ids.filtered(lambda value: value.required).content = "<p>Discussed.</p>"
        minute.action_submit()
        minute.action_approve()
        with self.assertRaises(UserError):
            minute.action_back_to_draft()

    def test_legacy_type_column_stays_populated(self):
        """The old required column is kept in step instead of dropped: dropping the field would
        leave the NOT NULL column behind and break every insert."""
        self.assertEqual(self._minute().type, 'department')

    # --- Setting a meeting up: code, date and time, attendance --------------------------------

    def test_date_time_and_course_follow_from_the_start(self):
        """The start is stored in UTC; the minute states it as the centre reads it."""
        minute = self._minute(date=False, course_id=False, start_datetime=datetime(2027, 1, 14, 11, 30))
        self.assertEqual(str(minute.date), '2027-01-14')
        self.assertEqual(minute.time, '12:30', "11:30 UTC is 12:30 in Catalonia in winter")
        self.assertEqual(minute.course_id.start, 2026, "January 2027 belongs to the course that started in September 2026")
        minute.start_datetime = datetime(2027, 6, 30, 22, 30)
        self.assertEqual(str(minute.date), '2027-07-01', "22:30 UTC is already the next day in summer")
        self.assertEqual(minute.time, '00:30')

    def test_a_minute_dated_by_code_keeps_its_date(self):
        minute = self._minute(date='2026-09-15')
        self.assertEqual(str(minute.date), '2026-09-15')
        self.assertFalse(minute.start_datetime)

    def test_the_code_builds_up_as_the_minute_is_filled_in(self):
        Minute = self.env['ems.minute']
        self.assertEqual(Minute.new({}).code_preview, 'ACTA')
        self.assertEqual(Minute.new({'type_id': self.type.id}).code_preview, 'ACTA',
                         "a department minute is numbered under its department: no department, no code yet")
        draft = Minute.new({'type_id': self.type.id, 'department_id': self.department.id, 'course_id': self.course.id})
        self.assertEqual(draft.code_preview, f"ACTA-MINDEP-{self.course.short_code}-001")
        first = self._minute()
        self.assertEqual(first.code, f"ACTA-MINDEP-{self.course.short_code}-001", "the code issued is the one that was announced")
        self.assertEqual(first.code_preview, first.code)
        draft.invalidate_recordset(['code_preview'])
        self.assertEqual(draft.code_preview, f"ACTA-MINDEP-{self.course.short_code}-002")

    def test_a_generic_minute_takes_the_scope_chosen_for_it(self):
        generic = self.env.ref('__import__.minute_type_generic')
        Minute = self.env['ems.minute']
        self.assertEqual(Minute.new({'type_id': generic.id, 'course_id': self.course.id}).code_preview, 'ACTA',
                         "a generic minute has no scope until one is chosen, so no code yet")
        unscoped = Minute.new({'type_id': generic.id, 'scope_choice': 'none', 'course_id': self.course.id})
        self.assertEqual(unscoped.code_preview[:9], 'ACTA-GEN-')
        waiting = Minute.new({'type_id': generic.id, 'scope_choice': 'department', 'course_id': self.course.id})
        self.assertEqual(waiting.code_preview, 'ACTA')
        waiting.department_id = self.department
        self.assertEqual(waiting.code_preview[:12], 'ACTA-MINDEP-')

    def test_a_generic_minute_cannot_be_saved_without_its_scope(self):
        """Issue #821: the scope of a generic minute is chosen, never left empty, and the scope
        chosen asks for its record like the type of a department minute does."""
        generic = self.env.ref('__import__.minute_type_generic')
        with self.assertRaises(ValidationError):
            self._minute(type_id=generic.id, department_id=False)
        with self.assertRaises(ValidationError):
            self._minute(type_id=generic.id, scope_choice='department', department_id=False)
        minute = self._minute(type_id=generic.id, scope_choice='none', department_id=False)
        self.assertTrue(minute.code.startswith('ACTA-GEN-'), minute.code)
        with self.assertRaises(ValidationError):
            minute.scope_choice = False
        with self.assertRaises(ValidationError):
            self._minute(department_id=False)

    def test_the_scope_choice_starts_empty_on_a_generic_minute(self):
        with Form(self.env['ems.minute']) as form:
            form.type_id = self.type
            form.type_id = self.env.ref('__import__.minute_type_generic')
            self.assertFalse(form.scope_choice, "whoever writes the minute chooses its scope")
            form.scope_choice = 'none'
            form.redactor_employee_id = self.env['hr.employee.public'].browse(self.employee.id)
        self.assertEqual(form.record.scope_choice, 'none')

    def _nfc_minute(self, **overrides):
        vals = {'date': False, 'start_datetime': datetime(2027, 1, 14, 11, 30), 'duration': 1.5, 'attendance_mode': 'nfc'}
        vals.update(overrides)
        return self._minute(**vals).with_user(self.user)

    def test_attendance_with_the_tag_prepares_a_session_for_the_writer(self):
        """A teacher has no access to the attendance sessions, yet the one of their own minute
        is theirs to run: they convene it, with the people the minute preloaded."""
        self.department.manager_id = self.employee
        minute = self.env['ems.minute'].with_user(self.user).create({
            'type_id': self.type.id, 'department_id': self.department.id,
            'start_datetime': datetime(2027, 1, 14, 11, 30), 'duration': 1.5, 'attendance_mode': 'nfc',
        })
        presence = minute.presence_id.sudo()
        self.assertTrue(presence)
        self.assertEqual(presence.state, 'draft')
        self.assertEqual(presence.date, datetime(2027, 1, 14, 11, 30))
        self.assertEqual(presence.duration, 1.5)
        self.assertEqual(presence.scope, 'department')
        self.assertEqual(presence.convener_id.id, self.employee.id)
        self.assertEqual(presence.line_ids.employee_id.ids, minute.attendee_ids.ids)
        self.assertIn(self.employee.id, presence.line_ids.employee_id.ids)

    def test_the_session_follows_the_minute_until_it_is_closed(self):
        minute = self._nfc_minute()
        presence = minute.presence_id.sudo()
        minute.write({'start_datetime': datetime(2027, 1, 15, 9, 0), 'duration': 2})
        self.assertEqual((presence.date, presence.duration), (datetime(2027, 1, 15, 9, 0), 2))
        minute.attendance_mode = 'manual'
        self.assertFalse(presence.exists(), "a session nobody opened goes away with the choice that created it")
        self.assertFalse(minute.presence_id)
        # Issue #1058: once the meeting has started, the session is open and still follows the minute.
        minute.attendance_mode = 'nfc'
        minute.action_start_meeting()
        presence = minute.presence_id.sudo()
        self.assertEqual(presence.state, 'open')
        minute.write({'start_datetime': datetime(2027, 1, 15, 10, 0), 'duration': 1})
        self.assertEqual((presence.date, presence.duration), (datetime(2027, 1, 15, 10, 0), 1))
        minute.attendance_mode = 'manual'
        self.assertFalse(presence.exists(), "nobody had registered: nothing is lost")
        minute.attendance_mode = 'nfc'
        presence = minute.presence_id.sudo()
        self.assertEqual(presence.state, 'open', "chosen during the meeting, it opens at once")
        presence.line_ids[:1].state = 'present'
        minute.attendance_mode = 'manual'
        self.assertTrue(presence.exists(), "a session where somebody registered is kept")

    def test_the_started_meeting_shows_on_the_meetings_page(self):
        """Issue #1058: starting the meeting publishes its kiosk, so whoever runs it finds it on the
        meetings page with their tag; nobody has to open the kiosk from the minute first."""
        now = shift_ems_clock(self, hour=12.0)
        start = (now + timedelta(hours=1)).astimezone(UTC).replace(tzinfo=None)
        minute = self._nfc_minute(start_datetime=start)
        presence_model = self.env['ems.meeting.presence']
        presence = minute.presence_id.sudo()
        self.assertNotIn(presence, presence_model._ems_meetings_run_by(self.employee))
        minute.action_start_meeting()
        self.assertIn(presence, presence_model._ems_meetings_run_by(self.employee))

    def test_attendance_with_the_tag_needs_a_start(self):
        with self.assertRaises(UserError):
            self._minute(attendance_mode='nfc')

    def test_attendance_waits_for_the_meeting_to_start(self):
        """While the meeting is being prepared its session can be neither opened nor closed, from
        the minute or from the session's own screen; once attendance is taken at the kiosk the
        meeting no longer goes back to being prepared."""
        minute = self._nfc_minute()
        presence = minute.presence_id.sudo()
        self.assertTrue(presence.waits_for_meeting)
        for refused in (minute.action_open_attendance_kiosk, minute.action_close_attendance,
                        minute.action_correct_attendance, presence.action_open):
            with self.assertRaises(UserError):
                refused()
        self.assertEqual(presence.state, 'draft')
        # Issue #1058: starting the meeting opens the session, so it shows on the meetings page.
        minute.action_start_meeting()
        self.assertFalse(presence.waits_for_meeting)
        self.assertEqual(presence.state, 'open')
        minute.action_back_to_draft()  # nothing taken yet: still possible, and the session waits again
        self.assertEqual(presence.state, 'draft')
        minute.action_start_meeting()
        minute.action_open_attendance_kiosk()
        self.assertEqual(presence.state, 'open')
        minute.action_back_to_draft()  # the kiosk was opened, but nobody passed a tag
        minute.action_start_meeting()
        presence.line_ids[:1].state = 'present'
        with self.assertRaises(UserError):
            minute.action_back_to_draft()
        self.assertEqual(minute.state, 'meeting')

    def test_title_is_in_the_centre_language_whoever_writes_it(self):
        """The title and the scope are stored: they are written in the centre's language (Catalan),
        not in the language of whoever creates the minute."""
        Lang = self.env['res.lang']
        if not (Lang._lang_get('ca_ES') and Lang._lang_get('es_ES')):
            self.skipTest("needs Catalan and Spanish installed")
        department = self.env['hr.department'].create({'name': 'Computer Science Test'})
        department.update_field_translations('name', {'ca_ES': 'Informàtica Prova', 'es_ES': 'Informática Prueba'})
        # The class reads everything in the source language; this test needs the real centre language.
        self.env.company.ems_lang = 'ca_ES'
        minute = self.env['ems.minute'].with_context(lang='es_ES').create({
            'type_id': self.type.id, 'department_id': department.id, 'course_id': self.course.id,
            'redactor_employee_id': self.employee.id,
        })
        minute.flush_recordset()
        self.assertEqual(minute.scope_name, 'Informàtica Prova')
        self.assertTrue(minute.name.endswith(' - Informàtica Prova'), minute.name)

    def test_follow_up_written_by_ems_is_in_the_centre_language(self):
        """The follow-up EMS writes on its own (an agreement done or reviewed with nothing written
        about it) is stored text: in Catalan, whatever language the writer works in."""
        if not (self.env['res.lang']._lang_get('ca_ES') and self.env['res.lang']._lang_get('es_ES')):
            self.skipTest("needs Catalan and Spanish installed")
        self.env.company.ems_lang = 'ca_ES'
        first = self._minute().with_user(self.user).with_context(lang='es_ES')
        first.write({'agreement_ids': [(0, 0, {'name': 'Done here', 'is_closed_in_minute': True}),
                                       (0, 0, {'name': 'Reviewed later'})]})
        done, open_one = first.agreement_ids.sorted('id')
        self.assertTrue(done.followup_ids.description.startswith('Acordat i fet a la reunió'), done.followup_ids.description)
        second = self._minute().with_user(self.user).with_context(lang='es_ES')
        second.agreement_review_ids.is_closed = True
        self.assertTrue(open_one.followup_ids.description.startswith('Revisat a la reunió'), open_one.followup_ids.description)
        self.assertTrue(open_one.message_ids.filtered(lambda message: 'Seguiment (' in (message.body or '')),
                        "and so is what is posted to its followers")

    def test_the_nfc_box_is_translated(self):
        """The box's messages are plain spans side by side, which Odoo extracts as one term: a
        .po entry for a single sentence never matches it and the box stays in English."""
        arch = self.env.ref('ems.view_minute_form').with_context(lang='ca_ES').arch_db
        for sentence in ("El quiosc s'obre un cop comença la reunió", "Les llistes de sota s'omplen soles"):
            self.assertIn(sentence, arch)

    def test_the_lists_are_filled_from_the_tags(self):
        colleague_user = create_role_user(self, 'teacher', 'minute.colleague@example.com', name='Minute Colleague')
        colleague = create_role_employee(self, colleague_user, department_id=self.department.id)
        minute = self._nfc_minute()
        minute.action_start_meeting()
        action = minute.action_open_attendance_kiosk()
        presence = minute.presence_id.sudo()
        self.assertEqual(presence.state, 'open')
        self.assertEqual(action['url'], presence.kiosk_url)
        presence.line_ids.filtered(lambda line: line.employee_id.id == self.employee.id).state = 'present'
        presence.line_ids.filtered(lambda line: line.employee_id.id == colleague.id).write({'state': 'justified', 'notes': 'Medical visit'})
        minute.action_close_attendance()
        self.assertEqual(presence.state, 'closed')
        self.assertEqual(minute.attendee_ids.ids, [self.employee.id])
        self.assertIn(colleague.id, minute.absentee_ids.ids)
        self.assertIn('Medical visit', minute.absence_notes)

    def test_closing_the_session_from_its_own_screen_fills_the_minute_too(self):
        minute = self._nfc_minute()
        minute.action_start_meeting()  # opens the session (issue #1058)
        presence = minute.presence_id.sudo()
        presence.line_ids.filtered(lambda line: line.employee_id.id == self.employee.id).state = 'present'
        presence.action_close()
        self.assertEqual(minute.attendee_ids.ids, [self.employee.id])

    def test_every_tag_passed_reaches_the_minute_at_once(self):
        """Issue #1059: the lists of a meeting being held follow the kiosk tag by tag, convened or
        not, not only when the attendance is closed or corrected by hand."""
        colleague_user = create_role_user(self, 'teacher', 'minute.colleague@example.com', name='Minute Colleague')
        colleague = create_role_employee(self, colleague_user, department_id=self.department.id)
        stranger_user = create_role_user(self, 'teacher', 'minute.stranger@example.com', name='Minute Stranger')
        stranger = create_role_employee(self, stranger_user)
        self.employee.barcode, stranger.barcode = 'TESTLIVE001', 'TESTLIVE002'
        minute = self._nfc_minute()
        minute.action_start_meeting()
        presence = minute.presence_id.sudo()
        self.assertEqual(presence.state, 'open')
        with patch.object(fields.Datetime, 'now', return_value=presence.date + timedelta(minutes=5)):
            self.assertEqual(presence._ems_register_scan('TESTLIVE001')['status'], 'ok')
            self.assertEqual(minute.attendee_ids.ids, [self.employee.id])
            self.assertIn(colleague.id, minute.absentee_ids.ids, "whoever has not passed their tag yet is missing")
            self.assertEqual(presence._ems_register_scan('TESTLIVE002')['status'], 'not_convened')
            self.assertEqual(set(minute.attendee_ids.ids), {self.employee.id, stranger.id})
        self.assertEqual(presence.state, 'open', "the session is still taking tags")

    def test_marking_the_convener_present_from_the_meetings_page_reaches_the_minute(self):
        """The meetings page marks whoever runs the meeting present with their tag (issue #1058):
        that counts as a tag passed too."""
        colleague_user = create_role_user(self, 'teacher', 'minute.colleague@example.com', name='Minute Colleague')
        colleague = create_role_employee(self, colleague_user, department_id=self.department.id)
        self.employee.barcode = 'TESTLIVE003'
        self.department.manager_id = self.employee
        minute = self._nfc_minute()
        minute.action_start_meeting()
        presence = minute.presence_id.sudo()
        with patch.object(fields.Datetime, 'now', return_value=presence.date + timedelta(minutes=5)):
            result = self.env['ems.meeting.presence'].sudo()._ems_hub_start('TESTLIVE003', presence.id)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(minute.attendee_ids.ids, [self.employee.id])
        self.assertIn(colleague.id, minute.absentee_ids.ids)

    def test_a_tag_passed_writes_the_absence_notes_in_the_centre_language(self):
        """The kiosk is an anonymous page that may be in any language; the minute's notes are
        stored text, in the centre's (issue #746), whoever's tag brings them up to date."""
        if not self.env['res.lang']._lang_get('ca_ES'):
            self.skipTest("needs Catalan installed")
        colleague_user = create_role_user(self, 'teacher', 'minute.colleague@example.com', name='Minute Colleague')
        colleague = create_role_employee(self, colleague_user, department_id=self.department.id)
        self.employee.barcode = 'TESTLIVE004'
        minute = self._nfc_minute()
        minute.action_start_meeting()
        presence = minute.presence_id.sudo()
        presence.line_ids.filtered(lambda line: line.employee_id.id == colleague.id).state = 'justified'
        self.env.company.ems_lang = 'ca_ES'
        with patch.object(fields.Datetime, 'now', return_value=presence.date + timedelta(minutes=5)):
            presence.with_context(lang='en_US')._ems_register_scan('TESTLIVE004')
        self.assertEqual(minute.absence_notes, f'{colleague.name} (justificada)')

    # -- absences (issue #776)------------------------------------------------------------

    def _on_leave_colleague(self, day, **absence):
        user = create_role_user(self, 'teacher', 'minute.on.leave@example.com', name='Minute On Leave')
        colleague = create_role_employee(self, user, department_id=self.department.id)
        return colleague, create_absence(self.env, colleague, day, **absence)

    def _start_on(self, day, hour=10.0):
        return self.env['ems.datetime_utils'].time_float_to_utc_datetime(day, hour).replace(tzinfo=None)

    def test_someone_on_leave_is_written_down_as_absent(self):
        """Attendance written by hand: EMS moves them to the absentees itself, saying only that
        they have an absence, and the writer's own notes are kept."""
        day = course_monday(self.env)
        colleague, _leave = self._on_leave_colleague(day, approve=False)
        minute = self._minute(date=False, start_datetime=self._start_on(day), absence_notes='Somebody: late')
        self.assertNotIn(colleague.id, minute.attendee_ids.ids)
        self.assertIn(colleague.id, minute.absentee_ids.ids)
        self.assertIn(self.employee.id, minute.attendee_ids.ids)
        self.assertEqual(minute.absence_notes, f'Somebody: late; {colleague.name}: Has an absence')

    def test_the_writer_puts_back_whoever_came_and_ems_leaves_them(self):
        day = course_monday(self.env)
        colleague, _leave = self._on_leave_colleague(day)
        minute = self._minute(date=False, start_datetime=self._start_on(day))
        minute.write({'attendee_ids': [(4, colleague.id)], 'absentee_ids': [(3, colleague.id)]})
        minute.action_start_meeting()
        self.assertIn(colleague.id, minute.attendee_ids.ids)

    def test_an_absence_filed_later_counts_and_a_refused_one_is_undone(self):
        day = course_monday(self.env)
        minute = self._minute(date=False, start_datetime=self._start_on(day))
        colleague, leave = self._on_leave_colleague(day, approve=False)
        minute.attendee_ids |= self.env['hr.employee.public'].browse(colleague.id)
        self.assertIn(colleague.id, minute.absentee_ids.ids)
        leave.action_refuse()
        minute.action_start_meeting()
        self.assertIn(colleague.id, minute.attendee_ids.ids)
        self.assertNotIn(colleague.id, minute.absentee_ids.ids)
        self.assertFalse(minute.absence_notes)

    def test_with_the_tag_the_absence_reaches_the_minute(self):
        day = course_monday(self.env)
        colleague, _leave = self._on_leave_colleague(day)
        minute = self._nfc_minute(start_datetime=self._start_on(day))
        line = minute.presence_id.sudo().line_ids.filtered(lambda item: item.employee_id.id == colleague.id)
        self.assertEqual(line.state, 'justified')
        minute.action_start_meeting()
        minute.action_open_attendance_kiosk()
        minute.action_close_attendance()
        self.assertIn(colleague.id, minute.absentee_ids.ids)
        self.assertIn(f'{colleague.name}: Has an absence', minute.absence_notes)

    def test_the_agenda_is_put_together_from_the_minute(self):
        """Only the items to discuss are typed in; the rest of the agenda follows from the minute."""
        section = lambda name: self.env.ref(f'__import__.minute_section_{name}').name
        first = self._minute(agenda_ids=[(0, 0, {'sequence': 20, 'name': 'Second item'}), (0, 0, {'sequence': 10, 'name': 'First <item>'})])
        self.assertEqual(first._ems_agenda_entries(), [(section('agenda'), ['First <item>', 'Second item']), (section('requests'), [])],
                         "the first minute of a department has no previous minute to approve nor agreements to follow up")
        self.assertIn('First &lt;item&gt;', first.agenda_html)
        second = self._minute()
        self.assertEqual([title for title, _items in second._ems_agenda_entries()],
                         [section('previous'), section('agenda'), section('requests')])
        self.env['ems.quality.action'].create({
            'name': 'Open agreement', 'type': 'agreement', 'course_id': self.course.id,
            'department_id': self.department.id, 'minute_id': second.id,
        })
        third = self._minute()
        self.assertEqual([title for title, _items in third._ems_agenda_entries()],
                         [section('previous'), section('agreement_followup'), section('agenda'), section('requests')])
        self.assertFalse(third.agenda_ids, "nothing is added to the items to discuss: they would show twice")

    def test_open_agreements_reach_the_agenda_whatever_the_type(self):
        """A type without the follow-up section (the staff meeting's) still announces it when there
        are open agreements, right after approving the previous minute; and not when there are none."""
        section = lambda name: self.env.ref(f'__import__.minute_section_{name}').name
        self.type.section_ids.filtered(lambda line: line.section_id.kind == 'agreement_followup').unlink()
        self._minute()
        second = self._minute()
        self.assertEqual([title for title, _items in second._ems_agenda_entries()],
                         [section('previous'), section('agenda'), section('requests')])
        self.env['ems.quality.action'].create({
            'name': 'Open agreement', 'type': 'agreement', 'course_id': self.course.id,
            'department_id': self.department.id, 'minute_id': second.id,
        })
        third = self._minute()
        self.assertEqual([title for title, _items in third._ems_agenda_entries()],
                         [section('previous'), section('agreement_followup'), section('agenda'), section('requests')])
        self.assertIn(section('agreement_followup'), third.agenda_html)

    def test_an_agreement_takes_the_scope_of_its_minute(self):
        """As the form saves it: only what its card shows, with the minute it belongs to."""
        chief = create_role_employee(self, create_role_user(self, 'teacher', 'minute.scope.chief@example.com', name='Minute Scope Chief'))
        self.department.manager_id = chief
        minute = self._minute()
        minute.write({'agreement_ids': [(0, 0, {'name': 'Buy the materials'})]})
        agreement = minute.agreement_ids
        self.assertEqual(agreement.department_id, self.department)
        self.assertEqual(agreement.course_id, minute.course_id)
        self.assertTrue(agreement.code.startswith('ACORD-MINDEP-'), agreement.code)
        self.assertEqual(agreement.responsible_employee_ids.ids, [chief.id], "and with it, its department's chief as responsible")

    def test_an_agreement_can_be_done_in_the_minute_that_takes_it(self):
        """A decision nobody has to carry out is closed in the same meeting: the minute's own
        follow-up entry closes it, and it is not brought to the next meeting."""
        minute = self._minute().with_user(self.user)
        minute.write({'agreement_ids': [(0, 0, {'name': 'The trip is to Girona', 'is_closed_in_minute': True})]})
        agreement = minute.agreement_ids
        self.assertEqual(agreement.state, 'closed')
        self.assertEqual(agreement.followup_ids.date, minute.date)
        self.assertEqual(agreement.followup_ids.author_employee_id.id, self.employee.id)
        self.assertFalse(self._minute().agreement_review_ids, "a closed agreement is not brought to the next meeting")
        agreement.is_closed_in_minute = False
        self.assertFalse(agreement.followup_ids, "unticking it takes the entry back")
        self.assertNotEqual(agreement.state, 'closed')
        agreement.is_closed_in_minute = True
        self.assertEqual(len(agreement.followup_ids), 1)

    def test_an_agreement_stays_on_the_table_until_it_is_closed(self):
        """Carried from the first minute to the second, and from there to the third: it was not
        taken in the second, only followed up, and must not drop out for that."""
        first = self._minute()
        agreement = self.env['ems.quality.action'].create({
            'name': 'Long-running agreement', 'type': 'agreement', 'course_id': self.course.id,
            'department_id': self.department.id, 'minute_id': first.id,
        })
        second = self._minute()
        self.assertIn(agreement, second.followed_agreement_ids)
        third = self._minute()
        self.assertIn(agreement, third.followed_agreement_ids)

    def test_the_pdf_opens_as_a_file_not_as_an_attachment_record(self):
        first = self._minute()
        with self.assertRaises(UserError):
            first.action_open_pdf()
        first.pdf_attachment_id = self.env['ir.attachment'].create({
            'name': 'minute.pdf', 'raw': b'%PDF-1.4', 'res_model': 'ems.minute', 'res_id': first.id, 'mimetype': 'application/pdf'})
        second = self._minute()
        action = second.with_user(self.user).action_open_previous_pdf()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['url'], f"/web/content/{first.pdf_attachment_id.id}?download=false")

    def test_the_numbering_does_not_depend_on_the_language_of_the_writer(self):
        """A department's name is translated; its minutes are one series all the same, coded from
        its Catalan name whoever saves them."""
        self.env['res.lang']._activate_lang('ca_ES')
        self.env.company.ems_lang = 'ca_ES'
        self.department.with_context(lang='ca_ES').name = 'Llengua Catalana'
        first = self._minute()
        second = self.env['ems.minute'].with_context(lang='ca_ES').create({
            'type_id': self.type.id, 'department_id': self.department.id, 'course_id': self.course.id,
            'date': fields.Date.context_today(self.env['ems.minute']),
        })
        self.assertEqual(first.code[:12], 'ACTA-LLECAT-')
        self.assertEqual(second.code, first.code[:-3] + '002')

    def test_scope_codes_are_short_unaccented_and_tell_departments_apart(self):
        from odoo.addons.ems.models.quality.common import scope_code
        Department = self.env['hr.department']
        codes = {name: scope_code(Department.new({'name': name})) for name in (
            'Informàtica', 'Llengua Castellana', 'Llengua Catalana', 'Física i Química', 'FOL', "Departament d'Orientació")}
        self.assertEqual(codes, {
            'Informàtica': 'INFOR', 'Llengua Castellana': 'LLECAS', 'Llengua Catalana': 'LLECAT',
            'Física i Química': 'FISQUI', 'FOL': 'FOL', "Departament d'Orientació": 'DEPORI',
        })

    def test_the_call_goes_to_everybody_convened_with_the_agenda(self):
        first = self._minute()
        minute = self._nfc_minute(attendance_mode='manual', agenda_ids=[(0, 0, {'sequence': 10, 'name': 'Budget for the workshop'})])
        minute.action_send_call()
        mail = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)])
        self.assertEqual(mail.email_to, 'minute.writer@example.com')
        self.assertIn('Budget for the workshop', mail.body_html)
        self.assertIn('Open the minute in EMS', mail.body_html, "inside the meetings card layout, with its button")
        self.assertIn(f"/odoo/action-ems.action_minute/{minute.id}", mail.body_html)
        self.assertIn('12:30', mail.body_html, "the time the centre reads, not UTC")
        self.assertIn(f"/odoo/action-ems.action_minute/{first.id}", mail.body_html, "a link to the previous minute, to read before approving it")
        self.assertNotIn('replaces the one sent before', mail.body_html)
        self.assertIn('calendar.google.com/calendar/render', mail.body_html)
        self.assertIn('dates=20270114T113000Z%2F20270114T130000Z', mail.body_html, "start and end in UTC: 11:30 plus an hour and a half")
        self.assertIn('Budget+for+the+workshop', mail.body_html)
        self.assertTrue(minute.call_sent_datetime)
        self.assertEqual(minute.call_recipient_count, 1)

    def test_the_call_is_signed_by_the_departments_chief_not_by_the_writer(self):
        chief = create_role_employee(self, create_role_user(self, 'teacher', 'minute.chief@example.com', name='Minute Department Chief'))
        self.department.manager_id = chief
        minute = self._nfc_minute(attendance_mode='manual')
        self.assertEqual(minute._ems_convener().id, chief.id)
        minute.action_send_call()
        mail = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)])
        self.assertIn('Minute Department Chief', mail.body_html)
        minute.approver_employee_id = False
        self.assertEqual(minute._ems_convener().id, self.employee.id, "nobody named to approve it: whoever writes it")

    def test_who_approves_is_proposed_from_the_scope_and_can_be_anybody(self):
        chief = create_role_employee(self, create_role_user(self, 'teacher', 'minute.approver.chief@example.com', name='Minute Approver Chief'))
        seminar = create_role_employee(self, create_role_user(self, 'teacher', 'minute.approver.seminar@example.com', name='Minute Approver Seminar'))
        self.department.write({'manager_id': chief.id, 'seminar_chief_id': seminar.id})
        minute = self._minute()
        self.assertEqual(minute.approver_candidate_ids.ids, [chief.id, seminar.id])
        self.assertEqual(minute.approver_employee_id.id, chief.id, "the department's chief by default")
        Employee = self.env['hr.employee.public'].with_context(ems_first_ids=minute.approver_candidate_ids.ids)
        offered = [result[0] for result in Employee.name_search('', limit=8)]
        self.assertEqual(offered[:2], [chief.id, seminar.id], "the scope's own people come first in the dropdown")
        self.assertGreater(len(offered), 2, "and everybody else follows, so anybody can still be chosen")
        self.assertEqual([result[0] for result in Employee.name_search('Minute Approver Seminar')], [seminar.id])
        minute.approver_employee_id = self.employee.id
        minute.with_user(self.user).action_start_meeting()
        self.assertEqual(minute.approver_employee_id.id, self.employee.id, "a choice made by hand is kept")

    def test_the_place_names_the_room_with_its_code(self):
        room = self.env['ems.space'].search([], limit=1)
        minute = self._minute(space_id=room.id, modality='hybrid', place_text='Video call')
        self.assertEqual(minute.place_name, f"{room.name} ({room.code}) - Video call")
        self.assertEqual(self._minute().place_name, "")

    def test_the_call_can_be_sent_again_and_says_so(self):
        minute = self._nfc_minute(attendance_mode='manual')
        minute.action_send_call()
        minute.write({'start_datetime': datetime(2027, 1, 15, 9, 0)})
        minute.action_send_call()
        mails = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)], order='id')
        self.assertEqual(len(mails), 2)
        self.assertIn('replaces the one sent before', mails[1].body_html)
        self.assertIn('10:00', mails[1].body_html)

    def test_no_call_once_sent_for_approval_or_without_recipients(self):
        self.employee.work_email = False
        minute = self._nfc_minute(attendance_mode='manual')
        with self.assertRaises(UserError):
            minute.action_send_call()
        self.mail_transport.reset_mock()
        self.employee.work_email = 'minute.writer@example.com'
        for state in ('to_approve', 'approved'):
            minute.sudo().state = state
            with self.assertRaises(UserError):
                minute.action_send_call()
        self.mail_transport.assert_not_called()

    def test_the_call_goes_to_each_person_in_a_message_of_their_own(self):
        """Issue #1009: one message to the whole staff was refused past 50 recipients."""
        others = self.env['hr.employee']
        for number in range(2):
            others |= create_role_employee(self, create_role_user(self, 'teacher', f"minute.staff{number}@example.com",
                                                                  name=f"Minute Staff {number}"))
            others[-1].work_email = f"minute.staff{number}@example.com"
        minute = self._nfc_minute(attendance_mode='manual')
        minute.sudo().attendee_ids = [(4, employee_id) for employee_id in others.ids]
        cron = self.env.ref('mail.ir_cron_mail_scheduler_action')
        triggers = self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)])
        self.mail_transport.reset_mock()
        minute.action_send_call()
        mails = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id)])
        self.assertEqual(sorted(mails.mapped('email_to')),
                         ['minute.staff0@example.com', 'minute.staff1@example.com', 'minute.writer@example.com'])
        self.assertEqual(len(set(mails.mapped('body_html'))), 1, "the same message for everybody")
        self.assertEqual(minute.call_recipient_count, 3)
        self.mail_transport.assert_not_called()
        self.assertEqual(set(mails.mapped('state')), {'outgoing'}, "queued: the screen does not wait for them")
        self.assertGreater(self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)]), triggers,
                           "and the mail queue is woken up, not left for its hourly run")

    # --- Draft for the participants (issue #755) ------------------------------------------------

    def _held_minute(self):
        absentee = create_role_employee(self, create_role_user(self, 'teacher', 'minute.absent@example.com', name='Minute Absent Teacher'),
                                        department_id=self.department.id)
        absentee.work_email = 'minute.absent@example.com'
        minute = self._minute(attendance_mode='manual')
        minute.write({
            'attendee_ids': [(6, 0, [self.employee.id])],
            'absentee_ids': [(6, 0, [absentee.id])],
            'guest_ids': [(0, 0, {'name': 'Ana', 'surname': 'Guest', 'email': 'ana.guest@example.com'}),
                          (0, 0, {'name': 'Pau', 'surname': 'Away', 'email': 'pau.away@example.com', 'attended': False})],
        })
        minute.section_value_ids.filtered('required').content = "<p>Discussed.</p>"
        minute.action_start_meeting()
        return minute

    def _draft_mails(self, minute):
        return self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id),
                                                    ('subject', 'like', 'Draft minute')])

    def test_the_draft_goes_to_everybody_convened(self):
        minute = self._held_minute()
        minute.with_user(self.user).action_send_draft()
        mails = self._draft_mails(minute)
        staff = mails.filtered(lambda mail: mail.email_to == 'minute.writer@example.com')
        self.assertEqual(len(staff), 1, "each person in a message of their own (issue #1009)")
        self.assertTrue(mails.filtered(lambda mail: mail.email_to == 'minute.absent@example.com'), "whoever was absent gets it too")
        self.assertIn(f'/report/pdf/ems.report_minute/{minute.id}', staff.body_html, "the staff get the link to the draft's PDF")
        self.assertFalse(staff.attachment_ids)
        guest = mails.filtered(lambda mail: 'ana.guest@example.com' in mail.email_to)
        self.assertEqual(len(guest), 1, "a guest gets a message of their own")
        self.assertEqual(guest.attachment_ids.mimetype, 'application/pdf', "with the PDF attached, having no account")
        self.assertNotIn('/report/pdf', guest.body_html)
        self.assertNotIn('/odoo/action-ems.action_minute', guest.body_html, "no button to a minute they cannot open")
        self.assertTrue(mails.filtered(lambda mail: 'pau.away@example.com' in mail.email_to), "and so does a guest who did not come")
        self.assertTrue(minute.message_ids.filtered(lambda message: 'Draft sent to 4 people' in (message.body or '')))

    def test_the_draft_is_sent_with_the_minute_for_approval(self):
        minute = self._held_minute()
        wizard = self.env['ems.minute.submit.wizard'].with_user(self.user).create({'minute_id': minute.id, 'send_draft': True})
        self.assertEqual(wizard.recipient_count, 4)
        wizard.action_confirm()
        self.assertEqual(minute.state, 'to_approve')
        self.assertEqual(len(self._draft_mails(minute)), 4, "one per person")
        minute.with_user(self.user).action_send_draft()
        self.assertEqual(len(self._draft_mails(minute)), 8, "and again while it waits for approval")

    def test_sending_for_approval_without_the_draft(self):
        minute = self._held_minute()
        self.env['ems.minute.submit.wizard'].with_user(self.user).create({'minute_id': minute.id, 'send_draft': False}).action_confirm()
        self.assertEqual(minute.state, 'to_approve')
        self.assertFalse(self._draft_mails(minute))

    def test_whoever_only_reads_the_minute_cannot_send_its_draft(self):
        minute = self._held_minute()
        other = self.env['hr.department'].create({'name': 'Minute Reader Department'})
        reader = create_role_user(self, 'teacher', 'minute.draft.reader@example.com', name='Minute Draft Reader')
        reader_employee = create_role_employee(self, reader, department_id=other.id)
        minute.attendee_ids |= self.env['hr.employee.public'].browse(reader_employee.id)
        self.assertTrue(minute.with_user(reader).search([('id', '=', minute.id)]), "an attendee reads it")
        with self.assertRaises(AccessError):
            minute.with_user(reader).action_send_draft()
        with self.assertRaises(AccessError):
            minute.with_user(reader).action_open_submit_dialog()

    def test_no_draft_before_the_meeting_or_once_approved(self):
        minute = self._minute()
        with self.assertRaises(UserError):
            minute.action_send_draft()
        minute.action_start_meeting()
        minute.section_value_ids.filtered('required').content = "<p>Discussed.</p>"
        minute.action_submit()
        minute.action_approve()
        with self.assertRaises(UserError):
            minute.action_send_draft()

    def test_the_approved_minute_goes_to_everybody_convened(self):
        """Issue #822: approving closes the process with the approved PDF for every participant,
        whatever the modality - a link for the staff, the file attached for a guest."""
        minute = self._held_minute()
        minute.action_submit()
        minute.action_approve()
        mails = self.env['mail.mail'].sudo().search([('model', '=', 'ems.minute'), ('res_id', '=', minute.id),
                                                     ('subject', 'like', 'Approved minute')])
        staff = mails.filtered(lambda mail: mail.email_to == 'minute.writer@example.com')
        self.assertTrue(mails.filtered(lambda mail: mail.email_to == 'minute.absent@example.com'), "whoever was absent gets it too")
        self.assertIn(f'/web/content/{minute.pdf_attachment_id.id}', staff.body_html, "the approved PDF, not a new rendering")
        guest = mails.filtered(lambda mail: 'ana.guest@example.com' in mail.email_to)
        self.assertEqual(guest.attachment_ids.mimetype, 'application/pdf')
        self.assertNotIn('/web/content', guest.body_html)
        self.assertTrue(minute.message_ids.filtered(lambda message: 'Approved minute sent to 4 people' in (message.body or '')))

    def test_a_participant_who_missed_the_meeting_finds_it_among_theirs(self):
        """The default "Mine" filter counts whoever was convened, whether they came or not."""
        minute = self._held_minute()
        absentee = minute.absentee_ids
        arch = etree.fromstring(self.env.ref('ems.view_minute_search').arch)
        domain = safe_eval(arch.xpath("//filter[@name='mine']")[0].get('domain'), {'uid': absentee.user_id.id})
        self.assertIn(minute, self.env['ems.minute'].search(domain))

    # --- Deleting ---------------------------------------------------------------------------------

    def test_the_writer_deletes_a_draft_minute_with_its_attendance_session(self):
        minute = self._nfc_minute()
        presence = minute.presence_id.sudo()
        self.assertTrue(presence)
        minute.action_delete()
        self.assertFalse(minute.exists())
        self.assertFalse(presence.exists())

    def test_only_a_draft_minute_can_be_deleted(self):
        minute = self._minute()
        minute.state = 'meeting'
        with self.assertRaises(UserError):
            minute.unlink()

    def test_somebody_outside_the_minute_cannot_delete_it(self):
        outsider = create_role_user(self, 'teacher', 'minute.outsider@example.com')
        create_role_employee(self, outsider, name='Minute Outsider')
        minute = self._minute()
        with self.assertRaises(AccessError):
            minute.with_user(outsider).unlink()
        self.assertTrue(minute.exists())

    # --- Holding the meeting ---------------------------------------------------------------------

    def test_a_meeting_is_prepared_then_held_then_sent_for_approval(self):
        minute = self._minute().with_user(self.user)
        self.assertEqual(minute.state, 'draft')
        minute.action_start_meeting()
        self.assertEqual(minute.state, 'meeting')
        with self.assertRaises(UserError):
            minute.action_start_meeting()
        minute.action_back_to_draft()
        self.assertEqual(minute.state, 'draft')
        minute.action_start_meeting()
        minute.action_submit()
        self.assertEqual(minute.state, 'to_approve')
        minute.action_back_to_meeting()
        self.assertEqual(minute.state, 'meeting')

    def test_sending_for_approval_is_recorded_for_the_writers_stamp(self):
        """Who sent it and when is the writer's stamp in the PDF; going back to the meeting takes
        it back, since what is sent next is another text."""
        minute = self._minute().with_user(self.user)
        minute.action_start_meeting()
        minute.action_submit()
        self.assertEqual(minute.submitted_by_id, self.user)
        self.assertTrue(minute.submission_date)
        minute.action_back_to_meeting()
        self.assertFalse(minute.submission_date)
        self.assertFalse(minute.submitted_by_id)

    def test_the_draft_can_be_read_as_a_pdf_before_it_is_approved(self):
        minute = self._minute(agenda_ids=[(0, 0, {'sequence': 10, 'name': 'Only item', 'notes': '<p>Said about it.</p>'})]).with_user(self.user)
        minute.action_start_meeting()
        action = minute.action_open_draft_pdf()
        self.assertEqual(action['url'], f"/report/pdf/ems.report_minute/{minute.id}")
        html = self.env['ir.actions.report']._render_qweb_html('ems.action_report_minute', minute.ids)[0].decode()
        self.assertIn('Draft, not approved yet', html)
        self.assertIn('Said about it.', html, "what was written on each item is printed, without waiting for the approval to put it together")
        self.assertEqual(self.env['ems.minute']._ems_people_label(self.env['hr.employee.public'].browse(self.employee.id)), self.employee.name)

    def test_every_page_names_the_iso_document_the_minute_is_printed_on(self):
        html = self.env['ir.actions.report']._render_qweb_html('ems.action_report_minute', self._minute().ids)[0].decode()
        footer = html[html.index('o_ems_footer_note'):]
        self.assertIn('PE3.01.22', footer[:300], "the note goes in the layout's footer, repeated on each page")
        self.assertIn('Revisió: 02/11/2026', footer[:300])

    def test_the_pdf_is_printed_in_the_centre_language_whoever_prints_it(self):
        # The class sets the centre language to the source one (en_US): a user working in Spanish
        # still gets the minute in it.
        if not self.env['res.lang']._lang_get('es_ES'):
            self.skipTest("needs Spanish installed")
        minute = self._minute()
        html = self.env['ir.actions.report'].with_context(lang='es_ES')._render_qweb_html(
            'ems.action_report_minute', minute.ids)[0].decode()
        self.assertIn('lang="en-US"', html)

    def test_the_development_is_put_together_from_the_items(self):
        minute = self._minute(agenda_ids=[
            (0, 0, {'sequence': 20, 'name': 'Second item', 'notes': '<p>Said second.</p>'}),
            (0, 0, {'sequence': 10, 'name': 'First item', 'notes': '<p>Said <b>first</b>.</p>'}),
        ])
        development = minute.section_value_ids.filtered(lambda value: value.kind == 'development')
        self.assertFalse(development.is_written, "a minute with items does not ask for the development as a text of its own")
        self.assertTrue(minute.section_value_ids.filtered(lambda value: value.section_id.code == 'PRECS').is_written)
        minute.action_start_meeting()
        minute.action_submit()
        self.assertIn('1. First item', development.content)
        self.assertIn('<b>first</b>', development.content)
        self.assertLess(development.content.index('First item'), development.content.index('Second item'))
        minute.sudo().action_approve()
        self.assertEqual(minute.state, 'approved', "the development it requires is there")

    def test_reviewing_an_agreement_in_the_minute_follows_it_up(self):
        """What the meeting says about an open agreement lands in the agreement's own follow-up:
        the note, a new deadline, and whether it is closed."""
        first = self._minute()
        agreement = self.env['ems.quality.action'].create({
            'name': 'Hand in the plans', 'type': 'agreement', 'course_id': self.course.id,
            'department_id': self.department.id, 'minute_id': first.id, 'deadline_date': '2026-10-01',
        })
        second = self._minute().with_user(self.user)
        review = second.agreement_review_ids
        self.assertEqual(review.action_id, agreement)
        self.assertFalse(agreement.followup_ids, "nothing said yet: the agreement is left as it was")
        review.write({'note': 'Three are still missing', 'new_deadline_date': '2026-11-15'})
        self.assertEqual(agreement.followup_ids.description, 'Three are still missing')
        self.assertEqual(agreement.followup_ids.date, second.date)
        self.assertEqual(agreement.state, 'in_progress')
        self.assertEqual(str(agreement.deadline_date), '2026-11-15')
        review.note = 'All handed in'
        review.is_closed = True
        self.assertEqual(len(agreement.followup_ids), 1, "one entry per minute, kept in step with it")
        self.assertEqual(agreement.followup_ids.description, 'All handed in')
        self.assertEqual(agreement.state, 'closed')
        third = self._minute()
        self.assertFalse(third.agreement_review_ids, "a closed agreement is not brought to the next meeting")
        review.write({'note': False, 'is_closed': False})
        self.assertFalse(agreement.followup_ids, "taking back what was written takes the entry back too")

    # --- Filing in Drive (issue #769) ------------------------------------------------------------

    def _drive_jobs(self, key_start):
        return self.env['queue.job'].search([('identity_key', '=like', f'{key_start}%')])

    def _enable_drive(self, dry_run=False):
        self.env.company.write({
            'google_ws_enabled': True,
            'google_ws_dry_run': dry_run,
            'minute_drive_folder_url': 'https://drive.google.com/drive/folders/18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z?usp=drive_link',
        })

    def _drive_service(self):
        service = MagicMock()
        service.files.return_value.create.return_value.execute.return_value = {'id': 'FILE1', 'webViewLink': 'https://drive.google.com/file/d/FILE1/view'}
        service.files.return_value.update.return_value.execute.return_value = {'id': 'FILE1', 'webViewLink': 'https://drive.google.com/file/d/FILE1/view'}
        patcher = patch.object(type(self.env['google.workspace.mixin']), '_gw_get_drive_service', return_value=service)
        patcher.start()
        self.addCleanup(patcher.stop)
        return service.files.return_value

    def test_nothing_goes_to_drive_without_a_folder(self):
        self.env.company.minute_drive_folder_url = False
        minute = self._minute()
        minute.action_start_meeting()
        self.assertFalse(self._drive_jobs(f'ems_drive_upload_ems.minute_{minute.id}'))

    def test_the_folder_is_read_from_its_link_or_its_id(self):
        self._enable_drive()
        self.assertEqual(self.env['ems.minute']._ems_drive_folder_id(), '18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z')
        self.env.company.minute_drive_folder_url = '18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z'
        self.assertEqual(self.env['ems.minute']._ems_drive_folder_id(), '18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z')
        self.env.company.google_ws_enabled = False
        self.assertFalse(self.env['ems.minute']._ems_drive_folder_id(), "Google Workspace switched off files nothing")

    def test_creating_and_each_change_of_state_file_the_minute_once(self):
        self._enable_drive()
        minute = self._minute()
        key = f'ems_drive_upload_ems.minute_{minute.id}'
        self.assertEqual(len(self._drive_jobs(key)), 1, "queued when it is created")
        minute.with_user(self.user).action_start_meeting()
        self.assertEqual(len(self._drive_jobs(key)), 1, "a change of state while one is waiting files it once")
        self._drive_jobs(key).unlink()
        minute.agenda_html = '<p>Edited</p>'
        self.assertFalse(self._drive_jobs(key), "an edit waits for the next change of state")
        minute.with_user(self.user).action_back_to_draft()
        self.assertEqual(len(self._drive_jobs(key)), 1, "whoever writes the minute queues it, without rights on the job queue")
        files = self._drive_service()
        minute.with_user(self.user)._ems_upload_to_drive()
        self.assertEqual(files.create.call_count, 1, "and the job, run as them, files it")

    def test_the_file_is_created_once_and_then_replaced(self):
        self._enable_drive()
        files = self._drive_service()
        minute = self._minute()
        minute._ems_upload_to_drive()
        body = files.create.call_args.kwargs['body']
        self.assertEqual(body, {'name': f'{minute.code}.pdf', 'parents': ['18CzLabbkkD6vkAOkhDAuu1jZiFCNC-0z']})
        self.assertTrue(files.create.call_args.kwargs['supportsAllDrives'], "the folder is in a shared drive")
        self.assertEqual(minute.drive_file_id, 'FILE1')
        self.assertEqual(minute.drive_url, 'https://drive.google.com/file/d/FILE1/view')
        minute.action_start_meeting()
        minute._ems_upload_to_drive()
        self.assertEqual(files.create.call_count, 1, "only one version is kept: the same file")
        self.assertEqual(files.update.call_args.kwargs['fileId'], 'FILE1')

    def test_a_file_deleted_in_drive_is_filed_again(self):
        self._enable_drive()
        files = self._drive_service()
        minute = self._minute()
        minute.drive_file_id = 'GONE'
        files.update.return_value.execute.side_effect = HttpError(MagicMock(status=404), b'not found')
        minute._ems_upload_to_drive()
        self.assertEqual(files.create.call_count, 1)
        self.assertEqual(minute.drive_file_id, 'FILE1')

    def test_an_approved_minute_files_the_pdf_of_its_approval(self):
        self._enable_drive()
        minute = self._minute()
        minute.section_value_ids.filtered(lambda value: value.required).content = "<p>Discussed.</p>"
        minute.action_submit()
        minute.action_approve()
        self.assertEqual(minute._ems_drive_pdf(), minute.pdf_attachment_id.raw)

    def test_deleting_the_minute_sends_its_file_to_the_bin(self):
        self._enable_drive()
        files = self._drive_service()
        minute = self._minute()
        minute.drive_file_id = 'FILE1'
        minute.unlink()
        self.assertEqual(len(self._drive_jobs('ems_drive_trash_FILE1')), 1)
        self.env['ems.minute']._ems_drive_trash('FILE1')
        files.update.assert_called_once_with(fileId='FILE1', body={'trashed': True}, supportsAllDrives=True)

    def test_dry_run_never_calls_google(self):
        self._enable_drive(dry_run=True)
        files = self._drive_service()
        minute = self._minute()
        minute._ems_upload_to_drive()
        self.env['ems.minute']._ems_drive_trash('FILE1')
        self.assertFalse(files.create.called or files.update.called)
        self.assertFalse(minute.drive_file_id)

    # --- Files attached as annexes (issue #803) ---------------------------------------------------

    def _upload(self, name, user=None):
        """A file as the form's upload button leaves it: on the minute's model, with no record yet
        when the minute is still unsaved."""
        return self.env['ir.attachment'].with_user(user or self.user).create({
            'name': name, 'raw': b'%PDF-1.4', 'mimetype': 'application/pdf', 'res_model': 'ems.minute', 'res_id': 0})

    def test_a_file_uploaded_before_saving_belongs_to_the_minute(self):
        """Uploaded before the minute is saved, the file is still everybody's who reads the minute,
        not only the writer's who uploaded it."""
        reader = create_role_user(self, 'teacher', 'minute.annex.reader@example.com', name='Minute Annex Reader')
        create_role_employee(self, reader, department_id=self.department.id)
        annex = self._upload('Budget.pdf')
        minute = self._minute(annex_attachment_ids=[(6, 0, annex.ids)])
        self.assertEqual((annex.res_model, annex.res_id), ('ems.minute', minute.id))
        self.assertEqual(annex.with_user(reader).raw, b'%PDF-1.4', "an attendee can open it")

    def test_a_file_uploaded_by_someone_else_is_not_taken_over(self):
        other = create_role_user(self, 'teacher', 'minute.annex.other@example.com', name='Minute Annex Other')
        annex = self._upload('Not mine.pdf', user=other)
        minute = self._minute()
        minute.with_user(self.user).write({'annex_attachment_ids': [(4, annex.id)]})
        self.assertFalse(annex.res_id, "only the files the person saving has uploaded are linked")

    def test_the_pdf_lists_the_files_attached(self):
        minute = self._minute(annex_attachment_ids=[(6, 0, self._upload('Budget 2026.pdf').ids)])
        html = self.env['ir.actions.report']._render_qweb_html('ems.action_report_minute', minute.ids)[0].decode()
        self.assertIn('Budget 2026.pdf', html)

    # What the form does not offer, a call to the server does not do either (issue #976).

    def _mine(self, **overrides):
        return self._minute(**overrides).with_user(self.user)

    def test_the_state_is_not_written_nor_created_by_hand(self):
        minute = self._mine()
        for state in ('meeting', 'to_approve', 'approved'):
            with self.subTest(state), self.assertRaisesRegex(UserError, 'buttons of the form'):
                minute.write({'state': state})
        # A context flag sent by the client lifts nothing.
        with self.assertRaisesRegex(UserError, 'buttons of the form'):
            minute.with_context(ems_state_flow=True).write({'state': 'approved'})
        # Not even the administrator, who has no screen for it either.
        admin = self.env.ref('base.user_admin')
        admin.lang = 'en_US'
        Minute = self.env['ems.minute'].with_user(admin)
        values = {'type_id': self.type.id, 'department_id': self.department.id, 'course_id': self.course.id}
        with self.assertRaisesRegex(UserError, 'buttons of the form'):
            Minute.create(dict(values, state='approved'))
        with self.assertRaisesRegex(UserError, 'buttons of the form'):
            Minute.with_context(default_state='approved').create(values)
        # The buttons do move it.
        minute.action_start_meeting()
        self.assertEqual(minute.state, 'meeting')

    def test_each_action_only_from_where_its_button_is(self):
        minute = self._mine()
        with self.assertRaisesRegex(UserError, 'being held'):
            minute.action_submit()
        minute.sudo().write({'state': 'to_approve'})
        with self.assertRaisesRegex(UserError, 'back to the meeting, not to draft'):
            minute.action_back_to_draft()
