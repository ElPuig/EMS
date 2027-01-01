from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from .common import create_level_study_group, mock_outgoing_email, next_student_id


class TestPortalAccessWizard(TransactionCase):
    """ems.portal.access.wizard: bulk grant/revoke/regenerate of portal access for
    students (adults) or their family contacts (minors/applicants)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # action_grant_access()/action_invite_again() send a real portal-invitation
        # email (force_send=True) — neutralize real SMTP delivery (see CLAUDE.md).
        mock_outgoing_email(cls)

        # action_grant_access()'s mail.template has no email_from of its own, so Odoo falls
        # back to the calling user's own email, then to the company's alias-domain default -
        # this box's ems DB has a real alias domain configured, but a genuinely clean install
        # (CI) does not, so an admin_user with no email here silently resolves to no sender at
        # all on CI and fails deep inside ir_mail_server.build_email() - past where
        # mock_outgoing_email's send_email patch could ever catch it. Giving the user its own
        # email removes the dependency on that ambient, environment-specific company config.
        cls.admin_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Admin (Portal Wizard)', 'login': 'test_admin_portal_wizard',
            'email': 'admin.pw@example.com',
            'groups_id': [(4, cls.env.ref('ems.group_academic_admin').id), (4, cls.env.ref('base.group_user').id)],
        })
        cls.tutor_employee = cls.env['hr.employee'].create({
            'name': 'Test Tutor (Portal Wizard)', 'employee_type': 'teacher',
        })
        cls.tutor_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Tutor User (Portal Wizard)', 'login': 'test_tutor_portal_wizard',
            'groups_id': [(4, cls.env.ref('ems.group_teacher').id), (4, cls.env.ref('base.group_user').id)],
        })
        cls.tutor_employee.user_id = cls.tutor_user
        # A tutor of a DIFFERENT group: holds real ems.group_tutor access (needed just to
        # open the wizard at all — a plain, non-tutoring teacher can't create it, see
        # ir.model.access.csv), but is not the tutor of adult_student used below.
        cls.other_teacher_employee = cls.env['hr.employee'].create({
            'name': 'Test Other Teacher (Portal Wizard)', 'employee_type': 'teacher',
        })
        cls.other_teacher_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test Other Teacher (Portal Wizard)', 'login': 'test_other_teacher_portal_wizard',
            'groups_id': [(4, cls.env.ref('ems.group_teacher').id), (4, cls.env.ref('base.group_user').id)],
        })
        cls.other_teacher_employee.user_id = cls.other_teacher_user

        cls.level, cls.study, cls.group = create_level_study_group(cls, 'TPW', level={'name': 'Test Portal Wizard Level'}, study={
            'code': 'TPW001', 'acronym': 'TPWS', 'name': 'Test Portal Wizard Study',
        }, group={'tutor_id': cls.tutor_employee.id})
        cls.other_group = cls.env['ems.group'].create({
            'course': 1, 'acronym': 'B', 'level_id': cls.level.id, 'study_id': cls.study.id,
            'tutor_id': cls.other_teacher_employee.id,
        })

        cls.adult_student = cls.env['res.partner'].create({
            'name': 'Adult Student (Portal Wizard)', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id, 'email': 'adult.student.pw@example.com',
            'birth_date': date.today() - relativedelta(years=19),
        })
        cls.minor_student = cls.env['res.partner'].create({
            'name': 'Minor Student (Portal Wizard)', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
            'birth_date': date.today() - relativedelta(years=15),
        })
        cls.family_contact = cls.env['res.partner'].create({
            'name': 'Family Contact (Portal Wizard)', 'contact_type': 'family',
            'email': 'family.pw@example.com',
        })
        cls.relation_father = cls.env.ref('ems.relation_type_father')
        cls.env['res.partner.relation'].create({
            'left_partner_id': cls.family_contact.id,
            'type_id': cls.relation_father.id,
            'right_partner_id': cls.minor_student.id,
        })
        cls.orphan_minor = cls.env['res.partner'].create({
            'name': 'Orphan Minor (Portal Wizard)', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': cls.group.id,
            'birth_date': date.today() - relativedelta(years=15),
        })
        cls.applicant = cls.env['res.partner'].create({
            'name': 'Applicant (Portal Wizard)', 'contact_type': 'applicant', 'student_id': next_student_id(),
            'email': 'applicant.pw@example.com',
        })

    def _wizard(self, mode='grant', students=None, user=None):
        # Force English so assertions on the notification message text are stable
        # regardless of the current user's/DB's default language (this DB defaults to ca_ES).
        wizard = self.env['ems.portal.access.wizard'].with_user(user or self.admin_user).with_context(
            lang='en_US').create({
            'mode': mode,
            'student_ids': [(6, 0, (students or self.adult_student).ids)],
        })
        # create() (unlike the real form) never fires @api.onchange — rebuild the
        # preview explicitly so line_ids reflects the students just set, like the UI would.
        wizard._onchange_mode()
        return wizard

    def _simulate_login(self, user):
        # res.users.login_date is a related field onto log_ids (inverse of the magic
        # create_uid field) — the only real way to set it is to actually create a
        # res.users.log row authored by that user, not a direct field write.
        # with_user() forces su=False, so it must come BEFORE sudo(), not after, or the
        # ACL bypass is silently lost (portal users have no create rights on this model).
        self.env['res.users.log'].with_user(user).sudo().create({})

    # --- action_portal_access_bulk (cog-wheel entry point) --------------------

    def test_action_portal_access_bulk_returns_wizard_action(self):
        action = (self.adult_student | self.applicant).action_portal_access_bulk()
        self.assertEqual(action['res_model'], 'ems.portal.access.wizard')
        self.assertCountEqual(
            action['context']['active_ids'],
            (self.adult_student | self.applicant).ids)

    def test_action_portal_access_bulk_ignores_non_students(self):
        action = (self.adult_student | self.family_contact).action_portal_access_bulk()
        self.assertEqual(action['context']['active_ids'], self.adult_student.ids)

    def test_action_portal_access_bulk_accepts_an_ex_student(self):
        """Issue #1102: a former student can be given access to their grades. A family contact on its own
        still can't be managed (and the error is a real one: safe_eval has no `_`)."""
        ex_student = self.env['res.partner'].create({
            'name': 'Ex Student (Portal Wizard)', 'contact_type': 'withdrawal', 'student_id': next_student_id(),
            'email': 'ex.student.pw@example.com',
            'birth_date': date.today() - relativedelta(years=19),
        })
        self.assertEqual(ex_student.action_portal_access_bulk()['context']['active_ids'], ex_student.ids)
        with self.assertRaises(UserError):
            self.family_contact.action_portal_access_bulk()

    def test_action_portal_access_bulk_raises_on_empty_selection(self):
        with self.assertRaises(UserError):
            self.env['res.partner'].browse().action_portal_access_bulk()

    # --- _user_can_manage -----------------------------------------------------

    def test_user_can_manage_admin_any_student(self):
        wizard = self._wizard()
        self.assertTrue(wizard._user_can_manage(self.adult_student))
        self.assertTrue(wizard._user_can_manage(self.minor_student))

    def test_user_can_manage_tutor_only_own_student(self):
        wizard = self._wizard(user=self.tutor_user)
        self.assertTrue(wizard._user_can_manage(self.adult_student))

    def test_user_cannot_manage_not_tutored_student(self):
        wizard = self._wizard(user=self.other_teacher_user)
        self.assertFalse(wizard._user_can_manage(self.adult_student))

    # --- res.partner._ems_notification_recipients() -----------------------------

    def test_resolve_recipients_applicant_returns_self(self):
        wizard = self._wizard()
        self.assertEqual(self.applicant._ems_notification_recipients(), self.applicant)

    def test_resolve_recipients_adult_student_returns_self(self):
        wizard = self._wizard()
        self.assertEqual(self.adult_student._ems_notification_recipients(), self.adult_student)

    def test_resolve_recipients_minor_student_returns_family(self):
        wizard = self._wizard()
        self.assertEqual(self.minor_student._ems_notification_recipients(), self.family_contact)

    def test_resolve_recipients_minor_applicant_with_family_returns_family(self):
        """An ex-student coming back is an applicant, but his family relations survived
        the withdrawal: a minor's credentials must reach the family, not the minor."""
        returning = self.env['res.partner'].create({
            'name': 'Returning Minor (Portal Wizard)', 'contact_type': 'applicant', 'student_id': next_student_id(),
            'email': 'returning.minor.pw@example.com',
            'birth_date': date.today() - relativedelta(years=15),
        })
        self.env['res.partner.relation'].create({
            'left_partner_id': self.family_contact.id,
            'type_id': self.relation_father.id,
            'right_partner_id': returning.id,
        })
        wizard = self._wizard()
        self.assertEqual(returning._ems_notification_recipients(), self.family_contact)

    def test_resolve_recipients_minor_applicant_without_family_returns_self(self):
        """A real GEDAC preinscription has no family contacts yet: unchanged behaviour."""
        minor_applicant = self.env['res.partner'].create({
            'name': 'Minor Applicant (Portal Wizard)', 'contact_type': 'applicant', 'student_id': next_student_id(),
            'email': 'minor.applicant.pw@example.com',
            'birth_date': date.today() - relativedelta(years=15),
        })
        wizard = self._wizard()
        self.assertEqual(minor_applicant._ems_notification_recipients(), minor_applicant)

    def test_resolve_recipients_adult_applicant_returns_self_despite_family(self):
        adult_applicant = self.env['res.partner'].create({
            'name': 'Adult Applicant (Portal Wizard)', 'contact_type': 'applicant', 'student_id': next_student_id(),
            'email': 'adult.applicant.pw@example.com',
            'birth_date': date.today() - relativedelta(years=19),
        })
        self.env['res.partner.relation'].create({
            'left_partner_id': self.family_contact.id,
            'type_id': self.relation_father.id,
            'right_partner_id': adult_applicant.id,
        })
        wizard = self._wizard()
        self.assertEqual(adult_applicant._ems_notification_recipients(), adult_applicant)

    def test_resolve_recipients_minor_without_family_is_empty(self):
        wizard = self._wizard()
        self.assertFalse(self.orphan_minor._ems_notification_recipients())

    # --- default_get / _build_lines --------------------------------------------

    def test_default_get_filters_by_manage_and_builds_lines(self):
        wizard = self.env['ems.portal.access.wizard'].with_user(self.tutor_user).with_context(
            active_ids=(self.adult_student | self.applicant).ids, lang='en_US').create({})
        # The applicant is not the tutor's tutorand: only the adult student passes.
        self.assertEqual(wizard.student_ids, self.adult_student)
        self.assertEqual(wizard.line_ids.recipient_id, self.adult_student)

    def test_build_lines_no_family_contact_note(self):
        """A minor with no family on file still gets his own view-only account: the missing
        family is flagged on his line."""
        self.orphan_minor.email = 'orphan.minor.pw@example.com'
        wizard = self._wizard(students=self.orphan_minor)
        line = wizard.line_ids
        self.assertEqual(line.recipient_id, self.orphan_minor)
        self.assertEqual(line.note, 'No family contact found')

    def test_build_lines_minor_gets_family_and_himself(self):
        self.minor_student.email = 'minor.student.pw@example.com'
        wizard = self._wizard(students=self.minor_student)
        self.assertEqual(wizard.line_ids.recipient_id, self.family_contact | self.minor_student)
        self.assertFalse(any(wizard.line_ids.mapped('note')))

    def test_portal_access_recipients_add_the_student_only(self):
        """Only portal access adds the student: whatever is addressed to him on his behalf
        (authorizations, convalidation notices) still goes to his family."""
        self.assertEqual(self.minor_student._ems_portal_access_recipients(),
                         self.family_contact | self.minor_student)
        self.assertEqual(self.adult_student._ems_portal_access_recipients(), self.adult_student)
        self.assertEqual(self.minor_student._ems_notification_recipients(), self.family_contact)

    def test_build_lines_no_email_note(self):
        no_email_adult = self.env['res.partner'].create({
            'name': 'No Email Adult (Portal Wizard)', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=20),
        })
        wizard = self._wizard(students=no_email_adult)
        self.assertEqual(wizard.line_ids.note, 'Recipient without email')

    def test_build_lines_has_portal_and_connected_flags(self):
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Portal User (Portal Wizard)', 'login': 'adult.student.pw@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self.adult_student.user_ids = [(4, portal_user.id)]
        wizard = self._wizard()
        self.assertTrue(wizard.line_ids.has_portal)
        self.assertFalse(wizard.line_ids.connected)

        self._simulate_login(portal_user)
        wizard._onchange_mode()
        self.assertTrue(wizard.line_ids.connected)

    def _portal_user(self, name='Portal User (Portal Wizard)'):
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': name, 'login': 'adult.student.pw@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self.adult_student.user_ids = [(4, portal_user.id)]
        return portal_user

    def test_lines_start_ticked_where_the_mode_has_work_to_do(self):
        wizard = self._wizard()
        self.assertTrue(wizard.line_ids.selected, "granting: a recipient without access is ticked")
        self._portal_user()
        for mode, ticked in (('grant', False), ('regenerate', True), ('revoke', True)):
            wizard.mode = mode
            wizard._onchange_mode()
            self.assertEqual(wizard.line_ids.selected, ticked, mode)

    def test_revoked_access_is_not_current_access(self):
        portal_user = self._portal_user()
        portal_user.action_archive()
        wizard = self._wizard()
        self.assertFalse(wizard.line_ids.has_portal)
        self.assertTrue(wizard.line_ids.selected)

    # --- action_apply: grant/revoke/resend --------------------------------------

    def test_action_apply_grant_creates_portal_user(self):
        wizard = self._wizard(mode='grant')
        wizard.action_apply()
        user = self.adult_student.user_ids
        self.assertTrue(user)
        self.assertTrue(user._is_portal())

    def test_action_apply_grant_minor_and_family(self):
        self.minor_student.email = 'minor.student.grant.pw@example.com'
        result = self._wizard(students=self.minor_student).action_apply()
        self.assertIn('2 access(es) granted', result['params']['message'])
        self.assertTrue(self.minor_student.user_ids._is_portal())
        self.assertTrue(self.family_contact.user_ids._is_portal())
        self.assertTrue(self.minor_student._ems_portal_is_view_only())

    def test_action_apply_grant_minor_without_email_still_grants_family(self):
        result = self._wizard(students=self.minor_student).action_apply()
        self.assertIn('has no email', result['params']['message'])
        self.assertFalse(self.minor_student.user_ids)
        self.assertTrue(self.family_contact.user_ids._is_portal())

    def test_action_apply_revoke_archives_portal_user(self):
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Revoke Portal User (Portal Wizard)', 'login': 'adult.student.pw@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self.adult_student.user_ids = [(4, portal_user.id)]
        wizard = self._wizard(mode='revoke')
        wizard.action_apply()
        self.assertFalse(portal_user.active)

    def test_action_apply_regenerate_also_reaches_who_already_logged_in(self):
        self._simulate_login(self._portal_user())
        result = self._wizard(mode='regenerate').action_apply()
        self.assertIn('1 password link(s) sent', result['params']['message'])

    def test_action_apply_skips_unticked_recipients(self):
        wizard = self._wizard()
        wizard.line_ids.selected = False
        result = wizard.action_apply()
        self.assertIn('Nothing to do', result['params']['message'])
        self.assertFalse(self.adult_student.user_ids)

    def test_action_apply_grant_login_held_by_unrelated_contact_opens_popup(self):
        holder = self.env['res.partner'].create({'name': 'Stray Contact (Portal Wizard)'})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Stray User (Portal Wizard)', 'login': self.adult_student.email,
            'partner_id': holder.id,
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        result = self._wizard().action_apply()
        self.assertEqual(result['res_model'], 'ems.portal.access.result')
        line = self.env['ems.portal.access.result'].browse(result['res_id']).conflict_ids
        self.assertEqual(line.holder_id, holder)
        self.assertFalse(line.related)
        self.assertIn('not assigned to this student', line.advice)
        self.assertFalse(self.adult_student.user_ids)

    # --- action_apply: issues ---------------------------------------------------

    def test_action_apply_issue_not_your_student(self):
        wizard = self._wizard(user=self.other_teacher_user)
        # Bypass default_get's own filtering to reach action_apply's own guard directly.
        wizard.sudo().student_ids = self.adult_student
        result = wizard.action_apply()
        self.assertIn('not your student', result['params']['message'])

    def test_action_apply_issue_adult_student_without_email(self):
        no_email_adult = self.env['res.partner'].create({
            'name': 'No Email Adult 2 (Portal Wizard)', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=20),
        })
        wizard = self._wizard(students=no_email_adult)
        result = wizard.action_apply()
        self.assertIn('without main email', result['params']['message'])

    def test_action_apply_issue_no_family_contact(self):
        wizard = self._wizard(students=self.orphan_minor)
        result = wizard.action_apply()
        self.assertIn('no family contact to manage', result['params']['message'])

    # --- res.partner._ems_sync_portal_login (a reactivated user keeps its old login) ----------

    def test_sync_user_login_resyncs_email_on_regrant(self):
        old_email = 'old.login.pw@example.com'
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Stale Login Portal User (Portal Wizard)', 'login': old_email, 'email': old_email,
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])], 'active': False,
        })
        self.adult_student.user_ids = [(4, portal_user.id)]
        self.adult_student._ems_sync_portal_login()
        self.assertEqual(portal_user.login, 'adult.student.pw@example.com')

    def test_sync_user_login_skips_on_login_conflict(self):
        old_email = 'old.login2.pw@example.com'
        portal_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Conflict Login Portal User (Portal Wizard)', 'login': old_email, 'email': old_email,
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])], 'active': False,
        })
        # Another user already owns the target login.
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Login Owner (Portal Wizard)', 'login': 'adult.student.pw@example.com',
        })
        self.adult_student.user_ids = [(4, portal_user.id)]
        self.adult_student._ems_sync_portal_login()
        self.assertEqual(portal_user.login, old_email)

    def test_login_held_by_a_contact_assigned_to_the_student_says_they_cannot_share_it(self):
        # A second family contact of the same student already holds the login this one needs.
        other = self.env['res.partner'].create({
            'name': 'Other Family (Portal Wizard)', 'contact_type': 'family', 'email': 'other.family.pw@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': other.id, 'type_id': self.relation_father.id,
            'right_partner_id': self.minor_student.id})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Other Family User (Portal Wizard)', 'login': self.family_contact.email,
            'partner_id': other.id, 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        conflict = self.family_contact.with_context(lang='en_US')._ems_portal_login_conflict(self.minor_student)
        self.assertEqual(conflict['holder_id'], other.id)
        self.assertTrue(conflict['related'])
        self.assertIn('cannot share a portal login', conflict['advice'])

    def test_the_bulk_action_is_offered_only_to_who_can_open_the_wizard(self):
        action = self.env.ref('ems.action_portal_access_bulk')
        offered = action.groups_id
        self.assertIn(self.env.ref('ems.group_tutor'), offered)
        self.assertNotIn(self.env.ref('ems.group_teacher'), offered)
        wizard_access = self.env['ir.model.access'].search([
            ('model_id.model', '=', 'ems.portal.access.wizard'), ('perm_create', '=', True)])
        self.assertLessEqual(offered, wizard_access.mapped('group_id'))
