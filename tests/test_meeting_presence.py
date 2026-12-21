# -*- coding: utf-8 -*-

import html
import json
import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tests.common import HttpCase, TransactionCase

from odoo.addons.ems.models.meetings.presence import kiosk_short_name

from .common import course_monday, create_absence, create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user, mock_outgoing_email


class MeetingPresenceFixtures:
    """Fictitious staff shared by the model tests and the controller tests: a teacher in a
    department, another in a child department, an ASP, an archived teacher and a workgroup."""

    @classmethod
    def _setup_fixtures(cls):
        # hr.employee.create() may post a chatter note that reaches real followers - see
        # CLAUDE.md's "Email safety in tests".
        mock_outgoing_email(cls)
        Employee = cls.env['hr.employee']
        cls.department = cls.env['hr.department'].create({'name': 'Test Presence Department'})
        cls.child_department = cls.env['hr.department'].create({
            'name': 'Test Presence Child Department', 'parent_id': cls.department.id,
        })
        cls.teacher = Employee.create({
            'name': 'Presence Teacher', 'employee_type': 'teacher',
            'barcode': 'TESTPRES001', 'department_id': cls.department.id,
        })
        cls.child_teacher = Employee.create({
            'name': 'Presence Child Teacher', 'employee_type': 'teacher',
            'barcode': 'TESTPRES002', 'department_id': cls.child_department.id,
        })
        cls.asp = Employee.create({
            'name': 'Presence ASP', 'employee_type': 'asp', 'barcode': 'TESTPRES003',
        })
        cls.archived_teacher = Employee.create({
            'name': 'Presence Archived Teacher', 'employee_type': 'teacher',
            'barcode': 'TESTPRES004', 'active': False,
        })
        cls.workgroup = cls.env['ems.workgroup'].create({
            'name': 'Test Presence Workgroup',
            'employee_ids': [(6, 0, [cls.teacher.id, cls.asp.id])],
        })

    def _public(self, employee):
        return self.env['hr.employee.public'].browse(employee.id)

    @classmethod
    def _session(cls, **vals):
        return cls.env['ems.meeting.presence'].create({'name': 'Test staff meeting', **vals})

    def _line(self, session, employee):
        return session.line_ids.filtered(lambda line: line.employee_id.id == employee.id)

    @contextmanager
    def _at(self, moment):
        """Freeze 'now' for whatever the scan reads it for. Only for the code that asks for it at
        call time: a field default keeps the function it was declared with, so a session that has
        to start at a given moment is created with an explicit 'date'."""
        with patch.object(fields.Datetime, 'now', return_value=fields.Datetime.to_datetime(moment)):
            yield


class TestMeetingPresence(MeetingPresenceFixtures, TransactionCase):
    """Issue #521: attendance to a meeting confirmed with the NFC tag. See
    docs/en/developers/meetings/meeting_presence.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_fixtures()

    # -- convened list -------------------------------------------------------------------

    def test_all_teachers_scope_convenes_active_teachers_only(self):
        session = self._session(scope='all_teachers')
        convened = session.line_ids.employee_id
        self.assertIn(self._public(self.teacher), convened)
        self.assertIn(self._public(self.child_teacher), convened)
        self.assertNotIn(self._public(self.asp), convened)
        self.assertNotIn(self._public(self.archived_teacher), convened)
        self.assertTrue(all(line.is_convened for line in session.line_ids))
        # Every real teacher of the database is convened: whoever has an absence right now is
        # justified by EMS (issue #776), everybody else starts pending.
        self.assertTrue(all(line.state == ('justified' if line.on_leave else 'pending') for line in session.line_ids))
        self.assertEqual(self._line(session, self._public(self.teacher)).state, 'pending')

    def test_all_staff_scope_includes_asp(self):
        convened = self._session(scope='all_staff').line_ids.employee_id
        self.assertIn(self._public(self.teacher), convened)
        self.assertIn(self._public(self.asp), convened)
        self.assertNotIn(self._public(self.archived_teacher), convened)

    def test_department_scope_includes_child_departments(self):
        session = self._session(scope='department', department_id=self.department.id)
        self.assertEqual(session.line_ids.employee_id,
                         self._public(self.teacher) | self._public(self.child_teacher))

    def test_workgroup_scope_convenes_its_members(self):
        session = self._session(scope='workgroup', workgroup_id=self.workgroup.id)
        self.assertEqual(session.line_ids.employee_id, self._public(self.teacher) | self._public(self.asp))

    def test_group_scope_convenes_its_teachers_and_tutor(self):
        # The tutor counts even without a subject of their own in the group.
        _level, study, group = create_level_study_group(self, 'TPG', group={'tutor_id': self.child_teacher.id})
        subject = self.env['ems.subject'].create({
            'code': 'TPG001', 'acronym': 'TPG', 'name': 'TPG Subject', 'study_ids': [(6, 0, study.ids)]})
        self.env['ems.teaching'].create({'teacher_id': self.teacher.id, 'group_id': group.id, 'subject_id': subject.id})
        session = self._session(scope='group', group_id=group.id)
        self.assertEqual(session.line_ids.employee_id, self._public(self.teacher) | self._public(self.child_teacher))

    def test_manual_scope_starts_empty(self):
        self.assertFalse(self._session(scope='manual').line_ids)

    def test_scope_target_is_required(self):
        with self.assertRaises(ValidationError):
            self._session(scope='department')
        with self.assertRaises(ValidationError):
            self._session(scope='workgroup')
        with self.assertRaises(ValidationError):
            self._session(scope='group')

    def test_load_convened_only_adds_never_removes(self):
        session = self._session(scope='department', department_id=self.department.id)
        # Someone convened by hand, who is not in the scope, and a scan already made.
        extra = self.env['ems.meeting.presence.line'].create({
            'presence_id': session.id, 'employee_id': self.asp.id,
        })
        self._line(session, self.teacher).state = 'present'
        # The scope grows: a new teacher joins the department.
        newcomer = self.env['hr.employee'].create({
            'name': 'Presence Newcomer', 'employee_type': 'teacher', 'department_id': self.department.id,
        })
        session.action_load_convened()
        self.assertIn(self._public(newcomer), session.line_ids.employee_id)
        self.assertIn(extra, session.line_ids)
        self.assertEqual(self._line(session, self.teacher).state, 'present')
        self.assertEqual(len(session.line_ids.filtered(lambda line: line.employee_id.id == self.teacher.id)), 1)

    def test_employee_is_unique_per_session(self):
        session = self._session(scope='manual')
        Line = self.env['ems.meeting.presence.line']
        Line.create({'presence_id': session.id, 'employee_id': self.teacher.id})
        with self.assertRaises(Exception):
            Line.create({'presence_id': session.id, 'employee_id': self.teacher.id})

    # -- time window ---------------------------------------------------------------------

    def test_a_new_session_lasts_two_hours_by_default(self):
        session = self._session(scope='manual', date='2026-10-01 17:00:00')
        self.assertEqual(session.duration, 2.0)
        self.assertEqual(session.date_end, datetime(2026, 10, 1, 19, 0, 0))

    def test_end_and_duration_follow_each_other(self):
        session = self._session(scope='manual', date='2026-10-01 17:00:00', date_end='2026-10-01 20:30:00')
        self.assertEqual(session.duration, 3.5)
        session.duration = 1.5
        self.assertEqual(session.date_end, datetime(2026, 10, 1, 18, 30, 0))
        # Moving the start moves the whole window: the meeting keeps its length.
        session.date = '2026-10-02 09:00:00'
        self.assertEqual((session.date_end, session.duration), (datetime(2026, 10, 2, 10, 30, 0), 1.5))
        session.date_end = '2026-10-02 12:00:00'
        self.assertEqual(session.duration, 3.0)

    def test_the_meeting_must_end_after_it_starts(self):
        with self.assertRaises(ValidationError):
            self._session(scope='manual', date='2026-10-01 17:00:00', date_end='2026-10-01 16:00:00')
        session = self._session(scope='manual')
        with self.assertRaises(ValidationError):
            session.duration = 0

    def test_the_form_keeps_start_end_and_duration_consistent(self):
        with Form(self.env['ems.meeting.presence']) as form:
            form.name = 'Form meeting'
            form.scope = 'manual'
            form.date = '2026-10-01 17:00:00'
            self.assertEqual(form.date_end, datetime(2026, 10, 1, 19, 0, 0))
            form.duration = 3.0
            self.assertEqual(form.date_end, datetime(2026, 10, 1, 20, 0, 0))
            form.date_end = '2026-10-01 18:30:00'
            self.assertEqual(form.duration, 1.5)
            form.date = '2026-10-05 09:00:00'
            self.assertEqual(form.date_end, datetime(2026, 10, 5, 10, 30, 0))
        session = form.record
        self.assertEqual((session.date, session.date_end, session.duration),
                         (datetime(2026, 10, 5, 9, 0, 0), datetime(2026, 10, 5, 10, 30, 0), 1.5))

    def test_the_kiosk_only_takes_tags_inside_the_window(self):
        session = self._session(scope='department', department_id=self.department.id,
                                date='2026-10-01 17:00:00', date_end='2026-10-01 19:00:00')
        session.action_open()
        with self._at('2026-10-01 16:59:59'):
            self.assertEqual(session._ems_kiosk_status(), 'not_open')
            self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'not_open')
        self.assertFalse(session.line_ids.filtered(lambda line: line.state == 'present'))
        with self._at('2026-10-01 17:00:00'):
            self.assertEqual(session._ems_kiosk_status(), 'open')
            self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'ok')
        with self._at('2026-10-01 19:00:00'):
            self.assertEqual(session._ems_register_scan('TESTPRES002')['status'], 'ok')
        with self._at('2026-10-01 19:00:01'):
            self.assertEqual(session._ems_kiosk_status(), 'closed')
            self.assertEqual(session._ems_register_scan('TESTPRES003')['status'], 'closed')
        self.assertEqual(session.present_count, 2)
        self.assertFalse(self._line(session, self.asp))

    def test_the_window_does_not_open_a_draft_or_reopen_a_closed_session(self):
        session = self._session(scope='manual', date='2026-10-01 17:00:00')
        with self._at('2026-10-01 18:00:00'):
            self.assertEqual(session._ems_kiosk_status(), 'not_open')
            session.action_open()
            self.assertEqual(session._ems_kiosk_status(), 'open')
            session.action_close()
            self.assertEqual(session._ems_kiosk_status(), 'closed')

    def test_marking_by_hand_ignores_the_window(self):
        session = self._session(scope='department', department_id=self.department.id,
                                date='2026-10-01 17:00:00', date_end='2026-10-01 19:00:00')
        with self._at('2026-10-02 10:00:00'):
            self._line(session, self.teacher).state = 'present'
        self.assertEqual(self._line(session, self.teacher).state, 'present')

    def test_the_kiosk_window_label_uses_the_local_time(self):
        session = self._session(scope='manual', date='2026-10-01 15:00:00', date_end='2026-10-01 17:00:00')
        # 15:00 UTC is 17:00 in Madrid (CEST).
        self.assertEqual(session.with_context(tz='Europe/Madrid')._ems_window_label(), '17:00 - 19:00')
        overnight = self._session(scope='manual', date='2026-10-01 20:00:00', date_end='2026-10-02 06:30:00')
        self.assertEqual(overnight.with_context(tz='Europe/Madrid')._ems_window_label(), '01/10 22:00 - 02/10 08:30')

    # -- opening before the start (issue #1058) -------------------------------------------

    def test_the_kiosk_opens_the_chosen_minutes_before_the_start(self):
        self.env.company.partner_id.tz = 'Europe/Madrid'
        # 15:00 UTC is 17:00 in Madrid (CEST): with 15 minutes, the kiosk opens at 16:45.
        session = self._session(scope='department', department_id=self.department.id,
                                date='2026-10-01 15:00:00', kiosk_lead_minutes=15)
        with self._at('2026-10-01 14:00:00'):
            self.assertEqual(session._ems_opens_label(), '', "a draft opens when someone starts it")
        session.action_open()
        with self._at('2026-10-01 14:44:59'):
            self.assertEqual(session._ems_kiosk_status(), 'not_open')
            self.assertEqual(session._ems_opens_label(), '16:45')
            self.assertEqual(session._ems_register_scan('TESTPRES001'),
                             {'status': 'not_open', 'opens_at': '16:45', **session._ems_kiosk_progress()})
        with self._at('2026-10-01 14:45:00'):
            self.assertEqual(session._ems_kiosk_status(), 'open')
            self.assertEqual(session._ems_opens_label(), '')
            self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'ok')
        self.assertEqual(self._line(session, self.teacher).checkin_time, datetime(2026, 10, 1, 14, 45, 0))

    def test_the_minutes_move_with_the_meeting_and_opening_right_away_does_not(self):
        session = self._session(scope='manual', date='2026-10-01 15:00:00', kiosk_lead_minutes=10)
        self.assertEqual(session.kiosk_opens_at, datetime(2026, 10, 1, 14, 50, 0))
        session.sudo().kiosk_opened_at = '2026-10-01 12:00:00'
        self.assertEqual(session.kiosk_opens_at, datetime(2026, 10, 1, 12, 0, 0))
        session.date = '2026-10-01 15:00:00'
        self.assertEqual(session.kiosk_opened_at, datetime(2026, 10, 1, 12, 0, 0), "the same time changes nothing")
        session.date = '2026-10-02 15:00:00'
        self.assertFalse(session.kiosk_opened_at)
        self.assertEqual(session.kiosk_opens_at, datetime(2026, 10, 2, 14, 50, 0))

    def test_opening_right_away_is_only_written_by_the_meetings_page(self):
        secretary = create_role_user(self, 'secretary', 'test_presence_early_secretary')
        create_role_employee(self, secretary, employee_type='asp')
        session = self._session(scope='manual', date='2026-10-01 15:00:00')
        with self.assertRaises(UserError):
            session.with_user(secretary).write({'kiosk_opened_at': '2026-10-01 12:00:00'})
        session.with_user(secretary).kiosk_lead_minutes = 30
        session.sudo().kiosk_opened_at = '2026-10-01 12:00:00'
        session.with_user(secretary).date = '2026-10-02 15:00:00'
        self.assertFalse(session.kiosk_opened_at, "moving the meeting clears it, whoever moves it")
        self.assertEqual(session.kiosk_lead_minutes, 30)

    def test_the_kiosk_opens_at_most_an_hour_early(self):
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self._session(scope='manual', kiosk_lead_minutes=61)
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self._session(scope='manual', kiosk_lead_minutes=-1)
        self.assertEqual(self._session(scope='manual', kiosk_lead_minutes=60).kiosk_lead_minutes, 60)

    # -- who is in and who is missing ----------------------------------------------------

    def _names(self, items):
        return [item['name'] for item in items]

    def test_the_kiosk_lists_who_is_expected_and_who_is_in(self):
        session = self._open()
        progress = session._ems_kiosk_progress()
        self.assertEqual(self._names(progress['convened']), ['Presence Child', 'Presence Teacher'])
        self.assertEqual(progress['attendees'], [])

        session._ems_register_scan('TESTPRES002')
        progress = session._ems_kiosk_progress()
        self.assertEqual(self._names(progress['convened']), ['Presence Teacher'])
        self.assertEqual(self._names(progress['attendees']), ['Presence Child'])
        self.assertEqual((progress['present_count'], progress['pending_count']), (1, 1))
        # Every scan's answer carries the same picture, so the page updates without asking again.
        answer = session._ems_register_scan('TESTPRES001')
        self.assertEqual(answer['convened'], [])
        self.assertEqual(self._names(answer['attendees']), ['Presence Teacher', 'Presence Child'])

    def test_the_latest_arrival_comes_first_and_carries_the_local_time(self):
        session = self._session(scope='manual', date='2026-10-01 17:00:00', date_end='2026-10-01 19:00:00')
        session.line_ids = [(0, 0, {'employee_id': employee.id}) for employee in (self.teacher, self.child_teacher)]
        session.action_open()
        with self._at('2026-10-01 17:30:00'):
            session._ems_register_scan('TESTPRES001')
        with self._at('2026-10-01 17:45:00'):
            session._ems_register_scan('TESTPRES003')  # the ASP: not convened
        attendees = session.with_context(tz='Europe/Madrid')._ems_kiosk_progress()['attendees']
        self.assertEqual([(item['name'], item['time'], item['not_convened']) for item in attendees],
                         [('Presence ASP', '19:45', True), ('Presence Teacher', '19:30', False)])

    def test_someone_justified_is_neither_expected_nor_in(self):
        session = self._open()
        self._line(session, self.teacher).write({'state': 'justified'})
        progress = session._ems_kiosk_progress()
        self.assertEqual(self._names(progress['convened']), ['Presence Child'])
        self.assertEqual(progress['attendees'], [])

    def test_names_are_sorted_ignoring_accents_and_case(self):
        session = self._session(scope='manual')
        for name in ('Zoe Presence', 'àlex Presence', 'Bea Presence'):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
            session.line_ids = [(0, 0, {'employee_id': employee.id})]
        self.assertEqual(self._names(session._ems_kiosk_progress()['convened']),
                         ['àlex Presence', 'Bea Presence', 'Zoe Presence'])

    # -- short names ---------------------------------------------------------------------

    def test_short_name_drops_the_last_surname_only_when_it_is_certain(self):
        for name, short in (
            ('Juan Morote', 'Juan Morote'),  # nothing to drop
            ('Ada Alsina Pla', 'Ada Alsina'),
            ('Maria del Carmen Fernández Rodríguez', 'Maria del Carmen Fernández'),
            ('Fernando del Olmo Fernández', 'Fernando del Olmo'),  # "del Olmo" is one surname
            ('Josep Maria Vila i Serra', 'Josep Maria Vila'),  # "Vila i Serra" are two
            ("Joan d'Arenys Puig", "Joan d'Arenys"),
            ('Juan Manuel Cañas Serrano', 'Juan Manuel Cañas'),
            ('Susana Alonso Ruano', 'Susana Alonso'),
            # In doubt the whole name stays: a longer name is never a wrong one.
            ('Maribel del Tío', 'Maribel del Tío'),  # the only surname
            ('Olga de la Morena', 'Olga de la Morena'),
            ('Gerardo Jesús Nicolau', 'Gerardo Jesús Nicolau'),  # two given names, one surname
            ('Josep Manel Cos', 'Josep Manel Cos'),
            ('Ana  Belén   Ruiz', 'Ana Belén Ruiz'),  # only the spaces are tidied
            ('', ''),
            (False, ''),
        ):
            self.assertEqual(kiosk_short_name(name), short, name)

    def test_the_lists_show_the_short_name_and_the_card_the_whole_one(self):
        session = self._open()
        self.assertEqual(self._names(session._ems_kiosk_progress()['convened']), ['Presence Child', 'Presence Teacher'])
        answer = session._ems_register_scan('TESTPRES002')
        self.assertEqual(answer['employee_name'], 'Presence Child Teacher')
        self.assertEqual(self._names(answer['attendees']), ['Presence Child'])

    def test_two_people_who_would_look_the_same_keep_their_whole_names(self):
        first = self.env['hr.employee'].create({'name': 'Ana Puig Vila', 'employee_type': 'teacher'})
        self.env['hr.employee'].create({'name': 'Ana Puig Soler', 'employee_type': 'teacher'})
        other = self.env['hr.employee'].create({'name': 'Bea Roca Mas', 'employee_type': 'teacher'})
        session = self._session(scope='manual')
        # Only one of the two is in the meeting: the name is the same whoever else comes, so it
        # does not change under the eyes of the people in the queue.
        session.line_ids = [(0, 0, {'employee_id': first.id}), (0, 0, {'employee_id': other.id})]
        self.assertEqual(self._names(session._ems_kiosk_progress()['convened']), ['Ana Puig Vila', 'Bea Roca'])

    def test_the_lists_are_sorted_by_the_name_they_show(self):
        session = self._session(scope='manual')
        for name in ('Zoe Ruiz Mas', 'Bea Zamora Vila', 'Bea Alba Puig'):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
            session.line_ids = [(0, 0, {'employee_id': employee.id})]
        self.assertEqual(self._names(session._ems_kiosk_progress()['convened']),
                         ['Bea Alba', 'Bea Zamora', 'Zoe Ruiz'])

    # -- the box for typing a code -------------------------------------------------------

    def test_the_code_box_is_a_testing_aid_only_shown_outside_production(self):
        session = self._session(scope='manual')
        params = self.env['ir.config_parameter'].sudo()
        # Undeclared (a clean database, CI) and development: shown.
        params.search([('key', '=', 'ems.environment_type')]).unlink()
        self.assertTrue(session._ems_show_code_box())
        params.set_param('ems.environment_type', 'dev')
        self.assertTrue(session._ems_show_code_box())
        params.set_param('ems.environment_type', 'production')
        self.assertFalse(session._ems_show_code_box())

    # -- kiosk scan ----------------------------------------------------------------------

    def _open(self, **vals):
        session = self._session(scope='department', department_id=self.department.id, **vals)
        session.action_open()
        return session

    def test_scan_marks_a_convened_person_present(self):
        session = self._open()
        result = session._ems_register_scan('TESTPRES001')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['employee_name'], 'Presence Teacher')
        self.assertTrue(result['employee_avatar'])
        line = self._line(session, self.teacher)
        self.assertEqual((line.state, line.method), ('present', 'nfc'))
        self.assertTrue(line.checkin_time)
        self.assertEqual((result['present_count'], result['pending_count']), (1, 1))

    def test_scan_twice_reports_already_and_changes_nothing(self):
        session = self._open()
        session._ems_register_scan('TESTPRES001')
        first_time = self._line(session, self.teacher).checkin_time
        result = session._ems_register_scan('TESTPRES001')
        self.assertEqual(result['status'], 'already')
        self.assertEqual(result['employee_name'], 'Presence Teacher')
        self.assertEqual(self._line(session, self.teacher).checkin_time, first_time)
        self.assertEqual(len(session.line_ids), 2)

    def test_scan_of_a_tag_nobody_owns_is_unknown(self):
        session = self._open()
        for barcode in ('NOSUCHTAG', '', None, '   '):
            self.assertEqual(session._ems_register_scan(barcode)['status'], 'unknown')
        self.assertFalse(session.line_ids.filtered(lambda line: line.state == 'present'))

    def test_scan_strips_surrounding_whitespace(self):
        session = self._open()
        self.assertEqual(session._ems_register_scan('  TESTPRES001\n')['status'], 'ok')

    def test_scan_of_someone_not_convened_adds_them_flagged(self):
        session = self._open()
        result = session._ems_register_scan('TESTPRES003')
        self.assertEqual(result['status'], 'not_convened')
        line = self._line(session, self.asp)
        self.assertEqual((line.state, line.method, line.is_convened), ('present', 'nfc', False))
        self.assertEqual(session._ems_register_scan('TESTPRES003')['status'], 'already')
        self.assertEqual(len(self._line(session, self.asp)), 1)

    def test_scan_of_an_absent_or_justified_person_turns_them_present(self):
        session = self._open()
        line = self._line(session, self.teacher)
        line.state = 'justified'
        self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'ok')
        self.assertEqual(line.state, 'present')

    def test_scan_is_refused_unless_the_session_is_open(self):
        session = self._session(scope='department', department_id=self.department.id)
        self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'not_open')
        session.action_open()
        session.action_close()
        self.assertEqual(session._ems_register_scan('TESTPRES001')['status'], 'closed')
        self.assertFalse(session.line_ids.filtered(lambda line: line.state == 'present'))

    def test_scan_ignores_employees_of_another_company(self):
        # A calendar of its own: without one, resource names the company's default calendar
        # "Standard 40 hours/week", which EMS's unique calendar name already takes on a clean
        # install (the main company's).
        hours = self.env['resource.calendar'].create({
            'name': 'Test Presence Other Company Hours', 'company_id': False,
        })
        other_company = self.env['res.company'].create({
            'name': 'Test Presence Other Company', 'resource_calendar_id': hours.id,
        })
        stranger = self.env['hr.employee'].create({
            'name': 'Presence Stranger', 'employee_type': 'teacher',
            'barcode': 'TESTPRES099', 'company_id': other_company.id,
        })
        session = self._open()
        self.assertEqual(session._ems_register_scan(stranger.barcode)['status'], 'unknown')

    # -- states --------------------------------------------------------------------------

    def test_states_flow_draft_open_closed_and_reopen(self):
        session = self._session(scope='manual')
        self.assertEqual(session.state, 'draft')
        session.action_open()
        self.assertEqual(session.state, 'open')
        session.action_close()
        self.assertEqual(session.state, 'closed')
        session.action_reopen()
        self.assertEqual(session.state, 'open')

    def test_transitions_out_of_order_are_refused(self):
        session = self._session(scope='manual')
        with self.assertRaises(UserError):
            session.action_close()
        with self.assertRaises(UserError):
            session.action_reopen()
        session.action_open()
        with self.assertRaises(UserError):
            session.action_open()

    def test_closing_turns_pending_into_absent_and_keeps_justified(self):
        session = self._open()
        self._line(session, self.teacher).state = 'justified'
        session.action_close()
        self.assertEqual(self._line(session, self.teacher).state, 'justified')
        self.assertEqual(self._line(session, self.child_teacher).state, 'absent')
        self.assertEqual(
            (session.present_count, session.justified_count, session.absent_count, session.pending_count),
            (0, 1, 1, 0))

    def test_closed_session_locks_its_lines(self):
        session = self._open()
        session.action_close()
        line = self._line(session, self.teacher)
        with self.assertRaises(UserError):
            line.state = 'present'
        with self.assertRaises(UserError):
            line.unlink()
        with self.assertRaises(UserError):
            self.env['ems.meeting.presence.line'].create({
                'presence_id': session.id, 'employee_id': self.asp.id,
            })
        with self.assertRaises(UserError):
            session.action_load_convened()
        session.action_reopen()
        line.state = 'present'
        self.assertEqual(line.state, 'present')

    def test_only_a_draft_session_can_be_deleted(self):
        session = self._open()
        with self.assertRaises(UserError):
            session.unlink()
        draft = self._session(scope='manual')
        draft.unlink()
        self.assertFalse(draft.exists())

    # -- manual marking ------------------------------------------------------------------

    def test_marking_present_by_hand_stamps_time_and_method(self):
        session = self._open()
        line = self._line(session, self.teacher)
        line.state = 'present'
        self.assertEqual(line.method, 'manual')
        self.assertTrue(line.checkin_time)
        line.state = 'pending'
        self.assertFalse(line.method)
        self.assertFalse(line.checkin_time)

    def test_marking_present_again_does_not_overwrite_a_scan(self):
        session = self._open()
        session._ems_register_scan('TESTPRES001')
        line = self._line(session, self.teacher)
        scanned_at = line.checkin_time
        line.state = 'present'
        self.assertEqual((line.method, line.checkin_time), ('nfc', scanned_at))

    def test_a_present_line_cannot_be_deleted(self):
        session = self._open()
        session._ems_register_scan('TESTPRES001')
        with self.assertRaises(UserError):
            self._line(session, self.teacher).unlink()
        self._line(session, self.teacher).state = 'pending'
        self._line(session, self.teacher).unlink()

    # -- token and url -------------------------------------------------------------------

    def test_token_is_unique_random_and_not_copied(self):
        first, second = self._session(scope='manual'), self._session(scope='manual')
        self.assertGreaterEqual(len(first.access_token), 20)
        self.assertNotEqual(first.access_token, second.access_token)
        self.assertNotEqual(first.copy().access_token, first.access_token)

    def test_kiosk_url_carries_the_token(self):
        session = self._session(scope='manual')
        self.assertTrue(session.kiosk_url.endswith(f'/ems/presence/{session.access_token}'))
        action = session.action_open_kiosk()
        self.assertEqual((action['type'], action['url']), ('ir.actions.act_url', session.kiosk_url))

    # -- report --------------------------------------------------------------------------

    def test_report_lists_each_state_under_its_own_heading(self):
        session = self._open()
        session._ems_register_scan('TESTPRES001')
        session._ems_register_scan('TESTPRES003')
        line = self._line(session, self.child_teacher)
        line.write({'state': 'justified', 'notes': 'Medical visit'})
        html = self.env['ir.actions.report']._render_qweb_html(
            'ems.report_meeting_presence', session.ids)[0].decode()
        for text in ('Test staff meeting', 'Presence Teacher', 'Presence Child Teacher', 'Medical visit',
                     'Presence ASP', '(not convened)', 'Justified absences'):
            self.assertIn(text, html)
        self.assertNotIn('Pending (', html)

    # -- access --------------------------------------------------------------------------

    def test_the_roles_that_convene_can_manage_sessions_and_a_teacher_cannot(self):
        """A teacher only reaches the sessions of the minutes they write, to correct them by hand
        (see TestQualityMinuteAttendanceCorrection): none of the others, and they create none."""
        sessions = self.env['ems.meeting.presence']
        for role in ('head_of_studies', 'director', 'secretary', 'academic_admin'):
            user = create_role_user(self, role, f'test_presence_{role}')
            session = self.env['ems.meeting.presence'].with_user(user).create({
                'name': f'Meeting by {role}', 'scope': 'manual',
            })
            session.action_open()
            self.assertEqual(session.state, 'open', role)
            sessions |= session
        teacher = create_role_user(self, 'teacher', 'test_presence_teacher')
        self.assertFalse(self.env['ems.meeting.presence'].with_user(teacher).search([('id', 'in', sessions.ids)]))
        with self.assertRaises(AccessError):
            self.env['ems.meeting.presence'].with_user(teacher).create({'name': 'Nope', 'scope': 'manual'})

    def test_a_secretary_without_hr_rights_can_convene_and_load_people(self):
        # ems.group_secretary does not imply hr.group_hr_user: the convened list must be
        # resolved through hr.employee.public, not through hr.employee.
        secretary = create_role_user(self, 'secretary', 'test_presence_secretary_load')
        session = self.env['ems.meeting.presence'].with_user(secretary).create({
            'name': 'Staff meeting', 'scope': 'department', 'department_id': self.department.id,
        })
        self.assertEqual(session.line_ids.employee_id,
                         self._public(self.teacher) | self._public(self.child_teacher))


    # -- absences (issue #776) ------------------------------------------------------------

    def _on_leave_session(self, hour=10.0, duration=2.0):
        """A department session on a working Monday of the course, `hour` local time."""
        day = course_monday(self.env)
        start = self.env['ems.datetime_utils'].time_float_to_utc_datetime(day, hour).replace(tzinfo=None)
        return day, self._session(scope='department', department_id=self.department.id, date=start, duration=duration)

    def test_someone_on_leave_is_justified_without_saying_why(self):
        """An approved absence and one still requested count alike, as on the guard duty board;
        the note says there is an absence, never its type."""
        day = course_monday(self.env)
        create_absence(self.env, self.teacher, day)
        create_absence(self.env, self.child_teacher, day, approve=False)
        _day, session = self._on_leave_session()
        for employee in (self.teacher, self.child_teacher):
            line = self._line(session, employee)
            self.assertEqual((line.state, line.notes, line.on_leave), ('justified', session._ems_leave_note(), True))
        self.assertNotIn('Presence Teacher', [item['name'] for item in session._ems_kiosk_progress()['convened']])

    def test_an_absence_that_does_not_overlap_the_meeting_does_not_count(self):
        day = course_monday(self.env)
        create_absence(self.env, self.teacher, day, hour_from=8.0, hour_to=9.0)
        _day, session = self._on_leave_session(hour=10.0)
        self.assertEqual(self._line(session, self.teacher).state, 'pending')

    def test_absences_are_looked_at_again_when_opening_and_closing(self):
        """Filed after the session was prepared, it counts when the attendance opens; refused
        before it closes, the person is back to pending and closing makes them absent."""
        day, session = self._on_leave_session()
        self.assertEqual(self._line(session, self.teacher).state, 'pending')
        leave = create_absence(self.env, self.teacher, day, approve=False)
        session.action_open()
        self.assertEqual(self._line(session, self.teacher).state, 'justified')
        leave.action_refuse()
        session.action_close()
        line = self._line(session, self.teacher)
        self.assertEqual((line.state, line.notes, line.on_leave), ('absent', False, False))

    def test_moving_the_meeting_looks_at_that_day_s_absences(self):
        day, session = self._on_leave_session()
        create_absence(self.env, self.teacher, day, hour_from=15.0, hour_to=17.0)
        session.date = self.env['ems.datetime_utils'].time_float_to_utc_datetime(day, 15.0).replace(tzinfo=None)
        self.assertEqual(self._line(session, self.teacher).state, 'justified')

    def test_whoever_comes_anyway_is_present_and_stays_so(self):
        day = course_monday(self.env)
        leave = create_absence(self.env, self.teacher, day, approve=False)
        _day, session = self._on_leave_session()
        session.action_open()
        with self._at(session.date):
            session._ems_register_scan('TESTPRES001')
        leave.action_refuse()
        session.action_close()
        line = self._line(session, self.teacher)
        self.assertEqual((line.state, line.method, line.on_leave), ('present', 'nfc', False))

    def test_a_manager_s_decision_is_never_undone(self):
        day = course_monday(self.env)
        create_absence(self.env, self.teacher, day)
        _day, session = self._on_leave_session()
        self._line(session, self.teacher).state = 'absent'
        session.action_open()
        session.action_close()
        self.assertEqual(self._line(session, self.teacher).state, 'absent')


class TestMeetingPresenceHub(MeetingPresenceFixtures, TransactionCase):
    """Issue #526: the meetings page lists, for a tag, the meetings its owner can open today - as
    convener, manager, Director or chief above the convener. See
    docs/en/developers/meetings/meeting_presence.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_fixtures()
        cls.convener_user = create_role_user(cls, 'tutor', 'test_hub_convener', name='Hub Convener')
        cls.convener = create_role_employee(cls, cls.convener_user, barcode='TESTHUB001')
        create_head_of_studies_branch(cls, 'MPH', cls.convener)
        for index, user in enumerate((cls.department_chief, cls.head_of_studies, cls.other_department_chief,
                                      cls.other_head_of_studies), 2):
            user.employee_id.barcode = f'TESTHUB00{index}'

    def _meeting(self, **vals):
        vals = {'name': 'Hub meeting', 'scope': 'manual', 'convener_id': self.convener.id, **vals}
        session = self._session(**vals)
        session.action_open()
        return session

    def test_the_convener_is_whoever_creates_the_meeting_by_default(self):
        session = self.env['ems.meeting.presence'].with_user(self.convener_user).sudo(False)
        self.assertEqual(session._default_convener().id, self.convener.id)
        secretary = create_role_user(self, 'secretary', 'test_hub_secretary')
        employee = create_role_employee(self, secretary, employee_type='asp')
        created = self.env['ems.meeting.presence'].with_user(secretary).create({'name': 'By the secretariat', 'scope': 'manual'})
        self.assertEqual(created.convener_id.id, employee.id)

    def test_who_runs_a_meeting_follows_the_chain_above_its_convener(self):
        session = self._meeting(manager_ids=[(6, 0, [self.asp.id])])
        runs = {
            'convener': self.convener, 'manager': self.asp,
            'department chief': self.department_chief.employee_id, 'head of studies': self.head_of_studies.employee_id,
        }
        for who, employee in runs.items():
            self.assertTrue(session._ems_run_by(employee), who)
        does_not = {
            'another department chief': self.other_department_chief.employee_id,
            'another head of studies': self.other_head_of_studies.employee_id,
            'a teacher': self.teacher,
        }
        for who, employee in does_not.items():
            self.assertFalse(session._ems_run_by(employee), who)

    def test_the_director_runs_every_meeting_even_one_with_no_convener(self):
        director = create_role_user(self, 'director', 'test_hub_director')
        self.env.company.director_id = create_role_employee(self, director)
        self.assertTrue(self._meeting()._ems_run_by(director.employee_id))
        self.assertTrue(self._meeting(convener_id=False)._ems_run_by(director.employee_id))

    def test_the_page_lists_the_open_meetings_still_ahead_today(self):
        """Frozen at 11:00 in Madrid (10:00 UTC): 'today' is the local day, which ends at 23:00 UTC."""
        self.env.company.partner_id.tz = 'Europe/Madrid'
        later = self._meeting(name='Later today', date='2026-03-10 15:00:00')
        going_on = self._meeting(name='Going on', date='2026-03-10 09:30:00')
        late_night = self._meeting(name='Late at night', date='2026-03-10 22:30:00')
        self._meeting(name='Already ended', date='2026-03-10 07:00:00', duration=1.0)
        self._meeting(name='Just after local midnight', date='2026-03-10 23:30:00')
        self._meeting(name='Closed', date='2026-03-10 09:00:00').action_close()
        self._session(name='Still a draft', scope='manual', convener_id=self.convener.id, date='2026-03-10 12:00:00')
        self._meeting(name='Someone else', date='2026-03-10 12:00:00', convener_id=self.teacher.id)
        with self._at('2026-03-10 10:00:00'):
            listed = self.env['ems.meeting.presence']._ems_meetings_run_by(self.convener)
            self.assertEqual(listed.mapped('name'), [going_on.name, later.name, late_night.name])
            result = self.env['ems.meeting.presence']._ems_hub_scan(' TESTHUB001 ')
        self.assertEqual((result['status'], result['employee_name']), ('ok', self.convener.name))
        self.assertEqual([item['status'] for item in result['meetings']], ['open', 'not_open', 'not_open'])
        self.assertEqual(result['meetings'][0]['url'], f'/ems/presence/{going_on.access_token}?back=1')

    def test_a_tag_with_nothing_to_open_or_nobody_behind_it(self):
        self._meeting()
        result = self.env['ems.meeting.presence']._ems_hub_scan('TESTHUB005')
        self.assertEqual((result['status'], result['meetings']), ('none', []))
        self.assertEqual(self.env['ems.meeting.presence']._ems_hub_scan('NOSUCHTAG'), {'status': 'unknown'})
        self.assertEqual(self.env['ems.meeting.presence']._ems_hub_scan(''), {'status': 'unknown'})

    # -- when the kiosk opens, chosen on the meetings page (issue #1058) ------------------

    def _later_meeting(self, **vals):
        """Open, starting at 17:00 in Madrid (15:00 UTC), with the convener and a teacher convened.
        The chatter note is written in the centre language: English here."""
        self.env.company.partner_id.tz = 'Europe/Madrid'
        self.env.company.ems_lang = 'en_US'
        return self._meeting(date='2026-10-01 15:00:00', line_ids=[
            (0, 0, {'employee_id': self.convener.id}), (0, 0, {'employee_id': self.teacher.id}),
        ], **vals)

    def test_the_page_gives_what_it_needs_to_ask_when_to_open(self):
        session = self._later_meeting()
        with self._at('2026-10-01 12:30:00'):
            meeting = self.env['ems.meeting.presence']._ems_hub_scan('TESTHUB001')['meetings'][0]
            self.assertEqual((meeting['status'], meeting['start'], meeting['start_minute'], meeting['minutes_to_start']),
                             ('not_open', '17:00', 17 * 60, 150))
            self.assertEqual((meeting['lead_minutes'], meeting['max_lead_minutes']), (15, 60), "15 by default")
            session.kiosk_lead_minutes = 20
            meeting = self.env['ems.meeting.presence']._ems_hub_scan('TESTHUB001')['meetings'][0]
        self.assertEqual(meeting['lead_minutes'], 20, "what was chosen before, so it can be changed")

    def test_opening_right_away_also_marks_the_convener_present(self):
        session = self._later_meeting()
        with self._at('2026-10-01 12:30:00'):
            result = self.env['ems.meeting.presence']._ems_hub_start('TESTHUB001', session.id, mode='now')
            self.assertEqual(result, {'status': 'ok', 'url': f'/ems/presence/{session.access_token}?back=1'})
            self.assertEqual(session._ems_kiosk_status(), 'open')
        self.assertEqual(session.kiosk_opened_at, datetime(2026, 10, 1, 12, 30, 0))
        line = self._line(session, self.convener)
        self.assertEqual((line.state, line.method, line.checkin_time), ('present', 'nfc', datetime(2026, 10, 1, 12, 30, 0)))
        self.assertEqual(self._line(session, self.teacher).state, 'pending')
        self.assertTrue(any('Hub Convener set the kiosk to open at 14:30.' in message.body for message in session.message_ids))

    def test_minutes_before_the_start_mark_the_convener_present_at_once(self):
        session = self._later_meeting()
        with self._at('2026-10-01 12:30:00'):
            self.assertEqual(self.env['ems.meeting.presence']._ems_hub_start('TESTHUB001', session.id, mode='lead', minutes=20)['status'], 'ok')
            self.assertEqual(session._ems_kiosk_status(), 'not_open', "it opens at 16:40, not now")
        self.assertEqual((session.kiosk_lead_minutes, session.kiosk_opened_at), (20, False))
        self.assertEqual(self._line(session, self.convener).state, 'present')
        with self._at('2026-10-01 12:45:00'):
            # Passing the tag again before it opens: the choice can be changed.
            self.env['ems.meeting.presence']._ems_hub_start('TESTHUB001', session.id, mode='lead', minutes=5)
        self.assertEqual(session.kiosk_lead_minutes, 5)
        self.assertEqual(self._line(session, self.convener).checkin_time, datetime(2026, 10, 1, 12, 30, 0), "already in")

    def test_a_number_of_minutes_out_of_range_changes_nothing(self):
        session = self._later_meeting()
        start = self.env['ems.meeting.presence']._ems_hub_start
        with self._at('2026-10-01 12:30:00'):
            for minutes in (0, 61, '15', 15.5, True, None):
                self.assertEqual(start('TESTHUB001', session.id, mode='lead', minutes=minutes), {'status': 'invalid_minutes'}, minutes)
        self.assertEqual(session.kiosk_lead_minutes, 0)
        self.assertEqual(self._line(session, self.convener).state, 'pending')

    def test_once_open_nothing_changes_and_the_convener_goes_in(self):
        session = self._later_meeting()
        with self._at('2026-10-01 15:10:00'):
            for mode, minutes in (('lead', 30), ('now', None), (None, None)):
                self.assertEqual(self.env['ems.meeting.presence']._ems_hub_start('TESTHUB001', session.id, mode=mode, minutes=minutes)['status'], 'ok')
        self.assertEqual((session.kiosk_lead_minutes, session.kiosk_opened_at), (0, False))
        self.assertEqual(self._line(session, self.convener).state, 'present')

    def test_whoever_runs_it_without_being_convened_is_not_added(self):
        session = self._later_meeting()
        with self._at('2026-10-01 12:30:00'):
            self.env['ems.meeting.presence']._ems_hub_start('TESTHUB002', session.id, mode='now')
        self.assertTrue(session.kiosk_opened_at)
        self.assertFalse(self._line(session, self.department_chief.employee_id))

    def test_only_whoever_runs_the_meeting_can_open_it(self):
        session = self._later_meeting()
        other = self._meeting(name='Someone else', date='2026-10-01 15:00:00', convener_id=self.teacher.id)
        start = self.env['ems.meeting.presence']._ems_hub_start
        with self._at('2026-10-01 12:30:00'):
            self.assertEqual(start('TESTHUB004', session.id, mode='now'), {'status': 'forbidden'}, "another branch")
            self.assertEqual(start('TESTPRES001', session.id, mode='now'), {'status': 'forbidden'}, "a teacher convened")
            self.assertEqual(start('TESTHUB001', other.id, mode='now'), {'status': 'forbidden'}, "someone else's meeting")
            self.assertEqual(start('NOSUCHTAG', session.id, mode='now'), {'status': 'unknown'})
        self.assertFalse(any((session | other).mapped('kiosk_opened_at')))
        self.assertEqual(self._line(session, self.teacher).state, 'pending')


@tagged('post_install', '-at_install')
class TestMeetingPresenceController(MeetingPresenceFixtures, HttpCase):
    """The public kiosk routes, called the way the page does: anonymous, token in the URL."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_fixtures()
        cls.presence = cls._session(scope='department', department_id=cls.department.id)
        cls.presence.action_open()

    def _scan(self, barcode, token=None):
        return self.make_jsonrpc_request(
            f'/ems/presence/{token or self.presence.access_token}/scan', {'barcode': barcode})

    def test_kiosk_page_is_public_and_shows_the_session(self):
        self.authenticate(None, None)
        response = self.url_open(f'/ems/presence/{self.presence.access_token}')
        self.assertEqual(response.status_code, 200)
        self.assertIn('owl-component', response.text)
        self.assertIn('ems.meeting_presence_kiosk', response.text)
        self.assertIn('Test staff meeting', response.text)
        self.assertIn('windowLabel', response.text)

    def _kiosk_props(self):
        """The props the page hands to the kiosk component, as the browser will read them."""
        response = self.url_open(f'/ems/presence/{self.presence.access_token}')
        return json.loads(html.unescape(re.search(r'props="([^"]*)"', response.text).group(1)))

    def test_kiosk_page_tells_whether_to_show_the_code_box(self):
        self.authenticate(None, None)
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('ems.environment_type', 'dev')
        self.assertTrue(self._kiosk_props()['showCodeBox'])
        params.set_param('ems.environment_type', 'production')
        self.assertFalse(self._kiosk_props()['showCodeBox'])

    def test_unknown_token_is_a_404(self):
        self.assertEqual(self.url_open('/ems/presence/not-a-token').status_code, 404)

    def test_scan_route_marks_present_and_reports_counters(self):
        self.authenticate(None, None)
        result = self._scan('TESTPRES001')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['employee_name'], 'Presence Teacher')
        self.assertEqual(self._line(self.presence, self.teacher).state, 'present')
        self.assertEqual(self._scan('TESTPRES001')['status'], 'already')
        self.assertEqual(self._scan('NOSUCHTAG')['status'], 'unknown')

    def test_scan_route_with_a_wrong_token_does_nothing(self):
        self.authenticate(None, None)
        self.assertEqual(self._scan('TESTPRES001', token='not-a-token'), {'status': 'invalid'})
        self.assertFalse(self.presence.line_ids.filtered(lambda line: line.state == 'present'))

    def test_status_route_reports_the_session_and_who_is_in(self):
        self.authenticate(None, None)
        route = f'/ems/presence/{self.presence.access_token}/status'
        result = self.make_jsonrpc_request(route)
        self.assertEqual((result['status'], result['present_count'], result['pending_count']), ('open', 0, 2))
        self.assertEqual([item['name'] for item in result['convened']], ['Presence Child', 'Presence Teacher'])
        self.assertEqual(result['attendees'], [])
        self._scan('TESTPRES001')
        result = self.make_jsonrpc_request(route)
        self.assertEqual([item['name'] for item in result['convened']], ['Presence Child'])
        self.assertEqual([item['name'] for item in result['attendees']], ['Presence Teacher'])
        self.presence.action_close()
        self.assertEqual(self.make_jsonrpc_request(route)['status'], 'closed')
        self.assertEqual(self.make_jsonrpc_request('/ems/presence/not-a-token/status'), {'status': 'invalid'})

    def test_scan_route_after_closing_is_refused(self):
        self.authenticate(None, None)
        self.presence.action_close()
        self.assertEqual(self._scan('TESTPRES001')['status'], 'closed')
        self.assertFalse(self.presence.line_ids.filtered(lambda line: line.state == 'present'))

    # -- the meetings page (issue #526) ---------------------------------------------------

    def test_meetings_page_is_public_at_a_fixed_address(self):
        self.authenticate(None, None)
        response = self.url_open('/ems/meetings')
        self.assertEqual(response.status_code, 200)
        self.assertIn('ems.meeting_presence_hub', response.text)

    def test_meetings_page_speaks_the_centre_language(self):
        """Nobody is logged in on the meetings page, so it speaks the centre language (ems_lang,
        issue #746), not the one of the company's own contact, which can be any other."""
        self.authenticate(None, None)
        self.env.company.ems_lang = 'ca_ES'
        self.env.company.partner_id.lang = 'en_US'
        response = self.url_open('/ems/meetings')
        props = json.loads(html.unescape(re.search(r'props="([^"]*)"', response.text).group(1)))
        self.assertEqual(props['labels']['prompt'], "Passeu la targeta per veure les reunions que podeu obrir")

    def test_meetings_scan_route_lists_what_the_tag_can_open(self):
        self.presence.manager_ids = [(6, 0, [self.asp.id])]
        self.authenticate(None, None)
        result = self.make_jsonrpc_request('/ems/meetings/scan', {'barcode': 'TESTPRES003'})
        self.assertEqual(result['status'], 'ok')
        self.assertEqual([item['url'] for item in result['meetings']],
                         [f'/ems/presence/{self.presence.access_token}?back=1'])
        self.assertEqual(self.make_jsonrpc_request('/ems/meetings/scan', {'barcode': 'TESTPRES001'})['status'], 'none')

    def test_meetings_start_route_checks_the_tag_again(self):
        self.presence.manager_ids = [(6, 0, [self.asp.id])]
        self.authenticate(None, None)
        route = '/ems/meetings/start'
        self.assertEqual(self.make_jsonrpc_request(route, {'barcode': 'TESTPRES003', 'presence_id': self.presence.id})['status'], 'ok')
        self.assertEqual(self.make_jsonrpc_request(route, {'barcode': 'TESTPRES001', 'presence_id': self.presence.id}),
                         {'status': 'forbidden'})
        self.assertEqual(self.make_jsonrpc_request(route, {'barcode': 'TESTPRES003', 'presence_id': str(self.presence.id)}),
                         {'status': 'forbidden'})
        self.assertEqual(self._line(self.presence, self.teacher).state, 'pending')

    def test_kiosk_page_and_status_say_when_it_opens(self):
        self.presence.write({'date': fields.Datetime.now() + timedelta(hours=1), 'kiosk_lead_minutes': 15})
        self.authenticate(None, None)
        opens_at = self.presence._ems_opens_label()
        self.assertTrue(opens_at)
        self.assertEqual((self._kiosk_props()['status'], self._kiosk_props()['opensAt']), ('not_open', opens_at))
        result = self.make_jsonrpc_request(f'/ems/presence/{self.presence.access_token}/status')
        self.assertEqual((result['status'], result['opens_at']), ('not_open', opens_at))

    def test_the_kiosk_leads_back_only_when_opened_from_the_meetings_page(self):
        self.authenticate(None, None)
        self.assertEqual(self._kiosk_props()['backUrl'], '')
        response = self.url_open(f'/ems/presence/{self.presence.access_token}?back=1')
        props = json.loads(html.unescape(re.search(r'props="([^"]*)"', response.text).group(1)))
        self.assertEqual(props['backUrl'], '/ems/meetings')
