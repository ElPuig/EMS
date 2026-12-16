from datetime import date
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo.tests import tagged, HttpCase

from odoo.addons.queue_job.job import Job

from .common import (
    cancel_google_account_creation, create_level_study_group, create_role_employee, create_role_user,
    next_student_id,
)


@tagged('post_install', '-at_install')
class TestStudentGoogleWorkspaceTour(HttpCase):
    """Browser coverage for the leaving lifecycle banners/buttons on the student form.

    The two date fields drive their own banners and buttons independently of
    google_ws_state, so nothing in the TransactionCase suites renders them.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Deleting the account goes through the (dry-run) Directory API path, and the
        # seeding below can post chatter notes: never let a test reach Google or SMTP.
        mail_patcher = patch(
            'odoo.addons.base.models.ir_mail_server.IrMailServer.send_email')
        mail_patcher.start()
        cls.addClassCleanup(mail_patcher.stop)

    def _seed_student(self, name, **vals):
        # "0000 " prefix: res.partner's _order is "name", so the seeded students sort
        # first on the list's very first page among the real ones already in this DB.
        base = {
            'name': '0000 %s' % name,
            'contact_type': 'student', 'student_id': next_student_id(),
            'email': '%s@example.com' % name.lower().replace(' ', '.'),
        }
        base.update(vals)
        return self.env['res.partner'].create(base)

    def test_student_google_workspace_lifecycle_tour(self):
        # Logged in as the secretary, the least-privileged role managing the account's
        # lifecycle (create_role_user sets en_US for the English banner text).
        secretary = create_role_user(self, 'secretary', 'test_gw_lifecycle_tour_secretary',
                                     email='secretary.lifecycle@example.com')
        self.env.company.write({
            'google_ws_enabled': True,
            'google_ws_dry_run': True,
            'google_ws_domain': 'elpuig.xeill.net',
        })
        scheduled = self._seed_student(
            'GW Student Scheduled', student_id='9990000001',
            student_email='gw.scheduled@elpuig.xeill.net')
        scheduled.write({'active': False})
        scheduled.google_ws_deactivation_date = date.today() + relativedelta(days=30)

        suspended = self._seed_student(
            'GW Student Suspended', student_id='9990000002',
            student_email='gw.suspended@elpuig.xeill.net',
            google_ws_suspended=True)
        suspended.write({'active': False})
        suspended.google_ws_deletion_date = date.today() + relativedelta(days=30)

        # To observe this tour in a real browser during development:
        #   self.start_tour("/odoo", "ems_student_google_workspace_lifecycle",
        #                   login=secretary.login, watch=True)
        self.start_tour(
            "/odoo", "ems_student_google_workspace_lifecycle", login=secretary.login)
        self.assertEqual(scheduled.google_ws_deactivation_date, date.today() + relativedelta(days=60))

    def test_student_google_password_reset_tour(self):
        # Issue #478: logged in as the TAC team, the least-privileged role allowed to reset.
        self.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
        })
        tac = create_role_user(self, 'tac', 'test_tac_gw_reset_tour', name='TAC Reset Tour')
        student = self._seed_student('GW Student Reset', student_email='gw.reset@elpuig.xeill.net')
        self.env['ems.student.document'].create({
            'partner_id': student.id, 'doc_type': 'google_credentials', 'status': 'approved',
        })
        # The real delivery runs (new document + welcome email, whose transport is mocked above);
        # only the PDF rendering is skipped.
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                          return_value=(b'%PDF-1.4 x', 'pdf')):
            self.start_tour(f"/odoo/res.partner/{student.id}", "ems_student_google_password_reset",
                            login=tac.login)
        documents = self.env['ems.student.document'].search([('partner_id', '=', student.id)])
        self.assertEqual(sorted(documents.mapped('status')), ['approved', 'cancelled'])

    def test_student_google_password_reset_tutor_tour(self):
        # Issue #490: the tutor is now the least-privileged role allowed to reset, and the one
        # the button's per-record can_reset_google_password actually gates.
        self.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
        })
        tutor_user = create_role_user(self, 'tutor', 'test_tutor_gw_reset_tour', name='Tutor Reset Tour')
        tutor = create_role_employee(self, tutor_user)
        __, __, group = create_level_study_group(self, 'GWT', group={'tutor_id': tutor.id})
        student = self._seed_student(
            'GW Student Reset Tutor', student_email='gw.reset.tutor@elpuig.xeill.net',
            main_group_id=group.id)
        self.env['ems.student.document'].create({
            'partner_id': student.id, 'doc_type': 'google_credentials', 'status': 'approved',
        })
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                          return_value=(b'%PDF-1.4 x', 'pdf')):
            self.start_tour(f"/odoo/res.partner/{student.id}",
                            "ems_student_google_password_reset_tutor", login=tutor_user.login)
        documents = self.env['ems.student.document'].search([('partner_id', '=', student.id)])
        self.assertEqual(sorted(documents.mapped('status')), ['approved', 'cancelled'])

    def test_student_google_account_create_tutor_tour(self):
        # Issue #513: the tutor is the least-privileged role allowed to create the account, and the
        # one the button's per-record can_create_google_account actually gates.
        self.env.company.write({
            'google_ws_enabled': True, 'google_ws_dry_run': True, 'google_ws_domain': 'elpuig.xeill.net',
            'google_ws_ou_minor': '/alumnos', 'google_ws_ou_adult': '/alumnos/+18',
        })
        tutor_user = create_role_user(self, 'tutor', 'test_tutor_gw_create_tour', name='Tutor Create Tour')
        tutor = create_role_employee(self, tutor_user)
        __, __, group = create_level_study_group(self, 'GWC', group={'tutor_id': tutor.id})
        student = self._seed_student(
            'GW Student Create Tutor', firstname='GW Student', lastname='Create Tutor',
            main_group_id=group.id, birth_date=date.today() - relativedelta(years=15))
        # Seeded with every field it needs, so its automatic creation is already queued and the
        # button hidden (#582): cancelled here so the tutor gets to press it.
        cancel_google_account_creation(student)
        self.start_tour(f"/odoo/res.partner/{student.id}",
                        "ems_student_google_account_create_tutor", login=tutor_user.login)
        # The press queued exactly one job, run as the tutor; running it creates the account.
        jobs = self.env['queue.job'].search([
            ('identity_key', '=', student._gw_create_job_key()), ('state', '=', 'pending')])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs.user_id, tutor_user)
        self.assertFalse(student.student_email)
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                          return_value=(b'%PDF-1.4 x', 'pdf')):
            Job.load(self.env, jobs.uuid).perform()
        self.assertTrue(student.student_email)
