from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import create_level_study_group, create_role_user, mock_outgoing_email

ENQUEUE_KEY = 'gw_emp_groups_%s'


class TestEmployeeGoogleGroups(TransactionCase):
    """Issue #708: the Google groups of the staff. Google is replaced by a dictionary of
    group address -> members, so nothing here reaches the network."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
        })
        Group = cls.env['ems.google_group']
        cls.staff, cls.vet, cls.compulsory, cls.languages, cls.computing, cls.business = [
            Group.create({'name': name, 'email': f'{name}708@example.com'})
            for name in ('staff', 'vet', 'compulsory', 'languages', 'computing', 'business')]
        Department = cls.env['hr.department']

        def department(name, groups, parent=False):
            return Department.create({
                'name': f'{name} 708', 'parent_id': parent and parent.id,
                'google_group_ids': [(6, 0, [group.id for group in groups])]})

        cls.dep_vet = department('VET', [cls.staff, cls.vet])
        cls.dep_vet.is_top_level = True
        cls.dep_compulsory = department('Compulsory', [cls.staff, cls.compulsory])
        cls.dep_languages = department('Languages', [cls.languages], cls.dep_compulsory)
        cls.dep_computing = department('Computing', [cls.computing], cls.dep_vet)
        cls.dep_business = department('Business', [cls.business], cls.dep_vet)

        cls.level, cls.study_computing, cls.group_computing = create_level_study_group(
            cls, 'GG1', study={'managing_department_id': cls.dep_computing.id})
        cls.level2, cls.study_business, cls.group_business = create_level_study_group(
            cls, 'GG2', study={'managing_department_id': cls.dep_business.id})
        cls.subject = cls.env['ems.subject'].create({
            'code': 'GG708', 'acronym': 'GG708', 'name': 'Subject 708',
            'study_ids': [(6, 0, (cls.study_computing | cls.study_business).ids)]})

    def setUp(self):
        super().setUp()
        self.members = {}
        gw = type(self.env['google.workspace.mixin'])

        def add(model, group, account):
            if group in self.refused:
                return False, 'refused'
            accounts = self.members.setdefault(group, set())
            changed = account not in accounts
            accounts.add(account)
            return changed, False

        def remove(model, group, account):
            if group in self.refused:
                return False, 'refused'
            accounts = self.members.setdefault(group, set())
            changed = account in accounts
            accounts.discard(account)
            return changed, False

        self.refused = set()
        for name, function in (('_gw_group_add_member', add), ('_gw_group_remove_member', remove)):
            patcher = patch.object(gw, name, autospec=True, side_effect=function)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, kwargs in (('_gw_groups_mode', {'return_value': 'live'}),
                             ('_gw_get_group_service', {'side_effect': AssertionError("a test must never reach Google")})):
            patcher = patch.object(gw, name, **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)

    # --- helpers ---------------------------------------------------------
    def _teacher(self, managed=True, department=None, **vals):
        number = self.env['hr.employee'].search_count([]) + 1
        return self.env['hr.employee'].create({
            'name': f'Teacher 708 {number}', 'employee_type': 'teacher',
            'department_id': (department or self.dep_languages).id,
            'work_email': f'teacher708.{number}@elpuig.xeill.net',
            'google_ws_groups_managed': managed, **vals})

    def _teach(self, teacher, group):
        return self.env['ems.teaching'].create({
            'teacher_id': teacher.id, 'group_id': group.id, 'subject_id': self.subject.id})

    def _groups_of(self, teacher):
        return self.env['ems.google_group'].with_context(active_test=False).search([]).filtered(
            lambda group: teacher.work_email in self.members.get(group.email, set()))

    def _apply(self, teacher):
        teacher._gw_apply_groups()
        return self._groups_of(teacher)

    def _jobs(self, teacher):
        # Changes queue the sync when the transaction is committed.
        self.env.cr.precommit.run()
        return self.env['queue.job'].sudo().search([('identity_key', '=', ENQUEUE_KEY % teacher.id)])

    def _forget_jobs(self):
        self.env.cr.precommit.run()
        self.env['queue.job'].sudo().search([('identity_key', '=like', 'gw_emp_groups_%')]).unlink()

    # --- which groups ----------------------------------------------------
    def test_own_department_and_the_ones_above(self):
        teacher = self._teacher()
        self.assertEqual(self._apply(teacher), self.languages | self.compulsory | self.staff)
        self.assertEqual(teacher.google_ws_group_ids, self.languages | self.compulsory | self.staff)

    def test_departments_taught_for_and_area_transferred_to(self):
        one = self._teacher()
        self._teach(one, self.group_business)
        both = self._teacher()
        self._teach(both, self.group_business)
        self._teach(both, self.group_computing)
        managed = self._teacher(transferred_area_id=self.dep_vet.id)
        own = self.languages | self.compulsory | self.staff | self.vet
        self.assertEqual(self._apply(one), own | self.business)
        self.assertEqual(self._apply(both), own | self.business | self.computing)
        self.assertEqual(self._apply(managed), own | self.vet)

    def test_a_reinforcement_group_counts_through_its_main_groups(self):
        reinforcement = self.env['ems.group'].create({
            'group_type': 'reinforcement', 'name': 'Reinforcement 708',
            'parent_group_ids': [(6, 0, self.group_computing.ids)]})
        teacher = self._teacher()
        self._teach(teacher, reinforcement)
        self.assertIn(self.computing, self._apply(teacher))

    def test_asp_staff_follow_their_department_only(self):
        department = self.env['hr.department'].create({
            'name': 'Office 708', 'google_group_ids': [(6, 0, self.business.ids)]})
        employee = self._teacher(department=department, employee_type='asp')
        self.assertEqual(self._apply(employee), self.business)

    def test_an_archived_group_is_neither_given_nor_taken_away(self):
        teacher = self._teacher()
        self._apply(teacher)
        self.languages.active = False
        newcomer = self._teacher()
        self.assertEqual(self._apply(newcomer), self.compulsory | self.staff)
        teacher.department_id = self.dep_computing
        self.assertEqual(self._apply(teacher), self.languages | self.computing | self.vet | self.staff)

    # --- changes ---------------------------------------------------------
    def test_a_change_of_department_swaps_only_what_ems_added(self):
        teacher = self._teacher()
        self._apply(teacher)
        self.members.setdefault(self.business.email, set()).add(teacher.work_email)  # by hand
        teacher.department_id = self.dep_computing
        self.assertEqual(self._apply(teacher), self.computing | self.vet | self.staff | self.business)

    def test_without_teaching_the_last_departments_are_kept(self):
        teacher = self._teacher()
        teaching = self._teach(teacher, self.group_computing)
        self._apply(teacher)
        teaching.unlink()
        self.assertIn(self.computing, self._apply(teacher))
        # With some teaching again, only that counts.
        self._teach(teacher, self.group_business)
        groups = self._apply(teacher)
        self.assertIn(self.business, groups)
        self.assertNotIn(self.computing, groups)

    def test_a_refused_group_does_not_stop_the_others_and_is_retried(self):
        teacher = self._teacher()
        self.refused = {self.compulsory.email}
        self.assertEqual(self._apply(teacher), self.languages | self.staff)
        self.assertEqual(teacher.google_ws_group_ids, self.languages | self.staff)
        self.assertIn(self.compulsory.email, teacher.message_ids[0].body)
        self.refused = set()
        self.assertIn(self.compulsory, self._apply(teacher))

    def test_nothing_to_change_posts_nothing(self):
        teacher = self._teacher()
        self._apply(teacher)
        messages = len(teacher.message_ids)
        self._apply(teacher)
        self.assertEqual(len(teacher.message_ids), messages)

    def test_existing_staff_are_left_alone(self):
        teacher = self._teacher(managed=False)
        self.assertFalse(self._apply(teacher))
        self.assertFalse(teacher.google_ws_group_ids)

    # --- suspension and reactivation -------------------------------------
    def test_suspending_leaves_the_catalog_groups_and_reactivating_returns(self):
        teacher = self._teacher(managed=False)
        for group in (self.staff.email, self.business.email, 'alumni708@example.com'):
            self.members.setdefault(group, set()).add(teacher.work_email)
        teacher.google_ws_suspended = True
        self.assertFalse(self._apply(teacher))
        # A group EMS does not list is none of its business.
        self.assertIn(teacher.work_email, self.members['alumni708@example.com'])
        self.assertEqual(teacher.google_ws_removed_group_ids, self.staff | self.business)
        self._apply(teacher)
        self.assertEqual(teacher.google_ws_removed_group_ids, self.staff | self.business)
        teacher.google_ws_suspended = False
        self.assertEqual(self._apply(teacher), self.staff | self.business)
        self.assertFalse(teacher.google_ws_removed_group_ids)

    def test_a_managed_account_comes_back_with_its_current_groups(self):
        teacher = self._teacher()
        self._apply(teacher)
        self.members.setdefault(self.business.email, set()).add(teacher.work_email)  # by hand
        teacher.google_ws_suspended = True
        self.assertFalse(self._apply(teacher))
        teacher.write({'google_ws_suspended': False, 'department_id': self.dep_computing.id})
        self.assertEqual(self._apply(teacher), self.computing | self.vet | self.staff | self.business)

    def test_suspending_while_only_simulated_uses_what_ems_added(self):
        teacher = self._teacher()
        self._apply(teacher)
        teacher.google_ws_suspended = True
        with patch.object(type(self.env['google.workspace.mixin']), '_gw_groups_mode',
                          return_value='simulated'):
            self.assertFalse(self._apply(teacher))
        self.assertEqual(teacher.google_ws_removed_group_ids, self.languages | self.compulsory | self.staff)

    def test_suspend_and_reactivate_actions_move_the_groups(self):
        teacher = self._teacher(managed=False).with_context(queue_job__no_delay=True)
        self.members.setdefault(self.staff.email, set()).add(teacher.work_email)
        teacher.action_suspend_google_account()
        self.assertFalse(self._groups_of(teacher))
        teacher.action_reactivate_google_account()
        self.assertEqual(self._groups_of(teacher), self.staff)

    def test_a_group_refused_on_reactivation_stays_pending(self):
        teacher = self._teacher(managed=False)
        for group in (self.staff.email, self.business.email):
            self.members.setdefault(group, set()).add(teacher.work_email)
        teacher.google_ws_suspended = True
        self._apply(teacher)
        teacher.google_ws_suspended = False
        self.refused = {self.business.email}
        self.assertEqual(self._apply(teacher), self.staff)
        self.assertEqual(teacher.google_ws_removed_group_ids, self.business)
        self.refused = set()
        self.assertEqual(self._apply(teacher), self.staff | self.business)
        self.assertFalse(teacher.google_ws_removed_group_ids)

    def test_deleting_the_record_leaves_the_groups_at_once(self):
        teacher = self._teacher(managed=False)
        email = teacher.work_email
        self.members.setdefault(self.staff.email, set()).add(email)
        teacher.unlink()
        self.assertNotIn(email, self.members[self.staff.email])

    # --- when it runs ----------------------------------------------------
    def test_creating_the_account_starts_keeping_its_groups(self):
        employee_class = type(self.env['hr.employee'])
        with patch.object(employee_class, '_gw_deliver_credentials', return_value=(True, True)):
            teacher = self.env['hr.employee'].create({
                'name': 'Newcomer Seven Zero', 'employee_type': 'teacher', 'private_email': 'new708@example.com',
                'department_id': self.dep_languages.id})
            teacher._gw_create_account()
        self.assertTrue(teacher.google_ws_groups_managed)
        self.assertEqual(len(self._jobs(teacher)), 1)
        self.assertTrue(self._jobs(teacher).eta)

    def test_an_adopted_account_is_not_kept(self):
        teacher = self._teacher(managed=False)
        teacher.action_create_google_account()
        self.assertFalse(teacher.google_ws_groups_managed)

    def test_changes_that_queue_the_sync(self):
        teacher = self._teacher()
        existing = self._teacher(managed=False)
        for employee in (teacher, existing):
            self._teach(employee, self.group_computing)

        def assert_queued(change, label):
            self._forget_jobs()
            change()
            self.assertEqual(len(self._jobs(teacher)), 1, label)
            self.assertFalse(self._jobs(existing), label)

        both = teacher | existing
        assert_queued(lambda: both.write({'transferred_area_id': self.dep_vet.id}), 'management transferred')
        assert_queued(lambda: both.write({'department_id': self.dep_compulsory.id}), 'department')
        assert_queued(lambda: self.study_computing.write(
            {'managing_department_id': self.dep_business.id}), 'study department')
        assert_queued(lambda: self.group_computing.write({'study_id': self.study_business.id}), 'group study')
        assert_queued(lambda: self.dep_compulsory.write(
            {'google_group_ids': [(4, self.business.id)]}), 'groups of a department above')
        assert_queued(lambda: self.dep_compulsory.write({'google_group_ids': [(5, 0, 0)]}),
                      'groups removed from a department')
        assert_queued(lambda: both.teaching_ids.unlink(), 'teaching removed')
        assert_queued(lambda: self._teach(teacher, self.group_business), 'teaching added')
        reinforcement = self.env['ems.group'].create({'group_type': 'reinforcement', 'name': 'Reinforcement 708'})
        self._teach(teacher, reinforcement)
        assert_queued(lambda: reinforcement.write(
            {'parent_group_ids': [(6, 0, self.group_computing.ids)]}), 'main groups of a reinforcement group')
        assert_queued(lambda: self.group_computing.write(
            {'subgroup_ids': [(3, reinforcement.id)]}), 'subgroup taken from a main group')

    def test_many_changes_in_one_transaction_queue_once(self):
        teacher = self._teacher()
        self._forget_jobs()
        with patch.object(type(teacher), '_gw_enqueue_groups', autospec=True) as enqueue:
            for group in (self.group_computing, self.group_business):
                self._teach(teacher, group)
            teacher.department_id = self.dep_computing
            self.env.cr.precommit.run()
        enqueue.assert_called_once()
        self.assertEqual(enqueue.call_args.args[0], teacher)

    def test_nothing_is_queued_without_the_integration_or_a_catalog(self):
        self.env.company.google_ws_enabled = False
        teacher = self._teacher()
        teacher.department_id = self.dep_computing
        self.assertFalse(self._jobs(teacher))
        self.env.company.google_ws_enabled = True
        with patch.object(type(teacher), '_gw_group_catalog', return_value=self.env['ems.google_group']):
            teacher.department_id = self.dep_business
            self.assertFalse(self._jobs(teacher))

    def test_sync_button(self):
        teacher = self._teacher()
        user = create_role_user(self, 'teacher', 'teacher_708_sync')
        with self.assertRaises(AccessError):
            teacher.with_user(user).action_sync_google_groups()
        head = create_role_user(self, 'head_of_studies', 'head_708_sync')
        teacher.with_user(head).action_sync_google_groups()
        self.assertTrue(self._groups_of(teacher))
        # An active account EMS does not keep, with nothing pending, has nothing to sync.
        with self.assertRaises(UserError):
            self._teacher(managed=False).action_sync_google_groups()

    def test_sync_button_retries_a_suspension_and_a_return(self):
        teacher = self._teacher(managed=False)
        self.members.setdefault(self.staff.email, set()).add(teacher.work_email)
        self.refused = {self.staff.email}
        teacher.google_ws_suspended = True
        self._apply(teacher)
        self.assertEqual(self._groups_of(teacher), self.staff)
        self.refused = set()
        teacher.action_sync_google_groups()
        self.assertFalse(self._groups_of(teacher))
        self.refused = {self.staff.email}
        teacher.google_ws_suspended = False
        self._apply(teacher)
        self.refused = set()
        teacher.action_sync_google_groups()
        self.assertEqual(self._groups_of(teacher), self.staff)
