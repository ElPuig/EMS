from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, tagged

from .common import create_role_employee, create_role_user, mock_outgoing_email
from .test_erasmus import create_erasmus_fixtures
from .test_erasmus_call_steps import steps
from .test_erasmus_staff import ErasmusStaffCase


def enable_minutes_by_email(cls):
    """A generic type of minute with the "Any other business" section, the first one to be offered,
    whatever the database has (this one's is still plain text)."""
    section = cls.env['ems.minute.section'].create({
        'code': 'TPRECS', 'name': 'Any other business', 'kind': 'requests', 'in_agenda': True})
    items = cls.env['ems.minute.section'].create({
        'code': 'TODJ', 'name': 'Items', 'kind': 'agenda', 'in_agenda': True})
    return cls.env['ems.minute.type'].create({
        'code': 'TGEN', 'name': 'Test generic', 'kind': 'meeting', 'scope_kind': 'generic', 'sequence': -1,
        'section_ids': [(0, 0, {'section_id': items.id}), (0, 0, {'section_id': section.id})]})


def create_committee(cls):
    """Two members with an employee record and an email, and a team user who writes minutes."""
    cls.minute_type = enable_minutes_by_email(cls)
    cls.members, cls.member_employees = cls.env['res.users'], cls.env['hr.employee']
    for index in (1, 2):
        user = create_role_user(cls, 'teacher', f'test_committee_{index}', name=f'Committee {index}',
                                email=f'committee{index}@example.com')
        cls.members |= user
        cls.member_employees |= create_role_employee(cls, user, name=f'Committee {index}',
                                                     work_email=f'committee{index}@example.com')
    cls.team = create_role_user(cls, 'erasmus', 'test_committee_team', groups_id=[
        (4, cls.env.ref(xmlid).id) for xmlid in ('base.group_user', 'ems.group_erasmus', 'ems.group_teacher')])
    create_role_employee(cls, cls.team, name='Committee Writer', work_email='writer@example.com')


@tagged('post_install', '-at_install')
class TestErasmusCommittee(TransactionCase):
    """Issue #1045 - the evaluation committee of a call and its minute, held by email."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        create_committee(cls)
        cls.call.write({'panel_ids': [(5, 0, 0)] + [
            (0, 0, {'user_id': user.id, 'post': post}) for user, post in zip(cls.members, ('Director', 'Tutor'))]})
        cls.team_call = cls.call.with_user(cls.team)

    def _step(self):
        self.env.invalidate_all()
        return steps(self.team_call)['committee']

    def _current(self):
        self.env.invalidate_all()
        return self.team_call.step_key, self.team_call.step_state, self.team_call.step_action or False

    def _prepare(self):
        self.team_call.action_prepare_committee_minute()
        return self.call.committee_minute_id.with_user(self.team)

    def _convened(self, minute):
        return set((minute.attendee_ids | minute.absentee_ids).mapped('name'))

    def _tasks(self, key='committee'):
        return self.call.activity_ids.filtered(lambda task: task.ems_step_key == key)

    # --- the committee ------------------------------------------------------------------------

    def test_a_new_call_proposes_the_latest_committee_of_its_audience(self):
        Call = self.env['ems.erasmus.call'].with_user(self.team)
        latest = {'date_open': fields.Datetime.now() + timedelta(days=900), 'date_close': fields.Datetime.now() + timedelta(days=910)}
        self.call.write(latest)
        self.member_employees[1].active = False
        new = Call.create({'name': 'Next course', **latest})
        self.assertEqual(new.panel_ids.mapped(lambda member: (member.user_id, member.post)), [(self.members[0], 'Director')],
                         "Without whoever left the centre.")
        self.assertEqual(Form(Call).panel_ids._records[0]['user_id'], self.members[0].id, "Shown before saving.")
        staff = Call.create({'name': 'Staff', 'audience': 'staff', **latest})
        self.assertNotIn(self.members[0], staff.panel_ids.user_id, "Only from a call of the same audience.")
        self.assertEqual(self.call.copy().panel_ids.user_id, self.members[0], "A duplicated call leaves them out too.")
        self.assertFalse(Call.create({'name': 'None', 'panel_ids': [], **latest}).panel_ids)

    def test_the_schedule_wizard_offers_the_committee(self):
        wizard = Form(self.env['ems.erasmus.interview.schedule'].with_user(self.team).with_context(
            default_call_id=self.call.id))
        self.assertEqual(set(wizard.evaluator_ids.ids), set(self.members.ids))

    # --- the minute ---------------------------------------------------------------------------

    def test_the_button_prepares_the_minute_and_sends_nothing(self):
        mails = self.env['mail.mail'].search_count([])
        action = self.team_call.action_prepare_committee_minute()
        minute = self.call.committee_minute_id
        self.assertEqual((action['res_model'], action['res_id']), ('ems.minute', minute.id))
        self.assertEqual((minute.state, minute.modality, minute.type_id), ('draft', 'email', self.minute_type))
        self.assertIn(self.call.name, minute.name)
        self.assertEqual(self._convened(minute), {'Committee 1', 'Committee 2'})
        self.assertEqual(minute.redactor_employee_id.user_id, self.team)
        self.assertGreater(minute.reply_deadline, fields.Date.today())
        agenda = minute.agenda_ids.sorted('sequence').mapped('name')
        self.assertEqual(len(agenda), 4)
        self.assertIn('Committee 1 (Director)', agenda[0])
        self.assertEqual(self.env['mail.mail'].search_count([]), mails)
        # Pressed again: the same one.
        self.assertEqual(self.team_call.action_prepare_committee_minute()['res_id'], minute.id)
        self.assertEqual(self.env['ems.minute'].search_count([('erasmus_call_ids', 'in', self.call.ids)]), 1)

    def test_the_minute_carries_no_applicant(self):
        self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        minute = self._prepare()
        text = f"{minute.name} {minute.agenda_html} {minute.agenda_ids.mapped('notes')}"
        self.assertNotIn(self.student.name, text)

    def test_a_member_who_cannot_be_convened_is_named(self):
        lonely = create_role_user(self, 'teacher', 'test_committee_lonely', name='No Record')
        self.member_employees[1].work_email = False
        self.call.write({'panel_ids': [(0, 0, {'user_id': lonely.id})]})
        action = self.team_call.action_prepare_committee_minute()
        self.assertEqual(action['tag'], 'display_notification')
        for name in ('No Record', 'Committee 2'):
            self.assertIn(name, action['params']['message'])
        self.assertEqual(action['params']['next']['res_id'], self.call.committee_minute_id.id)
        self.assertIn('No Record', self.call.committee_minute_id.agenda_ids[0].name)

    def test_what_stops_the_button(self):
        cases = {
            'no committee': lambda: self.call.panel_ids.unlink(),
            'no type for a meeting by email': lambda: self.env['ems.minute.section'].search(
                [('kind', '=', 'requests')]).write({'kind': 'text'}),
            'a draft call': lambda: self.call.write({'state': 'draft'}),
            'a team member who writes no minutes': lambda: self.team.write(
                {'groups_id': [(3, self.env.ref('ems.group_teacher').id)]}),
        }
        for name, prepare in cases.items():
            with self.subTest(name), self.cr.savepoint() as savepoint:
                prepare()
                self.env.invalidate_all()
                with self.assertRaises(UserError) as error:
                    self.team_call.action_prepare_committee_minute()
                self.assertNotIsInstance(error.exception, AccessError)
                savepoint.rollback()
            self.env.invalidate_all()

    def test_who_writes_no_minutes_gets_no_button(self):
        """A team member who is not a teacher: the step says whom to ask, and no button is offered."""
        self.assertTrue(self.team_call.can_write_minutes)
        self.team.write({'groups_id': [(3, self.env.ref('ems.group_teacher').id)]})
        step = self._step()
        self.assertFalse(self.team_call.can_write_minutes)
        self.assertFalse(step['action'])
        self.assertIn('ask a teacher', step['text'])

    def test_only_the_team_prepares_or_links_it(self):
        by_hand = self.env['ems.minute'].create({'type_id': self.minute_type.id, 'scope_choice': 'none'})
        for user in (self.hos_user, self.members[0], self.teacher_user):
            with self.subTest(user.name):
                with self.assertRaises(AccessError):
                    self.call.with_user(user).action_prepare_committee_minute()
                with self.assertRaises(AccessError):
                    self.call.with_user(user).write({'committee_minute_id': by_hand.id})

    def test_a_minute_written_by_hand_is_linked(self):
        mine, others = self.env['ems.minute'].create([
            {'type_id': self.minute_type.id, 'scope_choice': 'none', 'name': name, 'redactor_employee_id': False,
             'approver_employee_id': employee.id} for name, employee in (
                 ('Mine', self.team.employee_id), ('Others', self.member_employees[0]))])
        others.redactor_employee_id = self.member_employees[0].id
        with self.assertRaises(AccessError):
            self.team_call.write({'committee_minute_id': others.id})
        self.team_call.write({'committee_minute_id': mine.id})
        self.assertEqual(self.team_call.action_prepare_committee_minute()['res_id'], mine.id)
        self.assertFalse(self.call.committee_difference, "Only a meeting by email is compared.")

    def test_deleting_it_gives_the_step_back(self):
        self._prepare().unlink()
        self.assertEqual((self._step()['action'], self.call.committee_minute_id.id), ('action_prepare_committee_minute', False))

    def test_the_title_stays_when_the_thread_opens(self):
        minute = self._prepare()
        name = minute.name
        minute.start_datetime += timedelta(days=2)
        self.env.flush_all()
        self.assertEqual(minute.name, name)

    # --- the step -----------------------------------------------------------------------------

    def test_the_step_follows_the_minute(self):
        self.assertEqual(self._current(), ('committee', 'now', 'action_prepare_committee_minute'))
        minute = self._prepare()
        self.assertEqual(self._current(), ('committee', 'now', 'action_open_committee_minute'))
        self.assertIn(minute.code, self.team_call.steps_html, "The step links its minute.")
        minute.action_start_meeting()
        # It waits for the answers: the call goes on to its next step.
        self.assertEqual(self._step()['state'], 'blocked')
        self.assertIn(minute.reply_deadline.strftime('%m/%d/%Y'), self._step()['by'])
        self.assertEqual(self._current(), ('applications', 'blocked', False))
        minute.message_post(body='I agree', message_type='comment', subtype_xmlid='mail.mt_comment',
                            author_id=self.members[0].partner_id.id)
        self.assertEqual(minute.attendee_ids.user_id, self.members[0], "Whoever answers attended.")
        # The time to answer is over: it is the team's again.
        minute.sudo().reply_deadline = fields.Date.today() - timedelta(days=2)
        self.assertEqual(self._current(), ('committee', 'now', 'action_open_committee_minute'))
        minute.approver_employee_id = self.member_employees[0].id
        minute.action_submit()
        self.assertEqual((self._step()['state'], self._step()['by']), ('blocked', 'Committee 1'))
        minute.with_user(self.members[0]).action_approve()
        self.assertEqual(self._step()['state'], 'done')
        minute.with_user(self.members[0]).action_reopen()
        self.assertEqual(self._step()['state'], 'blocked', "Undoing the approval unticks it.")

    def test_a_draft_call_has_no_step(self):
        self.team_call.action_back_to_draft()
        self.env.invalidate_all()
        self.assertNotIn('committee', steps(self.team_call))
        self.env['ems.erasmus.call']._cron_call_path()
        self.assertFalse(self._tasks())

    def test_the_call_goes_on_without_it_and_the_reminder_stays(self):
        call = self.team_call
        application = self.env['ems.erasmus.application']._ems_portal_get_or_create(self.call, self.student)
        application.sudo().write({'state': 'submitted'})
        self.call.sudo().date_close = fields.Datetime.now() - timedelta(minutes=5)
        self.env['ems.erasmus.call']._cron_call_path()
        self.assertEqual((self.call.state, self._current()[0], self._step()['state']), ('closed', 'admit', 'late'))
        self.assertIn(self.team, self._tasks().user_id)
        self.assertIn(self.team, self._tasks('admit').user_id)
        pending = self.env['ems.erasmus.pending'].with_user(self.team)

        def rows(section):
            return [row for row in pending.get_pending()[section] if row.get('step_key') == 'committee'
                    and row['res_id'] == self.call.id]

        first = pending.get_pending()['now']
        self.assertEqual(len(rows('todo')) + (first.get('step_key') == 'committee'), 1, "On Inici, once.")
        self.assertFalse(rows('waiting'))
        # With its thread open it waits, and its task is closed at once.
        minute = self._prepare()
        minute.action_start_meeting()
        self.env.cr.precommit.run()
        self.env.invalidate_all()
        self.assertFalse(self._tasks())
        self.assertEqual((len(rows('todo')), len(rows('waiting'))), (0, 1))
        self.assertEqual(self._current()[0], 'admit')
        self.assertTrue(call.steps_html)

    def test_a_call_published_before_gets_no_task(self):
        self.call.sudo().committee_asked = False
        self.assertEqual(self._step()['state'], 'optional')
        self.assertEqual(self._current()[0], 'applications')
        self.env['ems.erasmus.call']._cron_call_path()
        self.assertFalse(self._tasks())
        self._prepare()
        self.assertEqual(self._current(), ('committee', 'now', 'action_open_committee_minute'), "One can still be prepared or linked.")

    # --- changes of the committee --------------------------------------------------------------

    def test_the_committee_changes(self):
        minute = self._prepare()
        third = create_role_user(self, 'teacher', 'test_committee_3', name='Committee 3')
        create_role_employee(self, third, name='Committee 3', work_email='committee3@example.com')
        self.team_call.write({'panel_ids': [(2, self.call.panel_ids[1].id), (0, 0, {'user_id': third.id, 'post': 'Tutor'})]})
        self.assertEqual(self._convened(minute), {'Committee 1', 'Committee 3'})
        self.assertIn('Committee 3 (Tutor)', minute.agenda_ids.sorted('sequence')[0].name)
        self.assertFalse(self.call.committee_difference)
        minute.action_start_meeting()
        self.team_call.write({'panel_ids': [(2, self.call.panel_ids[1].id)]})
        self.env.invalidate_all()
        self.assertEqual(self._convened(minute), {'Committee 1', 'Committee 3'}, "An open thread is not touched.")
        self.assertIn('Committee 3', self.team_call.committee_difference)
        self.assertTrue(self._step()['count_text'])


@tagged('post_install', '-at_install')
class TestErasmusCommitteeAccess(ErasmusStaffCase):

    def test_a_member_gains_no_access_to_the_call(self):
        self.staff_call.invalidate_recordset()
        member = self.staff_call.with_user(self.panel_teacher)
        for name in ('committee_minute_id', 'committee_difference', 'steps_html'):
            with self.assertRaises(AccessError):
                member.read([name])

    def test_every_reader_of_the_form_opens_it(self):
        """The Secretary reads the calls but not their committee: the tab is not theirs."""
        self.staff_call.sudo().state = 'closed'
        for role in ('secretary', 'head_of_studies', 'erasmus'):
            user = create_role_user(self, role, f'test_committee_reader_{role}')
            call = self.staff_call.with_user(user)
            view = call.get_view(self.env.ref('ems.view_erasmus_call_form').id, 'form')
            self.assertEqual('name="panel_ids"' in view['arch'], role != 'secretary', role)
