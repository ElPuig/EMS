# -*- coding: utf-8 -*-
"""Regenerates the screenshots used by the Tutors user manuals.

Tagged '-standard' on purpose - see the NOTE in test_docs_screenshots.py for why. Run it by
hand when a documented screen changes its look:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsTutors' --stop-after-init -c /etc/odoo/odoo.conf"

One test method per manual (see docs/en/developers/shared/testing.md, "DocsScreenshotMixin"). Writes PNGs to
/tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR); copy them into docs/assets/tutors/
by hand afterwards. The academic-history manual reuses existing captures of the same screens
(teachers/secretary), so it has no method here.
"""
import base64
import json
from datetime import date, datetime
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from odoo.addons.ems.models.shared.attendance_mixin import EMS_BYPASS_TEMPLATE_LOCK_KEY

from .common import (
    DocsScreenshotMixin, create_level_study_group, create_role_employee, create_role_user,
    draw_invented_student_photo, mock_outgoing_email, next_student_id, open_yearly_period, write_grade_analysis, start_board
)
from .test_contact_data_request import valid_dni


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsTutors(DocsScreenshotMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Strikes e-mail the tutor and the family.
        mock_outgoing_email(cls)
        cls.tutor_user = create_role_user(cls, 'tutor', 'doc_shot_tutor', lang='ca_ES',
                                          name='Tutora Exemple', email='tutora@example.com')
        cls.tutor = create_role_employee(cls, cls.tutor_user, name='0000 Tutora Exemple')
        # The colleague who teaches the group: a tutor sees the strikes and the attendance of
        # their tutees whoever recorded them.
        cls.teacher = cls.env['hr.employee'].create({
            'name': '0000 Professor Exemple', 'employee_type': 'teacher',
        })
        cls.level, cls.study, cls.group = create_level_study_group(cls, 'DOCTUT', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOCTUT01', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        cls.group.tutor_id = cls.tutor
        cls.other_group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.env['hr.employee'].create({
                'name': '0000 Tutor Grup B', 'employee_type': 'teacher',
            }).id,
        })
        cls.student = cls._student('Nil Exemple Serra', email='nil.exemple@example.com')
        cls.classmate = cls._student('Aina Mostra Puig')

    @classmethod
    def _student(cls, name, **overrides):
        return cls.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
            **overrides,
        })

    def _student_url(self, student):
        # An action of our own, scoped to the fixture students, to open the form through.
        action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnes', 'res_model': 'res.partner', 'view_mode': 'form',
            'domain': [('id', 'in', (self.student | self.classmate).ids)],
        })
        return '/odoo/action-%d/%d' % (action.id, student.id)

    def test_capture_shared_email(self):
        """Issue #833: the warning on the form of a student whose main email is the family's."""
        student = self._student('Pau Exemple Roca', student_email='proca@elpuig.xeill.net')
        family = self.env['res.partner'].create({
            'name': 'Marta Roca Vila', 'contact_type': 'family', 'email': 'familia.roca@example.com',
        })
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_mother').id,
            'right_partner_id': student.id,
        })
        # A shared pair can no longer be typed (issue #842): the warning is for those from before,
        # so it is written straight to the database.
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET email = %s, email_normalized = %s WHERE id = %s",
                            ('familia.roca@example.com', 'familia.roca@example.com', student.id))
        self.env.invalidate_all()
        action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnes', 'res_model': 'res.partner', 'view_mode': 'form',
            'domain': [('id', '=', student.id)],
        })
        banner = '.o_form_view .o_ems_shared_email_warning'
        self._capture('/odoo/action-%d/%d' % (action.id, student.id), banner,
                      'correu-compartit-01-avis.png', login='doc_shot_tutor', wait_for=banner)

    def test_capture_attendance_issues_summary(self):
        """Issue #768: the attendance issues section of the tutor's daily summary, consecutive
        classes joined and a whole day missed in one line. Two classmates on an invented Tuesday:
        Nil misses two consecutive classes of Bases de dades and attends Programació; Aina misses
        every class of her day."""
        day = date(2026, 12, 1)
        space = self.env['ems.space'].create({
            'code': 'DOCTUT-S', 'name': 'Aula Resum',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        sessions = []
        for code, acronym, name, start, end in (
                ('DOCTUTBD', 'MP 0484', 'Bases de dades', 15.0, 16.0),
                (None, None, None, 16.0, 17.0),
                ('DOCTUTPR', 'MP 0485', 'Programació', 17.0, 18.0)):
            if code:
                template = self.env['ems.attendance_template'].create({
                    'teacher_ids': [(6, 0, self.teacher.ids)], 'study_ids': [(6, 0, [self.study.id])],
                    'subject_id': self.env['ems.subject'].create({
                        'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, [self.study.id])],
                    }).id,
                    'group_ids': [(6, 0, [self.group.id])],
                    'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
                })
            schedule = self.env['ems.attendance_schedule'].create({
                'attendance_template_id': template.id, 'weekday': str(day.weekday()),
                'start_time': start, 'end_time': end, 'space_id': space.id,
                'student_ids': [(6, 0, (self.student | self.classmate).ids)],
            })
            sessions.append(self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': schedule.id, 'date': day,
                'mode': 'scheduled', 'session_teacher_id': self.teacher.id,
            }))
        miss = self.env.ref('ems.attendance_status_miss')
        for session in sessions:
            for line in session.attendance_session_line_ids:
                if line.student_id == self.classmate or session != sessions[2]:
                    line.status_id = miss
        # Their schedule of that day (what tells a whole day from part of it): the three classes.
        calendar = self.env['resource.calendar'].create({'name': 'Horari resum', 'attendance_ids': []})
        slots = self.env['resource.calendar.attendance'].create([{
            'calendar_id': calendar.id, 'name': 'Classe', 'dayofweek': str(day.weekday()),
            'hour_from': start, 'hour_to': start + 1, 'day_period': 'afternoon',
        } for start in (15.0, 16.0, 17.0)])
        with patch.object(type(self.env['res.partner']), '_ems_teaching_attendances_on', lambda partner, on_day: slots):
            content = self.tutor_user._ems_daily_summary_content()
        page = (
            '<div id="ems-digest" style="background:#fff;padding:24px;max-width:760px;">'
            '<div style="font-family:Arial,sans-serif;font-size:16px;font-weight:bold;'
            'padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid #dadce0;">%s</div>%s</div>'
        ) % (content['subject'], content['body'])
        self._capture(
            '/odoo', '#ems-digest', 'incidencies-resum-01-correu.png',
            login='doc_shot_tutor', wait_for='.o_main_navbar',
            run='document.body.innerHTML = %s;' % json.dumps(page), wait_after='#ems-digest',
        )

    def test_capture_attendance_issues_moment(self):
        """Issue #556: where a tutor chooses when the summary with their students' issues arrives
        ("My Profile" > "Preferences"), with the moment meant for tutors already chosen. The walk to
        that tab is a tour because "My Profile" has no URL (see test_capture_photo_visibility)."""
        self.tutor_user.ems_digest_moment = 'students_end'
        block = ".o_inner_group:has([name='ems_digest_moment'])"
        self._capture(
            '/odoo', block, 'incidencies-resum-02-moment.png',
            login='doc_shot_tutor', tour='ems_doc_shot_photo_visibility',
            # The block spans the whole screen: narrower, its text stays readable in the manual.
            run='document.querySelector(%s).style.maxWidth = "640px";' % json.dumps(block),
        )

    def test_capture_attendance_reports(self):
        # The colleague's session, so the tutee's by-student report has a date range to fill in.
        subject = self.env['ems.subject'].create({
            'code': 'DOCTUTSUB', 'acronym': 'BD', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [self.study.id])],
        })
        space = self.env['ems.space'].create({
            'code': 'DOCTUT-A', 'name': 'Aula Exemple',
            'space_type_id': self.env.ref('ems.space_type_classroom').id,
            'work_location_id': self.env.ref('ems.work_location_main').id,
        })
        template = self.env['ems.attendance_template'].create({
            'teacher_ids': [(6, 0, self.teacher.ids)], 'study_ids': [(6, 0, [self.study.id])],
            'subject_id': subject.id, 'group_ids': [(6, 0, [self.group.id])],
            'start_date': date(2020, 1, 1), 'end_date': date(2030, 12, 31),
        })
        schedule = self.env['ems.attendance_schedule'].create({
            'attendance_template_id': template.id, 'weekday': '1',
            'start_time': 9.0, 'end_time': 10.0, 'space_id': space.id,
        })
        for day, status in ((2, 'ems.attendance_status_attended'), (9, 'ems.attendance_status_miss')):
            session = self.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': schedule.id, 'date': datetime(2027, 3, day).date(),
                'mode': 'manual', 'session_teacher_id': self.teacher.id,
            })
            self.env['ems.attendance_session_line'].create({
                'student_id': self.student.id, 'status_id': self.env.ref(status).id,
                'attendance_session_id': session.id,
            })
        wizard_action = self.env['ir.actions.act_window'].create({
            'name': "Informe d'assistència",
            'res_model': 'ems.attendance_report_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_report_type': 'student', 'default_student_id': self.student.id},
        })
        self._capture(
            '/odoo/action-%d' % wizard_action.id,
            '.modal-content', 'tutor-informes-01-per-estudiant.png',
            login='doc_shot_tutor',
            wait_for=".modal-content .o_field_widget[name='student_id'] input",
        )
        # The student's file: its 'Assistència' button, then the pivot it opens (issue #519).
        button = "button[name='action_view_attendance_reports']"
        self._capture(
            self._student_url(self.student), '.o_control_panel .o-form-buttonbox',
            'tutor-informes-02-boto-fitxa.png', login='doc_shot_tutor', wait_for=button,
        )
        self._capture(
            self._student_url(self.student), '.o_action_manager', 'tutor-informes-03-alumne.png',
            login='doc_shot_tutor', wait_for=button,
            click=[button, '.o_pivot_expand_button', '.o_pivot_expand_button'],
            wait_after=['.o_pivot_view .o_pivot_cell_value', ".o_pivot_view tbody tr:nth-child(2)",
                        ".o_pivot_view tbody tr:nth-child(3)"],
            max_height=420,
        )

    def test_capture_withdrawal_expected(self):
        """Issue #644: marking an expected withdrawal from the student's Actions dropdown, the note
        dialog, the ribbon and notice on the form, and the schedule drawn dashed."""
        subject = self.env['ems.subject'].create({
            'code': 'DOCTUTWE', 'acronym': 'PRG', 'name': 'Programació', 'study_ids': [(6, 0, self.study.ids)],
        })
        self.env['ems.enrollment'].create({'student_id': self.student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        # Monday and Wednesday: the Schedule tab shows Monday to Friday whatever day this runs.
        self.teacher.resource_calendar_id.apply_schedule_changes([{
            'dayofweek': dayofweek, 'hour_from': 9.0, 'hour_to': 11.0, 'day_period': 'morning',
            'subject_id': subject.id, 'group_ids': [self.group.id], 'name': 'Programació',
        } for dayofweek in ('0', '2')])
        url = self._student_url(self.student)
        toggle = '.o_form_view .o_form_statusbar .o_ems_actions_toggle'
        entry = ".o_ems_actions_menu button[name='action_withdrawal_expected_wizard']"
        self._capture(url, '.o_content', 'baixa-prevista-01-accions.png', login='doc_shot_tutor',
                      wait_for=toggle, click=toggle, wait_after=entry, max_height=330,
                      # Capturing beyond the viewport resizes the page, and Odoo closes the dropdown on it.
                      beyond_viewport=False)
        self._capture(url, '.modal-content', 'baixa-prevista-02-dialeg.png', login='doc_shot_tutor',
                      wait_for=toggle, click=[toggle, entry],
                      wait_after=[entry, ".modal .o_field_widget[name='note']"])
        self.student.with_user(self.tutor_user)._ems_mark_withdrawal_expected(
            "La família ens ha dit que se'n van a viure a l'estranger.")
        self._capture(url, '.o_form_view .o_form_sheet_bg', 'baixa-prevista-03-fitxa.png', login='doc_shot_tutor',
                      wait_for='.o_form_view .ribbon', max_height=330)
        self._capture(url, '.o_form_view .o_notebook', 'baixa-prevista-04-horari.png', login='doc_shot_tutor',
                      wait_for='.o_schedule_grid_not_expected_legend', max_height=560)

    def test_capture_change_student_group(self):
        # Two subjects enrolled through the current group: the ones the warning says will move.
        self.env['ems.enrollment'].create([{
            'student_id': self.student.id, 'group_id': self.group.id,
            'subject_id': self.env['ems.subject'].create({
                'code': code, 'acronym': acronym, 'name': name,
                'study_ids': [(6, 0, [self.study.id])],
            }).id,
        } for code, acronym, name in (
            ('DOCTUTGRP1', 'BD', 'Bases de dades'),
            ('DOCTUTGRP2', 'PRG', 'Programació'),
        )])
        # Type the destination group's name into Main group and pick it: the warning shows up
        # before saving.
        type_group = (
            "(function () { var input = document.querySelector(\"div[name='main_group_id'] input\");"
            " input.focus(); input.value = %s;"
            " input.dispatchEvent(new Event('input', {bubbles: true})); })();"
            % json.dumps(self.other_group.display_name)
        )
        pick_group = "document.querySelector('.o-autocomplete--dropdown-item a').click();"
        open_tab = "document.querySelector(\".o_notebook .nav-link[name='studies']\").click();"
        self._capture(
            self._student_url(self.student),
            '.o_notebook', 'canvi-grup-01-avis.png',
            login='doc_shot_tutor', wait_for='.o_notebook',
            run=[open_tab, type_group, pick_group],
            wait_after=[
                "div[name='main_group_id'] input",
                '.o-autocomplete--dropdown-item a',
                '.tab-pane.active .alert-warning',
            ],
        )

    def test_capture_tutorship_transfer(self):
        """tutorship-transfer.md (tutors, secretary, head_of_studies): the Studies tab of a DAM2A
        student whose tutorship was transferred to DAM1A, seen by the 1st-year tutor (issue #807)."""
        second = self.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': self.level.id, 'study_id': self.study.id,
            'tutor_id': self.env['hr.employee'].create({
                'name': '0000 Tutor Segon Exemple', 'employee_type': 'teacher'}).id,
        })
        student = self._student('Marc Prova Vidal', main_group_id=second.id, transferred_group_id=self.group.id)
        action = self.env['ir.actions.act_window'].create({
            'name': 'Alumnes', 'res_model': 'res.partner', 'view_mode': 'form',
            'domain': [('id', '=', student.id)],
        })
        open_tab = "document.querySelector(\".o_notebook .nav-link[name='studies']\").click();"
        self._capture(
            '/odoo/action-%d/%d' % (action.id, student.id),
            '.o_notebook', 'traspas-tutoria-01-estudis.png',
            login='doc_shot_tutor', wait_for='.o_notebook',
            run=[open_tab], wait_after=[".tab-pane.active div[name='official_tutor_id']"],
            max_height=330,
        )

    def test_capture_custom_schedule(self):
        """custom-schedule.md: Programació split between groups A and B, Bases de dades not in
        person, Entorns following the group (so every row button shows); then the B session moves to another time (a teacher's schedule change) and the
        slot is no longer taught, with the warning at the top of the form."""
        space_type = self.env.ref('ems.space_type_classroom')
        location = self.env.ref('ems.work_location_main')
        space_a, space_b = self.env['ems.space'].create([
            {'code': f'DOCTUT-{code}', 'name': f'Aula {code}', 'space_type_id': space_type.id,
             'work_location_id': location.id}
            for code in ('A', 'B')
        ])
        programming, databases, environments = self.env['ems.subject'].create([
            {'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, [self.study.id])]}
            for code, acronym, name in (('DOCTUTCS1', 'PRG', 'Programació'), ('DOCTUTCS2', 'BD', 'Bases de dades'),
                                         ('DOCTUTCS3', 'ED', 'Entorns de desenvolupament'))
        ])
        other_teacher = self.env['hr.employee'].create({'name': '0000 Professora Grup B', 'employee_type': 'teacher'})

        def lines(subject, group, teacher, space, slots):
            template = self.env['ems.attendance_template'].create({
                'teacher_ids': [(6, 0, teacher.ids)], 'study_ids': [(6, 0, self.study.ids)],
                'subject_id': subject.id, 'group_ids': [(6, 0, group.ids)],
                'start_date': date(2026, 9, 1), 'end_date': date(2027, 6, 30),
            })
            return self.env['ems.attendance_schedule'].create([{
                'attendance_template_id': template.id, 'weekday': weekday, 'start_time': start,
                'end_time': start + 1, 'space_id': space.id,
            } for weekday, start in slots])

        lines(programming, self.group, self.teacher, space_a, [('0', 9.0), ('1', 9.0)])
        group_b_lines = lines(programming, self.other_group, other_teacher, space_b, [('2', 9.0), ('3', 9.0)])
        lines(databases, self.group, self.teacher, space_a, [('3', 11.0)])
        lines(environments, self.group, self.teacher, space_a, [('4', 9.0)])
        Enrollment = self.env['ems.enrollment']
        programming_enrollment, databases_enrollment, _environments_enrollment = Enrollment.create([
            {'student_id': self.student.id, 'group_id': self.group.id, 'subject_id': subject.id}
            for subject in (programming, databases, environments)
        ])
        self.student.custom_schedule = True
        programming_enrollment.action_customize_slots()
        programming_enrollment.slot_ids.filtered(lambda slot: slot.weekday == '1').unlink()
        self.env['ems.enrollment.slot'].create({
            'enrollment_id': programming_enrollment.id, 'attendance_schedule_id': group_b_lines[0].id,
        })
        databases_enrollment.action_set_remote()

        url = self._student_url(self.student)
        open_tab = "document.querySelector(\".o_notebook .nav-link[name='studies']\").click();"
        slots = "div[name='enrollment_slot_ids'] .o_data_row"
        # Scrolled to the top first: the slots fall below the fold, where they come out blank.
        scroll = "document.querySelector('.o_notebook').scrollIntoView({block: 'start'})"
        clip = self._union_clip_js(['.o_notebook .o_notebook_headers', "div[name='enrollment_slot_ids']"])
        self._capture(url, '#ems-clip', 'horari-personalitzat-01-franges.png', padding=0,
                      login='doc_shot_tutor', wait_for='.o_notebook',
                      run=[open_tab, scroll, clip], wait_after=[slots, slots, '#ems-clip'],
                      beyond_viewport=False)

        # The group B Wednesday class moves to another time: the slot no longer matches anything.
        group_b_lines[0].with_context(**{EMS_BYPASS_TEMPLATE_LOCK_KEY: True}).action_archive()
        banner = ".o_form_view .alert-warning:has([name='enrollment_slot_broken_count'])"
        self._capture(url, banner, 'horari-personalitzat-02-avis.png',
                      login='doc_shot_tutor', wait_for=banner)
        # Below the fold: brought into view first, or it comes out blank.
        self._capture(url, "div[name='enrollment_slot_ids']", 'horari-personalitzat-03-franja-no-impartida.png',
                      login='doc_shot_tutor', wait_for='.o_notebook',
                      run=[open_tab, "document.querySelector(\"div[name='enrollment_slot_ids']\").scrollIntoView({block: 'center'})"],
                      wait_after=[slots + '.text-danger', slots + '.text-danger'], beyond_viewport=False)

    def test_capture_family_contacts(self):
        mother = self.env['res.partner'].create({
            'name': 'Marta Serra Vila', 'contact_type': 'family',
            'email': 'marta.serra@example.com', 'mobile': '600 000 001',
        })
        father = self.env['res.partner'].create({
            'name': 'Pere Exemple Soler', 'contact_type': 'family',
            'email': 'pere.exemple@example.com', 'mobile': '600 000 002',
        })
        self.env['res.partner.relation'].create([{
            'left_partner_id': mother.id,
            'type_id': self.env.ref('ems.relation_type_mother').id,
            'right_partner_id': self.student.id,
        }, {
            'left_partner_id': father.id,
            'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': self.student.id,
        }])
        # res.partner.relation.all is a SQL view: flush so the tab sees the rows.
        self.env.flush_all()
        url = self._student_url(self.student)
        self._capture(
            url, '.o_notebook', 'contactes-familia-01-pestanya.png',
            login='doc_shot_tutor', wait_for='.o_notebook',
            click=".o_notebook .nav-link[name='contact_addresses']",
            wait_after=".o_field_widget[name='relation_all_ids'] .o_data_row + .o_data_row",
        )
        # With the relation dropdown open: an empty many2one draws no border until hovered, so
        # the shot would otherwise show the labels with nothing next to them.
        self._capture(
            url, '.modal-content', 'contactes-familia-02-afegir.png',
            login='doc_shot_tutor', wait_for='.o_notebook',
            run=["document.querySelector(\".o_notebook .nav-link[name='contact_addresses']\").click();",
                 "document.querySelector(\"button[name='action_open_relation_wizard']\").click();",
                 # Typed rather than just opened, so the short filtered list fits in the dialog.
                 "(function () { var input = document.querySelector("
                 "\".modal-content div[name='type_selection_id'] input\"); input.focus();"
                 " input.value = 'Mare'; input.dispatchEvent(new Event('input', {bubbles: true})); })();"],
            wait_after=["button[name='action_open_relation_wizard']",
                        ".modal-content div[name='type_selection_id'] input",
                        '.modal-content .o-autocomplete--dropdown-item'],
        )

    def test_capture_strike(self):
        strikes = self.env['ems.strike'].create([{
            'student_id': self.student.id, 'teacher_id': self.teacher.id,
            'reason_id': self.env.ref('ems.strike_reason_material').id,
            'date': datetime(2026, 3, 2, 9, 15),
            'notes': "No ha portat l'ordinador per tercera vegada.",
        }, {
            'student_id': self.student.id, 'teacher_id': self.teacher.id,
            'reason_id': self.env.ref('ems.strike_reason_behaviour').id,
            'date': datetime(2026, 3, 9, 11, 40), 'kicked_out': True,
        }, {
            'student_id': self.classmate.id, 'teacher_id': self.teacher.id,
            'reason_id': self.env.ref('ems.strike_reason_device_misuse').id,
            'date': datetime(2026, 3, 5, 12, 5),
        }])
        # The native list has no domain (record rules scope it): our own, scoped to the fixtures.
        list_action = self.env['ir.actions.act_window'].create({
            'name': 'Amonestacions', 'res_model': 'ems.strike', 'view_mode': 'list,form',
            'domain': [('id', 'in', strikes.ids)],
        })
        self._capture(
            '/odoo/action-%d' % list_action.id,
            '.o_list_table', 'amonestacions-01-llista.png',
            login='doc_shot_tutor', wait_for='.o_list_renderer .o_data_row + .o_data_row',
        )
        self._capture(
            self._student_url(self.student),
            '.o_action_manager', 'amonestacions-02-boto-fitxa.png',
            login='doc_shot_tutor', wait_for="button[name='action_view_strikes']",
            max_height=240,
        )

    def test_capture_enrollment_proposals(self):
        # A tutor only reaches the proposals during the pre-enrollment period (issue #654).
        open_yearly_period(self.env, 'preenrollment')
        # Next year's group and a template for it, with the subjects it enrolls in.
        self.env['ems.group'].create({
            'course': 2, 'acronym': 'A', 'level_id': self.level.id, 'study_id': self.study.id,
        })
        subjects = self.env['ems.subject'].create([{
            'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, [self.study.id])],
        } for code, acronym, name in (
            ('DOCTUTPRO1', 'DI', "Desenvolupament d'interfícies"),
            ('DOCTUTPRO2', 'PMDM', 'Programació multimèdia i dispositius mòbils'),
            ('DOCTUTPRO3', 'SGE', "Sistemes de gestió empresarial"),
        )])
        template = self.env['sale.order.template'].create({
            'name': 'DAM-2', 'ems_study_id': self.study.id, 'study_year': 2,
            'sale_order_template_line_ids': [(0, 0, {'product_id': subject.product_id.id})
                                             for subject in subjects],
        })
        students = self.student | self.classmate | self.env['res.partner'].browse([
            self._student(name).id for name in ('Pol Exemple Casas', 'Júlia Mostra Font')])
        students.write({'study_id': self.study.id})
        url = '/odoo/action-ems.action_student_group_enrollment'

        # Step 1: select the approved students and click Enrollment proposal.
        self._capture(
            url, '.o_action_manager', 'propostes-01-llista-alumnes.png', login='doc_shot_tutor',
            max_height=300,
            wait_for='.o_data_row + .o_data_row + .o_data_row + .o_data_row',
            click=['.o_data_row:nth-child(1) .o_list_record_selector input',
                   '.o_data_row:nth-child(2) .o_list_record_selector input',
                   '.o_data_row:nth-child(4) .o_list_record_selector input',
                   ".o_list_selection_container .o_ems_actions_toggle"],
            wait_after=['.o_data_row.o_data_row_selected',
                        '.o_data_row.o_data_row_selected + .o_data_row.o_data_row_selected',
                        '.o_list_selection_container .o_ems_actions_toggle',
                        ".o_ems_actions_menu button[name='action_enrollment_proposal']"],
            # (1) is the group in the left panel, as the manual's text says.
            marks=[('.o_search_panel .o_search_panel_category_value:last-child .o_search_panel_label_title', '1', 'right'),
                   (".o_list_selection_container .o_ems_actions_toggle", '2', 'top')],
        )

        # Step 2: the proposal dialog, with the next-course template picked.
        # The same three ticked in step 1 (rows sort by name: Aina, Júlia, Nil, Pol).
        selected = self.classmate | students[2] | students[3]
        wizard_action = self.env['ir.actions.act_window'].create({
            'name': 'Proposta de matrícula', 'res_model': 'ems.enrollment_proposal_wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'active_ids': selected.ids, 'default_template_id': template.id},
        })
        self._capture(
            '/odoo/action-%d' % wizard_action.id, '.modal-content', 'propostes-02-dialeg-plantilla.png',
            login='doc_shot_tutor',
            wait_for=".modal-content .o_field_widget[name='student_ids'] .o_data_row + .o_data_row",
            marks=[(".modal-content div[name='template_id']", '1', 'top'),
                   ("button[name='action_create_enrollments']", '2', 'top')],
        )

        # The pre-enrollments created, as the tutor would have with that dialog.
        self.env['ems.enrollment_proposal_wizard'].with_user(self.tutor_user).with_context(
            active_ids=selected.ids).create({'template_id': template.id}).action_create_enrollments()
        self._capture(
            url, '.o_action_manager', 'propostes-03-llista-alumnes-pre-matricules-creades.png',
            login='doc_shot_tutor', max_height=300,
            wait_for=".o_data_row td[name='ems_current_enrollment_id']",
            marks=[(".o_data_row:nth-child(1) td[name='ems_current_enrollment_id']", '1', 'top')],
        )

        # Adjusting one pre-enrollment: remove (1) and add (2) subjects.
        order = self.env['sale.order'].search([('partner_id', '=', self.classmate.id),
                                               ('sale_order_template_id', '=', template.id)])
        order_action = self.env['ir.actions.act_window'].create({
            'name': 'Matrícula', 'res_model': 'sale.order', 'view_mode': 'form',
            'domain': [('id', '=', order.id)],
        })
        self._capture(
            '/odoo/action-%d/%d' % (order_action.id, order.id), '.o_form_sheet',
            'propostes-04-edicio_matricula.png', login='doc_shot_tutor',
            wait_for=".o_field_widget[name='order_line'] .o_data_row + .o_data_row",
            # EMS's own per-line delete button (views/academic_management/enrollment/enrollment_form.xml).
            marks=[(".o_field_widget[name='order_line'] .o_data_row button[name='unlink']", '1', 'right'),
                   (".o_field_widget[name='order_line'] .o_field_x2many_list_row_add a", '2', 'left')],
        )

    def _board_teachers(self):
        """One teacher per subject of the board's shots, named as a reader would see them."""
        return self.env['hr.employee'].create([{'name': name, 'employee_type': 'teacher'}
                                               for name in ('Marc Roca Exemple', 'Laia Puig Mostra')])

    def test_capture_board_and_work_placement(self):
        # Two subjects with a work-placement (EM) share, graded by outcome in round 1 (open).
        subjects = self.env['ems.subject'].create([{
            'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, [self.study.id])],
        } for code, acronym, name in (('DOCTUTGR1', 'BD', 'Bases de dades'),
                                      ('DOCTUTGR2', 'PRG', 'Programació'))])
        for subject in subjects:
            outcomes = self.env['ems.outcome'].create([{
                'code': '%s_0%dRA' % (subject.code, n), 'acronym': 'RA%d' % n,
                'name': "Resultat d'aprenentatge %d" % n, 'subject_id': subject.id,
            } for n in (1, 2, 3)])
            self.env['ems.planning'].create({
                'study_id': self.study.id, 'subject_id': subject.id,
                'internal_ponderation': 90.0, 'external_ponderation': 10.0,
                'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                         for outcome, weight in zip(outcomes, (40.0, 30.0, 30.0))],
            })
        students = self.student | self.classmate | self.env['res.partner'].browse([
            self._student(name).id for name in ('Pol Exemple Casas', 'Júlia Mostra Font')])
        self.env['ems.enrollment'].create([{
            'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id,
        } for student in students for subject in subjects])
        grades = {'BD': {'RA1': 7, 'RA2': 4}, 'PRG': {'RA1': 8, 'RA2': 6, 'RA3': 5}}
        # The teachers' comments (issue #898: a long one is fitted to the row, whole in a tooltip).
        notes = {'BD': "Ha de repetir la pràctica de consultes SQL del RA2; la resta de lliuraments són correctes "
                       "i la participació a classe és bona. Cal que s'apunti a la recuperació de gener.",
                 'PRG': "Bona evolució."}
        # Issue #1014: who graded each subject shows under its name.
        teachers = self._board_teachers()
        sessions = self.env['ems.grade_subject']
        for subject, teacher in zip(subjects, teachers):
            session = self.env['ems.grade_subject'].create({
                'group_id': self.group.id, 'subject_id': subject.id, 'round': '1',
                'teacher_id': teacher.id,
            })
            session.fill_students()
            sessions |= session
            for line in session.grade_outcome_line_ids:
                score = grades[subject.acronym].get(line.outcome_id.acronym)
                if score is not None:
                    line.write({'score': score, 'is_scored': True})
            session.grade_subject_line_ids.write({'notes': notes[subject.acronym]})

        section = ".o_main_navbar [data-menu-xmlid='ems.menu_grades']"
        # Every shot of the students' view starts from the evaluation list: the group's line is opened.
        open_row = "document.querySelector('.o_data_row td[name=group_id]').click();"
        # --- Evaluation (the tutor's students view) ---
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_web_client', 'JuntaAvaluacio-tutors-01.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]', max_height=360,
            marks=[(section, '1', 'right')],
        )
        # The tutor edits in it from the board on (issue #973).
        write_grade_analysis(sessions)
        sessions.evaluation_id.sudo().write({'state': 'board'})
        start_board(sessions)
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_evaluation', 'JuntaAvaluacio-tutors-02.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_grade_tutor_scroll tbody tr',
            marks=[('.o_grade_evaluation_title', '1', 'left'),
                   ('.o_grade_tutor_count', '2', 'right'),
                   ('.o_grade_tutor_navbtn:last-of-type', '3', 'left'),
                   ('.o_grade_tutor_teachers_toggle', '4', 'right')],
            max_height=420,
        )
        edit = ("(function () { var cell = document.querySelectorAll("
                "'.o_grade_tutor_scroll tbody tr:first-child td.o_grade_matrix_cell')[2];"
                " cell.dispatchEvent(new MouseEvent('dblclick', {bubbles: true})); })();")
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_matrix', 'JuntaAvaluacio-tutors-03.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            run=[open_row, edit], wait_after=['.o_grade_tutor_scroll tbody tr', 'input.o_grade_matrix_input'],
            marks=[('input.o_grade_matrix_input', '1', 'right')],
        )
        sessions.evaluation_id.sudo().write({'state': 'open'})

        # --- Work placement evaluation (EM) ---
        em_url = '/odoo/action-ems.action_em_grading_wizard'
        self._capture(
            em_url, '.o_web_client', 'Posar-Nota-EM-01.png', login='doc_shot_tutor',
            wait_for=".o_field_widget[name='group_id']", max_height=110,
            marks=[(section, '1', 'right')],
        )
        # A tutor picks the group straight away: only the ones they tutor are offered.
        self._capture(
            em_url, '.o_action_manager', 'Posar-Nota-EM-02-Tutor.png', login='doc_shot_tutor',
            wait_for=".o_field_widget[name='group_id'] input", max_height=380,
            click=".o_field_widget[name='group_id'] input", wait_after='.o-autocomplete--dropdown-item',
        )
        # The secretariat first narrows the groups down by study.
        create_role_user(self, 'secretary', 'doc_shot_tutor_sec', lang='ca_ES', name='Secretaria Exemple')
        type_study = ("(function () { var input = document.querySelector(\".o_field_widget[name='study_id'] input\");"
                      " input.focus(); input.value = 'Desenvolupament'; input.dispatchEvent(new Event('input', {bubbles: true})); })();")
        self._capture(
            em_url, '.o_action_manager', 'Posar-Nota-EM-03-AdminoSecretaria.png', login='doc_shot_tutor_sec',
            wait_for=".o_field_widget[name='study_id'] input", max_height=380,
            run=type_study, wait_after='.o-autocomplete--dropdown-item',
        )
        # The matrix of a group.
        matrix_action = self.env['ir.actions.act_window'].create({
            'name': "Avaluació de l'estada a l'empresa (EM)", 'res_model': 'ems.em_grading_wizard',
            'view_mode': 'form', 'target': 'current', 'context': {'default_group_id': self.group.id},
        })
        self._capture(
            '/odoo/action-%d' % matrix_action.id, '.o_form_sheet', 'Posar-Nota-EM-04.png',
            login='doc_shot_tutor', wait_for=".o_field_widget[name='student_line_ids'] tbody tr",
        )

        # --- The data for the board minute in Evaluation (issue #898) ---
        # The 2nd evaluation in the board: the minute exists, with its forecast and "Drops out".
        write_grade_analysis(sessions)
        sessions.sudo().write({'round': '2'})
        sessions.evaluation_id.sudo().write({'state': 'board'})
        # Before the session starts: its button, and everything read only.
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_evaluation', 'JuntaAvaluacio-tutors-05a.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_ems_board_readonly', max_height=260,
        )
        start_board(sessions)
        minute = self.env['ems.minute'].search([('group_id', '=', self.group.id), ('grade_round', '=', '2')])
        minute.board_student_ids.write({
            'decision': 'repeat_risk',
            'comments': "Es dispersa a classe i acumula retards a primera hora. L'equip docent acorda fer-ne "
                        "un seguiment setmanal des de tutoria.",
            'family_comment': "Cal reforçar l'estudi de Bases de dades per recuperar el RA2. A Programació va molt bé.",
        })
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_tutor_board', 'JuntaAvaluacio-tutors-04.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_grade_tutor_board select',
            marks=[('.o_grade_tutor_board_summary', '1', 'right'),
                   ('.o_grade_tutor_board_marks', '2', 'right'),
                   ("label[for='o_grade_tutor_board_comments']", '3', 'text-right'),
                   ("label[for='o_grade_tutor_board_family']", '4', 'text-right')],
        )

        # --- The steps of the board (issue #949): the session being held, by student and group ---
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_evaluation', 'JuntaAvaluacio-tutors-05.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_ems_board_seen', max_height=260,
        )
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_evaluation', 'JuntaAvaluacio-tutors-06.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            run=[open_row, "document.querySelector('.o_ems_board_mode_group').click();"],
            wait_after=['.o_ems_board_stepper', '.o_grade_evaluation_group .o_form_view'], max_height=650,
        )
        # The 3rd evaluation: the outcomes read again and the enrollment proposal, from the view.
        sessions.evaluation_id.sudo().write({'state': 'open'})
        sessions.sudo().write({'round': '3'})
        sessions.evaluation_id.sudo().write({'state': 'board'})
        start_board(sessions)
        self.env['ems.minute'].search(
            [('group_id', '=', self.group.id), ('grade_round', '=', '3')]).board_student_ids.write({'decision': 'repeat'})
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_tutor_board', 'JuntaAvaluacio-tutors-07.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_grade_tutor_propose',
        )

    def test_capture_board_reinforcement_subject(self):
        """Issue #989: from the board on, the subject taken in a reinforcement group is among the student's."""
        own, reinforced = self.env['ems.subject'].create([{
            'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, [self.study.id])],
        } for code, acronym, name in (('DOCTUTRF1', 'PRG', 'Programació'), ('DOCTUTRF2', 'MAT', 'Matemàtiques'))])
        for subject in own | reinforced:
            outcomes = self.env['ems.outcome'].create([{
                'code': '%s_0%dRA' % (subject.code, n), 'acronym': 'RA%d' % n,
                'name': "Resultat d'aprenentatge %d" % n, 'subject_id': subject.id} for n in (1, 2)])
            self.env['ems.planning'].create({
                'study_id': self.study.id, 'subject_id': subject.id,
                'internal_ponderation': 100.0, 'external_ponderation': 0.0,
                'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 50.0}) for outcome in outcomes]})
        reinforcement = self.env['ems.group'].create({
            'name': 'Reforç de matemàtiques', 'group_type': 'reinforcement', 'acronym': 'RFM',
            'parent_group_ids': [(4, self.group.id)]})
        self.student.main_group_id = self.group
        sessions = self.env['ems.grade_subject']
        for group, subject, scores, teacher in zip((self.group, reinforcement), (own, reinforced), ((8, 7), (4, 6)),
                                                   self._board_teachers()):
            self.env['ems.enrollment'].create({'student_id': self.student.id, 'group_id': group.id, 'subject_id': subject.id})
            session = self.env['ems.grade_subject'].create({
                'group_id': group.id, 'subject_id': subject.id, 'round': '1', 'teacher_id': teacher.id})
            session.fill_students()
            for line, score in zip(session.grade_outcome_line_ids.sorted('id'), scores):
                line.write({'score': score, 'is_scored': True})
            sessions |= session
        write_grade_analysis(sessions)
        sessions.evaluation_id.sudo().write({'state': 'board'})
        start_board(sessions)
        self._capture(
            '/odoo/action-ems.action_grade_evaluation_list', '.o_grade_tutor_scroll', 'JuntaAvaluacio-tutors-08.png',
            login='doc_shot_tutor', wait_for='.o_data_row td[name=group_id]',
            click='.o_data_row td[name=group_id]', wait_after='.o_grade_tutor_scroll tbody tr',
        )

    def test_capture_portal_access(self):
        # Each tutee has a family member with an e-mail, so the dialog has recipients to preview.
        for student, (name, email) in zip(self.student | self.classmate,
                                          (('Marta Serra Vila', 'marta.serra@example.com'),
                                           ('Jordi Puig Soler', 'jordi.puig@example.com'))):
            family = self.env['res.partner'].create({'name': name, 'contact_type': 'family', 'email': email})
            self.env['res.partner.relation'].create({
                'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_mother').id,
                'right_partner_id': student.id,
            })
        self.env.flush_all()
        tutees = self.student | self.classmate
        # The native Students screen, scoped to the tutees for this (rolled-back) test.
        self.env.ref('ems.action_student_kanban').domain = str([('id', 'in', tutees.ids)])
        tag_portal = ("(function () { var el = Array.from(document.querySelectorAll('.o-dropdown--menu .dropdown-item'))"
                      ".find(function (e) { return e.textContent.indexOf('portal') !== -1; });"
                      " if (el) { el.id = 'ems-mark-portal'; } })();")
        self._capture(
            '/odoo/action-ems.action_student_kanban?view_type=list', '.o_action_manager',
            'tutor-accesalportal0.png', login='doc_shot_tutor', wait_for='.o_data_row + .o_data_row',
            max_height=420,
            run=["document.querySelector('thead .o_list_record_selector input').click();",
                 "document.querySelector('.o_control_panel .o_cp_action_menus button:has(.fa-cog)').click();",
                 tag_portal],
            wait_after=['.o_data_row.o_data_row_selected + .o_data_row.o_data_row_selected',
                        '.o-dropdown--menu .dropdown-item', '#ems-mark-portal'],
            marks=[('.o_search_panel .o_search_panel_category_value:last-child .o_search_panel_label_title', '1', 'right'),
                   ('thead .o_list_record_selector', '2', 'right'),
                   ('#ems-mark-portal', '3', 'right')],
        )
        wizard_action = self.env['ir.actions.act_window'].create({
            'name': 'Accés al portal', 'res_model': 'ems.portal.access.wizard', 'view_mode': 'form',
            'target': 'new', 'context': {'active_ids': tutees.ids, 'active_model': 'res.partner'},
        })
        self._capture(
            '/odoo/action-%d' % wizard_action.id, '.modal-content', 'tutor-accesalportal1.png',
            login='doc_shot_tutor', wait_for=".modal-content .o_field_widget[name='line_ids'] .o_data_row",
            marks=[(".modal-content div[name='mode']", '1', 'text-right'),
                   (".modal-content button[name='action_apply']", '2', 'top')],
        )

    def test_capture_contact_data_requests(self):
        """contact-data-requests (issue #507): the menu, the send assistant, the follow-up list and
        an answer to review, as the group's tutor - all on three invented students; and (issue #540)
        the answer's new photo, compared with the one on file and zoomed on hover."""
        course = self.env['res.partner']._ems_running_course() \
            or self.env['ems.course'].create({'start': 2096, 'end': 2097, 'is_current': True})
        mother, father = self.env.ref('ems.relation_type_mother'), self.env.ref('ems.relation_type_father')
        minor_age = date.today() - relativedelta(years=15)
        bruna = self._student('Bruna Prova Vidal', email='bruna.prova@example.com',
                              street="Carrer de l'Exemple 3", zip='08921', city='Santa Coloma de Gramenet',
                              document_id=valid_dni(10000102))
        pupils = self.student | self.classmate | bruna
        pupils.write({'birth_date': minor_age})
        # The assistant asks the students enrolled in the group's course.
        self.env['sale.order'].create([{
            'partner_id': pupil.id, 'ems_study_id': self.study.id, 'ems_course_id': course.id,
        } for pupil in pupils])
        mothers = []
        for pupil, (firstname, lastname, mobile) in zip(pupils, (
                ('Marta', 'Serra Puig', '+34 600 000 011'),
                ('Núria', 'Puig Ribas', '+34 600 000 012'),
                ('Anna', 'Vidal Soler', '+34 600 000 013'))):
            contact = self.env['res.partner'].create({
                'firstname': firstname, 'lastname': lastname, 'contact_type': 'family', 'mobile': mobile,
                'email': '%s.%s@example.com' % (firstname.lower().replace('ú', 'u'), lastname.split()[0].lower()),
            })
            self.env['res.partner.relation'].create({
                'left_partner_id': contact.id, 'type_id': mother.id, 'right_partner_id': pupil.id})
            mothers.append(contact)
        self.env.flush_all()
        login = 'doc_shot_tutor'

        # The assistant on the tutor's group, before anything is sent: what is missing and who is emailed.
        wizard_action = self.env['ir.actions.act_window'].create({
            'name': 'Sol·licita dades de contacte', 'res_model': 'ems.contact.data.request.send.wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_target': 'scope', 'default_group_ids': [(6, 0, self.group.ids)],
                        'default_course_id': course.id, 'default_only_incomplete': False},
        })
        # Opening the form builds no preview: ticking "only incomplete" (its default) does.
        only_incomplete = ".modal-content div[name='only_incomplete'] input"
        self._capture(
            '/odoo/action-%d' % wizard_action.id, '.modal-content', 'dades-contacte-02-assistent.png',
            login=login, wait_for=only_incomplete, click=only_incomplete,
            wait_after=".modal-content div[name='line_ids'] .o_data_row",
        )

        # One request of every state: still waiting, answered (a new address and document, a new
        # mobile for the mother, and a father added) and confirmed as it was.
        # Sent in Catalan, as this centre's tutor would: what was missing is stored in the sender's language.
        Request = self.env['ems.contact.data.request'].with_context(lang='ca_ES')
        now = datetime.now()
        pending = Request._ems_open_for(self.student, course)
        pending._ems_mark_sent()
        answered = Request._ems_open_for(self.classmate, course)
        answered._ems_mark_sent()
        data = self.classmate._ems_contact_data()
        data['student'].update(street="Carrer de l'Exemple 12", zip='08921', city='Santa Coloma de Gramenet',
                               document_id=valid_dni(10000101))
        data['family'][0]['mobile'] = '+34 600 000 112'
        # And a new photo (issue #540). Both are drawings of an invented student, never a real face.
        self.classmate.image_1920 = base64.b64encode(draw_invented_student_photo('on_file'))
        data['photo'] = Request._ems_photo_from_upload(draw_invented_student_photo('new'))[0]
        data['family'].append({
            'key': 'n0', 'id': False, 'remove': False, 'relation_type_id': father.id, 'firstname': 'Jordi',
            'lastname': 'Mostra Ribas', 'mobile': '+34 600 000 113', 'email': 'jordi.mostra@example.com'})
        # The mother answered from her own portal account. Creating the user re-splits her name.
        mother_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': mothers[1].name, 'login': 'doc_shot_mother_aina', 'password': 'doc_shot_mother_aina',
            'lang': 'ca_ES', 'partner_id': mothers[1].id,
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        mothers[1].write({'firstname': 'Núria', 'lastname': 'Puig Ribas'})
        answered.with_user(mother_user).sudo()._ems_submit(data)
        confirmed = Request._ems_open_for(bruna, course)
        confirmed._ems_mark_sent()
        confirmed._ems_submit(bruna._ems_contact_data())
        # Spread over the last days, so the list and the form read like a real follow-up.
        pending.write({'sent_date': now - relativedelta(days=8)})
        answered.write({'sent_date': now - relativedelta(days=3), 'submitted_date': now - relativedelta(days=1)})
        confirmed.write({'sent_date': now - relativedelta(days=5), 'submitted_date': now - relativedelta(days=4)})

        # The real follow-up action, scoped to these students for this (rolled-back) test.
        self.env.ref('ems.action_ems_contact_data_request').domain = str([('student_id', 'in', pupils.ids)])
        action_url = '/odoo/action-ems.action_ems_contact_data_request'
        students_section = ".o_menu_sections button[data-menu-xmlid='ems.menu_students_root']"
        student_data = ".o-dropdown--menu .dropdown-item[data-menu-xmlid='ems.menu_contact_data_requests']"
        self._capture(
            # Opened once the list has loaded: the navbar redraws then, and would close the dropdown.
            action_url, '.o_web_client', 'dades-contacte-01-menu.png', login=login,
            wait_for='.o_list_renderer .o_data_row', max_height=230, beyond_viewport=False,
            click='mouse:' + students_section, wait_after=student_data,
            marks=[(students_section, '1', 'top'), (student_data, '2', 'text-right')],
        )
        self._capture(
            action_url, '.o_action_manager', 'dades-contacte-03-seguiment.png', login=login,
            wait_for='.o_list_renderer .o_data_row + .o_data_row + .o_data_row',
        )
        self._capture(
            '%s/%d' % (action_url, answered.id), '.o_form_view', 'dades-contacte-04-revisio.png',
            login=login, wait_for='.o_form_view .o_statusbar_status',
            marks=[(".o_form_statusbar button[name='action_approve']", '1', 'top'),
                   (".o_form_statusbar button[name='action_open_reject_wizard']", '2', 'top')],
        )
        # The photo change opened: both photos side by side.
        photo_cell = "div[name='line_ids'] .o_data_row div[name='new_image'] img"
        self._capture(
            '%s/%d' % (action_url, answered.id), '.o_dialog .modal-content', 'dades-contacte-06-foto.png',
            login=login, wait_for=photo_cell, click=photo_cell, wait_after='.o_dialog .o_ems_photo_compare img',
        )
        # Hovering a photo shows it bigger (the image widget's zoom): the mouse is not needed, the
        # tooltip service reacts to the mouseenter event itself.
        self._capture(
            '%s/%d' % (action_url, answered.id), '#ems-clip', 'dades-contacte-05-foto-ampliada.png',
            login=login, wait_for=photo_cell,
            run=["document.querySelector(%s).dispatchEvent(new MouseEvent('mouseenter', {bubbles: false}))"
                 % json.dumps(photo_cell),
                 self._union_clip_js(["div[name='line_ids'] .o_data_row:last-child", '.o_image_zoom'])],
            wait_after=['.o_image_zoom img', '#ems-clip'], beyond_viewport=False,
        )
