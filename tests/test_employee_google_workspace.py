import base64
import importlib.util
import os
from unittest.mock import MagicMock, Mock, patch

from dateutil.relativedelta import relativedelta
from psycopg2.errors import LockNotAvailable

from odoo.addons.ems.models.shared.google_workspace_mixin import (
    GW_DEACTIVATION_DELAY_DAYS,
    HttpError,
)
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger
from .common import capture_template_emails, create_role_user, mock_outgoing_email, next_student_id


class TestEmployeeGoogleWorkspace(TransactionCase):
    """Backend tests for the staff (teachers/ASP) Google Workspace integration.

    Everything runs in dry-run so no real Google API call is performed, and the
    credential delivery (PDF render + email) is patched out to keep the tests
    isolated from wkhtmltopdf / mail.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'google_ws_enabled': True,
            'google_ws_dry_run': True,
            'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_teacher': '/claustro/doble-factor-autenticación',
            'google_ws_ou_asp': '/pas',
            'google_ws_ou_staff_suspended': '/claustro/bajas',
        })

    def _new_teacher(self, **vals):
        base = {'name': 'Ada Lovelace King', 'employee_type': 'teacher'}
        base.update(vals)
        return self.env['hr.employee'].create(base)

    # --- what the screen shows read only (issue #1025) -------------------
    def test_what_the_form_shows_read_only_rpc_refuses_too(self):
        teacher = self._new_teacher(work_email='ada.guard@elpuig.xeill.net')
        teacher.write({'active': False})
        scheduled = teacher.google_ws_deactivation_date
        self.assertTrue(scheduled)
        for role in ('head_of_studies', 'director', 'secretary', 'tac', 'academic_admin'):
            as_user = teacher.with_user(create_role_user(self, role, f'test_gw_emp_guard_{role}'))
            for values in ({'google_ws_deactivation_date': False},
                           {'google_ws_deactivation_date': scheduled + relativedelta(days=1)},
                           {'google_ws_suspended': True},
                           {'google_ws_state': 'none'},
                           {'google_ws_missing_notice_sent': True},
                           {'google_ws_groups_managed': True},
                           {'google_ws_group_ids': [(5, 0, 0)]},
                           {'google_ws_removed_group_ids': [(5, 0, 0)]},
                           {'google_ws_taught_department_ids': [(5, 0, 0)]},
                           {'google_credentials_pdf': base64.b64encode(b'%PDF forged')},
                           {'google_credentials_filename': 'forged.pdf'}):
                self.env.invalidate_all()
                with self.subTest(role=role, values=values), self.assertRaises(AccessError):
                    as_user.write(values)
        self.assertEqual(teacher.google_ws_deactivation_date, scheduled)

    def test_new_employee_cannot_be_given_the_read_only_values(self):
        admin = create_role_user(self, 'academic_admin', 'test_gw_emp_guard_create')
        Employee = self.env['hr.employee'].with_user(admin)
        date = fields.Date.today()
        for Model, values in ((Employee, {'google_ws_deactivation_date': date}),
                              (Employee, {'google_ws_suspended': True}),
                              (Employee.with_context(default_google_ws_deactivation_date=date), {})):
            with self.subTest(values=values, context=Model.env.context), self.assertRaises(AccessError):
                Model.create(dict(values, name='Forged Person', employee_type='teacher'))
        employee = Employee.create({'name': 'Plain Person', 'employee_type': 'teacher'})
        self.assertFalse(employee.sudo().google_ws_deactivation_date)

    def test_the_editable_google_fields_and_the_cancel_button_still_work(self):
        teacher = self._new_teacher(work_email='ada.edit@elpuig.xeill.net')
        teacher.write({'active': False})
        admin = create_role_user(self, 'academic_admin', 'test_gw_emp_guard_edit')
        as_admin = teacher.with_user(admin)
        as_admin.write({'google_ws_login': 'ada', 'google_ws_manual_email': True,
                        'google_ws_deactivation_date': fields.Date.to_string(teacher.google_ws_deactivation_date)})
        as_admin.action_cancel_scheduled_deactivation()
        self.assertFalse(teacher.google_ws_deactivation_date)

    def test_only_who_manages_the_accounts_may_act_on_them_by_rpc(self):
        # The buttons' groups only hide them: each public method re-checks the caller.
        teacher = self._new_teacher(private_email='ada@example.com', work_email='ada.act@elpuig.xeill.net')
        actions = ('action_create_google_account', 'action_create_ems_user', 'action_relink_google_signin',
                   'action_suspend_google_account', 'action_reactivate_google_account',
                   'action_sync_google_account_name', 'action_cancel_scheduled_deactivation')
        for role in ('teacher', 'head_of_studies', 'secretary', 'tac'):
            user = create_role_user(self, role, f'test_gw_emp_act_{role}')
            for action in actions:
                if user.has_group('hr.group_hr_user'):
                    continue
                self.env.invalidate_all()
                with self.subTest(role=role, action=action), self.assertRaises(AccessError):
                    getattr(teacher.with_user(user), action)()
        self.assertFalse(teacher.google_ws_suspended)
        admin = create_role_user(self, 'academic_admin', 'test_gw_emp_act_admin')
        admin.email = 'gw.admin@example.com'  # signs the chatter note
        teacher.with_user(admin).action_suspend_google_account()
        self.assertTrue(teacher.google_ws_suspended)

    # --- readiness -----------------------------------------------------
    def test_missing_fields_requires_personal_email(self):
        teacher = self._new_teacher()
        self.assertIn('Personal email', teacher._gw_missing_fields())
        self.assertFalse(teacher._gw_ready())

    def test_ready_with_personal_email(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        self.assertFalse(teacher._gw_missing_fields())
        self.assertTrue(teacher._gw_ready())

    def test_nif_is_optional(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        self.assertFalse(teacher._gw_missing_fields())

    # --- google_ws_state (single source of truth for header buttons) ---
    def test_state_none_for_non_teaching_staff(self):
        # employee_type only accepts 'teacher'/'asp'; unset (False) covers any other staff.
        employee = self.env['hr.employee'].create({'name': 'Admin Staff'})
        self.assertEqual(employee.google_ws_state, 'none')

    def test_state_none_without_work_email(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        self.assertEqual(teacher.google_ws_state, 'none')

    def test_state_manual_pending(self):
        teacher = self._new_teacher(google_ws_manual_email=True)
        self.assertEqual(teacher.google_ws_state, 'manual_pending')

    def test_state_pending_user_when_email_without_linked_user(self):
        teacher = self._new_teacher(work_email='ada.pending@elpuig.xeill.net')
        self.assertFalse(teacher.user_id)
        self.assertEqual(teacher.google_ws_state, 'pending_user')

    def test_state_active_once_user_linked(self):
        teacher = self._new_teacher(work_email='ada.active@elpuig.xeill.net')
        teacher.action_create_ems_user()
        self.assertTrue(teacher.user_id)
        self.assertEqual(teacher.google_ws_state, 'active')

    def test_state_suspended(self):
        teacher = self._new_teacher(
            work_email='ada.suspended@elpuig.xeill.net', google_ws_suspended=True)
        self.assertEqual(teacher.google_ws_state, 'suspended')

    # --- chatter notifications ------------------------------------------
    def test_create_without_personal_email_notifies_chatter(self):
        teacher = self._new_teacher()
        messages = teacher.message_ids.mapped('body')
        self.assertTrue(any('Personal email' in b for b in messages))

    def test_notification_not_duplicated_on_further_writes(self):
        teacher = self._new_teacher()
        count_before = len(teacher.message_ids)
        teacher.write({'name': 'Ada Lovelace King Jr.'})
        count_after = len(teacher.message_ids)
        self.assertEqual(count_before, count_after)

    def test_no_notification_once_ready(self):
        teacher = self._new_teacher()
        self.assertTrue(any('Personal email' in b for b in teacher.message_ids.mapped('body')))
        # queue_job__no_delay makes with_delay() run synchronously so the
        # write-triggered creation is directly observable in this test.
        with patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)):
            teacher.with_context(queue_job__no_delay=True).write({'private_email': 'ada@example.com'})
        # once ready, the account is created (work_email set) instead of re-notifying
        self.assertTrue(teacher.work_email)

    def test_no_notification_for_manual_email_employees(self):
        teacher = self._new_teacher(google_ws_manual_email=True)
        messages = teacher.message_ids.mapped('body')
        self.assertFalse(any('Personal email' in b for b in messages))

    # --- login candidates ---------------------------------------------
    def test_split_name(self):
        teacher = self._new_teacher(name='Ada Lovelace')
        self.assertEqual(teacher._gw_split_name(), ('Ada', 'Lovelace'))

    def test_login_candidates_suggested_first(self):
        teacher = self._new_teacher(google_ws_login='Ada.Lovelace')
        self.assertEqual(teacher._gw_login_candidates()[0], 'adalovelace')

    def test_login_candidates_accepts_domain(self):
        # A suggested value pasted WITH the domain keeps only the local part.
        teacher = self._new_teacher(google_ws_login='jdoe@elpuig.xeill.net')
        self.assertEqual(teacher._gw_login_candidates()[0], 'jdoe')

    def test_manual_email_blocks_autocreation(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', google_ws_manual_email=True)
        self.assertFalse(teacher._gw_ready())

    def test_login_candidates_fallback_from_name(self):
        teacher = self._new_teacher(name='Ada Lovelace King')
        candidates = teacher._gw_login_candidates()
        # initial(name)+surname1, +initial(surname2), then numeric differentiators
        self.assertEqual(candidates[0], 'alovelace')
        self.assertEqual(candidates[1], 'alovelacek')
        self.assertIn('alovelacek01', candidates)
        # dedup preserves order / no repeats
        self.assertEqual(len(candidates), len(set(candidates)))

    # --- creation flow -------------------------------------------------
    def test_create_dry_run_sets_work_email_from_suggested(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', google_ws_login='jdoe')
        with patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)):
            teacher._gw_create_account()
        self.assertEqual(teacher.work_email, 'jdoe@elpuig.xeill.net')

    def test_create_dry_run_fallback_email(self):
        teacher = self._new_teacher(name='Ada Lovelace', private_email='ada@example.com')
        with patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)):
            teacher._gw_create_account()
        self.assertEqual(teacher.work_email, 'alovelace@elpuig.xeill.net')

    def test_switching_a_vacancy_to_named_identifies_it_and_queues_the_account(self):
        teacher = self._new_vacancy('X9')
        self.assertFalse(self._creation_jobs(teacher))

        # What the form saves when the staffing type is switched and the person's data filled in.
        teacher.write({'staffing_type': 'named', 'name': 'Ada Lovelace King',
                       'private_email': 'ada@example.com'})

        self.assertFalse(teacher.schedule_import_code)
        self.assertFalse(teacher.pending_identification)
        self.assertEqual(teacher.staffing_type, 'named')
        self.assertTrue(any('X9' in body for body in teacher.message_ids.mapped('body')))
        self.assertEqual(len(self._creation_jobs(teacher)), 1)
        with patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)):
            teacher._gw_create_account()
        self.assertTrue(teacher.work_email)

    def test_button_refuses_a_vacancy(self):
        teacher = self.env['hr.employee'].create({
            'name': 'Pending teacher (X10)',
            'employee_type': 'teacher',
            'schedule_import_code': 'X10',
        })
        with self.assertRaises(UserError):
            teacher.action_create_google_account()
        self.assertTrue(teacher.pending_identification)

    def test_adopt_existing_corporate_email_does_nothing(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada.existing@elpuig.xeill.net')
        with patch.object(type(teacher), '_gw_deliver_credentials') as deliver:
            teacher.action_create_google_account()
        deliver.assert_not_called()
        self.assertEqual(teacher.work_email, 'ada.existing@elpuig.xeill.net')

    def test_adopt_existing_corporate_email_clears_pending_identification(self):
        # Bug found while investigating #378: action_create_google_account's "adopt"
        # branch (work_email already corporate) used to return via action_create_ems_user()
        # before ever reaching the schedule_import_code-clearing logic, leaving a pending
        # teacher stuck even though a real EMS account now exists for them.
        teacher = self.env['hr.employee'].create({
            'name': 'Pending teacher (X11)',
            'employee_type': 'teacher',
            'schedule_import_code': 'X11',
            'private_email': 'ada@example.com',
            'work_email': 'ada.adopted@elpuig.xeill.net',
        })
        self.assertTrue(teacher.pending_identification)

        teacher.action_create_google_account()

        self.assertTrue(teacher.user_id)
        self.assertFalse(teacher.schedule_import_code)
        self.assertFalse(teacher.pending_identification)
        self.assertTrue(any('X11' in body for body in teacher.message_ids.mapped('body')))

    # --- button vs automatic creation (#582) ----------------------------
    # The button used to create the account itself while the automatic job did the same, and
    # both ended up creating one each. Now there is one job, a hidden button while it lasts,
    # and a row lock before Google.
    def _creation_jobs(self, teacher):
        return self.env['queue.job'].search([('identity_key', '=', teacher._gw_create_job_key())])

    def test_button_queues_the_same_job_instead_of_creating(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        self.assertEqual(len(self._creation_jobs(teacher)), 1)  # the automatic creation
        with patch.object(type(teacher), '_gw_deliver_credentials') as deliver:
            action = teacher.action_create_google_account()
            teacher.action_create_google_account()
        deliver.assert_not_called()
        self.assertFalse(teacher.work_email)
        self.assertEqual(len(self._creation_jobs(teacher)), 1)
        self.assertEqual(action['tag'], 'display_notification')

    def test_button_hidden_while_the_creation_is_queued_or_running(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        job = self._creation_jobs(teacher)
        self.assertTrue(teacher.google_ws_creation_pending)
        # queue_job's own deduplication ignores a started job: the flag must not.
        for state, pending in (('started', True), ('failed', False), ('done', False)):
            with self.subTest(state=state):
                self.env.cr.execute("UPDATE queue_job SET state = %s WHERE id = %s", [state, job.id])
                teacher.invalidate_recordset(['google_ws_creation_pending'])
                self.assertEqual(teacher.google_ws_creation_pending, pending)

    def test_creation_stops_before_google_when_the_record_is_locked(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        self.company.google_ws_dry_run = False
        mixin = type(self.env['google.workspace.mixin'])
        with patch.object(mixin, '_gw_lock_for_creation', side_effect=LockNotAvailable), \
                patch.object(mixin, '_gw_get_service') as service, \
                self.assertRaises(LockNotAvailable):
            teacher._gw_create_account()
        service.assert_not_called()
        self.assertFalse(teacher.work_email)

    def test_lock_for_creation_holds_the_row(self):
        # A committed row nothing else in this transaction touches, so a second connection
        # sees it and can only fail on the lock taken here.
        user = self.env.ref('base.public_user')
        self.env['google.workspace.mixin']._gw_lock_for_creation(user)
        with self.registry.cursor() as other_cr, mute_logger('odoo.sql_db'), \
                self.assertRaises(LockNotAvailable):
            other_cr.execute("SELECT 1 FROM res_users WHERE id = %s FOR UPDATE NOWAIT", [user.id])

    # --- an account left in Google by a creation that never reached EMS (#876) ---------------
    # Google keeps the account even when the transaction that created it is rolled back (a
    # failed or retried job), so the address answers 409 from then on.
    def _taken_service(self, teacher, accounts):
        """A Directory API fake where inserting any address in `accounts` answers 409 and
        get() returns its data (None: 403, an account this role cannot read)."""
        service = MagicMock()
        users = service.users.return_value

        def insert(body):
            request = MagicMock()
            if body['primaryEmail'] in accounts:
                request.execute.side_effect = self._http_error(409)
            else:
                request.execute.return_value = {'id': 'new-id'}
            return request

        def get(userKey):
            request = MagicMock()
            if accounts.get(userKey):
                request.execute.return_value = dict(
                    {'id': 'old-id', 'primaryEmail': userKey,
                     'orgUnitPath': self.company.google_ws_ou_teacher,
                     'recoveryEmail': teacher.private_email,
                     'lastLoginTime': '1970-01-01T00:00:00.000Z'}, **accounts[userKey])
            else:
                request.execute.side_effect = self._http_error(403)
            return request

        users.insert.side_effect = insert
        users.get.side_effect = get
        return service

    def _http_error(self, status):
        error = HttpError(Mock(status=status, reason='refused'), b'')
        error.resp = Mock(status=status)
        return error

    def _create_against(self, accounts, **vals):
        self.company.google_ws_dry_run = False
        teacher = self._new_teacher(private_email='ada@example.com', google_ws_login='ada', **vals)
        service = self._taken_service(teacher, accounts)
        with patch.object(type(self.env['google.workspace.mixin']), '_gw_get_service',
                          return_value=service), \
                patch.object(type(teacher), '_gw_deliver_credentials',
                             return_value=(True, True)) as deliver:
            teacher._gw_create_account()
        return teacher, service.users.return_value, deliver

    def test_account_left_by_an_earlier_attempt_is_recovered(self):
        teacher, users, deliver = self._create_against(
            {'ada@elpuig.xeill.net': {'recoveryEmail': 'Ada@Example.com'}})
        self.assertEqual(teacher.work_email, 'ada@elpuig.xeill.net')
        self.assertEqual(teacher.user_id.login, 'ada@elpuig.xeill.net')
        self.assertEqual(users.insert.call_count, 1)  # no second account
        # Nobody has the password of the first attempt: a new one, delivered as usual.
        password = users.patch.call_args.kwargs['body']['password']
        deliver.assert_called_once_with('ada@elpuig.xeill.net', password)
        self.assertTrue(teacher.google_ws_groups_managed)

    def test_recovered_account_already_in_use_keeps_its_password(self):
        teacher, users, deliver = self._create_against(
            {'ada@elpuig.xeill.net': {'lastLoginTime': '2026-11-27T08:00:00.000Z'}})
        self.assertEqual(teacher.work_email, 'ada@elpuig.xeill.net')
        self.assertTrue(teacher.user_id)
        users.patch.assert_not_called()
        deliver.assert_not_called()
        self.assertFalse(teacher.google_ws_groups_managed)

    def test_taken_address_of_someone_else_gets_the_next_candidate(self):
        others = {
            'another personal email': {'recoveryEmail': 'someone@example.com'},
            'no recovery email': {'recoveryEmail': False},
            'another organizational unit': {'orgUnitPath': '/alumnes'},
            'an alias of another account': {'primaryEmail': 'other@elpuig.xeill.net'},
            'not readable': None,
        }
        for number, (case, account) in enumerate(others.items()):
            with self.subTest(case):
                login = 'taken%s' % number
                self.company.google_ws_dry_run = False
                teacher = self._new_teacher(name='Ada Taken %s' % number,
                                            private_email='ada@example.com', google_ws_login=login)
                service = self._taken_service(teacher, {'%s@elpuig.xeill.net' % login: account})
                with patch.object(type(self.env['google.workspace.mixin']), '_gw_get_service',
                                  return_value=service), \
                        patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)):
                    teacher._gw_create_account()
                self.assertTrue(teacher.work_email)
                self.assertNotEqual(teacher.work_email, '%s@elpuig.xeill.net' % login)
                service.users.return_value.patch.assert_not_called()

    def test_open_forms_are_reloaded_once_the_account_exists(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        with patch.object(type(teacher), '_gw_deliver_credentials', return_value=(True, True)), \
                patch.object(type(self.env['res.users']), '_bus_send') as bus_send:
            teacher._gw_create_account()
        bus_send.assert_any_call(
            'reload_request', {'model': 'hr.employee', 'record_id': teacher.id, 'message': ''})

    # --- vacancies pending identification (#584) -------------------------
    def _new_vacancy(self, code, **vals):
        # What the form creates with the staffing type set to a vacancy.
        base = {'name': 'Vacancy %s' % code, 'employee_type': 'teacher',
                'staffing_type': 'vacancy', 'schedule_import_code': code}
        base.update(vals)
        return self.env['hr.employee'].create(base)

    def test_vacancy_needs_no_personal_email_and_gets_no_account(self):
        teacher = self._new_vacancy('X12')
        self.assertTrue(teacher.pending_identification)
        self.assertEqual(teacher.staffing_type, 'vacancy')
        self.assertFalse(self._creation_jobs(teacher))
        # Missing data is expected on a vacancy: no "missing required data" note either.
        self.assertFalse(teacher.google_ws_missing_notice_sent)

    def test_vacancy_without_a_name_takes_its_code(self):
        # The form doesn't require a name on a vacancy; resource.resource does.
        teacher = self._new_vacancy(' X19 ', name=False)
        self.assertEqual(teacher.name, 'X19')

    def test_vacancy_with_a_personal_email_still_gets_no_account(self):
        teacher = self._new_vacancy('X13', private_email='someone@example.com')
        self.assertFalse(teacher._gw_ready())
        self.assertFalse(self._creation_jobs(teacher))

    def test_vacancy_needs_its_code(self):
        with self.assertRaises(ValidationError):
            self._new_vacancy(False)

    def test_only_teachers_can_be_vacancies(self):
        with self.assertRaises(ValidationError):
            self._new_vacancy('X14', employee_type='asp')

    def test_vacancy_code_is_unique_among_active_teachers(self):
        first = self._new_vacancy('X15')
        with self.assertRaises(ValidationError):
            self._new_vacancy(' x15 ')
        first.write({'active': False})
        second = self._new_vacancy(' x15 ')
        self.assertEqual(second.schedule_import_code, 'x15')

    def test_staffing_type_follows_the_code(self):
        # A schedule importer's placeholder only sets the code, never the staffing type.
        placeholder = self.env['hr.employee'].create({
            'name': 'Pending teacher (X16)', 'employee_type': 'teacher',
            'schedule_import_code': 'X16'})
        self.assertEqual(placeholder.staffing_type, 'vacancy')
        self.assertEqual(self._new_teacher().staffing_type, 'named')

    def test_schedule_importer_finds_a_vacancy_created_on_the_form(self):
        vacancy = self._new_vacancy('x17')
        importer = self.env['ems.working_schedules_import_wizard']
        self.assertEqual(importer._get_or_create_pending_teacher('X17'), vacancy)

    def test_identity_confirmation_is_translated(self):
        teacher = self._new_vacancy('X18')
        teacher.with_context(lang='ca_ES').write({'staffing_type': 'named'})
        self.assertTrue(any(
            'Identitat confirmada' in body for body in teacher.message_ids.mapped('body')))

    def test_switching_a_named_teacher_without_code_posts_nothing(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        count_before = len(teacher.message_ids)
        teacher.write({'staffing_type': 'named'})
        self.assertEqual(len(teacher.message_ids), count_before)

    def test_named_teacher_cannot_become_a_vacancy(self):
        # The form hides the selector once the teacher is named; the server refuses it too.
        teacher = self._new_teacher(private_email='ada@example.com')
        with self.assertRaises(ValidationError):
            teacher.write({'staffing_type': 'vacancy', 'schedule_import_code': 'X20'})
        with self.assertRaises(ValidationError):
            teacher.write({'schedule_import_code': 'X20'})
        identified = self._new_vacancy('X21')
        identified.write({'staffing_type': 'named', 'private_email': 'grace@example.com'})
        with self.assertRaises(ValidationError):
            identified.write({'staffing_type': 'vacancy', 'schedule_import_code': 'X21'})

    def test_vacancy_code_can_still_be_changed(self):
        vacancy = self._new_vacancy('X22')
        vacancy.write({'schedule_import_code': 'X23'})
        self.assertEqual(vacancy.schedule_import_code, 'X23')

    def test_non_corporate_work_email_not_overwritten(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@gmail.com')
        with patch.object(type(teacher), '_gw_deliver_credentials') as deliver:
            teacher.action_create_google_account()
        deliver.assert_not_called()
        self.assertEqual(teacher.work_email, 'ada@gmail.com')

    def test_missing_personal_email_raises(self):
        teacher = self._new_teacher(name='Grace Hopper')
        with self.assertRaises(UserError):
            teacher.action_create_google_account()

    # --- collisions ----------------------------------------------------
    def test_email_used_by_other_employee(self):
        self._new_teacher(name='Other One', work_email='taken@elpuig.xeill.net')
        teacher = self._new_teacher(name='Second Two', private_email='s@example.com')
        self.assertTrue(teacher._gw_email_used_in_ems('taken@elpuig.xeill.net'))

    def test_email_used_by_student(self):
        self.env['res.partner'].create({
            'name': 'Student X',
            'contact_type': 'student', 'student_id': next_student_id(),
            'student_email': 'shared@elpuig.xeill.net',
        })
        teacher = self._new_teacher(private_email='s@example.com')
        self.assertTrue(teacher._gw_email_used_in_ems('shared@elpuig.xeill.net'))

    # --- suspend / reactivate -----------------------------------------
    def test_suspend_dry_run(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        teacher.action_suspend_google_account()
        self.assertTrue(teacher.google_ws_suspended)

    def test_reactivate_dry_run(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net',
            google_ws_suspended=True)
        teacher.action_reactivate_google_account()
        self.assertFalse(teacher.google_ws_suspended)

    def test_suspend_is_idempotent(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net',
            google_ws_suspended=True)
        # already suspended: stays suspended, no error
        teacher.action_suspend_google_account()
        self.assertTrue(teacher.google_ws_suspended)

    def test_unlink_suspends_google_account(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        with patch.object(type(teacher), '_gw_suspend_account', autospec=True) as suspend:
            teacher.unlink()
        suspend.assert_called_once_with(teacher)

    def test_unlink_without_account_does_not_call_suspend(self):
        teacher = self._new_teacher(private_email='ada@example.com')
        with patch.object(type(teacher), '_gw_suspend_account', autospec=True) as suspend:
            teacher.unlink()
        suspend.assert_not_called()

    # --- rename (issue #542) -------------------------------------------
    def _rename_calls(self, teacher, vals):
        """Write `vals` with the queue run synchronously; return the rename job's mock."""
        with patch.object(type(teacher), '_gw_rename_account', autospec=True) as sync:
            teacher.with_context(queue_job__no_delay=True).write(vals)
        return sync

    def test_rename_syncs_the_google_account_name(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        sync = self._rename_calls(teacher, {'name': 'Ada Byron King'})
        sync.assert_called_once_with(teacher)

    def test_rename_without_account_does_not_sync(self):
        # No personal email: not ready, so the write cannot create the account first.
        teacher = self._new_teacher()
        self._rename_calls(teacher, {'name': 'Ada Byron King'}).assert_not_called()

    def test_rename_with_non_corporate_email_does_not_sync(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@example.com')
        self._rename_calls(teacher, {'name': 'Ada Byron King'}).assert_not_called()

    def test_other_writes_do_not_sync_the_name(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        self._rename_calls(teacher, {'mobile_phone': '600000000'}).assert_not_called()

    def test_rename_with_integration_disabled_does_not_sync(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        self.company.google_ws_enabled = False
        self._rename_calls(teacher, {'name': 'Ada Byron King'}).assert_not_called()

    def _sync_name_with_service(self, teacher, service):
        self.company.google_ws_dry_run = False
        with patch.object(type(self.env['google.workspace.mixin']), '_gw_get_service',
                          return_value=service):
            teacher.action_sync_google_account_name()

    def test_sync_name_patches_given_and_family_name(self):
        teacher = self._new_teacher(
            name='Ada Byron King', private_email='ada@example.com',
            work_email='ada@elpuig.xeill.net')
        service = MagicMock()
        self._sync_name_with_service(teacher, service)
        __, kwargs = service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'ada@elpuig.xeill.net')
        self.assertEqual(kwargs['body'], {
            'name': {'givenName': 'Ada', 'familyName': 'Byron King'}})

    def test_sync_name_on_a_missing_account_is_reported_not_raised(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        service = MagicMock()
        service.users.return_value.patch.return_value.execute.side_effect = HttpError(
            Mock(status=404), b'Not Found')
        self._sync_name_with_service(teacher, service)
        self.assertIn('could not be renamed', teacher.message_ids[0].body)

    def test_sync_name_message_is_translated(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        self._sync_name_with_service(teacher.with_context(lang='ca_ES'), MagicMock())
        self.assertIn("S'ha canviat el nom del compte", teacher.message_ids[0].body)

    def test_sync_name_dry_run_calls_no_service(self):
        teacher = self._new_teacher(
            private_email='ada@example.com', work_email='ada@elpuig.xeill.net')
        with patch.object(type(self.env['google.workspace.mixin']), '_gw_get_service') as service:
            teacher.action_sync_google_account_name()
        service.assert_not_called()

    # --- permissions ---------------------------------------------------
    def test_teacher_cannot_manage_employees(self):
        teacher_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Plain Teacher (GW)',
            'login': 'plain_teacher_gw',
            'groups_id': [(4, self.env.ref('ems.group_teacher').id)],
        })
        with self.assertRaises(AccessError):
            self.env['hr.employee'].with_user(teacher_user).create({
                'name': 'Nope', 'employee_type': 'teacher',
            })

    # --- migration: backfill google_ws_suspended (18.0.0.22.0) ---------------

    @classmethod
    def _load_post_migrate_module(cls):
        path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'migrations', '18.0.0.22.0', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_post_migrate_18_0_0_22_0', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_migration_backfills_suspended_for_archived_employee(self):
        archived = self._new_teacher(
            name='Migration GW Archived', private_email='migration.gw@example.com',
            work_email='migration.gw@elpuig.xeill.net', active=False)
        # Still active: must be left untouched.
        active_teacher = self._new_teacher(
            name='Migration GW Active', private_email='migration.gw2@example.com',
            work_email='migration.gw2@elpuig.xeill.net')
        # Archived but never had a corporate email: nothing to mark.
        no_email = self._new_teacher(
            name='Migration GW No Email', private_email='migration.gw3@example.com', active=False)

        migration = self._load_post_migrate_module()
        migration._backfill_google_ws_suspended(self.env)
        for employee in (archived, active_teacher, no_email):
            employee.invalidate_recordset()

        self.assertTrue(archived.google_ws_suspended)
        self.assertFalse(active_teacher.google_ws_suspended)
        self.assertFalse(no_email.google_ws_suspended)


class TestEmployeeGoogleWorkspaceLifecycle(TransactionCase):
    """Issue #388: archiving a member of staff opens a 30-day grace period before
    the Google account is suspended, instead of suspending it straight away.

    Everything runs in dry-run so no real Google API call is performed, and the
    warning email is patched out at the template level.
    """

    def _today(self):
        """The company-local day the code schedules lifecycle dates from (context_today), not
        date.today(), which is UTC in Odoo and is a day behind right after local midnight."""
        return self.env['ems.datetime_utils'].get_local_today()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'google_ws_enabled': True,
            'google_ws_dry_run': True,
            'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_teacher': '/claustro/doble-factor-autenticación',
            'google_ws_ou_staff_suspended': '/claustro/bajas',
        })
        # No real SMTP: the grace-period warning goes through a mail.template.
        patcher = patch(
            'odoo.addons.base.models.ir_mail_server.IrMailServer.send_email')
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def _new_teacher(self, **vals):
        base = {
            'name': 'Ada Lovelace King',
            'employee_type': 'teacher',
            'private_email': 'ada@example.com',
            'work_email': 'alovelace@elpuig.xeill.net',
        }
        base.update(vals)
        return self.env['hr.employee'].create(base)

    # --- scheduling on archive -------------------------------------------

    def test_archive_schedules_deactivation_instead_of_suspending(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        self.assertEqual(
            teacher.google_ws_deactivation_date,
            self._today() + relativedelta(days=GW_DEACTIVATION_DELAY_DAYS))
        self.assertFalse(
            teacher.google_ws_suspended,
            "Archiving must not suspend the account before the grace period ends")

    def test_archive_sends_the_warning_email(self):
        teacher = self._new_teacher()
        with patch.object(type(self.env['mail.template']), 'send_mail') as send_mail:
            teacher.write({'active': False})
        send_mail.assert_called_once()

    def test_archive_without_account_schedules_nothing(self):
        teacher = self._new_teacher(work_email=False)
        teacher.write({'active': False})
        self.assertFalse(teacher.google_ws_deactivation_date)

    def test_archive_twice_keeps_the_first_date(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        first = teacher.google_ws_deactivation_date
        teacher.google_ws_deactivation_date = first - relativedelta(days=5)
        teacher.write({'active': False})
        self.assertEqual(teacher.google_ws_deactivation_date, first - relativedelta(days=5))

    # --- cancelling -------------------------------------------------------

    def test_unarchive_cancels_the_schedule(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        teacher.write({'active': True})
        self.assertFalse(teacher.google_ws_deactivation_date)

    def test_manual_cancel_button(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        teacher.action_cancel_scheduled_deactivation()
        self.assertFalse(teacher.google_ws_deactivation_date)

    def test_cancelling_tells_the_employee(self):
        """Issue #728: unarchiving and the button both send the cancellation to the addresses
        that got the warning; nothing goes out when nothing was scheduled."""
        for cancel in ('unarchive', 'button'):
            with self.subTest(cancel=cancel):
                teacher = self._new_teacher(name=f'Ada Cancel {cancel}', work_email=f'ada.{cancel}@elpuig.xeill.net')
                teacher.write({'active': False})
                sent = capture_template_emails(self)
                if cancel == 'unarchive':
                    teacher.write({'active': True})
                else:
                    teacher.action_cancel_scheduled_deactivation()
                self.assertIn(('ems.mail_template_google_deactivation_cancelled_employee', teacher.id,
                               f'ada@example.com,ada.{cancel}@elpuig.xeill.net'), sent())
        teacher = self._new_teacher(name='Ada Cancel None', work_email='ada.none@elpuig.xeill.net')
        sent = capture_template_emails(self)
        teacher.action_cancel_scheduled_deactivation()
        self.assertFalse(sent())

    def test_reactivating_a_suspended_account_tells_the_employee(self):
        """Issue #728: only an account that was really suspended gets the reactivation email."""
        teacher = self._new_teacher(google_ws_suspended=True)
        sent = capture_template_emails(self)
        teacher.action_reactivate_google_account()
        self.assertEqual(sent(), [('ems.mail_template_google_reactivated_employee', teacher.id,
                                   'ada@example.com,alovelace@elpuig.xeill.net')])
        sent = capture_template_emails(self)
        teacher.action_reactivate_google_account()
        self.assertFalse(sent(), "an account that was not suspended needs no email")

    def test_suspending_clears_the_schedule(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        teacher.action_suspend_google_account()
        self.assertTrue(teacher.google_ws_suspended)
        self.assertFalse(teacher.google_ws_deactivation_date)

    # --- the cron ---------------------------------------------------------

    def test_cron_suspends_only_when_the_date_has_arrived(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        # Only this teacher counts: the database may hold other employees already due.
        with patch.object(type(teacher), '_gw_enqueue_suspend', autospec=True) as enqueue:
            self.env['hr.employee']._gw_cron_process_lifecycle()
        self.assertNotIn(teacher, enqueue.call_args.args[0])

    def test_cron_suspends_once_the_date_is_reached(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        teacher.google_ws_deactivation_date = self._today()
        self.env['hr.employee'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertTrue(teacher.google_ws_suspended)

    def test_cron_ignores_active_employees(self):
        teacher = self._new_teacher()
        teacher.google_ws_deactivation_date = self._today()
        self.env['hr.employee'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertFalse(teacher.google_ws_suspended)

    def test_cron_is_idempotent(self):
        teacher = self._new_teacher()
        teacher.write({'active': False})
        teacher.google_ws_deactivation_date = self._today()
        self.env['hr.employee'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        with patch.object(type(teacher), '_gw_suspend_account') as suspend:
            self.env['hr.employee'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        suspend.assert_not_called()

    # --- hard delete keeps the old immediate behaviour --------------------

    def test_unlink_still_suspends_immediately(self):
        teacher = self._new_teacher()
        with patch.object(
                type(teacher), '_gw_suspend_account', autospec=True) as suspend:
            teacher.unlink()
        suspend.assert_called_once()


class TestEmployeeGooglePasswordReset(TransactionCase):
    """Issue #595: "Reset Google password" on the employee form, and the credentials PDF kept on
    the form (latest only, unreadable outside the roles that manage the account). Dry-run unless a
    test switches it off; outgoing email mocked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.company = cls.env.company
        cls.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_teacher': '/claustro', 'google_ws_ou_asp': '/pas',
        })
        cls.teacher = cls.env['hr.employee'].create({
            'name': 'Reset Password Teacher', 'employee_type': 'teacher',
            'private_email': 'reset.teacher@example.com', 'work_email': 'reset.teacher@elpuig.xeill.net',
        })
        cls.teacher.action_create_ems_user()
        cls.tac = create_role_user(cls, 'tac', 'test_tac_emp_gw_reset')

    def _reset(self, user, employee=None):
        employee = (employee or self.teacher).with_user(user)
        with patch.object(type(self.teacher), '_gw_deliver_credentials', autospec=True,
                          return_value=(True, True)) as deliver:
            employee.action_reset_google_password()
        return deliver

    def _patch_pdf(self, content):
        return patch('odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf',
                     return_value=(content, 'pdf'))

    def test_hr_roles_reset_and_deliver_new_credentials(self):
        for role in ('tac', 'head_of_studies', 'secretary', 'academic_admin'):
            user = self.tac if role == 'tac' else create_role_user(self, role, f'test_{role}_emp_gw_reset')
            with self.subTest(role=role):
                deliver = self._reset(user)
                deliver.assert_called_once()
                __, email, password = deliver.call_args.args
                self.assertEqual(email, 'reset.teacher@elpuig.xeill.net')
                self.assertGreaterEqual(len(password), 12)
                note = self.teacher.message_ids[:1]
                self.assertIn('reset.teacher@elpuig.xeill.net', note.body)
                self.assertEqual(note.author_id, user.partner_id)

    def test_other_roles_cannot_reset(self):
        for role in ('teacher', 'tutor'):
            user = create_role_user(self, role, f'test_{role}_emp_gw_reset')
            with self.subTest(role=role), self.assertRaises(AccessError):
                self._reset(user)

    def test_reset_while_the_ems_user_is_missing(self):
        pending = self.env['hr.employee'].create({
            'name': 'Reset Pending Teacher', 'employee_type': 'teacher',
            'work_email': 'reset.pending@elpuig.xeill.net',
        })
        self.assertEqual(pending.google_ws_state, 'pending_user')
        self._reset(self.tac, pending).assert_called_once()

    def test_reset_requires_an_account_in_google(self):
        without_account = self.env['hr.employee'].create({
            'name': 'Reset No Account', 'employee_type': 'teacher', 'private_email': 'no.account@example.com',
        })
        suspended = self.env['hr.employee'].create({
            'name': 'Reset Suspended', 'employee_type': 'teacher',
            'work_email': 'reset.suspended@elpuig.xeill.net', 'google_ws_suspended': True,
        })
        for employee in (without_account, suspended):
            with self.subTest(employee=employee.name), self.assertRaises(UserError):
                self._reset(self.tac, employee)

    def test_reset_sends_the_password_to_google(self):
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service):
            deliver = self._reset(self.tac)
        __, kwargs = mock_service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'reset.teacher@elpuig.xeill.net')
        self.assertEqual(kwargs['body'], {
            'password': deliver.call_args.args[2], 'changePasswordAtNextLogin': True,
        })

    def test_google_refusal_is_reported_and_keeps_the_old_pdf(self):
        self.teacher.sudo().write({
            'google_credentials_pdf': base64.b64encode(b'old pdf'),
            'google_credentials_filename': 'old.pdf',
        })
        mock_service = Mock()
        # HttpError falls back to a plain Exception when the Google libraries are missing.
        error = HttpError(Mock(status=403), b'Not Authorized') if HttpError is not Exception else HttpError('403')
        mock_service.users.return_value.patch.return_value.execute.side_effect = error
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service), \
                mute_logger('odoo.addons.ems.models.shared.google_workspace_mixin'), \
                self.assertRaises(UserError):
            self._reset(self.tac)
        self.assertEqual(base64.b64decode(self.teacher.google_credentials_pdf), b'old pdf')

    def test_reset_sends_the_reset_email_not_the_welcome(self):
        """Issue #728: the person already had the account, so the reset email says so."""
        self.assertIs(self._reset(self.tac).call_args.kwargs.get('reset'), True)
        for reset, xmlid in ((True, 'ems.mail_template_google_password_reset_employee'),
                             (False, 'ems.mail_template_google_welcome_employee')):
            with self.subTest(reset=reset), self._patch_pdf(b'%PDF'):
                sent = capture_template_emails(self)
                self.teacher._gw_deliver_credentials('reset.teacher@elpuig.xeill.net', 'Secret123', reset=reset)
                self.assertEqual([email[0] for email in sent()], [xmlid])

    def test_credentials_pdf_replaces_the_previous_one(self):
        Attachment = self.env['ir.attachment']
        for content in (b'%PDF first', b'%PDF second'):
            with self._patch_pdf(content):
                self.teacher._gw_deliver_credentials('reset.teacher@elpuig.xeill.net', 'Secret123')
        self.assertEqual(base64.b64decode(self.teacher.google_credentials_pdf), b'%PDF second')
        self.assertTrue(self.teacher.google_credentials_filename.endswith('.pdf'))
        stored = Attachment.search([
            ('res_model', '=', 'hr.employee'), ('res_id', '=', self.teacher.id),
            ('res_field', '=', 'google_credentials_pdf')])
        self.assertEqual(len(stored), 1)
        loose = Attachment.search([
            ('res_model', '=', 'hr.employee'), ('res_id', '=', self.teacher.id), ('res_field', '=', False)])
        self.assertFalse(loose, "the PDF must not also be a loose attachment anybody can read")

    def test_credentials_pdf_is_hidden_from_other_roles(self):
        with self._patch_pdf(b'%PDF secret'):
            self.teacher._gw_deliver_credentials('reset.teacher@elpuig.xeill.net', 'Secret123')
        teacher_user = create_role_user(self, 'teacher', 'test_teacher_emp_gw_pdf')
        with self.assertRaises(AccessError):
            self.teacher.with_user(teacher_user).read(['google_credentials_pdf'])
        self.assertTrue(self.teacher.with_user(self.tac).google_credentials_pdf)

    def test_loose_pdfs_are_adopted_into_the_field(self):
        Attachment = self.env['ir.attachment']
        other = self.env['hr.employee'].create({'name': 'Adopt Other', 'employee_type': 'teacher'})

        def loose(employee, name, content):
            return Attachment.create({
                'name': name, 'res_model': 'hr.employee', 'res_id': employee.id,
                'datas': base64.b64encode(content), 'mimetype': 'application/pdf',
            })

        older = loose(self.teacher, f'Credencials_Google_{self.teacher.id}.pdf', b'%PDF older')
        newer = loose(self.teacher, f'Credencials_Google_{self.teacher.id}.pdf', b'%PDF newer')
        older.create_date = '2026-09-28 19:09:55'
        newer.create_date = '2026-10-02 14:55:46'
        unrelated = loose(self.teacher, 'contract.pdf', b'%PDF contract')

        self.env['hr.employee']._ems_adopt_loose_credentials_pdfs()

        self.assertEqual(base64.b64decode(self.teacher.google_credentials_pdf), b'%PDF newer')
        self.assertFalse((older | newer).exists())
        self.assertTrue(unrelated.exists())
        self.assertFalse(other.google_credentials_pdf)
