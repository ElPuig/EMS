# -*- coding: utf-8 -*-
"""Regenerates the screenshots used by the Head of Studies user manuals.

Tagged '-standard' on purpose - see the identical NOTE in test_docs_screenshots.py (this file
is the "second consumer" that note already anticipates). Run it by hand:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsHeadOfStudies' --stop-after-init -c /etc/odoo/odoo.conf"

Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy them into
docs/assets/head_of_studies/ by hand afterwards. See test_docs_screenshots.py's own module
docstring for the full rationale (rolled-back transaction, made-up people, one element per shot).
"""
import base64
from datetime import datetime

from odoo import Command
from odoo.tests.common import HttpCase, tagged

from .common import (
    DocsScreenshotMixin, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsHeadOfStudies(HttpCase, DocsScreenshotMixin):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hos_user = create_role_user(cls, 'head_of_studies', 'doc_shot_hos', lang='ca_ES',
                                        name='Cap Estudis', email='cap.estudis@example.com')
        cls.hos_employee = create_role_employee(cls, cls.hos_user, name='0000 Cap Estudis')

        # --- Absences (Management > Absences) ---
        cls.other_employee = cls.env['hr.employee'].create({
            'name': '0000 Marta Exemple', 'employee_type': 'teacher',
        })
        cls.leave_type_health = cls.env.ref('ems.leave_type_health')
        cls.leave_type_justified = cls.env.ref('ems.leave_type_justified')
        cls.leave_pending = cls.env['hr.leave'].create({
            'employee_id': cls.other_employee.id, 'holiday_status_id': cls.leave_type_justified.id,
            'request_date_from': datetime(2027, 3, 8).date(), 'request_date_to': datetime(2027, 3, 8).date(),
            'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        cls.leave_health = cls.env['hr.leave'].create({
            'employee_id': cls.hos_employee.id, 'holiday_status_id': cls.leave_type_health.id,
            'request_date_from': datetime(2027, 3, 15).date(), 'request_date_to': datetime(2027, 3, 15).date(),
            'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        cls.leave_health.sudo().action_approve()
        # Two more, so the list shows every stage: pending, awaiting its supporting document,
        # pending Direction (a type that needs no document) and approved by both.
        cls.leave_awaiting = cls.env['hr.leave'].create({
            'employee_id': cls.other_employee.id, 'holiday_status_id': cls.leave_type_justified.id,
            'request_date_from': datetime(2027, 3, 22).date(), 'request_date_to': datetime(2027, 3, 22).date(),
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        cls.leave_awaiting.sudo().action_approve()
        cls.leave_done = cls.env['hr.leave'].create({
            'employee_id': cls.other_employee.id, 'holiday_status_id': cls.leave_type_justified.id,
            'request_date_from': datetime(2027, 3, 1).date(), 'request_date_to': datetime(2027, 3, 1).date(),
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        cls.leave_done.sudo().action_approve()
        cls.leave_done.sudo().supported_attachment_ids = [Command.link(cls.env['ir.attachment'].create({
            'name': 'justificant.pdf', 'datas': base64.b64encode(b'justificant'),
            'res_model': 'hr.leave', 'res_id': cls.leave_done.id,
        }).id)]
        cls.leave_done.sudo().action_ems_document_validate()
        cls.leave_done.sudo().action_ems_direction_done()
        cls.absence_action = cls.env['ir.actions.act_window'].create({
            'name': 'Absències',
            'res_model': 'hr.leave',
            'view_mode': 'list,form',
            'domain': [('id', 'in', [cls.leave_pending.id, cls.leave_health.id, cls.leave_awaiting.id,
                                     cls.leave_done.id])],
            'context': {'hide_employee_name': 0},
        })

        # --- Academic history ---
        # The native action_year_record_list has no domain of its own (relies on
        # group_student_data_reader access, not view scoping) - HoS can see every real
        # student's history through it, so it would leak real production data/counts into
        # the screenshot. Use our own domain-scoped action instead, same trick as
        # absence_action/pivot_action below.
        cls.level, cls.study, cls.group = create_level_study_group(
            cls, 'DHOS',
            level={'name': 'Formació professional'}, study={'name': 'Estudi DHOS'})
        cls.course_2526 = cls.env['ems.course'].search([('start', '=', 2025)], limit=1) \
            or cls.env['ems.course'].create({'start': 2025, 'end': 2026})
        year_records = cls.env['ems.student.year_record']
        for name, result, rate in (('Laia Exemple', 'full', 96.5), ('Jordi Mostra', 'repeating', 78.2)):
            student = cls._student(name)
            year_records |= cls.env['ems.student.year_record'].create({
                'student_id': student.id, 'course_id': cls.course_2526.id,
                'study_name': cls.study.name, 'group_name': cls.group.name,
                'academic_result': result, 'attendance_rate': rate,
            })
        cls.year_record_action = cls.env['ir.actions.act_window'].create({
            'name': 'Historial acadèmic',
            'res_model': 'ems.student.year_record',
            'view_mode': 'list,form',
            'domain': [('id', 'in', year_records.ids)],
            'context': {'search_default_group_by_course': 1},
        })

        # --- Attendance correction ---
        # Below the Head of Studies: they only see the requests of their own branch (issue #543).
        cls.correction_employee = cls.env['hr.employee'].create({
            'name': '0000 Anna Exemple', 'employee_type': 'teacher', 'parent_id': cls.hos_employee.id,
        })
        cls.attendance = cls.env['hr.attendance'].create({
            'employee_id': cls.correction_employee.id,
            'check_in': datetime(2027, 3, 10, 8, 5), 'check_out': datetime(2027, 3, 10, 16, 0),
        })
        cls.correction = cls.env['ems.attendance_correction'].create({
            'attendance_id': cls.attendance.id,
            'requested_check_in': 8.0, 'reason': "Vaig fitxar tard per un problema amb el lector.",
        })

        # --- Attendance reports pivot ---
        cls.subject = cls.env['ems.subject'].create({
            'code': 'DHOS01', 'acronym': 'DHS', 'name': 'Assignatura Exemple',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        cls.space = cls.env['ems.space'].create({
            'code': 'DHOS-A', 'name': 'Aula Exemple',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        template = cls.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, [cls.other_employee.id])], 'study_ids': [(6, 0, [cls.study.id])],
            'subject_id': cls.subject.id, 'group_ids': [(6, 0, [cls.group.id])],
            'start_date': datetime(2020, 1, 1).date(), 'end_date': datetime(2030, 12, 31).date(),
        })
        schedule = cls.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': '1',
            'start_time': 9.0, 'end_time': 10.0, 'space_id': cls.space.id,
        })
        session = cls.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': datetime(2027, 3, 9).date(),
            'mode': 'manual', 'session_teacher_id': cls.other_employee.id,
        })
        status_attended = cls.env.ref('ems.attendance_status_attended')
        status_miss = cls.env.ref('ems.attendance_status_miss')
        report_student_a = cls._student('Oriol Exemple')
        report_student_b = cls._student('Nuria Mostra')
        cls.report_lines = cls.env['ems.attendance_session_line'].create([
            {'student_id': report_student_a.id, 'status_id': status_attended.id, 'attendance_session_id': session.id},
            {'student_id': report_student_b.id, 'status_id': status_miss.id, 'attendance_session_id': session.id},
        ])
        pivot_view = cls.env.ref('ems.view_attendance_report_analysis_pivot')
        cls.pivot_action = cls.env['ir.actions.act_window'].create({
            'name': 'Informes d\'assistència',
            'res_model': 'ems.attendance_session_line',
            'view_mode': 'pivot',
            'views': [(pivot_view.id, 'pivot')],
            'domain': [('id', 'in', cls.report_lines.ids)],
        })

        # --- Plannings (Planning and Grading > Plannings) ---
        outcomes = cls.env['ems.outcome'].create([
            {'code': f'DHOS01_0{n}RA', 'acronym': f'RA{n}', 'name': f'Resultat d\'aprenentatge {n}',
             'subject_id': cls.subject.id}
            for n in (1, 2, 3)
        ])
        cls.planning = cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': cls.subject.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                     for outcome, weight in zip(outcomes, (30.0, 40.0, 30.0))],
        })
        # Scoped to the fixture: the real action would list every real planning of the centre.
        cls.planning_action = cls.env['ir.actions.act_window'].create({
            'name': 'Planificacions',
            'res_model': 'ems.planning',
            'view_mode': 'list,form',
            'domain': [('id', '=', cls.planning.id)],
        })

        # --- Notices ---
        cls.notice_a = cls.env['ems.notice'].with_user(cls.hos_user).create({
            'subject': 'Reunió de nivell', 'message': '<p>Recordatori de la reunió de nivell.</p>',
            'recipient_type': 'both', 'group_ids': [(6, 0, [cls.group.id])],
        })
        cls.notice_b = cls.env['ems.notice'].with_user(cls.hos_user).create({
            'subject': 'Sortida cultural', 'message': '<p>Informació sobre la sortida.</p>',
            'recipient_type': 'families', 'group_ids': [(6, 0, [cls.group.id])],
        })

        # --- Staff management (fresh teacher, no Google account yet) ---
        # No work_email on purpose: google_ws_state only computes to 'none' (the state that
        # shows "Create Google account") when work_email is unset - setting one flips it
        # straight to 'pending_user' ("Create EMS User" shown instead).
        cls.new_teacher = cls.env['hr.employee'].create({
            'name': '0000 Teacher Exemple', 'employee_type': 'teacher',
        })
        # A vacancy pending identification (#584): the form's staffing type reads it from the code.
        cls.vacancy = cls.env['hr.employee'].create({
            'name': 'Plaça mitja jornada AAI', 'employee_type': 'teacher',
            'schedule_import_code': 'X1',
        })

        # --- Strike ---
        cls.strike_student = cls._student('Pol Exemple')
        cls.strike_reason = cls.env.ref('ems.strike_reason_other', raise_if_not_found=False) \
            or cls.env['ems.strike.reason'].create({'name': 'Altres'})
        cls.strike = cls.env['ems.strike'].create({
            'student_id': cls.strike_student.id, 'teacher_id': cls.hos_employee.id,
            'reason_id': cls.strike_reason.id, 'kicked_out': True,
            'notes': 'Comportament disruptiu reiterat a classe.',
        })

    @classmethod
    def _student(cls, name):
        return cls.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
        })

    def test_capture_direction_absences_pending_atri(self):
        """Issue #935: Direction's list, with an ATRI absence the teacher has not confirmed yet and
        another one waiting for its review. As the Director, who has buttons of their own there."""
        create_role_user(self, 'director', 'doc_shot_director', lang='ca_ES', name='Direcció Exemple',
                         email='direccio.exemple@example.com')
        leaves = self.env['hr.leave'].create([{
            'employee_id': self.env['hr.employee'].create({'name': name, 'employee_type': 'teacher'}).id,
            'holiday_status_id': self.env.ref('ems.leave_type_atri').id,
            'request_date_from': day, 'request_date_to': day,
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        } for name, day in (('0000 Marta Prova', datetime(2027, 4, 12).date()),
                            ('0000 Joan Exemple', datetime(2027, 4, 13).date()))])
        leaves.sudo().action_approve()
        leaves[1].sudo().action_ems_atri_requested()
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències', 'res_model': 'hr.leave', 'view_mode': 'list,form',
            'domain': [('id', 'in', leaves.ids)], 'context': {'hide_employee_name': 0},
        })
        self._capture(
            '/odoo/action-%d' % action.id, '.o_list_table', 'direction-absences-pending-atri.png',
            login='doc_shot_director', wait_for='.o_list_renderer .o_data_row + .o_data_row', viewport_width=1800,
        )

    def test_capture_detected_absences(self):
        # Four teachers below this Head of Studies (the model only lets them pick their own
        # branch), one per stage of the review (issue #707): one from a missing check-in still to
        # review, one informed whose justification was requested, one whose check-in was
        # corrected, and one whose own request has since been filed and linked the entry.
        teachers = self.env['hr.employee'].create([{
            'name': name, 'employee_type': 'teacher', 'parent_id': self.hos_employee.id,
        } for name in ('0000 Marta Prova', '0000 Joan Exemple', '0000 Pau Model', '0000 Núria Mostra')])
        Pending = self.env['ems.absence_pending']
        detected = Pending.create([{
            'employee_id': teacher.id, 'date_from': start, 'date_to': stop, 'origin': origin,
        } for teacher, origin, (start, stop) in zip(teachers, ('check_in', 'informed', 'check_in', 'informed'), (
            Pending._utc_bounds(datetime(2027, 4, 13).date(), 8.0, 10.0),
            Pending._utc_bounds(datetime(2027, 4, 12).date(), 8.0, 15.0),
            Pending._utc_bounds(datetime(2027, 4, 12).date(), 8.0, 9.0),
            Pending._utc_bounds(datetime(2027, 4, 14).date(), 8.0, 11.0),
        ))])
        detected[1].write({'state': 'justification_requested', 'justification_date': datetime(2027, 4, 13).date()})
        detected[2].state = 'corrected'
        self.env['hr.leave'].create({
            'employee_id': teachers[3].id, 'holiday_status_id': self.leave_type_justified.id,
            'request_date_from': datetime(2027, 4, 14).date(), 'request_date_to': datetime(2027, 4, 14).date(),
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        self.assertEqual(detected.mapped('state'), ['pending', 'justification_requested', 'corrected', 'linked'])
        # Scoped to the fixture, and without the action's default filters, so every state shows.
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències detectades',
            'res_model': 'ems.absence_pending',
            'view_mode': 'list,form',
            'domain': [('id', 'in', detected.ids)],
        })
        self._capture(
            '/odoo/action-%d' % action.id,
            '.o_list_table', 'hos-detected-absences-list.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_data_row + .o_data_row + .o_data_row + .o_data_row',
        )

    def test_capture_detected_absence_correct_check_in(self):
        """The dialog of Correct check-in (issue #731), prefilled with the whole absence. A past day: the button only shows once the absence is over."""
        teacher = self.env['hr.employee'].create({
            'name': '0000 Marta Prova', 'employee_type': 'teacher', 'parent_id': self.hos_employee.id})
        Pending = self.env['ems.absence_pending']
        day = datetime(2026, 4, 14).date()
        start, stop = Pending._utc_bounds(day, 14.0, 16.0)
        absence = Pending.create({'employee_id': teacher.id, 'date_from': start, 'date_to': stop, 'origin': 'check_in'})
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències detectades', 'res_model': 'ems.absence_pending', 'view_mode': 'list,form',
            'domain': [('id', '=', absence.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (action.id, absence.id),
            '.modal-content', 'hos-detected-absence-correct-check-in.png',
            login='doc_shot_hos', wait_for=".o_form_statusbar .o_ems_actions_toggle",
            click=[".o_form_statusbar .o_ems_actions_toggle",
                   ".o_ems_actions_menu button[name='action_open_correct_check_in']"],
            wait_after=[".o_ems_actions_menu button[name='action_open_correct_check_in']",
                        ".modal .o_field_widget[name='date_to'] input"],
        )

    def test_capture_detected_absence_review(self):
        """Issue #735: a detected absence to review, with the notice of the four decisions, the
        Prepare justification dialog (hours prefilled, absence type to choose) and, issue #818, the
        Discard dialog (the reason to choose)."""
        teacher = self.env['hr.employee'].create({
            'name': '0000 Marta Prova', 'employee_type': 'teacher', 'parent_id': self.hos_employee.id})
        Pending = self.env['ems.absence_pending']
        start, stop = Pending._utc_bounds(datetime(2026, 4, 14).date(), 14.0, 16.0)
        absence = Pending.create({'employee_id': teacher.id, 'date_from': start, 'date_to': stop, 'origin': 'check_in'})
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències detectades', 'res_model': 'ems.absence_pending', 'view_mode': 'list,form',
            'domain': [('id', '=', absence.id)],
        })
        url = '/odoo/action-%d/%d' % (action.id, absence.id)
        self._capture(
            url, '.o_form_view .o_form_sheet', 'hos-detected-absence-review.png',
            login='doc_shot_hos', wait_for=".o_form_view .alert-info li", max_height=420,
        )
        self._capture(
            url, '.modal-content', 'hos-detected-absence-prepare-justification.png',
            login='doc_shot_hos', wait_for=".o_form_statusbar .o_ems_actions_toggle",
            click=[".o_form_statusbar .o_ems_actions_toggle",
                   ".o_ems_actions_menu button[name='action_open_prepare_justification']"],
            wait_after=[".o_ems_actions_menu button[name='action_open_prepare_justification']",
                        ".modal .o_field_widget[name='holiday_status_id'] input"],
        )
        # Issue #818: Discard asks why, the first reason by default.
        self._capture(
            url, '.modal-content', 'hos-detected-absence-discard.png',
            login='doc_shot_hos', wait_for=".o_form_statusbar .o_ems_actions_toggle",
            click=[".o_form_statusbar .o_ems_actions_toggle",
                   ".o_ems_actions_menu button[name='action_discard']"],
            wait_after=[".o_ems_actions_menu button[name='action_discard']",
                        ".modal .o_field_widget[name='reason_id'] input"],
        )

    def test_capture_staff_vacancy(self):
        # The top of the form: title, ribbon and the staffing type with the vacancy code (#584).
        url = '/odoo/action-ems.action_employee_kanban/%d' % self.vacancy.id
        self._capture(
            url, '.o_form_sheet', 'hos-staff-management-vacancy.png',
            login='doc_shot_hos', wait_for=".o_field_widget[name='schedule_import_code'] input",
            max_height=330,
        )
        # Identifying it: switched to a named teacher, the personal email shows up.
        self._capture(
            url, '.o_form_sheet', 'hos-staff-management-vacancy-identify.png',
            login='doc_shot_hos', wait_for=".o_field_widget[name='staffing_type']",
            click=".o_field_widget[name='staffing_type'] input[data-value='named']",
            wait_after=".o_field_widget[name='private_email'] input",
            max_height=520,
        )

    def test_capture_management_transfer(self):
        # Issue #1007: the employee form of a teacher managed by another area than their department's.
        Department = self.env['hr.department']
        school = Department.create({
            'name': 'ESO i BTX (proves)', 'is_top_level': True, 'top_level_area': 'academic', 'top_level_role': 'hos'})
        vet = Department.create({
            'name': 'FP (proves)', 'is_top_level': True, 'top_level_area': 'academic', 'top_level_role': 'dhos'})
        languages = Department.create({'name': 'Idiomes (proves)', 'parent_id': school.id})
        teacher = self.env['hr.employee'].create({
            'name': '0000 Laia Exemple', 'employee_type': 'teacher', 'department_id': languages.id,
            'transferred_area_id': vet.id, 'private_email': 'laia.exemple@example.com'})
        self._capture(
            '/odoo/action-ems.action_employee_kanban/%d' % teacher.id, '.o_form_sheet',
            'hos-staff-management-transfer.png', login='doc_shot_hos',
            wait_for=".o_field_widget[name='transferred_area_id']", max_height=520,
        )

    def test_capture_absence_change_message(self):
        """The dialog a decision opens on a request the Head corrected (issue #615): the
        employee had picked "Health" and it is an ATRI absence."""
        leave = self.env['hr.leave'].create({
            'employee_id': self.other_employee.id, 'holiday_status_id': self.leave_type_health.id,
            'request_date_from': datetime(2027, 4, 5).date(), 'request_date_to': datetime(2027, 4, 5).date(),
            'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True,
        })
        leave.write({'holiday_status_id': self.env.ref('ems.leave_type_atri').id, 'ems_full_day': True})
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències', 'res_model': 'hr.leave', 'view_mode': 'list,form',
            'domain': [('id', '=', leave.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (action.id, leave.id),
            '.modal-content', 'hos-absences-change-message.png',
            login='doc_shot_hos', wait_for=".o_form_statusbar .o_ems_actions_toggle",
            # Validate is an entry of the form's Actions dropdown, which has to be opened first.
            click=[".o_form_statusbar .o_ems_actions_toggle",
                   ".o_ems_actions_menu button[name='action_approve']"],
            wait_after=[".o_ems_actions_menu button[name='action_approve']",
                        ".modal div[name='changes'] li"],
        )

    def test_capture_absence_refuse(self):
        """The dialog every Refuse button opens, with the box for the reason."""
        action = self.env['ir.actions.act_window'].create({
            'name': 'Absències', 'res_model': 'hr.leave', 'view_mode': 'list,form',
            'domain': [('id', '=', self.leave_pending.id)],
        })
        self._capture(
            '/odoo/action-%d' % action.id,
            '.modal-content', 'hos-absences-refuse.png',
            login='doc_shot_hos', wait_for=".o_data_row button[name='action_refuse']",
            click=".o_data_row button[name='action_refuse']",
            wait_after=".modal div[name='message'] textarea",
        )

    def test_capture_head_of_studies_screenshots(self):
        self._capture(
            '/odoo/action-%d' % self.absence_action.id,
            # Not '.o_content'/'.o_list_renderer': both stretch to fill the remaining
            # viewport height via flex, and their own left edge stays solid white the whole
            # way down - the trim's background-color reference (grey, sampled from the
            # bottom-right corner) never matches that white strip, so it's never cropped off
            # and the empty run below the real rows survives into the final image. '.o_list_table'
            # is the actual <table>, sized to its own rows only - no flex-stretch, nothing
            # left for _trim to even need to do. Same fix applied to academic-history below.
            '.o_list_table', 'hos-absences-list.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_data_row',
            # Wide enough for the Direction column, the last one, to be in the shot.
            viewport_width=1700,
        )
        self._capture(
            '/odoo/action-%d' % self.year_record_action.id,
            # '.o_content', not '.o_list_table' here (unlike the absences capture above):
            # this capture clicks to expand a group first, and '.o_list_table's own
            # getBoundingClientRect() was read before the table had relaid-out for the
            # second row - even after the click's wait_after already confirmed that row
            # exists in the DOM (found by actually looking at the resulting PNG: consistently
            # 104px tall, one row short, regardless of which wait_after selector was tried).
            # '.o_content' doesn't race the same way - its own box doesn't depend on the
            # table's just-updated height - and _trim's pixel-diff crop (run against the
            # already-painted screenshot, strictly after that layout settles) still produces
            # a tight, single-margin crop here since this view has no left sidebar to trip it.
            '.o_content', 'hos-academic-history-list.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_group_header',
            # wait_after must confirm BOTH fixture rows, not just the first - a plain
            # '.o_data_row' wait_after fired as soon as the first one appeared. ':nth-of-type(2)'
            # does NOT fix it either: nth-of-type counts position among ALL sibling <tr>
            # regardless of class, and the preceding o_group_header row is itself a <tr> - so
            # ':nth-of-type(2)' actually matches the FIRST data row (position 2 counting the
            # group header), not the second. The adjacent-sibling combinator below correctly
            # requires two o_data_row in a row.
            click='.o_list_renderer .o_group_header',
            wait_after='.o_list_renderer .o_data_row + .o_data_row',
        )
        self._capture(
            '/odoo/action-ems.action_attendance_correction_tree',
            '.o_content', 'hos-attendance-correction-list.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-%d' % self.pivot_action.id,
            '.o_content', 'hos-attendance-reports-pivot.png',
            login='doc_shot_hos', wait_for='.o_pivot_view table',
        )
        self._capture(
            '/odoo/action-ems.action_communication_list',
            '.o_content', 'hos-notice-only-mine.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-ems.action_employee_kanban/%d' % self.new_teacher.id,
            # The Actions dropdown is an overlay outside the form, hence the body;
            # beyond_viewport=False because the dropdown closes when Chrome resizes the page.
            'body', 'hos-staff-management-create-account.png',
            login='doc_shot_hos', wait_for='.o_form_statusbar .o_ems_actions_toggle',
            click='.o_form_statusbar .o_ems_actions_toggle',
            wait_after=".o_ems_actions_menu button[name='action_create_google_account']",
            max_height=420, beyond_viewport=False,
        )
        self._capture(
            '/odoo/action-ems.action_strike_list/%d' % self.strike.id,
            '.o_form_sheet', 'hos-strike-kicked-out.png',
            login='doc_shot_hos', wait_for=".o_form_sheet div[name='kicked_out']",
        )
        self._capture(
            '/odoo/action-%d' % self.planning_action.id,
            '.o_list_table', 'hos-planning-list.png',
            login='doc_shot_hos', wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-%d/%d' % (self.planning_action.id, self.planning.id),
            '.o_form_sheet', 'hos-planning-form.png',
            login='doc_shot_hos', wait_for=".o_form_sheet div[name='planning_outcome_ids'] .o_data_row",
        )

    def test_capture_modify_selected_evaluations(self):
        # Issue #1020: "Modify evaluation" on the rows selected in the evaluations list.
        groups = self.env['ems.group'].create([
            {'course': 1, 'acronym': acronym, 'level_id': self.level.id, 'study_id': self.study.id}
            for acronym in ('A', 'B', 'C')])
        sessions = self.env['ems.grade_subject'].create(
            [{'group_id': group.id, 'subject_id': self.subject.id, 'round': '1'} for group in groups])
        # Scoped to the fixture: the real list would show the centre's own groups.
        action = self.env['ir.actions.act_window'].create({
            'name': 'Avaluacions', 'res_model': 'ems.grade_evaluation', 'view_mode': 'list',
            'domain': [('id', 'in', sessions.evaluation_id.ids)],
        })
        self._capture(
            f'/odoo/action-{action.id}', '.o_web_client', 'evaluation-sessions-06-seleccio.png',
            login='doc_shot_hos', wait_for='.o_data_row',
            click=['.o_data_row:nth-of-type(1) .o_list_record_selector input',
                   '.o_data_row:nth-of-type(2) .o_list_record_selector input',
                   '.o_cp_action_menus button'],
            wait_after=['.o_list_selection_box', '.o_list_selection_box', '.o-dropdown--menu .o_menu_item'],
            padding=0, max_height=330, beyond_viewport=False)
