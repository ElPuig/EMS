from datetime import date

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged

from .common import create_role_user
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
        waiting = self.env['ems.erasmus.pending'].with_user(technician).with_context(
            lang='en_US').get_pending()['waiting']
        self.assertIn(('ems.erasmus.mobility', mobility.id, 'the Direction'),
                      [(item['res_model'], item['res_id'], item['waiting_for']) for item in waiting])
        mobility.with_user(self.director_user).action_validate_proposal()
        team.invalidate_recordset()
        self.assertEqual(rail_states(team)['destination'], 'past')
