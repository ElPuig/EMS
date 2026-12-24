# -*- coding: utf-8 -*-

from datetime import date, timedelta

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email


class TestQualityIssueRules(TransactionCase):
    """Issue #889: any teacher proposes an improvement or an observation and follows their own
    proposal; nonconformities start at Department Chief; the responsible people of a record's
    actions write its evolution; quality coordination, the committee, the Director and the
    administrator manage every record. Risks reach nobody else."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1)

        def person(role, login):
            user = create_role_user(cls, role, f'qirules.{login}@example.com', name=f'QIRules {login}')
            return user, cls.env['hr.employee.public'].browse(create_role_employee(cls, user).id)

        cls.teacher, _employee = person('teacher', 'teacher')
        cls.other_teacher, _employee = person('teacher', 'other')
        cls.responsible, cls.responsible_employee = person('teacher', 'responsible')
        cls.chief, _employee = person('department_chief', 'chief')
        cls.secretary = create_role_user(cls, 'secretary', 'qirules.secretary@example.com', name='QIRules Secretary')
        create_role_employee(cls, cls.secretary, employee_type='asp')
        cls.committee = create_role_user(cls, 'quality', 'qirules.committee@example.com', name='QIRules Committee')
        cls.coordination = create_role_user(cls, 'quality_admin', 'qirules.coordination@example.com', name='QIRules Coordination')
        cls.director, _employee = person('director', 'director')
        cls.administrator = create_role_user(cls, 'academic_admin', 'qirules.admin@example.com', name='QIRules Administrator')

        cls.risk = cls.env['ems.quality.issue'].create({
            'type': 'risk', 'description': 'Specialist teachers do not stay', 'course_id': cls.course.id,
            'impact': 5, 'probability': 5})
        cls.action = cls.env['ems.quality.action'].create({
            'issue_id': cls.risk.id, 'type': 'preventive', 'name': 'Ask for the posts to be covered', 'course_id': cls.course.id,
            'responsible_employee_ids': [(6, 0, cls.responsible_employee.ids)]})

    def _propose(self, user, kind='om'):
        return self.env['ems.quality.issue'].with_user(user).create({
            'type': kind, 'description': f'Proposal by {user.name}', 'course_id': self.course.id})

    def _reads(self, user, record):
        return bool(record.with_user(user).search([('id', '=', record.id)]))

    def test_a_teacher_proposes_and_follows_their_own_improvement(self):
        proposal = self._propose(self.teacher)
        self._propose(self.teacher, 'obs')
        self.assertTrue(self._reads(self.teacher, proposal))
        self.assertFalse(self._reads(self.other_teacher, proposal), "a proposal is its author's and quality's")
        proposal.with_user(self.teacher).write({'description': 'Better worded'})

    def test_once_analysed_the_proposal_is_read_only_for_its_author(self):
        proposal = self._propose(self.teacher)
        self.env['ems.quality.action'].with_user(self.coordination).create({
            'issue_id': proposal.id, 'name': 'Do it', 'type': 'improvement', 'course_id': self.course.id})
        self.assertEqual(proposal.state, 'analysed')
        self.assertTrue(self._reads(self.teacher, proposal))
        with self.assertRaises(AccessError):
            proposal.with_user(self.teacher).write({'description': 'Changed after the analysis'})

    def test_a_teacher_opens_neither_nonconformities_nor_risks(self):
        for kind in ('nc', 'risk', 'change'):
            with self.assertRaises(AccessError, msg=kind):
                self._propose(self.teacher, kind)

    def test_a_department_chief_opens_a_nonconformity(self):
        nonconformity = self._propose(self.chief, 'nc')
        self.assertTrue(self._reads(self.chief, nonconformity))

    def test_the_secretariat_proposes_an_improvement(self):
        self.assertTrue(self._reads(self.secretary, self._propose(self.secretary)))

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
        in_owned, in_other, unassigned = records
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
        other = self.env['ems.quality.issue'].create({'type': 'risk', 'description': 'Another', 'course_id': self.course.id})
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
        proposal = self._propose(self.teacher)
        for user in (self.committee, self.coordination, self.director, self.administrator):
            self.assertTrue(self._reads(user, proposal), user.name)
            self.risk.with_user(user).write({'analysis': f'Checked by {user.name}'})
            self.env['ems.quality.followup'].with_user(user).create({
                'issue_id': self.risk.id, 'description': f'Reviewed by {user.name}'})
            self.action.with_user(user).write({'name': f'Planned by {user.name}', 'deadline_text': 'June'})

    def test_what_the_form_does_not_offer_is_refused_by_rpc_too(self):
        """The short form offers a teacher only improvements and observations and no plan; the
        record's responsible people only its progress. A direct write does not get round it."""
        proposal = self._propose(self.teacher)
        with self.assertRaises(AccessError):
            proposal.with_user(self.teacher).write({'type': 'risk'})
        with self.assertRaises(AccessError):
            self.env['ems.quality.action'].with_user(self.teacher).create({
                'issue_id': proposal.id, 'name': 'My own plan', 'type': 'improvement', 'course_id': self.course.id})
        with self.assertRaises(AccessError):
            self.action.with_user(self.responsible).write({'name': 'Something easier'})
        for user in (self.teacher, self.coordination, self.director, self.administrator):
            with self.assertRaises(ValidationError, msg=user.name):
                proposal.with_user(user).write({'type': 'obs'})
        self.assertEqual(proposal.type, 'om')
        self.assertFalse(proposal.action_ids)
