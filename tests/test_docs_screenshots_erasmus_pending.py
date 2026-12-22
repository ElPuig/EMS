# -*- coding: utf-8 -*-
"""Screenshots of "Pendent" (issue #1001) for the Erasmus+ team's and the teachers' manuals
(docs/{en,ca,es}/erasmus/pending.md, docs/{en,ca,es}/teachers/erasmus-pending.md; shots in
docs/assets/erasmus/). Same mechanism and rules as `test_docs_screenshots.py`: tagged '-standard',
every record made up inside the test's rolled-back transaction, and EMS's own flows create the
tasks (the call's path, an interview). Run it with the service stopped:

    scripts/testing/as_odoo.sh bash -c "odoo -d ems -u ems --test-enable --test-tags='*/ems:TestDocsScreenshotsErasmusPending' --stop-after-init -c /etc/odoo/odoo.conf"
"""

from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from .common import DocsScreenshotMixin, create_role_user, mock_outgoing_email, next_student_id
from .test_erasmus import create_erasmus_fixtures, upload


@tagged('-standard', 'ems_screenshots', 'post_install', '-at_install')
class TestDocsScreenshotsErasmusPending(DocsScreenshotMixin, HttpCase):
    allow_end_on_form = True

    TECHNICIAN = 'doc_shot_pending_technician'
    COORDINATOR = 'doc_shot_pending_coordinator'
    TEACHER = 'doc_shot_pending_teacher'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        # In Catalan, as the team writes it: the history the shots show is written in it.
        cls.env = cls.env(context=dict(cls.env.context, lang='ca_ES'))
        erasmus = cls.env['ems.erasmus.pending']._ems_models()
        # Only made-up records in the shots: the database's own tasks and history are left out (rolled back).
        cls.env['mail.activity'].search([('res_model', 'in', erasmus)]).unlink()
        cls.env['mail.message'].search([('model', 'in', erasmus)]).unlink()
        # Nor the steps of its calls, mobilities and projects that wait for somebody.
        cls.env.cr.execute("UPDATE ems_erasmus_call SET state = 'draft'")
        for table in ('ems_erasmus_mobility', 'ems_erasmus_group_mobility'):
            cls.env.cr.execute(f"UPDATE {table} SET state = 'cancelled'")
        cls.env.invalidate_all()
        create_erasmus_fixtures(cls)
        cls.env['mail.activity'].search([('res_model', 'in', erasmus)]).unlink()
        cls.env['mail.message'].search([('model', 'in', erasmus)]).unlink()
        Users = cls.env['res.users']
        Users.search([('groups_id', 'in', cls.env.ref('ems.group_erasmus').id), ('share', '=', False)]).write(
            {'groups_id': [(3, cls.env.ref('ems.group_erasmus').id)]})
        cls.erasmus_user.groups_id = [(3, cls.env.ref('ems.group_erasmus').id)]
        cls.technician = create_role_user(cls, 'erasmus', cls.TECHNICIAN, lang='ca_ES', tz='Europe/Madrid',
                                          name='Laia Exemple', email='laia@example.com')
        cls.teacher = create_role_user(cls, 'teacher', cls.TEACHER, lang='ca_ES', tz='Europe/Madrid',
                                       name='Pere Mostra', email='pere@example.com')
        now = fields.Datetime.now()
        cls.call.name = 'Pràctiques a Europa 2026-2027'
        cls.student.name = 'Marina Exemple'
        # A call already closed by EMS at its date: admitting the applications is the team's step.
        application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, cls.student)
        upload(application, cls.cv)
        application.action_submit()
        # Its own dates: a copy moves the call's to the next year.
        dates = {'date_open': now - timedelta(days=1), 'date_close': now + timedelta(days=12)}
        second = cls.call.copy({'name': 'Mobilitats de grup 2026-2027', **dates})
        second.action_publish()
        cls.call.date_close = second.date_close = now - timedelta(minutes=5)
        # A call still open: it waits for its closing date.
        third = cls.call.copy({'name': 'Mobilitats del personal 2026-2027', **dates})
        third.action_publish()
        fixtures = cls.call | second | third
        cls.env['ems.erasmus.call']._cron_call_path()
        # The cron also syncs the database's own calls: their tasks stay out of the shot.
        cls.env['mail.activity'].search([('res_model', '=', 'ems.erasmus.call'), ('res_id', 'not in', fixtures.ids)]).unlink()
        # Corrections asked for and handed in: EMS gives the team "Erasmus+: review the corrections
        # of ...", which "Pendent" shows without its "Erasmus+:".
        line = application.document_ids.filtered(lambda line: line.call_document_id == cls.cv)
        line.write({'review_comment': "Falta la foto"})
        line.action_mark_needs_change()
        cls.call.action_request_subsanation()
        upload(application, cls.cv)
        application.action_submit()
        # An interview that has started: EMS gives its evaluator the task to score it.
        other = cls.env['res.partner'].create({
            'name': 'Pau Prova', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'birth_date': '2000-01-01', 'email': 'pau@example.com',
            'student_email': 'pau@example.com'})
        cls.env['mail.message'].search([('model', '=', 'ems.erasmus.call'), ('res_id', 'not in', fixtures.ids)]).unlink()
        interview_call = cls.call.copy({'name': 'Pràctiques a Europa 2027-2028'})
        interview_call.write({'date_open': now - timedelta(days=20), 'date_close': now + timedelta(days=5)})
        interview_call.action_publish()
        interviewed = cls.env['ems.erasmus.application']._ems_portal_get_or_create(interview_call, other)
        upload(interviewed, interview_call.document_ids.sorted('sequence')[:1])
        interviewed.action_submit()
        interviewed.document_ids.filtered('attachment_ids').action_mark_valid()
        interviewed.action_admit()
        interviewed.interview_date = now - timedelta(minutes=30)
        cls.env['ems.erasmus.interview'].with_context(lang='ca_ES').create(
            {'application_id': interviewed.id, 'evaluator_id': cls.teacher.id})
        # The interviews another member of the team has to score: one row with that person's name (issue #1054).
        cls.coordinator = create_role_user(cls, 'erasmus', cls.COORDINATOR, lang='ca_ES', tz='Europe/Madrid',
                                           name='Anna Prova', email='anna@example.com')
        for name in ('Aina', 'Biel', 'Carla', 'Dídac', 'Emma'):
            interviewed = cls.env['ems.erasmus.application']._ems_portal_get_or_create(interview_call, other.create({
                'name': f'{name} Exemple', 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': cls.group.id, 'birth_date': '2000-01-01'}))
            interviewed.interview_date = now - timedelta(minutes=30)
            cls.env['ems.erasmus.interview'].with_context(lang='ca_ES').create(
                {'application_id': interviewed.id, 'evaluator_id': cls.coordinator.id})
        cls.call.with_user(cls.technician).message_post(body="Bases revisades amb la Direcció")

    def test_capture_team(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_wrap', 'pendent-equip.png', login=self.TECHNICIAN,
                      padding=0, wait_for='.o_ems_ep_waiting .o_ems_ep_row')

    def test_capture_recent_activity(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_recent', 'pendent-activitat-recent.png',
                      login=self.TECHNICIAN, wait_for='.o_ems_ep_recent summary',
                      click=['.o_ems_ep_recent summary'], wait_after=['.o_ems_ep_recent[open] .o_ems_ep_recent_line'])

    def test_capture_postpone(self):
        self._capture('/odoo/erasmus-pending', '.modal-content', 'pendent-ajorna.png', login=self.TECHNICIAN, padding=0,
                      wait_for='.o_ems_ep_hero .o_ems_ep_more_actions',
                      click=['.o_ems_ep_hero .o_ems_ep_more_actions', '.o_ems_ep_postpone'],
                      wait_after=['.o_ems_ep_postpone', '.modal textarea#o_ems_ep_reason'])

    def test_capture_teacher(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_wrap', 'pendent-professorat.png', login=self.TEACHER,
                      wait_for='.o_ems_ep_now_title', viewport_width=420, padding=0)
