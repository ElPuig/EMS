# -*- coding: utf-8 -*-

from datetime import date, timedelta
from unittest.mock import patch

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase

from ..models.quality.common import IMPORT_FLAG
from .common import create_role_employee, create_role_user, mock_outgoing_email


class TestQualityIssueRules(TransactionCase):
    """Issue #889: quality coordination, the committee, the Director and the administrator open and
    manage every record; the responsible people of its actions read it and write its evolution.
    Nobody else reaches it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1)

        def person(role, login):
            user = create_role_user(cls, role, f'qirules.{login}@example.com', name=f'QIRules {login}')
            return user, cls.env['hr.employee.public'].browse(create_role_employee(cls, user).id)

        cls.teacher, _employee = person('teacher', 'teacher')
        cls.responsible, cls.responsible_employee = person('teacher', 'responsible')
        cls.chief, _employee = person('department_chief', 'chief')
        cls.head_of_studies, _employee = person('head_of_studies', 'hos')
        cls.secretary = create_role_user(cls, 'secretary', 'qirules.secretary@example.com', name='QIRules Secretary')
        create_role_employee(cls, cls.secretary, employee_type='asp')
        cls.committee = create_role_user(cls, 'quality', 'qirules.committee@example.com', name='QIRules Committee')
        cls.coordination = create_role_user(cls, 'quality_admin', 'qirules.coordination@example.com', name='QIRules Coordination')
        cls.director, _employee = person('director', 'director')
        cls.administrator = create_role_user(cls, 'academic_admin', 'qirules.admin@example.com', name='QIRules Administrator')

        # All that a record with a plan and an evolution needs, but the plan itself.
        cls.complete = {
            'process_id': cls.env['ems.quality.process'].create({'code': 'ZR1', 'name': 'QIRules', 'kind': 'key'}).id,
            'origin_id': cls.env['ems.quality.origin'].create({'name': 'QIRules origin'}).id,
            'impact': 5, 'opportunity': 5, 'proposal_date': date(2026, 1, 10),
            'completion_criteria': 'At the end of the course', 'efficacy_criteria': 'No more cases'}
        cls.risk = cls.env['ems.quality.issue'].create({
            'type': 'risk', 'description': 'Specialist teachers do not stay', 'course_id': cls.course.id,
            **cls.complete, 'opportunity': 0, 'probability': 5})
        cls.action = cls.env['ems.quality.action'].create({
            'issue_id': cls.risk.id, 'type': 'preventive', 'name': 'Ask for the posts to be covered', 'course_id': cls.course.id,
            'responsible_employee_ids': [(6, 0, cls.responsible_employee.ids)]})

    def _bare(self, **vals):
        """A record without the rest of its data, as an imported one."""
        return self.env['ems.quality.issue'].create({'type': 'om', 'description': 'Bare', 'course_id': self.course.id, **vals})

    def _plan(self, issue, **vals):
        return self.env['ems.quality.action'].with_user(self.coordination).create({
            'issue_id': issue.id, 'name': 'Do it', 'type': 'improvement', 'course_id': self.course.id,
            'responsible_employee_ids': [(6, 0, self.responsible_employee.ids)], **vals})

    def _reads(self, user, record):
        return bool(record.with_user(user).search([('id', '=', record.id)]))

    def test_only_quality_and_the_director_open_records(self):
        for kind in ('om', 'obs', 'nc', 'risk', 'change'):
            vals = {'type': kind, 'description': f'A {kind}', 'process_id': self.complete['process_id'],
                    'origin_id': self.complete['origin_id']}
            for user in (self.teacher, self.responsible, self.chief, self.head_of_studies, self.secretary):
                with self.assertRaises(AccessError, msg=f'{kind} {user.name}'):
                    self.env['ems.quality.issue'].with_user(user).create(vals)
            for user in (self.committee, self.coordination, self.director, self.administrator):
                self.assertEqual(self.env['ems.quality.issue'].with_user(user).create(vals).state, 'new', user.name)

    def test_the_responsible_people_save_the_follow_up_dialog(self):
        """As the web client saves it: the dialog does not send what the entry is about (it is read-only, or
        not in it), so that comes only from the defaults in its context."""
        agreement = self.env['ems.quality.action'].create({
            'name': 'A meeting agreement', 'course_id': self.course.id, 'responsible_employee_ids': [(6, 0, self.responsible_employee.ids)]})
        for action, owner in ((self.action, {'issue_id': self.risk}), (agreement, {'action_id': agreement})):
            dialog = action.with_user(self.responsible).action_add_followup()
            entry = self.env[dialog['res_model']].with_user(self.responsible).with_context(dialog['context']).create(
                {'date': date(2026, 1, 20), 'state': 'in_progress', 'description': 'Half done'})
            self.assertEqual({name: entry[name] for name in ('issue_id', 'action_id') if entry[name]}, owner, action.name)
            self.assertEqual(action.state, 'in_progress', action.name)

    def test_risks_reach_only_quality_and_the_people_answering_for_them(self):
        """Their actions neither: a record's action hangs off no scope, not even the centre's, which
        the whole staff reads."""
        for user in (self.teacher, self.chief, self.secretary):
            self.assertFalse(self._reads(user, self.risk), user.name)
            self.assertFalse(self._reads(user, self.action), user.name)
        self.assertTrue(self._reads(self.responsible, self.action))
        self.assertFalse(self.action.is_centre)

    def test_only_whoever_manages_the_records_has_their_menu(self):
        menus = self.env.ref('ems.menu_quality_issues') + self.env.ref('ems.menu_quality_dashboard')
        for user, sees in ((self.teacher, False), (self.chief, False), (self.secretary, False), (self.committee, True),
                           (self.coordination, True), (self.director, True), (self.administrator, True)):
            visible = self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()
            self.assertEqual([menu.id in visible for menu in menus], [sees, sees], user.name)

    def test_my_processes_are_those_of_the_posts_the_user_holds(self):
        """The Records screen opens on them. A record with no process yet falls to quality coordination."""
        role = self.env['ems.role'].create({'name': 'QIRules post', 'employee_type': 'teacher',
                                            'employee_ids': [(6, 0, self.env['hr.employee.public'].search([('user_id', '=', self.director.id)]).ids)]})
        Process = self.env['ems.quality.process']
        owned = Process.create({'code': 'ZQ1', 'name': 'Owned', 'kind': 'key', 'owner_role_id': role.id})
        other = Process.create({'code': 'ZQ2', 'name': 'Somebody else\'s', 'kind': 'key'})
        Issue = self.env['ems.quality.issue']
        records = Issue.browse()
        for process in (owned, other, Process):
            records |= Issue.create({'description': 'My processes', 'course_id': self.course.id, 'process_id': process.id})
        in_owned, _in_other, unassigned = records
        for user, mine in ((self.director, in_owned), (self.committee, Issue), (self.coordination, unassigned)):
            as_user = records.with_user(user)
            found = as_user.search([('id', 'in', records.ids), ('is_my_process', '=', True)])
            self.assertEqual(found, mine, user.name)
            self.assertEqual(as_user.filtered('is_my_process'), mine, user.name)
            self.assertEqual(as_user.search([('id', 'in', records.ids), ('is_my_process', '=', False)]), records - mine, user.name)

    def test_the_responsible_people_of_its_actions_write_its_evolution(self):
        self.assertTrue(self._reads(self.responsible, self.risk))
        entry = self.env['ems.quality.followup'].with_user(self.responsible).create({
            'issue_id': self.risk.id, 'state': 'in_progress', 'description': 'Asked the territorial services.'})
        self.assertTrue(self._reads(self.responsible, entry))
        self.assertFalse(self._reads(self.teacher, entry))
        with self.assertRaises(AccessError):
            self.risk.with_user(self.responsible).write({'impact': 1})

    def test_the_flags_of_ems_own_flows_cannot_be_sent_by_rpc(self):
        """The import and the minutes write entries without telling anybody; a context sent by the
        client does not get that."""
        for flag in (IMPORT_FLAG, 'ems_quality_minute_entry'):
            with patch.object(type(self.env['ems.quality.followup']), '_ems_queue_notices') as queue:
                self.env['ems.quality.followup'].with_user(self.responsible).with_context(**{flag: True}).create(
                    {'issue_id': self.risk.id, 'description': f'Sent with {flag}'})
                self.assertTrue(queue.called, flag)

    def _entry(self, day, user=None, **vals):
        return self.env['ems.quality.followup'].with_user(user or self.responsible).create({
            'issue_id': self.risk.id, 'date': day, 'description': f'Entry of {day}', **vals})

    def test_an_entry_has_a_real_date_that_is_not_in_the_future(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        for wrong in (date(204, 6, 30), today + timedelta(days=1)):
            for user in (self.responsible, self.coordination, self.administrator):
                with self.assertRaises(ValidationError, msg=f'{wrong} {user.name}'):
                    self._entry(wrong, user)
        entry = self._entry(today)
        for wrong in (date(204, 6, 30), today + timedelta(days=1)):
            with self.assertRaises(ValidationError):
                entry.write({'date': wrong})

    def test_a_new_entry_is_never_dated_before_one_already_there(self):
        self._entry(date(2026, 3, 10))
        with self.assertRaises(ValidationError):
            self._entry(date(2026, 3, 9))
        with self.assertRaises(ValidationError):
            self.env['ems.quality.followup'].with_user(self.responsible).create({
                'action_id': self.action.id, 'date': date(2026, 3, 9), 'description': 'Reported on its action'})
        self._entry(date(2026, 3, 10), state='review')
        self._entry(date(2026, 3, 12), state='closed')
        self.assertEqual(self.risk.state, 'closed')

    def test_correcting_a_date_keeps_the_entries_in_order(self):
        first, second, third = (self._entry(date(2026, 3, day)) for day in (10, 15, 20))
        second.write({'date': date(2026, 3, 18)})
        third.write({'date': date(2026, 3, 25)})
        for entry, day in ((second, 9), (second, 26), (first, 19), (third, 17)):
            with self.assertRaises(ValidationError, msg=f'{entry.date} -> {day}'):
                entry.write({'date': date(2026, 3, day)})

    def test_an_entry_moved_to_another_record_follows_its_order(self):
        other = self.env['ems.quality.issue'].create({'description': 'Another', 'course_id': self.course.id, **self.complete})
        self._plan(other)
        self._entry(date(2026, 3, 10), self.coordination)
        entry = self._entry(date(2026, 3, 1), self.coordination, issue_id=other.id)
        with self.assertRaises(ValidationError):
            entry.write({'issue_id': self.risk.id})

    def test_what_a_minute_writes_keeps_the_date_of_the_meeting(self):
        """A minute is written up days after the meeting, when somebody may already have reported
        progress; prepared for a meeting to come, its entry does not stop today's."""
        today = self.env['ems.datetime_utils'].get_local_today()
        self._entry(today - timedelta(days=1))
        for day in (today - timedelta(days=5), today + timedelta(days=5)):
            self.env['ems.quality.followup'].with_user(self.responsible).sudo().create({
                'issue_id': self.risk.id, 'date': day, 'description': 'Reviewed in the meeting'})
        self.assertTrue(self._entry(today))

    def test_quality_and_the_director_manage_every_record(self):
        record = self._bare()
        for user in (self.committee, self.coordination, self.director, self.administrator):
            self.assertTrue(self._reads(user, record), user.name)
            self.risk.with_user(user).write({'analysis': f'Checked by {user.name}'})
            self.env['ems.quality.followup'].with_user(user).create({
                'issue_id': self.risk.id, 'description': f'Reviewed by {user.name}'})
            self.action.with_user(user).write({'name': f'Planned by {user.name}', 'deadline_text': 'June'})

    # --- What each phase needs ------------------------------------------------------------------

    def test_quality_opens_a_record_with_its_process_and_origin(self):
        Issue = self.env['ems.quality.issue'].with_user(self.coordination)
        for vals in ({}, {'process_id': self.complete['process_id']}, {'origin_id': self.complete['origin_id']}):
            with self.assertRaises(ValidationError, msg=vals):
                Issue.create({'description': 'Opened by quality', 'course_id': self.course.id, **vals})
        issue = Issue.create({'description': 'Opened by quality', 'process_id': self.complete['process_id'],
                              'origin_id': self.complete['origin_id']})
        self.assertEqual((issue.state, bool(issue.course_id), bool(issue.entry_date)), ('new', True, True))
        with self.assertRaises(ValidationError):
            issue.origin_id = False

    def test_a_plan_needs_the_record_analysed_and_somebody_to_answer_for_it(self):
        record = self._bare()
        needed = ('process_id', 'origin_id', 'impact', 'opportunity', 'proposal_date')
        for name in needed:
            record.sudo().write({key: self.complete[key] for key in needed} | {name: False})
            with self.assertRaises(ValidationError, msg=name), self.cr.savepoint():
                self._plan(record)
        record.write(self.complete)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._plan(record, responsible_employee_ids=False)
        action = self._plan(record)
        for changed, vals in ((record, {'impact': 0}), (action, {'responsible_employee_ids': [(5,)]})):
            with self.assertRaises(ValidationError, msg=vals), self.cr.savepoint():
                changed.with_user(self.coordination).write(vals)

    def test_an_evolution_needs_the_whole_plan(self):
        """Checked once the form is saved, whatever the order its lines are written in."""
        issue = self.env['ems.quality.issue'].with_user(self.coordination).create({
            'type': 'nc', 'description': 'An unsigned record', **self.complete, 'opportunity': 0})
        answers = {'responsible_employee_ids': [(6, 0, self.responsible_employee.ids)], 'course_id': self.course.id}
        entry = {'followup_ids': [(0, 0, {'description': 'Started'})]}
        with self.assertRaises(ValidationError), self.cr.savepoint():
            issue.write({'action_ids': [(0, 0, {'type': 'repair', 'name': 'Sign it', **answers})]})
        issue.write({'analysis': 'No control', 'action_ids': [(0, 0, {'type': 'repair', 'name': 'Sign it', **answers})]})
        with self.assertRaises(ValidationError, msg="the corrective action"), self.cr.savepoint():
            issue.write(entry)
        plan = {'action_ids': [(0, 0, {'type': 'corrective', 'name': 'Check them', **answers})]}
        with self.assertRaises(ValidationError), self.cr.savepoint():
            issue.write({**entry, **plan, 'efficacy_criteria': False})
        issue.write({**entry, **plan})
        self.assertEqual(issue.state, 'in_progress')
        with self.assertRaises(ValidationError), self.cr.savepoint():
            issue.action_ids[0].unlink()

    def test_nobody_writes_what_ems_works_out(self):
        """The form shows them read-only; an RPC call must not close a record without saying why."""
        action = self.risk.action_ids[0]
        for record, vals in ((self.risk, {'state': 'closed'}), (self.risk, {'total': 1}), (action, {'state': 'closed'}),
                             (action, {'code': 'FORGED'})):
            with self.assertRaises(AccessError, msg=vals), self.cr.savepoint():
                record.with_user(self.coordination).write(vals)
        for vals in ({'state': 'closed'}, {'code': 'FORGED'}):
            with self.assertRaises(AccessError, msg=vals), self.cr.savepoint():
                self.env['ems.quality.issue'].with_user(self.coordination).create({'description': 'Forged', **self.complete, **vals})

    def test_quality_discards_a_record_without_a_plan(self):
        record = self._bare()
        Followup = self.env['ems.quality.followup'].with_user(self.coordination)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            Followup.create({'issue_id': record.id, 'description': 'Started'})
        with self.assertRaises(AccessError), self.cr.savepoint():
            Followup.with_user(self.teacher).create({'issue_id': record.id, 'state': 'closed', 'description': 'Never mind'})
        entry = Followup.create({'issue_id': record.id, 'state': 'closed', 'description': 'Already done elsewhere'})
        self.assertEqual(record.state, 'closed')
        with self.assertRaises(ValidationError), self.cr.savepoint():
            entry.write({'state': 'review'})

    def test_an_incomplete_imported_record_asks_for_the_rest_on_its_next_entry(self):
        self.risk.efficacy_criteria = False
        self.env['ems.quality.followup'].create({'issue_id': self.risk.id, 'date': date(2026, 1, 15), 'description': 'Imported'})
        self.risk.with_user(self.coordination).write({'description': 'Better worded'})
        for user in (self.coordination, self.responsible):
            with self.assertRaises(ValidationError, msg=user.name), self.cr.savepoint():
                self._entry(date(2026, 1, 20), user)
            with self.assertRaises(ValidationError, msg="nor by claiming the check is done"), self.cr.savepoint():
                self.env['ems.quality.followup'].with_user(user).with_context(ems_quality_phase_checked=True).create({
                    'issue_id': self.risk.id, 'description': 'Forged'})
        self.risk.with_user(self.coordination).write({'efficacy_criteria': 'No more cases'})
        self.assertTrue(self._entry(date(2026, 1, 20)))

    def test_an_entry_is_signed_by_whoever_writes_it(self):
        Employee = self.env['hr.employee.public']
        other = Employee.search([('user_id', '=', self.teacher.id)], limit=1)
        entry = self.env['ems.quality.followup'].with_user(self.responsible).create({
            'issue_id': self.risk.id, 'description': 'Signed as somebody else', 'author_employee_id': other.id})
        self.assertEqual(entry.author_employee_id.user_id, self.responsible)
        with self.assertRaises(AccessError):
            entry.with_user(self.coordination).write({'author_employee_id': other.id})
        entry.with_user(self.coordination).write({'description': 'Better worded'})
        self.assertEqual(entry.author_employee_id.user_id, self.responsible, "correcting it does not sign it")

    def test_what_the_form_does_not_offer_is_refused_by_rpc_too(self):
        """The responsible people only report progress; nobody changes the type of an open record. A
        direct write does not get round it."""
        for user in (self.teacher, self.responsible):
            with self.assertRaises(AccessError, msg=user.name):
                self.risk.with_user(user).write({'description': 'Something easier'})
            with self.assertRaises(AccessError, msg=user.name):
                self.env['ems.quality.action'].with_user(user).create({
                    'issue_id': self.risk.id, 'name': 'My own plan', 'type': 'preventive', 'course_id': self.course.id})
        with self.assertRaises(AccessError):
            self.action.with_user(self.responsible).write({'name': 'Something easier'})
        for user in (self.coordination, self.director, self.administrator):
            with self.assertRaises(ValidationError, msg=user.name):
                self.risk.with_user(user).write({'type': 'obs'})
        self.assertEqual((self.risk.type, self.risk.action_ids), ('risk', self.action))
