from unittest.mock import MagicMock, Mock, patch

from odoo.addons.ems.models.shared.google_workspace_mixin import HttpError
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import config, mute_logger

from .common import create_role_user

MIXIN_LOGGER = 'odoo.addons.ems.models.shared.google_workspace_mixin'


def google_error(status):
    return HttpError(Mock(status=status, reason='error'), b'error')


class TestGoogleGroupGuard(TransactionCase):
    """Issue #708: outside production no real Google group is ever touched."""

    def setUp(self):
        super().setUp()
        self.env.company.write({'google_ws_enabled': True, 'google_ws_dry_run': False})
        self.gw = self.env['google.workspace.mixin']
        self.params = self.env['ir.config_parameter'].sudo()
        self.params.set_param('ems.dev_google_account_allowlist', 'Test.Account@example.com, other@example.com')
        self.service = MagicMock()
        patcher = patch.object(type(self.gw), '_gw_get_group_service', return_value=self.service)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _mode(self, environment, machine='', live=False, dry_run=False):
        self.env.company.google_ws_dry_run = dry_run
        self.params.set_param('ems.environment_type', environment)
        self.params.set_param('ems.dev_google_groups_live', 'True' if live else False)
        with patch.dict(config.options, {'ems_server_role': machine}):
            return self.gw._gw_groups_mode()

    def test_modes(self):
        self.assertEqual(self._mode('production'), 'live')
        self.assertEqual(self._mode('production', dry_run=True), 'simulated')
        # A restored production copy on a development machine, before devel.sh runs.
        self.assertEqual(self._mode('production', machine='dev'), 'simulated')
        self.assertEqual(self._mode('dev'), 'simulated')
        self.assertEqual(self._mode(False), 'simulated')
        # The test mode does not depend on the dry-run, which stays on in development.
        self.assertEqual(self._mode('dev', live=True, dry_run=True), 'test')
        self.assertEqual(self._mode('production', machine='dev', live=True), 'test')

    def test_simulated_never_calls_google(self):
        with patch.object(type(self.gw), '_gw_groups_mode', return_value='simulated'):
            self.assertFalse(self.gw._gw_group_add_member('claustre@example.com', 'ada@example.com'))
            self.assertFalse(self.gw._gw_group_remove_member('claustre@example.com', 'ada@example.com'))
            self.assertFalse(self.gw._gw_group_create('claustre@example.com', 'Claustre'))
            self.assertEqual(self.gw._gw_group_lookup('claustre@example.com'), (False, False))
            self.assertIsNone(self.gw._gw_account_group_emails('ada@example.com'))
        self.assertFalse(self.service.mock_calls)

    def test_test_mode_only_reaches_test_groups_and_test_accounts(self):
        with patch.object(type(self.gw), '_gw_groups_mode', return_value='test'):
            self.assertTrue(self.gw._gw_group_add_member('claustre@example.com', 'test.account@example.com'))
            self.assertTrue(self.gw._gw_group_add_member('ems-test-claustre@example.com', 'ada@example.com'))
            self.assertTrue(self.gw._gw_group_remove_member('claustre@example.com', 'test.account@example.com'))
            self.assertTrue(self.gw._gw_group_create('claustre@example.com', 'Claustre'))
            self.assertEqual(self.gw._gw_group_lookup('claustre@example.com')[0], 'error')
            self.assertIsNone(self.gw._gw_account_group_emails('ada@example.com'))
            self.assertFalse(self.service.mock_calls)
            self.assertFalse(self.gw._gw_group_add_member('ems-test-claustre@example.com', 'test.account@example.com'))
        self.service.members.return_value.insert.assert_called_once_with(
            groupKey='ems-test-claustre@example.com',
            body={'email': 'test.account@example.com', 'role': 'MEMBER'})

    @mute_logger(MIXIN_LOGGER)
    def test_answers_of_google(self):
        insert = self.service.members.return_value.insert.return_value.execute
        delete = self.service.members.return_value.delete.return_value.execute
        with patch.object(type(self.gw), '_gw_groups_mode', return_value='live'):
            insert.side_effect = google_error(409)
            self.assertFalse(self.gw._gw_group_add_member('a@example.com', 'ada@example.com'))
            delete.side_effect = google_error(404)
            self.assertFalse(self.gw._gw_group_remove_member('a@example.com', 'ada@example.com'))
            insert.side_effect = google_error(403)
            self.assertTrue(self.gw._gw_group_add_member('a@example.com', 'ada@example.com'))
            insert.side_effect = google_error(500)
            with self.assertRaises(HttpError):
                self.gw._gw_group_add_member('a@example.com', 'ada@example.com')

    @mute_logger(MIXIN_LOGGER)
    def test_lookup_and_account_groups(self):
        get = self.service.groups.return_value.get.return_value.execute
        listing = self.service.groups.return_value.list.return_value.execute
        with patch.object(type(self.gw), '_gw_groups_mode', return_value='live'):
            self.assertEqual(self.gw._gw_group_lookup('a@example.com'), ('found', False))
            get.side_effect = google_error(404)
            self.assertEqual(self.gw._gw_group_lookup('a@example.com'), ('missing', False))
            get.side_effect = google_error(403)
            self.assertEqual(self.gw._gw_group_lookup('a@example.com')[0], 'error')
            listing.side_effect = [
                {'groups': [{'email': 'A@example.com'}], 'nextPageToken': 'next'},
                {'groups': [{'email': 'b@example.com'}]},
            ]
            self.assertEqual(self.gw._gw_account_group_emails('ada@example.com'),
                             {'a@example.com', 'b@example.com'})
            listing.side_effect = google_error(404)
            self.assertEqual(self.gw._gw_account_group_emails('ada@example.com'), set())


class TestGoogleGroup(TransactionCase):

    def setUp(self):
        super().setUp()
        self.env.company.write({'google_ws_enabled': True, 'google_ws_dry_run': True})
        self.gw = self.env['google.workspace.mixin']
        patcher = patch.object(type(self.gw), '_gw_get_group_service',
                               side_effect=AssertionError("a test must never reach Google"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _group(self, **vals):
        return self.env['ems.google_group'].create({'name': 'Staff', 'email': 'staff708@example.com', **vals})

    def _jobs(self, group):
        return self.env['queue.job'].sudo().search([('identity_key', '=', 'gw_group_check_%s' % group.id)])

    def test_address_is_normalised_and_checked(self):
        group = self._group(email='  Staff708@Example.COM ')
        self.assertEqual(group.email, 'staff708@example.com')
        self.assertEqual(len(self._jobs(group)), 1)
        with self.assertRaises(ValidationError):
            self._group(email='not an address')

    def test_address_is_unique(self):
        self._group()
        with self.assertRaises(Exception), mute_logger('odoo.sql_db'):
            self._group(email='STAFF708@example.com')
            self.env.flush_all()

    def test_a_group_in_use_keeps_its_address_and_is_not_deleted(self):
        group = self._group()
        group.email = 'renamed708@example.com'
        self.env['hr.department'].create({'name': 'Dept 708', 'google_group_ids': [(4, group.id)]})
        with self.assertRaises(UserError):
            group.email = 'other708@example.com'
        with self.assertRaises(UserError):
            group.unlink()
        group.write({'name': 'Teaching staff', 'active': False})
        self.assertEqual(group.email, 'renamed708@example.com')

    def test_check_and_create_while_simulated(self):
        group = self._group()
        with patch.object(type(self.gw), '_gw_groups_mode', return_value='simulated'):
            group.action_check_in_google()
            self.assertEqual(group.google_state, 'unchecked')
            self.assertTrue(group.google_state_message)
            group.action_create_in_google()
        self.assertEqual(group.google_state, 'found')

    def test_check_and_create_in_google(self):
        group = self._group()
        with patch.object(type(self.gw), '_gw_group_lookup', return_value=('missing', False)):
            group.action_check_in_google()
        self.assertEqual(group.google_state, 'missing')
        with patch.object(type(self.gw), '_gw_group_create', return_value='refused'):
            with self.assertRaises(UserError):
                group.action_create_in_google()
        with patch.object(type(self.gw), '_gw_group_create', return_value=False) as create, \
                patch.object(type(self.gw), '_gw_groups_mode', return_value='live'):
            group.action_create_in_google()
        create.assert_called_once_with('staff708@example.com', 'Staff')
        self.assertEqual((group.google_state, group.google_state_message), ('found', False))

    def test_only_who_manages_employees_acts_on_google(self):
        group = self._group()
        teacher = create_role_user(self, 'teacher', 'teacher_708_group')
        for action in ('action_check_in_google', 'action_create_in_google'):
            with self.assertRaises(AccessError):
                getattr(group.with_user(teacher), action)()

    def test_only_who_manages_employees_sets_a_department_groups(self):
        group = self._group()
        department = self.env['hr.department'].create({'name': 'Dept 708'})
        # Odoo's own ACL lets any internal user write a department.
        internal = create_role_user(self, 'teacher', 'internal_708_group')
        with self.assertRaises(AccessError):
            department.with_user(internal).write({'google_group_ids': [(4, group.id)]})
        head = create_role_user(self, 'head_of_studies', 'head_708_group')
        department.with_user(head).write({'google_group_ids': [(4, group.id)]})
        self.assertEqual(department.google_group_ids, group)
