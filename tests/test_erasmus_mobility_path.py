from datetime import date, timedelta

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import create_role_user, read_form
from .test_erasmus_mobility import ErasmusMobilityCase, ErasmusStaffMobilityCase

BLOCKS = ['destination', 'stay', 'record', 'departure', 'followup', 'return']


def rail_states(mobility):
    """{block: 'past' | 'now' | 'next'} of the mobility's rail."""
    tree = etree.fromstring(str(mobility.steps_rail_html))
    return {item.get('data-block'): item.get('data-state') for item in tree}


@tagged('post_install', '-at_install')
class TestErasmusMobilityPath(ErasmusMobilityCase):
    """Issue #1002 - an individual mobility's path: six blocks, the current step and its button."""

    def _preparing(self):
        """Both in preparation with their host entity, dates, project and grant: at the record."""
        first, second = self._accepted()
        host = self.env['res.partner'].create({'name': 'Test Host Entity', 'is_company': True, 'is_erasmus_host': True})
        project = self.env['ems.erasmus.project'].create({'name': 'Test 2095-KA121-VET', 'kind': 'ka121_vet'})
        (first | second)._ems_set_state('preparing', host_partner_id=host.id, date_start=date(2027, 6, 1),
                                        date_end=date(2027, 6, 30), project_id=project.id, grant_amount=1000)
        return first, second

    def _fresh(self, mobility):
        mobility.invalidate_recordset()
        return mobility.with_user(self.erasmus_user).with_context(lang='en_US')

    def test_every_mobility_has_the_same_six_blocks(self):
        first, second = self._accepted()
        for mobility in (first, second):
            self.assertEqual(list(rail_states(self._fresh(mobility))), BLOCKS)
        arch = self.env['ems.erasmus.mobility'].with_user(self.erasmus_user).get_views([(False, 'form')])['views'][
            'form']['arch']
        for css in ('o_ems_path_banner', 'o_ems_path_card', 'o_ems_path_record', 'o_ems_path_summary'):
            self.assertIn(css, arch)

    def test_the_kanban_columns_follow_the_process(self):
        """Issue #1047: from the destination to the closing, and no empty columns."""
        first, second = self._accepted()
        (first | second)._ems_set_state('preparing')
        for phases in (('stay', 'preparing'), ('return', 'preparing'), ('done', 'stay')):
            for mobility, phase in zip((first, second), phases):
                mobility.sudo().phase = phase
            groups = (first | second).with_user(self.erasmus_user).web_read_group(
                [('id', 'in', (first | second).ids)], ['phase'], ['phase'])['groups']
            self.assertEqual([group['phase'] for group in groups], list(phases[::-1]))

    def test_every_reader_opens_the_form(self):
        """The Secretary gets there from a payment or an expense, without the tabs they do not read."""
        first, _second = self._preparing()
        secretary = create_role_user(self, 'secretary', 'test_mobility_path_secretary')
        for user in (self.erasmus_user, self.hos_user, secretary):
            with self.subTest(login=user.login):
                self.env.flush_all()
                self.assertTrue(read_form(self._fresh(first).with_user(user)))

    def test_current_step_per_state(self):
        """From the destination to the stay and the record, each step the team's or somebody else's."""
        first, _second = self._accepted()
        mobility = self._fresh(first)
        self.assertEqual(mobility.step_key, 'turn')
        self.assertEqual(rail_states(mobility)['destination'], 'now')
        first.sudo().write({'state': 'preparing', 'host_partner_id': False})
        mobility = self._fresh(first)
        self.assertEqual((mobility.step_key, mobility.step_action), ('host', 'action_ems_confirm_host'))
        self.assertEqual(rail_states(mobility), dict(zip(BLOCKS, ['past', 'now'] + ['next'] * 4)))
        with self.assertRaises(UserError):
            mobility.action_ems_confirm_host()
        host = self.env['res.partner'].create({'name': 'Test Host Entity', 'is_company': True, 'is_erasmus_host': True})
        project = self.env['ems.erasmus.project'].create({'name': 'Test 2095-KA121-VET', 'kind': 'ka121_vet'})
        first.write({'host_partner_id': host.id, 'date_start': date(2027, 6, 1), 'date_end': date(2027, 6, 30),
                     'project_id': project.id})
        mobility = self._fresh(first)
        mobility.action_ems_confirm_host()
        self.assertEqual(mobility.step_key, 'grant')
        first.grant_amount = 1200
        mobility = self._fresh(first)
        self.assertEqual(mobility.step_key.split('_')[0], 'preparation')
        self.assertEqual(rail_states(mobility)['record'], 'now')
        self.assertTrue(mobility.path_documents_html)

    def test_a_missed_turn_is_recovered_with_a_reason(self):
        first, second = self._accepted()
        self._destinations(1, 1)
        self.call.action_open_destination_choice()
        self.assertTrue(first.turn_deadline)
        first.sudo().write({'turn_deadline': False, 'turn_missed': True})
        self.call._ems_advance_choice()
        self.assertTrue(second.turn_deadline, "The turn passed to the next one.")
        mobility = self._fresh(first)
        self.assertEqual((mobility.step_label, mobility.step_action),
                         ("Recover the turn", 'action_open_recover_turn_wizard'))
        action = mobility.action_open_recover_turn_wizard()
        wizard = self.env[action['res_model']].with_user(self.erasmus_user).with_context(action['context']).create({
            'reason': ' '})
        with self.assertRaises(UserError):
            wizard.action_confirm()
        wizard.reason = 'Ill on the day of their turn'
        wizard.action_confirm()
        self.assertFalse(first.turn_missed)
        self.assertFalse(first.turn_deadline, "Another one holds the turn: they get it after.")
        second.sudo().write({'turn_deadline': False, 'turn_missed': True})
        self.call._ems_advance_choice()
        self.assertTrue(first.turn_deadline, "Back in the queue in their rank order.")
        self.assertIn('Ill on the day of their turn', ''.join(first.message_ids.mapped('body')))
        # Only the team gives a turn back, by the button or by RPC.
        with self.assertRaises(AccessError):
            first.with_user(self.hos_user)._ems_recover_turn('forged')

    def test_documents_reviewed_one_after_the_other(self):
        first, _second = self._preparing()
        lines = first.document_ids.filtered(
            lambda line: line.stage == 'preparation' and line.is_required and line.handled_by == 'participant'
            and not line.call_document_id.signers)[:3]
        self.assertGreaterEqual(len(lines), 2, "The fixture call has documents the participant hands in.")
        first._ems_portal_upload({line.call_document_id.id: [('doc.pdf', b'%PDF-1.4 test')] for line in lines})
        mobility = self._fresh(first)
        self.assertEqual(mobility.step_key, 'preparation_review')
        action = mobility.action_open_review_wizard()
        Wizard = self.env[action['res_model']].with_user(self.erasmus_user)
        wizard = Wizard.with_context(action['context']).create({})
        first_line = wizard.line_id
        action = wizard.action_skip()
        wizard = Wizard.with_context(action['context']).create({})
        self.assertNotEqual(wizard.line_id, first_line)
        with self.assertRaises(UserError):
            wizard.action_correction_next()
        wizard.comment = 'The photo is not readable'
        second_line = wizard.line_id
        action = wizard.action_correction_next()
        self.assertEqual(second_line.review_state, 'needs_change')
        self.assertEqual(second_line.review_comment, 'The photo is not readable')
        while action.get('res_model') == Wizard._name:
            action = Wizard.with_context(action['context']).create({}).action_valid_next()
        self.assertEqual(first_line.file_state, 'to_review', "Skipped, still to review.")
        # A new version of the one sent back puts it to review again.
        first._ems_portal_upload({second_line.call_document_id.id: [('doc2.pdf', b'%PDF-1.4 new')]})
        self.assertEqual(second_line.file_state, 'to_review')
        self.assertEqual(second_line.current_attachment_ids.name, 'doc2.pdf'
                         if second_line.call_document_id.single_file else second_line.current_attachment_ids[-1].name)

    def test_grant_lower_than_the_advance_asks_for_the_refund_before_closing(self):
        first, _second = self._preparing()
        first.write({'grant_amount': 1600, 'prefinancing_percent': 80})
        first.action_request_prefinancing()
        first.payment_ids.sudo().write({'state': 'paid', 'paid_date': date(2027, 5, 1)})
        self.assertEqual(first.payment_ids.amount, 1280)
        first.grant_amount = 1150
        mobility = self._fresh(first)
        self.assertEqual(mobility.refund_pending, 130)
        steps = {step['key']: step for step in mobility._ems_current_steps()[mobility][0]}
        self.assertEqual(steps['refund']['state'], 'todo')
        self.assertEqual(steps['final_payment']['state'], 'done', "Nothing left to transfer.")
        with self.assertRaisesRegex(UserError, 'give back'):
            mobility.action_close()
        action = mobility.action_open_refund_wizard()
        wizard = self.env[action['res_model']].with_user(self.erasmus_user).with_context(action['context']).create({})
        self.assertEqual(wizard.amount, 130)
        wizard.action_confirm()
        self.assertEqual(self._fresh(first).refund_pending, 0)

    def test_partial_refund_keeps_the_balance_until_zero(self):
        """Cancelled after an advance of 1,280 €: 800 € back, 480 € still visible on the path."""
        first, _second = self._preparing()
        first.write({'grant_amount': 1600, 'prefinancing_percent': 80})
        first.action_request_prefinancing()
        first.payment_ids.sudo().write({'state': 'paid', 'paid_date': date(2027, 5, 1)})
        first.write({'cancel_reason': 'Withdrew'})
        first.action_cancel()
        mobility = self._fresh(first)
        self.assertEqual(mobility.refund_pending, 1280)
        self.assertEqual(mobility.step_key, 'refund')
        mobility._ems_record_refund(800)
        mobility = self._fresh(first)
        self.assertEqual(mobility.refund_pending, 480)
        self.assertIn('480', mobility.step_text)
        with self.assertRaises(UserError):
            mobility._ems_record_refund(500)
        mobility._ems_record_refund(480)
        self.assertFalse(self._fresh(first).step_key)

    def test_satisfaction_and_eu_survey_are_two_steps(self):
        first, _second = self._preparing()
        keys = [step['key'] for step in self._fresh(first)._ems_current_steps()[first][0]
                if step['block'] == 'return']
        self.assertIn('eu_survey', keys)
        self.assertIn('satisfaction', keys)

    def test_the_team_gets_a_task_for_its_step_only(self):
        first, _second = self._accepted()
        activity_type = self.env.ref('ems.mail_activity_erasmus_mobility_step')
        first.sudo().write({'state': 'preparing', 'host_partner_id': False})
        self.env['ems.erasmus.mobility']._cron_mobility_path()
        tasks = first.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type)
        self.assertTrue(tasks)
        self.assertIn(self.erasmus_user, tasks.user_id)
        first.sudo().state = 'cancelled'
        self.env['ems.erasmus.mobility']._cron_mobility_path()
        self.assertFalse(first.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type))

    # --- the 2026-12-18 browser test ------------------------------------------------------------

    def _step_tasks(self, mobility):
        mobility.invalidate_recordset(['activity_ids'])
        return mobility.activity_ids.filtered(
            lambda activity: activity.activity_type_id == self.env.ref('ems.mail_activity_erasmus_mobility_step'))

    def _steps(self, mobility):
        mobility = self._fresh(mobility)
        return {step['key']: step for step in mobility._ems_current_steps()[mobility][0]}

    def _cancelled_owing(self):
        """Cancelled after an advance of 1,280 EUR: 800 EUR given back, 480 EUR still owed."""
        first, _second = self._preparing()
        first.write({'grant_amount': 1600, 'prefinancing_percent': 80})
        first.action_request_prefinancing()
        first.payment_ids.sudo().write({'state': 'paid', 'paid_date': date(2027, 5, 1)})
        first.write({'cancel_reason': 'Withdrew'})
        first.action_cancel()
        first._ems_record_refund(800)
        return first

    def _pending_rows(self, record, section='waiting'):
        """The rows of "Pendent" about `record` or its payments, as the team reads them."""
        pending = self.env['ems.erasmus.pending'].with_user(self.erasmus_user).with_context(
            lang='en_US').get_pending()
        rows = pending[section] + ([pending['now']] if section == 'todo' and pending['now'] else [])
        about = {(record._name, record.id)} | {('ems.erasmus.payment', payment.id) for payment in record.sudo().payment_ids}
        return [row for row in rows if about & {(row['res_model'], res_id) for res_id in row.get('res_ids') or [row['res_id']]}]

    def test_a_cancelled_mobility_that_owes_gives_the_team_a_task(self):
        mobility = self._cancelled_owing()
        self.env.cr.flush()
        self.assertIn(self.erasmus_user, self._step_tasks(mobility).user_id)
        self._step_tasks(mobility).unlink()
        self.env['ems.erasmus.mobility']._cron_mobility_path()
        self.assertIn(self.erasmus_user, self._step_tasks(mobility).user_id, "The cron finds it too.")
        mobility._ems_record_refund(480)
        self.env.cr.flush()
        self.assertFalse(self._step_tasks(mobility), "Nothing left to give back.")

    def test_a_cancelled_mobility_does_not_tick_what_did_not_happen(self):
        mobility = self._cancelled_owing()
        states = rail_states(self._fresh(mobility))
        self.assertEqual({block: states[block] for block in ('stay', 'followup', 'return')},
                         {'stay': 'skip', 'followup': 'skip', 'return': 'now'})
        self.assertEqual(states['destination'], 'past')
        mobility._ems_record_refund(480)
        states = rail_states(self._fresh(mobility))
        self.assertEqual((states['stay'], states['followup']), ('skip', 'skip'))
        self.assertEqual(mobility.grant_to_receive, 0, "Nothing is transferred to a cancelled mobility.")

    def test_the_path_dialogs_show_their_participant_and_amount(self):
        mobility = self._cancelled_owing()
        for model, context in (('turn', {}), ('refund', {'default_amount': 480})):
            form = Form(self.env[f'ems.erasmus.mobility.{model}.wizard'].with_user(self.erasmus_user).with_context(
                default_mobility_id=mobility.id, **context), f'ems.view_erasmus_mobility_{model}_wizard_form')
            self.assertEqual(form.partner_id, mobility.partner_id, model)
        self.assertEqual(form.refund_pending, 480)

    def test_the_task_follows_the_step_without_the_cron(self):
        first, _second = self._preparing()
        first.grant_amount = 0
        self.env.cr.flush()
        tasks = self._step_tasks(first)
        self.assertIn(self.erasmus_user, tasks.user_id)
        label = self._steps(first)['grant']['label']
        self.assertEqual(self._fresh(first).step_key, 'grant')
        self.assertTrue(label)
        first.grant_amount = 1000
        self.env.cr.flush()
        self.assertFalse(tasks.exists().filtered('active'), "The step is done: its task too.")
        # A document handed in changes the step from another model.
        line = first.document_ids.filtered(lambda line: line.stage == 'preparation' and line.is_required
                                           and line.handled_by == 'participant' and not line.signers)[:1]
        first._ems_portal_upload({line.call_document_id.id: [('doc.pdf', b'%PDF-1.4 test')]})
        self.env.cr.flush()
        self.assertEqual(self._fresh(first).step_key, 'preparation_review')
        self.assertTrue(self._step_tasks(first))

    def _ready_to_pay(self):
        first, _second = self._preparing()
        self._complete_stage(first, 'preparation')
        return first

    def test_the_secretarys_transfer_is_one_row_waiting(self):
        mobility = self._ready_to_pay()
        self.assertEqual(self._fresh(mobility).step_key, 'prefinancing')
        mobility.action_request_prefinancing()
        self.env.cr.flush()
        self.assertEqual(self._fresh(mobility).step_key, 'transfer')
        # Issue #1056: the call's row stands for it, with its block; neither the step nor the
        # Secretary's task repeats it in the folded lists.
        self.assertFalse(self._pending_rows(mobility, 'todo') + self._pending_rows(mobility))
        pending = self.env['ems.erasmus.pending'].with_user(self.erasmus_user).with_context(lang='en_US').get_pending()
        row = next(row for row in pending['cards'] if row['call_name'] == self.call.name)
        self.assertEqual(row['blocks'][-1]['key'], 'places')

    def test_return_steps_are_not_done_before_leaving(self):
        first, _second = self._preparing()
        steps = self._steps(first)
        for key in ('return_review', 'return_team', 'return_hand_in', 'preparation_review'):
            if key in steps and steps[key]['state'] != 'skip':
                self.assertNotEqual(steps[key]['state'], 'done', key)
        self.assertNotEqual(steps['return_review']['state'], 'skip')
        self._complete_stage(first, 'preparation')
        self.assertEqual(self._steps(first)['preparation_review']['state'], 'done')
        # Everything handed in but one to prepare: the review is not done yet.
        line = first.document_ids.filtered(lambda line: line.stage == 'return' and line.is_required)[:1]
        self.assertTrue(line)
        self.assertNotEqual(self._steps(first)['return_review']['state'], 'done')

    def test_a_document_waiting_for_a_signature_says_so(self):
        first, _second = self._preparing()
        line = first.document_ids.filtered(lambda line: line.stage == 'preparation' and line.is_required
                                           and line.handled_by != 'team' and line.signers)[:1]
        line.sudo().prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'a.pdf', 'raw': b'%PDF-1.4'})
        first._ems_portal_upload({line.call_document_id.id: [('signed.pdf', b'%PDF-1.4 test')]})
        self.assertEqual(line.todo_state, 'to_sign')
        self.assertEqual(line.with_context(lang='en_US')._ems_file_state_label(), 'Pending signature')
        line.sudo().signature_ids.write({'signed': True})
        self.assertEqual(line.todo_state, 'to_review')

    def test_an_own_destination_shows_its_entity_to_confirm(self):
        first, _second = self._accepted()
        first.with_context(lang='en_US')._ems_portal_propose({'proposal_host': 'Test Own Host', 'proposal_contact': 'Ann, ann@example.com',
                                   'proposal_country_id': self.env.ref('base.ee').id},
                                  files=[('commitment.pdf', b'%PDF-1.4 test')])
        self.env.cr.flush()
        rows = self._pending_rows(first, 'todo')
        self.assertEqual(len(rows), 1, f"Validating it is one row: {rows}")
        first.with_user(self.erasmus_user).action_validate_proposal()
        self.assertEqual(self._fresh(first).step_key, 'host')
        tree = etree.fromstring(self.env['ems.erasmus.mobility'].with_user(self.erasmus_user).get_views(
            [(False, 'form')])['views']['form']['arch'])
        for name in ('proposal_host', 'proposal_contact'):
            self.assertTrue(tree.xpath(f"//group[@name='host_proposal']//field[@name='{name}']"), name)

    def test_a_complete_mobility_closes_following_its_path(self):
        """From the advance to the closing, each button where the path says it, as the team."""
        first = self._ready_to_pay()
        mobility = self._fresh(first)
        mobility.action_request_prefinancing()
        first.payment_ids.sudo().write({'state': 'paid', 'paid_date': date(2026, 10, 1)})
        today = self.env['ems.datetime_utils'].get_local_today()
        first.write({'date_start': today - timedelta(days=30), 'date_end': today - timedelta(days=2)})
        lines = first.document_ids.filtered(lambda line: line.stage == 'return' and line.is_required)
        self.assertTrue(lines)
        self.assertEqual(self._fresh(first).step_key.split('_')[0], 'return')
        tasks = first.task_ids.filtered(lambda task: task.stage == 'return')
        self._complete_stage(first, 'return')
        if tasks.filtered('is_required'):
            tasks.write({'done': False})
            self.assertEqual(self._fresh(first).step_key, 'return_checklist')
            tasks.write({'done': True})
        self.assertEqual(self._fresh(first).step_key, 'eu_survey')
        first.with_context(lang='en_US')._ems_portal_eu_survey()
        self.env.cr.flush()
        self.assertEqual(len(self._pending_rows(first, 'todo')), 1, "Validating the EU Survey is one row.")
        self._fresh(first).action_eu_survey_validate()
        self.assertEqual(self._fresh(first).step_key, 'satisfaction')
        self.env['ems.erasmus.satisfaction']._ems_open(first, self.env['ems.erasmus.group.participant'])
        first.sudo().satisfaction_ids._ems_portal_answer(9)
        self.assertEqual(self._fresh(first).step_key, 'final_payment')
        self._fresh(first).action_request_final_payment()
        mobility = self._fresh(first)
        self.assertEqual((mobility.step_key, mobility.step_state), ('final_transfer', 'blocked'))
        first.payment_ids.sudo().write({'state': 'paid', 'paid_date': today})
        mobility = self._fresh(first)
        self.assertEqual((mobility.step_key, mobility.step_action), ('close', 'action_close'))
        mobility.action_close()
        self.env.cr.flush()
        self.assertEqual(first.state, 'done')
        self.assertFalse(self._step_tasks(first))
        self.assertEqual(set(rail_states(self._fresh(first)).values()), {'past'})

    def test_a_mobility_is_found_by_its_participants_name(self):
        first, second = self._accepted()
        found = [record_id for record_id, _name in self.env['ems.erasmus.mobility'].with_user(
            self.erasmus_user).name_search(first.partner_id.name, limit=None)]
        self.assertIn(first.id, found)
        self.assertNotIn(second.id, found)

    def test_path_of_many_mobilities_reads_in_batch(self):
        """No query per row: the steps of two mobilities cost what one does, give or take."""
        first, second = self._accepted()
        Mobility = self.env['ems.erasmus.mobility'].with_user(self.erasmus_user)
        self.env.invalidate_all()
        count = self.cr.sql_log_count
        Mobility.browse(first.id).mapped('step_key')
        one = self.cr.sql_log_count - count
        self.env.invalidate_all()
        count = self.cr.sql_log_count
        Mobility.browse((first | second).ids).mapped('step_key')
        two = self.cr.sql_log_count - count
        self.assertLessEqual(two, one + 5, f"One mobility: {one} queries; two: {two}.")


@tagged('post_install', '-at_install')
class TestErasmusStaffMobilityPath(ErasmusStaffMobilityCase):
    """Issue #1002 - a staff mobility: the Direction validates the activity, waiting for it in
    "Pendent"."""

    def test_the_direction_step_waits_for_the_direction(self):
        mobility = self._accepted_staff()
        technician = create_role_user(self, 'erasmus', 'test_path_technician')
        team = mobility.with_user(technician).with_context(lang='en_US')
        self.assertEqual((team.step_key, team.step_state), ('propose', 'blocked'))
        self._send_proposal(mobility)
        team.invalidate_recordset()
        self.assertEqual((team.step_key, team.step_state), ('direction', 'blocked'))
        self.assertIn('the Direction', team.step_text)
        self.assertEqual([row['waiting_for'] for row in self._rows(mobility, technician, 'waiting')], ['the Direction'])
        mobility.with_user(self.director_user).action_validate_proposal()
        team.invalidate_recordset()
        self.assertEqual(rail_states(team)['destination'], 'past')

    def _rows(self, mobility, user, section):
        pending = self.env['ems.erasmus.pending'].with_user(user).with_context(lang='en_US').get_pending()
        rows = pending[section] + [row for row in [pending['now'] or {}] + pending['cards'] + pending['groups']
                                   if row and (row.get('turn', 'mine') == 'waiting') == (section == 'waiting')]
        return [row for row in rows if (row.get('res_model'), row.get('res_id')) == (mobility._name, mobility.id)]

    def test_the_direction_validation_is_not_the_teams_task(self):
        """One row waiting for the Direction, and none to do for the team."""
        mobility = self._accepted_staff()
        technician = create_role_user(self, 'erasmus', 'test_path_technician_2')
        self._send_proposal(mobility)
        self.env.cr.flush()
        self.env['ems.erasmus.mobility']._cron_mobility_path()
        path_type = self.env.ref('ems.mail_activity_erasmus_mobility_step')
        self.assertFalse(mobility.activity_ids.filtered(lambda task: task.activity_type_id == path_type))
        self.assertFalse(self._rows(mobility, technician, 'todo'))
        self.assertEqual(len(self._rows(mobility, technician, 'waiting')), 1)
        self.assertEqual(len(self._rows(mobility, self.director_user, 'todo')), 1)

    def test_the_direction_sees_what_is_proposed(self):
        """Issue #1065: what, where and when, and what validating it does; only for whoever decides."""
        mobility = self._accepted_staff()
        own = mobility.with_user(self.director_user).with_context(lang='en_US')
        self.assertFalse(own.decision_due, "Nothing sent yet.")
        self._send_proposal(mobility)
        own.invalidate_recordset()
        self.assertTrue(own.decision_due)
        self.assertEqual((own.proposal_where, own.proposal_when.split(', ')[1]), ('Test VET School, Porto (Portugal)', '5 days'))
        self.assertIn('06/14/2027', own.proposal_when)
        self.assertRegex(own.decision_subtitle, r'^Mobility proposal, sent on \d\d/\d\d/\d{4}$')
        self.assertIn('requests their absence', own.decision_text)
        for role in ('erasmus', 'head_of_studies'):
            with self.subTest(role=role):
                self.assertFalse(mobility.with_user(create_role_user(self, role, f'test_decision_{role}')).decision_due)
        own.action_validate_proposal()
        self.assertFalse(own.decision_due)

    def test_the_direction_sees_a_change_of_what_was_validated(self):
        """It stays as it was validated until decided, and the text says so."""
        mobility = self._validated_staff()
        self._send_proposal(mobility, proposal_city='Braga', proposal_date_end='2027-06-14')
        own = mobility.with_user(self.director_user).with_context(lang='en_US')
        self.assertTrue(own.decision_due)
        self.assertIn('Braga', own.proposal_where)
        self.assertTrue(own.proposal_when.endswith(', 1 day'))
        self.assertIn('what was validated stays: Porto', own.decision_text)

    def test_a_students_own_destination_keeps_the_path(self):
        """The Erasmus+ team decides it from the path's card."""
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        mobility.audience = 'student'
        self.assertFalse(mobility.decision_due)

    def test_the_direction_rejects_with_a_reason_and_then_validates(self):
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        own = mobility.with_user(self.director_user)
        with self.assertRaises(UserError):
            own.action_reject_proposal()
        with Form(own) as form:
            form.decision_note = 'The dates clash with the exams'
        own.action_reject_proposal()
        self.assertEqual((mobility.proposal_state, mobility.state), ('rejected', 'choosing'))
        self.assertEqual(mobility.with_context(lang='en_US').step_key, 'propose')
        self.assertFalse(self._rows(mobility, self.director_user, 'todo'), "Decided: nothing left to do.")
        self._send_proposal(mobility)
        own.action_validate_proposal()
        self.assertEqual((mobility.proposal_state, mobility.state), ('validated', 'preparing'))
