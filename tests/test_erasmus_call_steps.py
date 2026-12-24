from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import tagged

from .common import create_role_user
from .test_erasmus_staff_call_e2e import StaffCallJourney
from .test_erasmus_student_call_e2e import StudentCallJourney


def steps(call):
    """{key: step} of the call's path, as the form shows it (skipped ones out)."""
    resolved = call._ems_resolve_steps(call._ems_steps_by_record()[call])
    return {step['key']: step for step in resolved if step['state'] != 'skip'}


class CallPathMixin:
    """Checks on the call's path (issue #1000): keys and numbers, never texts."""

    def assertCurrent(self, call, key, state='now', action=None):
        call.invalidate_recordset()
        self.assertEqual((call.step_key, call.step_state), (key, state))
        if action is not None:
            self.assertEqual(call.step_action or False, action)

    def assertCount(self, call, key, count, total=None):
        step = steps(call)[key]
        self.assertEqual((step['count'], step['total']), (count, total), key)

    def _cron(self):
        self.env['ems.erasmus.call']._cron_call_path()


@tagged('post_install', '-at_install')
class TestErasmusCallStepsStudent(StudentCallJourney, CallPathMixin):

    def test_student_call_path(self):
        call = self.call.with_user(self.technician)
        self.apps = {}
        # The fixture sets every deadline; the corrections one is only set when they are asked for.
        self.call.sudo().subsanation_deadline = False
        # Published: while the call waits for its closing date, the card reminds of the committee's minute
        # (issue #1045, tests/test_erasmus_committee.py); without it, the call's own wait. The notice is
        # optional, never the current step.
        self.call.sudo().panel_ids = [(5, 0, 0)]
        self.assertCurrent(call, 'committee', action=False)
        self.call.sudo().committee_asked = False
        self.assertCurrent(call, 'applications', state='blocked', action=False)
        self.assertEqual(steps(call)['publish']['state'], 'done')
        self.assertEqual(steps(call)['announce']['state'], 'optional')
        call.sudo().announce_date = fields.Datetime.now()
        self.assertEqual(steps(call)['announce']['state'], 'done')
        self.assertCurrent(call, 'applications', state='blocked', action=False)
        for name in ('gm_best', 'gm_second', 'gm_reserve_1', 'gs_corrected', 'gs_single'):
            self.apps[name] = self._apply(name)
        draft = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.students['gm_low'])
        self.assertCount(call, 'applications', 5)

        # The closing date passes: EMS closes the call on its own (decision 2): drafts not submitted,
        # average and warnings frozen. A call not yet at its date stays open.
        self._cron()
        self.assertEqual(self.call.state, 'published')
        self.call.sudo().date_close = fields.Datetime.now() - timedelta(minutes=5)
        self._cron()
        self.assertEqual((self.call.state, draft.state), ('closed', 'not_submitted'))
        self.assertTrue(self.apps['gm_best'].scoring_frozen_date)
        self.assertEqual(steps(call)['applications']['state'], 'done')

        # Nothing to correct yet: no corrections step; the admission is the current one.
        self.assertNotIn('corrections', steps(call))
        self.assertCurrent(call, 'admit', action='action_admit_ready')
        self.assertCount(call, 'admit', 0, 5)
        corrected = self._review(self.apps['gs_corrected'], valid=False)
        corrected.document_ids.filtered(lambda line: line.call_document_id == self.letter).action_mark_needs_change()
        self.assertCurrent(call, 'corrections', action='action_request_subsanation')
        self.assertCount(call, 'corrections', 1)
        call.action_request_subsanation()
        self.assertEqual(steps(call)['corrections']['state'], 'done')
        for name, application in self.apps.items():
            if name != 'gs_corrected':
                self._review(application)
        call.action_admit_ready()
        self.assertEqual(self.apps['gm_best'].state, 'admitted')
        self.assertCount(call, 'admit', 4, 5)
        # Only the one correcting is left: it is the applicant's turn until the deadline.
        self.assertCurrent(call, 'admit', state='blocked', action=False)
        corrected.exclusion_reason = 'Not corrected'
        corrected.action_exclude()

        # The admission list opens already prepared; publishing stays on the list (decision 1).
        self.assertCurrent(call, 'admission_list', action='action_ems_open_admission_list')
        hos_call = self.call.with_user(self.hos)
        self.assertTrue(hos_call.steps_html)
        self.assertFalse(hos_call.step_action, "The Head of Studies reads the path, with no button.")
        with self.assertRaises(AccessError):
            hos_call.action_ems_open_admission_list()
        action = call.action_ems_open_admission_list()
        admission = self.env['ems.erasmus.resolution'].browse(action['res_id'])
        self.assertEqual((admission.kind, admission.state, len(admission.line_ids)), ('admission', 'draft', 5))
        self.assertEqual(call.action_ems_open_admission_list()['res_id'], admission.id, "The same draft, again.")
        admission.with_user(self.coordinator).action_publish()

        # Scoring: the averages were frozen at closing; the interviews are next.
        self.assertEqual(steps(call)['average']['state'], 'done')
        self.assertCount(call, 'average', 4, 4)
        self.assertCurrent(call, 'interviews', action='action_schedule_interviews')
        self.assertCount(call, 'interviews', 0, 4)
        self.assertNotIn('draw', steps(call))
        # An overdue later step is red, but the button stays on the current one.
        self.call.sudo().claims_deadline = fields.Datetime.now() - timedelta(days=1)
        self.assertEqual(steps(call)['claims']['state'], 'late')
        self.assertCurrent(call, 'interviews', action='action_schedule_interviews')
        self.call.sudo().interview_deadline = fields.Datetime.now() - timedelta(days=1)
        self.assertCurrent(call, 'interviews', state='late', action='action_schedule_interviews')

        # The team gets a task for the step it has to take, and it follows the step.
        self._cron()
        step_type = self.env.ref('ems.mail_activity_erasmus_call_step')
        tasks = self.call.activity_ids.filtered(lambda task: task.activity_type_id == step_type)
        self.assertIn(self.technician, tasks.user_id)
        self.assertEqual(len(tasks.filtered(lambda task: task.user_id == self.technician)), 1)
        self.call.sudo().interview_deadline = fields.Datetime.now() + timedelta(days=1)
        for name, values in GM_SCORES.items():
            self._score(self.apps[name], values)
        self.assertCurrent(call, 'interviews', action='action_schedule_interviews')
        self.apps['gs_single'].with_user(self.technician).single_interview_reason = 'One evaluator'
        self._score(self.apps['gs_single'], (7.0, 5, 3, 'b1', 'no', 'no'))
        self.assertCurrent(call, 'provisional', action='action_ems_open_provisional')
        self._cron()
        tasks = self.call.activity_ids.filtered(lambda task: task.activity_type_id == step_type)
        self.assertEqual(len(tasks.filtered(lambda task: task.user_id == self.technician)), 1,
                         "The task of the step left behind is closed; one for the new step.")


# Interviews of the students admitted in the test above: (grade, general, english, language, fewer, first).
GM_SCORES = {
    'gm_best': (9.0, 5, 5, 'b2', 'no', 'yes'),
    'gm_second': (8.0, 5, 3, 'b1', 'no', 'yes'),
    'gm_reserve_1': (7.0, 5, 3, 'none', 'no', 'yes'),
}


@tagged('post_install', '-at_install')
class TestErasmusCallStepsStaff(StaffCallJourney, CallPathMixin):

    def test_staff_call_path_with_missing_identity_document(self):
        """The 15/12 snapshot: the plans already with the panel and none rated, the admission list
        current, stopped by an identity document the Secretary has to record."""
        call = self.call.with_user(self.technician)
        # Its opening date has passed: publishing is late.
        self.assertCurrent(call, 'publish', state='late', action='action_publish')
        call.write({'panel_ids': [(5, 0, 0)] + [(0, 0, {'user_id': user.id}) for user in (
            self.director, self.hos, self.chief_a, self.users['chief'])]})
        call.action_publish()
        self.call.sudo().committee_asked = False  # The committee's own reminder: test_erasmus_committee.
        self.certificate = self.call.document_ids
        apps = {name: self._apply(name) for name in ('best', 'chief', 'fix')}
        self.call.sudo().date_close = fields.Datetime.now() - timedelta(minutes=5)
        self._cron()
        self.assertEqual(self.call.state, 'closed')
        self.assertNotIn('average', steps(call), "A staff call's path has no student steps.")
        for application in apps.values():
            self._team(application).document_ids.filtered('attachment_ids').action_mark_valid()
        call.action_admit_ready()
        self.assertEqual(set(self.call.application_ids.mapped('state')), {'admitted'})
        call.action_send_to_panel()
        self.assertEqual(steps(call)['panel']['state'], 'done')
        # chief applies: abstains on every plan; three members rate three plans.
        self.assertCount(call, 'ratings', 0, 9)
        self.assertCurrent(call, 'admission_list', action='action_ems_open_admission_list')

        self.employees['fix'].sudo().identification_id = False
        self.assertCurrent(call, 'admission_list', state='blocked', action=False)
        self.assertCount(call, 'admission_list', 1)
        self.employees['fix'].sudo().identification_id = '29999999T'
        self.assertCurrent(call, 'admission_list', action='action_ems_open_admission_list')

        # The staff call's provisional list waits for its places.
        admission = self.env['ems.erasmus.resolution'].browse(call.action_ems_open_admission_list()['res_id'])
        admission.with_user(self.coordinator).action_publish()
        self.assertCurrent(call, 'ratings', state='blocked', action=False)
        for name in apps:
            self._rate(apps[name], '1', '1')
        self.assertCount(call, 'ratings', 9, 9)
        self.assertCurrent(call, 'merits', action='action_view_applications')
        for application in apps.values():
            self._team(application).merits_checked = True
        self.assertCurrent(call, 'provisional', action=False)
        project = self.env['ems.erasmus.project'].create({'name': '2097-1-ES01-KA121-VET-000001000',
                                                          'kind': 'ka121_vet'})
        call.write({'project_place_ids': [(0, 0, {'project_id': project.id, 'places': 2})]})
        self.assertCurrent(call, 'provisional', action='action_ems_open_provisional')

    def test_the_list_does_not_query_per_call(self):
        """The counts of the list's column: the same queries for one call as for several."""
        Call = self.env['ems.erasmus.call']
        others = Call.browse()
        for index in range(3):
            others |= self.call.copy({'name': f'E2E staff call {index}'})
        others.sudo().write({'state': 'closed'})

        def queries(calls):
            self.env.invalidate_all()
            calls = calls.with_user(self.technician)
            before = self.env.cr.sql_log_count
            calls.mapped('step_label')
            return self.env.cr.sql_log_count - before

        queries(self.call)  # warms up the caches that do not depend on the calls (groups, xmlids)
        self.assertEqual(queries(self.call | others[:1]), queries(self.call | others))

    def test_readers_without_draw_access_see_the_path(self):
        """A teacher and the Secretary read calls but not their draws, panel or destinations: the
        path still renders for them, with no button."""
        self.call.sudo().write({'state': 'closed'})
        for role in ('teacher', 'secretary'):
            reader = create_role_user(self, role, f'path_reader_{role}')
            self.env.invalidate_all()
            call = self.call.with_user(reader)
            self.assertTrue(call.steps_html)
            self.assertTrue(call.step_label)
            self.assertFalse(call.step_action)
