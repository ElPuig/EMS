import io
import zipfile
from datetime import timedelta

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user
from .test_erasmus import PDF
from .test_erasmus_economy import ErasmusEconomyMixin
from .test_erasmus_grant import ErasmusGrantCase


class ErasmusProjectPathCase(ErasmusEconomyMixin, ErasmusGrantCase):
    """Issue #1017 - a project of a call year with no seeded support rates, and the people who read it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.director_user = create_role_user(cls, 'director', 'test_project_path_director')
        cls.vet = cls.env['ems.erasmus.project'].create({
            'name': '2019-1-ES01-KA121-VET-000001017', 'kind': 'ka121_vet', 'budget': 10000})
        cls.hed = cls.env['ems.erasmus.project'].create({
            'name': '2019-1-ES01-KA131-HED-000001017', 'kind': 'ka131_hed', 'budget': 5000})

    def _step(self, project=None, user=None):
        project = (project or self.vet).with_user(user or self.erasmus_user)
        project.invalidate_recordset()
        return project.step_key, project.step_state

    def _steps(self, project=None):
        project = project or self.vet
        return {step['key']: step['state'] for step in project._ems_current_steps()[project][0]}

    def _add_document(self, document_type, project=None, **vals):
        return self.env['ems.erasmus.project.document'].create({
            'project_id': (project or self.vet).id, 'name': document_type, 'document_type': document_type,
            'attachment_ids': [(0, 0, {'name': f'{document_type}.pdf', 'raw': PDF})], **vals})

    def _figures_add_up(self, project):
        self.assertAlmostEqual(project.grant_current, project.committed_amount + project.available_amount)
        self.assertAlmostEqual(project.committed_amount, project.paid_amount + project.pending_amount)
        self.assertAlmostEqual(project.pending_amount, project.requested_amount + project.unrequested_amount)

    def _ready_to_close(self):
        """A project whose period is over, with its documents and its balance."""
        today = self.env['ems.datetime_utils'].get_local_today()
        self.vet.write({'date_start': today - timedelta(days=400), 'date_end': today - timedelta(days=1)})
        self._add_document('agreement')
        self._add_document('final_report')
        self._wizard(self.vet.with_user(self.erasmus_user).action_open_balance_wizard(), self.erasmus_user)


@tagged('post_install', '-at_install')
class TestErasmusMoneyStates(ErasmusProjectPathCase):
    """Issue #1017 - forecast, committed, requested and transferred are kept apart."""

    def test_an_invoice_of_two_projects_is_split_to_the_cent(self):
        """50.01 € and 50 €: the odd cent always goes to the mobility created first."""
        first, second = self._preparing()
        first.write({'project_id': self.vet.id, 'grant_amount': 1000})
        other = self.hed.copy({'name': '2019-1-ES01-KA121-VET-000001018', 'kind': 'ka121_vet'})
        second.write({'project_id': other.id, 'grant_amount': 1000})
        invoice = self._invoice(second | first, 100.01, reviewed=False)
        shares = {share.project_id: share.amount for share in invoice.provision_ids}
        self.assertEqual(shares, {min(first, second, key=lambda mobility: mobility.id).project_id: 50.01,
                                  max(first, second, key=lambda mobility: mobility.id).project_id: 50})
        invoice.mobility_ids = [(6, 0, (first | second).ids)]
        self.assertEqual({share.project_id: share.amount for share in invoice.provision_ids}, shares,
                         "Whatever the order the participants are chosen in.")
        self.assertEqual((self.vet.requested_amount, other.requested_amount), (0, 0))
        invoice.with_user(self.erasmus_user).action_review()
        self.assertEqual((self.vet.requested_amount, other.requested_amount),
                         (shares[self.vet], shares[other]), "Each project is asked for its own share.")
        self._transfer(invoice, self.secretary_user)
        self.assertEqual((self.vet.paid_amount, other.paid_amount), (shares[self.vet], shares[other]))
        self._figures_add_up(self.vet)
        self._figures_add_up(other)

    def test_reviewing_an_invoice_requests_its_payment_and_pays_nothing(self):
        first, _second = self._preparing()
        first.write({'project_id': self.vet.id, 'grant_amount': 1500})
        team = self.env['ems.erasmus.call']._ems_erasmus_team()
        invoice = self.env['ems.erasmus.invoice'].with_user(self.secretary_user).create({
            'name': 'F-208', 'amount': 400, 'mobility_ids': [(6, 0, first.ids)]})
        self.assertEqual(invoice.state, 'to_review')
        self.assertEqual(invoice.sudo().activity_ids.user_id, team, "The Erasmus team is asked to review it.")
        with self.assertRaises(UserError):
            invoice.with_user(self.secretary_user).action_register_transfer()
        with self.assertRaises(AccessError):
            invoice.with_user(self.secretary_user).action_review()
        with self.assertRaises(AccessError):
            invoice.with_user(self.erasmus_user).write({'state': 'to_pay'})
        with self.assertRaises(AccessError):
            invoice.with_user(self.erasmus_user).write({'reviewed_by_id': self.erasmus_user.id})
        with self.assertRaises(AccessError):
            self.env['ems.erasmus.invoice'].with_user(self.secretary_user).create({
                'name': 'F-209', 'amount': 400, 'reviewed_by_id': self.erasmus_user.id})
        paid = self.vet.paid_amount
        invoice.with_user(self.erasmus_user).action_review()
        self.assertEqual((invoice.state, invoice.reviewed_by_id), ('to_pay', self.erasmus_user))
        self.assertFalse(invoice.paid_date)
        self.assertEqual((self.vet.paid_amount, self.vet.requested_amount), (paid, 400))
        self.assertNotIn(self.erasmus_user, invoice.sudo().activity_ids.user_id)
        self.assertTrue(invoice.sudo().activity_ids, "The Secretary is asked to pay it.")
        with self.assertRaises(UserError):
            invoice.with_user(self.erasmus_user).action_review()

    def test_a_reviewed_invoice_that_changes_is_reviewed_again(self):
        first, _second = self._preparing()
        invoice = self._invoice(first, 400)
        invoice.with_user(self.erasmus_user).description = 'Flights'
        self.assertEqual(invoice.state, 'to_pay', "The description changes nothing of what was reviewed.")
        invoice.with_user(self.secretary_user).amount = 4000
        self.assertEqual((invoice.state, invoice.reviewed_by_id.id), ('to_review', False))
        self.assertEqual(invoice.activity_ids.user_id, self.env['ems.erasmus.call']._ems_erasmus_team())

    def test_an_invoice_with_shares_that_do_not_add_up_is_not_reviewed(self):
        first, second = self._preparing()
        invoice = self._invoice(first | second, 400, reviewed=False)
        invoice.provision_ids[0].amount = 100
        with self.assertRaises(UserError):
            invoice.with_user(self.erasmus_user).action_review()

    def test_a_transfer_keeps_the_reference_of_the_bank(self):
        expense = self._expense(self.vet, 100)
        with self.assertRaises(UserError):
            self._transfer_expense(expense, '  ')
        self._transfer_expense(expense, 'TR-2019-7')
        self.assertEqual((expense.state, expense.transfer_reference), ('paid', 'TR-2019-7'))
        with self.assertRaises(AccessError):
            expense.with_user(self.erasmus_user).write({'transfer_reference': 'Another'})
        self._undo(expense, self.secretary_user)
        self.assertFalse(expense.transfer_reference)
        self.assertIn('TR-2019-7', expense.message_ids[0].body)

    def _transfer_expense(self, expense, reference):
        self._wizard(expense.with_user(self.secretary_user).action_register_transfer(), self.secretary_user,
                     reference=reference)

    def test_the_six_figures_add_up_in_every_state(self):
        first, second = self._preparing()
        first.write({'project_id': self.vet.id, 'grant_amount': 1500})
        second.write({'project_id': self.vet.id, 'grant_amount': 900})
        self._figures_add_up(self.vet)
        first.action_request_prefinancing()
        loose = self.env['ems.erasmus.invoice'].create({'name': 'F-LOOSE', 'amount': 60, 'project_id': self.vet.id})
        expense = self._expense(self.vet, 300)
        self.assertEqual(self.vet.requested_amount, sum(first.payment_ids.mapped('amount')) + 300,
                         "An invoice still to review is committed, not requested.")
        self._figures_add_up(self.vet)
        loose.action_review()
        self._transfer(first.payment_ids, self.secretary_user)
        self._pay(expense, self.secretary_user)
        self.assertEqual(self.vet.requested_amount, 60)
        self.assertEqual(self.vet.paid_amount, sum(first.payment_ids.mapped('amount')) + 300)
        self._figures_add_up(self.vet)
        self.vet.final_grant = 9000
        self.assertEqual(self.vet.grant_current, 9000, "Once SEPIE recognises it, the final grant is the grant.")
        self._figures_add_up(self.vet)

    def test_the_excel_carries_the_states_and_is_logged(self):
        expense = self._expense(self.vet, 100)
        self._pay(expense, self.secretary_user)
        self.env['ems.erasmus.project.amendment'].create({'project_id': self.vet.id, 'amount': 500})
        content = self.vet.with_user(self.director_user)._ems_download_economy()
        workbook = openpyxl.load_workbook(io.BytesIO(content))
        summary = {row[0]: row[1] for row in workbook.worksheets[0].iter_rows(values_only=True)}
        self.assertEqual((summary['Requested from the Secretary'], summary['Amendments']), (0, 500))
        expenses = [row for row in workbook['Expenses'].iter_rows(values_only=True)]
        self.assertIn('TR-TEST-1', expenses[1])
        export = self.vet.export_ids
        self.assertEqual((export.scope, export.requester_id, export.state), ('economy', self.director_user, 'done'))
        with self.assertRaises(AccessError):
            self.vet.with_user(self.teacher_user)._ems_download_economy()
        self.assertEqual(self.vet.export_ids, export, "Nothing was downloaded.")


@tagged('post_install', '-at_install')
class TestErasmusReconciliation(ErasmusProjectPathCase):
    """Issue #1017 - an expense corrected after paying it, and one typed wrong."""

    def _corrected(self):
        """Paid at 220 €, corrected to 180 €."""
        expense = self._expense(self.vet, 220, concept='Translation')
        self._pay(expense, self.secretary_user)
        self._wizard(expense.with_user(self.erasmus_user).action_correct(), self.erasmus_user, reason='Credit note', amount=180)
        return expense

    def _reconcile(self, expense, user=None, **vals):
        user = user or self.erasmus_user
        return self._wizard(expense.with_user(user).action_open_reconcile_wizard(), user, **{'note': 'TR-BACK', **vals})

    def test_the_difference_comes_back_and_the_payment_stays(self):
        expense = self._corrected()
        self.assertEqual((expense.transferred_amount, expense.to_reconcile_amount), (220, 40))
        self.assertIn('reconcile the difference', self.vet.economy_warnings)
        self.assertEqual(self.vet.paid_amount, 220)
        self._reconcile(expense, kind='refund')
        self.assertEqual((expense.transferred_amount, expense.refunded_amount, expense.to_reconcile_amount), (220, 40, 0))
        self.assertEqual((expense.state, expense.transfer_reference), ('paid', 'TR-TEST-1'), "Not rewritten.")
        self.assertEqual((self.vet.committed_amount, self.vet.paid_amount, self.vet.pending_amount), (180, 180, 0))
        self.assertNotIn('reconcile the difference', self.vet.economy_warnings)
        self._figures_add_up(self.vet)
        with self.assertRaises(UserError):
            expense.with_user(self.erasmus_user).action_open_reconcile_wizard()

    def test_the_difference_is_accepted_as_a_cost(self):
        expense = self._corrected()
        self._reconcile(expense, kind='adjustment', note='Cancellation fee')
        self.assertEqual((expense.amount, expense.to_reconcile_amount), (180, 0))
        self.assertEqual((self.vet.committed_amount, self.vet.paid_amount), (220, 220), "It did go out.")
        self.assertIn('Cancellation fee', expense.message_ids[0].body)

    def test_it_is_settled_in_parts_and_never_beyond(self):
        expense = self._corrected()
        self._reconcile(expense, kind='refund', amount=15)
        self.assertEqual(expense.to_reconcile_amount, 25)
        for wrong in ({'amount': 26}, {'amount': 0}, {'note': ' '}):
            with self.assertRaises(UserError):
                self._reconcile(expense, **wrong)
        with self.assertRaises(AccessError):
            self._reconcile(expense, user=self.secretary_user)
        with self.assertRaises(AccessError):
            expense.reconciliation_ids.with_user(self.erasmus_user).write({'amount': 40})
        with self.assertRaises(UserError):
            expense.with_user(self.secretary_user).action_mark_unpaid()

    def test_corrected_upwards_after_a_refund_asks_for_what_is_missing(self):
        expense = self._corrected()
        self._reconcile(expense, kind='refund')
        self._wizard(expense.with_user(self.erasmus_user).action_correct(), self.erasmus_user, reason='Again', amount=200)
        difference = self.vet.expense_ids - expense
        self.assertEqual((expense.amount, difference.amount, expense.to_reconcile_amount), (180, 20, 0))

    def test_a_disproportionate_expense_warns_and_is_cancelled_with_a_reason(self):
        with Form(self.env['ems.erasmus.expense'].with_user(self.erasmus_user)) as form:
            form.project_id = self.vet
            form.concept = 'Catering'
            form.amount = 99.99
            self.assertFalse(form.is_disproportionate)
            form.amount = 99999
            self.assertTrue(form.is_disproportionate, "It warns while typing it.")
        expense = form.record
        self.assertEqual(expense.state, 'to_pay', "A warning, not a block.")
        self.assertIn('more than what the project has left', self.vet.economy_warnings)
        small = self._expense(self.vet, 10)
        self.assertFalse(small.is_disproportionate, "The big one is to blame, not every one after it.")
        with self.assertRaises(UserError):
            self._cancel_expense(expense, reason=' ')
        self._cancel_expense(expense, reason='One nine too many')
        self.assertEqual((expense.state, expense.cancel_reason), ('cancelled', 'One nine too many'))
        self.assertFalse(expense.activity_ids, "The Secretary is not asked to pay it any more.")
        self.assertEqual(self.vet.committed_amount, 10)
        self.assertNotIn('more than what the project has left', self.vet.economy_warnings)

    def test_no_grant_yet_marks_nothing_as_disproportionate(self):
        self.vet.budget = 0
        self.assertFalse(self._expense(self.vet, 50).is_disproportionate)


@tagged('post_install', '-at_install')
class TestErasmusProjectPath(ErasmusProjectPathCase):
    """Issue #1017 - the project's path, its closure and what is left of it for an audit."""

    def test_the_path_goes_from_the_grant_to_the_closure(self):
        self.vet.budget = 0
        self.assertEqual(self._step(), ('grant', 'now'))
        with self.assertRaises(UserError):
            self.vet.with_user(self.erasmus_user).action_ems_confirm_budget()
        self.vet.budget = 10000
        self.assertEqual(self._step(), ('agreement', 'now'))
        action = self.vet.with_user(self.erasmus_user).action_add_agreement()
        document = self.env['ems.erasmus.project.document'].with_user(self.erasmus_user).with_context(action['context']).create({})
        self.assertEqual((document.document_type, document.category), ('agreement', '03_Economia'))
        self.assertEqual(self._step(), ('agreement', 'now'), "Its file is still missing.")
        self.assertEqual(self.vet.with_user(self.erasmus_user).action_add_agreement()['res_id'], document.id)
        document.attachment_ids = [(0, 0, {'name': 'agreement.pdf', 'raw': PDF})]
        self.assertEqual(self._step(), ('mobilities', 'blocked'))
        today = self.env['ems.datetime_utils'].get_local_today()
        self.vet.date_end = today - timedelta(days=1)
        self.assertEqual(self._step(), ('final_report', 'now'), "Done while SEPIE's balance is awaited.")
        self._add_document('final_report')
        self.assertEqual(self._step(), ('balance', 'blocked'))
        with self.assertRaises(UserError):
            self.vet.with_user(self.erasmus_user).action_close()
        with self.assertRaises(AccessError):
            self.vet.with_user(self.erasmus_user).write({'closed_date': today})
        self._wizard(self.vet.with_user(self.erasmus_user).action_open_balance_wizard(), self.erasmus_user, final_grant=9500)
        self.assertEqual((self.vet.final_grant, self.vet.received_amount, self.vet.to_receive_amount), (9500, 9500, 0))
        self.assertEqual(self.vet.final_payment_date, today)
        self.assertEqual(self._step(), ('close', 'now'))
        self.assertEqual(self._steps()['interim_report'], 'optional')

    def test_the_balance_gives_back_what_was_received_in_excess(self):
        self.env['ems.erasmus.project.income'].create({'project_id': self.vet.id, 'amount': 8000})
        self._wizard(self.vet.with_user(self.erasmus_user).action_open_balance_wizard(), self.erasmus_user, final_grant=7200)
        self.assertEqual(self.vet.income_ids.filtered(lambda income: income.kind == 'balance').amount, -800)
        self.assertEqual((self.vet.received_amount, self.vet.to_receive_amount), (7200, 0))

    def test_the_payments_come_before_the_mobilities(self):
        first, _second = self._preparing()
        first.write({'project_id': self.vet.id, 'grant_amount': 1500})
        self._add_document('agreement')
        invoice = self._invoice(first, 400, reviewed=False)
        self.assertEqual(self._step(), ('invoices', 'now'))
        action = self.vet.with_user(self.erasmus_user).action_review_invoices()
        self.assertEqual(action['res_id'], invoice.id)
        invoice.action_review()
        self.assertEqual(self._step(), ('transfers', 'blocked'))
        self.assertIn('400', self.vet.with_user(self.erasmus_user).path_rows_html)
        self._transfer(invoice, self.secretary_user)
        self.assertEqual(self._step(), ('mobilities', 'blocked'))

    def test_what_a_participant_owes_stays_until_it_is_zero(self):
        """A grant lowered to 1,150 € after an advance of 1,280 €, and 1,280 € given back in two parts by
        whoever cancels: the step asks for it until nothing is left."""
        first, second = self._preparing()
        self._add_document('agreement')
        (first | second).write({'project_id': self.vet.id, 'grant_amount': 1600, 'prefinancing_percent': 80})
        (first | second).action_request_prefinancing()
        self._transfer((first | second).payment_ids, self.secretary_user)
        first.grant_amount = 1150
        self.assertEqual((first.refund_pending, self._step()), (130, ('refunds', 'now')))
        self.assertIn('130', self.vet.with_user(self.erasmus_user).path_rows_html)
        self._wizard(self.vet.with_user(self.erasmus_user).action_settle_refund(), self.erasmus_user)
        self.assertEqual(self._step(), ('mobilities', 'blocked'))
        second.cancel_reason = 'Illness'
        second.action_cancel()
        self._wizard(self.vet.with_user(self.erasmus_user).action_settle_refund(), self.erasmus_user, amount=800)
        self.assertEqual((second.refund_pending, self._step()), (480, ('refunds', 'now')))
        self._wizard(self.vet.with_user(self.erasmus_user).action_settle_refund(), self.erasmus_user, amount=480)
        self.assertEqual((second.refund_pending, self._steps()['refunds']), (0, 'done'))

    def test_a_low_score_asks_for_an_improvement_meanwhile(self):
        first, _second = self._preparing()
        first.project_id = self.vet
        self._add_document('agreement')
        self.env['ems.erasmus.satisfaction'].sudo().create({
            'mobility_id': first.id, 'partner_id': first.partner_id.id, 'kind': 'individual', 'project_id': self.vet.id,
            'participant_type': 'student_gm', 'state': 'answered', 'score': 4})
        self.assertEqual(self._step(), ('improvement', 'now'), "The mobilities are still under way.")
        action = self.vet.with_user(self.erasmus_user).action_open_low_surveys()
        self.assertEqual(len(self.env['ems.erasmus.satisfaction'].search(action['domain'])), 1)

    def test_the_team_gets_the_step_as_a_task_and_the_others_do_not(self):
        self.env.cr.precommit.run()
        activity_type = self.env.ref('ems.mail_activity_erasmus_project_step')
        tasks = lambda: self.vet.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type)
        self.assertEqual(tasks().user_id, self.env['ems.erasmus.call']._ems_erasmus_team())
        self.assertEqual(self.vet.step_key, 'agreement')
        self._add_document('agreement')
        self.env.cr.precommit.run()
        self.assertFalse(tasks(), "The mobilities are nobody's task.")
        self.env['ems.erasmus.project']._cron_project_path()
        self.assertFalse(tasks())

    def test_who_reads_the_path_and_who_takes_it(self):
        self.vet.invalidate_recordset()
        for user, can_act in ((self.erasmus_user, True), (self.secretary_user, False), (self.hos_user, False),
                              (self.director_user, False)):
            project = self.vet.with_user(user)
            project.invalidate_recordset()
            self.assertEqual((project.step_key, bool(project.step_action)), ('agreement', can_act), user.login)
        with self.assertRaises(AccessError):
            self.vet.with_user(self.hos_user).read(['path_rows_html'])
        for action in ('action_close', 'action_add_agreement', 'action_open_balance_wizard', 'action_settle_refund',
                       'action_review_invoices', 'action_open_low_surveys', 'action_open_reopen_wizard'):
            with self.assertRaises(AccessError):
                getattr(self.vet.with_user(self.secretary_user), action)()

    def test_a_closed_project_is_archived_and_read_only(self):
        expense = self._expense(self.vet, 100, category='other')
        self._pay(expense, self.secretary_user)
        first, _second = self._preparing()
        first.write({'project_id': self.vet.id, 'grant_amount': 500})
        self._ready_to_close()
        with self.assertRaises(UserError):
            self.vet.with_user(self.erasmus_user).action_close()
        first.sudo().state = 'done'
        self.vet.with_user(self.erasmus_user).action_close()
        self.assertEqual((self.vet.active, self.vet.closed_by_id), (False, self.erasmus_user))
        self.assertEqual(set(self._steps().values()), {'done', 'skip', 'optional'})
        team = self.vet.with_user(self.erasmus_user)
        self.assertFalse(team.can_manage_economy)
        refused = [
            lambda: team.write({'budget': 1}), lambda: team.write({'active': True}), lambda: team.unlink(),
            lambda: team.with_context(ems_reopen=True).write({'closed_date': False}),
            lambda: self._expense(self.vet, 5, user=self.erasmus_user, category='other'), lambda: self._add_document('agreement'),
            lambda: self.env['ems.erasmus.project.income'].with_user(self.erasmus_user).create(
                {'project_id': self.vet.id, 'amount': 5}),
            lambda: self.vet.document_ids[0].with_user(self.erasmus_user).write({'name': 'Other'}),
            lambda: self._undo(expense, self.secretary_user),
            lambda: self._wizard(expense.with_user(self.erasmus_user).action_correct(), self.erasmus_user, reason='x', amount=5),
            lambda: first.with_user(self.erasmus_user).write({'grant_amount': 9}),
            lambda: self._invoice(first, 5),
            lambda: self._expense(self.hed, 5, category='other').write({'project_id': self.vet.id}),
        ]
        for number, refuse in enumerate(refused):
            with self.subTest(number=number), self.assertRaises(UserError):
                refuse()
        self.assertEqual(self.vet.paid_amount, 100)
        team.write({'retention_hold': True, 'retention_note': 'SEPIE sample'})
        self.assertTrue(self.vet.retention_hold, "Keeping its papers for an audit is still possible.")
        self._rates(self.vet, (1, 0, 350))
        self.assertEqual(self.vet.support_generated, 0, "A rate changed later does not change a closed project.")

    def test_a_closed_project_is_reopened_with_a_reason(self):
        self._ready_to_close()
        self.vet.with_user(self.erasmus_user).action_close()
        action = self.vet.with_user(self.erasmus_user).action_open_reopen_wizard()
        with self.assertRaises(UserError):
            self._wizard(action, self.erasmus_user, reason=' ')
        self._wizard(action, self.erasmus_user, reason='SEPIE asks for a correction')
        self.assertEqual((self.vet.active, self.vet.closed_date), (True, False))
        self.assertIn('SEPIE asks for a correction', self.vet.message_ids[0].body)
        self.vet.with_user(self.erasmus_user).budget = 9000

    def test_sensitive_documents_only_leave_in_an_audit_export(self):
        self._add_document('agreement')
        self._add_document(False, name='Inclusion support', confidential=True)
        self._ready_to_close()
        self.vet.with_user(self.erasmus_user).action_close()

        def names(**vals):
            export = self.env['ems.erasmus.export'].with_user(self.erasmus_user).create(
                {'scope': 'project', 'project_id': self.vet.id, **vals})
            export.action_generate()
            with export._ems_zip() as archive:
                return export, " ".join(zipfile.ZipFile(archive).namelist())

        export, files = names()
        self.assertIn('agreement.pdf', files)
        self.assertNotIn('False.pdf', files)
        with self.assertRaises(UserError):
            names(include_confidential=True)
        audit, files = names(include_confidential=True, reason='SEPIE sample')
        self.assertIn('False.pdf', files)
        self.assertEqual(self.vet.export_ids, export | audit, "Both downloads are logged.")
        self.assertEqual(self.vet.export_ids.mapped('state'), ['done', 'done'])


@tagged('post_install', '-at_install')
class TestErasmusProjectPathTour(HttpCase, ErasmusProjectPathCase):
    """Issue #1017 - the Erasmus team goes from the grant to the agreement, reviews an invoice and
    reconciles an expense; the Secretary only reads the path."""

    def test_the_figures_fit_a_phone(self):
        self.browser_size = '375x812'
        self.vet.budget = 234567.89
        self.start_tour(f'/odoo/action-ems.action_erasmus_project/{self.vet.id}', 'ems_erasmus_project_path_phone',
                        login=self.erasmus_user.login)

    def test_team_and_secretary(self):
        self.vet.budget = 0
        expense = self._expense(self.vet, 220, concept='Tour translation')
        self._pay(expense, self.secretary_user)
        self._wizard(expense.with_user(self.erasmus_user).action_correct(), self.erasmus_user, reason='Credit note', amount=180)
        self.env['ems.erasmus.invoice'].create({'name': 'F-TOUR-1017', 'amount': 90, 'project_id': self.vet.id})
        (self.erasmus_user | self.secretary_user).lang = 'en_US'
        url = f'/odoo/action-ems.action_erasmus_project/{self.vet.id}'
        self.start_tour(url, 'ems_erasmus_project_path_team', login=self.erasmus_user.login)
        self.start_tour('/odoo/action-ems.action_erasmus_invoice', 'ems_erasmus_project_path_review',
                        login=self.erasmus_user.login)
        self.start_tour('/odoo/action-ems.action_erasmus_expense', 'ems_erasmus_project_path_reconcile',
                        login=self.erasmus_user.login)
        self.assertEqual((self.vet.budget, expense.to_reconcile_amount), (6000, 0))
        self.assertEqual(self.vet.invoice_ids.state, 'to_pay')
        self._add_document('agreement')
        self.start_tour(url, 'ems_erasmus_project_path_secretary', login=self.secretary_user.login)
        self.start_tour('/odoo/action-ems.action_erasmus_project/new', 'ems_erasmus_project_path_new',
                        login=self.erasmus_user.login)
        self.assertEqual(self.env['ems.erasmus.project'].search([('name', '=', '2019-1-ES01-KA121-VET-TOUR')]).code, '2019-VET')
