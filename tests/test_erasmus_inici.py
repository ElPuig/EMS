import importlib.util
from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.tests.common import tagged
from odoo.tools.misc import file_path

from .common import create_role_user, next_student_id, shift_ems_clock
from .test_erasmus_group_mobility import ErasmusGroupMobilityCase
from .test_erasmus_mobility import ErasmusMobilityCase
from .test_erasmus_pending import ErasmusPendingMixin
from .test_erasmus_scoring import ErasmusScoringCase, score_interview


class ErasmusIniciMixin(ErasmusPendingMixin):
    """Issues #1056 and #1065 - "Inici": a card per call under way and a row per group mobility for the
    Erasmus+ team."""

    def _sync(self):
        """The paths' tasks as the end of a transaction and the calls' hourly cron leave them, only of the
        test's own records. Its projects' tasks go: they have no row."""
        self.env.cr.flush()
        for call in self._own_calls().filtered(lambda call: call.state == 'published' and call.date_close <= call._ems_now()):
            call.action_close()
        self._own_calls().invalidate_recordset()
        self._own_calls().sudo()._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_call_step'))
        self.env['mail.activity'].search([('res_model', '=', 'ems.erasmus.project')]).unlink()
        self.env.flush_all()
        self.env.invalidate_all()

    @staticmethod
    def _shape(pending):
        """([kind of each call card], [name of each group row])."""
        return [row['kind'] for row in pending['cards']], [row['name'] for row in pending['groups']]

    @staticmethod
    def _blocks(row):
        return {block['key']: block['state'] for block in row['blocks']}


@tagged('post_install', '-at_install')
class TestErasmusIniciCalls(ErasmusIniciMixin, ErasmusScoringCase):

    def setUp(self):
        super().setUp()
        shift_ems_clock(self)
        self.student.document_id = '92000099T'
        self._without_the_databases_own()

    def _closed_with(self, count):
        """The call closed, `count` applications admitted and the admission list published."""
        students = self.env['res.partner'].create([{
            'name': f'Inici Student {index}', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'birth_date': '2000-01-01', 'document_id': f'9200000{index}T'}
            for index in range(count)])
        for student in students:
            self._past_grade(student, self.subject_a, 8)
        applications = self.env['ems.erasmus.application'].concat(*(self._admitted(student) for student in students))
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self.call.with_user(self.erasmus_user).action_close()
        action = self.call.with_user(self.erasmus_user).action_ems_open_admission_list()
        self.env['ems.erasmus.resolution'].browse(action['res_id']).with_user(self.erasmus_user).action_publish()
        return applications

    def _card_of(self, user=None, call=None):
        cards = self._pending(user or self.erasmus_user)['cards']
        return next(row for row in cards if row['res_id'] == (call or self.call).id or row['call_name'] == (call or self.call).name)

    def test_a_call_has_its_card_with_its_path(self):
        self._admitted()
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self._sync()
        pending = self._pending(self.erasmus_user)
        self.assertEqual((self._shape(pending), pending['now']), ((['student'], []), False))
        card, = pending['cards']
        self.assertEqual((card['name'], card['turn'], card['res_id'], pending['total']), ('Students', 'mine', self.call.id, 1))
        self.assertEqual(self._blocks(card), {'prepare': 'past', 'open': 'past', 'admission': 'mine', 'scoring': 'next',
                                              'resolutions': 'next', 'places': 'next'})
        self.assertFalse(card['date'] or card['late'], "A step without a deadline shows no date.")
        self.assertTrue(card['activity_ids'], "It can be postponed.")
        self.assertEqual((pending['todo'], pending['waiting']), ([], []), "What a card shows is in no list.")

    def test_a_card_counts_the_applications_and_the_places(self):
        applications = self._closed_with(3)
        self.call.modality_ids.places = 0
        self.call.modality_ids[:1].places = 16
        card = self._card_of()
        self.assertEqual((card['application_count'], card['applications_text']),
                         (self.call.application_count, 'applications for 16 places'))
        self.assertGreaterEqual(card['application_count'], len(applications))
        self.assertEqual(card['context'], f'Internships {self.call.course_id.name}' if self.call.course_id else self.call.name)

    def test_the_students_card_goes_before_the_staffs(self):
        """Whatever their dates: the staff call closes first."""
        staff = self.env['ems.erasmus.call'].create({
            'name': 'Inici staff call', 'audience': 'staff',
            'staff_level_ids': [(6, 0, self.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, self.erasmus_user.ids)], 'course_id': self.call.course_id.id,
            'date_open': fields.Datetime.now() - timedelta(days=30), 'date_close': fields.Datetime.now() - timedelta(days=20)})
        staff.action_publish()
        cards = self._pending(self.erasmus_user)['cards']
        self.assertEqual([(card['kind'], card['name']) for card in cards], [('student', 'Students'), ('staff', 'Staff')])
        self.assertEqual(cards[1]['context'], f'Mobilities {self.call.course_id.name}' if self.call.course_id else staff.name)

    def test_a_dated_task_is_in_the_other_tasks(self):
        self._admitted()
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self._sync()
        loose = self._task(self.call, self.erasmus_user, days=9, summary='Review the correction of Marina')
        pending = self._pending(self.erasmus_user)
        self.assertEqual(self._ids(pending['todo']), [loose.id])
        self.assertEqual((pending['total'], pending['cards'][0]['turn']), (2, 'mine'))

    def test_nothing_to_do_says_who_each_call_waits_for(self):
        pending = self._pending(self.erasmus_user)
        self.assertEqual((self._shape(pending), pending['total']), ((['student'], []), 0))
        self.assertEqual(pending['cards'][0]['waiting_for'], 'the closing date')
        self.assertEqual(self._blocks(pending['cards'][0])['open'], 'waiting')

    def test_no_call_under_way_no_card(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished'")
        self.env.invalidate_all()
        pending = self._pending(self.erasmus_user)
        self.assertEqual((pending['cards'], pending['groups'], pending['total']), ([], [], 0))

    def test_interviews_scheduled_wait_for_the_evaluators(self):
        """All scheduled and two evaluators missing: it is not the coordinator's turn. With one
        applicant still without an interview, it is."""
        applications = self._closed_with(2)
        applications[0].interview_date = self.call._ems_now() - timedelta(hours=1)
        Interview = self.env['ems.erasmus.interview']
        interviews = Interview.create([{'application_id': applications[0].id, 'evaluator_id': user.id}
                                       for user in (self.evaluator_1, self.evaluator_2)])
        self._sync()
        card = self._card_of()
        self.assertEqual((card['title'], card['turn']), ('Interviews: 0 of 2', 'mine'))
        applications[1].interview_date = self.call._ems_now() - timedelta(hours=1)
        interviews |= Interview.create([{'application_id': applications[1].id, 'evaluator_id': user.id}
                                        for user in (self.evaluator_1, self.evaluator_2)])
        self._sync()
        pending = self._pending(self.erasmus_user)
        card, = pending['cards']
        self.assertEqual((card['title'], card['turn'], card['waiting_for'], card['words'], pending['total']),
                         ('Interviews: 0 of 2', 'waiting', 'the evaluators', 'Waiting for 2 evaluators', 0))
        self.assertEqual(sorted(item['title'] for item in pending['waiting']), sorted(
            f'Waiting for {user.name}: 2 interviews' for user in (self.evaluator_1, self.evaluator_2)))
        for interview in interviews:
            score_interview(interview.with_user(interview.evaluator_id), 3, 3)
        self._sync()
        self.assertNotIn('Interviews', self._card_of()['title'])

    def test_a_late_wait_is_late_but_not_the_readers(self):
        self.env.flush_all()
        applications = self._closed_with(1)
        applications.interview_date = self.call._ems_now() - timedelta(days=2)
        self.env['ems.erasmus.interview'].create({'application_id': applications.id, 'evaluator_id': self.evaluator_1.id})
        self.call.interview_deadline = self.call._ems_now() - timedelta(days=1)
        self._sync()
        card, = self._pending(self.erasmus_user)['cards']
        self.assertEqual((card['turn'], card['late'], card['date']),
                         ('waiting', True, str(self._today() - timedelta(days=1))))

    def test_postponing_a_step_lasts_until_its_day(self):
        """The hourly sync gave the step's date back to its task: the postponement lasted an hour."""
        self._admitted()
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        technician = create_role_user(self, 'erasmus', 'test_inici_technician')
        self._sync()
        until = self._today() + timedelta(days=4)
        card = self._card_of()
        self.env['mail.activity'].browse(card['activity_ids']).with_user(self.erasmus_user).action_ems_postpone(
            str(until), 'Waiting for the grades')
        self._sync()
        for user in (self.erasmus_user, technician):
            card, = self._pending(user)['cards']
            self.assertEqual((card['turn'], card['postponed_until'], card['postpone_reason']),
                             ('waiting', str(until), 'Waiting for the grades'))
        self.env['mail.activity'].browse(card['activity_ids']).with_user(self.erasmus_user).action_ems_recover()
        self._sync()
        self.assertEqual(self._card_of()['turn'], 'mine')

    def test_only_the_team_has_cards(self):
        for user in (self.secretary_user, self.hos_user, self.evaluator_1):
            task = self._task(self.call, user, summary='Own') if user != self.evaluator_1 else False
            pending = self._pending(user)
            self.assertEqual((pending['is_team'], pending['cards'], pending['groups'], pending['total']),
                             (False, [], [], int(bool(task))))

    def test_two_calls_of_one_audience_are_told_apart(self):
        second = self.call.copy({'name': 'Second students call'})
        second.course_id = self.call.course_id
        cards = self._pending(self.erasmus_user)['cards']
        self.assertEqual({card['context'] for card in cards}, {self.call.name, second.name})

    def test_the_card_says_the_same_as_the_form_and_the_inici(self):
        self._admitted()
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self._sync()
        now = self._card_of()
        call = self.call.with_user(self.erasmus_user).with_context(lang='en_US')
        card = etree.fromstring(str(call.steps_card_html))
        self.assertEqual(card.find(".//*[@class='o_ems_card_title']").text, now['title'])
        self.assertIn(call.step_label, now['title'])
        self.assertEqual([bar.get('class').rsplit('_', 1)[1] for bar in card.find(".//*[@class='o_ems_bar']")],
                         [block['state'] for block in now['blocks']])
        self.assertEqual(card.get('data-turn'), 'mine')
        self.assertIn('Step 3 of 6 · Admission', ''.join(card.itertext()))
        reader = etree.fromstring(str(self.call.with_user(self.hos_user).with_context(lang='en_US').steps_card_html))
        self.assertEqual(reader.get('data-turn'), 'waiting', "Whoever only reads the path has no turn.")


@tagged('post_install', '-at_install')
class TestErasmusIniciMobilities(ErasmusIniciMixin, ErasmusMobilityCase):
    """The call's row once the places are given: its individual mobilities, until they end."""

    def setUp(self):
        super().setUp()
        self._without_the_databases_own()

    def _call_row(self, pending):
        return next(row for row in pending['cards'] if row['call_name'] == self.call.name)

    def test_the_call_goes_on_with_its_mobilities(self):
        first, second = self._accepted()
        self._sync()
        row = self._call_row(self._pending(self.erasmus_user))
        self.assertEqual((row['turn'], row['res_model']), ('mine', 'ems.erasmus.call'),
                         "Opening the destination choice is still the team's.")
        self.assertTrue(row['context'].endswith(' · 2 mobilities'), row['context'])
        self.assertEqual(self._blocks(row)['places'], 'mine')
        self._destinations(2)
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        (first | second).write({'state': 'preparing', 'destination_id': self.call.destination_ids[:1].id})
        host = self.env['res.partner'].create({'name': 'Test Inici Host', 'is_company': True, 'is_erasmus_host': True})
        project = first.project_id or self.env['ems.erasmus.project'].create({'name': 'TEST-INICI', 'kind': 'ka121_vet'})
        first.write({'host_partner_id': host.id, 'project_id': project.id, 'grant_amount': 1000,
                     'date_start': self._today() + timedelta(days=60), 'date_end': self._today() + timedelta(days=90)})
        self._sync()
        pending = self._pending(self.erasmus_user)
        row = self._call_row(pending)
        self.assertEqual(self._blocks(row)['places'], row['turn'])
        # The most urgent of their steps is the row's; the other one, if the team's, is in the list.
        self.assertEqual((row['res_model'], len(row['res_ids'])), ('ems.erasmus.mobility', 1))
        listed = [res_id for item in pending['todo'] for res_id in item.get('res_ids', [item['res_id']])]
        self.assertNotIn(row['res_id'], listed)
        self.assertEqual(pending['total'], (row['turn'] in ('mine', 'late')) + len(pending['todo']))
        (first | second).write({'cancel_reason': 'End'})
        (first | second).with_user(self.erasmus_user).action_cancel()
        self._sync()
        pending = self._pending(self.erasmus_user)
        self.assertFalse([row for row in pending['cards'] if row['call_name'] == self.call.name])

    def test_mobilities_at_the_same_step_are_one_thing(self):
        first, second = self._accepted()
        self._destinations(2)
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        (first | second).write({'state': 'preparing', 'destination_id': self.call.destination_ids[:1].id})
        self._sync()
        row = self._call_row(self._pending(self.erasmus_user))
        self.assertEqual(set(row['res_ids']), {first.id, second.id})
        self.assertIn('2 mobilities', row['title'])

    # What Inici names, the form it opens offers (issue #1065)

    def _named(self, pending, mobility):
        """The items of "Inici" that are about this mobility."""
        items = pending['cards'] + pending['groups'] + pending['todo']
        return [item for item in items if item and item['res_model'] == mobility._name
                and item.get('res_ids', [item['res_id']]) == [mobility.id]]

    def _card(self, mobility, item):
        """The path's card of the form "Continua" opens."""
        mobility.invalidate_recordset()
        context = {'lang': 'en_US', **({'ems_step_key': item['step_key']} if item.get('step_key') else {})}
        return mobility.with_user(self.erasmus_user).with_context(context)

    def _sync_mobility(self, mobility):
        self.env.flush_all()
        mobility.sudo()._ems_sync_path_tasks()
        self.env.flush_all()
        self.env.invalidate_all()

    def _check_named(self, mobility):
        """[step key of the card] of each thing "Inici" names about the mobility."""
        self._sync_mobility(mobility)
        keys = []
        for item in self._named(self._pending(self.erasmus_user), mobility):
            card = self._card(mobility, item)
            self.assertEqual(item['title'].split(' · ')[0], card.step_label)
            # The button the step has, if any (e.g. the team's documents are uploaded on the Record).
            step = next(step for step in mobility.sudo()._ems_current_steps()[mobility][0]
                        if step['key'] == card.step_key)
            self.assertEqual(card.step_action, step['action'], card.step_label)
            keys.append(card.step_key)
        return keys

    def _back_with_the_survey_answered(self, mobility):
        """Back from the stay, the EU Survey answered, something before it in the path still to do."""
        mobility.document_ids.sudo().is_required = False
        step = self.env['ems.erasmus.call.task'].create({
            'call_id': mobility.call_id.id, 'name': 'Test return step', 'stage': 'return'})
        self.env['ems.erasmus.mobility.task'].sudo().create({
            'mobility_id': mobility.id, 'call_task_id': step.id, 'is_required': True})
        return self._survey_answered(mobility)

    def test_the_eu_survey_named_by_inici_is_validated_on_the_form_it_opens(self):
        mobility, _second = self._accepted()
        host = self.env['res.partner'].create({'name': 'Test Inici Host', 'is_company': True, 'is_erasmus_host': True})
        project = self.env['ems.erasmus.project'].create({'name': 'TEST-INICI-EU', 'kind': 'ka121_vet'})
        mobility.sudo().write({'state': 'preparing', 'host_partner_id': host.id, 'project_id': project.id,
                               'grant_amount': 1000})
        task = self._back_with_the_survey_answered(mobility)
        self._sync_mobility(mobility)
        item = next(item for item in self._named(self._pending(self.erasmus_user), mobility)
                    if set(task.ids) & set(item['activity_ids']))
        card = self._card(mobility, item)
        self.assertEqual((card.step_label, card.step_action, item['title']),
                         ('Validate the EU Survey', 'action_eu_survey_validate', 'Validate the EU Survey'))
        card.action_eu_survey_validate()
        card = self._card(mobility, item)
        self.assertNotEqual(card.step_key, 'eu_survey', "Done: the card goes back to the path's own step.")

    def test_every_step_named_by_inici_is_the_one_on_the_form(self):
        mobility, second = self._accepted()
        (second).write({'cancel_reason': 'End'})
        second.with_user(self.erasmus_user).action_cancel()
        self._destinations(2)
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        mobility.sudo().write({'state': 'preparing', 'destination_id': self.call.destination_ids[:1].id})
        self.assertEqual(self._check_named(mobility), ['host'])
        host = self.env['res.partner'].create({'name': 'Test Inici Host', 'is_company': True, 'is_erasmus_host': True})
        project = self.env['ems.erasmus.project'].create({'name': 'TEST-INICI-WALK', 'kind': 'ka121_vet'})
        mobility.write({'host_partner_id': host.id, 'project_id': project.id,
                        'date_start': self._today() + timedelta(days=60), 'date_end': self._today() + timedelta(days=90)})
        self.assertEqual(self._check_named(mobility), ['grant'])
        mobility.grant_amount = 1000
        self._back_with_the_survey_answered(mobility)
        keys = self._check_named(mobility)
        self.assertIn('eu_survey', keys)
        self.assertGreater(len(set(keys)), 1, "The path's own step is named too.")

    # Only real dates: a task given without a deadline has none

    def _claim(self, mobility):
        return self.env['ems.erasmus.claim'].create({
            'application_id': mobility.application_id.id, 'kind': 'appeal', 'description': 'Test'})

    def _survey_answered(self, mobility):
        mobility.sudo().write({'state': 'preparing', 'date_start': self._today() - timedelta(days=40),
                               'date_end': self._today() - timedelta(days=10)})
        mobility._ems_portal_eu_survey()
        return mobility.activity_ids.filtered(
            lambda task: task.activity_type_id == self.env.ref('mail.mail_activity_data_todo'))

    def _day_passes(self, tasks):
        """What was given yesterday, as the screen finds it today."""
        for task in tasks:
            task.date_deadline -= timedelta(days=1)

    def test_a_task_without_a_deadline_shows_no_date(self):
        """Odoo writes today's date on it: the day after, it said "It was due on" and went first."""
        mobility, _second = self._accepted()
        mobility._ems_ask_validation()
        proposal = mobility.activity_ids.filtered(lambda task: 'proposal' in task.summary)
        claim = self._claim(mobility).activity_ids
        self._day_passes(proposal | claim)
        for task in proposal[:1] | claim[:1]:
            item = self.env['ems.erasmus.pending']._ems_activity_item(task, self._today())
            self.assertEqual((item['date'], item['late']), (False, False), task.summary)

    def test_a_score_without_a_deadline_shows_no_date_until_it_has_one(self):
        self.call.interview_deadline = False
        mobility, _second = self._accepted()
        interview = self.env['ems.erasmus.interview'].create({
            'application_id': mobility.application_id.id, 'evaluator_id': self.hos_user.id})
        interview.application_id.interview_date = False
        interview._ems_refresh_activities()
        self.assertTrue(interview.activity_ids.ems_undated)
        self.call.interview_deadline = fields.Datetime.now() + timedelta(days=5)
        interview._ems_refresh_activities()
        self.assertFalse(interview.activity_ids.ems_undated)

    def test_the_eu_survey_is_validated_by_its_own_deadline(self):
        create_role_user(self, 'erasmus', 'zz_inici_second_member')  # One postpones, the others' tasks move.
        mobility, _second = self._accepted()
        tasks = self._survey_answered(mobility)
        self.assertTrue(tasks)
        self.assertEqual(set(tasks.mapped('date_deadline')), {mobility.eu_survey_deadline})
        self.assertFalse(any(tasks.mapped('ems_undated')))
        moved, postponed = self._today() + timedelta(days=50), self._today() + timedelta(days=3)
        tasks[0].action_ems_postpone(str(postponed), 'Waiting')
        mobility.eu_survey_deadline = moved
        self.assertEqual((tasks[0].date_deadline, set(tasks[1:].mapped('date_deadline'))), (postponed, {moved}))
        step = next(step for step in mobility.sudo()._ems_current_steps()[mobility][0] if step['key'] == 'eu_survey')
        self.assertEqual(self.env['ems.erasmus.pending']._ems_step_day(step), str(moved), "The path says the same.")

    def test_the_migration_corrects_the_tasks_already_given(self):
        mobility, second = self._accepted()
        survey = self._survey_answered(mobility)
        claim = self._claim(second).activity_ids
        by_hand = self._task(second, self.erasmus_user, days=2)
        by_hand.automated = False
        given = survey | claim
        given.write({'date_deadline': self._today() - timedelta(days=2), 'ems_undated': False})
        path = file_path('ems/migrations/18.0.0.59.0/post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_migration_59_0', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration._leave_only_real_dates(self.env)
        self.assertEqual(set(survey.mapped('date_deadline')), {mobility.eu_survey_deadline})
        self.assertFalse(any(survey.mapped('ems_undated')) or by_hand.ems_undated)
        self.assertTrue(all(claim.mapped('ems_undated')))


@tagged('post_install', '-at_install')
class TestErasmusIniciGroups(ErasmusIniciMixin, ErasmusGroupMobilityCase):

    def _own_calls(self):
        return self.env['ems.erasmus.call']

    def setUp(self):
        super().setUp()
        mobility = self.mobility
        self._without_the_databases_own()
        mobility.sudo().state = 'enrolment'
        self.others = self.env['ems.erasmus.group.mobility'].with_user(self.coordinator_user).create([{
            'name': name, 'project_id': self.project.id, 'group_ids': [(6, 0, self.group_a.ids)],
            'leader_id': self.leader.id, 'enrolment_open': fields.Datetime.now() - timedelta(days=1),
            'enrolment_close': fields.Datetime.now() + timedelta(days=5),
            'date_start': fields.Date.today() + timedelta(days=90),
            'date_end': fields.Date.today() + timedelta(days=100)} for name in ('Test Lyon', 'Test Porto')])

    def test_every_group_has_its_row(self):
        self.others.with_user(self.coordinator_user).action_open_enrolment()
        self._sync()
        pending = self._pending(self.technician_user)
        self.assertEqual((pending['cards'], pending['total']), ([], 0))
        rows = pending['groups']
        self.assertEqual({row['turn'] for row in rows}, {'waiting'})
        self.assertEqual(len(rows), 3)
        self.assertEqual([self._blocks(row)['enrolment'] for row in rows], ['waiting'] * 3)

    def test_the_readers_groups_go_before_the_ones_that_wait(self):
        """Whatever their dates: the first one waits for the students, with a deadline."""
        self.others[0].with_user(self.coordinator_user).action_open_enrolment()
        self.others[0].with_user(self.coordinator_user).copy({'name': 'Test Zadar'})
        self._sync()
        pending = self._pending(self.technician_user)
        turns = [row['turn'] for row in pending['groups']]
        self.assertEqual(set(turns), {'mine', 'waiting'})
        self.assertEqual(turns, sorted(turns), "Mine first, then the ones that wait.")
        self.assertEqual(pending['total'], turns.count('mine'))

    def test_a_late_group_says_so(self):
        self.others.with_user(self.coordinator_user).action_open_enrolment()
        self.env.flush_all()
        self.env.cr.execute("UPDATE ems_erasmus_group_mobility SET enrolment_close = %s WHERE id = %s", (
            fields.Datetime.now() - timedelta(days=2), self.others[0].id))
        self.env.invalidate_all()
        late = [row for row in self._pending(self.technician_user)['groups'] if row['late']]
        self.assertEqual([row['name'] for row in late], [self.others[0].name])
        self.assertTrue(late[0]['date'])

    def test_no_query_per_group(self):
        def queries():
            self._sync()
            before = self.env.cr.sql_log_count
            self._pending(self.technician_user)
            return self.env.cr.sql_log_count - before

        queries()  # warm
        few = queries()
        for index in range(6):
            self.others[0].with_user(self.coordinator_user).copy({'name': f'Test copy {index}'})
        queries()
        self.assertLessEqual(queries(), few + 2)
