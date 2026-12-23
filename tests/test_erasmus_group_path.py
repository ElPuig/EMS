from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, tagged
from odoo.addons.ems.models.erasmus.grant import _secretary_users
from odoo.addons.ems.models.erasmus.group_mobility import STATES

from .common import create_role_user, read_form
from .test_erasmus_group_mobility import ErasmusGroupMobilityCase
from .test_erasmus_pocket_money import IBAN, TEACHER_IBAN, ErasmusPocketMoneyCase

BLOCKS = ['enrolment', 'selection', 'record', 'payment', 'stay', 'return']


class GroupPathMixin:
    """Issue #1002 - the six blocks of a group mobility's path and whose each step is."""

    def _as(self, user, mobility=None):
        mobility = mobility or self.mobility
        self.env.flush_all()
        self.env.invalidate_all()
        return mobility.with_user(user).with_context(lang='en_US')

    def _rail(self, user=None, mobility=None):
        tree = etree.fromstring(str(self._as(user or self.technician_user, mobility).steps_rail_html))
        return {item.get('data-block'): item.get('data-state') for item in tree}

    def _step(self, user, mobility=None):
        mobility = self._as(user, mobility)
        return mobility.step_key, mobility.step_action, mobility.step_state

    def _tasks(self, user=None):
        """The path tasks of the group, synced as at the end of a transaction."""
        self.env.cr.flush()
        tasks = self.env['mail.activity'].search([
            ('res_model', '=', 'ems.erasmus.group.mobility'), ('res_id', '=', self.mobility.id),
            ('activity_type_id', '=', self.env.ref('ems.mail_activity_erasmus_group_step').id)])
        return tasks.filtered(lambda task: task.user_id == user) if user else tasks

    def _renounce(self, registration, reason='The family cannot travel', user=None):
        self.env['ems.erasmus.group.renounce.wizard'].with_user(user or self.technician_user).create({
            'registration_id': registration.id, 'reason': reason}).action_confirm()

    def _complete_documents(self, stage):
        """No document of the stage left: what is tested is the path, not each file."""
        lines = self.mobility._ems_path_lines().filtered(lambda line: line.stage == stage)
        lines.sudo().unlink()

    def _accept_commitments(self):
        participants = self.mobility.participant_ids.sudo()
        for participant in participants.filtered('commitment_pending'):
            participant.action_sign_commitment(True, '10.0.0.1')
        for participant in participants.filtered('commitment_guardian_pending'):
            participant.action_sign_commitment(True, '10.0.0.2', guardian=True)

    def _confirm_destination(self):
        host = self.env['res.partner'].create({'name': 'Test Group Host', 'is_company': True, 'is_erasmus_host': True})
        self.mobility.write({'host_partner_id': host.id})

    def _to_stay(self):
        self._confirm_destination()
        self._complete_documents('preparation')
        self._accept_commitments()


@tagged('post_install', '-at_install')
class TestErasmusGroupPath(GroupPathMixin, ErasmusGroupMobilityCase):
    """The enrolment, the small selection and the record."""

    def test_a_new_group_asks_for_what_is_missing(self):
        draft = self.env['ems.erasmus.group.mobility'].with_user(self.technician_user).create({
            'name': 'Test empty group', 'project_id': self.project.id, 'group_ids': [(6, 0, self.group_a.ids)]})
        self.assertEqual(self._rail(mobility=draft), dict(zip(BLOCKS, ['now'] + ['next'] * 5)))
        self.assertEqual(self._step(self.technician_user, draft), ('setup', 'action_open_enrolment', 'now'))
        self.assertIn('the leader teacher', self._as(self.technician_user, draft).step_text)

    def test_opening_the_enrolment_asks_for_what_the_card_says(self):
        """The action refuses with the same list the path's card shows, the leader teacher included."""
        draft = self.mobility.copy({'name': 'Test no leader', 'leader_id': False, 'companion_ids': False})
        draft.enrolment_close = False
        as_user = self._as(self.technician_user, draft)
        missing = "the leader teacher, the enrolment period"
        self.assertIn(missing, as_user.step_text)
        with self.assertRaisesRegex(UserError, missing):
            as_user.action_open_enrolment()
        draft.write({'leader_id': self.leader.id, 'enrolment_open': fields.Datetime.now(),
                     'enrolment_close': fields.Datetime.now() + timedelta(days=1)})
        self._as(self.technician_user, draft).action_open_enrolment()
        self.assertEqual(draft.state, 'enrolment')

    def test_the_kanban_columns_follow_the_process(self):
        """The columns in the order of the process, whatever the order the groups were created in,
        and no empty ones."""
        order = [state for state, _label in STATES if state != 'cancelled']
        mobilities = self.env['ems.erasmus.group.mobility']
        for state in reversed(order):
            mobility = self.mobility.copy({'name': f'Test {state}'})
            mobility.sudo().state = state
            mobilities |= mobility
        for orderby, expected in ((False, order), ('state desc', order[::-1])):
            groups = mobilities.with_user(self.technician_user).web_read_group(
                [('id', 'in', mobilities.ids)], ['state'], ['state'], orderby=orderby)['groups']
            self.assertEqual([group['state'] for group in groups], expected)

    def test_the_pending_documents_are_the_stages_own(self):
        """Nothing in red before leaving for a document of the way back (the 2026-12-19 browser test),
        in the group nor in a participant's file."""
        self._approved()
        self._complete_documents('preparation')
        lines = self.mobility._ems_path_lines()
        self.assertTrue(lines.filtered(lambda line: line.stage == 'return' and line.file_state == 'missing'))
        self.assertEqual(self._as(self.technician_user).documents_missing, 0)
        self.assertFalse(any(self.mobility.participant_ids.mapped('documents_missing')))
        self.mobility.sudo().state = 'return'
        pending = lines.filtered(lambda line: line.stage == 'return' and line.file_state == 'missing')
        self.assertEqual(self._as(self.technician_user).documents_missing, len(pending))
        self.assertEqual(sum(self.mobility.participant_ids.mapped('documents_missing')),
                         len(pending.filtered('group_participant_id')))

    def test_the_group_and_its_participants_count_the_same_pending_documents(self):
        """Issue #1065: a document handed in and not checked yet was pending for its participant and not for
        the group ("Pending documents: 0" over two "Pending: 1")."""
        self._approved()
        participant = self.mobility.participant_ids.filtered(lambda participant: participant.role == 'student')[:1]
        kept = participant.document_ids.filtered(
            lambda line: line.stage == 'preparation' and line.is_required and line.handled_by == 'participant')[:1]
        (self.mobility._ems_path_lines().filtered(lambda line: line.stage == 'preparation') - kept).sudo().unlink()
        kept.sudo().attachment_ids = [(0, 0, {'name': 'signed.pdf', 'raw': b'%PDF-1.4'})]
        self.assertEqual(kept.file_state, 'to_review')
        self.assertEqual((participant.documents_missing, participant.documents_pending), (0, 1))
        self.assertEqual(self._as(self.technician_user).documents_pending, 1)
        rows = self.mobility._ems_document_rows()
        self.assertEqual([name for name, words, _css in rows if words == "Pending: 1"], [participant.partner_id.name])
        project_form = self.env.ref('ems.view_erasmus_project_form').arch
        self.assertNotIn('documents_missing', project_form, "The project's list says the same count")

    def test_whose_the_next_steps_are(self):
        """Issue #1065: under what comes now, the reader's own next steps and the leader's (for the leader,
        the team's). Only read: who does each step has not changed."""
        def cards(user):
            html = self._as(user).turns_html
            tree = html and etree.fromstring(f'<div>{html}</div>')
            return {} if not html else {card.get('data-card'): [item.get('data-step') for item in card.iter('li')]
                                        for card in tree.iter('section')}
        team = cards(self.technician_user)
        self.assertEqual(set(team), {'mine', 'others'})
        self.assertIn('destination', team['mine'])
        self.assertIn('proposal', team['others'])
        leader = cards(self.leader_user)
        self.assertIn('proposal', leader['mine'])
        self.assertNotIn('proposal', leader['others'])
        self.assertEqual(set(cards(self.companion_user)), {'others'}, "An accompanying teacher has no step of their own.")
        self.assertLessEqual(max(len(steps) for card in (team, leader) for steps in card.values()), 3)

    def test_the_folded_lines_say_what_they_hold(self):
        self.assertEqual(self._as(self.technician_user).participants_summary, "The students, once the selection is approved")
        self._approved()
        mobility = self._as(self.technician_user)
        self.assertEqual(mobility.participants_summary, "8 students and 2 teachers")
        self.assertEqual(mobility.money_summary, "No grants yet")
        self.assertFalse(self._as(self.companion_user).money_summary, "The money is not theirs to read.")

    def test_the_stay_dates_are_the_final_ones_once_set(self):
        """The list and the cards show the banner's dates: planned until the final ones are set."""
        start, end = fields.Date.to_date('2027-03-29'), fields.Date.to_date('2027-04-12')
        draft = self.mobility.copy({'name': 'Test dates', 'date_start': False, 'date_end': False,
                                    'date_start_planned': start, 'date_end_planned': end})
        self.assertEqual((draft.stay_start, draft.stay_end), (start, end))
        start, end = start - timedelta(days=120), end - timedelta(days=120)
        draft.write({'date_start': start, 'date_end': end})
        self.assertEqual((draft.stay_start, draft.stay_end), (start, end))

    def test_the_small_selection_step_by_step(self):
        """Averages missing, the tie by lot, the proposal sent back with its reason, the provisional
        list, a claim and the final list, each one whoever's it is."""
        self.assertEqual(self._step(self.technician_user), ('enrol', False, 'blocked'))
        registrations = self._enrol(self.students)
        averages = {student: 9.0 - index * 0.5 for index, student in enumerate(self.students)}
        averages.update({self.students[8]: averages[self.students[7]], self.students[0]: None})
        self._close(averages)
        self.assertEqual(self._step(self.technician_user), ('grades', 'action_view_registrations', 'now'))
        self.assertEqual(self._rail()['selection'], 'now')
        registrations[0].with_user(self.technician_user).write({
            'grade_manual': True, 'grade_average_manual': 9, 'grade_manual_reason': 'Final records'})
        # The draw is the coordinator's: a mobility technician waits for them.
        self.assertEqual(self._step(self.technician_user), ('draw', False, 'blocked'))
        self.assertIn('coordinator', self._as(self.technician_user).step_text)
        self.assertEqual(self._step(self.coordinator_user)[1], 'action_draw_ties')
        self._as(self.coordinator_user).action_draw_ties()
        self.assertEqual(self._step(self.leader_user), ('proposal', 'action_submit_proposal', 'now'))
        self.assertEqual(self._step(self.coordinator_user), ('proposal', False, 'blocked'))
        self._as(self.leader_user).action_submit_proposal()
        self.assertEqual(self._step(self.coordinator_user), ('provisional', 'action_publish_provisional', 'now'))
        self.assertEqual(self._step(self.leader_user), ('provisional', False, 'blocked'))
        self.mobility.with_user(self.coordinator_user).return_note = 'Check the average of the first one'
        self._as(self.coordinator_user).action_return_proposal()
        self.assertEqual(self._step(self.leader_user)[0], 'proposal')
        self.assertIn('Check the average of the first one', self._as(self.leader_user).step_text)
        self._as(self.leader_user).action_submit_proposal()
        self._publish_provisional()
        self.assertEqual(self._step(self.coordinator_user), ('claims', False, 'blocked'))
        claim = registrations[9].sudo()._ems_portal_claim('A module is missing')
        self.assertEqual(self._step(self.technician_user), ('claims', 'action_view_claims', 'now'))
        claim.with_user(self.technician_user).write({'response': 'It is right', 'outcome': 'dismissed'})
        claim.with_user(self.technician_user).action_resolve()
        self.assertEqual(self._step(self.technician_user)[2], 'blocked', "The others can still claim.")
        self._claims_over()
        self.assertEqual(self._step(self.coordinator_user), ('approve', 'action_approve_selection', 'now'))
        self._as(self.coordinator_user).action_approve_selection()
        self.assertEqual(self._rail(), dict(zip(BLOCKS, ['past', 'past', 'now', 'next', 'next', 'next'])))
        self.assertEqual(self._step(self.technician_user)[0], 'destination')

    def test_each_step_is_a_task_of_whoever_does_it(self):
        self._ranked()
        self.assertEqual(self._tasks().user_id, self.leader_user, "The proposal is the leader's.")
        # The task is written in the centre's language, whatever its reader's.
        centre_lang = self.env.company.ems_lang
        self.assertIn(self._as(self.leader_user).with_context(lang=centre_lang).step_label, self._tasks().summary)
        self._as(self.leader_user).action_submit_proposal()
        self.assertNotIn(self.leader_user, self._tasks().user_id)
        self.assertIn(self.coordinator_user, self._tasks().user_id)
        self.assertNotIn(self.technician_user, self._tasks().user_id)
        self.assertEqual(len(self._tasks(self.coordinator_user)), 1, "One row, never repeated.")

    def test_somebody_elses_step_is_one_row_in_pending(self):
        """The team reads who the group waits for, the students or one of the staff, in its own row:
        the holder's task is not a second one."""
        Pending = self.env['ems.erasmus.pending'].with_user(self.technician_user).with_context(lang='en_US')

        def rows():
            self.env.cr.flush()
            pending = Pending.get_pending()
            self.assertFalse([item for item in pending['todo'] + pending['waiting']
                              if (item['res_model'], item['res_id']) == (self.mobility._name, self.mobility.id)])
            return [child['waiting_for'] for child in pending['groups'] if child['res_id'] == self.mobility.id]

        self.assertEqual(rows(), ['the students'])
        self._ranked()
        self.assertEqual(rows(), ['the leader teacher'])

    def test_a_place_is_only_replaced_through_a_resolution(self):
        """Withdrawal, the leader's proposal and the coordinator's resolution: no list is edited."""
        registrations = self._approved()
        self._confirm_destination()
        first_list = self.mobility.resolution_ids
        self._renounce(registrations[0])
        reserve = registrations[8]
        self.assertEqual(self._step(self.leader_user), ('substitute', 'action_propose_substitution', 'now'))
        self._as(self.leader_user).action_propose_substitution()
        self.assertEqual(self._step(self.coordinator_user),
                         ('substitution', 'action_ems_approve_substitution', 'now'))
        self.assertIn(self.students[8].name, self._as(self.coordinator_user).step_text)
        with self.assertRaises(AccessError):
            self._as(self.leader_user).action_ems_approve_substitution()
        with self.assertRaises(Exception), self.env.cr.savepoint():
            reserve.with_user(self.coordinator_user).write({'result': 'selected'})
        self._as(self.coordinator_user).action_ems_approve_substitution()
        self.assertEqual(reserve.result, 'selected')
        resolution = self.mobility.resolution_ids - first_list
        self.assertEqual(len(resolution), 1, "The corrected list is published.")
        self.assertEqual(resolution.kind, 'rectification')
        self.assertIn(self.students[8], resolution.line_ids.partner_id)
        self.assertNotIn(self.students[0], resolution.line_ids.partner_id)
        self.assertIn(self.students[8], self.mobility.participant_ids.partner_id)
        self.assertNotIn(self._step(self.leader_user)[0], ('substitute', 'substitution'))

    def test_the_path_never_shows_a_block_ticked_early(self):
        """A step somebody can already do from a later block never marks the ones before as done."""
        self._approved()
        self._complete_documents('preparation')
        self.mobility.date_start = fields.Date.today() - timedelta(days=1)
        self.assertEqual(self._step(self.leader_user)[:2], ('leave', 'action_start_stay'))
        self.assertEqual(self._rail(self.leader_user)['record'], 'now')
        self.assertEqual(self._rail(self.leader_user)['stay'], 'next')

    def test_a_list_reads_its_steps_without_a_query_per_row(self):
        def build(number):
            groups = self.env['ems.erasmus.group.mobility'].create([{
                'name': f'Test list {number}-{index}', 'project_id': self.project.id, 'leader_id': self.leader.id,
                'group_ids': [(6, 0, self.group_a.ids)]} for index in range(number)])
            self.env.flush_all()
            self.env.invalidate_all()
            return groups.with_user(self.technician_user)
        few, many = build(2), build(12)
        few.mapped('step_label')
        self.env.invalidate_all()
        start = self.env.cr.sql_log_count
        few.mapped('step_label')
        base = self.env.cr.sql_log_count - start
        self.env.invalidate_all()
        start = self.env.cr.sql_log_count
        many.mapped('step_label')
        self.assertLessEqual(self.env.cr.sql_log_count - start, base + 2)

    def _opens(self, user, record=None):
        self.assertTrue(read_form(self._as(user, record)))

    def test_the_secretary_opens_the_group(self):
        """Their steps are on the same form, without the tabs they cannot read."""
        secretary = create_role_user(self, 'secretary', 'test_group_path_secretary')
        self._approved()
        self._opens(secretary)
        self._opens(secretary, self.mobility.participant_ids[:1])
        self.assertNotIn('registration_ids', self.env['ems.erasmus.group.mobility'].with_user(secretary).get_views(
            [(False, 'form')])['views']['form']['arch'])

    def test_every_reader_opens_the_form(self):
        self._approved()
        for user in (self.technician_user, self.coordinator_user, self.leader_user, self.companion_user,
                     create_role_user(self, 'head_of_studies', 'test_group_path_hos')):
            with self.subTest(login=user.login):
                self._opens(user)

    # --- the new group ------------------------------------------------------------------------

    def _wizard(self, user=None, **values):
        return self.env['ems.erasmus.group.new.wizard'].with_user(user or self.technician_user).create({
            'name': 'Test SMX2 new', 'project_id': self.project.id, 'group_ids': [(6, 0, self.group_a.ids)],
            'leader_id': self.leader.id, 'companion_ids': [(6, 0, self.companion.ids)], 'student_places': 6,
            'travel_paid_by': 'participant', **values})

    def test_the_new_group_wizard(self):
        action = self._wizard(grade_source='manual', grade_source_note='Final records 2094').action_confirm()
        mobility = self.env['ems.erasmus.group.mobility'].browse(action['res_id'])
        self.assertEqual((mobility.state, mobility.travel_paid_by, mobility.student_places, mobility.teacher_places),
                         ('draft', 'participant', 6, 2))
        self.assertEqual((mobility.leader_id, mobility.companion_ids), (self.leader, self.companion))
        now = fields.Datetime.now()
        mobility.write({'enrolment_open': now - timedelta(days=1), 'enrolment_close': now + timedelta(days=1)})
        mobility.with_user(self.technician_user).action_open_enrolment()
        registration = self._enrol(self.students[1:2], mobility)
        self._close({self.students[1]: 8.0}, mobility)
        self.assertTrue(registration.grade_incident, "No grades are read: the average is entered by hand.")
        self.assertEqual(self._step(self.technician_user, mobility)[0], 'grades')

    def test_the_new_group_wizard_asks_for_the_source_and_the_payer(self):
        with self.assertRaises(UserError):
            self._wizard(grade_source='manual').action_confirm()
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self._wizard(travel_paid_by=False).flush_recordset()
        with self.assertRaises(AccessError):
            self._wizard(user=self.leader_user)


@tagged('post_install', '-at_install')
class TestErasmusGroupPathMoney(GroupPathMixin, ErasmusPocketMoneyCase):
    """The payments, the stay and the return."""

    def test_the_centre_pays_from_signature_to_closure(self):
        """12 x 700 + 2 x 950 = 10,300; the train is 4,200, so 6,100 is pocket money."""
        self.afternoon_student.write({'main_group_id': self.group_a.id, 'document_id': '91000098T',
                                      'email': 'group.afternoon@example.com'})
        self.mobility.with_user(self.coordinator_user).student_places = 12
        everybody = self.students | self.minor | self.afternoon_student
        self._enrol(everybody)
        self._close({student: 9.0 - index * 0.3 for index, student in enumerate(everybody)})
        self._as(self.leader_user).action_submit_proposal()
        self._approve()
        participants = self.mobility.participant_ids
        students = participants.filtered(lambda participant: participant.role == 'student')
        teachers = participants - students
        self.assertEqual((len(students), len(teachers)), (12, 2))
        self.assertEqual(self._step(self.technician_user)[:2], ('destination', 'action_ems_confirm_destination'))
        self._confirm_destination()
        self.assertTrue(self._step(self.technician_user)[0].startswith('preparation_'))
        self._complete_documents('preparation')
        self.assertEqual(self._step(self.technician_user), ('commitment', False, 'blocked'))
        self.assertIn('Group Test Minor', self._as(self.technician_user).step_text)
        self._accept_commitments()
        self.assertEqual(self._step(self.technician_user)[:2], ('grants', 'action_view_grants'))
        self.assertEqual(self._rail()['payment'], 'now')
        students.write({'grant_amount': 700})
        teachers.write({'grant_amount': 950})
        self.assertEqual(self._step(self.technician_user)[:2], ('expenses', 'action_add_expense'))
        train = self._collective(4200, name='F-TRAIN')
        mobility = self._as(self.technician_user)
        self.assertEqual((mobility.grant_amount, mobility.expense_amount, mobility.pocket_total), (10300, 4200, 6100))
        self.assertEqual(mobility.step_key, 'accounts')
        self.assertEqual(self._step(self.leader_user)[:2], ('accounts', 'action_my_bank_account'))
        self.env['res.partner.bank'].create([{'partner_id': partner.id, 'acc_number': IBAN}
                                             for partner in students.partner_id])
        teachers.write({'bank_account': TEACHER_IBAN, 'bank_holder': 'Teacher Holder'})
        self.assertEqual(self._step(self.technician_user)[:2], ('pocket_money', 'action_request_pocket_money'))
        payments = self._request()
        self.assertEqual(sum(payments.mapped('amount')), 6100)
        self.assertEqual(self._step(self.technician_user), ('transfer', False, 'blocked'))
        for payment in payments:
            self._pay(payment, self.secretary_user)
        self.assertEqual(self._step(self.technician_user)[0], 'transfer', "The train is still to pay.")
        self._pay(train, self.secretary_user)
        self.assertEqual(self._step(self.technician_user)[0], 'leave')
        self.assertEqual(self._rail(), dict(zip(BLOCKS, ['past'] * 4 + ['now', 'next'])))
        # New dates: the letters are accepted again.
        self.mobility.write({'date_start': fields.Date.today(), 'date_end': fields.Date.today() + timedelta(days=1)})
        self._accept_commitments()
        self.assertEqual(self._step(self.leader_user)[:2], ('leave', 'action_start_stay'))
        self._as(self.leader_user).action_start_stay()
        self.assertEqual(self._step(self.leader_user), ('back', False, 'blocked'))
        self.mobility.date_end = fields.Date.today()
        self._as(self.leader_user).action_end_stay()
        self.assertEqual(self._rail()['return'], 'now')
        self.assertEqual(self._step(self.leader_user)[:2], ('programme', 'action_ems_confirm_programme'))
        with self.assertRaises(UserError):
            self._as(self.leader_user).action_ems_confirm_programme()
        self.mobility.programme_execution = 'as_planned'
        self._complete_documents('return')
        self.assertEqual(self._step(self.leader_user)[:2], ('eu_survey', 'action_eu_survey_done'))
        self._as(self.leader_user).action_eu_survey_done()
        self.assertEqual(self._step(self.technician_user)[:2], ('eu_survey', 'action_eu_survey_validate'))
        self._as(self.technician_user).action_eu_survey_validate()
        # Every member answers the centre's own survey, the accompanying teachers too.
        self.assertEqual(self._step(self.technician_user), ('satisfaction', False, 'blocked'))
        surveys = participants.satisfaction_ids
        self.assertEqual(surveys.mapped('group_participant_id'), participants)
        (surveys - teachers.satisfaction_ids).sudo().write({'state': 'answered'})
        self.assertEqual(self._step(self.technician_user)[0], 'satisfaction', "The teachers have not answered.")
        teachers.satisfaction_ids.sudo().write({'state': 'answered'})
        self.assertEqual(self._step(self.leader_user)[:2], ('closure', 'action_propose_closure'))
        self._as(self.leader_user).action_propose_closure()
        self.assertEqual(self._step(self.technician_user)[:2], ('close', 'action_close'))
        self._as(self.technician_user).action_close()
        self.assertEqual(self._rail(), dict.fromkeys(BLOCKS, 'past'), "At the end all six are done.")
        self.assertFalse(self._tasks())

    def _paid_by_each_one(self):
        """Each participant pays their own journey: 700 each, transferred."""
        self.mobility.with_user(self.coordinator_user).travel_paid_by = 'participant'
        self._ready()
        self.students.write({'grant_amount': 700})
        for payment in self._request():
            self._pay(payment, self.secretary_user)
        return self.students[0]

    def _refund(self, user, amount):
        action = self._as(user).action_open_refund_wizard()
        wizard = self.env[action['res_model']].with_user(user).with_context(action['context']).create({})
        wizard.amount = amount
        wizard.action_confirm()

    def test_a_withdrawal_after_being_paid_is_given_back(self):
        """700 transferred, 50 given back: 650 pending in the path and for the Secretary."""
        leaver = self._paid_by_each_one()
        self._renounce(self.mobility.registration_ids.filtered(
            lambda registration: registration.partner_id == leaver.partner_id))
        self.assertEqual(leaver.state, 'withdrawn')
        self.assertEqual(leaver.refund_pending, 700)
        self.assertEqual(self._step(self.secretary_user)[:2], ('refund', 'action_open_refund_wizard'))
        tasks = self._tasks().filtered(lambda task: task.user_id in _secretary_users(self.env))
        self.assertEqual(len(tasks), len(_secretary_users(self.env)), "One in each Secretary's \"Pending\".")
        with self.assertRaises(UserError):
            self._refund(self.secretary_user, 800)
        self._refund(self.secretary_user, 50)
        self.assertEqual(self._as(self.secretary_user).refund_pending, 650)
        self.assertIn('650', self._as(self.secretary_user).step_text)
        self.assertEqual(self._step(self.secretary_user)[0], 'refund')
        with self.assertRaises(AccessError):
            self._refund(self.leader_user, 10)
        self.assertEqual(self._step(self.technician_user)[0], 'refund', "The team records it too.")
        self._refund(self.technician_user, 650)
        self.assertFalse(self._as(self.secretary_user).refund_pending)
        self.assertFalse(self._tasks() & tasks)

    def test_a_withdrawal_before_being_paid_owes_nothing(self):
        self._ready()
        payments = self._request()
        leaver = self.students[0]
        self._renounce(self.mobility.registration_ids.filtered(
            lambda registration: registration.partner_id == leaver.partner_id))
        self.assertFalse(leaver.refund_pending)
        self.assertFalse((payments.exists()).filtered(lambda payment: payment.group_participant_id == leaver),
                         "Nothing is left for the Secretary to pay to them.")

    def test_a_group_with_money_to_give_back_is_not_closed(self):
        leaver = self._paid_by_each_one()
        leaver.sudo().state = 'withdrawn'
        with self.assertRaisesRegex(UserError, '700'):
            self._as(self.technician_user).action_close()

    def test_each_teacher_hands_in_their_documents_and_account(self):
        self._ready(iban=False)
        self._confirm_destination()
        self._complete_documents('preparation')
        self._accept_commitments()
        self._collective(700)
        self.assertEqual(self._step(self.companion_user), ('accounts', 'action_my_bank_account', 'now'))
        self.teachers.filtered(lambda teacher: teacher.employee_id == self.companion).write({
            'bank_account': TEACHER_IBAN, 'bank_holder': 'Teacher Holder'})
        self.assertEqual(self._step(self.companion_user), ('accounts', False, 'blocked'))
        self.assertEqual(self._step(self.leader_user)[1], 'action_my_bank_account')
        self.assertEqual(self._tasks().user_id, self.leader_user)

    def test_a_cancelled_group_only_asks_for_the_refund(self):
        self._paid_by_each_one()
        self.mobility.sudo().state = 'cancelled'
        self.assertEqual(self._step(self.secretary_user)[0], 'refund')
        self.assertEqual(self._rail()['return'], 'now')


@tagged('post_install', '-at_install')
class TestErasmusGroupPathTour(GroupPathMixin, HttpCase, ErasmusPocketMoneyCase):
    """The teacher who leads the group follows the path from their own menu."""

    def test_leader_teacher_tour(self):
        self._ranked()
        self.leader_user.lang = 'en_US'
        self.start_tour('/odoo/action-ems.action_erasmus_my_group_mobility', 'ems_erasmus_group_path_leader',
                        login=self.leader_user.login)
        self.assertEqual(self.mobility.state, 'validation')

    def test_ranking_list_tour(self):
        """Averages entered by hand: saving each row moves the others, with no reload."""
        self.technician_user.lang = 'en_US'
        self.mobility.with_user(self.coordinator_user).write({
            'student_places': 2, 'grade_source': 'manual', 'grade_source_note': 'Final records'})
        self._enrol(self.students[:3])
        self._close({})
        self.start_tour(f'/odoo/ems.erasmus.group.mobility/{self.mobility.id}', 'ems_erasmus_group_ranking_list',
                        login=self.technician_user.login)
        registrations = self.mobility.registration_ids.sorted('partner_id')
        self.assertEqual({registration.partner_id.name[-2:]: registration.rank for registration in registrations},
                         {'00': 2, '01': 3, '02': 1})

    def test_team_tour(self):
        """The new group's dialog and its path, from the kanban and the list."""
        self.technician_user.lang = 'en_US'
        self.project.name = 'TEST-GROUP-VET'
        self.start_tour('/odoo/action-ems.action_erasmus_group_mobility', 'ems_erasmus_group_path_new',
                        login=self.technician_user.login)
        mobility = self.env['ems.erasmus.group.mobility'].search([('name', '=', 'Test tour group')])
        self.assertEqual((mobility.state, mobility.travel_paid_by, mobility.leader_id),
                         ('draft', 'participant', self.leader))

    def test_secretary_tour(self):
        """The Secretary opens their task's group and records what was given back."""
        self._ready()
        payments = self._request()
        for payment in payments:
            self._pay(payment, self.secretary_user)
        leaver = self.students[0]
        leaver.sudo().state = 'withdrawn'
        owed = leaver.refund_pending
        self.secretary_user.lang = 'en_US'
        self.start_tour(f'/odoo/ems.erasmus.group.mobility/{self.mobility.id}', 'ems_erasmus_group_path_refund',
                        login=self.secretary_user.login)
        self.assertEqual(leaver.refund_pending, owed - 50)
