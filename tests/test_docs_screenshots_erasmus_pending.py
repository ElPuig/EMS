# -*- coding: utf-8 -*-
"""Screenshots of "Inici" (issues #1001 and #1056) and the cards for the Erasmus+ team's and the teachers' manuals
(docs/{en,ca,es}/erasmus/{pending,process-and-deadlines,economy}.md, docs/{en,ca,es}/teachers/erasmus-pending.md; shots in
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
from .test_erasmus_group_mobility import create_group_mobility_fixtures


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
        cls.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished', card_group = 'finished'")
        cls.env.cr.execute("UPDATE ems_erasmus_project SET active = false")
        for table in ('ems_erasmus_mobility', 'ems_erasmus_group_mobility'):
            cls.env.cr.execute(f"UPDATE {table} SET state = 'cancelled'")
        cls.env.invalidate_all()
        create_erasmus_fixtures(cls)
        create_group_mobility_fixtures(cls)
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
        cls.coordinator = create_role_user(cls, 'erasmus', cls.COORDINATOR, lang='ca_ES', tz='Europe/Madrid',
                                           name='Anna Prova', email='anna@example.com')
        application = cls._apply(cls.student)
        # Interviews that have started: the teacher has one to score; five more wait for another member of
        # the team, one row with that person's name (issue #1054).
        for index, name in enumerate(('Pau Prova', 'Aina Exemple', 'Biel Exemple', 'Carla Exemple', 'Dídac Exemple',
                                      'Emma Exemple')):
            interviewed = cls._apply(cls.env['res.partner'].create({
                'name': name, 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': cls.group.id, 'birth_date': '2000-01-01'}))
            interviewed.interview_date = now - timedelta(minutes=30)
            cls.env['ems.erasmus.interview'].create({
                'application_id': interviewed.id, 'evaluator_id': (cls.coordinator if index else cls.teacher).id})
        # Corrections asked for and handed in: EMS gives the team "Erasmus+: review the corrections of ...".
        line = application.document_ids.filtered(lambda line: line.call_document_id == cls.cv)
        line.write({'review_comment': "Falta la foto"})
        line.action_mark_needs_change()
        # The staff call is still open: it waits for its closing date.
        cls.staff_call = cls.env['ems.erasmus.call'].create({
            'name': 'Mobilitats del personal 2026-2027', 'audience': 'staff',
            'staff_level_ids': [(6, 0, cls.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, cls.technician.ids)],
            'date_open': now - timedelta(days=1), 'date_close': now + timedelta(days=12)})
        cls.staff_call.action_publish()
        cls.old_call = cls.staff_call.copy({'name': 'Mobilitats del personal 2025-2026'})
        # Closed at its date by EMS: admitting the applications is the team's step.
        cls.call.date_close = now - timedelta(minutes=5)
        cls.call.action_close()
        cls.call.action_request_subsanation()
        upload(application, cls.cv)
        application.action_submit()
        cls.groups = cls.mobility
        cls.mobility.name = 'SMX2 matí'
        for name in ('ASIX2 tarda', 'DAM2 matí', 'GA2 tarda'):
            cls.groups |= cls.mobility.copy({'name': name})
        cls.groups[1].sudo().action_open_enrolment()
        cls.groups[2].sudo().action_open_enrolment()
        (cls.call | cls.staff_call).sudo()._ems_sync_step_tasks(cls.env.ref('ems.mail_activity_erasmus_call_step'))
        cls.groups.sudo()._ems_sync_path_tasks()
        cls.projects = cls.env['ems.erasmus.project'].create([
            {'name': '2026-1-ES01-KA121-VET-000000000', 'code': 'KA121-VET 2026', 'kind': 'ka121_vet', 'budget': 42000,
             'date_start': '2026-09-01', 'date_end': '2027-11-30', 'support_adjustment': 2100,
             'support_adjustment_reason': 'Mostra'},
            {'name': '2026-1-ES01-KA131-HED-000000000', 'code': 'KA131-HED 2026', 'kind': 'ka131_hed',
             'date_start': '2026-06-01', 'date_end': '2028-07-31'}])
        cls.env['ems.erasmus.project.income'].create({'project_id': cls.projects[0].id, 'amount': 33600})
        cls.env['mail.activity'].search([('res_model', '=', 'ems.erasmus.project')]).unlink()
        (cls.env['mail.message'].search([('model', 'in', erasmus)]) - application.message_ids).unlink()
        done = cls.staff_call.with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=cls.coordinator.id, summary='Penjar les bases al web')
        done.with_user(cls.coordinator).action_feedback()
        cls.call.with_user(cls.technician).message_post(body="Bases revisades amb la Direcció")
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished', card_group = 'finished' WHERE id = %s",
                           (cls.old_call.id,))
        cls.env.invalidate_all()

    @classmethod
    def _apply(cls, student):
        application = cls.env['ems.erasmus.application']._ems_portal_get_or_create(cls.call, student)
        upload(application, cls.cv)
        application.action_submit()
        return application

    def _only(self, records):
        """Only the shot's own records on its cards."""
        self.env['ir.rule'].create({
            'name': "Only the shot's", 'domain_force': [('id', 'in', records.ids)],
            'model_id': self.env['ir.model']._get_id(records._name)})

    def test_capture_team(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_wrap', 'inici-equip.png', login=self.TECHNICIAN,
                      padding=0, wait_for='.o_ems_ep_waiting')

    def test_capture_groups(self):
        self._capture('/odoo/erasmus-pending', '#ems-clip', 'inici-grups.png', login=self.TECHNICIAN,
                      wait_for='.o_ems_ep_unfold',
                      run=["document.querySelector('.o_ems_ep_unfold').click()",
                           self._union_clip_js(['[data-key="process-groups"]', '.o_ems_ep_children'])],
                      wait_after=['.o_ems_ep_children .o_ems_ep_process', '#ems-clip'])

    def test_capture_recent_activity(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_recent', 'inici-activitat-recent.png',
                      login=self.TECHNICIAN, wait_for='.o_ems_ep_recent summary',
                      click=['.o_ems_ep_recent summary'], wait_after=['.o_ems_ep_recent[open] .o_ems_ep_recent_line'])

    def test_capture_postpone(self):
        self._capture('/odoo/erasmus-pending', '.modal-content', 'inici-ajorna.png', login=self.TECHNICIAN, padding=0,
                      wait_for='.o_ems_ep_now .o_ems_ep_dots',
                      click=['.o_ems_ep_now .o_ems_ep_dots', '.o_ems_ep_postpone'],
                      wait_after=['.o_ems_ep_postpone', '.modal textarea#o_ems_ep_reason'])

    def test_capture_teacher(self):
        self._capture('/odoo/erasmus-pending', '.o_ems_ep_wrap', 'inici-professorat.png', login=self.TEACHER,
                      wait_for='.o_ems_ep_now .o_ems_ep_process_title', viewport_width=900, padding=0)

    def test_capture_cards(self):
        card = '.o_ems_erasmus_cards .o_kanban_record .o_ems_bar'
        self._only(self.call | self.staff_call | self.old_call)
        self._capture('/odoo/action-ems.action_erasmus_call', '.o_kanban_renderer', 'convocatories-targetes.png',
                      login=self.TECHNICIAN, wait_for=card, padding=0, max_height=420)
        self._only(self.projects)
        self._capture('/odoo/action-ems.action_erasmus_project', '.o_kanban_renderer', 'projectes-targetes.png',
                      login=self.TECHNICIAN, wait_for=card, padding=0, max_height=420)
