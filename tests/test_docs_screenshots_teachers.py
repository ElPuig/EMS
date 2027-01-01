# -*- coding: utf-8 -*-
"""Regenerates the screenshots used by the Teachers user manuals.

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py for why. Run it by
hand when a documented screen changes its look:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsTeachers' --stop-after-init -c /etc/odoo/odoo.conf"

Batched one manual/test method at a time (see docs/en/developers/shared/testing.md, "DocsScreenshotMixin").
"""
import json
import os
from datetime import datetime, timedelta
from unittest.mock import patch

from markupsafe import Markup

from odoo import fields
from odoo.tests.common import HttpCase, tagged
from odoo.tools.safe_eval import safe_eval

from .common import (
    DocsScreenshotMixin, allow_every_absence_change, create_absence, create_level_study_group, create_role_employee, create_role_user,
    make_working_day, mock_outgoing_email, next_student_id, shift_ems_clock, write_grade_analysis)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsTeachers(DocsScreenshotMixin, HttpCase):
    allow_end_on_form = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.teacher_user = create_role_user(cls, 'teacher', 'doc_shot_teacher', lang='ca_ES',
                                            name='Professor Exemple', email='professor@example.com')
        cls.teacher_employee = create_role_employee(cls, cls.teacher_user, name='0000 Professor Exemple')

    def test_capture_acces_ems_google(self):
        # No fixture needed: the login screen is shown before anyone signs in, so this is the
        # one capture in the whole project that must NOT authenticate first (login=None).
        self._capture(
            '/web/login', '.o_login_auth', 'acces-google-boto.png',
            wait_for='.o_auth_oauth_providers a',
        )

    def test_capture_absence_atri_confirmation(self):
        """The teacher's own ATRI absence once their Head has validated it: the notice asking
        them to confirm it is requested in ATRI (issue #619)."""
        mock_outgoing_email(self)
        day = datetime(2027, 4, 12).date()
        leave = self.env['hr.leave'].create({
            'employee_id': self.teacher_employee.id,
            'holiday_status_id': self.env.ref('ems.leave_type_atri').id,
            'request_date_from': day, 'request_date_to': day,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        leave.action_approve()
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències', 'res_model': 'hr.leave', 'view_mode': 'list,form',
            'domain': [('id', '=', leave.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (action.id, leave.id),
            '.o_content', 'teachers-absences-atri-confirm.png',
            login='doc_shot_teacher', wait_for=".o_form_view .alert-warning a[href*='atriportal']",
            max_height=330,
        )

    def test_capture_detected_absence(self):
        """The teacher's own detected absence, from a missing check-in, as the reminder's link
        opens it once a justification was requested: the notice with what to do, Request the
        absence or Request check-in correction from the Actions dropdown (issues #696, #707,
        #735); then the correction request it opens, and the menu that lists them. A past day: the correction is only offered once the absence is over."""
        mock_outgoing_email(self)
        Pending = self.env['ems.absence_pending']
        day = datetime(2026, 4, 13).date()
        # As the detection creates it, with the reminder the teacher received.
        absence = Pending.with_context(mail_create_nolog=True).create({
            'employee_id': self.teacher_employee.id, 'origin': 'check_in',
            'date_from': Pending._utc_bounds(day, 0.0, 8.0)[1], 'date_to': Pending._utc_bounds(day, 0.0, 14.5)[1],
        })
        # Issue #707: the teacher only sees it once their Head of Studies asked for a justification.
        absence.write({'state': 'justification_requested', 'justification_date': day})
        absence._ems_notify(self.teacher_user.partner_id,
                            absence.with_context(lang=self.teacher_user.lang)._ems_reminder_message())
        toggle = ".o_form_view .o_ems_actions_toggle"
        correction = ".o_ems_actions_menu button[name='action_request_check_in_correction']"
        self._capture(
            '/odoo/ems.absence_pending/%d' % absence.id,
            '.o_content', 'teachers-detected-absence.png',
            # The notice telling the teacher what to do; the dropdown would cover it.
            login='doc_shot_teacher', wait_for=".o_form_view .alert-info p:nth-of-type(2)", max_height=360,
        )
        # Issue #735: Absences to regularize, from the Absences menu.
        absences_menu = ".o_menu_sections button[data-menu-xmlid='hr_holidays.menu_hr_holidays_root']"
        mine = ".o-dropdown--menu .dropdown-item[data-menu-xmlid='ems.menu_absence_pending_mine']"
        self._capture(
            '/odoo/action-hr_holidays.hr_leave_action_my', '#ems-clip', 'teachers-absences-to-regularize-menu.png',
            login='doc_shot_teacher', wait_for=absences_menu,
            run=["document.querySelector(%s).click()" % json.dumps(absences_menu),
                 self._union_clip_js([absences_menu, '.o-dropdown--menu'])],
            wait_after=[mine, '#ems-clip'], beyond_viewport=False, padding=12,
        )
        self._capture(
            '/odoo/ems.absence_pending/%d' % absence.id,
            '.modal-content', 'teachers-detected-absence-correction.png',
            login='doc_shot_teacher', wait_for=toggle, click=[toggle, correction],
            wait_after=[correction, ".modal .o_field_widget[name='requested_check_in'] input"],
        )

    def test_capture_attendance_corrections(self):
        # A finished past day (both check-in and check-out set), so the correction form shows
        # both fields at once - the more informative shot vs. the still-clocked-in case, which
        # only shows Check-in (see the manual's own note about that narrower state).
        attendance = self.env['hr.attendance'].create({
            'employee_id': self.teacher_employee.id,
            'check_in': datetime(2027, 3, 10, 8, 5), 'check_out': datetime(2027, 3, 10, 16, 0),
        })
        # Own request, native ir.rule (rule_attendance_correction_teacher_own) scopes both the
        # Overview and Correction Requests captures below to just this fixture's data.
        self.env['ems.attendance_correction'].with_user(self.teacher_user).with_context(
            default_attendance_id=attendance.id).create({
            'requested_check_in': 8.0,
            'reason': 'Vaig fitxar tard per un problema amb el lector.',
        })

        # A domain-scoped action of our own (same trick used throughout this project's other
        # per-role screenshot files) instead of the native hr_attendance_action directly: its
        # own context groups two levels deep (by month, then by employee name), and getting a
        # reliable automated click on the still-folded inner group header proved genuinely
        # unreliable (Chrome-dispatched clicks landed on the row and an attached test listener
        # confirmed they fired, but Owl's own toggle handler produced no visible change and no
        # RPC - not chased further). With only one employee/one record to show, the grouping
        # adds nothing anyway - a flat list is both simpler to capture and a fairer picture of
        # what matters here.
        overview_action = self.env['ir.actions.act_window'].create({
            'name': 'Assistència del personal',
            'res_model': 'hr.attendance',
            'view_mode': 'list,form',
            'domain': [('id', '=', attendance.id)],
        })
        self._capture(
            '/odoo/action-%d' % overview_action.id,
            '.o_list_table', 'assistencia-01-llistat.png',
            login='doc_shot_teacher', wait_for='.o_list_renderer .o_data_row',
        )
        # The button's name= is the numeric id of ems.action_attendance_correction_new (the
        # "%(xmlid)d" syntax in hr_attendance_form.xml is resolved to a literal at view-load
        # time) - more reliable here than a class selector, since the header's own
        # overtime-status statusbar widget renders its own buttons alongside it.
        request_correction_selector = '.o_form_statusbar button[name="%d"]' % self.env.ref(
            'ems.action_attendance_correction_new').id
        self._capture(
            '/odoo/action-%d/%d' % (overview_action.id, attendance.id),
            '.modal-content', 'assistencia-02-sol-licitar-correccio.png',
            login='doc_shot_teacher',
            wait_for=request_correction_selector,
            click=request_correction_selector,
            wait_after=".modal-content div[name='requested_check_in']",
        )
        self._capture(
            '/odoo/action-ems.action_attendance_correction_tree',
            '.o_list_table', 'assistencia-03-sol-licituds.png',
            login='doc_shot_teacher', wait_for='.o_list_renderer .o_data_row',
        )

    def test_capture_attendance_reports(self):
        level, study, group = create_level_study_group(self, 'DOCREP', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCREP01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        tutor = self.env['hr.employee'].create({'name': '0000 Tutora Exemple', 'employee_type': 'teacher'})
        group.tutor_id = tutor
        subject = self.env['ems.subject'].create({
            'code': 'DOCREPSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        self.env['ems.teaching'].create({
            'teacher_id': self.teacher_employee.id, 'subject_id': subject.id, 'group_id': group.id,
        })
        space = self.env['ems.space'].create({
            'code': 'DOCREP-A', 'name': 'Aula Exemple',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, self.teacher_employee.ids)], 'study_ids': [(6, 0, [study.id])],
            'subject_id': subject.id, 'group_ids': [(6, 0, [group.id])],
            'start_date': datetime(2020, 1, 1).date(), 'end_date': datetime(2030, 12, 31).date(),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': '1',
            'start_time': 9.0, 'end_time': 10.0, 'space_id': space.id,
        })
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': datetime(2027, 3, 9).date(),
            'mode': 'manual', 'session_teacher_id': self.teacher_employee.id,
        })
        status_attended = self.env.ref('ems.attendance_status_attended')
        status_miss = self.env.ref('ems.attendance_status_miss')
        student_a = self._student(group, 'Laia Exemple')
        student_b = self._student(group, 'Jordi Mostra')
        report_lines = self.env['ems.attendance_session_line'].create([
            {'student_id': student_a.id, 'status_id': status_attended.id, 'attendance_session_id': session.id},
            {'student_id': student_b.id, 'status_id': status_miss.id, 'attendance_session_id': session.id},
        ])

        pivot_view = self.env.ref('ems.view_attendance_report_analysis_pivot')
        pivot_action = self.env['ir.actions.act_window'].create({
            'name': "Informes d'assistència",
            'res_model': 'ems.attendance_session_line',
            'view_mode': 'pivot',
            'views': [(pivot_view.id, 'pivot')],
            'domain': [('id', 'in', report_lines.ids)],
            # The real menu opens with this removable filter on for a teacher (see
            # action_attendance_reports_open); the manual's step 1 refers to its facet.
            'context': {'search_default_my_subjects': 1},
        })
        # "Expand all" unfolds one row level per click (subject first, then student) - see the
        # manual's own step-by-step. tbody tr:nth-of-type(N) counts plain table rows (no
        # group-header/data-row class split like a list view has, so nth-of-type is safe here,
        # unlike the list-view gotcha elsewhere in this file): 1 (Total) -> 2 (+ subject) after
        # the first click -> 4 (+ both students) after the second.
        self._capture(
            '/odoo/action-%d' % pivot_action.id,
            # The whole action, not just '.o_pivot', so the "My subjects" facet in the search
            # bar shows up too.
            '.o_action_manager', 'informes-01-taula-dinamica.png',
            login='doc_shot_teacher', wait_for='.o_searchview_facet',
            click=['.o_pivot_expand_button', '.o_pivot_expand_button'],
            wait_after=[
                '.o_pivot table tbody tr:nth-of-type(2)',
                '.o_pivot table tbody tr:nth-of-type(4)',
            ],
        )

        report_wizard_action = self.env['ir.actions.act_window'].create({
            'name': "Informe d'assistència",
            'res_model': 'ems.attendance_report_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_report_type': 'group', 'default_group_id': group.id},
        })
        self._capture(
            '/odoo/action-%d' % report_wizard_action.id,
            '.modal-content', 'informes-02-imprimir.png',
            login='doc_shot_teacher',
            # tutor_ids is a plain compute (not an onchange), so it's already correct as soon as
            # group_id is set from the context default - a more reliable "the wizard finished
            # loading" signal here than waiting on the onchange-filled from_date/to_date.
            wait_for=".modal-content div[name='tutor_ids'] .o_tag",
        )

    def test_capture_attendance_session(self):
        from datetime import date
        today = shift_ems_clock(self).date()
        level, study, group = create_level_study_group(self, 'DOCSESS', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCSESS01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        subject = self.env['ems.subject'].create({
            'code': 'DOCSESSSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        space = self.env['ems.space'].create({
            'code': 'DOCSESS-A', 'name': 'Aula Exemple',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        student_a = self._student(group, 'Marina Exemple')
        student_b = self._student(group, 'Pau Mostra')
        student_c = self._student(group, 'Nerea Prova')
        student_d = self._student(group, 'Iker Model')
        student_e = self._student(group, 'Laia Exemple')
        student_f = self._student(group, 'Jana Prova')

        # The clock is set to 10:00 (shift_ems_clock), inside this whole-day slot: the schedule
        # is the current one whatever time this capture actually runs at.
        weekday = str(today.weekday())
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, self.teacher_employee.ids)], 'study_ids': [(6, 0, [study.id])],
            'subject_id': subject.id, 'group_ids': [(6, 0, [group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': weekday,
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
            'student_ids': [(6, 0, (student_a + student_b + student_c + student_d + student_e + student_f).ids)],
        })
        session = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': today,
            'mode': 'manual', 'session_teacher_id': self.teacher_employee.id,
        })
        status_attended = self.env.ref('ems.attendance_status_attended')
        status_miss = self.env.ref('ems.attendance_status_miss')
        lines = session.attendance_session_line_ids
        lines.filtered(lambda line: line.student_id == student_a).status_id = status_attended.id
        line_b = lines.filtered(lambda line: line.student_id == student_b)
        line_b.status_id = status_miss.id
        line_b.notes = 'Truca la família per confirmar.'
        # A justification makes the shield icon appear (isJustified in attendance_session_view.xml
        # checks attendance_justification_id/attendance_prevision_id directly) - set on the line
        # itself rather than through the justification's own _onchange_attendance_session_line_ids
        # (an @api.onchange, never fired by a plain ORM create()).
        line_c = lines.filtered(lambda line: line.student_id == student_c)
        justification = self.env['ems.attendance_justification'].create({
            'teacher_id': self.teacher_employee.id, 'student_ids': [(6, 0, student_c.ids)],
            'start_date': datetime.combine(today, datetime.min.time()),
            'end_date': datetime.combine(today, datetime.max.time()),
            'notes': 'Visita mèdica',
        })
        line_c.write({'status_id': self.env.ref('ems.attendance_status_justified').id,
                      'attendance_justification_id': justification.id})
        # Issue #811: justified, but she came to class after all (check mark, status buttons open).
        justification_f = self.env['ems.attendance_justification'].create({
            'teacher_id': self.teacher_employee.id, 'student_ids': [(6, 0, student_f.ids)],
            'start_date': datetime.combine(today, datetime.min.time()),
            'end_date': datetime.combine(today, datetime.max.time()),
            'notes': 'Cita mèdica',
        })
        lines.filtered(lambda line: line.student_id == student_f).write({
            'status_id': status_attended.id, 'attendance_justification_id': justification_f.id,
            'came_despite_justification': True})
        # Removed from the roll-call (issue #537): greyed out, last in the list, restore button.
        lines.filtered(lambda line: line.student_id == student_d).active = False
        # Issue #644: taken off by EMS itself, with the reason under the name (a module she won't
        # attend while her convalidation is resolved).
        lines.filtered(lambda line: line.student_id == student_e).write(
            {'active': False, 'not_expected_reason': 'convalidation'})

        self._capture(
            '/odoo/action-ems.action_attendance_passlist',
            '.ems-av-root', 'passlist-01-assistencia-actual.png',
            login='doc_shot_teacher', wait_for='.ems-av-removed-reason',
            # .ems-av-root stretches to fill the remaining viewport height (an empty-state
            # placeholder needs the room), so _trim's background-diff crop can't tell the real
            # content apart from that empty tail (same class of issue as the flex-stretch gotcha
            # documented in the plan file) - max_height caps the capture well above the real
            # content (header + a handful of rows) instead.
            max_height=480,
        )

        # Guard mode: a colleague's slot for today, not started yet (still "planned") - the
        # teacher covering it sees a "Start session" card, same as their own not-yet-started
        # slots in normal mode. Own session created above is correctly excluded from Guard
        # (Guard only ever shows OTHER teachers' sessions/slots).
        colleague = self.env['hr.employee'].create({'name': '0000 Companya Exemple', 'employee_type': 'teacher'})
        colleague_template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, colleague.ids)], 'study_ids': [(6, 0, [study.id])],
            'subject_id': subject.id, 'group_ids': [(6, 0, [group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        self.env['ems.attendance_schedule'].create({
            'attendance_template_id': colleague_template.id, 'weekday': weekday,
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
            'student_ids': [(6, 0, (student_a + student_b + student_c).ids)],
        })
        # The mode selector is a plain <select> reacting to its own 'change' event, not a click -
        # _capture()'s run= param exists for exactly this (see its docstring).
        self._capture(
            '/odoo/action-ems.action_attendance_passlist',
            '.ems-av-root', 'passlist-02-mode-guarida.png',
            login='doc_shot_teacher', wait_for='.ems-av-line',
            run="""
                (function () {
                    var select = document.querySelector('.ems-av-mode-wrap select');
                    select.value = 'guard';
                    select.dispatchEvent(new Event('change'));
                })();
            """,
            wait_after='.ems-av-planned-card',
            max_height=350,
        )

    def _guard_board_calendar(self, name, rows):
        employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
        calendar = self.env['resource.calendar'].create({'name': f'{name} Calendar', 'employee_id': employee.id})
        employee.resource_calendar_id = calendar
        calendar.apply_schedule_changes([{'dayofweek': '0', 'day_period': 'morning', **row} for row in rows])
        return employee

    def test_capture_guard_duty_schedule(self):
        """Both views of the board with two areas whose time frameworks differ (issue #637): ESO
        has its break at 10:00, vocational training at 11:00, so lessons, breaks and guards only
        line up by clock. Classes, a plain, a WC and two break guards, an approved absence, a
        pending one (with its break guard post to cover) and a class already covered. Every name
        and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)

        Department = self.env['hr.department']
        area_eso = Department.create({'name': 'ESO / BTX (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        area_fp = Department.create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        br = self.env.ref('ems.non_teaching_br').id
        guard = self.env.ref('ems.non_teaching_g').id
        guard_break = self.env.ref('ems.non_teaching_gb').id
        guard_wc = self.env.ref('ems.non_teaching_gwc').id

        def level_with_framework(acronym, name, periods, breaks):
            level = self.env['ems.level'].create({'acronym': acronym, 'name': name})
            framework = self.env['resource.calendar'].create({
                'name': f'Marc {acronym}', 'is_framework': True, 'level_id': level.id, 'full_time_required_hours': 24})
            for hour_from, hour_to in periods:
                self.env['resource.calendar.attendance'].create({
                    'calendar_id': framework.id, 'name': 'Classe', 'dayofweek': '0',
                    'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning'})
            for hour_from, hour_to in breaks:
                self.env['resource.calendar.attendance'].create({
                    'calendar_id': framework.id, 'name': 'BR: Pati', 'dayofweek': '0',
                    'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning', 'non_teaching': br})
            return level

        eso_periods = [(8, 9), (9, 10), (10 + 25 / 60, 11 + 25 / 60), (11 + 25 / 60, 12 + 25 / 60)]
        fp_periods = [(8, 9), (9, 10), (10, 11), (11 + 25 / 60, 12 + 25 / 60)]
        eso_break, fp_break = (10, 10 + 25 / 60), (11, 11 + 25 / 60)
        level_eso = level_with_framework('T637E', 'ESO exemple', eso_periods, [eso_break])
        level_fp = level_with_framework('T637F', 'FP exemple', fp_periods, [fp_break])

        def study(code, acronym, level, area):
            return self.env['ems.study'].create({
                'code': code, 'acronym': acronym, 'name': f'{acronym} exemple', 'level_id': level.id, 'date': '2026-01-01',
                'managing_department_id': area.id})

        study_eso = study('T637ESO', 'ESOX', level_eso, area_eso)
        study_dam = study('T637DAM', 'DAMX', level_fp, area_fp)
        study_smx = study('T637SMX', 'SMXX', level_fp, area_fp)

        def group(study, level, acronym):
            return self.env['ems.group'].create({
                'course': 1, 'acronym': acronym, 'level_id': level.id, 'study_id': study.id})

        eso_a, eso_b = group(study_eso, level_eso, 'A'), group(study_eso, level_eso, 'B')
        dam, smx = group(study_dam, level_fp, 'A'), group(study_smx, level_fp, 'A')

        subjects = {}
        for acronym, study_record in (('MAT', study_eso), ('CAT', study_eso), ('ANG', study_eso), ('TEC', study_eso),
                                      ('BD', study_dam), ('PRG', study_dam), ('SO', study_smx), ('XAR', study_smx)):
            subjects[acronym] = self.env['ems.subject'].create({
                'code': f'T637{acronym}', 'acronym': acronym, 'name': acronym, 'study_ids': [(6, 0, [study_record.id])]})

        def lesson(period, acronym, group_record):
            return {'hour_from': period[0], 'hour_to': period[1], 'subject_id': subjects[acronym].id,
                    'group_ids': [group_record.id], 'name': acronym}

        def duty(period, non_teaching):
            return {'hour_from': period[0], 'hour_to': period[1], 'non_teaching': non_teaching, 'name': 'Guàrdia'}

        p = eso_periods
        q = fp_periods
        absent = self._guard_board_calendar('0000 Anna Exemple', [lesson(p[0], 'MAT', eso_a), lesson(p[2], 'MAT', eso_b)])
        employees = absent
        employees |= self._guard_board_calendar('0000 Biel Prova', [lesson(p[1], 'CAT', eso_a), lesson(p[0], 'CAT', eso_b), lesson(p[3], 'CAT', eso_a)])
        employees |= self._guard_board_calendar('0000 Carla Mostra', [lesson(p[2], 'ANG', eso_a), lesson(p[1], 'ANG', eso_b)])
        dani = self._guard_board_calendar('0000 Dani Fictici', [lesson(p[3], 'TEC', eso_b), duty(eso_break, guard_break)])
        employees |= dani
        elna = self._guard_board_calendar('0000 Elna Exemple', [lesson(q[0], 'BD', dam), lesson(q[2], 'BD', dam), lesson(q[1], 'SO', smx)])
        employees |= elna
        employees |= self._guard_board_calendar('0000 Ferran Prova', [lesson(q[1], 'PRG', dam), lesson(q[0], 'XAR', smx), lesson(q[3], 'PRG', dam)])
        employees |= self._guard_board_calendar('0000 Gina Mostra', [lesson(q[2], 'XAR', smx), lesson(q[3], 'SO', smx), duty(fp_break, guard_break)])
        employees |= self._guard_board_calendar('0000 Hugo Fictici', [duty(p[0], guard), duty(p[1], guard), duty(eso_break, guard_break)])
        employees |= self._guard_board_calendar('0000 Irene Exemple', [duty(p[2], guard), duty(p[3], guard)])
        jordi = self._guard_board_calendar('0000 Jordi Prova', [duty(q[2], guard), duty(fp_break, guard_break)])
        employees |= jordi
        employees |= self._guard_board_calendar('0000 Laia Mostra', [duty(q[3], guard_wc)])

        # A Monday morning before classes, and a school day: on the real clock this week's Monday
        # could be a public holiday, when the board lists nobody (issue #740), and the shot waited
        # for a guard badge forever (found 2026-11-06, issue #770).
        monday = shift_ems_clock(self, hour=7.5, weekdays=[0]).date()
        make_working_day(self, monday)
        self.env['hr.leave'].create({
            'employee_id': absent.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': monday, 'request_date_to': monday,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        }).action_approve()
        self.env['hr.leave'].create({
            'employee_id': elna.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': monday, 'request_date_to': monday,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        }).action_approve()
        self.env['hr.leave'].create({
            'employee_id': dani.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': monday, 'request_date_to': monday,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        self.env['ems.absence_cover'].create({
            'date': monday, 'hour_from': q[2][0], 'hour_to': q[2][1], 'absent_employee_id': elna.id,
            'group_id': dam.id, 'guard_employee_id': jordi.id})

        # The board is centre-wide by design (no domain to scope it by), so its aggregation is
        # narrowed to this fixture's teachers: the dev DB's real timetable, real names included,
        # must never reach a manual's screenshot.
        fixture_ids = employees.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids',
                               lambda course, domain=(): original(course, domain).filtered(
                                   lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)
        # Only the fixture's frameworks, so the real ones' breaks don't leak into the rows.
        framework_ids = self.env['resource.calendar'].search([('level_id', 'in', (level_eso | level_fp).ids)]).ids
        calendar_model = type(self.env['resource.calendar'])
        original_search = calendar_model.search

        def scoped_search(model, domain, *args, **kwargs):
            records = original_search(model, domain, *args, **kwargs)
            if ('is_framework', '=', True) in domain:
                records = records.filtered(lambda calendar: calendar.id in framework_ids)
            return records

        search_patcher = patch.object(calendar_model, 'search', scoped_search)
        search_patcher.start()
        self.addCleanup(search_patcher.stop)

        force_monday_morning = [
            "document.querySelector('.o_guard_board_tabs .nav-item:nth-of-type(1) .nav-link').click();",
            """(function () { var select = document.querySelector('.o_guard_board_shift_select');
                select.value = 'morning'; select.dispatchEvent(new Event('change')); })();""",
        ]
        wait = ['.o_guard_board_tabs .nav-item:nth-of-type(1) .nav-link.active', '.o_guard_board_guard_badge']
        self._capture(
            '/odoo/action-ems.action_guard_duty_board', '.o_guard_board', 'guard-duty-01-horari.png',
            login='doc_shot_teacher', padding=0, wait_for='.o_guard_board_toolbar',
            run=force_monday_morning + [
                "document.querySelector('.o_guard_board_view_tabs .nav-item:nth-of-type(2) .nav-link').click();"],
            wait_after=wait + ['.o_guard_board_table:not(.o_guard_board_duty_table)'])
        self._capture(
            '/odoo/action-ems.action_guard_duty_board', '.o_guard_board', 'guard-duty-02-absencies.png',
            login='doc_shot_teacher', padding=0, wait_for='.o_guard_board_toolbar',
            run=force_monday_morning, wait_after=wait + ['.o_guard_board_duty_table'])


    def _partial_cover_teacher(self, name, rows):
        employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
        calendar = self.env['resource.calendar'].create({'name': f'{name} Calendar', 'employee_id': employee.id})
        employee.resource_calendar_id = calendar
        calendar.apply_schedule_changes([{'dayofweek': '0', 'day_period': 'morning', **row} for row in rows])
        return employee

    def test_capture_guard_duty_partial_cover(self):
        """A class covered by a guard whose duty only overlaps part of it (issue #637): the guard's
        part with dotted borders and the part still missing. Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        area = self.env['hr.department'].create({'name': 'ESO / BTX (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        level = self.env['ems.level'].create({'acronym': 'T637P', 'name': 'ESO exemple'})
        study = self.env['ems.study'].create({'code': 'T637P', 'acronym': 'ESOX', 'name': 'ESO exemple', 'level_id': level.id,
                                              'date': '2026-01-01', 'managing_department_id': area.id})
        group = self.env['ems.group'].create({'course': 1, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id})
        subject = self.env['ems.subject'].create({'code': 'T637PMAT', 'acronym': 'MAT', 'name': 'MAT', 'study_ids': [(6, 0, study.ids)]})
        guard = self.env.ref('ems.non_teaching_g').id
        lesson = (10 + 25 / 60, 11 + 25 / 60)
        anna = self._partial_cover_teacher('0000 Anna Exemple', [{'hour_from': lesson[0], 'hour_to': lesson[1], 'subject_id': subject.id,
                                                    'group_ids': [group.id], 'name': 'MAT'}])
        irene = self._partial_cover_teacher('0000 Irene Exemple', [{'hour_from': lesson[0], 'hour_to': lesson[1], 'non_teaching': guard, 'name': 'G'}])
        hugo = self._partial_cover_teacher('0000 Hugo Fictici', [{'hour_from': 10, 'hour_to': 11, 'non_teaching': guard, 'name': 'G'}])
        laia = self._partial_cover_teacher('0000 Laia Mostra', [{'hour_from': 11, 'hour_to': 12, 'non_teaching': guard, 'name': 'G'}])
        today = self.env['ems.datetime_utils'].get_local_today()
        monday = today + timedelta(days=7 - today.weekday())
        make_working_day(self, monday)  # a public holiday lists nobody (issue #740)
        self.env['hr.leave'].create({
            'employee_id': anna.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': monday, 'request_date_to': monday,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        }).action_approve()
        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = (anna | irene | hugo | laia).ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env['ems.absence_cover'].board_assign(str(monday), lesson[0], lesson[1], anna.id, group.id, hugo.id, "Exercicis")

        url = f'/odoo/action-ems.action_guard_duty_board?date={monday}&shift=morning&view=table'
        self._capture(url, '.o_guard_board_table_wrap', 'guard-duty-08-cobertura-parcial.png', login='doc_shot_teacher',
                      wait_for='.o_guard_board_missing_tag')

    def test_capture_guard_duty_unchecked(self):
        """A class whose teacher has not checked in (issue #692), seen by the guard on duty at 10:30:
        the row with its "Sense fitxar" tag, and the dialog that says the teacher is in the
        classroom. Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        now = shift_ems_clock(self, hour=10.5, weekdays=range(5))
        today, weekday = now.date(), str(now.weekday())
        level = self.env['ems.level'].create({'acronym': 'T692S', 'name': 'ESO exemple'})
        study = self.env['ems.study'].create({'code': 'T692S', 'acronym': 'ESOX', 'name': 'ESO exemple', 'level_id': level.id,
                                              'date': '2026-01-01'})
        group = self.env['ems.group'].create({'course': 1, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id})
        subject = self.env['ems.subject'].create({'code': 'T692SMAT', 'acronym': 'MAT', 'name': 'MAT', 'study_ids': [(6, 0, study.ids)]})

        def timetable(employee, rows):
            calendar = self.env['resource.calendar'].create({
                'name': f'{employee.name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{'dayofweek': weekday, 'day_period': 'morning', **row} for row in rows])

        anna = self.env['hr.employee'].create({'name': '0000 Anna Exemple', 'employee_type': 'teacher'})
        timetable(anna, [{'hour_from': hour, 'hour_to': hour + 1, 'subject_id': subject.id, 'group_ids': [group.id], 'name': 'MAT'}
                         for hour in (8, 10)])
        guard = self.teacher_employee
        timetable(guard, [{'hour_from': 10, 'hour_to': 11, 'non_teaching': self.env.ref('ems.non_teaching_g').id, 'name': 'G'}])
        utils = self.env['ems.datetime_utils']
        self.env['hr.attendance'].create({
            'employee_id': guard.id, 'check_in': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(today, 7.9))})
        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = (anna | guard).ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)

        url = f'/odoo/action-ems.action_guard_duty_board?date={today}&shift=morning&view=table'
        self._capture(url, '.o_guard_board_table_wrap', 'guard-duty-10-sense-fitxar.png', login='doc_shot_teacher',
                      wait_for='.o_guard_board_unchecked_tag')
        self._capture(url, '.o_dialog .modal-content', 'guard-duty-11-es-a-l-aula.png', login='doc_shot_teacher',
                      wait_for='.o_guard_board_unchecked_tag',
                      # The only line the guard can act on: the 10-11 class (the 8-9 one is over).
                      click='.o_guard_board_absence_manageable',
                      wait_after='.o_guard_unchecked_present')

    def test_capture_guard_duty_management(self):
        """Organising absences from the absences table (issues #539, #571, #581, #605), as the
        absent teachers' Department Chief, on next Monday (a past day is read-only): a late entry
        proposal, the possible arrangements, two classes covered by two guards (two colours), the
        guard dialog, the draft notice and the dialog offering the arrangements. Every name and
        group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        level, study, group_a = create_level_study_group(self, 'DOCMGMT', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCMGMT01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        # The board only proposes timetable changes the centre allows (issue #679): this one does.
        allow_every_absence_change(self.env)
        group_b, group_c = (self.env['ems.group'].create({
            'course': 1, 'acronym': acronym, 'level_id': level.id, 'study_id': study.id}) for acronym in ('B', 'C'))
        subject = self.env['ems.subject'].create({
            'code': 'DOCMGMTSUB', 'acronym': 'BD', 'name': 'Bases de dades', 'study_ids': [(6, 0, [study.id])]})
        chief_user = create_role_user(self, 'department_chief', 'doc_shot_chief', lang='ca_ES', name='Cap Exemple')
        chief = create_role_employee(self, chief_user)
        # Under an area that manages the study, so the absences table heads its column with the area.
        area = self.env['hr.department'].create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        department = self.env['hr.department'].create({
            'name': 'Departament Exemple', 'manager_id': chief.id, 'parent_id': area.id})
        study.managing_department_id = department

        def teacher(name, periods, group=None, non_teaching=None):
            employee = self.env['hr.employee'].create({
                'name': name, 'employee_type': 'teacher', 'department_id': department.id})
            employee.parent_id = chief
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning',
                **({'non_teaching': non_teaching.id, 'name': 'Guàrdia'} if non_teaching else
                   {'subject_id': subject.id, 'group_ids': [group.id], 'name': 'DOCMGMT: BD'}),
            } for hour_from, hour_to in periods])
            return employee

        berta = teacher('0000 Berta Exemple', ((8, 9), (9, 10)), group_a)
        teacher('0000 Jordi Mostra', ((10, 11),), group_a)
        pau = teacher('0000 Pau Prova', ((9, 10),), group_b)
        teacher('0000 Anna Fictícia', ((8, 9), (10, 11)), group_b)
        laura = teacher('0000 Laura Exemple', ((9, 10),), group_c)
        teacher('0000 Iris Mostra', ((8, 9), (10, 11)), group_c)
        guard = self.env.ref('ems.non_teaching_g')
        marti = teacher('0000 Martí Mostra', ((8, 9), (9, 10), (10, 11)), non_teaching=guard)
        roger = teacher('0000 Roger Fictici', ((8, 9), (9, 10), (10, 11)), non_teaching=guard)
        teacher('0000 Clara Prova', ((8, 9), (9, 10), (10, 11)), non_teaching=guard)

        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)  # a public holiday lists nobody (issue #740)
        for employee, hours in ((berta, (8, 10)), (pau, (9, 10)), (laura, (9, 10))):
            self.env['hr.leave'].create({
                'employee_id': employee.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
                'request_date_from': day, 'request_date_to': day, 'ems_full_day': False,
                'request_hour_from': hours[0], 'request_hour_to': hours[1],
                'ems_submitted': True, 'ems_responsible_declaration': True,
            }).action_approve()
        Cover = self.env['ems.absence_cover']
        Cover.board_assign(str(day), 9, 10, pau.id, group_b.id, marti.id, "Exercicis de la pàgina 12")
        Cover.board_assign(str(day), 9, 10, laura.id, group_c.id, roger.id, "Repàs del tema 3")

        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = department.member_ids.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)

        # The board keeps its day, shift and view in the URL, so it opens straight on next Monday.
        url = f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=table'
        open_class = """[...document.querySelectorAll('.o_guard_board_duty_table td.o_guard_board_absence_cell')]
            .find((cell) => cell.querySelector('.o_guard_board_block_time').textContent.includes('%s'))
            .querySelector('.o_guard_board_absence_manageable:not(.o_guard_board_absence_struck)').click();"""
        self._capture(
            url, '.o_guard_board', 'guard-duty-03-organitzar.png', login='doc_shot_chief', padding=0,
            wait_for='.o_guard_board_notice_plan .o_guard_board_notice_step',
        )
        self._capture(
            url, '.modal-content', 'guard-duty-04-enviar-guardia.png', login='doc_shot_chief',
            wait_for='.o_guard_board_notice_plan .o_guard_board_notice_step',
            run=[open_class % '09:00-10:00',
                 # The dialog opens on the first arrangement the board detected (issue #605): this
                 # shot is about sending a guard.
                 "document.querySelector('.o_guard_cover_mode_guard').click();",
                 # A closed <select> only shows its chosen option: pick the guard who has covered
                 # the fewest classes, so the shot shows the count next to the name (issue #600).
                 """(function () {
                    var select = document.querySelector('.o_guard_cover_guard_select');
                    select.selectedIndex = [...select.options].findIndex((option) => option.textContent.includes('Clara'));
                    select.dispatchEvent(new Event('change'));
                 })();"""],
            wait_after=['.o_guard_cover_mode_guard', '.o_guard_cover_guard_select', '.o_guard_cover_assign:enabled'],
        )
        self._capture(
            url, '.o_form_view .o_form_sheet', 'guard-duty-05-comunicat.png', login='doc_shot_chief',
            wait_for='.o_guard_board_notice_plan .o_guard_board_notice_step',
            run=["document.querySelector('.o_guard_board_notice_plan .o_guard_board_notices_apply').click();"],
            wait_after=['.o_form_view .alert-info'], max_height=760,
        )

    def test_capture_guard_duty_support(self):
        """Sending a guard on duty as support to a teacher who is in class (issue #725), as their
        Department Chief, on next Monday: the dialog opened from the guard's badge, and the absences
        table once sent (the guard busy, struck out). Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        level, study, group_a = create_level_study_group(self, 'DOCSUP', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCSUP01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        group_b = self.env['ems.group'].create({'course': 1, 'acronym': 'B', 'level_id': level.id, 'study_id': study.id})
        subject = self.env['ems.subject'].create({
            'code': 'DOCSUPSUB', 'acronym': 'BD', 'name': 'Bases de dades', 'study_ids': [(6, 0, [study.id])]})
        chief_user = create_role_user(self, 'department_chief', 'doc_shot_chief725', lang='ca_ES', name='Cap Exemple')
        chief = create_role_employee(self, chief_user)
        area = self.env['hr.department'].create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        department = self.env['hr.department'].create({
            'name': 'Departament Exemple', 'manager_id': chief.id, 'parent_id': area.id})
        study.managing_department_id = department
        guard_type = self.env.ref('ems.non_teaching_g')

        def teacher(name, group=None):
            employee = self.env['hr.employee'].create({
                'name': name, 'employee_type': 'teacher', 'department_id': department.id})
            employee.parent_id = chief
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour, 'hour_to': hour + 1, 'day_period': 'morning',
                **({'subject_id': subject.id, 'group_ids': [group.id], 'name': 'DOCSUP: BD'} if group else
                   {'non_teaching': guard_type.id, 'name': 'Guàrdia'}),
            } for hour in (8, 9)])
            return employee

        jordi = teacher('0000 Jordi Mostra', group_a)
        teacher('0000 Anna Fictícia', group_b)
        marti = teacher('0000 Martí Mostra')
        teacher('0000 Clara Prova')
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)  # a public holiday lists nobody (issue #740)

        fixture_ids = department.member_ids.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)

        url = f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=table'
        badge = """[...document.querySelectorAll('.o_guard_board_guard_cell')]
            .find((cell) => cell.querySelector('.o_guard_board_block_time').textContent.includes('08:00'))
            .querySelector('.o_guard_board_guard_supportable')"""
        self._capture(
            url, '.modal-content', 'guard-duty-17-suport.png', login='doc_shot_chief725',
            wait_for='.o_guard_board_guard_supportable',
            run=[f"""[...{badge.replace(".querySelector('.o_guard_board_guard_supportable')", ".querySelectorAll('.o_guard_board_guard_supportable')")}]
                     .find((element) => element.textContent.includes('Martí')).click();""",
                 "document.querySelector('.o_guard_support_option input').click();",
                 """(function () {
                    var area = document.querySelector('.o_guard_support_message');
                    area.value = 'El grup està molt mogut: ajuda amb la pràctica.';
                    area.dispatchEvent(new Event('input'));
                 })();"""],
            wait_after=['.o_guard_support_option', '.o_guard_support_message', '.o_guard_support_send:enabled'],
        )
        self.env['ems.absence_cover'].with_user(chief_user).board_support(
            str(day), 8, 9, marti.id, jordi.id, group_a.id, 'El grup està molt mogut: ajuda amb la pràctica.')
        self._capture(url, '.o_guard_board_duty_table', 'guard-duty-18-suport-enviat.png', login='doc_shot_chief725',
                      wait_for='.o_guard_board_guard_busy')

    def test_capture_guard_duty_chained_arrangement(self):
        """Issue #645, as the Department Chief: the proposals box and a class's dialog for two
        groups whose teacher, away all day, teaches them together at 8:00 and 12:00. The best
        proposal: the two groups' teachers bring their two hours forward, a teacher on guard brings
        in the last lesson of the day, which they teach both groups, and both groups leave at 12:00.
        Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        level, study, group_a = create_level_study_group(self, 'DOCCHAIN', level={'name': 'Formació professional'}, study={
            'code': 'DOCCHAIN01', 'acronym': 'AIX', 'name': 'Administració (exemple)',
        }, group={'acronym': 'A', 'course': 1})
        # The timetable changes the proposals end with, whatever this database has switched on.
        allow_every_absence_change(self.env)
        group_b = self.env['ems.group'].create({'course': 1, 'acronym': 'B', 'level_id': level.id, 'study_id': study.id})
        subject = self.env['ems.subject'].create({
            'code': 'DOCCHAINSUB', 'acronym': 'MP', 'name': 'Mòdul exemple', 'study_ids': [(6, 0, [study.id])]})
        chief = create_role_employee(self, create_role_user(self, 'department_chief', 'doc_shot_chief', lang='ca_ES', name='Cap Exemple'))
        area = self.env['hr.department'].create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        department = self.env['hr.department'].create({'name': 'Departament Exemple', 'manager_id': chief.id, 'parent_id': area.id})
        study.managing_department_id = department
        space_a, space_b = (self.env['ems.space'].create({
            'name': f'Aula exemple {letter}', 'code': f'DOCCHAIN-{letter}',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id}) for letter in 'AB')
        duties = {'guard': self.env.ref('ems.non_teaching_g'), 'wc': self.env.ref('ems.non_teaching_gwc')}
        both = group_a | group_b

        def teacher(name, rows):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher', 'department_id': department.id})
            employee.parent_id = chief
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning',
                **({'non_teaching': duties[groups].id, 'name': 'Guàrdia'} if isinstance(groups, str) else
                   {'subject_id': subject.id, 'group_ids': groups.ids, 'name': 'MP',
                    'space_id': (space_a if group_a in groups else space_b).id}),
            } for hour_from, hour_to, groups in rows])
            return employee

        carla = teacher('0000 Carla Exemple', ((8, 9, both), (12, 13, both)))
        teacher('0000 Sergi Mostra', ((8, 9, 'guard'), (9, 10, group_a), (10, 11, group_a)))
        teacher('0000 Joana Prova', ((8, 9, 'guard'), (9, 10, group_b), (10, 11, group_b)))
        teacher('0000 Carles Fictici', ((8, 9, 'wc'), (11, 12, both)))
        teacher('0000 Ferran Mostra', ((8, 9, 'wc'), (10, 11, 'guard'), (12, 13, 'guard'), (13, 14, both)))
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)  # a public holiday lists nobody (issue #740)
        self.env['hr.leave'].create({
            'employee_id': carla.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
            'request_date_from': day, 'request_date_to': day, 'ems_full_day': True,
            'ems_submitted': True, 'ems_responsible_declaration': True,
        }).action_approve()
        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = department.member_ids.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)

        url = f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=table'
        self._capture(url, '.o_guard_board_arrangements', 'guard-duty-06-reorganitzacions.png', login='doc_shot_chief',
                      wait_for='.o_guard_board_arrangements .o_guard_board_plan_apply')
        open_class = """[...document.querySelectorAll('.o_guard_board_duty_table td.o_guard_board_absence_cell')]
            .find((cell) => cell.querySelector('.o_guard_board_block_time').textContent.includes('08:00-09:00'))
            .querySelector('.o_guard_board_absence_manageable:not(.o_guard_board_absence_struck)').click();"""
        self._capture(url, '.modal-content', 'guard-duty-07-aplicar-reorganitzacio.png', login='doc_shot_chief',
                      wait_for='.o_guard_board_arrangements .o_guard_board_plan_apply',
                      run=[open_class], wait_after=['.o_guard_cover_option'])
        # Issue #709: applying a proposal that changes somebody's entry or exit time asks first.
        apply_shifting_plan = """[...document.querySelectorAll('.o_guard_board_arrangements .o_guard_board_plan')]
            .find((plan) => plan.querySelector('.o_guard_board_plan_shift:not(.text-warning)'))
            .querySelector('.o_guard_board_plan_apply').click();"""
        self._capture(url, '.modal-content', 'guard-duty-12-canvi-jornada.png', login='doc_shot_chief',
                      wait_for='.o_guard_board_arrangements .o_guard_board_plan_apply',
                      run=[apply_shifting_plan], wait_after=['.modal .modal-footer .btn-primary'])
        # Issue #709: the best proposal's moves applied. Ferran took his 13:00 lesson to his 10:00
        # guard: struck out at 10:00, with the groups, and on guard at 13:00 instead.
        chief_user = chief.user_id
        plan = self.env['ems.course']._get_arrangement_plans(day, group_a)[0]
        steps = [step['payload'] for step in self.env['ems.course'].with_user(chief_user)._arrangement_plan_data(plan)['steps']
                 if step['kind'] == 'move']
        applied = self.env['ems.absence_cover'].with_user(chief_user).board_apply_plan(str(day), steps)
        self._capture(url, '.o_guard_board_duty_table', 'guard-duty-13-guardia-moguda.png', login='doc_shot_chief',
                      wait_for='.o_guard_board_duty_table .o_guard_board_guard_wc_tag')
        # ...and why the 10:00 class needs no guard, as a teacher sees it: the arrangement, worded as
        # the proposal step was.
        open_reason = """[...document.querySelectorAll('.o_guard_board_duty_table td.o_guard_board_absence_cell')]
            .find((cell) => cell.querySelector('.o_guard_board_block_time').textContent.includes('10:00-11:00'))
            .querySelector('.o_guard_board_absence_info').closest('[data-tooltip]').click();"""
        self._capture(url, '.o_popover', 'guard-duty-14-reorganitzacio-aplicada.png', login='doc_shot_teacher',
                      wait_for='.o_guard_board_duty_table .o_guard_board_guard_wc_tag',
                      run=[open_reason], wait_after=['.o_guard_board_reason_popover'])
        # Issue #991: the "Changes of the day" tab, as a teacher sees it...
        self._capture(url.replace('view=table', 'view=changes'), '.o_guard_memory', 'guard-duty-15-memoria-canvis.png', login='doc_shot_teacher',
                      wait_for='.o_guard_memory .o_guard_memory_card')
        # ...and the picture of the same move, as the teachers receive it in the email.
        diagram = self.env['ems.arrangement_diagram'].with_context(lang='ca_ES')
        covers = self.env['ems.absence_cover'].browse(applied['cover_ids'])
        with open(os.path.join(self.OUTPUT_DIR, 'guard-duty-16-correu-reorganitzacio.png'), 'wb') as picture:
            picture.write(diagram._render_png(diagram._build_days(covers)))

    def test_capture_guard_duty_changes_tab_guards_and_permissions(self):
        """Issue #1033, as a teacher: the "Changes of the day" tab with a group that has a guard
        teacher, one that comes in later and has a guard, one with a lesson moved that leaves
        earlier and one that only comes in later and leaves earlier. Every name and group is
        invented, and only these groups are read (the database may hold real arrangements that day)."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        level, study, _group = create_level_study_group(self, 'DOC1033', level={'name': 'Formació professional'}, study={
            'code': 'DOC1033ST', 'acronym': 'AIX', 'name': 'Administració (exemple)',
        }, group={'acronym': 'A', 'course': 1})
        subject = self.env['ems.subject'].create({
            'code': 'DOC1033SUB', 'acronym': 'MP', 'name': 'Mòdul exemple', 'study_ids': [(6, 0, [study.id])]})
        groups = {letter: self.env['ems.group'].create({
            'course': 1, 'acronym': letter, 'level_id': level.id, 'study_id': study.id, 'shift': 'morning'}) for letter in 'BCDE'}
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)

        def lesson(group, name, hour):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'})
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour, 'hour_to': hour + 1, 'day_period': 'morning',
                'subject_id': subject.id, 'group_ids': [group.id], 'name': 'MP'}])
            return employee

        def cover(group, hour, absent, **values):
            return self.env['ems.absence_cover'].create({
                'date': day, 'hour_from': hour, 'hour_to': hour + 1, 'absent_employee_id': absent.id,
                'group_id': group.id, **values})

        def told(group, changes):
            self.env['ems.notice'].create({
                'subject': 'Canvi d\'horari', 'message': 'Canvi d\'horari', 'group_ids': [(6, 0, group.ids)],
                'absence_date': day, 'absence_group_id': group.id, 'absence_changes': changes, 'state': 'sent'})

        guard = self.env['hr.employee'].create({'name': '0000 Marta Guàrdia', 'employee_type': 'teacher'})
        # B: a guard teacher in the lesson of a teacher who is away.
        lesson(groups['B'], '0000 Pere Exemple', 8)
        cover(groups['B'], 9, lesson(groups['B'], '0000 Anna Mostra', 9), cover_type='guard', guard_employee_id=guard.id)
        # C: comes in at 9:00 (the 8:00 lesson has nobody), and a guard teacher at 9:00.
        lesson(groups['C'], '0000 Jordi Prova', 8)
        cover(groups['C'], 9, lesson(groups['C'], '0000 Núria Fictícia', 9), cover_type='guard', guard_employee_id=guard.id)
        lesson(groups['C'], '0000 Pau Exemple', 10)
        told(groups['C'], [['late_entry', 9.0]])
        # D: a lesson moved into the gap, so the group leaves at 10:00.
        lesson(groups['D'], '0000 Laia Mostra', 8)
        gap = lesson(groups['D'], '0000 Marc Prova', 9)
        mover = lesson(groups['D'], '0000 Clara Fictícia', 10)
        cover(groups['D'], 9, gap, cover_type='arrangement', arrangement_type='move', guard_employee_id=mover.id,
              vacated_hour_from=10, vacated_hour_to=11)
        told(groups['D'], [['early_leave', 10.0]])
        # E: only the families were told: they come in at 9:00 and leave at 10:00.
        for hour, name in ((8, 'Rosa Exemple'), (9, 'Biel Mostra'), (10, 'Eva Prova')):
            lesson(groups['E'], f'0000 {name}', hour)
        told(groups['E'], [['late_entry', 9.0], ['early_leave', 10.0]])
        # Only this fixture's groups, never the database's real arrangements of that day.
        diagram_model = type(self.env['ems.arrangement_diagram'])
        original = diagram_model._groups_in_scope
        patcher = patch.object(diagram_model, '_groups_in_scope', lambda diagram, groups_, area_ids=None: original(
            diagram, groups_, area_ids).filtered(lambda group: group in self.env['ems.group'].union(*groups.values())))
        patcher.start()
        self.addCleanup(patcher.stop)

        self._capture(f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=changes', '.o_guard_memory',
                      'guard-duty-19-memoria-guardies-permisos.png', login='doc_shot_teacher',
                      wait_for='.o_guard_memory .o_guard_memory_card', viewport_width=1700)

    def test_capture_guard_duty_gap_left(self):
        """Issue #710, as the Department Chief: Carla, who teaches the group at 9:00 and 11:00, is
        away; Pau, away until 11:00, can bring his 12:00 lesson to 11:00 and the group leaves at
        12:00, but nobody can take the 9:00 class. The proposal says so, and applying it opens the
        guard assignment of that class, with nothing else to choose. Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        _level, study, group = create_level_study_group(self, 'DOC710', level={'name': 'Formació professional'}, study={
            'code': 'DOC710ST', 'acronym': 'AIX', 'name': 'Administració (exemple)',
        }, group={'acronym': 'A', 'course': 1})
        allow_every_absence_change(self.env)
        subject = self.env['ems.subject'].create({
            'code': 'DOC710SUB', 'acronym': 'MP', 'name': 'Mòdul exemple', 'study_ids': [(6, 0, [study.id])]})
        chief = create_role_employee(self, create_role_user(
            self, 'department_chief', 'doc_shot_chief710', lang='ca_ES', name='Cap Exemple', email='cap710@example.com'))
        area = self.env['hr.department'].create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        department = self.env['hr.department'].create({'name': 'Departament Exemple', 'manager_id': chief.id, 'parent_id': area.id})
        study.managing_department_id = department

        def teacher(name, rows):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher', 'department_id': department.id})
            employee.parent_id = chief
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning',
                **({'non_teaching': self.env.ref('ems.non_teaching_g').id, 'name': 'Guàrdia'} if kind == 'guard' else
                   {'subject_id': subject.id, 'group_ids': group.ids, 'name': 'MP'}),
            } for hour_from, hour_to, kind in rows])
            return employee

        laura = teacher('0000 Laura Exemple', ((8, 9, 'class'),))
        carla = teacher('0000 Carla Exemple', ((9, 10, 'class'), (11, 12, 'class')))
        teacher('0000 Sergi Mostra', ((10, 11, 'class'),))
        pau = teacher('0000 Pau Prova', ((12, 13, 'class'),))
        teacher('0000 Joana Prova', ((9, 10, 'guard'), (10, 11, 'guard')))
        student = self.env['res.partner'].create({
            'name': 'Alumne Exemple', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group.id, 'email': 'alumne710@example.com'})
        family = self.env['res.partner'].create({'name': 'Família Exemple', 'contact_type': 'family', 'email': 'familia710@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_father').id, 'right_partner_id': student.id})
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)  # a public holiday lists nobody (issue #740)
        for employee, hour_from, hour_to in ((laura, 9, 13), (carla, 9, 13), (pau, 8, 11)):
            self.env['hr.leave'].create({
                'employee_id': employee.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
                'request_date_from': day, 'request_date_to': day, 'ems_full_day': False,
                'request_hour_from': hour_from, 'request_hour_to': hour_to,
                'ems_submitted': True, 'ems_responsible_declaration': True,
            }).action_approve()
        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = department.member_ids.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)

        url = f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=table'
        first_plan = ".o_guard_board_arrangements .o_guard_board_plan"
        self._capture(url, first_plan, 'guard-duty-15-classe-per-cobrir.png', login='doc_shot_chief710',
                      wait_for=f'{first_plan} .o_guard_board_plan_gaps')
        self._capture(url, '.modal-content', 'guard-duty-16-guardia-despres-d-aplicar.png', login='doc_shot_chief710',
                      wait_for=f'{first_plan} .o_guard_board_plan_gaps',
                      run=[f"document.querySelector('{first_plan} .o_guard_board_plan_apply').click();",
                           "document.querySelector('.modal .modal-footer .btn-primary').click();"],
                      wait_after=['.modal .modal-footer .btn-primary', '.modal .o_guard_cover_guard_select'])

    def test_capture_guard_duty_change_proposal(self):
        """Issue #659, as the Department Chief: the families of a group were told it starts at
        10:00; the "Change proposal" dialog of its struck-out lesson offers another start, the
        usual timetable or a swap, each sent as one correction. Then the absence moves, and the
        group goes in the red corrections box. Every name and group is invented."""
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        mock_outgoing_email(self)
        _level, study, group = create_level_study_group(self, 'DOC659', level={'name': 'Formació professional'}, study={
            'code': 'DOC659ST', 'acronym': 'AIX', 'name': 'Administració (exemple)',
        }, group={'acronym': 'A', 'course': 1})
        # The board only proposes timetable changes the centre allows (issue #679): this one does.
        allow_every_absence_change(self.env)
        subject = self.env['ems.subject'].create({
            'code': 'DOC659SUB', 'acronym': 'MP', 'name': 'Mòdul exemple', 'study_ids': [(6, 0, [study.id])]})
        chief = create_role_employee(self, create_role_user(
            self, 'department_chief', 'doc_shot_chief659', lang='ca_ES', name='Cap Exemple', email='cap659@example.com'))
        area = self.env['hr.department'].create({'name': 'FP (exemple)', 'is_top_level': True, 'top_level_area': 'academic'})
        department = self.env['hr.department'].create({'name': 'Departament Exemple', 'manager_id': chief.id, 'parent_id': area.id})
        study.managing_department_id = department

        def teacher(name, rows):
            employee = self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher', 'department_id': department.id})
            employee.parent_id = chief
            calendar = self.env['resource.calendar'].create({
                'name': f'{name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour_from, 'hour_to': hour_to, 'day_period': 'morning',
                **({'non_teaching': self.env.ref('ems.non_teaching_g').id, 'name': 'Guàrdia'} if kind == 'guard' else
                   {'subject_id': subject.id, 'group_ids': group.ids, 'name': 'MP'}),
            } for hour_from, hour_to, kind in rows])
            return employee

        carla = teacher('0000 Carla Exemple', ((8, 9, 'class'), (9, 10, 'class'), (10, 11, 'class')))
        teacher('0000 Sergi Mostra', ((11, 12, 'class'),))
        teacher('0000 Joana Prova', ((8, 9, 'guard'), (9, 10, 'guard'), (10, 11, 'guard')))
        student = self.env['res.partner'].create({
            'name': 'Alumne Exemple', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group.id, 'email': 'alumne659@example.com'})
        family = self.env['res.partner'].create({'name': 'Família Exemple', 'contact_type': 'family', 'email': 'familia659@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_father').id, 'right_partner_id': student.id})
        day = self.env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
        while day.weekday() != 0:
            day += timedelta(days=1)
        make_working_day(self, day)  # a public holiday lists nobody (issue #740)

        def absence(hour_from, hour_to):
            leave = self.env['hr.leave'].create({
                'employee_id': carla.id, 'holiday_status_id': self.env.ref('ems.leave_type_justified').id,
                'request_date_from': day, 'request_date_to': day, 'ems_full_day': False,
                'request_hour_from': hour_from, 'request_hour_to': hour_to,
                'ems_submitted': True, 'ems_responsible_declaration': True,
            })
            leave.action_approve()
            return leave

        leave = absence(8, 10)
        chief_user = chief.user_id
        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule),
        # already for the notice below: it checks the absence against the board's own timetable.
        fixture_ids = department.member_ids.ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env['ems.notice'].with_user(chief_user).board_send_absence_change(str(day), group.id, 'late_entry', 10.0)
        url = f'/odoo/action-ems.action_guard_duty_board?date={day}&shift=morning&view=table'
        self._capture(url, '.modal-content', 'guard-duty-09-canviar-proposta.png', login='doc_shot_chief659',
                      wait_for='.o_guard_board_change_proposal',
                      run=["document.querySelector('.o_guard_board_change_proposal').click();"],
                      wait_after=['.o_guard_change_proposal_dialog'])
        # The absence moves to 10-11: what the families were told no longer matches.
        leave.action_refuse()
        absence(10, 11)
        self._capture(url, '.o_guard_board_corrections', 'guard-duty-10-correccions.png', login='doc_shot_chief659',
                      wait_for='.o_guard_board_corrections')

    def test_capture_photo_visibility(self):
        # "My Profile" (hr.res_users_action_my) has no stable action URL of its own - its res_id
        # is resolved dynamically per logged-in user, only when reached through the real user-menu
        # click (see static/tests/tours/user_profile_tour.js's own NOTE: navigating straight to
        # the action opens a blank "New" form instead). The capture opens the plain backend
        # ('/odoo') itself; the tour does the whole "open My Profile, go to Preferences" walk.
        # For an ordinary (non can_edit) user, EMS's own view inherit trims the Preferences tab
        # down to just "Disable profile picture" and "Language" (see user_profile_tour.js's
        # ordinary-user tour) - exactly this manual's own scope, so the whole tab's content is
        # safe and small enough to capture as-is, no finer-grained selector needed.
        self._capture(
            '/odoo', '.o_notebook_content', 'foto-01-preferencies.png',
            login='doc_shot_teacher', tour='ems_doc_shot_photo_visibility',
        )

    def test_capture_daily_summary(self):
        # 1. Where to choose when and how it arrives: the same Preferences tab as
        # test_capture_photo_visibility, with the moment (1) and the channel (2) marked.
        self._capture(
            '/odoo', '.o_notebook_content', 'resum-diari-01-preferencies.png',
            login='doc_shot_teacher', tour='ems_doc_shot_photo_visibility',
            marks=[(".o_field_widget[name='ems_digest_moment']", '1', 'right'),
                   (".o_field_widget[name='notification_type']", '2', 'right')],
        )
        # 2. The email itself, as it reaches the inbox: a few pending tasks of different kinds on
        # invented records (two overdue, one due today, one not due yet and so left out) and a
        # notice, sent the way the scheduled job sends it (models/shared/daily_summary.py), with
        # the card layout. Its HTML is shown in an iframe, under its subject line, so the backend's
        # own styles don't touch it.
        mock_outgoing_email(self)
        self.teacher_user.notification_type = 'email'
        def records(names):
            return self.env['res.partner'].create([{'name': name} for name in names])
        today = self.env['ems.datetime_utils'].get_local_today()
        tasks = (
            ('ems.mail_activity_convalidation_review', records(['Laia Serra Puig', 'Marc Vidal Roca']),
             "Sol·licitud de convalidació", -3),
            ('ems.mail_activity_absence_document_validate', records(['Jordi Exemple Mas']),
             "Validar el justificant", -1),
            ('ems.mail_activity_attendance_correction', records(['Anna Exemple Font']),
             "Correcció de fitxatge", 0),
            ('ems.mail_activity_attendance_correction', records(['Nora Ferrer Soler']),
             "Correcció de fitxatge", 2),
        )
        for activity_type, partners, summary, offset in tasks:
            for partner in partners:
                partner.activity_schedule(activity_type, user_id=self.teacher_user.id, summary=summary,
                                          date_deadline=today + timedelta(days=offset))
        # And a notice for their information (issue #644), about an invented student.
        student = self.env['res.partner'].create({'name': 'Pol Exemple Riera', 'contact_type': 'student',
                                                  'student_id': next_student_id()})
        self.env['ems.info_notice']._ems_queue(self.teacher_user, student, lambda _user: Markup("<p>{}</p>").format(
            "La tutora ha demanat la baixa de Pol Exemple Riera. Mentre es tramita, ja no apareix com a esperat "
            "als teus passis de llista (surt en gris, «no ha d'assistir»)."))
        message = self.teacher_user.with_context(mail_notify_force_send=False)._ems_send_daily_summary()
        mail = self.env['mail.mail'].search([('mail_message_id', '=', message.id)], limit=1)
        page = (
            '<div id="ems-digest" style="background:#fff;padding:16px;width:680px;">'
            '<div style="font-family:Arial,sans-serif;font-size:16px;font-weight:bold;'
            'padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid #dadce0;">%s</div>'
            '<iframe id="ems-digest-mail" style="border:0;width:100%%;"></iframe></div>'
        ) % message.subject
        load = (
            'document.body.innerHTML = %s;'
            'var frame = document.getElementById("ems-digest-mail");'
            'frame.onload = function () {'
            '  frame.style.height = frame.contentDocument.documentElement.scrollHeight + "px";'
            '  frame.classList.add("ems-ready"); };'
            'frame.srcdoc = %s;'
        ) % (json.dumps(page), json.dumps(mail.body_html))
        self._capture(
            '/odoo', '#ems-digest', 'resum-diari-02-correu.png',
            login='doc_shot_teacher', wait_for='.o_main_navbar',
            run=load, wait_after='#ems-digest-mail.ems-ready',
        )

    def test_capture_daily_summary_snooze(self):
        # 3. Postponing a task (issue #727): My Activities, which opens on the teacher's own tasks
        # due today or overdue, with the first row's snooze popover open. Invented records only. Dated from
        # the server's day: the list's own "today" filter is the headless browser's, in UTC.
        today = fields.Date.today()
        tasks = (
            ('mail.mail_activity_data_todo', 'Laia Serra Puig', "Revisar la matrícula", -2),
            ('mail.mail_activity_data_todo', 'Jordi Exemple Mas', "Validar el justificant", 0),
            ('mail.mail_activity_data_todo', 'Anna Exemple Font', "Revisar la correcció de fitxatge", 0),
        )
        for activity_type, name, summary, offset in tasks:
            self.env['res.partner'].create({'name': name}).with_context(mail_activity_quick_update=True).activity_schedule(
                activity_type, user_id=self.teacher_user.id, summary=summary,
                date_deadline=today + timedelta(days=offset))
        self._capture(
            '/odoo/action-mail.mail_activity_action_my', '.o_list_renderer', 'resum-diari-03-posposar.png',
            login='doc_shot_teacher', wait_for='.o_data_row .o_ems_activity_snooze',
            click='.o_data_row:first-child .o_ems_activity_snooze',
            wait_after='.o_popover .o_ems_snooze_choice',
            # Capturing beyond the viewport resizes the page, the list re-lays out and the open
            # popover no longer points at its bell. The list fits in the viewport anyway.
            beyond_viewport=False,
        )

    def test_capture_strike(self):
        from datetime import date
        today = shift_ems_clock(self).date()

        level, study, group = create_level_study_group(self, 'DOCSTRIKE', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCSTRIKE01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        subject = self.env['ems.subject'].create({
            'code': 'DOCSTRIKESUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        space = self.env['ems.space'].create({
            'code': 'DOCSTRIKE-A', 'name': 'Aula Exemple',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        student = self._student(group, 'Nil Exemple')

        # Same as test_capture_attendance_session: shifted clock, so the schedule is the current one
        # whenever the capture runs.
        weekday = str(today.weekday())
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, self.teacher_employee.ids)], 'study_ids': [(6, 0, [study.id])],
            'subject_id': subject.id, 'group_ids': [(6, 0, [group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': weekday,
            'start_time': 0.0, 'end_time': 23.0, 'space_id': space.id,
            'student_ids': [(6, 0, student.ids)],
        })
        self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': today,
            'mode': 'manual', 'session_teacher_id': self.teacher_employee.id,
        })

        # Only opens the dialog, never clicks Send - no ems.strike gets created, so no
        # notification email is ever triggered (see ems.strike.create()'s own _notify()/
        # _check_escalation() side effects) and mock_outgoing_email() isn't needed here.
        self._capture(
            '/odoo/action-ems.action_attendance_passlist',
            '.ems-av-strike-dialog[open]', 'strike-01-dialeg.png',
            login='doc_shot_teacher', wait_for='.ems-av-strike-btn',
            click='.ems-av-strike-btn', wait_after='.ems-av-strike-dialog[open]',
        )

    def test_capture_strike_standalone(self):
        # Issue #402: the "New strike" dialog of Coexistence > Strikes. Same as above, it only
        # opens the dialog and never sends, so no ems.strike (nor email) is created.
        self._capture(
            '/odoo/action-ems.action_strike_list',
            '.modal-content', 'strike-02-fora-de-classe.png',
            login='doc_shot_teacher', wait_for='.o_list_button_add_strike',
            click='.o_list_button_add_strike', wait_after='.modal .o_form_view',
        )

    def test_capture_student_academic_data(self):
        level, study, group = create_level_study_group(self, 'DOCACAD', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCACAD01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        student = self._student(group, 'Roc Exemple')

        # Distinctive, unlikely-to-collide start years (same trick as
        # create_student_academic_file()'s own 2098/2099) - two rows so the tab shows real
        # history, not just a single-row table.
        course_prev = self.env['ems.course'].create({'start': 2094, 'end': 2095})
        course_curr = self.env['ems.course'].create({'start': 2095, 'end': 2096})
        # study_name/group_name/tutor_name are plain, denormalized snapshot chars (not computed
        # from study_id/group_id/tutor_id - those stay unset here), same fixture pattern already
        # used by TestDocsScreenshotsHeadOfStudies' own academic-history capture.
        self.env['ems.student.year_record'].create([
            {
                'student_id': student.id, 'course_id': course_prev.id,
                'study_name': study.name, 'group_name': group.name,
                'tutor_name': '0000 Tutora Exemple', 'academic_result': 'repeating',
                'attendance_rate': 82.5,
            },
            {
                'student_id': student.id, 'course_id': course_curr.id,
                'study_name': study.name, 'group_name': group.name,
                'tutor_name': '0000 Tutora Exemple', 'academic_result': 'full',
                'title_obtained': True, 'attendance_rate': 97.0,
            },
        ])

        # A domain-scoped action of our own, restricted to this single fixture student - the
        # "Academic history" tab itself needs no such scoping (year_record_ids is a plain
        # One2many keyed to student_id, naturally showing only this record's own rows), but
        # opening the student's form at all still needs SOME action to navigate through.
        student_action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnes', 'res_model': 'res.partner',
            'view_mode': 'form', 'domain': [('id', '=', student.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (student_action.id, student.id),
            '.o_notebook', 'historial-01-academic.png',
            login='doc_shot_teacher', wait_for='.o_notebook',
            click=".o_notebook .nav-link[name='studies']",
            wait_after=".o_field_widget[name='history_line_ids'] .o_data_row + .o_data_row",
        )

    def test_capture_student_list_my_groups(self):
        # Own group: teacher_employee gets a real ems.teaching link to it, which is exactly what
        # res.partner._ems_my_students_domain() / is_my_student key off (see
        # hr.employee._get_own_groups() - teaching_ids.group_id | tutorship_ids).
        level, study, group = create_level_study_group(self, 'DOCMYST', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCMYST01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        subject = self.env['ems.subject'].create({
            'code': 'DOCMYSTSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        self.env['ems.teaching'].create({
            'teacher_id': self.teacher_employee.id, 'subject_id': subject.id, 'group_id': group.id,
        })
        student_own = self._student(group, 'Martina Exemple')
        student_own.record_number = 12345

        # A second, unrelated group/student - teacher_employee has no teaching link to it at all,
        # so this one must NOT show once the "My students" filter applies, demonstrating the
        # manual's own claim rather than just asserting it in prose.
        _level2, _study2, group_other = create_level_study_group(self, 'DOCMYST2', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCMYST02', 'acronym': 'SMX', 'name': 'Altres estudis',
        }, group={'acronym': 'A', 'course': 1})
        student_other = self._student(group_other, 'Iu Altregrup')

        # A domain-scoped action of our own (same "actions of our own" trick used throughout this
        # plan) restricted to just these 2 fixture students - guarantees no real student can ever
        # render here regardless of what teacher_employee's own real-world groups might otherwise
        # be, on top of (not instead of) the "My students" filter's own restriction. Mirrors
        # ems.action_student_kanban's own search view/context, but view_mode is 'list,form' only -
        # never 'kanban,...' (the kanban student view has a known, real, un-root-caused client-side
        # stall - see project_role_smoke_student_kanban_hang in memory - not worth risking here).
        action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnat', 'res_model': 'res.partner', 'view_mode': 'list,form',
            # The Students menu's own list (first name and last names, sorted by last name).
            'view_ids': [(0, 0, {'view_mode': 'list', 'view_id': self.env.ref('ems.view_student_list').id})],
            'search_view_id': self.env.ref('ems.view_student_search').id,
            'domain': [('id', 'in', (student_own | student_other).ids)],
            'context': {
                'default_contact_type': 'student', 'search_default_students_only': 1,
                'search_default_my_students': 1, 'active_test': False,
            },
        })
        # '.o_list_view' (the whole view root, NOT '.o_content') is needed here, not the usual
        # '.o_content'-only clip target used elsewhere in this project: web.Layout renders the
        # ControlPanel (breadcrumb + searchbar + the two filter chips this manual is actually
        # about) as a SIBLING before '.o_content', not inside it (confirmed by reading
        # web/static/src/search/layout.xml) - '.o_content' alone would silently crop the filter
        # chips out of the shot entirely. The view root flex-stretches to fill the remaining
        # viewport height same as every other flex-stretch case in this plan, hence max_height.
        self._capture(
            '/odoo/action-%d' % action.id,
            '.o_list_view', 'alumnat-01-els-meus-grups.png',
            login='doc_shot_teacher', wait_for='.o_list_renderer .o_data_row',
            max_height=220,
        )

    def test_capture_working_schedules(self):
        level, study, group = create_level_study_group(self, 'DOCSCHED', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCSCHED01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        subject = self.env['ems.subject'].create({
            'code': 'DOCSCHEDSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        space = self.env['ems.space'].create({
            'code': 'DOCSCHED-A', 'name': 'Aula Exemple',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })

        # teacher_employee (employee_type='teacher') already got its own personal calendar
        # auto-created on create() (hr.employee._ems_create_personal_calendar()) - reuse it
        # directly rather than creating and reassigning a second one, since this IS the record
        # "My Profile" actually reads from for the logged-in doc_shot_teacher.
        calendar = self.teacher_employee.resource_calendar_id
        calendar.apply_schedule_changes([
            {
                'dayofweek': '0', 'hour_from': 8, 'hour_to': 9, 'day_period': 'morning',
                'subject_id': subject.id, 'group_ids': [group.id], 'space_id': space.id,
                'name': 'DOCSCHED: BD',
            },
            # A break right after the teaching block - same non_teaching xmlid the widget uses to
            # tell a break apart visually (brown stripe, per schedule_grid_field.js's own NOTE),
            # set explicitly here rather than relying on the level's own bell-schedule framework
            # auto-fill mechanism (get_derived_break_attendance_data()) - both render identically
            # on the grid, and an explicit row is far simpler to fixture reliably.
            {
                'dayofweek': '0', 'hour_from': 9, 'hour_to': 9.25, 'day_period': 'morning',
                'non_teaching': self.env.ref('ems.non_teaching_br').id, 'name': 'Pati',
            },
        ])

        # Both blocks sit right at the top of the grid (08:00-09:25) so a modest max_height keeps
        # the shot tight without needing to fight the grid's own full-day (08:00-19:00) height -
        # same flex-stretch-style situation as every other big-widget capture in this plan.
        self._capture(
            '/odoo', ".o_field_widget[name='schedule_attendance_ids']", 'horari-01-setmanal.png',
            login='doc_shot_teacher', tour='ems_doc_shot_working_schedule', max_height=420,
        )

    def test_capture_student_notes(self):
        # Shot as the group's tutor, the one role that sees both notes tabs (issue #511).
        tutor_user = create_role_user(self, 'tutor', 'doc_shot_notes_tutor', lang='ca_ES', name='Tutora Exemple')
        __, __, group = create_level_study_group(self, 'DOCNOTES', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCNOTES01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1,
                  'tutor_id': create_role_employee(self, tutor_user, name='0000 Tutora Exemple').id})
        student = self._student(group, 'Roc Exemple')
        student.write({
            'comment': '<p>Treballa millor assegut a les primeres files.</p>',
            'private_notes': '<p>Reunió amb la família el 12/10: seguiment setmanal acordat.</p>',
        })
        student_action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnes', 'res_model': 'res.partner',
            'view_mode': 'form', 'domain': [('id', '=', student.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (student_action.id, student.id),
            '.o_notebook', 'notes-01-privades.png',
            login='doc_shot_notes_tutor', wait_for='.o_notebook',
            click=".o_notebook .nav-link[name='private_notes']",
            wait_after=".o_field_widget[name='private_notes'] .odoo-editor-editable p",
        )

    def _student(self, group, name):
        return self.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group.id,
        })

    def _grading_fixture(self):
        """Two groups of an invented study, one subject with four outcomes, six students: round 1
        final (RA1 and RA2 graded), round 2 open (RA3 graded for some, RA4 pending), and the
        other group's two rounds with no grade at all."""
        level, study, group = create_level_study_group(self, 'DOCGRD', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCGRD01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        other_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': level.id, 'study_id': study.id,
        })
        subject = self.env['ems.subject'].create({
            'code': 'DOCGRDSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [study.id])],
        })
        outcomes = self.env['ems.outcome'].create([{
            'code': '%s_0%dRA' % (subject.code, n), 'acronym': 'RA%d' % n,
            'name': 'Resultat d\'aprenentatge %d' % n, 'subject_id': subject.id,
        } for n in (1, 2, 3, 4)])
        self.env['ems.planning'].create({
            'study_id': study.id, 'subject_id': subject.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                     for outcome, weight in zip(outcomes, (35.0, 25.0, 25.0, 15.0))],
        })
        people = [('Laia', 'Casas Riera'), ('Marc', 'Exemple Vidal'), ('Aina', 'Ferrer Mas'),
                  ('Pol', 'Mostra Font'), ('Júlia', 'Puig Roca'), ('Nil', 'Serra Soler')]
        students = self.env['res.partner'].create([{
            'name': '%s %s' % (first, last), 'firstname': first, 'lastname': last,
            'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': group.id,
        } for first, last in people])
        self.env['ems.enrollment'].create([{
            'student_id': student.id, 'group_id': group.id, 'subject_id': subject.id,
        } for student in students])

        Session = self.env['ems.grade_subject']
        def session(grade_group, grade_round):
            new = Session.create({'group_id': grade_group.id, 'subject_id': subject.id,
                                  'round': grade_round, 'teacher_id': self.teacher_employee.id})
            new.fill_students()
            return new
        # Round 1: RA1 and RA2 graded - a pass there carries over to round 2 locked.
        first_round = session(group, '1')
        scores = {'RA1': (6, 4, 8, 7, 3, 5), 'RA2': (7, 5, 2, 8, 6, 7)}
        for line in first_round.grade_outcome_line_ids:
            row = scores.get(line.outcome_id.acronym)
            if row:
                line.write({'score': row[students.ids.index(line.student_id.id)], 'is_scored': True})
        first_round.evaluation_id.state = 'final'
        # Round 2 (open): carries round 1 over; RA3 graded for some, RA4 still pending, so the
        # internal grade is provisional.
        second_round = session(group, '2')
        for line in second_round.grade_outcome_line_ids.filtered(lambda l: l.outcome_id.acronym == 'RA3'):
            index = students.ids.index(line.student_id.id)
            if index < 4:
                line.write({'score': (7, 4, 6, 8)[index], 'is_scored': True})
        sessions = first_round | second_round | session(other_group, '1') | session(other_group, '2')

        return {'study': study, 'group': group, 'students': students, 'first_round': first_round,
                'second_round': second_round, 'sessions': sessions}

    def _session_form_url(self, sessions):
        """A throwaway window action over the sessions, to open a session's form directly (the
        evaluation screen reaches it through the list; a screenshot needs a plain URL)."""
        action = self.env['ir.actions.act_window'].create({
            'name': 'Avaluacions', 'res_model': 'ems.grade_subject', 'view_mode': 'list,form',
            'domain': str([('id', 'in', sessions.ids)]), 'context': str({'ems_in_evaluation': True}),
        })
        return '/odoo/action-%d/%%d' % action.id

    def test_capture_grading(self):
        fixture = self._grading_fixture()
        first_round, second_round, sessions = fixture['first_round'], fixture['second_round'], fixture['sessions']
        # The evaluation list: one line per group and round, grouped by round.
        url = '/odoo/action-ems.action_grade_evaluation_list'
        self._capture(
            url, '.o_web_client', 'teachers-01-llista-sessions.png', login='doc_shot_teacher',
            wait_for='.o_data_row td[name=group_id]', max_height=360,
            marks=[(".o_main_navbar [data-menu-xmlid='ems.menu_grades']", '1', 'right'),
                   ('.o_data_row td[name=group_id]', '2', 'text-right')],
        )
        form_url = self._session_form_url(sessions) % second_round.id
        grid = '.o_grade_matrix tbody tr'
        self._capture(form_url, '.o_grade_matrix', 'teachers-02-graella.png',
                      login='doc_shot_teacher', wait_for=grid)
        # Editing a cell: the floating input a double-click opens, with a grade being typed.
        edit = ("(function () { var cell = document.querySelectorAll("
                "'.o_grade_matrix tbody tr:nth-child(2) td.o_grade_matrix_cell')[2];"
                " cell.dispatchEvent(new MouseEvent('dblclick', {bubbles: true})); })();")
        type_grade = ("(function () { var input = document.querySelector('input.o_grade_matrix_input');"
                      " input.focus(); input.value = '6'; input.dispatchEvent(new Event('input', {bubbles: true})); })();")
        self._capture(form_url, '.o_grade_matrix', 'teachers-03-edicio-cel-la.png',
                      login='doc_shot_teacher', wait_for=grid,
                      run=[edit, type_grade], wait_after=['input.o_grade_matrix_input', 'input.o_grade_matrix_input'],
                      max_height=260)
        # A locked outcome: passed in round 1, padlocked in round 2.
        self._capture(form_url, '.o_grade_matrix', 'teachers-04-ra-bloquejat.png',
                      login='doc_shot_teacher', wait_for=grid, max_height=200)
        self._capture(form_url, '.o_grade_matrix', 'teachers-05-columnes-nota.png',
                      login='doc_shot_teacher', wait_for=grid)
        # Issue #1091: Marc's convalidation is requested.
        requested = second_round.grade_subject_line_ids.filtered(lambda line: line.student_id == fixture['students'][1])
        requested.with_context(ems_convalidation_sync=True).write({'convalidation_requested': True})
        self._capture(form_url, '.o_grade_matrix', 'teachers-14-convalidacio-sollicitada.png',
                      login='doc_shot_teacher', wait_for='.o_grade_cell_requested')
        requested.with_context(ems_convalidation_sync=True).write({'convalidation_requested': False})
        # The evaluation's state, on the evaluation screen's bar (issue #973).
        open_row = ("[...document.querySelectorAll('.o_data_row')].find((row) => row.textContent.includes('Oberta'))"
                    ".querySelector('td[name=group_id]').click();")
        self._capture(url, '.o_grade_evaluation_progress', 'teachers-07-estat.png', login='doc_shot_teacher',
                      wait_for='.o_data_row td[name=group_id]', run=open_row, wait_after='.o_grade_evaluation_progress')
        # Issue #917: the banner asking for the analysis and its fields, one of them written.
        second_round.analysis_results = "El grup ha assolit els RA treballats; costa més el RA3."
        self._capture(form_url, '.o_form_view', 'teachers-09-analisi.png',
                      login='doc_shot_teacher', wait_for="div[name='ems_analysis'] textarea")

    def test_capture_grade_spreadsheet(self):
        """Issue #961: the two entries of the Actions dropdown, and the confirmation of an upload."""
        import base64
        import io
        import openpyxl
        fixture = self._grading_fixture()
        second_round = fixture['second_round']
        # The evaluation screen, opened from its list as a teacher does.
        url = '/odoo/action-ems.action_grade_evaluation_list'
        # The group with students, in its open evaluation (the fixture's other group has none).
        open_row = ("[...document.querySelectorAll('.o_data_row')].find((row) => row.textContent.includes('Oberta')"
                    " && row.querySelector('td[name=group_id]').textContent.trim() === %s)"
                    ".querySelector('td[name=group_id]').click();" % json.dumps(second_round.group_id.display_name))
        toggle = '.o_grade_evaluation_bar .o_ems_actions_toggle'
        open_menu = "document.querySelector(%s).click();" % json.dumps(toggle)
        self._capture(
            url, '#ems-clip', 'teachers-12-full-de-calcul-accions.png', login='doc_shot_teacher',
            wait_for='.o_data_row td[name=group_id]',
            run=[open_row, open_menu, self._union_clip_js(['.o_grade_evaluation_bar', '.o_ems_actions_menu'])],
            wait_after=['.o_grade_matrix tbody tr', '.o_ems_actions_menu', '#ems-clip'], beyond_viewport=False)
        # A filled-in file: RA3 and RA4 graded (one with decimals, one out of range), a comment,
        # and a student of another list, so the summary shows every kind of line.
        session = second_round.with_user(self.teacher_user)
        session.action_download_grade_template()
        wizard = self.env['ems.grade_spreadsheet_wizard'].search(
            [('grade_subject_id', '=', second_round.id)], order='id desc', limit=1)
        workbook = openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.file)))
        sheet = workbook.worksheets[0]
        header = [cell.value for cell in sheet[1]]
        for row, values in enumerate(((None, 6.5), (5, 7), (None, 11), (None, 8), (6, 4), (7, 9)), start=2):
            for acronym, value in zip(('RA3', 'RA4'), values):
                if value is not None:
                    sheet.cell(row, header.index(acronym) + 1).value = value
        sheet.cell(2, header.index('Comentaris') + 1).value = 'Ha millorat molt aquest trimestre.'
        # Row 8 is the blank row before the analysis: a student of another list there.
        sheet.cell(8, 1).value, sheet.cell(8, 2).value = '99999999999', 'Alumne Repetidor'
        sheet.cell(8, header.index('RA4') + 1).value = 7
        buffer = io.BytesIO()
        workbook.save(buffer)
        upload = ("(function () { var bytes = Uint8Array.from(atob(%s), function (c) { return c.charCodeAt(0); });"
                  " var transfer = new DataTransfer(); transfer.items.add(new File([bytes], 'BD 2a.xlsx'));"
                  " var input = document.querySelector(\".modal .o_field_widget[name='file'] .o_input_file\");"
                  " input.files = transfer.files; input.dispatchEvent(new Event('change', {bubbles: true})); })();"
                  % json.dumps(base64.b64encode(buffer.getvalue()).decode()))
        self._capture(
            url, '.modal-content', 'teachers-13-full-de-calcul-confirmacio.png', login='doc_shot_teacher',
            wait_for='.o_data_row td[name=group_id]',
            run=[open_row, open_menu,
                 "document.querySelector(\".o_ems_actions_menu [name='action_upload_grades']\").click();",
                 upload,
                 "document.querySelector(\".modal footer button[name='action_check']\").click();"],
            wait_after=['.o_grade_matrix tbody tr', '.o_ems_actions_menu', ".modal .o_field_widget[name='file']",
                        ".modal .o_field_widget[name='file'] input.o_input",
                        ".modal .o_field_widget[name='summary']"])

    def test_capture_pdac_and_second_sitting(self):
        """Issue #934: a loss of the right to continuous assessment in the grid, and a second sitting
        with outcomes not sat."""
        fixture = self._grading_fixture()
        students, second_round, sessions = fixture['students'], fixture['second_round'], fixture['sessions']
        second_round.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == students[4] and line.outcome_id.acronym in ('RA3', 'RA4')
        ).write({'is_pdac': True})
        url = self._session_form_url(sessions)
        grid = '.o_grade_matrix tbody tr'
        self._capture(url % second_round.id, '.o_grade_matrix', 'teachers-10-pdac.png',
                      login='doc_shot_teacher', wait_for=grid)
        sessions.evaluation_id.write({'state': 'final'})
        second_sitting = self.env['ems.grade_subject'].create({
            'group_id': second_round.group_id.id, 'subject_id': second_round.subject_id.id, 'round': '4',
            'teacher_id': self.teacher_employee.id,
        })
        second_sitting.fill_students()
        lines = second_sitting.grade_outcome_line_ids
        lines.filtered(lambda line: not line.is_scored)[::3].write({'score': 6, 'is_scored': True})
        self._capture(url % second_sitting.id, '.o_grade_matrix', 'teachers-11-segona-convocatoria.png',
                      login='doc_shot_teacher', wait_for=grid)

    def test_capture_evaluation_lifecycle(self):
        """Issue #878: provisional grades, the session's states, the Head of Studies' wizards and
        the student's grades on the portal."""
        mock_outgoing_email(self)
        fixture = self._grading_fixture()
        students, second_round, sessions = fixture['students'], fixture['second_round'], fixture['sessions']
        today = self.env['ems.datetime_utils'].get_local_today()
        utils = self.env['ems.datetime_utils']
        # Issue #1031: the period has a time (the centre's, stored in UTC): from 08:00 to 12:00.
        claims = {'claim_date_from': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(today + timedelta(days=30), 8.0)),
                  'claim_date_to': utils.datetime_to_odoo(utils.time_float_to_utc_datetime(today + timedelta(days=34), 12.0))}
        sessions.evaluation_id.write(claims)
        # A provisional outcome column (RA3 ticked).
        second_round.provisional_outcome_ids = second_round.grade_outcome_line_ids.outcome_id.filtered(
            lambda outcome: outcome.acronym == 'RA3')
        comments = ('Ha de lliurar la pràctica 3.', 'Bona feina.', '', 'Cal repassar les consultes.', '', '')
        for line in second_round.grade_subject_line_ids:
            line.notes = comments[students.ids.index(line.student_id.id)] or False
        form_url = self._session_form_url(sessions) % second_round.id
        grid = '.o_grade_matrix tbody tr'
        self._capture(form_url, '.o_grade_matrix', 'teachers-08-provisional.png',
                      login='doc_shot_teacher', wait_for=grid,
                      marks=[('.o_grade_matrix_provisional_toggle:has(input:checked)', '1', 'right'),
                             ('.o_grade_matrix_toolbar .o_grade_matrix_hint:has(.fa-info-circle)', '2', 'text-right')])

        hos_user = create_role_user(self, 'head_of_studies', 'doc_shot_hos_grades', lang='ca_ES',
                                    name="Cap d'Estudis Exemple")
        create_role_employee(self, hos_user, name="0000 Cap d'Estudis Exemple")
        Action = self.env['ir.actions.act_window']
        # The three cases of a proposal: group A has an evaluation in progress, B has its 1st one
        # finalised and C has none yet.
        group, subject = fixture['group'], second_round.subject_id
        other_group = sessions.group_id - group
        sessions.filtered(lambda session: session.group_id == other_group and session.round == '1').evaluation_id.state = 'final'
        sessions.filtered(lambda session: session.group_id == other_group and session.round == '2').unlink()
        third_group = self.env['ems.group'].create({
            'course': 1, 'acronym': 'C', 'level_id': group.level_id.id, 'study_id': group.study_id.id})
        for enrolled_group in (other_group, third_group):
            self.env['ems.enrollment'].create({
                'student_id': self._student(enrolled_group, 'Exemple Alumne %s' % enrolled_group.acronym).id,
                'group_id': enrolled_group.id, 'subject_id': subject.id})
        create_action = Action.create({
            'name': "Crea sessions d'avaluació", 'res_model': 'ems.grade_evaluation_wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref('ems.view_grade_evaluation_wizard_form').id,
            'context': str({'default_study_ids': [fixture['study'].id]}),
        })
        # Issue #976: the date of each board to be created, typed as the user would.
        run, wait_after = [], []
        for row, hour in ((2, '09:00'), (3, '10:30')):
            cell = ".modal .o_data_row:nth-child(%d) td[name='start_datetime']" % row
            date_input = ".modal .o_data_row:nth-child(%d).o_selected_row [name='start_datetime'] input" % row
            typed = (today + timedelta(days=25)).strftime('%d/%m/%Y') + ' ' + hour
            run += ['document.querySelector("%s").click()' % cell,
                    # In a block: each step shares the page's global scope.
                    '{ const input = document.querySelector("%s"); input.value = "%s"; '
                    'for (const name of ["input", "change"]) input.dispatchEvent(new Event(name, {bubbles: true})); }'
                    % (date_input, typed)]
            wait_after += [date_input, ".modal .o_data_row:nth-child(%d) td[name='start_datetime']:not(:empty)" % row]
        # Leaving the last row, so that both read as typed.
        run.append("document.querySelector('.modal .o_data_row:nth-child(1) td[name=\\'group_id\\']').click()")
        wait_after.append(".modal .o_data_row:nth-child(3):not(.o_selected_row)")
        self._capture('/odoo/action-%d' % create_action.id, '.modal-content', 'evaluation-sessions-01-crear.png',
                      login='doc_shot_hos_grades', wait_for=".modal .o_field_widget[name='line_ids'] .o_data_row",
                      run=run, wait_after=wait_after)

        # Issue #976: a board already scheduled, moved or cancelled from "Modify evaluation".
        scheduled = self.env['ems.grade_subject'].create({
            'group_id': third_group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': self.teacher_employee.id})
        scheduled.fill_students()
        start = datetime.combine(today + timedelta(days=25), datetime.min.time()).replace(hour=9)
        self.env['ems.minute']._ems_book_boards(
            scheduled.evaluation_id, {third_group.id: (start, self.env['ems.space'], start + timedelta(hours=1))})
        reschedule_action = Action.create({
            'name': "Modificar l'avaluació", 'res_model': 'ems.grade_evaluation_state_wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref('ems.view_grade_evaluation_state_wizard_form').id,
            'context': str({'default_mode': 'group', 'default_group_ids': third_group.ids}),
        })
        self._capture('/odoo/action-%d' % reschedule_action.id, '.modal-content', 'evaluation-sessions-05-junta.png',
                      login='doc_shot_hos_grades', wait_for=".modal [name='board_meetings'] .o_data_row")

        # The evaluation in progress of two groups in the board stage, about to be published.
        board = second_round | self.env['ems.grade_subject'].create({
            'group_id': other_group.id, 'subject_id': subject.id, 'round': '2',
            'teacher_id': self.teacher_employee.id})
        board.evaluation_id.write(claims)
        board.filtered(lambda session: session.group_id == other_group).fill_students()
        sessions = fixture['first_round'] | second_round | board | sessions.exists()
        # Issue #951: moving to the board with analyses missing, "Force next step" instead of Apply.
        force_action = Action.create({
            'name': "Modificar l'avaluació", 'res_model': 'ems.grade_evaluation_state_wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref('ems.view_grade_evaluation_state_wizard_form').id,
            'context': str({'default_mode': 'group', 'default_group_ids': board.group_id.ids,
                            'default_target_state': 'board'}),
        })
        self._capture('/odoo/action-%d' % force_action.id, '.modal-content', 'evaluation-sessions-04-forcar.png',
                      login='doc_shot_hos_grades', wait_for=".modal button[name='action_force_state']")
        # Issue #917: the board needs every analysis.
        write_grade_analysis(board)
        # Publishing starts from "ready to publish" (issue #921).
        board.evaluation_id.write({'state': 'ready'})
        state_action = Action.create({
            'name': "Modificar l'avaluació", 'res_model': 'ems.grade_evaluation_state_wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref('ems.view_grade_evaluation_state_wizard_form').id,
            'context': str({'default_mode': 'group', 'default_group_ids': board.group_id.ids,
                            'default_target_state': 'published', 'default_announce': True}),
        })
        self._capture('/odoo/action-%d' % state_action.id, '.modal-content', 'evaluation-sessions-02-publicar.png',
                      login='doc_shot_hos_grades', wait_for=".modal .o_field_widget[name='announce']")
        # Issue #917: forbidding provisional grades already given, and why it cannot be deleted.
        modify_action = state_action.copy({'name': "Modificar l'avaluació", 'context': str({
            'default_mode': 'group', 'default_group_ids': group.ids, 'default_provisional': 'forbid'})})
        self._capture('/odoo/action-%d' % modify_action.id, '.modal-content', 'evaluation-sessions-03-modificar.png',
                      login='doc_shot_hos_grades', wait_for=".modal div[name='provisional_warning']")

        second_round.evaluation_id.state = 'published'

        # Issue #879: the 2nd evaluation is the current one, its claims period running. The student
        # claimed an outcome of the 1st evaluation, which the teacher denied (it stays under that
        # evaluation), and one graded in the 2nd, still waiting for an answer.
        student = next(partner for partner in students if second_round.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == partner and line.outcome_id.acronym == 'RA3' and line.is_scored))
        # An adult, who files the claims himself.
        student.birth_date = '2000-01-01'
        today = self.env['ems.datetime_utils'].get_local_today()
        second_round.evaluation_id.write({'claim_date_from': today - timedelta(days=1), 'claim_date_to': today + timedelta(days=3)})
        first_round = fixture['first_round']
        earlier = first_round.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == student and line.outcome_id.acronym == 'RA2')
        Claim = self.env['ems.grade_claim'].sudo()
        Claim.create({
            'grade_subject_id': first_round.id, 'student_id': student.id, 'kind': 'outcome', 'outcome_line_id': earlier.id,
            'subject_line_id': first_round.grade_subject_line_ids.filtered(lambda line: line.student_id == student).id,
            'claimed_score': earlier.score, 'reason': "La pràctica 2 no hi és comptada.", 'filed_by_id': student.id,
            'state': 'teacher_denied', 'teacher_reason_id': self.env.ref('ems.grade_claim_denial_matches').id,
            'teacher_answered_by_id': self.teacher_user.id, 'teacher_answer_date': today - timedelta(days=40),
        })
        current = second_round.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == student and line.outcome_id.acronym == 'RA3')
        claim = Claim.ems_file_from_portal(student, student, f'outcome-{current.id}',
                                           "L'examen de la UF2 no surt a la nota del RA3.")
        # RA4 graded too, still claimable: the form offers it.
        second_round.grade_outcome_line_ids.filtered(
            lambda line: line.student_id == student and line.outcome_id.acronym == 'RA4').with_context(
            ems_grade_claim_apply=True).write({'score': 6, 'is_scored': True})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': student.name, 'login': 'doc_shot_grades_student', 'password': 'doc_shot_grades_student',
            'partner_id': student.id, 'lang': 'ca_ES', 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self._capture('/my/calificaciones', '#grades_content', 'qualificacions-portal.png',
                      login='doc_shot_grades_student', wait_for='.o_ems_portal_previous_rounds .o_ems_grade_claims_table')
        self._capture('/my/calificaciones', '.o_ems_portal_grade_claims', 'reclamacions-portal.png',
                      login='doc_shot_grades_student', wait_for='.o_ems_grade_claim_form select')
        # The teacher answers it from Grade claims.
        self._capture('/odoo/action-ems.action_grade_claim', '.o_list_renderer', 'reclamacions-01-llista.png',
                      login='doc_shot_teacher', wait_for='.o_list_renderer .o_data_row')
        self._capture('/odoo/action-ems.action_grade_claim/%d' % claim.id, '.o_form_view .o_form_sheet_bg',
                      'reclamacions-02-fitxa.png', login='doc_shot_teacher', wait_for='.o_form_view .o_form_sheet')

    def test_capture_grade_change_request(self):
        """Issue #1051: the teacher asks the Head of Studies to change a published grade."""
        mock_outgoing_email(self)
        fixture = self._grading_fixture()
        session = fixture['second_round']
        hos_user = create_role_user(self, 'head_of_studies', 'doc_shot_hos_change', lang='ca_ES', name="Cap d'Estudis Exemple")
        hos = create_role_employee(self, hos_user, name="0000 Cap d'Estudis Exemple")
        tutor = create_role_employee(self, create_role_user(self, 'tutor', 'doc_shot_tutor_change', name='Tutora Exemple'))
        tutor.parent_id = hos
        fixture['group'].tutor_id = tutor
        session.evaluation_id.state = 'published'
        toggle, entry = '.o_grade_evaluation .o_ems_actions_toggle', "[name='request_grade_change']"
        row = ".modal .o_data_row:nth-child(1)"
        select, reason = f"{row} [name='new_grade'] select", ".modal [name='reason'] textarea"
        why = "No s'ha comptat la segona pràctica"
        url = f'/odoo/evaluations/{session.evaluation_id.id}/evaluation'
        fill = ("(function(){var e=document.querySelector(%s);e.value=%s;e.dispatchEvent(new Event('input',{bubbles:true}));"
                "e.dispatchEvent(new Event('change',{bubbles:true}));})()")
        self._capture(url, '.o_action_manager', 'modificacio-01-accio.png', login='doc_shot_teacher', wait_for=toggle,
                      run=[f'document.querySelector("{toggle}").click()'], wait_after=[entry], beyond_viewport=False, max_height=420)
        self._capture(url, '.modal-content', 'modificacio-02-quadre.png', login='doc_shot_teacher', wait_for=toggle,
                      run=[f'document.querySelector("{toggle}").click()', f'document.querySelector("{entry}").click()',
                           f'document.querySelector("{row} td[name=\'new_grade\']").click()',
                           fill % (json.dumps(select), json.dumps('"8"')), fill % (json.dumps(reason), json.dumps(why))],
                      wait_after=[entry, row, select, select, reason])
        student = fixture['students'][0]
        line = session.grade_outcome_line_ids.filtered(lambda line: line.student_id == student and line.outcome_id.acronym == 'RA3')
        request = self.env['ems.grade_change_request'].with_user(self.teacher_user)._ems_file(session, student, {line.id: 8}, why)
        self._capture(f'/odoo/action-ems.action_grade_change_request/{request.id}', '.o_action_manager', 'modificacio-03-fitxa.png',
                      login='doc_shot_hos_change', wait_for='.o_form_view .o_data_row', max_height=740)

    def test_capture_absence_classwork(self):
        """The classwork an absent teacher leaves (issue #598): writing it on the request, the warning
        when it is empty, and the guard reading it from the board and in the roll-call. On a day at
        10:00, with the absence and the guard duty going on. Every name is invented."""
        mock_outgoing_email(self)
        today = shift_ems_clock(self, weekdays=(0,)).date()
        if not self.env.company.current_course_id:
            self.env.company.current_course_id = self.env['ems.course'].create({'start': 1998, 'end': 1999})
        level, study, group = create_level_study_group(self, 'DOCWORK', level={
            'name': 'Formació professional (exemple)'}, study={
            'code': 'DOCWORK01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        second_group = self.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id, 'shift': 'morning'})
        subject = self.env['ems.subject'].create({
            'code': 'DOCWORKSUB', 'acronym': 'BD', 'name': 'Bases de dades', 'study_ids': [(6, 0, [study.id])]})
        guard_user = create_role_user(self, 'teacher', 'doc_shot_guard', lang='ca_ES', name='Guàrdia Exemple')
        guard = create_role_employee(self, guard_user, name='0000 Guàrdia Exemple')
        duty = {'non_teaching': self.env.ref('ems.non_teaching_g').id, 'name': 'Guàrdia'}
        for employee, lessons in (
                (self.teacher_employee, [(hour, {'subject_id': subject.id, 'group_ids': [taught.id], 'name': 'BD'})
                                         for hour, taught in ((10, group), (11, second_group))]),
                (guard, [(hour, duty) for hour in (10, 11)])):
            calendar = self.env['resource.calendar'].create({
                'name': f'{employee.name} Calendar', 'employee_id': employee.id, 'attendance_ids': [(5, 0, 0)]})
            employee.resource_calendar_id = calendar
            calendar.apply_schedule_changes([{
                'dayofweek': '0', 'hour_from': hour, 'hour_to': hour + 1, 'day_period': 'morning', **values}
                for hour, values in lessons])
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències', 'res_model': 'hr.leave', 'view_mode': 'form',
            'context': {'default_request_date_from': str(today), 'default_request_date_to': str(today),
                        'default_ems_full_day': True, 'default_ems_responsible_declaration': True,
                        'default_holiday_status_id': self.env.ref('ems.leave_type_health').id}})
        url = f'/odoo/action-{action.id}'
        self._capture(url, ".modal-content", 'teachers-absences-classwork-empty.png', login='doc_shot_teacher',
                      wait_for=".o_ems_classwork_table tbody tr",
                      click='.o_ems_absence_submit', wait_after='.modal-content .modal-footer')
        classwork = {
            'ems_classwork': "Exercicis 3 a 6 de la pàgina 40, a la llibreta. El material és al Moodle.",
            'ems_classwork_texts': {f'{second_group.id}-{subject.id}': "Acabar el projecte, per equips, i lliurar-lo al Moodle."}}
        action.context = str({**safe_eval(action.context), **{f'default_{name}': value for name, value in classwork.items()}})
        block = "div[name='ems_classwork']"
        self._capture(url, '#ems-clip', 'teachers-absences-classwork.png', login='doc_shot_teacher', padding=12,
                      wait_for=".o_ems_classwork_table tbody tr", viewport_width=1300, beyond_viewport=False,
                      run=[f"document.querySelector(\"{block}\").scrollIntoView({{block: 'center'}})", self._union_clip_js([block])],
                      wait_after=[block, '#ems-clip'])
        create_absence(self.env, self.teacher_employee, today).write(classwork)
        # The guard is at the centre: not greyed out as somebody who has not checked in.
        self.env['hr.attendance'].create({
            'employee_id': guard.id, 'check_in': fields.Datetime.now() - timedelta(hours=1)})

        # Only this fixture's rows, never the dev DB's real timetable (see test_capture_guard_duty_schedule).
        fixture_ids = (self.teacher_employee | guard).ids
        course_model = type(self.env['ems.course'])
        original = course_model._get_guard_duty_board_attendance_ids
        patcher = patch.object(course_model, '_get_guard_duty_board_attendance_ids', lambda course, domain=(): original(course, domain).filtered(
            lambda attendance: attendance.calendar_id.employee_id.id in fixture_ids))
        patcher.start()
        self.addCleanup(patcher.stop)
        self._capture(
            f'/odoo/action-ems.action_guard_duty_board?date={today}&shift=morning&view=table', '.o_guard_board',
            'guard-duty-20-feina-alumnat.png', login='doc_shot_guard', padding=0, wait_for='.o_guard_board_classwork',
            click='.o_guard_board_classwork', wait_after='.o_guard_board_classwork_popover', max_height=560)

        template = self.env['ems.attendance_template'].search([('teacher_ids', 'in', self.teacher_employee.ids)], limit=1) \
            or self.env['ems.attendance_template'].create({
                'teacher_ids': [(6, 0, self.teacher_employee.ids)], 'study_ids': [(6, 0, [study.id])],
                'subject_id': subject.id, 'group_ids': [(6, 0, [group.id])],
                'start_date': today - timedelta(days=30), 'end_date': today + timedelta(days=30)})
        space = self.env['ems.space'].create({
            'code': 'DOCWORK1', 'name': 'Aula Exemple', 'space_type_id': self.env.ref('ems.space_type_classroom').id})
        schedule = template.attendance_schedule_ids.filtered(lambda line: line.start_time == 10.0) or self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': '0', 'start_time': 10.0, 'end_time': 11.0,
            'space_id': space.id})
        schedule.student_ids = [(6, 0, [self._student(group, name).id for name in ('Marina Exemple', 'Pau Mostra', 'Nerea Prova')])]
        self.env['ems.absence_cover'].create({
            'date': today, 'hour_from': 10.0, 'hour_to': 11.0, 'absent_employee_id': self.teacher_employee.id,
            'group_id': group.id, 'cover_type': 'guard', 'guard_employee_id': guard.id})
        self._capture('/odoo/action-ems.action_attendance_passlist', '.ems-av-root', 'passlist-03-feina-alumnat.png',
                      login='doc_shot_guard', wait_for='.ems-av-classwork', max_height=215)

    def test_capture_absences_menu(self):
        # The apps menu opened (a trusted mouse click: it ignores a synthetic one), with
        # Employee Attendances - where absences live - marked and under the pointer.
        item = ".o-dropdown--menu [data-menu-xmlid='hr_attendance.menu_hr_attendance_root']"
        self._capture(
            '/odoo', '.o_web_client', 'teachers-06-menu-absencies.png', login='doc_shot_teacher',
            wait_for='.o_action_manager .o_list_renderer .o_data_row, .o_action_manager .o_view_nocontent', max_height=220, beyond_viewport=False,
            click=['mouse:.o_navbar_apps_menu button', 'hover:' + item],
            wait_after=['.o-dropdown--menu .dropdown-item', item + '.focus'],
            marks=[('.o_navbar_apps_menu button', '1', 'right'), (item, '2', 'text-right')],
        )

    def test_capture_planning(self):
        level, study, group = create_level_study_group(self, 'DOCPLN', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCPLN01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        subjects = self.env['ems.subject'].create([{
            'code': 'DOCPLN%s' % acronym, 'acronym': acronym, 'name': name,
            'study_ids': [(6, 0, [study.id])],
        } for acronym, name in (('BD', 'Bases de dades'), ('PRG', 'Programació'))])
        self.env['ems.teaching'].create([{
            'teacher_id': self.teacher_employee.id, 'group_id': group.id, 'subject_id': subject.id,
        } for subject in subjects])
        current = self.env.company.current_course_id
        previous = self.env['ems.course'].search([('start', '=', current.start - 1)], limit=1) \
            or self.env['ems.course'].create({'start': current.start - 1, 'end': current.start})

        def planning(subject, course, internal, weights):
            outcomes = self.env['ems.outcome'].search([('subject_id', '=', subject.id)]) \
                or self.env['ems.outcome'].create([{
                    'code': '%s_0%dRA' % (subject.code, n), 'acronym': 'RA%d' % n,
                    'name': "Resultat d'aprenentatge %d" % n, 'subject_id': subject.id,
                } for n in range(1, len(weights) + 1)])
            return self.env['ems.planning'].create({
                'study_id': study.id, 'subject_id': subject.id, 'course_id': course.id,
                'internal_ponderation': internal, 'external_ponderation': 100.0 - internal,
                'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                         for outcome, weight in zip(outcomes, weights)],
            })
        shown = planning(subjects[0], current, 90.0, (35.0, 25.0, 25.0, 15.0))
        planning(subjects[1], current, 90.0, (40.0, 30.0, 30.0))
        # Last year's: hidden by the "current course" filter the list opens with.
        planning(subjects[0], previous, 85.0, (40.0, 20.0, 25.0, 15.0))

        url = '/odoo/action-ems.action_planning_tree'
        self._capture(url, '.o_web_client', 'programacions-01-llista.png', login='doc_shot_teacher',
                      wait_for='.o_data_row', max_height=260)
        self._capture('%s/%d' % (url, shown.id), '.o_form_sheet', 'programacions-02-formulari.png',
                      login='doc_shot_teacher', wait_for='.o_field_one2many .o_data_row')

    def test_capture_space_reservation_wizard(self):
        # The wizard both New buttons open (the list's and, issue #913, an open reservation's).
        # Only fictitious spaces are offered: every real one stops being reservable inside this
        # rolled-back transaction.
        self.env['ems.space'].search([]).reservable = False
        room_type = self.env['ems.space_type'].create({'name': 'Aula (exemple)', 'reservable': True})
        self.env['ems.space'].create([{
            'code': f'DOC-R{n}', 'name': f'Aula 0.{n} (exemple)', 'space_type_id': room_type.id,
        } for n in range(1, 4)])
        self._capture(
            '/odoo/action-ems.action_space_reservation', '.modal-content', 'reserva-espais-01-assistent.png',
            login='doc_shot_teacher', wait_for='.o_list_view',
            click='.o_control_panel_main_buttons button.btn-primary',
            wait_after=".modal .o_field_widget[name='free_space_ids'] .o_data_row",
        )
