"""Issue #1066: the portal shots of the families' Erasmus+ manuals, on made-up data.

Run like the other documentation screenshots; the PNGs land in EMS_SCREENSHOT_DIR and are copied by
hand into docs/assets/families/.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import (DocsScreenshotMixin, create_level_study_group, create_role_user, mock_outgoing_email,
                     next_student_id)
from .test_erasmus import PDF
from .test_erasmus_scoring import score_interview
from .test_erasmus_group_mobility import create_group_mobility_fixtures

DESCRIPTION = '<p>Beques per fer les pràctiques del cicle en una empresa d\'un altre país.</p>'


@tagged('post_install', '-at_install', '-standard', 'ems_screenshots')
class TestDocsScreenshotsErasmusPortal(DocsScreenshotMixin, HttpCase):
    BROWSER_TIMEZONE = 'Europe/Madrid'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)

    def _portal_login(self, partner):
        login = f'doc_family_{partner.id}'
        user = partner.user_ids[:1]
        values = {'login': login, 'password': login, 'lang': 'ca_ES'}
        if user:
            user.write(values)
        else:
            self.env['res.users'].with_context(no_reset_password=True).create(dict(
                values, name=partner.name, partner_id=partner.id,
                groups_id=[(6, 0, [self.env.ref('base.group_portal').id])]))
        return login

    def _shot(self, name, path, login, selector='.o_ems_portal_erasmus', **kwargs):
        self.env.flush_all()
        self.env.invalidate_all()
        self._capture(path, selector, f'{name}.png', login=login, **kwargs)

    def test_capture_individual_mobility(self):
        env, now = self.env, fields.Datetime.now()
        day = lambda n: fields.Date.today() + timedelta(days=n)
        # Only the made-up call is offered.
        env['ems.erasmus.call'].search([('state', '=', 'published')]).write({'state': 'draft'})
        level, study, group = create_level_study_group(self, 'DOCP', group={'course': 2})
        group.name = 'SMX2A'
        study.write({'acronym': 'SMX', 'name_en': 'Technician in Microcomputer Systems and Networks'})
        call = env['ems.erasmus.call'].create({
            'name': 'Beques Erasmus+ de pràctiques 2026-2027', 'description': DESCRIPTION,
            'course_id': env.company.current_course_id.id,
            'date_open': now - timedelta(days=5), 'date_close': now + timedelta(days=12), 'min_score': 50,
            'subsanation_deadline': now + timedelta(days=20), 'interview_deadline': now + timedelta(days=30),
            'claims_deadline': now + timedelta(days=40), 'acceptance_deadline': now + timedelta(days=50),
            'modality_ids': [(0, 0, {'name': 'Grau mitjà', 'level_ids': [(6, 0, level.ids)],
                                     'project': 'ka121_vet', 'places': 2})]})
        env['ems.erasmus.destination'].create({
            'call_id': call.id, 'modality_id': call.modality_ids.id, 'name': 'Berlín (estiu)', 'places': 2,
            'country_id': env.ref('base.de').id, 'city': 'Berlín',
            'date_start': day(170), 'date_end': day(198)})
        call.action_publish()
        student = env['res.partner'].create({
            'name': 'Marina Exemple', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': group.id, 'birth_date': '2000-01-01', 'document_id': '71234567T', 'lang': 'ca_ES',
            'email': 'marina@example.com', 'student_email': 'marina@example.com'})
        login = self._portal_login(student)
        page = f'/my/erasmus/call/{call.id}'
        video_card = '.o_ems_erasmus_document:has(.o_ems_ep_permission)'
        self._shot('portal-erasmus-sollicitud', page, login, wait_for=video_card, max_height=640)
        self._shot('portal-erasmus-video', page, login, selector=video_card, wait_for=video_card)

        application = env['ems.erasmus.application']._ems_portal_get_or_create(call, student)
        lines = application.document_ids.filtered('is_required')
        application._ems_portal_save(
            {}, {line.call_document_id.id: [(f'{line.name}.pdf', PDF)]
                 for line in lines if line.call_document_id.upload_kind != 'link'},
            {line.call_document_id.id: 'https://drive.google.com/file/d/exemple/view'
             for line in lines if line.call_document_id.upload_kind == 'link'})
        application.action_submit()
        call.action_close()
        application.document_ids.filtered(lambda line: line.is_required).action_mark_valid()
        application.action_admit()
        self._publish(call, 'admission')
        application.write({'interview_date': (now + timedelta(days=5)).replace(hour=9, minute=30, second=0),
                           'interview_place': 'Aula 2.14'})
        application.action_send_interview_call()
        self._shot('portal-erasmus-entrevista', page, login, max_height=640)

        application.write({'grade_average_certificate': 8.2, 'language_level': 'none',
                           'fewer_opportunities_check': 'no', 'first_mobility': 'yes',
                           'interview_date': now - timedelta(hours=1)})
        for number in (1, 2):
            evaluator = create_role_user(self, 'teacher', f'doc_portal_evaluator_{number}')
            interview = env['ems.erasmus.interview'].create(
                {'application_id': application.id, 'evaluator_id': evaluator.id})
            score_interview(interview.with_user(evaluator), 5, 3)
        self._publish(call, 'provisional')
        call.claims_deadline = now - timedelta(minutes=1)
        self._publish(call, 'definitive')
        call.acceptance_deadline = now + timedelta(days=5)
        application.offer_ids.filtered(lambda offer: offer.state == 'pending').action_accept()
        mobility = application.mobility_ids
        call.action_open_destination_choice()
        if not mobility.destination_id:
            mobility._ems_assign(call.destination_ids)
        self._shot('portal-erasmus-preparacio', page, login, wait_for='.o_ems_ep_tasks', max_height=760)

    def _publish(self, call, kind):
        resolution = self.env['ems.erasmus.resolution'].create({'call_id': call.id, 'kind': kind})
        resolution.action_prepare()
        resolution.action_publish()

    def test_capture_group_mobility(self):
        env, now = self.env, fields.Datetime.now()
        day = lambda n: fields.Date.today() + timedelta(days=n)
        create_group_mobility_fixtures(self)
        mobility = self.mobility
        mobility.write({'name': 'SMX2 matí', 'city': 'Berlín', 'country_id': env.ref('base.de').id,
                        'date_start': day(96), 'date_end': day(110), 'enrolment_close': now + timedelta(days=6),
                        'description': '<p>Dues setmanes de tallers i visites a empreses.</p>'})
        student = self.students[0]
        student.write({'name': 'Marina Exemple', 'lang': 'ca_ES'})
        login = self._portal_login(student)
        yes = f'#fewer_{mobility.id}'
        self._shot('portal-grup-inscripcio', '/my/erasmus', login, wait_for=yes, click=[yes],
                   wait_after=[yes + ':checked'])
