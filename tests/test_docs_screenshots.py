# -*- coding: utf-8 -*-
"""Regenerates the screenshots used by the Administrator/tutor/family/secretary user manuals.

Tagged '-standard' on purpose (see the NOTE below the imports) so `./test.sh` (no args) and the
CI shards never run it. Run it by hand when a documented screen changes its look:

    sudo -u odoo bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshots' --stop-after-init -c /etc/odoo/odoo.conf"

It writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR) and they are
then copied into docs/assets/ by hand - the test process runs as the `odoo` user, which has
no write access to the repository.

Why a test and not a standalone script: every screenshot needs a logged-in browser against a
database holding the right records, and an HttpCase already provides exactly that. Crucially,
its fixtures live in a transaction that is rolled back, so the screenshots show made-up
people and nothing from this box's real data - which is what makes them publishable at all
(see CLAUDE.md, "Screenshots must never expose real personal data"). Each shot is clipped to
one element for the same reason, plus it is what makes the image readable in a manual.

The actual `_capture()`/`_trim()`/`_appear_code()` machinery lives in
`tests.common.DocsScreenshotMixin` - shared with the other per-role screenshot files (e.g.
`test_docs_screenshots_head_of_studies.py`) once a second one needed the exact same methods.
"""
import base64
import json
from datetime import date, datetime

from dateutil.relativedelta import relativedelta

from odoo.tests.common import HttpCase, tagged

from .test_convalidation import (ask_for_documents, close_convalidation_period, open_convalidation_period,
                                 set_convalidation_period)
from .common import (
    DocsScreenshotMixin, cancel_google_account_creation, create_level_study_group, create_role_employee,
    create_role_user, mock_outgoing_email, next_student_id,
)


# NOTE: '-standard' is required, not just historical - it is the ONLY thing keeping this class
# out of the full, unscoped './test.sh' run. The "fast" shard's own --test-tags expression
# (scripts/testing/compute_test_shards.py) is built as '/ems,-/ems:TourClassA,...' - a bare
# '/ems' selector with no explicit tag component implicitly requires the 'standard' tag (Odoo's
# own TagsSelector, odoo/tests/tag_selector.py: "including /module:class.method implicitly
# requires 'standard'"), and this file isn't a '*_tour.py' file so the tour-class exclusion list
# never catches it either. Confirmed empirically 2026-09-16: dropping '-standard' here to make
# the plain './test.sh ClassName' shorthand work (which needs that SAME 'standard' tag) would
# silently pull real-browser screenshot regeneration into every normal full-suite run instead -
# the opposite of what this file needs. Keep '-standard', and use the explicit
# '*/ems:ClassName' raw invocation above instead (see feedback_screenshot_self_verify_use_
# chromebrowser_pattern in project memory for the general gotcha).
@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshots(DocsScreenshotMixin, HttpCase):
    # The invented school day the tutors' justification manual is shot on.
    JUSTIFIED_DAY = date(2026, 3, 2)

    # A tour preparing a shot ends on a filled-in, unsaved form on purpose - that is the state
    # being photographed. Odoo's own switch for it (ChromeBrowser._handle_console skips its
    # end-of-tour dirty-form check when the test case sets this).
    allow_end_on_form = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Catalan: the manuals are read at this centre in Catalan first, so every screen is shot in
        # it - users in ca_ES, and the invented data written in Catalan too.
        cls.secretary = create_role_user(cls, 'secretary', 'doc_shot_secretary', lang='ca_ES',
                                         name='Secretaria', email='secretaria@example.com')
        create_role_employee(cls, cls.secretary, employee_type='asp', name='0000 Secretaria')

        Course = cls.env['ems.course']
        cls.course = Course.search([('is_current', '=', True)], limit=1) \
            or Course.create({'start': 2096, 'end': 2097, 'is_current': True})
        cls.level, cls.study, cls.group = create_level_study_group(cls, 'DOC', level={
            'name': 'Formació professional',
        }, study={
            'code': 'DOC001', 'acronym': 'DAM', 'name': "Desenvolupament d'aplicacions multiplataforma",
        }, group={'acronym': 'A', 'course': 1})
        cls.subject = cls.env['ems.subject'].create({
            'code': 'DOCSUB', 'acronym': 'DSB', 'name': 'Bases de dades',
            'study_ids': [(6, 0, [cls.study.id])],
        })
        # Invented people, on an invented group: these end up in a published manual.
        cls.students = cls.env['res.partner']
        for name in ('Marina Exemple', 'Pau Mostra', 'Nerea Prova'):
            cls.students |= cls._student(name)
        # Pau's screenshot shows the "Create Google account" entry, hidden while the automatic
        # creation queued at seeding lasts (#582): that job never runs in a test anyway.
        cancel_google_account_creation(cls.students[1])

        # A tutor of that same invented group, for the tutors' manual.
        cls.tutor = create_role_user(cls, 'tutor', 'doc_shot_tutor', lang='ca_ES',
                                     name='Tutor de grup', email='tutor@example.com')
        cls.group.tutor_id = create_role_employee(cls, cls.tutor, name='0000 Tutor de grup')

        cls.template = cls.env['ems.authorization.template'].create({
            'name': 'Visita al museu (novembre)',
            'apply_on_enrollment': False, 'sendable_during_course': True,
            'legal_text': "<p>Autoritzo {{student_name}}, matriculat/da a {{study_name}} el curs "
                          "{{academic_year}}, a participar en la visita al museu.</p>",
            'field_ids': [(0, 0, {'label': "Telèfon d'emergència", 'field_type': 'char',
                                  'placeholder': 'p. ex. 600 123 456'})],
        })
        # One already answered and one still pending, so the follow-up list shows both states.
        cls.env['ems.authorization'].create([{
            'partner_id': student.id, 'course_id': cls.course.id, 'template_id': cls.template.id,
        } for student in cls.students])
        answered = cls.env['ems.authorization'].search([
            ('template_id', '=', cls.template.id), ('partner_id', '=', cls.students[1].id)])
        answered.write({'status': 'yes', 'signed_document': base64.b64encode(b'%PDF-1.4 x'),
                        'signed_document_name': 'Cert_visita_museu.pdf'})

        # Not sent to anybody yet, so the assistant's preview has something to show.
        cls.pending_template = cls.env['ems.authorization.template'].create({
            'name': 'Activitat de piscina (2n trimestre)',
            'apply_on_enrollment': False, 'sendable_during_course': True,
            'legal_text': "<p>Autoritzo {{student_name}} a participar en l'activitat.</p>",
        })

        # The portal shot needs a student who can log in and who has one authorization to
        # answer, on top of a confirmed enrollment.
        cls.portal_student = cls._student('Alex Exemple')
        cls.portal_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Alex Exemple', 'login': 'doc_shot_portal', 'password': 'doc_shot_portal',
            'lang': 'ca_ES', 'partner_id': cls.portal_student.id,
            'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        cls.env['ems.authorization'].create({
            'partner_id': cls.portal_student.id, 'course_id': cls.course.id,
            'template_id': cls.template.id,
        })

        # Actions of their own, scoped to these fixtures: it is what guarantees no real record
        # can appear in the shot, rather than trusting a crop.
        cls.list_action = cls.env['ir.actions.act_window'].create({
            'name': 'Seguiment',
            'res_model': 'ems.authorization',
            'view_mode': 'list,form',
            'search_view_id': cls.env.ref('ems.view_ems_authorization_search').id,
            'domain': [('template_id', '=', cls.template.id)],
        })
        # Opened on groups with the authorization preloaded, the way a form's own "Send to Students"
        # button opens it; the tour (ems_doc_shot_tutor_send) only types and picks the group.
        cls.tutor_wizard_action = cls.env['ir.actions.act_window'].create({
            'name': 'Enviar autoritzacions',
            'res_model': 'ems.authorization.send.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_target': 'scope',
                'default_template_ids': [(6, 0, cls.pending_template.ids)],
            },
        })
        cls.wizard_action = cls.env['ir.actions.act_window'].create({
            'name': 'Enviar autoritzacions',
            'res_model': 'ems.authorization.send.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_target': 'students',
                'default_student_ids': [(6, 0, cls.students[:1].ids)],
                'default_template_ids': [(6, 0, cls.pending_template.ids)],
            },
        })

        cls._setup_justifications()
        cls._setup_google_credentials()

    @classmethod
    def _setup_justifications(cls):
        """Two classes of the invented group on JUSTIFIED_DAY - one taught by the tutor, one by a
        colleague - with every student absent, and a justification already saved for Pau."""
        # Marking a line as a miss queues family notifications.
        mock_outgoing_email(cls)
        colleague = cls.env['hr.employee'].create({'name': 'Laia Docent', 'employee_type': 'teacher'})
        space = cls.env['ems.space'].create({
            'code': 'DOC-A', 'name': 'Aula 21',
            'space_type_id': cls.env.ref('ems.space_type_classroom').id,
            'work_location_id': cls.env.ref('ems.work_location_main').id,
        })
        miss = cls.env.ref('ems.attendance_status_miss')
        for teacher, start_time in ((cls.group.tutor_id, 9.0), (colleague, 11.0)):
            template = cls.env['ems.attendance_template'].create({
                'teacher_ids': [(6, 0, teacher.ids)], 'study_ids': [(6, 0, cls.study.ids)],
                'subject_id': cls.subject.id, 'group_ids': [(6, 0, cls.group.ids)],
                'start_date': date(2020, 1, 1), 'end_date': date(2099, 12, 31),
            })
            schedule = cls.env['ems.attendance_schedule'].create({
                'attendance_template_id': template.id, 'weekday': str(cls.JUSTIFIED_DAY.weekday()),
                'start_time': start_time, 'end_time': start_time + 1, 'space_id': space.id,
                'student_ids': [(6, 0, cls.students.ids)],
            })
            session = cls.env['ems.attendance_session_header'].create({
                'attendance_schedule_id': schedule.id, 'date': cls.JUSTIFIED_DAY,
                'mode': 'scheduled', 'session_teacher_id': teacher.id,
            })
            for line in session.attendance_session_line_ids:
                line.status_id = miss

        pau = cls.students[1]
        cls.justification = cls.env['ems.attendance_justification'].create({
            'teacher_id': cls.group.tutor_id.id, 'student_ids': [(6, 0, pau.ids)],
            'start_date': datetime(2026, 3, 2, 7, 0), 'end_date': datetime(2026, 3, 2, 13, 0),
            'attendance_session_line_ids': [(6, 0, cls.env['ems.attendance_session_line'].search([
                ('student_id', '=', pau.id), ('date', '=', cls.JUSTIFIED_DAY)]).ids)],
            'reason_id': cls.env.ref('ems.attendance_justification_reason_health').id,
        })
        cls.justification.attachment_ids = cls.env['ir.attachment'].create({
            'name': 'Justificant_metge.pdf', 'datas': base64.b64encode(b'%PDF-1.4 x'),
            'res_model': 'ems.attendance_justification', 'res_id': cls.justification.id,
        })
        cls.justification_action = cls.env['ir.actions.act_window'].create({
            'name': 'Justificants', 'res_model': 'ems.attendance_justification',
            'view_mode': 'list,form', 'domain': [('student_ids', 'in', cls.students.ids)],
        })

    @classmethod
    def _setup_google_credentials(cls):
        """A credentials PDF for every invented student (plus a DNI the tutor must not see), and a
        students list scoped to them, for the tutors' Google credentials manual."""
        cls.env['ems.student.document'].create([{
            'partner_id': student.id, 'doc_type': 'google_credentials', 'status': 'approved',
            'doc_file': base64.b64encode(b'%PDF-1.4 x'),
            'doc_file_name': f'Credencials_Google_{student.student_id}.pdf',
        } for student in cls.students] + [{
            'partner_id': cls.students[0].id, 'doc_type': 'dni', 'status': 'approved',
        }])
        # An active Google account, so the TAC team gets the reset button on Marina's form.
        cls.students[0].student_email = 'marina.exemple@example.com'
        cls.tac = create_role_user(cls, 'tac', 'doc_shot_tac', lang='ca_ES',
                                   name='Coordinació TAC', email='tac@example.com')
        cls.student_list_action = cls.env['ir.actions.act_window'].create({
            'name': 'Estudiants', 'res_model': 'res.partner', 'view_mode': 'list,form',
            'domain': [('id', 'in', cls.students.ids)],
        })

    @classmethod
    def _student(cls, name):
        student = cls.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
            'email': '%s@example.com' % name.split()[0].lower(),
            'birth_date': date.today() - relativedelta(years=19),
        })
        order = cls.env['sale.order'].create({
            'partner_id': student.id, 'ems_study_id': cls.study.id,
            'ems_course_id': cls.course.id,
            'order_line': [(0, 0, {'product_id': cls.subject.product_id.id})],
        })
        order.action_confirm()
        return student

    def test_capture_manual_screenshots(self):
        self._capture(
            '/odoo/action-ems.action_ems_authorization_template/%d' % self.template.id,
            '.o_form_sheet', 'authorizations-template-form.png',
            login='doc_shot_secretary',
            wait_for=".o_form_sheet div[name='sendable_during_course']",
        )
        self._capture(
            '/odoo/action-%d' % self.list_action.id,
            '.o_content', 'authorizations-list.png',
            login='doc_shot_secretary',
            wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-%d' % self.wizard_action.id,
            '.modal-content', 'authorizations-send-wizard.png',
            login='doc_shot_secretary',
            wait_for=".modal-content div[name='target'] input[data-value='students']",
            click=".modal-content div[name='target'] input[data-value='students']",
            wait_after=".modal-content div[name='line_ids'] .o_data_row",
        )
        self._capture(
            '/odoo/action-%d' % self.tutor_wizard_action.id,
            '.modal-content', 'authorizations-tutor-send.png',
            login='doc_shot_tutor',
            tour='ems_doc_shot_tutor_send',
        )
        self._capture(
            '/my/gestion-matriculas', '#portal_authorizations',
            'authorizations-portal.png',
            login='doc_shot_portal',
            wait_for='#portal_authorizations .ems-auth-answer',
        )

    def test_capture_tutor_justification_screenshots(self):
        self._capture(
            '/odoo/action-%d' % self.justification_action.id,
            '.o_content', 'justificants-01-llista.png',
            login='doc_shot_tutor',
            wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-%d/new' % self.justification_action.id,
            '.o_form_sheet', 'justificants-02-nou.png',
            login='doc_shot_tutor',
            tour='ems_doc_shot_tutor_justification',
        )
        # Fourth tab of the notebook: Students, Affected sessions, Affected teachers, Attached files, Notes.
        self._capture(
            '/odoo/action-%d/%d' % (self.justification_action.id, self.justification.id),
            '.o_form_sheet', 'justificants-03-adjunts.png',
            login='doc_shot_tutor',
            wait_for='.o_form_sheet .o_notebook',
            click='.o_notebook .nav-item:nth-child(4) .nav-link',
            wait_after=".o_field_widget[name='attachment_ids'] .o_ems_attachment",
        )

    def test_capture_tutor_google_credentials_screenshots(self):
        self._capture(
            '/odoo/action-%d/%d' % (self.student_list_action.id, self.students[0].id),
            '.o_notebook', 'credencials-google-01-documentacio.png',
            login='doc_shot_tutor',
            wait_for=".o_notebook .nav-link[name='secretary']",
            click=".o_notebook .nav-link[name='secretary']",
            wait_after=".o_field_widget[name='document_ids'] .o_data_row a",
        )
        # The Actions dropdown is an overlay outside the list's own container, hence the body.
        self._capture(
            '/odoo/action-%d' % self.student_list_action.id,
            'body', 'credencials-google-02-accions.png',
            login='doc_shot_tutor',
            tour='ems_doc_shot_tutor_google_credentials',
            max_height=380,
        )
        # The form's Actions dropdown, open. Its menu is an overlay outside the form, hence the
        # body; beyond_viewport=False because the dropdown closes when Chrome resizes the page.
        # Written to the same folder; this one goes to docs/assets/admin/.
        self._capture(
            '/odoo/action-%d/%d' % (self.student_list_action.id, self.students[0].id),
            'body', 'compte-google-alumne-capcalera.png',
            login='doc_shot_tac',
            wait_for='.o_form_statusbar .o_ems_actions_toggle',
            click='.o_form_statusbar .o_ems_actions_toggle',
            wait_after=".o_ems_actions_menu button[name='action_reset_google_password']",
            max_height=420, beyond_viewport=False,
        )
        # The same dropdown seen by the group's tutor: the reset, but no account lifecycle (#490).
        self._capture(
            '/odoo/action-%d/%d' % (self.student_list_action.id, self.students[0].id),
            'body', 'credencials-google-03-restablir.png',
            login='doc_shot_tutor',
            wait_for='.o_form_statusbar .o_ems_actions_toggle',
            click='.o_form_statusbar .o_ems_actions_toggle',
            wait_after=".o_ems_actions_menu button[name='action_reset_google_password']",
            max_height=420, beyond_viewport=False,
        )
        # Pau has no Google account yet: the tutor gets the create entry instead (#513).
        self._capture(
            '/odoo/action-%d/%d' % (self.student_list_action.id, self.students[1].id),
            'body', 'credencials-google-04-crear.png',
            login='doc_shot_tutor',
            wait_for='.o_form_statusbar .o_ems_actions_toggle',
            click='.o_form_statusbar .o_ems_actions_toggle',
            wait_after=".o_ems_actions_menu button[name='action_create_google_account']",
            max_height=420, beyond_viewport=False,
        )

    def _capture_document_verification(self, request):
        """Issue #1080: the Head of Studies asks for several documents, the secretariat records the
        result of each original, and the Head of Studies reads what could not be verified."""
        lines = (('previous_centre', False, True), ('language', "B2 o superior", True), ('syllabus', False, False))
        dialog = self.env['ir.actions.act_window'].create({
            'name': 'Demanar documentació', 'res_model': 'ems.convalidation.info_wizard',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_convalidation_id': request.id, 'default_line_ids': [(0, 0, {
                'reason_id': self.env.ref(f'ems.convalidation_info_reason_{name}').id, 'details': details,
                'requires_verification': verified}) for name, details, verified in lines]},
        })
        url = '/odoo/action-ems.action_convalidation/%d' % request.id
        tab = ".o_notebook .nav-link[name='documents']"
        manage = ".o_field_widget[name='document_ids'] button[name='action_open_verification']"
        self._capture(
            url, '.modal-content', 'convalidations-request-documentation.png',
            login='doc_shot_hos', wait_for=tab,
            run='odoo.__WOWL_DEBUG__.root.env.services.action.doAction(%d)' % dialog.id,
            wait_after=".modal .o_field_widget[name='line_ids'] .o_data_row:nth-child(3)",
        )
        certificate, language, _syllabus = ask_for_documents(self.env, request, *lines)
        # Goes to docs/assets/secretary/, like the next one.
        self._capture(
            url, '.o_form_sheet_bg', 'convalidations-verify.png',
            login='doc_shot_secretary', wait_for=tab, click=tab, wait_after=manage,
            max_height=900, viewport_width=1700,
        )
        self._capture(
            url, '.modal-content', 'convalidations-verify-document.png',
            login='doc_shot_secretary', wait_for=tab,
            run=['document.querySelector("%s").click()' % selector for selector in (tab, manage)],
            wait_after=[manage, ".modal .o_field_widget[name='attachment_ids']"],
        )
        scan = self.env['ir.attachment'].with_user(self.secretary).create({
            'name': 'Certificat_notes_original.pdf', 'raw': b'%PDF-1.4 x',
            'res_model': 'ems.convalidation.verification_wizard'})
        certificate.with_user(self.secretary)._ems_set_verification('verified', scan, False)
        language.with_user(self.secretary)._ems_set_verification(
            'not_verified', self.env['ir.attachment'], "El títol presentat és una fotocòpia sense segell.")
        request.with_context(lang='ca_ES').action_documentation_received()
        self._capture(
            url, '.o_form_sheet_bg', 'convalidations-unverified.png',
            login='doc_shot_hos', wait_for=tab, click=tab,
            wait_after=".o_field_widget[name='document_ids'] .o_data_row",
            max_height=1000, viewport_width=1700,
        )

    def test_capture_convalidation_screenshots(self):
        """Issues #276 and #529 - every step of the convalidation circuit: the Head of Studies'
        list and review form, a request at the Ministry, the Director's proposal and the
        resolution it issues, the secretariat's registration, the portal page and the settings."""
        self.level.allows_convalidation = True
        subjects = self.subject | self.env['ems.subject'].create([{
            'code': code, 'acronym': acronym, 'name': name, 'study_ids': [(6, 0, self.study.ids)],
        } for code, acronym, name in (
            ('DOCSUB2', 'DSP', 'Programació'),
            ('DOCSUB3', 'DSI', 'Sistemes informàtics'),
            ('DOCSUB4', 'DFO', 'Formació i orientació laboral'),
        )])
        # Issue #1079: one with a work placement, which its convalidation leaves pending.
        em_subject = self.env['ems.subject'].create({
            'code': 'DOCSUB6', 'acronym': 'DED', 'name': 'Entorns de desenvolupament',
            'study_ids': [(6, 0, self.study.ids)]})
        outcomes = self.env['ems.outcome'].create([{
            'code': f'DOCSUB6_0{number}RA', 'acronym': f'RA{number}', 'name': name, 'subject_id': em_subject.id,
        } for number, name in enumerate((
            "Reconeix els elements que intervenen en el desenvolupament d'un programa",
            "Avalua entorns integrats de desenvolupament",
            "Verifica el funcionament de programes"), 1)])
        self.env['ems.planning'].create({
            'study_id': self.study.id, 'subject_id': em_subject.id, 'course_id': self.course.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': weight})
                                     for outcome, weight in zip(outcomes, (30.0, 30.0, 40.0))]})
        head_of_studies = create_role_user(self, 'head_of_studies', 'doc_shot_hos', lang='ca_ES',
                                           name="Cap d'estudis", email='capestudis@example.com')
        create_role_employee(self, head_of_studies, name="0000 Cap d'estudis")
        director = create_role_user(self, 'director', 'doc_shot_director', lang='ca_ES',
                                    name='Directora Exemple', email='directora@example.com')
        create_role_employee(self, director, name='Directora Exemple')
        # The positions the tasks go to and whose holder signs the resolution, held by these
        # invented people rather than whoever holds them in the database (roles are
        # hierarchy-managed; written through the sync's own context, as tests/test_absence.py does).
        for role, user in (('ems.role_dhos', head_of_studies), ('ems.role_director', director)):
            self.env.ref(role).sudo().with_context(ems_syncing_roles=True).write(
                {'employee_ids': [(6, 0, user.employee_ids.ids)]})

        def new_request(student, subject_set, **vals):
            # Only what the student is enrolled in can be requested (issue #1035).
            # The fixture students have a confirmed enrollment order, which is what says what they take.
            order = self.env['sale.order'].search([('partner_id', '=', student.id)], limit=1)
            missing = subject_set.product_id - order.order_line.product_id
            order.write({'order_line': [(0, 0, {'product_id': product.id}) for product in missing]})
            return self.env['ems.convalidation'].create({
                'student_id': student.id, 'requester_id': student.id,
                'study_id': self.study.id, 'course_id': self.course.id, 'basis': 'prior_studies',
                'prior_studies_origin': 'elsewhere',
                'line_ids': [(0, 0, {'subject_id': subject.id}) for subject in subject_set],
                **vals,
            })

        def decide(request):
            request.line_ids[0].sudo().write({'state': 'granted', 'grade': 8})
            request.line_ids[1:].sudo().write({
                'state': 'rejected',
                'rejection_reason_id': self.env.ref('ems.convalidation_rejection_reason_contents').id})

        def set_grade_types(request):
            for line, grade_type in zip(request.line_ids[1:3], ('without_grade', 'fixed_five')):
                line.sudo().write({'state': 'granted', 'grade_type': grade_type, 'rejection_reason_id': False})

        def leave_em_pending(request):
            line = request.line_ids.filtered(lambda line: line.subject_id == em_subject).sudo()
            line.rejection_reason_id = False
            line._ems_grant_em_pending(dict(zip(outcomes, (7, 6, 8))))

        # Issue #657: the identity document, copied like the IDALU above it.
        self.students[0].document_id = '00000000T'
        # The Head of Studies' review: subjects decided, one refused with its reason.
        review = new_request(self.students[0], subjects | em_subject, attachment_ids=[(0, 0, {
            'name': 'Certificat_academic_SMX.pdf', 'datas': base64.b64encode(b'%PDF-1.4 x')})],
            student_notes="Vaig cursar el CFGM de Sistemes microinformàtics i xarxes.")
        decide(review)
        # Issues #580 and #738: every way of convalidating - a grade, without one (CV), a 5.
        set_grade_types(review)
        leave_em_pending(review)
        at_ministry = new_request(self.students[1], subjects[1:2] | em_subject, basis='other')
        at_ministry.sudo().action_send_to_ministry()
        proposed = new_request(self.students[2], subjects[1:])
        decide(proposed)
        proposed.with_user(head_of_studies).action_propose()
        resolved = new_request(self.portal_student, subjects | em_subject)
        decide(resolved)
        set_grade_types(resolved)
        leave_em_pending(resolved)
        resolved.with_user(head_of_studies).action_propose()
        resolved.with_user(director).action_resolve()

        list_action = self.env['ir.actions.act_window'].create({
            'name': 'Convalidacions',
            'res_model': 'ems.convalidation',
            'view_mode': 'list,form',
            'domain': [('id', 'in', (review | at_ministry | proposed | resolved).ids)],
        })
        self._capture(
            '/odoo/action-%d' % list_action.id,
            '.o_content', 'convalidations-list.png',
            login='doc_shot_hos',
            wait_for='.o_list_renderer .o_data_row',
        )
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % review.id,
            '.o_form_view', 'convalidations-form.png',
            login='doc_shot_hos',
            wait_for=".o_form_sheet div[name='line_ids'] .o_data_row",
            max_height=790,
        )
        # Issue #580: refusing a module asks for its reason.
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % at_ministry.id,
            '.modal-content', 'convalidations-reject.png',
            login='doc_shot_hos',
            wait_for=".o_form_sheet div[name='line_ids'] .o_data_row button[name='action_open_reject']",
            click=".o_form_sheet div[name='line_ids'] .o_data_row button[name='action_open_reject']",
            wait_after=".modal .o_field_widget[name='reason_id'] input",
        )
        # Issue #580: convalidating a module asks for its grade.
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % at_ministry.id,
            '.modal-content', 'convalidations-grant.png',
            login='doc_shot_hos',
            wait_for=".o_form_sheet div[name='line_ids'] .o_data_row button[name='action_open_grant']",
            click=".o_form_sheet div[name='line_ids'] .o_data_row button[name='action_open_grant']",
            wait_after=".modal .o_field_widget[name='grade'] input",
        )
        # Issue #1079: leaving the work placement pending asks for the grade of every outcome.
        outcome_rows = ".modal .o_field_widget[name='outcome_line_ids'] tr.o_data_row"
        first_grade = f"{outcome_rows}:nth-child(1) td[name='grade']"

        def choose(selector, value):
            return (f"(() => {{ const select = document.querySelector({json.dumps(selector)});"
                    f" select.value = {json.dumps(json.dumps(value))};"
                    " select.dispatchEvent(new Event('change', {bubbles: true})); })()")
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % at_ministry.id,
            '.modal-content', 'convalidations-grant-em.png',
            login='doc_shot_hos',
            wait_for=".o_form_sheet div[name='line_ids'] .o_data_row button[name='action_open_grant']",
            run=["[...document.querySelectorAll(\"div[name='line_ids'] button[name='action_open_grant']\")].at(-1).click()",
                 choose(".modal .o_field_widget[name='mode'] select", 'em_pending'),
                 f"document.querySelector({json.dumps(first_grade)}).click()",
                 choose(f"{first_grade} select", '7'),
                 "document.querySelector('.modal p').click()"],
            wait_after=[".modal .o_field_widget[name='mode'] select", outcome_rows, f"{first_grade} select",
                        f"{first_grade} select", ".modal .o_ems_select_cells:not(:has(.o_selected_row))"],
        )
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % at_ministry.id,
            '.o_form_view', 'convalidations-ministry.png',
            login='doc_shot_hos',
            wait_for=".o_form_statusbar .o_ems_actions_toggle",
            # Issue #657: where the Ministry's resolution is attached.
            click=".o_notebook .nav-link[name='resolution']",
            wait_after=".o_field_widget[name='ministry_resolution']",
            max_height=520,
        )
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % proposed.id,
            '.o_form_view', 'convalidations-director.png',
            login='doc_shot_director',
            wait_for=".o_form_statusbar .o_ems_actions_toggle",
            max_height=660,
        )
        self._capture(
            '/report/html/ems.report_convalidation_resolution/%d' % resolved.id,
            '.o_ems_convalidation_resolution', 'convalidations-resolution.png',
            login='doc_shot_director',
        )
        # The secretariat, on a request already resolved (goes to docs/assets/secretary/).
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % resolved.id,
            '.o_form_view', 'convalidations-secretary.png',
            login='doc_shot_secretary',
            # Its only action, so a plain header button rather than an Actions dropdown.
            wait_for=".o_form_statusbar button[name='action_complete']",
            # Issue #657: where the resolution PDF is.
            click=".o_notebook .nav-link[name='resolution']",
            wait_after=".o_field_widget[name='resolution_pdf_link'] a",
            max_height=560,
        )
        # Issue #1079: what it registers in Esfera for each module.
        self._capture(
            '/odoo/action-ems.action_convalidation/%d' % resolved.id,
            ".o_notebook div[name='line_ids'] .o_list_renderer", 'convalidations-secretary-subjects.png',
            login='doc_shot_secretary',
            wait_for=".o_notebook div[name='line_ids'] .o_data_row",
        )

        self._capture_document_verification(
            new_request(self.students[1], subjects[3:], attachment_ids=[(0, 0, {
                'name': 'Certificat_notes_copia.pdf', 'datas': base64.b64encode(b'%PDF-1.4 x')})]))

        # The settings (go to docs/assets/admin/), before the portal ones, which need nothing of them.
        create_role_user(self, 'settings_admin', 'doc_shot_settings_admin', lang='ca_ES',
                         name='Administrador')
        set_convalidation_period(self.env, (1, 10, 8.0), (31, 3, 23 + 59 / 60))
        # Only the levels a new installation allows (the fixture's own one stays out of the shot).
        self.level.allows_convalidation = False
        self._capture(
            '/odoo/action-ems.action_settings', '#convalidation_level_ids',
            'convalidations-settings-levels.png',
            login='doc_shot_settings_admin',
        )
        self.level.allows_convalidation = True
        self._capture(
            '/odoo/action-ems.action_settings', '#convalidation_period',
            'convalidations-settings.png',
            login='doc_shot_settings_admin',
        )
        self._capture(
            '/odoo/action-ems.action_settings', '#convalidation_legal_grounds',
            'convalidations-settings-resolution.png',
            login='doc_shot_settings_admin',
        )

        # The portal (goes to docs/assets/families/): the resolved request, completed; a new one
        # the centre has asked documentation for; and the request period, open while the form is
        # captured (the default one may well be closed the day this runs), then closed for the
        # notice that replaces it.
        resolved.sudo().action_complete()
        open_convalidation_period(self.env)
        pending = new_request(self.portal_student, subjects[3:])
        ask_for_documents(self.env, pending, ('previous_centre', "CFGM, segellat pel centre on el vas cursar", True),
                          ('syllabus', False, False))
        # Issue #644: one module marked, not attended until the resolution; the attendance notice below.
        # The form only lists what the student hasn't asked for yet (issue #719): one more module.
        extra = self.env['ems.subject'].create({
            'code': 'DOCSUB5', 'acronym': 'DEI', 'name': 'Empresa i iniciativa emprenedora',
            'study_ids': [(6, 0, self.study.ids)],
        })
        self.env['sale.order'].search([('partner_id', '=', self.portal_student.id)], limit=1).write(
            {'order_line': [(0, 0, {'product_id': extra.product_id.id})]})
        self._capture(
            '/my/convalidaciones?new=1', '.o_ems_convalidation_new',
            'convalidations-portal-new.png',
            login='doc_shot_portal',
            wait_for='#convalidation_new_body.show',
            run=["(() => { document.querySelector('input[name=subject_ids]').click();"
                 " const choice = document.querySelector('select.o_ems_convalidation_attendance:not(.d-none)');"
                 " choice.value = 'not_attend'; })()"],
            wait_after=['select.o_ems_convalidation_attendance:not(.d-none)'],
        )
        self._capture(
            '/my/convalidaciones', '.o_ems_convalidation_request:has(.o_ems_convalidation_info_request)',
            'convalidations-portal-info.png',
            login='doc_shot_portal',
        )
        self._capture(
            '/my/convalidaciones', '.o_ems_convalidation_request:has(.o_ems_convalidation_resolution)',
            'convalidations-portal-request.png',
            login='doc_shot_portal',
        )
        close_convalidation_period(self.env)
        self._capture(
            '/my/convalidaciones', '.o_ems_convalidation_closed',
            'convalidations-portal-closed.png',
            login='doc_shot_portal',
        )
