from datetime import date
from unittest.mock import Mock, patch

from dateutil.relativedelta import relativedelta
from psycopg2.errors import LockNotAvailable

from odoo.addons.ems.models.shared.google_workspace_mixin import (
    GW_DEACTIVATION_DELAY_DAYS,
    GW_DELETION_DELAY_DAYS,
    HttpError,
)
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase

from .common import (
    capture_template_emails,
    create_head_of_studies_branch, create_level_study_group, create_role_employee, create_role_user,
    mock_outgoing_email, next_student_id,
)


class TestStudentGoogleWorkspace(TransactionCase):
    """Backend tests for the student Google Workspace integration.

    Everything runs in dry-run so no real Google API call is performed, and the
    credential delivery (PDF render + email) is patched out to keep the tests
    isolated from wkhtmltopdf / mail. google_ws_state (all 3 states) and the
    google_ws_suspended migration backfill are already covered by
    tests/test_exit_management.py — not duplicated here.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'google_ws_enabled': True,
            'google_ws_dry_run': True,
            'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_minor': '/alumnos',
            'google_ws_ou_adult': '/alumnos/+18',
            'google_ws_ou_suspended': '/alumnos/bajas',
        })

    def _new_student(self, **vals):
        base = {
            'name': 'Laia Puig Roca', 'firstname': 'Laia', 'lastname': 'Puig Roca',
            'contact_type': 'student', 'student_id': '1234567890',
            'email': 'laia.personal@example.com',
            'birth_date': date.today() - relativedelta(years=15),  # minor by default
        }
        base.update(vals)
        # A missing IDALU (issue #460) can no longer be created directly - only a legacy row
        # predating the rule can be in that state. Simulate it the same way
        # tests/test_contact.py's own _student_created_before_the_rule() does: create with a
        # real one, then null it out via SQL, bypassing the create()-time requirement on purpose.
        missing_student_id = base['student_id'] is False
        if missing_student_id:
            base['student_id'] = '0000000000'
        student = self.env['res.partner'].create(base)
        if missing_student_id:
            self.env.cr.execute("UPDATE res_partner SET student_id = NULL WHERE id = %s", [student.id])
            student.invalidate_recordset(['student_id'])
        return student

    # --- readiness -----------------------------------------------------

    def test_missing_fields_requires_idalu_and_email(self):
        student = self._new_student(student_id=False, email=False)
        missing = student._gw_missing_fields()
        self.assertIn('IDALU', missing)
        self.assertIn('Personal email', missing)

    def test_birth_date_not_required(self):
        # Deliberate: account creation must not wait for the birth date (GEDAC
        # import has none yet) — missing birth_date alone must not block readiness.
        student = self._new_student(birth_date=False)
        self.assertFalse(student._gw_missing_fields())
        self.assertTrue(student._gw_ready())

    def test_ready_with_required_fields(self):
        student = self._new_student()
        self.assertFalse(student._gw_missing_fields())
        self.assertTrue(student._gw_ready())

    def test_not_ready_for_non_student(self):
        applicant = self._new_student(contact_type='applicant')
        self.assertFalse(applicant._gw_ready())

    # --- email candidates -----------------------------------------------

    def test_email_candidates_strategy(self):
        student = self._new_student(
            firstname='Juan', lastname='Morote Puente',
            student_id='123456789', birth_date=date(2006, 1, 1),
        )
        candidates = student._gw_email_candidates()
        self.assertEqual(candidates[0], 'jmorote')
        self.assertEqual(candidates[1], 'jmorotep')
        self.assertIn('jmorotep06', candidates)
        self.assertIn('jmorotep89', candidates)
        self.assertIn('jmorotep6789', candidates)
        # dedup preserves order / no repeats
        self.assertEqual(len(candidates), len(set(candidates)))

    def test_email_candidates_single_surname(self):
        student = self._new_student(firstname='Ada', lastname='Lovelace', student_id='11')
        candidates = student._gw_email_candidates()
        self.assertEqual(candidates[0], 'alovelace')

    def test_email_used_by_other_student(self):
        self._new_student(student_id='2000001', student_email='taken@elpuig.xeill.net')
        student = self._new_student(student_id='2000002')
        self.assertTrue(student._gw_email_used_in_ems('taken@elpuig.xeill.net'))

    # --- creation flow ---------------------------------------------------

    def test_create_dry_run_sets_student_email(self):
        student = self._new_student()
        with patch.object(type(student), '_gw_deliver_credentials', return_value=(True, True)):
            student._gw_create_account()
        self.assertTrue(student.student_email)
        self.assertTrue(student.student_email.endswith('@elpuig.xeill.net'))

    def test_create_minor_uses_minor_ou(self):
        student = self._new_student(birth_date=date.today() - relativedelta(years=15))
        with patch.object(type(student), '_gw_deliver_credentials', return_value=(True, True)):
            student._gw_create_account()
        last_message = student.message_ids.sorted('id')[-1].body
        self.assertIn('/alumnos', last_message)

    def test_create_adult_uses_adult_ou(self):
        student = self._new_student(birth_date=date.today() - relativedelta(years=19))
        with patch.object(type(student), '_gw_deliver_credentials', return_value=(True, True)):
            student._gw_create_account()
        last_message = student.message_ids.sorted('id')[-1].body
        self.assertIn('/alumnos/+18', last_message)

    def test_create_idempotent_when_email_already_set(self):
        student = self._new_student(student_email='already@elpuig.xeill.net')
        with patch.object(type(student), '_gw_deliver_credentials') as deliver:
            student.action_create_google_account()
        deliver.assert_not_called()
        self.assertEqual(student.student_email, 'already@elpuig.xeill.net')

    def test_create_missing_data_raises(self):
        student = self._new_student(student_id=False)
        with self.assertRaises(UserError):
            student.action_create_google_account()

    def test_create_non_student_is_noop(self):
        # The button is refused on a contact who is not a student (issue #988), and the creation
        # the automatic paths call does nothing for one either.
        applicant = self._new_student(contact_type='applicant')
        with patch.object(type(applicant), '_gw_deliver_credentials') as deliver:
            with self.assertRaises(AccessError):
                applicant.action_create_google_account()
            applicant._gw_create_account()
        deliver.assert_not_called()
        self.assertFalse(applicant.student_email)

    # --- button vs automatic creation (#582) -------------------------------
    # The button used to create the account itself while the automatic job did the same, and
    # both ended up creating one each. Now there is one job, a hidden button while it lasts,
    # and a row lock before Google.
    def _creation_jobs(self, student):
        return self.env['queue.job'].search([('identity_key', '=', student._gw_create_job_key())])

    def test_button_queues_the_same_job_instead_of_creating(self):
        student = self._new_student()
        self.assertEqual(len(self._creation_jobs(student)), 1)  # the automatic creation
        with patch.object(type(student), '_gw_deliver_credentials') as deliver:
            action = student.action_create_google_account()
            student.action_create_google_account()
        deliver.assert_not_called()
        self.assertFalse(student.student_email)
        self.assertEqual(len(self._creation_jobs(student)), 1)
        self.assertEqual(action['tag'], 'display_notification')

    def test_button_hidden_while_the_creation_is_queued_or_running(self):
        student = self._new_student()
        job = self._creation_jobs(student)
        self.assertTrue(student.google_ws_creation_pending)
        # queue_job's own deduplication ignores a started job: the flag must not.
        for state, pending in (('started', True), ('failed', False), ('done', False)):
            with self.subTest(state=state):
                self.env.cr.execute("UPDATE queue_job SET state = %s WHERE id = %s", [state, job.id])
                student.invalidate_recordset(['google_ws_creation_pending'])
                self.assertEqual(student.google_ws_creation_pending, pending)

    def test_creation_stops_before_google_when_the_record_is_locked(self):
        student = self._new_student()
        self.company.google_ws_dry_run = False
        mixin = type(self.env['google.workspace.mixin'])
        with patch.object(mixin, '_gw_lock_for_creation', side_effect=LockNotAvailable), \
                patch.object(mixin, '_gw_get_service') as service, \
                self.assertRaises(LockNotAvailable):
            student._gw_create_account()
        service.assert_not_called()
        self.assertFalse(student.student_email)

    # --- suspend / reactivate --------------------------------------------

    def test_suspend_dry_run(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        student.action_suspend_google_account()
        self.assertTrue(student.google_ws_suspended)

    def test_suspend_is_idempotent(self):
        student = self._new_student(
            student_email='laia@elpuig.xeill.net', google_ws_suspended=True)
        student.action_suspend_google_account()
        self.assertTrue(student.google_ws_suspended)

    def test_reactivate_dry_run(self):
        student = self._new_student(
            student_email='laia@elpuig.xeill.net', google_ws_suspended=True)
        student.action_reactivate_google_account()
        self.assertFalse(student.google_ws_suspended)

    def test_reactivate_without_account_is_noop(self):
        student = self._new_student()
        student.action_reactivate_google_account()
        self.assertFalse(student.google_ws_suspended)

    # --- relocate (minor -> adult OU when birth_date arrives later) -------

    def test_relocate_dry_run_logs_target_ou(self):
        student = self._new_student(
            student_email='laia@elpuig.xeill.net',
            birth_date=date.today() - relativedelta(years=19),
        )
        # Must not raise — the only assertion is that it completes cleanly.
        student._gw_relocate_account()

    def test_relocate_skips_suspended_account(self):
        student = self._new_student(
            student_email='laia@elpuig.xeill.net', google_ws_suspended=True,
        )
        # Would raise if it tried to call the (dry-run-skipped) service path;
        # completing without error confirms the early-return guard.
        student._gw_relocate_account()

    def test_relocate_uses_shared_gw_helper(self):
        # Regression test for a real bug found during this DTON pass
        # (2026-07-28): action_relocate_google_account called the undefined
        # self._gw_get_service() directly instead of self._gw()._gw_get_service()
        # (the mixin). Only reachable outside dry-run, hence the manual toggle.
        student = self._new_student(
            student_email='laia@elpuig.xeill.net',
            birth_date=date.today() - relativedelta(years=19),
        )
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        try:
            with patch(
                'odoo.addons.ems.models.shared.google_workspace_mixin.'
                'GoogleWorkspaceMixin._gw_get_service',
                return_value=mock_service,
            ):
                student._gw_relocate_account()
        finally:
            self.company.google_ws_dry_run = True
        mock_service.users.return_value.patch.assert_called_once()
        _args, kwargs = mock_service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'laia@elpuig.xeill.net')
        self.assertEqual(kwargs['body']['orgUnitPath'], '/alumnos/+18')

    # --- rename (issue #542) -----------------------------------------------

    def _rename_calls(self, student, vals):
        """Write `vals` with the queue run synchronously; return the rename job's mock."""
        with patch.object(type(student), '_gw_rename_account', autospec=True) as sync:
            student.with_context(queue_job__no_delay=True).write(vals)
        return sync

    def test_fixing_the_surnames_syncs_the_google_account_name(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        self._rename_calls(student, {'lastname': 'Puig Rovira'}).assert_called_once_with(student)

    def test_fixing_the_first_name_syncs_the_google_account_name(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        self._rename_calls(student, {'firstname': 'Laila'}).assert_called_once_with(student)

    def test_rename_without_account_does_not_sync(self):
        # No IDALU: not ready, so the write cannot create the account first.
        student = self._new_student(student_id=False)
        self._rename_calls(student, {'lastname': 'Puig Rovira'}).assert_not_called()

    def test_other_writes_do_not_sync_the_name(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        self._rename_calls(student, {'mobile': '600000000'}).assert_not_called()

    def test_sync_name_patches_first_name_and_surnames(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service):
            student._gw_rename_account()
        __, kwargs = mock_service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'laia@elpuig.xeill.net')
        self.assertEqual(kwargs['body'], {
            'name': {'givenName': 'Laia', 'familyName': 'Puig Roca'}})

    # --- IDALU as Employee ID (issue #609) ----------------------------------

    def test_create_sends_the_idalu_as_employee_id(self):
        student = self._new_student()
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service), \
                patch.object(type(student), '_gw_deliver_credentials', return_value=(True, True)):
            student._gw_create_account()
        __, kwargs = mock_service.users.return_value.insert.call_args
        self.assertEqual(kwargs['body']['externalIds'],
                         [{'type': 'organization', 'value': '1234567890'}])
        self.assertNotIn('customSchemas', kwargs['body'])

    def _idalu_sync_calls(self, student, vals):
        """Write `vals` with the queue run synchronously; return the IDALU sync job's mock."""
        with patch.object(type(student), '_gw_sync_idalu', autospec=True) as sync:
            student.with_context(queue_job__no_delay=True).write(vals)
        return sync

    def test_changing_the_idalu_syncs_the_google_account(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        self._idalu_sync_calls(student, {'student_id': next_student_id()}) \
            .assert_called_once_with(student)

    def test_other_writes_do_not_sync_the_idalu(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        self._idalu_sync_calls(student, {'mobile': '600000000'}).assert_not_called()

    def test_sync_idalu_patches_the_employee_id(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service):
            student._gw_sync_idalu()
        __, kwargs = mock_service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'laia@elpuig.xeill.net')
        self.assertEqual(kwargs['body'], {
            'externalIds': [{'type': 'organization', 'value': '1234567890'}]})

    def test_sync_idalu_reports_an_account_out_of_reach(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        mock_service = Mock()
        error = HttpError(Mock(status=403), b'Not Authorized') if HttpError is not Exception else HttpError('403')
        mock_service.users.return_value.patch.return_value.execute.side_effect = error
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service):
            student._gw_sync_idalu()
        self.assertIn('laia@elpuig.xeill.net', student.message_ids.sorted('id')[-1].body)

    # --- unlink ------------------------------------------------------------

    def test_unlink_suspends_google_account(self):
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        with patch.object(type(student), '_gw_suspend_account', autospec=True) as suspend:
            student.unlink()
        suspend.assert_called_once_with(student)

    def test_unlink_suspends_a_returning_applicants_account(self):
        # An ex-student applying again keeps their account (issue #1013): deleting the
        # contact must not leave it alive with no record.
        applicant = self._new_student(contact_type='applicant', student_email='laia@elpuig.xeill.net')
        with patch.object(type(applicant), '_gw_suspend_account', autospec=True) as suspend:
            applicant.unlink()
        suspend.assert_called_once_with(applicant)

    def test_unlink_without_account_does_not_call_suspend(self):
        student = self._new_student()
        with patch.object(type(student), '_gw_suspend_account', autospec=True) as suspend:
            student.unlink()
        suspend.assert_not_called()


class TestStudentGoogleWorkspaceLifecycle(TransactionCase):
    """Issue #388: archiving a student opens a 30-day grace period before the Google
    account is suspended, and a further 30 days before it is deleted.

    Everything runs in dry-run so no real Google API call is performed, and the
    warning email is patched out at the transport level.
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
            'google_ws_ou_minor': '/alumnos',
            'google_ws_ou_adult': '/alumnos/+18',
            'google_ws_ou_suspended': '/alumnos/bajas',
        })
        patcher = patch(
            'odoo.addons.base.models.ir_mail_server.IrMailServer.send_email')
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def _new_student(self, **vals):
        base = {
            'name': 'Laia Puig Roca', 'firstname': 'Laia', 'lastname': 'Puig Roca',
            'contact_type': 'student', 'student_id': '1234567890',
            'email': 'laia.personal@example.com',
            'student_email': 'lpuig@elpuig.xeill.net',
            'birth_date': date.today() - relativedelta(years=15),
        }
        base.update(vals)
        return self.env['res.partner'].create(base)

    # --- stage 1: scheduling on archive -----------------------------------

    def test_archive_schedules_deactivation_instead_of_suspending(self):
        student = self._new_student()
        student.write({'active': False})
        self.assertEqual(
            student.google_ws_deactivation_date,
            self._today() + relativedelta(days=GW_DEACTIVATION_DELAY_DAYS))
        self.assertFalse(student.google_ws_suspended)
        self.assertFalse(student.google_ws_deletion_date)

    def test_archive_sends_the_warning_email(self):
        student = self._new_student()
        with patch.object(type(self.env['mail.template']), 'send_mail') as send_mail:
            student.write({'active': False})
        send_mail.assert_called_once()

    def test_unarchive_cancels_the_schedule(self):
        student = self._new_student()
        student.write({'active': False})
        student.write({'active': True})
        self.assertFalse(student.google_ws_deactivation_date)

    def test_active_write_on_an_active_student_does_not_reactivate(self):
        # The Esfera import writes active=True on every existing student (issue #603).
        student = self._new_student()
        with patch.object(type(student), '_gw_enqueue_reactivate') as reactivate:
            student.write({'active': True})
        reactivate.assert_not_called()

    def test_unarchive_reactivates_the_account(self):
        student = self._new_student()
        student.write({'active': False})
        with patch.object(type(student), '_gw_enqueue_reactivate', autospec=True) as reactivate:
            student.write({'active': True})
        reactivate.assert_called_once()
        self.assertEqual(reactivate.call_args.args[0], student)

    def test_ex_student_coming_back_cancels_the_schedule(self):
        # An alumni stays active: only the contact type tells that the student is back.
        student = self._new_student()
        student.write({'contact_type': 'alumni', 'google_ws_deactivation_date': self._today()})
        student.write({'contact_type': 'student', 'active': True})
        self.assertFalse(student.google_ws_deactivation_date)

    def test_unarchiving_an_ex_student_keeps_the_schedule(self):
        # Issue #1013: only coming back as a student (or applicant) cancels it.
        student = self._new_student()
        student.write({'contact_type': 'withdrawal', 'active': False})
        scheduled = student.google_ws_deactivation_date
        student.write({'active': True})
        self.assertEqual(student.google_ws_deactivation_date, scheduled)

    def test_archiving_an_applicant_schedules_the_deactivation(self):
        # Issue #1013: an ex-student applying again keeps their account; archived instead of
        # enrolled, it must not outlive them.
        student = self._new_student(contact_type='applicant')
        student.write({'active': False})
        self.assertEqual(student.google_ws_deactivation_date,
                         self._today() + relativedelta(days=GW_DEACTIVATION_DELAY_DAYS))

    def test_the_dates_are_only_moved_by_ems_own_actions(self):
        # What the form shows read only, RPC refuses too (issue #1013).
        student = self._new_student()
        student.write({'active': False})
        scheduled = student.google_ws_deactivation_date
        for role in ('secretary', 'head_of_studies'):
            user = create_role_user(self, role, f'test_gw_dates_{role}')
            as_user = student.with_user(user)
            for values in ({'google_ws_deactivation_date': False},
                           {'google_ws_deactivation_date': scheduled + relativedelta(days=1)},
                           {'google_ws_deletion_date': scheduled}):
                self.env.invalidate_all()
                with self.assertRaisesRegex(AccessError, 'Postpone deactivation'):
                    as_user.write(values)
            # Writing back what is already there changes nothing.
            as_user.write({'google_ws_deactivation_date': fields.Date.to_string(scheduled)})
        secretary = self.env['res.users'].search([('login', '=', 'test_gw_dates_secretary')])
        with self.assertRaisesRegex(AccessError, 'Postpone deactivation'):
            self.env['res.partner'].with_user(secretary).with_context(ems_gw_dates=True).create(
                {'name': 'Forged', 'google_ws_deactivation_date': scheduled})

    def test_merging_contacts_keeps_the_scheduled_date(self):
        source = self._new_student(student_id=next_student_id(), student_email='gw.merge1@elpuig.xeill.net')
        source.write({'active': False})
        destination = self._new_student(student_id=next_student_id(), student_email='gw.merge2@elpuig.xeill.net')
        secretary = create_role_user(self, 'secretary', 'test_gw_merge_secretary')
        self.env.invalidate_all()
        self.env['base.partner.merge.automatic.wizard'].with_user(secretary)._update_values(
            source.with_user(secretary), destination.with_user(secretary))
        self.assertEqual(destination.google_ws_deactivation_date, source.google_ws_deactivation_date)

    # --- postponing (issue #1013) ------------------------------------------

    def _postpone_wizard(self, student, user=None):
        Wizard = self.env['ems.google_deactivation_postpone_wizard']
        if user:
            Wizard = Wizard.with_user(user)
        return Wizard.with_context(default_partner_id=student.id).create({})

    def test_postpone_moves_the_date_and_tells_the_student(self):
        student = self._new_student()
        student.write({'active': False})
        scheduled = student.google_ws_deactivation_date
        wizard = self._postpone_wizard(student)
        later = scheduled + relativedelta(days=GW_DEACTIVATION_DELAY_DAYS)
        self.assertEqual(wizard.new_date, later, "the grace period again, by default")
        sent = capture_template_emails(self)
        wizard.new_date = later + relativedelta(days=100)
        wizard.action_confirm()
        self.assertEqual(student.google_ws_deactivation_date, later + relativedelta(days=100))
        self.assertEqual(sent(), [('ems.mail_template_google_deactivation_postponed_student', student.id,
                                   'laia.personal@example.com,lpuig@elpuig.xeill.net')])
        self.assertIn('postponed', student.message_ids[:1].body)

    def test_postpone_only_to_a_later_date(self):
        student = self._new_student()
        student.write({'active': False})
        wizard = self._postpone_wizard(student)
        with self.assertRaises(ValidationError):
            wizard.new_date = student.google_ws_deactivation_date

    def test_postpone_is_for_the_secretary_and_administrators(self):
        student = self._new_student()
        student.write({'active': False})
        secretary = create_role_user(self, 'secretary', 'test_gw_postpone_secretary',
                                     email='secretary.postpone@example.com')
        self._postpone_wizard(student, secretary).action_confirm()
        teacher = create_role_user(self, 'teacher', 'test_gw_postpone_teacher')
        with self.assertRaises(AccessError):
            self._postpone_wizard(student, teacher)

    def test_cancelling_tells_the_student(self):
        """Issue #728: coming back sends the cancellation to the addresses that got the warning;
        nothing goes out when nothing was scheduled."""
        student = self._new_student(student_id=next_student_id(), student_email='laia.back@elpuig.xeill.net')
        student.write({'active': False})
        sent = capture_template_emails(self)
        student.write({'active': True})
        self.assertIn(('ems.mail_template_google_deactivation_cancelled_student', student.id,
                       'laia.personal@example.com,laia.back@elpuig.xeill.net'), sent())
        student = self._new_student(student_id=next_student_id(), student_email='laia2@elpuig.xeill.net')
        sent = capture_template_emails(self)
        student._gw_cancel_scheduled_deactivation()
        self.assertFalse(sent())

    def test_reactivating_a_suspended_account_tells_the_student(self):
        """Issue #728: only an account that was really suspended gets the reactivation email
        (unarchiving within the grace period already sent the cancellation)."""
        student = self._new_student(student_email='laia@elpuig.xeill.net', google_ws_suspended=True)
        sent = capture_template_emails(self)
        student.action_reactivate_google_account()
        self.assertEqual(sent(), [('ems.mail_template_google_reactivated_student', student.id,
                                   'laia.personal@example.com,laia@elpuig.xeill.net')])
        sent = capture_template_emails(self)
        student.action_reactivate_google_account()
        self.assertFalse(sent(), "an account that was not suspended needs no email")

    def test_lifecycle_emails_use_the_ems_layout(self):
        """Issue #728: the real email is wrapped in the EMS card layout, in the company's
        email colours."""
        self.company.email_primary_color = '#123456'
        student = self._new_student(student_email='laia@elpuig.xeill.net')
        # Keep the mail.mail (sending would auto-delete it) to read the body actually built.
        with patch.object(type(self.env['mail.mail']), 'send'):
            student.write({'active': False})
        mail = self.env['mail.mail'].search([('email_to', 'like', 'laia@elpuig.xeill.net')], limit=1)
        self.assertIn('#123456', mail.body_html, "the company's email colour")
        self.assertIn('max-width:600px', mail.body_html, "the card layout wraps the body")
        self.assertIn('https://mail.google.com/a/elpuig.xeill.net/', mail.body_html)
        self.assertIn(student.student_email, mail.body_html)

    # --- stage 2: suspension schedules the deletion -----------------------

    def test_suspending_schedules_the_deletion(self):
        student = self._new_student()
        student.action_suspend_google_account()
        self.assertEqual(
            student.google_ws_deletion_date,
            self._today() + relativedelta(days=GW_DELETION_DELAY_DAYS))
        self.assertFalse(student.google_ws_deactivation_date)

    def test_reactivating_cancels_the_deletion(self):
        student = self._new_student()
        student.action_suspend_google_account()
        student.action_reactivate_google_account()
        self.assertFalse(student.google_ws_deletion_date)
        self.assertFalse(student.google_ws_suspended)

    # --- stage 3: deletion -------------------------------------------------

    def test_delete_dry_run_marks_the_account_deleted(self):
        student = self._new_student()
        student.action_suspend_google_account()
        student.action_delete_google_account()
        self.assertTrue(student.google_ws_deleted)
        self.assertFalse(student.google_ws_deletion_date)

    def test_delete_keeps_the_corporate_email_reserved(self):
        student = self._new_student()
        student.action_suspend_google_account()
        student.action_delete_google_account()
        self.assertEqual(student.student_email, 'lpuig@elpuig.xeill.net')
        # The address stays taken, so it is never handed to a different student.
        other = self._new_student(name='Pau Roca', student_id='9876543210',
                                  student_email=False)
        self.assertTrue(other._gw_email_used_in_ems('lpuig@elpuig.xeill.net'))

    def test_delete_refuses_an_account_that_is_not_suspended(self):
        student = self._new_student()
        student.action_delete_google_account()
        self.assertFalse(student.google_ws_deleted)

    def test_delete_is_idempotent(self):
        student = self._new_student()
        student.action_suspend_google_account()
        student.action_delete_google_account()
        student.google_ws_deletion_date = self._today()
        student.action_delete_google_account()
        self.assertTrue(student.google_ws_deleted)

    def test_delete_calls_the_directory_api(self):
        student = self._new_student()
        student.action_suspend_google_account()
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        try:
            with patch(
                'odoo.addons.ems.models.shared.google_workspace_mixin.'
                'GoogleWorkspaceMixin._gw_get_service',
                return_value=mock_service,
            ):
                student.action_delete_google_account()
        finally:
            self.company.google_ws_dry_run = True
        mock_service.users.return_value.delete.assert_called_once_with(
            userKey='lpuig@elpuig.xeill.net')

    def test_reactivating_a_deleted_account_recreates_it(self):
        # Patching action_create_google_account is not an option here: queue_job
        # refuses a mock ("Job accepts only methods of Models"), so the real dry-run
        # creation runs and the assertion is on its outcome - a brand-new address.
        student = self._new_student()
        student.action_suspend_google_account()
        student.action_delete_google_account()
        student.action_reactivate_google_account()
        self.assertFalse(student.google_ws_deleted)
        self.assertFalse(student.google_ws_deletion_date)
        # The address itself may well come back the same: the candidates are derived
        # from the name, and it is no longer taken by anyone once the record released
        # it. Google is the one that decides, replying 409 while it still holds the
        # deleted address, in which case the next candidate is used.
        self.assertTrue(student.student_email)

    # --- the cron ----------------------------------------------------------

    def _enqueued_by_cron(self, helper):
        """The students the cron hands to one of its enqueueing helpers, patched out: a mock
        can't be a queue_job job, and the development data the test shards clone may well
        have real students falling due today."""
        partners = self.env['res.partner']
        with patch.object(type(partners), helper, autospec=True) as enqueue:
            partners._gw_cron_process_lifecycle()
        return partners.union(*(call.args[0] for call in enqueue.call_args_list))

    def test_cron_does_nothing_before_the_dates(self):
        student = self._new_student()
        student.write({'active': False})
        # Patched one level up, at the enqueueing helper: a real former student falling due
        # today in the development data the test shards clone would otherwise hand a mock to
        # queue_job, which refuses it.
        self.assertNotIn(student, self._enqueued_by_cron('_gw_enqueue_suspend'))

    def test_cron_suspends_once_the_deactivation_date_is_reached(self):
        student = self._new_student()
        student.write({'active': False})
        student.google_ws_deactivation_date = self._today()
        self.env['res.partner'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertTrue(student.google_ws_suspended)
        self.assertEqual(
            student.google_ws_deletion_date,
            self._today() + relativedelta(days=GW_DELETION_DELAY_DAYS))

    def test_cron_deletes_once_the_deletion_date_is_reached(self):
        student = self._new_student()
        student.write({'active': False})
        student.google_ws_deactivation_date = self._today()
        self.env['res.partner'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        student.google_ws_deletion_date = self._today()
        self.env['res.partner'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertTrue(student.google_ws_deleted)

    def test_cron_never_deletes_an_account_without_a_deletion_date(self):
        # Students suspended before this feature existed have no deletion date:
        # the migration deliberately does not backfill one.
        student = self._new_student(google_ws_suspended=True)
        student.write({'active': False})
        self.env['res.partner'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertFalse(student.google_ws_deleted)

    def test_cron_schedules_a_forgotten_account(self):
        # Issue #1013: the safety net. Archived or still an active ex-student, with nothing
        # scheduled: the usual grace period starts. Someone still at the centre is left alone.
        archived = self._new_student(student_id=next_student_id(), student_email='gw.archived@elpuig.xeill.net')
        archived.write({'active': False})
        ex_student = self._new_student(student_id=next_student_id(), student_email='gw.ex@elpuig.xeill.net',
                                       contact_type='withdrawal')
        erasmus = self._new_student(student_id=next_student_id(), student_email='gw.erasmus@elpuig.xeill.net',
                                    contact_type='alumni')
        current = self._new_student(student_id=next_student_id(), student_email='gw.current@elpuig.xeill.net')
        applicant = self._new_student(student_id=next_student_id(), student_email='gw.applicant@elpuig.xeill.net',
                                      contact_type='applicant')
        (archived | ex_student | erasmus).google_ws_deactivation_date = False
        Partner = type(self.env['res.partner'])
        with patch.object(Partner, '_ems_erasmus_open_mobility_partners', return_value=erasmus):
            scheduled = self._enqueued_by_cron('_gw_schedule_deactivation')
        self.assertIn(archived, scheduled)
        self.assertIn(ex_student, scheduled)
        self.assertNotIn(erasmus, scheduled, "a graduate kept for an open Erasmus+ mobility (#687)")
        self.assertNotIn(current, scheduled)
        self.assertNotIn(applicant, scheduled)

    def test_cron_suspends_an_active_ex_student(self):
        # Issue #1013: unarchiving an ex-student does not keep the account; an open Erasmus+
        # mobility does (#687).
        ex_student = self._new_student(student_id=next_student_id(), student_email='gw.ex2@elpuig.xeill.net',
                                       contact_type='withdrawal')
        erasmus = self._new_student(student_id=next_student_id(), student_email='gw.erasmus2@elpuig.xeill.net',
                                    contact_type='alumni')
        (ex_student | erasmus).google_ws_deactivation_date = self._today()
        Partner = type(self.env['res.partner'])
        with patch.object(Partner, '_ems_erasmus_open_mobility_partners', return_value=erasmus):
            suspended = self._enqueued_by_cron('_gw_enqueue_suspend')
        self.assertIn(ex_student, suspended)
        self.assertNotIn(erasmus, suspended)

    def test_cron_ignores_active_students(self):
        student = self._new_student()
        student.google_ws_deactivation_date = self._today()
        self.env['res.partner'].with_context(
            queue_job__no_delay=True)._gw_cron_process_lifecycle()
        self.assertFalse(student.google_ws_suspended)

    # --- turning 18 (issue #690) --------------------------------------------

    def test_coming_of_age_relocates_the_account(self):
        # The daily check itself is tests/test_coming_of_age.py's; here, only that the
        # Google integration hooks into it.
        student = self._new_student()
        with patch.object(type(student), '_gw_enqueue_relocate', autospec=True) as relocate:
            student._ems_on_coming_of_age()
        relocate.assert_called_once_with(student)

    # --- withdrawal / graduation path --------------------------------------

    def test_withdrawal_schedules_instead_of_suspending(self):
        student = self._new_student()
        student.sudo()._gw_schedule_deactivation()
        self.assertTrue(student.google_ws_deactivation_date)
        self.assertFalse(student.google_ws_suspended)

    def test_schedule_covers_ex_students(self):
        alumni = self._new_student(contact_type='alumni')
        alumni._gw_schedule_deactivation()
        self.assertTrue(alumni.google_ws_deactivation_date)

    # --- who may see the schedule ------------------------------------------

    def _teacher_user(self):
        return self.env['res.users'].create({
            'name': 'GW Lifecycle Teacher', 'login': 'gw.lifecycle.teacher',
            'email': 'gw.lifecycle.teacher@example.com', 'lang': 'en_US',
            'groups_id': [(6, 0, [self.env.ref('ems.group_teacher').id,
                                  self.env.ref('base.group_user').id])],
        })

    def test_schedule_is_hidden_from_teachers(self):
        # rule_contact_teacher gives the teacher role read access to every res.partner,
        # so the form's banners/columns must be restricted the same way its Google
        # buttons already are - a tutor opening a former student's file has no business
        # reading the account's schedule while being unable to act on it.
        teacher = self._teacher_user()
        arch = self.env['res.partner'].with_user(teacher).get_view(
            self.env.ref('ems.view_contact_form').id, 'form')['arch']
        self.assertNotIn('google_ws_deactivation_date', arch)
        self.assertNotIn('google_ws_deletion_date', arch)

    def test_schedule_is_visible_to_the_secretary(self):
        secretary = self.env['res.users'].create({
            'name': 'GW Lifecycle Secretary', 'login': 'gw.lifecycle.secretary',
            'email': 'gw.lifecycle.secretary@example.com', 'lang': 'en_US',
            'groups_id': [(6, 0, [self.env.ref('ems.group_secretary').id,
                                  self.env.ref('base.group_user').id])],
        })
        arch = self.env['res.partner'].with_user(secretary).get_view(
            self.env.ref('ems.view_contact_form').id, 'form')['arch']
        self.assertIn('google_ws_deactivation_date', arch)
        self.assertIn('google_ws_deletion_date', arch)

    def test_search_filters_are_hidden_from_teachers(self):
        teacher = self._teacher_user()
        arch = self.env['res.partner'].with_user(teacher).get_view(
            self.env.ref('ems.view_student_search').id, 'search')['arch']
        self.assertNotIn('gw_deactivation_pending', arch)
        self.assertNotIn('gw_deletion_pending', arch)

    # --- hard delete keeps the old immediate behaviour ---------------------

    def test_unlink_still_suspends_immediately(self):
        student = self._new_student()
        with patch.object(
                type(student), '_gw_suspend_account', autospec=True) as suspend:
            student.unlink()
        suspend.assert_called_once()


class GoogleAccountTutorScopeCase(TransactionCase):
    """Shared fixture for the header actions a student's tutor scope may use (reset, create): a
    tutor with a full chain of chiefs above them and a second, unrelated branch, their group, and
    the TAC team. Dry-run; outgoing email mocked. No tests of its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.company = cls.env.company
        cls.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_minor': '/alumnos', 'google_ws_ou_adult': '/alumnos/+18',
        })
        cls.tutor_user = create_role_user(cls, 'tutor', 'test_tutor_gw_scope', name='GWR Tutor')
        cls.tutor = create_role_employee(cls, cls.tutor_user)
        create_head_of_studies_branch(cls, 'GWR', cls.tutor)
        __, __, cls.group = create_level_study_group(cls, 'GWR', group={'tutor_id': cls.tutor.id})
        cls.tac = create_role_user(cls, 'tac', 'test_tac_gw_scope')

    def _director(self):
        director = create_role_user(self, 'director', 'test_director_gw_scope')
        self.env.company.director_id = create_role_employee(self, director)
        return director

    def _outsiders(self):
        """Users who must not act on the student: a tutor of some other group (as unrelated to
        this student as a plain teacher), the chiefs of another branch, and a plain teacher."""
        other_tutor = create_role_user(self, 'tutor', 'test_other_tutor_gw_scope')
        create_role_employee(self, other_tutor)
        return (other_tutor, self.other_department_chief, self.other_head_of_studies,
                create_role_user(self, 'teacher', 'test_teacher_gw_scope'))


class TestStudentGooglePasswordReset(GoogleAccountTutorScopeCase):
    """Issue #478: "Reset Google password" on the student form, for academic admin and TAC - and,
    since issue #490, the student's own tutor and the chiefs above that tutor (tutor_scope_user_ids).
    Dry-run unless a test switches it off, and the credentials delivery (PDF + email) is patched."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.student = cls.env['res.partner'].create({
            'name': 'Reset Password Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'student_email': 'reset.student@elpuig.xeill.net', 'email': 'reset.personal@example.com',
            'main_group_id': cls.group.id,
        })
        cls.old_credentials = cls.env['ems.student.document'].create({
            'partner_id': cls.student.id, 'doc_type': 'google_credentials', 'status': 'approved',
        })

    def _reset(self, user):
        student = self.student.with_user(user)
        with patch.object(type(self.student), '_gw_deliver_credentials', autospec=True,
                          return_value=(True, True)) as deliver:
            student.action_reset_google_password()
        return deliver

    def test_tac_resets_password_and_delivers_new_credentials(self):
        deliver = self._reset(self.tac)
        deliver.assert_called_once()
        __, email, password = deliver.call_args.args
        self.assertEqual(email, 'reset.student@elpuig.xeill.net')
        self.assertGreaterEqual(len(password), 12)
        self.assertEqual(self.old_credentials.status, 'cancelled', "the old PDF holds a dead password")
        note = self.student.message_ids[:1]
        self.assertIn('reset.student@elpuig.xeill.net', note.body)
        self.assertEqual(note.author_id, self.tac.partner_id)

    def test_reset_sends_the_reset_email_not_the_welcome(self):
        """Issue #728: the person already had the account, so the reset email says so."""
        deliver = self._reset(self.tac)
        self.assertIs(deliver.call_args.kwargs.get('reset'), True)
        for reset, xmlid in ((True, 'ems.mail_template_google_password_reset_student'),
                             (False, 'ems.mail_template_google_welcome')):
            with self.subTest(reset=reset), \
                    patch('odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf',
                          return_value=(b'%PDF', 'pdf')):
                sent = capture_template_emails(self)
                self.student._gw_deliver_credentials('reset.student@elpuig.xeill.net', 'Secret123', reset=reset)
                self.assertEqual([email[0] for email in sent()], [xmlid])

    def test_academic_admin_can_reset(self):
        admin = create_role_user(self, 'academic_admin', 'test_admin_gw_reset')
        self._reset(admin).assert_called_once()

    def test_system_admin_can_reset_and_create(self):
        # Issue #885: the administrator is above everyone, with or without the academic group.
        admin = create_role_user(self, 'teacher', 'test_system_gw_reset', groups_id=[
            (6, 0, [self.env.ref('base.group_user').id, self.env.ref('base.group_system').id])])
        self.assertTrue(self.student.with_user(admin).can_create_google_account)
        self._reset(admin).assert_called_once()

    def test_other_roles_cannot_reset(self):
        # A tutor of some other group is as unrelated to this student as a plain teacher.
        other_tutor = create_role_user(self, 'tutor', 'test_other_tutor_gw_reset')
        create_role_employee(self, other_tutor)
        for user in (create_role_user(self, 'secretary', 'test_secretary_gw_reset'),
                     create_role_user(self, 'teacher', 'test_teacher_gw_reset'),
                     other_tutor):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._reset(user)
        self.assertEqual(self.old_credentials.status, 'approved')

    def test_the_students_own_tutor_can_reset(self):
        deliver = self._reset(self.tutor_user)
        deliver.assert_called_once()
        self.assertEqual(self.old_credentials.status, 'cancelled')
        self.assertEqual(self.student.message_ids[:1].author_id, self.tutor_user.partner_id)

    def test_chiefs_above_the_tutor_inherit_the_reset(self):
        for user in (self.department_chief, self.head_of_studies, self._director()):
            with self.subTest(user=user.login):
                self._reset(user).assert_called_once()

    def test_chiefs_of_another_branch_do_not_inherit_the_reset(self):
        for user in (self.other_department_chief, self.other_head_of_studies):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._reset(user)
        self.assertEqual(self.old_credentials.status, 'approved')

    def test_a_student_without_tutor_stays_with_admin_and_tac(self):
        self.group.tutor_id = False
        for user in (self.tutor_user, self.department_chief, self.head_of_studies):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._reset(user)
        self._reset(self.tac).assert_called_once()

    def test_can_reset_google_password_matches_the_check(self):
        for user, expected in ((self.tac, True), (self.tutor_user, True),
                               (self.department_chief, True), (self.head_of_studies, True),
                               (self.other_department_chief, False), (self.other_head_of_studies, False),
                               (create_role_user(self, 'teacher', 'test_teacher_gw_reset_flag'), False)):
            with self.subTest(user=user.login):
                self.assertEqual(
                    self.student.with_user(user).can_reset_google_password, expected)

    def test_reset_requires_an_active_account(self):
        self.student.google_ws_suspended = True
        with self.assertRaises(UserError):
            self._reset(self.tac)

    def test_reset_sends_the_password_to_google(self):
        mock_service = Mock()
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service):
            deliver = self._reset(self.tac)
        __, kwargs = mock_service.users.return_value.patch.call_args
        self.assertEqual(kwargs['userKey'], 'reset.student@elpuig.xeill.net')
        self.assertEqual(kwargs['body'], {
            'password': deliver.call_args.args[2], 'changePasswordAtNextLogin': True,
        })

    def test_google_refusal_is_reported_and_keeps_old_credentials(self):
        mock_service = Mock()
        # HttpError falls back to a plain Exception when the Google libraries are missing.
        error = HttpError(Mock(status=403), b'Not Authorized') if HttpError is not Exception else HttpError('403')
        mock_service.users.return_value.patch.return_value.execute.side_effect = error
        self.company.google_ws_dry_run = False
        with patch('odoo.addons.ems.models.shared.google_workspace_mixin.'
                   'GoogleWorkspaceMixin._gw_get_service', return_value=mock_service), \
                self.assertRaises(UserError):
            self._reset(self.tac)
        self.assertEqual(self.old_credentials.status, 'approved')


class TestStudentGoogleAccountCreationByTutor(GoogleAccountTutorScopeCase):
    """Issue #513: "Create Google account" on the student form for the student's own tutor scope
    too (the tutor, the chiefs above them, the Director), besides the secretary, academic admin
    and TAC. Same per-record rule as the password reset; the automatic creation paths keep
    running with no check. Credentials delivery patched."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.student = cls.env['res.partner'].create({
            'name': 'Create Account Student', 'firstname': 'Create', 'lastname': 'Account Student',
            'contact_type': 'student', 'student_id': next_student_id(),
            'email': 'create.account@example.com', 'main_group_id': cls.group.id,
            'birth_date': date.today() - relativedelta(years=15),
        })

    def _create(self, user):
        with patch.object(type(self.student), '_gw_deliver_credentials', autospec=True,
                          return_value=(True, True)) as deliver:
            # no_delay: the button queues the creation (#582) and the job runs right away, as the
            # user who pressed it, so the whole path is exercised.
            self.student.with_user(user).with_context(queue_job__no_delay=True).action_create_google_account()
        return deliver

    def test_the_students_own_tutor_creates_the_account(self):
        self._create(self.tutor_user).assert_called_once()
        self.assertTrue(self.student.student_email)
        self.assertEqual(self.student.google_ws_state, 'active')
        self.assertEqual(self.student.message_ids[:1].author_id, self.tutor_user.partner_id)

    def test_chiefs_above_the_tutor_inherit_the_creation(self):
        for user in (self.department_chief, self.head_of_studies, self._director()):
            with self.subTest(user=user.login):
                self.student.student_email = False
                self._create(user).assert_called_once()
                self.assertTrue(self.student.student_email)

    def test_secretary_admin_and_tac_keep_creating(self):
        admin = create_role_user(self, 'academic_admin', 'test_admin_gw_create')
        for user in (create_role_user(self, 'secretary', 'test_secretary_gw_create'), admin, self.tac):
            with self.subTest(user=user.login):
                self.student.student_email = False
                self._create(user).assert_called_once()
                self.assertTrue(self.student.student_email)

    def test_outsiders_cannot_create(self):
        for user in self._outsiders():
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._create(user)
        self.assertFalse(self.student.student_email)

    def test_a_student_without_tutor_stays_with_the_other_roles(self):
        self.group.tutor_id = False
        with self.assertRaises(AccessError):
            self._create(self.tutor_user)
        self._create(self.tac).assert_called_once()

    def test_can_create_google_account_matches_the_check(self):
        expectations = [(self.tac, True), (self.tutor_user, True), (self.department_chief, True),
                        (self.head_of_studies, True),
                        (create_role_user(self, 'secretary', 'test_secretary_gw_create_flag'), True)]
        expectations += [(user, False) for user in self._outsiders()]
        for user, expected in expectations:
            with self.subTest(user=user.login):
                self.assertEqual(self.student.with_user(user).can_create_google_account, expected)

    def test_nobody_creates_an_account_for_a_contact_who_is_not_a_student(self):
        # Issue #988: the corporate account is for students only, so the button is not offered on
        # a provider, a family member or a collaborating company, and calling it anyway is refused.
        admin = create_role_user(self, 'academic_admin', 'test_admin_gw_not_student')
        secretary = create_role_user(self, 'secretary', 'test_secretary_gw_not_student')
        for contact_type in ('provider', 'family', 'company'):
            contact = self.env['res.partner'].create({
                'name': f'Not A Student {contact_type}', 'contact_type': contact_type,
                'email': f'not.student.{contact_type}@example.com',
            })
            for user in (secretary, admin, self.tac):
                with self.subTest(contact_type=contact_type, user=user.login):
                    self.assertFalse(contact.with_user(user).can_create_google_account)
                    with self.assertRaises(AccessError):
                        contact.with_user(user).action_create_google_account()

    def test_the_automatic_creation_does_not_check_the_user(self):
        # The queue job enqueued by _gw_enqueue_if_ready() runs as whoever triggered it - a
        # family submitting an enrolment from the portal, say - so it must not go through the
        # button's permission check.
        teacher = create_role_user(self, 'teacher', 'test_teacher_gw_create_auto')
        with patch.object(type(self.student), '_gw_deliver_credentials', return_value=(True, True)):
            self.student.with_user(teacher)._gw_create_account()
        self.assertTrue(self.student.student_email)

    def test_the_tutor_sees_the_create_button(self):
        arch = self.env['res.partner'].with_user(self.tutor_user).get_view(
            self.env.ref('ems.view_contact_form').id, 'form')['arch']
        self.assertIn('action_create_google_account', arch)
        self.assertNotIn('action_suspend_google_account', arch)


class TestStudentGoogleWorkspaceActionRights(TransactionCase):
    """The buttons' groups only hide the student account actions: the server re-checks the
    caller, and the steps with no button are not callable at all."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_minor': '/alumnos', 'google_ws_ou_adult': '/alumnos/+18',
            'google_ws_ou_suspended': '/alumnos/bajas',
        })

    def _student(self, **vals):
        return self.env['res.partner'].create({
            'name': 'Rights Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'student_email': 'rights.student@elpuig.xeill.net', 'email': 'rights@example.com', **vals})

    def test_only_the_buttons_roles_may_act_by_rpc(self):
        allowed = {
            'action_suspend_google_account': ('secretary', 'academic_admin', 'tac'),
            'action_reactivate_google_account': ('secretary', 'academic_admin'),
            'action_delete_google_account': ('secretary', 'academic_admin'),
        }
        student = self._student()
        users = {role: create_role_user(self, role, f'test_gw_rights_{role}', email=f'{role}@example.com')
                 for role in ('teacher', 'tutor', 'head_of_studies', 'tac', 'secretary', 'academic_admin')}
        for action, roles in allowed.items():
            for role, user in users.items():
                if role in roles:
                    continue
                self.env.invalidate_all()
                with self.subTest(role=role, action=action), self.assertRaises(AccessError):
                    getattr(student.with_user(user), action)()
        self.assertFalse(student.google_ws_suspended)
        self.assertFalse(student.google_ws_deleted)
        student.with_user(users['secretary']).action_suspend_google_account()
        student.with_user(users['secretary']).action_reactivate_google_account()
        self.assertFalse(student.google_ws_suspended)
        student.with_user(users['academic_admin']).action_suspend_google_account()
        student.with_user(users['academic_admin']).action_delete_google_account()
        self.assertTrue(student.google_ws_deleted)

    def test_system_admin_may_act_too(self):
        admin = create_role_user(self, 'teacher', 'test_gw_rights_system', email='system@example.com', groups_id=[
            (6, 0, [self.env.ref('base.group_user').id, self.env.ref('base.group_system').id])])
        student = self._student()
        student.with_user(admin).action_suspend_google_account()
        student.with_user(admin).action_reactivate_google_account()
        self.assertFalse(student.google_ws_suspended)

    def test_steps_without_a_button_are_not_public(self):
        for name in ('action_relocate_google_account', 'action_sync_google_account_name',
                     'action_sync_google_account_idalu'):
            self.assertFalse(hasattr(self.env['res.partner'], name), name)


class TestStudentGoogleWorkspaceTac(TransactionCase):
    """The TAC team creates and suspends student Google accounts too, from the form header, while
    only reading students (rule_contact_teacher). Dry-run; credentials delivery patched."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_minor': '/alumnos', 'google_ws_ou_adult': '/alumnos/+18',
            'google_ws_ou_suspended': '/alumnos/bajas',
        })
        cls.tac = create_role_user(cls, 'tac', 'test_tac_gw_account', email='tac.gw@example.com')
        cls.student = cls.env['res.partner'].create({
            'name': 'Tac Account Student', 'firstname': 'Tac', 'lastname': 'Account Student',
            'contact_type': 'student', 'student_id': next_student_id(), 'email': 'tac.account@example.com',
            'birth_date': date.today() - relativedelta(years=15),
        })

    def test_tac_creates_the_account(self):
        with patch.object(type(self.student), '_gw_deliver_credentials', return_value=(True, True)):
            self.student.with_user(self.tac).with_context(
                queue_job__no_delay=True).action_create_google_account()
        self.assertTrue(self.student.student_email)
        self.assertEqual(self.student.message_ids[:1].author_id, self.tac.partner_id)

    def test_tac_suspends_the_account(self):
        self.student.student_email = 'tac.account@elpuig.xeill.net'
        self.student.with_user(self.tac).action_suspend_google_account()
        self.assertEqual(self.student.google_ws_state, 'suspended')
        self.assertEqual(self.student.message_ids[:1].author_id, self.tac.partner_id)

    def test_tac_sees_the_create_and_suspend_buttons(self):
        arch = self.env['res.partner'].with_user(self.tac).get_view(
            self.env.ref('ems.view_contact_form').id, 'form')['arch']
        self.assertIn('action_create_google_account', arch)
        self.assertIn('action_suspend_google_account', arch)
        self.assertNotIn('action_reactivate_google_account', arch)

