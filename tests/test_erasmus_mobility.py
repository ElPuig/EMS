import base64
from unittest.mock import patch
from datetime import date, timedelta

from lxml import html

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import Request
from odoo.tests.common import HttpCase, tagged

from .common import create_role_employee, create_role_user
from .test_erasmus import PDF, publish_resolution
from .test_erasmus_resolution import ErasmusResolutionCase
from .test_erasmus_staff import ErasmusStaffCase


def tick_signatures(lines):
    """What the team does on a signed copy before marking it valid (audit D-1)."""
    lines.sudo().signature_ids.write({'signed': True})


class ErasmusMobilityCase(ErasmusResolutionCase):
    """Two places in the modality: both students are selected and accept them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.call.modality_ids.places = 2
        cls.modality = cls.call.modality_ids

    def _accepted(self):
        first, second = self._scored_call()
        self._publish_up_to_definitive()
        (first | second).offer_ids.action_accept()
        return first.mobility_ids, second.mobility_ids

    def _destinations(self, *places):
        return self.env['ems.erasmus.destination'].create([{
            'call_id': self.call.id, 'modality_id': self.modality.id, 'name': f'Test destination {index}',
            'country_id': self.env.ref('base.de').id, 'city': f'City {index}', 'places': count, 'sequence': index,
            'date_start': date(2027, 6, 1), 'date_end': date(2027, 6, 30),
        } for index, count in enumerate(places, 1)])

    def _complete_stage(self, mobility, stage, guardian=True):
        lines = mobility.document_ids.filtered(lambda line: line.stage == stage and line.is_required)
        provided = lines.filtered(lambda line: line.handled_by == 'team')
        provided.prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'policy.pdf', 'raw': PDF})
        mobility._ems_portal_upload({line.call_document_id.id: [('signed.pdf', PDF)] for line in lines - provided})
        # What someone signs is complete once the team checks it, its own documents (sBID) included.
        tick_signatures(lines)
        (lines - provided | provided.filtered('signers')).action_mark_valid()
        mobility.task_ids.filtered(lambda task: task.stage == stage).write({'done': True})
        if stage == 'preparation' and mobility.commitment_pending:
            mobility.action_sign_commitment(True, '127.0.0.1')
        if stage == 'preparation' and guardian and mobility.commitment_guardian_pending:
            mobility.action_sign_commitment(True, '127.0.0.1', guardian=True)

    def _minor_with_family(self):
        """The first student becomes a minor with a family contact."""
        self.student.birth_date = date(self.env['ems.datetime_utils'].get_local_today().year - 16, 1, 1)
        family = self.env['res.partner'].create({
            'name': 'Erasmus Test Family', 'contact_type': 'family', 'email': 'erasmus.family@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': self.student.id})
        return family


@tagged('post_install', '-at_install')
class TestErasmusMobility(ErasmusMobilityCase):

    def test_accepting_a_place_starts_the_mobility_with_its_documents_and_checklist(self):
        first, _second = self._accepted()
        self.assertEqual(first.state, 'choosing')
        self.assertEqual(first.level_id, self.level)
        stages = set(first.document_ids.mapped('stage'))
        self.assertEqual(stages, {'preparation', 'return'})
        self.assertTrue(first.task_ids)
        self.assertNotIn(first.document_ids, first.application_id.document_ids,
                         "The application keeps only the documents it was submitted with.")
        minors_only = first.document_ids.filtered(lambda line: line.call_document_id.requirement == 'minor')
        self.assertFalse(any(minors_only.mapped("is_required")), "The student is an adult.")
        self.assertIn('host entity', first.document_ids.filtered(
            lambda line: line.call_document_id.sign_host)[:1].signers)

    def test_the_director_signs_the_grant_agreement_and_the_coordinator_the_learning_agreement(self):
        documents = self.call.preparation_document_ids
        grant, learning = (documents.filtered(lambda document, name=name: document.name == name)
                           for name in ("Grant agreement", "Learning agreement"))
        self.assertEqual(grant.signers, "participant, legal guardian, director")
        self.assertEqual(learning.signers, "participant, legal guardian, Erasmus coordinator, host entity")

    def test_project_documents_and_steps_only_reach_that_project(self):
        """The test modality is KA121-VET: it gets the Europass mobility document, never the
        recognition of ECTS credits nor the virtual component, which are KA131-HED's."""
        first, _second = self._accepted()
        names = first.document_ids.call_document_id.mapped('name')
        self.assertIn("Europass mobility document", names)
        self.assertNotIn("Recognition of ECTS credits", names)
        self.assertNotIn("Virtual component", names)

    def _line(self, mobility, name):
        return mobility.document_ids.filtered(lambda line: line.name == name)

    def test_sbid_documents_are_required_only_for_a_curricular_work_placement(self):
        first, _second = self._accepted()
        self.assertEqual(first.placement_type, 'curricular', "A student's stay is curricular by default.")
        sbid = self._line(first, "sBID agreement (REF5)") | self._line(first, "sBID activity plan (REF6)")
        self.assertEqual(len(sbid), 2)
        self.assertTrue(all(sbid.mapped('is_required')))
        for placement in ('extracurricular', 'graduate'):
            first.placement_type = placement
            self.assertFalse(any(sbid.mapped('is_required')), placement)
            self.assertTrue(first.document_ids.filtered(lambda line: line in sbid), "They can still be attached.")

    def test_a_vet_stay_gets_the_europass_document_and_no_ects_nor_virtual_component(self):
        first, _second = self._accepted()
        first.write({'date_start': date(2027, 6, 1), 'date_end': date(2027, 6, 14)})
        self.assertTrue(self._line(first, "Europass mobility document").is_required)
        self.assertTrue(self._line(first, "Certificate of stay").is_required, "Students keep the certificate in VET.")
        self.assertFalse(self._line(first, "Recognition of ECTS credits"))
        self.assertFalse(first.is_short_blended, "Only a KA131-HED stay is blended.")
        self.assertFalse(self._line(first, "Virtual component"))

    def test_hed_ects_recognition_only_for_a_curricular_work_placement(self):
        self.modality.project = 'ka131_hed'
        first, _second = self._accepted()
        ects = self._line(first, "Recognition of ECTS credits")
        self.assertTrue(ects.is_required)
        self.assertFalse(self._line(first, "Europass mobility document"), "KA131-HED has no Europass document.")
        first.placement_type = 'graduate'
        self.assertFalse(ects.is_required)
        first.placement_type = 'extracurricular'
        self.assertFalse(ects.is_required)

    def test_the_virtual_component_is_asked_for_only_in_a_short_hed_stay(self):
        self.modality.project = 'ka131_hed'
        first, _second = self._accepted()
        virtual = self._line(first, "Virtual component")
        self.assertEqual(virtual.handled_by, 'participant', "The student uploads their preparation.")
        self.assertFalse(virtual.is_required, "No dates yet: not known to be short.")
        first.write({'date_start': date(2027, 6, 1), 'date_end': date(2027, 6, 30)})
        self.assertTrue(first.is_short_blended, "30 days: short blended.")
        self.assertTrue(virtual.is_required)
        first.date_end = date(2027, 7, 1)
        self.assertFalse(virtual.is_required, "31 days: a long stay, no virtual component.")

    def test_a_short_blended_step_counts_only_in_a_short_hed_stay(self):
        self.modality.project = 'ka131_hed'
        self.env['ems.erasmus.call.task'].create({
            'call_id': self.call.id, 'name': 'Short blended step', 'requirement': 'short_blended'})
        first, _second = self._accepted()
        first.write({'date_start': date(2027, 6, 1), 'date_end': date(2027, 8, 31)})
        self._complete_stage(first, 'preparation')
        step = first.task_ids.filtered(lambda task: task.name == 'Short blended step')
        step.done = False
        self.assertTrue(first.preparation_complete, "A three-month stay: the step does not count.")
        self.assertTrue(self._line(first, "Virtual component"), "The document is there, just not asked for.")
        first.date_end = date(2027, 6, 30)
        self.assertFalse(first.preparation_complete, "A short stay: the step and the virtual component count.")

    def test_the_virtual_component_opens_a_month_before_leaving(self):
        self.modality.project = 'ka131_hed'
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        virtual = self._line(first, "Virtual component")
        self.assertEqual((virtual.open_date, virtual.deadline), (date(2027, 5, 2), date(2027, 5, 31)),
                         "Opens a month before leaving, due the day before.")
        self.assertTrue(virtual.is_required, "The destination's 30 days: short blended.")
        self.assertFalse(virtual._ems_is_open())
        self.assertNotIn(virtual, first._ems_documents_to_correct(), "Not reminded before it opens.")
        first._ems_portal_upload({virtual.call_document_id.id: [('virtual.pdf', PDF)]})
        self.assertFalse(virtual.attachment_ids, "Not uploaded before it opens.")
        today = self.env['ems.datetime_utils'].get_local_today()
        first.write({'date_start': today + timedelta(days=10), 'date_end': today + timedelta(days=20)})
        self.assertTrue(virtual._ems_is_open())
        self.assertIn(virtual, first._ems_documents_to_correct())
        first._ems_portal_upload({virtual.call_document_id.id: [('virtual.pdf', PDF)]})
        self.assertEqual(virtual.attachment_ids.mapped('name'), ['virtual.pdf'])

    def test_weekly_self_assessment_during_the_stay(self):
        questions = self.call.self_assessment_question_ids
        self.assertEqual(questions.mapped('kind'), ['text', 'text', 'rating', 'text'], "A students' call has them.")
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        today = self.env['ems.datetime_utils'].get_local_today()
        first.write({'date_start': today - timedelta(days=10), 'date_end': today + timedelta(days=10)})
        self.assertEqual([week[0] for week in first._ems_self_assessment_weeks()], [1, 2, 3])
        self.assertEqual([week[0] for week in first._ems_self_assessments_open()], [1, 2], "Weeks already begun.")
        self.assertEqual([week[0] for week in first._ems_self_assessments_missing()], [1], "Weeks already over.")
        answers = {question.id: '4' if question.kind == 'rating' else 'Test answer' for question in questions}
        for week, values in ((3, answers), (1, {**answers, questions[0].id: ' '}),
                             (1, {**answers, questions[2].id: '7'})):
            with self.assertRaises(UserError):
                first._ems_portal_self_assessment(week, values)
        sent = len(self._mails(first))
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertEqual(len(self._mails(first)), sent + 1)
        self.assertIn((today - timedelta(days=10)).strftime('%d/%m/%Y'), self._mails(first).sorted('id')[-1].body_html,
                      "Reminded of the week over (the mail is in the student's language).")
        first._ems_portal_self_assessment(1, answers)
        assessment = first.self_assessment_ids
        self.assertEqual((assessment.week, assessment.date_from, assessment.rating), (1, today - timedelta(days=10), 4))
        self.assertEqual(first.self_assessment_progress, '1 / 3')
        self.assertFalse(first._ems_self_assessments_missing())
        with self.assertRaises(UserError):
            first._ems_portal_self_assessment(1, answers)
        questions[0].name = 'Changed question'
        self.assertIn("What did you do this week?", assessment.answers_html, "The question as it was asked.")
        # Under tests Odoo renders reports as HTML, not PDF.
        report, _type = self.env['ir.actions.report']._render_qweb_pdf(
            'ems.action_report_erasmus_self_assessment', first.ids)
        self.assertIn(b'Test answer', report)

    def test_documents_only_for_some_modalities(self):
        gs_only = self.env['ems.erasmus.call.document'].create({
            'call_id': self.call.id, 'stage': 'preparation', 'name': 'GS only',
            'modality_ids': [(0, 0, {'call_id': self.call.id, 'name': 'Other modality'})]})
        first, _second = self._accepted()
        self.assertNotIn(gs_only, first.document_ids.call_document_id)

    def test_a_modality_with_one_destination_assigns_it_directly(self):
        first, second = self._accepted()
        destination = self._destinations(2)
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        self.assertEqual((first.state, second.state), ('preparing', 'preparing'))
        self.assertEqual(first.destination_id, destination)
        self.assertEqual((first.city, first.date_start), ('City 1', date(2027, 6, 1)))
        self.assertEqual(destination.free_places, 0)
        self.assertTrue(self._mails(first))

    def test_assigning_a_destination_with_one_host_entity_sets_it_and_its_tutor(self):
        first, second = self._accepted()
        host = self.env['res.partner'].create({'name': 'Test Host School', 'is_company': True, 'is_erasmus_host': True})
        tutor = self.env['res.partner'].create({'name': 'Test Tutor', 'parent_id': host.id, 'type': 'contact'})
        destination = self._destinations(2)
        destination.host_partner_ids = host
        self.call.action_open_destination_choice()
        self.assertEqual((first.host_partner_id, first.host_contact_id), (host, tutor))

    def test_choice_opens_only_after_the_definitive_resolution_with_destinations(self):
        self._scored_call()
        with self.assertRaises(UserError):
            self.call.action_open_destination_choice()
        self._publish_up_to_definitive()
        with self.assertRaises(UserError):
            self.call.action_open_destination_choice()

    def test_turns_in_rank_order(self):
        first, second = self._accepted()
        cyprus, germany = self._destinations(1, 1)
        self.call.action_open_destination_choice()
        self.assertTrue(first.turn_deadline)
        self.assertFalse(second.turn_deadline, "One turn at a time per modality.")
        self.assertTrue(self._mails(first))
        with self.assertRaises(UserError):
            second.action_choose_destination(germany)
        first.action_choose_destination(cyprus)
        self.assertEqual((first.state, first.destination_id), ('preparing', cyprus))
        self.assertTrue(second.turn_deadline)
        self.assertEqual(second._ems_choices(), germany, "A full destination is not offered.")
        with self.assertRaises(UserError):
            second.action_choose_destination(cyprus)
        second.action_choose_destination(germany)
        self.assertEqual(second.state, 'preparing')

    def test_destinations_suit_the_levels_they_are_for(self):
        first, _second = self._accepted()
        cyprus, germany = self._destinations(1, 1)
        cyprus.level_ids = self.other_level
        self.call.action_open_destination_choice()
        self.assertEqual(first._ems_choices(), germany)
        with self.assertRaises(UserError):
            first.action_choose_destination(cyprus)

    def test_no_answer_in_the_turn_passes_it_and_keeps_the_place(self):
        """Art. 15: who does not answer in their turn chooses among what is left at the end."""
        first, second = self._accepted()
        _cyprus, germany = self._destinations(1, 1)
        self.call.action_open_destination_choice()
        first.with_context(ems_erasmus_state=True).sudo().turn_deadline = fields.Datetime.now() - timedelta(minutes=1)
        self.env['ems.erasmus.mobility']._cron_expire_turns()
        self.assertEqual((first.state, first.turn_missed, first.turn_deadline), ('choosing', True, False))
        self.assertEqual(first.application_id.state, 'accepted')
        self.assertTrue(second.turn_deadline)
        with self.assertRaises(UserError):
            first.action_choose_destination(germany)
        second.action_choose_destination(_cyprus)
        self.assertTrue(first.free_choice)
        self.assertEqual(first._ems_choices(), germany)
        first.action_choose_destination(germany)
        self.assertEqual((first.state, first.destination_id), ('preparing', germany))

    def test_team_sets_the_destination_agreed_with_the_student(self):
        """None of the centre's destinations suits: the team agrees another one (e.g. through an
        intermediary organisation) and sets it on the mobility."""
        first, second = self._accepted()
        self._destinations(1, 1)
        self.call.action_open_destination_choice()
        with self.assertRaises(UserError):
            first.with_user(self.erasmus_user).action_agree_destination()
        first.with_user(self.erasmus_user).write({'country_id': self.env.ref('base.ie').id, 'city': 'Cork'})
        first.with_user(self.erasmus_user).action_agree_destination()
        self.assertEqual((first.state, first.destination_id, first.application_id.state), ('preparing', self.env['ems.erasmus.destination'], 'accepted'))
        self.assertTrue(second.turn_deadline, "The turn passes to the next one.")

    def test_own_destination_validated_by_the_erasmus_team(self):
        first, second = self._accepted()
        self._destinations(1, 1)
        self.call.action_open_destination_choice()
        proposal = {'proposal_host': 'Test Host GmbH', 'proposal_country_id': self.env.ref('base.at').id,
                    'proposal_city': 'Vienna'}
        with self.assertRaises(UserError):
            first._ems_portal_propose(proposal)
        first._ems_portal_propose(proposal, [('commitment.pdf', PDF)])
        self.assertEqual(first.proposal_state, 'pending')
        self.assertFalse(first.turn_deadline)
        self.assertTrue(second.turn_deadline, "The turn passes to the next one.")
        self.assertIn(self.erasmus_user, first.activity_ids.user_id)
        with self.assertRaises(AccessError):
            first.with_user(self.hos_user).action_validate_proposal()
        with self.assertRaises(UserError):
            first.with_user(self.erasmus_user).action_reject_proposal()
        first.with_user(self.erasmus_user).action_validate_proposal()
        self.assertEqual((first.state, first.country_id.code, first.city), ('preparing', 'AT', 'Vienna'))
        self.assertFalse(first.activity_ids)

    def test_rejected_own_destination_goes_back_to_choosing(self):
        first, _second = self._accepted()
        self._destinations(1, 1)
        first._ems_portal_propose({'proposal_host': 'Test Host', 'proposal_country_id': self.env.ref('base.at').id},
                                  [('commitment.pdf', PDF)])
        first.with_user(self.erasmus_user).decision_note = 'The traineeship plan does not fit the cycle.'
        first.with_user(self.erasmus_user).action_reject_proposal()
        self.assertEqual((first.state, first.proposal_state), ('choosing', 'rejected'))
        self.assertIn(first, first._ems_choosing())

    def test_close_needs_every_return_document_and_step(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self._complete_stage(first, 'preparation')
        self.assertTrue(first.preparation_complete)
        self.assertFalse(first.return_complete)
        with self.assertRaises(UserError):
            first.with_user(self.erasmus_user).action_close()
        self._complete_stage(first, 'return')
        # Audit D-5 and D-8 (test_erasmus_decisions.py): on a project, the EU Survey validated.
        today = self.env['ems.datetime_utils'].get_local_today()
        first.sudo().write({'date_start': today - timedelta(days=30), 'date_end': today - timedelta(days=1),
                            'project_id': self.env['ems.erasmus.project'].create(
                                {'name': 'TEST-CLOSE', 'kind': 'ka121_vet'}).id})
        first._ems_portal_eu_survey()
        first.with_user(self.erasmus_user).action_eu_survey_validate()
        with self.assertRaisesRegex(UserError, 'satisfaction'):
            first.with_user(self.erasmus_user).action_close()
        first.sudo().satisfaction_ids._ems_portal_answer(9)
        first.with_user(self.erasmus_user).action_close()
        self.assertEqual(first.state, 'done')

    def test_a_new_upload_goes_back_to_review(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self._complete_stage(first, 'preparation')
        line = first.document_ids.filtered(lambda line: line.stage == 'preparation')[:1]
        first._ems_portal_upload({line.call_document_id.id: [('new.pdf', PDF)]})
        self.assertEqual(line.review_state, 'pending')
        self.assertEqual(len(line.attachment_ids), 2, "Every version is kept.")

    def test_documents_due_a_month_after_the_destination_and_reminded_weekly(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        today = self.env['ems.datetime_utils'].get_local_today()
        self.assertEqual(first.destination_date, today)
        lines = {line.name: line for line in first.document_ids}
        self.assertNotIn('Identity document', lines, "EMS already holds it.")
        self.assertEqual(lines['European Health Insurance Card'].deadline, today + timedelta(days=30))
        self.assertNotIn('Commitment letter', lines, "Signed in EMS, not uploaded.")
        self.assertEqual(lines['OLS certificate'].deadline, today + timedelta(days=30))
        self.assertEqual(lines['Insurance policy'].deadline, date(2027, 5, 2), "A month before leaving.")
        self.assertTrue(lines['Inclusion documentation'].confidential)
        self.assertEqual(lines['Grant agreement'].deadline, date(2027, 5, 2), "A month before leaving.")
        self.assertEqual(lines['Certificate of stay'].deadline, date(2027, 7, 30), "A month after returning.")
        self.assertEqual(lines['Certificate of stay'].handled_by, 'team_to_sign', "The host tutor signs the team's.")
        due = first._ems_documents_to_correct()
        self.assertNotIn(lines['Certificate of stay'], due, "Return documents are not asked for before the end.")
        self.assertNotIn(lines['Grant agreement'], due, "Not asked for before the team uploads it filled in.")
        lines['Grant agreement'].prepared_attachment_ids = self.env['ir.attachment'].create(
            {'name': 'grant_filled.pdf', 'raw': PDF})
        self.assertIn(lines['Grant agreement'], first._ems_documents_to_correct())
        sent = len(self._mails(first))
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertEqual(len(self._mails(first)), sent + 1)
        self._complete_stage(first, 'preparation')
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertEqual(len(self._mails(first)), sent + 1, "Nothing missing: no reminder.")

    def test_commitment_letter_signed_in_ems(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.assertTrue(first.commitment_pending)
        with self.assertRaises(UserError):
            first.action_sign_commitment(False)
        first.action_sign_commitment(True, '10.0.0.7')
        self.assertFalse(first.commitment_pending)
        self.assertEqual(first.commitment_signed_ip, '10.0.0.7')
        self.assertIn('OLS', first.commitment_signed_text, "The text accepted is kept.")
        self.call.commitment_text = '<p>Changed later</p>'
        self.assertIn('OLS', first.commitment_signed_text, "A later change does not alter what was signed.")
        with self.assertRaises(UserError):
            first.action_sign_commitment(True)

    def test_the_family_of_a_minor_signs_the_commitment_letter_too(self):
        first, _second = self._accepted()
        family = self._minor_with_family()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.assertEqual(first.state, 'preparing')
        self.assertTrue(first.commitment_guardian_pending)
        to_family = self._mails(first).filtered(lambda mail: mail.email_to == family.email)
        self.assertEqual(len(to_family), 1, "The family is told when the destination is set.")
        self.assertEqual(family._ems_erasmus_guardian_mobilities(), first)
        self.assertTrue(family._ems_erasmus_portal_visible())
        self._complete_stage(first, 'preparation', guardian=False)
        self.assertFalse(first.preparation_complete, "Not ready to leave without the family's signature.")
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertEqual(len(self._mails(first).filtered(lambda mail: mail.email_to == family.email)), 2)
        first.action_sign_commitment(True, '10.0.0.8', guardian=True)
        self.assertTrue(first.preparation_complete)
        self.assertEqual(first.commitment_guardian_signed_ip, '10.0.0.8')
        with self.assertRaises(UserError):
            first.action_sign_commitment(True, guardian=True)

    def test_an_adult_signs_alone(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.assertFalse(first.commitment_guardian_pending)
        with self.assertRaises(UserError):
            first.action_sign_commitment(True, guardian=True)

    def test_the_insurance_policy_is_provided_by_the_team(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        policy = first.document_ids.filtered(lambda line: line.name == 'Insurance policy')
        self.assertEqual(policy.handled_by, 'team')
        self.assertNotIn(policy, first._ems_documents_to_correct(), "The participant is never asked for it.")
        first._ems_portal_upload({policy.call_document_id.id: [('mine.pdf', PDF)]})
        self.assertFalse(policy.attachment_ids, "The participant cannot upload it.")
        self._complete_stage(first, 'preparation')
        self.assertTrue(first.preparation_complete)
        policy.prepared_attachment_ids = False
        self.assertFalse(first.preparation_complete, "Not ready to leave without the policy.")

    def test_only_what_the_participant_has_to_do_now_is_missing(self):
        """The issue-#682 review: before the destination nothing is due; then a document the team
        uploads waits for the team, and a return document waits for the end of the stay."""
        first, _second = self._accepted()
        self.assertEqual(set(first.document_ids.filtered('is_required').mapped('todo_state')) - {'waiting_team'},
                         {'not_yet'}, "Choosing the destination: nothing is due yet.")
        self._destinations(2)
        self.call.action_open_destination_choice()
        states = {line.name: line.todo_state for line in first.document_ids}
        self.assertEqual(states['Insurance policy'], 'waiting_team')
        self.assertEqual(states['Grant agreement'], 'waiting_team', "Filled in by the team before it is signed.")
        self.assertEqual(states['European Health Insurance Card'], 'missing')
        self.assertEqual(states['Certificate of stay'], 'waiting_team')

    def test_project_of_the_modality_kind(self):
        first, _second = self._accepted()
        vet, hed = self.env['ems.erasmus.project'].create([
            {'name': 'TEST-KA121-VET-1', 'kind': 'ka121_vet'}, {'name': 'TEST-KA131-HED-1', 'kind': 'ka131_hed'}])
        with self.assertRaises(ValidationError):
            first.with_user(self.erasmus_user).project_id = hed
        first.with_user(self.erasmus_user).project_id = vet
        self.assertEqual(vet.mobility_ids, first)

    def test_notify_pending_documents(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        sent = len(self._mails(first))
        first.with_user(self.erasmus_user).action_notify_documents()
        self.assertEqual(len(self._mails(first)), sent + 1)

    def test_cancel_needs_a_reason_and_frees_the_place(self):
        first, _second = self._accepted()
        with self.assertRaises(UserError):
            first.with_user(self.erasmus_user).action_cancel()
        first.with_user(self.erasmus_user).cancel_reason = 'Travel documents not handed in on time.'
        first.with_user(self.erasmus_user).action_cancel()
        self.assertEqual((first.state, first.application_id.state), ('cancelled', 'renounced'))
        self.assertEqual(self.modality.free_places, 1)

    def test_participant_renounces(self):
        first, _second = self._accepted()
        first.action_renounce('Personal reasons')
        self.assertEqual((first.state, first.cancel_reason), ('cancelled', 'Personal reasons'))
        with self.assertRaises(UserError):
            first.action_renounce()

    def test_only_the_erasmus_team_changes_a_mobility(self):
        first, _second = self._accepted()
        with self.assertRaises(AccessError):
            first.with_user(self.hos_user).city = 'Berlin'
        first.with_user(self.erasmus_user).city = 'Berlin'

    def test_graduate_keeps_the_portal_until_the_mobility_is_closed(self):
        first, _second = self._accepted()
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': self.student.name, 'login': 'test_erasmus_graduate', 'partner_id': self.student.id,
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self.student.has_graduated = True
        wizard = self.env['ems.course_transition_wizard'].create({
            'target_course_id': self.env['ems.course'].search([], limit=1).id})
        run = self.env['ems.course_transition'].create({
            'source_course_id': wizard.source_course_id.id, 'target_course_id': wizard.target_course_id.id, 'state': 'applying'})
        issues = wizard._apply_graduates(run, self.student)
        self.assertFalse(run.graduates_to_retire, "Nothing left to close for them once the course starts")
        self.assertTrue(self.student.active)
        self.assertTrue(self.student._has_active_portal_user())
        self.assertTrue(any(self.student.display_name in issue for issue in issues))
        first.action_renounce()
        self.assertFalse(self.student.active)
        self.assertFalse(self.student._has_active_portal_user())

    def test_a_document_offers_needs_changes_or_reopen(self):
        """What the team's buttons offer on a document (every list and form reads these two): a
        complete one says Reopen, one to review says Needs changes, and a document already sent
        back, or one the team provides that nobody signs (nothing to check), offers neither."""
        first, _second = self._accepted()
        line = first.document_ids.filtered(lambda document: document.handled_by == 'participant')[:1]
        line.sudo().attachment_ids = self.env['ir.attachment'].create({'name': 'doc.pdf', 'raw': PDF})
        self.assertEqual((line.file_state, line.can_mark_needs_change, line.can_reopen), ('to_review', True, False))
        line.sudo().review_state = 'valid'
        self.assertEqual((line.file_state, line.can_mark_needs_change, line.can_reopen), ('complete', False, True))
        line.sudo().review_state = 'needs_change'
        self.assertEqual((line.file_state, line.can_mark_needs_change, line.can_reopen), ('needs_change', False, False))
        unsigned = first.document_ids.filtered(lambda document: document.handled_by == 'team' and not document.signers)[:1]
        unsigned.sudo().prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'policy.pdf', 'raw': PDF})
        self.assertEqual((unsigned.file_state, unsigned.can_mark_needs_change, unsigned.can_reopen),
                         ('complete', False, False))


class ErasmusStaffMobilityCase(ErasmusStaffCase):
    """Two staff selected after the definitive resolution; the first one, who proposed a job
    shadowing, accepts the place. A Director validates the activities."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.director_user = create_role_user(cls, 'director', 'test_erasmus_director')
        # The call's Direction validates: the Director and the Head of Studies of FP. Another Head
        # of Studies (ESO) does not, even for an applicant who hangs below them in the chart.
        cls.staff_call.validator_ids = cls.director_user | cls.hos_user
        cls.other_hos_user = create_role_user(cls, 'head_of_studies', 'test_erasmus_other_hos',
                                              name='Test ESO Head Of Studies')
        cls.staff_employees[0].parent_id = create_role_employee(cls, cls.other_hos_user)

    def _accepted_staff(self):
        applications = self._admitted(0), self._admitted(1)
        applications[0].write({'proposal_a': 'Job shadowing at the Test VET School, Porto (Portugal), June 2027',
                               'proposal_b': 'An English course in Malta, July 2027'})
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        for application, seniority in zip(applications, ('y5', 'y2')):
            self._rate(application, '1', '1')
            self._complete(application, seniority=seniority)
        for kind in ('admission', 'provisional', 'definitive'):
            publish_resolution(self.env['ems.erasmus.resolution'].with_user(self.erasmus_user).create({
                'call_id': self.staff_call.id, 'kind': kind}))
        applications[0].offer_ids.action_accept()
        return applications[0].mobility_ids

    def _send_proposal(self, mobility, declaration=True, **values):
        mobility._ems_portal_propose({'proposal_activity': mobility.proposal_activity or 'job_shadowing',
                                      'proposal_host': mobility.proposal_host or 'Test VET School',
                                      'proposal_city': mobility.proposal_city or 'Porto',
                                      'proposal_country_id': self.env.ref('base.pt').id,
                                      'proposal_date_start': '2027-06-14', 'proposal_date_end': '2027-06-18', **values},
                                     declaration=declaration)

    def _validated_staff(self):
        """The first one's activity validated by the Director, on the VET project."""
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        mobility.with_user(self.director_user).action_validate_proposal()
        mobility.project_id = self.staff_vet_project
        return mobility


@tagged('post_install', '-at_install')
class TestErasmusStaffMobility(ErasmusStaffMobilityCase):

    def test_staff_get_a_to_do_instead_of_the_weekly_email(self):
        """adriamt, 2026-11-03: staff get one to-do of their own with what is missing, refreshed every
        week and gone once nothing is; no weekly email (students keep it: they only have the portal)."""
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        mobility.with_user(self.director_user).action_validate_proposal()
        self.assertEqual(mobility.state, 'preparing')
        user = mobility.application_id.employee_id.user_id
        activity_type = self.env.ref('ems.mail_activity_erasmus_documents')

        def tasks():
            return self.env['mail.activity'].search([('activity_type_id', '=', activity_type.id),
                                                     ('res_model', '=', mobility._name), ('res_id', '=', mobility.id)])

        def mails():
            return self.env['mail.mail'].search([('model', '=', mobility._name), ('res_id', '=', mobility.id),
                                                 ('subject', 'ilike', 'document')])
        before = mails()
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        task = tasks()
        self.assertEqual((len(task), task.user_id), (1, user))
        missing = mobility._ems_documents_to_correct()
        self.assertTrue(missing)
        self.assertIn(missing[0].name, task.note)
        self.assertEqual(mails(), before, "No weekly email for staff.")
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertEqual(tasks(), task, "The same to-do, refreshed.")
        mobility._ems_portal_upload({line.call_document_id.id: [('doc.pdf', PDF)] for line in missing})
        if mobility.commitment_pending:
            mobility.action_sign_commitment(True, '127.0.0.1')
        self.env['ems.erasmus.mobility']._cron_remind_documents()
        self.assertFalse(tasks(), "Nothing left: the to-do goes away.")

    def test_validating_never_adds_a_confidential_document_twice(self):
        """The Direction doesn't see the health card (confidential): validating the proposal from
        its own request (an empty cache) used to add it again."""
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        documents = mobility.document_ids
        self.assertIn(True, documents.mapped('confidential'))
        self.env.invalidate_all()
        mobility.with_user(self.director_user).action_validate_proposal()
        self.assertEqual(mobility.document_ids, documents)

    def test_staff_complete_their_proposal_with_the_dates_for_the_direction(self):
        mobility = self._accepted_staff()
        self.assertEqual((mobility.state, mobility.proposal_state), ('choosing', False))
        # The 2026-11-03 review: the application's two proposals, in the teacher's words, in the notes,
        # and the country named in A; the exact entity and dates are written now.
        self.assertIn('Test VET School', mobility.proposal_notes)
        self.assertIn('English course in Malta', mobility.proposal_notes)
        self.assertEqual(mobility.proposal_country_id, self.env.ref('base.pt'))
        self.assertFalse(mobility.activity_ids, "Nothing to validate until the proposal is sent.")
        with self.assertRaises(UserError):
            self._send_proposal(mobility, proposal_date_start=False)
        with self.assertRaises(UserError):
            self._send_proposal(mobility, proposal_date_end='2027-06-01')
        self._send_proposal(mobility)
        self.assertEqual(mobility.proposal_state, 'pending')
        self.assertEqual(mobility.activity_ids.user_id, self.director_user | self.hos_user,
                         "Only the call's Direction: not their Head of Studies in the chart, not the administrator.")
        for user in (self.erasmus_user, self.other_hos_user):
            with self.assertRaises(AccessError):
                mobility.with_user(user).action_validate_proposal()
        with self.assertRaises(AccessError):
            mobility.with_user(self.director_user).city = 'Lisbon'
        mobility.with_user(self.hos_user).action_validate_proposal()
        self.assertEqual((mobility.state, mobility.decided_by_id, mobility.date_start, mobility.date_end),
                         ('preparing', self.hos_user, date(2027, 6, 14), date(2027, 6, 18)))
        self.assertTrue(self.env['mail.mail'].search([
            ('subject', 'like', 'your activity has been validated'), ('email_to', '=', mobility.partner_id.email)]))

    def test_direction_rejects_with_a_reason_and_the_teacher_proposes_again(self):
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        with self.assertRaises(UserError):
            self._send_proposal(mobility)
        mobility.with_user(self.director_user).decision_note = 'The dates leave the second-year groups uncovered.'
        mobility.with_user(self.director_user).action_reject_proposal()
        self.assertEqual(mobility.proposal_state, 'rejected')
        self._send_proposal(mobility, proposal_activity='course', proposal_host='Test Course Provider',
                            proposal_date_start='2027-07-05', proposal_date_end='2027-07-09')
        self.assertEqual((mobility.proposal_state, mobility.proposal_activity), ('pending', 'course'))
        self.assertFalse(mobility.decision_note)
        mobility.with_user(self.director_user).action_validate_proposal()
        self.assertEqual((mobility.state, mobility.date_start), ('preparing', date(2027, 7, 5)))

    def test_a_validated_activity_changes_only_when_the_direction_validates_it_again(self):
        mobility = self._accepted_staff()
        self._send_proposal(mobility)
        mobility.with_user(self.director_user).decision_note = 'Fine, cover the second-year groups.'
        mobility.with_user(self.director_user).action_validate_proposal()
        destination_date = mobility.destination_date
        self.assertEqual(mobility.leave_id.request_date_from, date(2027, 6, 14))
        # The course is not offered in June: another one in July.
        self._send_proposal(mobility, proposal_host='Test July Course', proposal_date_start='2027-07-05',
                            proposal_date_end='2027-07-09')
        self.assertEqual((mobility.state, mobility.proposal_state, mobility.date_start), ('preparing', 'pending',
                                                                                          date(2027, 6, 14)),
                         "It stays as validated until the Direction decides.")
        self.assertEqual(mobility.activity_ids.user_id, self.director_user | self.hos_user)
        mobility.with_user(self.hos_user).decision_note = 'The July dates are not possible.'
        mobility.with_user(self.hos_user).action_reject_proposal()
        self.assertEqual((mobility.state, mobility.proposal_state, mobility.date_start),
                         ('preparing', 'rejected', date(2027, 6, 14)))
        self._send_proposal(mobility, proposal_host='Test July Course', proposal_date_start='2027-07-12',
                            proposal_date_end='2027-07-16')
        mobility.with_user(self.hos_user).action_validate_proposal()
        self.assertEqual((mobility.state, mobility.proposal_state, mobility.date_start, mobility.destination_date),
                         ('preparing', 'validated', date(2027, 7, 12), destination_date))
        self.assertEqual(mobility.leave_id.request_date_from, date(2027, 7, 12), "The absence follows.")
        # The Erasmus team can also change it and ask the Direction again; never once it has started.
        mobility.with_user(self.erasmus_user).proposal_date_end = date(2027, 7, 17)
        mobility.with_user(self.erasmus_user).action_request_revalidation()
        self.assertEqual(mobility.proposal_state, 'pending')
        with self.assertRaises(UserError):
            mobility.with_user(self.erasmus_user).action_request_revalidation()

    def test_the_training_absence_is_requested_when_the_direction_validates(self):
        mobility = self._accepted_staff()
        with self.assertRaises(UserError):
            self._send_proposal(mobility, declaration=False)
        self._send_proposal(mobility)
        self.assertTrue(mobility.leave_declaration)
        self.assertFalse(mobility.leave_id, "Not before the Direction validates the dates.")
        mobility.with_user(self.director_user).action_validate_proposal()
        leave = mobility.leave_id
        self.assertEqual(leave.holiday_status_id, self.env.ref('ems.leave_type_training'))
        self.assertEqual(leave.employee_id, mobility.application_id.employee_id)
        self.assertEqual((leave.request_date_from, leave.request_date_to), (date(2027, 6, 14), date(2027, 6, 18)))
        self.assertIn(leave.state, ('confirm', 'validate1'), "Approved as any other absence.")
        mobility.with_user(self.erasmus_user).date_end = date(2027, 6, 19)
        self.assertEqual(leave.request_date_to, date(2027, 6, 19), "A request not decided yet follows the dates.")
        self.assertEqual(mobility.leave_id, leave, "Only one request.")
        mobility.with_user(self.erasmus_user).cancel_reason = 'Cannot go'
        mobility.with_user(self.erasmus_user).action_cancel()
        self.assertFalse(leave.exists(), "A request not decided yet is withdrawn with the mobility.")

    def test_the_proposal_takes_the_country_written_in_the_application(self):
        application = self._admitted(0)
        application.proposal_a = 'A course in Porto, Portugal'
        mobility = self.env['ems.erasmus.mobility']._ems_create_for(application)
        self.assertEqual(mobility.proposal_country_id, self.env.ref('base.pt'))
        self.assertFalse(self.env['ems.erasmus.mobility']._ems_country_in('Somewhere nice'))

    def test_the_direction_reads_no_score_until_the_panel_has_rated(self):
        application = self._admitted(0)
        self.staff_call.action_close()
        self.staff_call.action_send_to_panel()
        self.assertTrue(application.with_user(self.hos_user).scores_hidden)
        self.assertFalse(application.with_user(self.erasmus_user).scores_hidden)
        self._rate(application, '1', '1')
        self.assertFalse(application.with_user(self.hos_user).scores_hidden)

    def test_the_project_assigned_later_brings_its_documents(self):
        """Issue #772: a staff member's documents of a kind of project arrive with the project."""
        hed_only = self.env['ems.erasmus.call.document'].create({
            'call_id': self.staff_call.id, 'stage': 'preparation', 'name': 'HED only document', 'project': 'ka131_hed'})
        mobility = self._accepted_staff()
        self.assertNotIn(hed_only, mobility.document_ids.call_document_id)
        mobility.project_id = self.staff_hed_project
        self.assertIn(hed_only, mobility.document_ids.call_document_id)

    def test_staff_documents_follow_the_project(self):
        """KA121-VET: learning agreement, Europass document, the certificate only if needed.
        KA131-HED: mobility agreement and the certificate, no Europass document."""
        mobility = self._accepted_staff()
        mobility.project_id = self.staff_vet_project
        names = {line.name: line.is_required for line in mobility.document_ids}
        self.assertTrue(names["Learning agreement"])
        self.assertTrue(names["Europass mobility document"])
        self.assertFalse(names["Certificate of stay or attendance"], "Optional: the Europass document certifies it.")
        self.assertNotIn("Mobility agreement", names)
        mobility.document_ids.unlink()  # sync only adds lines: start again as if HED from the start
        mobility.project_id = self.staff_hed_project
        names = {line.name: line.is_required for line in mobility.document_ids}
        self.assertTrue(names["Mobility agreement"])
        self.assertTrue(names["Certificate of stay or attendance"])
        self.assertNotIn("Europass mobility document", names)
        self.assertNotIn("Learning agreement", names)
        self.assertFalse(mobility.placement_type, "Staff have no placement type.")

    def test_staff_record_counts_only_what_the_teacher_hands_in(self):
        """Issue #810: "You have handed in 0 of 4": the teacher's own required documents of the
        mobility; neither the team's ones (the insurance policy, the grant agreement it prepares to
        sign) nor the identity document already handed in with the application (the old "1 / 6")."""
        mobility = self._validated_staff()
        own = mobility.document_ids.filtered(lambda line: line.is_required and line.handled_by == 'participant')
        self.assertEqual(sorted(own.mapped('name')), sorted(["Identity document", "European Health Insurance Card",
                                                             "Learning agreement", "Report with evidence"]))
        self.assertEqual(mobility.staff_record_summary, "You have handed in 0 of 4")
        self.assertFalse(mobility.record_has_team_files)
        self.assertFalse(mobility.record_has_comments)
        policy = mobility.document_ids.filtered(lambda line: line.handled_by == 'team')[:1]
        policy.prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'policy.pdf', 'raw': PDF})
        self.assertEqual(mobility.staff_record_summary, "You have handed in 0 of 4", "The team's upload never counts.")
        self.assertTrue(mobility.record_has_team_files)
        own[:1].attachment_ids = self.env['ir.attachment'].create({'name': 'id.pdf', 'raw': PDF})
        self.assertEqual(mobility.staff_record_summary, "You have handed in 1 of 4", "Handed in, before the review.")
        own[:1].review_comment = 'Upload both sides'
        self.assertTrue(mobility.record_has_comments)

    def test_staff_see_their_grant_but_not_the_payments(self):
        """Issue #810: the teacher reads what they are due, what has been paid and what is left,
        without access to the payments, invoices or provisions themselves."""
        secretary = create_role_user(self, 'secretary', 'test_erasmus_staff_grant_secretary')
        mobility = self._validated_staff()
        mobility.write({'grant_amount': 1000, 'prefinancing_percent': 80})
        self.env['ems.erasmus.provision'].create({'mobility_id': mobility.id, 'concept': 'travel', 'amount': 200})
        mobility.with_user(self.erasmus_user).action_request_prefinancing()
        action = mobility.payment_ids.with_user(secretary).action_register_transfer()
        self.env['ems.erasmus.transfer.wizard'].with_user(secretary).with_context(action['context']).create({
            'receipt': base64.b64encode(PDF), 'receipt_filename': 'receipt.pdf',
            'reference': 'TR-TEST-1'}).action_confirm()
        teacher = mobility.partner_id.user_ids[:1]
        own = mobility.with_user(teacher)
        own.invalidate_recordset()
        self.assertEqual((own.grant_net, own.grant_paid, own.grant_to_receive), (800, 640, 160))
        with self.assertRaises(AccessError):
            own.payment_ids.read(['amount'])
        with self.assertRaises(AccessError):
            own.provision_ids.read(['amount'])

    def test_staff_calls_get_the_staff_mobility_documents(self):
        documents = self.staff_call.preparation_document_ids
        learning = documents.filtered(lambda document: document.name == 'Learning agreement')
        self.assertEqual(learning.signers, "participant, Erasmus coordinator, host entity")
        self.assertIn('Report with evidence', documents.mapped('name'))
        self.assertEqual(len(self.staff_call.document_ids), 2, "The application documents are unchanged.")


@tagged('post_install', '-at_install')
class TestPortalErasmusMobility(HttpCase, ErasmusMobilityCase):
    """Issue #687 - the mobility card on the portal: choose in the turn, upload the documents."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.student_user, cls.second_user = cls.env['res.users'].with_context(no_reset_password=True).create([{
            'name': partner.name, 'login': login, 'password': login, 'partner_id': partner.id,
            'lang': 'en_US', 'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
        } for partner, login in ((cls.student, 'test_erasmus_mob_student'), (cls.second, 'test_erasmus_mob_second'))])

    def _post(self, step, files=None, **data):
        return self.url_open(f'/my/erasmus/call/{self.call.id}/mobility/{step}',
                             data={'csrf_token': Request.csrf_token(self), **data}, files=files)

    def test_breadcrumbs_and_folded_letter(self):
        """Issue #783 (A02-A08, A07) - the portal says where you are, and the letter is folded."""
        self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        home = self.url_open('/my/erasmus').text
        self.assertIn('<li class="breadcrumb-item active">Erasmus+</li>', home)
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('<a href="/my/erasmus">Erasmus+</a>', page)
        self.assertIn(f'<li class="breadcrumb-item active">{self.call.display_name}</li>', page)
        self.assertIn('o_ems_erasmus_commitment_letter', page, "The letter is folded on the form.")
        self.assertIn('o_ems_erasmus_commitment_sign', page)

    def _asked_first(self):
        """(what the hero asks, what the first thing below asks)."""
        page = html.fromstring(self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        hero = page.xpath("//div[contains(@class, 'o_ems_erasmus_next')]/@data-ems-task")
        below = page.xpath("//ul[contains(@class, 'o_ems_ep_tasks')]/li/@data-ems-task")
        return (hero or [''])[0], (below or [''])[0], page

    def test_the_hero_and_what_is_below_ask_the_same_thing(self):
        """Issue #1066: before leaving, the letter and then the documents; after the stay, the EU Survey
        in the hero itself, then the documents, the first one open."""
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        hero, below, _page = self._asked_first()
        self.assertEqual((hero, below), ('commitment', 'commitment'))
        self._post('commitment', accepted='on')
        hero, below, _page = self._asked_first()
        self.assertEqual((hero, below), ('document', 'document'))

        today = self.env['ems.datetime_utils'].get_local_today()
        first.write({'date_start': today - timedelta(days=20), 'date_end': today - timedelta(days=2)})
        hero, _below, page = self._asked_first()
        self.assertEqual(hero, 'eu_survey')
        self.assertTrue(page.xpath("//div[contains(@class, 'o_ems_ep_hero')]//form[contains(@class, "
                                   "'o_ems_erasmus_eu_survey')]"), "Answered from the hero itself.")
        self.assertTrue(page.xpath("//section[contains(@class, 'o_ems_erasmus_weeks')]"))
        self._post('eu_survey')
        hero, below, page = self._asked_first()
        self.assertEqual((hero, below), ('document', 'document'))
        self.assertTrue(page.xpath("//ul[contains(@class, 'o_ems_ep_tasks')]/li[1]/details[@open]"))

    def test_the_tasks_are_worked_out_once_per_page(self):
        """Issue #1066: the hero, the next step and the cards read one list."""
        self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        mobility_model = type(self.env['ems.erasmus.mobility'])
        original = mobility_model._ems_portal_tasks
        calls = []

        def counting(mobility):
            calls.append(mobility.id)
            return original(mobility)

        with patch.object(mobility_model, '_ems_portal_tasks', counting):
            self.url_open(f'/my/erasmus/call/{self.call.id}')
        self.assertEqual(len(calls), 1)

    def test_the_inclusion_documents_only_to_who_has_them(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        inclusion = first.document_ids.filtered(lambda line: line.confidential and not line.is_required)
        self.assertTrue(inclusion)
        self.assertIn('o_ems_erasmus_inclusion', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        inclusion.unlink()
        self.assertNotIn('o_ems_erasmus_inclusion', self.url_open(f'/my/erasmus/call/{self.call.id}').text)

    def test_choose_in_the_turn_and_upload_the_documents(self):
        first, second = self._accepted()
        cyprus, _germany = self._destinations(1, 1)
        self.call.action_open_destination_choice()
        self.authenticate(self.second_user.login, self.second_user.login)
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('o_ems_erasmus_waiting_turn', page)
        self.assertIn('error=1', self._post('choose', destination_id=cyprus.id).url)
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertIn('o_ems_erasmus_choose', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        self.assertIn('saved=1', self._post('choose', destination_id=cyprus.id).url)
        self.assertEqual(first.destination_id, cyprus)
        line = first.document_ids[:1]
        self._post('upload', files={f'document_{line.call_document_id.id}': ('signed.pdf', PDF, 'application/pdf')})
        self.assertEqual(line.attachment_ids.mapped('name'), ['signed.pdf'])
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('o_ems_erasmus_mobility_documents', page)
        self.assertIn('signed.pdf', page)

    def test_the_student_sees_what_to_correct_and_what_waits_for_a_signature(self):
        """Issue #1002: the reason of a correction next to its document; one handed in that lacks a
        signature says so, instead of "Pending review"."""
        first, _second = self._accepted()
        first._ems_set_state('preparing')
        corrected, unsigned = (first.document_ids.filtered(lambda line: line.stage == 'preparation' and line.is_required
                                                           and bool(line.signers) == signed)[:1] for signed in (False, True))
        first._ems_portal_upload({line.call_document_id.id: [('doc.pdf', PDF)] for line in corrected | unsigned})
        corrected.review_comment = 'The photo is cut off'
        corrected.with_user(self.erasmus_user).action_mark_needs_change()
        self.authenticate(self.student_user.login, self.student_user.login)
        page = html.fromstring(self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        shown = {item.xpath('string(.//strong)').strip(): ' '.join(item.text_content().split())
                 for item in page.xpath("//li[contains(@class, 'o_ems_erasmus_mobility_document')]")}
        self.assertIn('Needs changes', shown[corrected.name])
        self.assertIn('The photo is cut off', shown[corrected.name])
        self.assertIn('Pending signature', shown[unsigned.name])

    def test_the_virtual_component_is_shown_only_when_asked_for(self):
        self.modality.project = 'ka131_hed'
        first, _second = self._accepted()
        cyprus, _germany = self._destinations(1, 1)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        self._post('choose', destination_id=cyprus.id)
        self.assertTrue(first.is_short_blended, "The destination's 30 days: short blended.")
        self.assertIn('Virtual component', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        first.date_end = date(2027, 8, 31)
        self.assertNotIn('Virtual component', self.url_open(f'/my/erasmus/call/{self.call.id}').text)

    def test_answer_the_weekly_self_assessment_on_the_portal(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        today = self.env['ems.datetime_utils'].get_local_today()
        first.write({'date_start': today - timedelta(days=2), 'date_end': today + timedelta(days=20)})
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertIn('o_ems_erasmus_self_assessment', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        answers = {f'question_{question.id}': '5' if question.kind == 'rating' else 'Portal answer'
                   for question in self.call.self_assessment_question_ids}
        self.assertIn('error=1', self._post('self_assessment', week='2', **answers).url, "Week 2 not begun yet.")
        self.assertIn('saved=1', self._post('self_assessment', week='1', **answers).url)
        self.assertEqual((first.self_assessment_ids.week, first.self_assessment_ids.rating), (1, 5))
        self.assertIn('o_ems_erasmus_self_assessment_sent', self.url_open(f'/my/erasmus/call/{self.call.id}').text)

    def test_own_proposal_and_renounce(self):
        first, _second = self._accepted()
        self.authenticate(self.student_user.login, self.student_user.login)
        self._post('propose', files={'proposal_files': ('commitment.pdf', PDF, 'application/pdf')},
                   proposal_host='Test Host GmbH', proposal_country_id=self.env.ref('base.at').id)
        self.assertEqual((first.proposal_state, first.proposal_host), ('pending', 'Test Host GmbH'))
        self.assertIn('o_ems_erasmus_proposal_pending', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        self._post('renounce', reason='Personal reasons')
        self.assertEqual(first.state, 'cancelled')

    def test_download_the_document_the_team_filled_in(self):
        first, second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        line = first.document_ids.filtered(lambda line: line.name == 'Grant agreement')
        line.prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'grant_filled.pdf', 'raw': PDF})
        url = f'/my/erasmus/call/{self.call.id}/mobility/file/{line.prepared_attachment_ids.id}'
        self.authenticate(self.second_user.login, self.second_user.login)
        self.assertNotEqual(self.url_open(url).content, PDF, "Only the participant downloads it.")
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertIn('o_ems_erasmus_prepared_file', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        self.assertEqual(self.url_open(url).content, PDF)

    def test_nobody_else_opens_a_participants_addresses(self):
        """Issue #1066 closing audit: another student and a teacher get nothing of this student's
        by typing the address; nor the student's own family, beyond its own page. Nothing changes."""
        first, _second = self._accepted()
        family = self._minor_with_family()
        line = first.document_ids.filtered(lambda line: line.handled_by == 'team_to_sign')[:1]
        line.prepared_attachment_ids = self.env['ir.attachment'].create({'name': 'grant_filled.pdf', 'raw': PDF})
        self._destinations(2)
        self.call.action_open_destination_choice()
        family_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': family.name, 'login': 'test_erasmus_family_privacy', 'password': 'test_erasmus_family_privacy',
            'partner_id': family.id, 'lang': 'en_US', 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        users = self.second_user + family_user
        teacher = create_role_user(self, 'teacher', 'test_erasmus_privacy_teacher')
        call = f'/my/erasmus/call/{self.call.id}'
        before = (first.commitment_signed_date, first.state, first.destination_id,
                  len(first.document_ids.attachment_ids), first.commitment_guardian_signed_date)
        for user in users + teacher:
            self.authenticate(user.login, user.login)
            for url in ('/my/erasmus', call, f'{call}/mobility/file/{line.prepared_attachment_ids.id}'):
                response = self.url_open(url)
                self.assertNotEqual(response.content, PDF, (user.login, url))
                if user == family_user and response.url.split('?')[0].endswith('/my/erasmus'):
                    continue  # refused, back to the family's own page, which speaks of the child
                self.assertNotIn(self.student.name, response.text, (user.login, url))
            for step, data in (('commitment', {'accepted': 'on'}), ('renounce', {}), ('eu_survey', {})):
                self.url_open(f'{call}/mobility/{step}', data={'csrf_token': Request.csrf_token(self), **data})
        self.authenticate(self.second_user.login, self.second_user.login)
        self.url_open(f'/my/erasmus/commitment/{first.id}',
                      data={'csrf_token': Request.csrf_token(self), 'accepted': 'on'})
        self.assertEqual((first.commitment_signed_date, first.state, first.destination_id,
                          len(first.document_ids.attachment_ids), first.commitment_guardian_signed_date), before)

    def test_sign_the_commitment_letter_on_the_portal(self):
        first, _second = self._accepted()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertIn('o_ems_erasmus_commitment', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        self.assertIn('error=1', self._post('commitment').url, "Not without ticking the acceptance.")
        self._post('commitment', accepted='on')
        self.assertEqual(first.commitment_signed_by_id, self.student_user)
        self.assertTrue(first.commitment_signed_ip)
        self.assertIn('o_ems_erasmus_commitment_signed', self.url_open(f'/my/erasmus/call/{self.call.id}').text)

    def test_the_family_signs_the_commitment_letter_on_its_portal(self):
        first, _second = self._accepted()
        family = self._minor_with_family()
        family_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': family.name, 'login': 'test_erasmus_mob_family', 'password': 'test_erasmus_mob_family',
            'partner_id': family.id, 'lang': 'en_US', 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self._destinations(2)
        self.call.action_open_destination_choice()
        url = f'/my/erasmus/commitment/{first.id}'

        def sign(**data):
            return self.url_open(url, data={'csrf_token': Request.csrf_token(self), **data})
        self.authenticate(self.student_user.login, self.student_user.login)
        self.assertIn('o_ems_erasmus_guardian_pending', self.url_open(f'/my/erasmus/call/{self.call.id}').text)
        self.assertIn('error=1', sign(accepted='on').url, "The student does not sign for the family.")
        self.authenticate(family_user.login, family_user.login)
        self.assertIn('o_ems_erasmus_guardian_commitment', self.url_open('/my/erasmus').text)
        self.assertIn('error=1', sign().url, "Not without ticking the acceptance.")
        sign(accepted='on')
        self.assertEqual(first.commitment_guardian_signed_by_id, family_user)
        self.assertIn('o_ems_erasmus_guardian_signed', self.url_open('/my/erasmus').text)

    def test_a_minor_signs_their_own_letter_whether_the_family_signed_or_not(self):
        """The student's form shows while their own signature is missing, before or after the
        family's, and never again once signed."""
        first, _second = self._accepted()
        self._minor_with_family()
        self._destinations(2)
        self.call.action_open_destination_choice()
        self.authenticate(self.student_user.login, self.student_user.login)
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('o_ems_erasmus_guardian_pending', page)
        self.assertIn('o_ems_erasmus_commitment_sign', page)
        self._post('commitment', accepted='on')
        self.assertEqual(first.commitment_signed_by_id, self.student_user)
        page = self.url_open(f'/my/erasmus/call/{self.call.id}').text
        self.assertIn('o_ems_erasmus_commitment_signed', page)
        self.assertNotIn('o_ems_erasmus_commitment_sign"', page)
