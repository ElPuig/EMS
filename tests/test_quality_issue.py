# -*- coding: utf-8 -*-

from datetime import date, timedelta
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools.safe_eval import safe_eval

from .common import create_role_employee, create_role_user, mock_outgoing_email


class TestQualityIssue(TransactionCase):
    """Issue #889: risks, nonconformities, improvements, observations and change plans are one
    model. Its evolution drives its state, as in the centre's registries; its actions are the plan
    and take the record's state."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1)
        cls.process = cls.env.ref('__import__.quality_process_pc2')
        cls.responsible = create_role_user(cls, 'teacher', 'qissue.responsible@example.com', name='QIssue Responsible')
        cls.responsible_employee = cls.env['hr.employee.public'].browse(create_role_employee(cls, cls.responsible).id)
        cls.task_type = cls.env.ref('ems.mail_activity_quality_agreement')

    def _issue(self, **vals):
        return self.env['ems.quality.issue'].create({
            'type': 'om', 'description': 'The practical syllabus is hard to find', 'course_id': self.course.id,
            'process_id': self.process.id, **vals})

    def _action(self, issue, **vals):
        return self.env['ems.quality.action'].create({
            'issue_id': issue.id, 'type': 'improvement', 'name': 'Publish it on the website', 'course_id': self.course.id,
            'responsible_employee_ids': [(6, 0, self.responsible_employee.ids)], **vals})

    def _entry(self, issue, state, day, **vals):
        return self.env['ems.quality.followup'].create({
            'issue_id': issue.id, 'state': state, 'date': day, 'description': f'{state} on {day}', **vals})

    # --- Codes ----------------------------------------------------------------------------------

    def test_codes_go_per_registry_and_course(self):
        """Improvements, observations and change plans share one registry, and so one counter."""
        short = self.course.short_code
        om, obs, change = self._issue(), self._issue(type='obs'), self._issue(type='change')
        nc, risk = self._issue(type='nc', impact=5), self._issue(type='risk', impact=2, probability=3)
        for issue, prefix in ((om, 'OM'), (obs, 'OM'), (change, 'OM'), (nc, 'NC'), (risk, 'RISC')):
            self.assertTrue(issue.code.startswith(f'{prefix}-{short}-'), issue.code)
        self.assertEqual(len({om.code, obs.code, change.code}), 3)
        self.assertEqual(int(obs.code[-3:]), int(om.code[-3:]) + 1)

    def test_actions_are_numbered_within_their_record(self):
        """A record's actions take no number from the centre's agreements, whose counter must keep
        no gaps: created with the record or added later, they count within it."""
        Action = self.env['ems.quality.action']
        before = Action.create({'name': 'A staff meeting agreement', 'is_centre': True, 'course_id': self.course.id})
        nc = self._issue(type='nc', impact=5, action_ids=[
            (0, 0, {'type': 'repair', 'name': 'Fix it', 'course_id': self.course.id}),
            (0, 0, {'type': 'corrective', 'name': 'Stop it happening again', 'course_id': self.course.id})])
        self.assertEqual(sorted(nc.action_ids.mapped('code')), [f'{nc.code}/1', f'{nc.code}/2'])
        om = self._issue()
        self.assertEqual(self._action(om).code, f'{om.code}/1')
        after = Action.create({'name': 'Another staff meeting agreement', 'is_centre': True, 'course_id': self.course.id})
        self.assertEqual(int(after.code[-3:]), int(before.code[-3:]) + 1)

    def test_an_open_record_keeps_its_type_and_code(self):
        """Its code, counter and scale come from its type: nobody changes it once open."""
        nc, om = self._issue(type='nc', impact=5), self._issue()
        for issue, other in ((nc, 'om'), (om, 'nc'), (om, 'obs')):
            for vals in ({'type': other}, {'proposal_type': other}, {'code': False}, {'code': 'NC-1'}):
                with self.assertRaises(ValidationError, msg=vals):
                    issue.write(vals)
        nc.write({'type': 'nc', 'code': nc.code, 'description': 'Better worded'})
        self.assertEqual(nc.description, 'Better worded')
        proposal = self.env['ems.quality.issue'].create({'proposal_type': 'nc', 'description': 'From the short form'})
        self.assertEqual(proposal.type, 'nc')
        self.assertTrue(proposal.code.startswith('NC-'), "chosen in the short form, before it is open")

    # --- Rating ---------------------------------------------------------------------------------

    def test_rating_follows_each_registry_scale(self):
        cases = [
            ({'type': 'risk', 'impact': 2, 'probability': 4}, 8, 'low'),
            ({'type': 'risk', 'impact': 3, 'probability': 3}, 9, 'medium'),
            ({'type': 'risk', 'impact': 5, 'probability': 3}, 15, 'medium'),
            ({'type': 'risk', 'impact': 4, 'probability': 4}, 16, 'high'),
            ({'type': 'om', 'impact': 5, 'opportunity': 5}, 25, 'low'),
            ({'type': 'obs', 'impact': 5, 'opportunity': 6}, 30, 'medium'),
            ({'type': 'change', 'impact': 7, 'opportunity': 10}, 70, 'high'),
            ({'type': 'nc', 'impact': 4}, 4, 'low'),
            ({'type': 'nc', 'impact': 5}, 5, 'medium'),
            ({'type': 'nc', 'impact': 8}, 8, 'high'),
        ]
        for vals, total, rating in cases:
            issue = self._issue(**vals)
            self.assertEqual((issue.total, issue.rating), (total, rating), vals)
        self.assertFalse(self._issue().rating, "not rated until analysed")

    def test_factors_stay_within_each_scale(self):
        for vals in ({'type': 'risk', 'impact': 6, 'probability': 1}, {'type': 'risk', 'impact': 0, 'probability': 1},
                     {'type': 'om', 'impact': 11, 'opportunity': 1}, {'type': 'nc', 'impact': -1}):
            with self.assertRaises(ValidationError, msg=vals):
                self._issue(**vals)

    def test_a_factor_not_rated_yet_is_left_at_zero(self):
        self.assertEqual((self._issue(impact=5).total, self._issue(impact=5).rating), (0, False))

    # --- State, actions and evolution ---------------------------------------------------------

    def test_state_is_new_until_analysed_then_follows_its_evolution(self):
        issue = self._issue()
        self.assertEqual(issue.state, 'new')
        action = self._action(issue)
        self.assertEqual((issue.state, action.state), ('analysed', 'analysed'))
        self._entry(issue, 'review', date(2026, 3, 1))
        self._entry(issue, 'in_progress', date(2026, 1, 15))
        self.assertEqual((issue.state, action.state), ('review', 'review'), "the latest entry by date, whatever the order added")

    def test_its_actions_keep_their_task_until_the_record_closes(self):
        issue = self._issue(type='nc', impact=6)
        repair = self._action(issue, type='repair')
        corrective = self._action(issue, type='corrective')
        tasks = (repair | corrective).activity_ids.filtered(lambda task: task.activity_type_id == self.task_type)
        self.assertEqual(len(tasks), 2)
        self._entry(issue, 'closed', date(2026, 5, 1))
        self.assertEqual((repair.state, corrective.state), ('closed', 'closed'))
        self.assertFalse((repair | corrective).activity_ids.filtered(lambda task: task.activity_type_id == self.task_type))

    def test_each_type_has_the_plan_of_its_registry(self):
        """One action, or a nonconformity's repair and corrective ones, whatever way they arrive."""
        nc, om = self._issue(type='nc', impact=6), self._issue()
        repair, _corrective = self._action(nc, type='repair'), self._action(nc, type='corrective')
        improvement = self._action(om)
        for issue, action_type in ((nc, 'corrective'), (nc, 'improvement'), (om, 'improvement'), (om, 'repair')):
            with self.assertRaises(ValidationError, msg=(issue.type, action_type)), self.cr.savepoint():
                self._action(issue, type=action_type)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            repair.type = 'corrective'
        with self.assertRaises(ValidationError), self.cr.savepoint():
            om.write({'action_ids': [(0, 0, {'type': 'improvement', 'name': 'A second one', 'course_id': self.course.id})]})
        om.write({'action_ids': [(0, 0, {'type': 'improvement', 'name': 'Another', 'course_id': self.course.id}), (2, improvement.id)]})
        self.assertEqual(om.action_ids.name, 'Another', "removed, another takes its place in the same save")

    def test_changing_the_type_before_opening_it_changes_its_action(self):
        issue = self.env['ems.quality.issue'].new({'type': 'om', 'action_ids': [(0, 0, {'type': 'improvement', 'name': 'Do it'})]})
        issue.type = 'risk'
        issue._onchange_type()
        self.assertEqual(issue.action_ids.type, 'preventive')

    def test_a_follow_up_on_one_of_its_actions_is_the_record_s_evolution(self):
        issue = self._issue()
        action = self._action(issue)
        entry = self.env['ems.quality.followup'].create({'action_id': action.id, 'description': 'Published.', 'state': 'review'})
        self.assertEqual((entry.issue_id, entry.action_id), (issue, self.env['ems.quality.action']))
        self.assertEqual(issue.state, 'review')
        self.assertEqual(action.action_add_followup()['context'], {'default_issue_id': issue.id})

    def test_an_entry_belongs_to_one_thing(self):
        issue = self._issue()
        agreement = self.env['ems.quality.action'].create({'name': 'An agreement', 'course_id': self.course.id})
        with self.assertRaises(ValidationError):
            self.env['ems.quality.followup'].create({'description': 'Of nothing'})
        with self.assertRaises(ValidationError):
            self.env['ems.quality.followup'].create({'description': 'Of both', 'issue_id': issue.id, 'action_id': agreement.id})

    def test_overdue_once_a_deadline_passes_until_it_closes(self):
        """By the date alone: nothing is written the day a deadline passes."""
        today = self.env['ems.datetime_utils'].get_local_today()
        late, on_time, undated = self._issue(type='nc'), self._issue(), self._issue()
        overdue_action = self._action(late, type='repair', deadline_date=today)
        self._action(late, type='corrective', deadline_date=today + timedelta(days=30))
        self._action(on_time, deadline_date=today + timedelta(days=30))
        self._action(undated, deadline_text='June')
        issues = late | on_time | undated
        Issue, Action = self.env['ems.quality.issue'], self.env['ems.quality.action']

        def overdue():
            issues.invalidate_recordset()
            overdue_action.invalidate_recordset()
            found = Issue.search([('id', 'in', issues.ids), ('deadline_state', '=', 'late')])
            self.assertEqual(issues.filtered(lambda issue: issue.deadline_state == 'late'), found)
            self.assertEqual(Issue.search([('id', 'in', issues.ids), ('deadline_state', '=', False)]), issues - found)
            self.assertEqual(Action.search([('id', 'in', issues.action_ids.ids), ('deadline_state', '=', 'late')]),
                             issues.action_ids.filtered('deadline_state'))
            return found

        self.assertFalse(overdue(), "the deadline itself is still in time")
        with patch.object(type(self.env['ems.datetime_utils']), 'get_local_today', return_value=today + timedelta(days=1)):
            self.assertEqual(overdue(), late)
            self.assertTrue(overdue_action.deadline_state)
            self._entry(late, 'closed', today)
            self.assertFalse(overdue())

    def test_type_state_and_rating_are_sorted_by_what_they_mean(self):
        Issue = self.env['ems.quality.issue']
        unrated, low, high, medium = [self._issue(type='nc', impact=impact) for impact in (0, 2, 9, 5)]
        self.assertEqual([issue.rating for issue in (unrated, low, high, medium)], [False, 'low', 'high', 'medium'])
        rated = [('id', 'in', (unrated | low | high | medium).ids)]
        self.assertEqual(list(Issue.search(rated, order='rating desc')), [high, medium, low, unrated])
        self.assertEqual([group['rating'] for group in Issue.read_group(rated, [], ['rating'])], [False, 'low', 'medium', 'high'])

        self._entry(high, 'closed', date(2026, 10, 1))
        self._entry(low, 'in_progress', date(2026, 10, 1))
        self._entry(medium, 'review', date(2026, 10, 1))
        self.assertEqual(list(Issue.search(rated, order='state')), [unrated, low, medium, high])

        kinds = ['risk', 'nc', 'om', 'obs', 'change']
        by_type = [('id', 'in', [self._issue(type=kind).id for kind in reversed(kinds)])]
        self.assertEqual(Issue.search(by_type, order='type').mapped('type'), kinds, "as in the dashboard")
        self.assertEqual([group['type'] for group in Issue.web_read_group(by_type, [], ['type'])['groups']], kinds)
        self.assertEqual([group['type'] for group in Issue.web_read_group(by_type, [], ['type'], orderby='type desc')['groups']], kinds[::-1])

    def test_a_change_plan_may_derive_from_another_record(self):
        observation = self._issue(type='obs')
        plan = self._issue(type='change', parent_id=observation.id)
        self.assertEqual(observation.child_ids, plan)
        self.assertFalse(self._issue(type='change').parent_id, "not required")

    def test_the_staff_agreements_screen_only_lists_meeting_agreements(self):
        issue = self._issue()
        action = self._action(issue)
        agreement = self.env['ems.quality.action'].create({'name': 'An agreement', 'course_id': self.course.id})
        window = self.env.ref('ems.action_minute_agreement')
        domain = safe_eval(window.domain or '[]')
        found = self.env['ems.quality.action'].search(domain + [('id', 'in', (action | agreement).ids)])
        self.assertEqual(found, agreement)
