from datetime import timedelta

from markupsafe import Markup

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged
from odoo.tools.sql import table_exists

from .common import create_role_user, next_student_id, shift_ems_clock
from .test_erasmus import PDF
from .test_erasmus_mobility import ErasmusMobilityCase, ErasmusStaffMobilityCase
from .test_erasmus_scoring import ErasmusScoringCase, score_interview
from .test_erasmus_staff import ErasmusStaffCase


class ErasmusPendingMixin:
    """Issue #1001 - the "Pendent" screen: what each person has to do now in Erasmus+. The
    server builds it (ems.erasmus.pending.get_pending) and the web client only paints it."""

    def _today(self):
        return self.env['ems.datetime_utils'].get_local_today()

    def _task(self, record, user, days=0, summary='Test task'):
        """A to-do on `record` for `user`, due `days` from today (negative: overdue)."""
        return record.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=user.id, summary=summary,
            date_deadline=self._today() + timedelta(days=days))

    def _pending(self, user):
        return self.env['ems.erasmus.pending'].with_user(user).with_context(lang='en_US').get_pending()

    def _without_the_databases_own(self):
        """Only what the test makes: the database's own calls and mobilities (e.g. cases somebody is
        trying by hand) have their row and give the team its tasks. All of it is rolled back. The
        reminder of the committee's minute (issue #1045) has its own tests, in test_erasmus_committee."""
        self._own_calls().sudo().committee_asked = False
        self.env.flush_all()
        self.env.cr.execute("UPDATE ems_erasmus_mobility SET state = 'cancelled', phase = 'cancelled'")
        self.env.cr.execute("UPDATE ems_erasmus_group_mobility SET state = 'cancelled'")
        self.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished' WHERE id NOT IN %s", (
            tuple(self._own_calls().ids) or (0,),))
        self.env.invalidate_all()
        self.env['mail.activity'].search([('res_model', 'in', self.env['ems.erasmus.pending']._ems_models())]).unlink()

    def _own_calls(self):
        return self.call

    @staticmethod
    def _ids(items):
        return [item['activity_id'] for item in items]


@tagged('post_install', '-at_install')
class TestErasmusPending(ErasmusPendingMixin, ErasmusScoringCase):

    def setUp(self):
        super().setUp()
        shift_ems_clock(self)
        self._without_the_databases_own()

    def test_now_is_the_most_urgent_own_task_and_is_not_repeated(self):
        later = self._task(self.call, self.erasmus_user, days=3, summary='Later')
        overdue = self._task(self.call, self.erasmus_user, days=-2, summary='Overdue')
        today = self._task(self.call, self.erasmus_user, days=0, summary='Today')
        pending = self._pending(self.erasmus_user)
        self.assertEqual(pending['now']['activity_id'], overdue.id)
        self.assertEqual(pending['now']['title'], 'Overdue')
        self.assertEqual(pending['now']['res_model'], 'ems.erasmus.call')
        self.assertEqual(pending['now']['res_id'], self.call.id)
        self.assertEqual(self._ids(pending['todo']), [today.id, later.id], "Ara toca is not repeated in the lists.")
        self.assertNotIn(overdue.id, self._ids(pending['waiting']))

    def test_a_path_task_is_named_after_its_step(self):
        """The call's path names its tasks "Erasmus+: <call>: <step>" for the daily summary: the
        row already says the call."""
        prefixed = self._task(self.call, self.erasmus_user, summary=f'Erasmus+: {self.call.display_name}: Publish the call')
        self.assertEqual(self._pending(self.erasmus_user)['now'], {**self._pending(self.erasmus_user)['now'],
                         'activity_id': prefixed.id, 'title': 'Publish the call', 'subtitle': self.call.display_name})

    def test_the_erasmus_prefix_is_left_out_only_in_pending(self):
        """Every other Erasmus+ task is named "Erasmus+: <what>" for the daily summary and "My
        activities": "Pendent" shows only "<What>", capitalised, in its rows and in the lines of
        "Activitat recent" (the task done, the notes of "Ajorna" and "Recupera"), and the task keeps its name."""
        task = self._task(self.call, self.erasmus_user, summary='Erasmus+: review the corrections of Anna')
        row = next(item for item in self._pending(self.erasmus_user)['todo'] + [self._pending(self.erasmus_user)['now']]
                   if item['activity_id'] == task.id)
        self.assertEqual(row['title'], 'Review the corrections of Anna')
        # The notes "Ajorna" and "Recupera" leave show in "Activitat recent": the same name.
        task.with_user(self.erasmus_user).action_ems_postpone(self._today() + timedelta(days=3), 'Waiting for Anna')
        task.with_user(self.erasmus_user).action_ems_recover()
        notes = [item['body'] for item in self._pending(self.erasmus_user)['recent'] if item['body'].startswith('Task ')]
        self.assertTrue(notes[1].startswith('Task "Review the corrections of Anna" postponed until '), notes)
        self.assertEqual(notes[0], 'Task "Review the corrections of Anna" brought back.')
        self.assertEqual(task.summary, 'Erasmus+: review the corrections of Anna')
        task.with_user(self.erasmus_user).action_feedback()
        self.assertIn('Done: Review the corrections of Anna',
                      [item['body'] for item in self._pending(self.erasmus_user)['recent']])

    def test_late_dates_are_marked(self):
        self._task(self.call, self.erasmus_user, days=-5, summary='First')
        overdue = self._task(self.call, self.erasmus_user, days=-1, summary='Second')
        on_time = self._task(self.call, self.erasmus_user, days=1, summary='Third')
        todo = {item['activity_id']: item for item in self._pending(self.erasmus_user)['todo']}
        self.assertTrue(todo[overdue.id]['late'])
        self.assertFalse(todo[on_time.id]['late'])
        self.assertEqual(todo[on_time.id]['date'], str(self._today() + timedelta(days=1)))

    def test_somebody_elses_overdue_task_does_not_take_now(self):
        """The team reads the others' tasks in "En espera", saying who must act; the oldest one
        does not become the coordinator's Ara toca."""
        theirs = self._task(self.call, self.secretary_user, days=-10, summary='Transfer the advance')
        mine = self._task(self.call, self.erasmus_user, days=2, summary='Mine')
        pending = self._pending(self.erasmus_user)
        self.assertEqual(pending['now']['activity_id'], mine.id)
        waiting = {item['activity_id']: item for item in pending['waiting']}
        self.assertEqual(waiting[theirs.id]['waiting_for'], 'Secretariat')
        self.assertNotIn(theirs.id, self._ids(pending['todo']))

    def test_waiting_for_names_the_role(self):
        director = create_role_user(self, 'director', 'test_pending_director')
        tasks = {
            self._task(self.call, director, summary='Sign').id: 'Direction',
            self._task(self.call, self.hos_user, summary='Validate').id: 'Head of Studies',
            self._task(self.call, self.secretary_user, summary='Pay').id: 'Secretariat',
            self._task(self.call, self.evaluator_1, summary='Score').id: self.evaluator_1.name,
        }
        waiting = {item['activity_id']: item['waiting_for'] for item in self._pending(self.erasmus_user)['waiting']}
        self.assertEqual({key: waiting.get(key) for key in tasks}, tasks)

    # One row per record and task (the call's path gives each team member a copy)

    def _team_task(self, users, summary, record=None):
        return self.env['mail.activity'].union(*[self._task(record or self.call, user, summary=summary) for user in users])

    def test_a_team_task_held_by_two_members_is_one_row_and_not_waiting(self):
        """Rules a and b: the user's own copy is Ara toca or Per fer once, never "En espera"
        again for the other member's copy."""
        technician = create_role_user(self, 'erasmus', 'test_pending_technician')
        tasks = self._team_task(self.erasmus_user | technician, 'Team task of the test')
        pending = self._pending(self.erasmus_user)
        rows = [item for item in [pending['now']] + pending['todo'] + pending['waiting']
                if item and item['title'] == 'Team task of the test']
        self.assertEqual(len(rows), 1)
        self.assertNotIn(rows[0], pending['waiting'])
        self.assertEqual(set(rows[0]['activity_ids']), set(tasks.ids), "Postponing it postpones the team's.")

    def test_a_team_task_held_by_other_members_is_to_do_once(self):
        """Rules a and c: for a team member, a team's task another member holds is to do, in one
        row however many members hold it."""
        technicians = create_role_user(self, 'erasmus', 'test_pending_technician_1') | create_role_user(
            self, 'erasmus', 'test_pending_technician_2')
        tasks = self._team_task(technicians, 'Admit or exclude the applications')
        pending = self._pending(self.erasmus_user)
        rows = [item for item in [pending['now']] + pending['todo'] if item and item['activity_id'] in tasks.ids]
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]['activity_ids']), set(tasks.ids))
        self.assertFalse(set(self._ids(pending['waiting'])) & set(tasks.ids))

    def test_waiting_is_one_row_for_another_role_held_by_several(self):
        """Rule c: only what another person or role does waits, once, saying who."""
        tasks = self._team_task(self.secretary_user | self.hos_user, 'Sign the agreement')
        waiting = [item for item in self._pending(self.erasmus_user)['waiting'] if item['activity_id'] in tasks.ids]
        self.assertEqual(len(waiting), 1)
        self.assertEqual(waiting[0]['waiting_for'], 'Secretariat, Head of Studies')

    def test_postponing_a_team_task_notes_it_once(self):
        technician = create_role_user(self, 'erasmus', 'test_pending_technician')
        tasks = self._team_task(self.erasmus_user | technician, 'Admission list')
        before = len(self.call.message_ids)
        tasks.with_user(self.erasmus_user).action_ems_postpone(str(self._today() + timedelta(days=3)), 'Waiting')
        self.assertEqual(len(self.call.message_ids), before + 1)
        self.assertEqual(set(tasks.mapped('ems_postponed_reason')), {'Waiting'})

    def test_only_erasmus_tasks(self):
        """A task on a record of another area is not Erasmus+ work."""
        other = self.student.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=self.erasmus_user.id, summary='Not Erasmus')
        pending = self._pending(self.erasmus_user)
        self.assertFalse(pending['now'])
        self.assertNotIn(other.id, self._ids(pending['todo'] + pending['waiting']))

    def test_whoever_is_not_in_the_team_does_not_read_the_others_tasks(self):
        """A head of studies or a secretary see their own queue: the rest of the centre's tasks
        are the Erasmus+ team's to follow."""
        mine = self._task(self.call, self.secretary_user, summary='Pay the grant')
        self._task(self.call, self.erasmus_user, summary='Team task')
        self._task(self.call, self.hos_user, summary='Validate')
        pending = self._pending(self.secretary_user)
        self.assertEqual(pending['now']['activity_id'], mine.id)
        self.assertEqual(pending['todo'], [])
        self.assertEqual(pending['waiting'], [])

    def test_only_tasks_on_records_the_user_reads(self):
        """Odoo lets one see one's own task whatever the record's rules, but "Continua" opens the
        record: a teacher's task on a students' call they cannot read is not shown."""
        unreadable = self._task(self.call, self.teacher_user, summary='On a call I cannot read')
        with self.assertRaises(AccessError):
            self.call.with_user(self.teacher_user).check_access('read')
        pending = self._pending(self.teacher_user)
        self.assertNotIn(unreadable.id, self._ids([pending['now'] or {'activity_id': False}] + pending['todo']
                                                 + pending['waiting'] + pending['upcoming']))

    def test_more_than_five_come_whole(self):
        """The screen shows five and "Mostra'n més": the server sends the whole queue."""
        tasks = [self._task(self.call, self.erasmus_user, days=day, summary=f'Task {day}') for day in range(8)]
        pending = self._pending(self.erasmus_user)
        self.assertEqual(len(pending['todo']), 7)
        self.assertEqual(set(self._ids(pending['todo'])) | {pending['now']['activity_id']}, {task.id for task in tasks})

    def test_independent_obligations_keep_their_own_row(self):
        insurance = self._task(self.call, self.erasmus_user, days=-1, summary='Insurance incident')
        document = self._task(self.call, self.erasmus_user, days=0, summary='Validate the document')
        insurance.action_feedback(feedback='Solved')
        pending = self._pending(self.erasmus_user)
        self.assertEqual(pending['now']['activity_id'], document.id)
        self.assertEqual(pending['now']['title'], 'Validate the document')

    def test_call_steps_waiting_for_others(self):
        """The call's path (#1000): the call's row says who it waits for, for the team; whoever is not
        in it has no process rows (#1056)."""
        self.call.write({'state': 'published', 'date_close': self.call._ems_now() + timedelta(days=5)})
        row, = self._pending(self.erasmus_user)['rows']
        self.assertEqual((row['res_model'], row['res_id'], row['turn'], row['waiting_for']),
                         ('ems.erasmus.call', self.call.id, 'waiting', 'the closing date'))
        self.assertEqual(self._pending(self.hos_user)['rows'], [])

    def test_pending_keeps_no_data_of_its_own(self):
        """Computed when the screen opens, from the tasks and the steps: no table of copied tasks."""
        self.assertTrue(self.env['ems.erasmus.pending']._abstract)
        self.assertFalse(table_exists(self.env.cr, 'ems_erasmus_pending'))

    # Postpone (Ajorna) and bring back (Recupera)

    def test_other_apps_activities_are_untouched(self):
        """mail.activity is every app's: a task of another area is not postponed here, and its
        own snooze (#727) and done work as before, with the new fields left empty."""
        other = self.student.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=self.erasmus_user.id, summary='Not Erasmus',
            date_deadline=self._today())
        with self.assertRaises(UserError):
            other.with_user(self.erasmus_user).action_ems_postpone(str(self._today() + timedelta(days=2)), 'No')
        other.with_user(self.erasmus_user).action_ems_snooze(3)
        self.assertEqual(other.date_deadline, self._today() + timedelta(days=3))
        self.assertFalse(other.ems_postponed_until or other.ems_postponed_reason)
        other.with_user(self.erasmus_user).action_feedback(feedback='Done')
        self.assertFalse(other.exists())


    def test_postpone_moves_the_task_to_waiting_until_its_date(self):
        task = self._task(self.call, self.erasmus_user, days=-1, summary='Organise the housing')
        until = self._today() + timedelta(days=4)
        task.with_user(self.erasmus_user).action_ems_postpone(str(until), 'The host company answers on Friday')
        self.assertEqual((task.date_deadline, task.ems_postponed_until), (until, until))
        pending = self._pending(self.erasmus_user)
        self.assertFalse(pending['now'])
        item = next(item for item in pending['waiting'] if item['activity_id'] == task.id)
        self.assertEqual(item['postponed_until'], str(until))
        self.assertEqual(item['postpone_reason'], 'The host company answers on Friday')
        self.assertIn('The host company answers on Friday', self.call.message_ids[0].body,
                      "The reason stays in the record's history.")

    def test_a_postponed_task_comes_back_on_its_date(self):
        task = self._task(self.call, self.erasmus_user, summary='Organise the housing')
        task.with_user(self.erasmus_user).action_ems_postpone(str(self._today() + timedelta(days=2)), 'Waiting')
        shift_ems_clock(self, hour=10.0)
        task.date_deadline = self._today()  # the day it was postponed to has come
        self.assertEqual(self._pending(self.erasmus_user)['now']['activity_id'], task.id)

    def test_recover_brings_it_back_now(self):
        task = self._task(self.call, self.erasmus_user, summary='Organise the housing')
        task.with_user(self.erasmus_user).action_ems_postpone(str(self._today() + timedelta(days=7)), 'Waiting')
        task.with_user(self.erasmus_user).action_ems_recover()
        self.assertEqual(task.date_deadline, self._today())
        self.assertFalse(task.ems_postponed_reason or task.ems_postponed_until)
        self.assertEqual(self._pending(self.erasmus_user)['now']['activity_id'], task.id)

    def test_postpone_needs_a_future_date_and_a_reason(self):
        task = self._task(self.call, self.erasmus_user)
        own = task.with_user(self.erasmus_user)
        with self.assertRaises(UserError):
            own.action_ems_postpone(str(self._today()), 'Today is not later')
        with self.assertRaises(UserError):
            own.action_ems_postpone(str(self._today() + timedelta(days=1)), '   ')

    def test_only_its_owner_or_the_team_postpones_a_task(self):
        task = self._task(self.call, self.secretary_user)
        with self.assertRaises(AccessError):
            task.with_user(self.hos_user).action_ems_postpone(str(self._today() + timedelta(days=1)), 'Not mine')
        task.with_user(self.secretary_user).action_ems_postpone(str(self._today() + timedelta(days=1)), 'Mine')
        task.with_user(self.erasmus_user).action_ems_recover()
        self.assertFalse(task.ems_postponed_reason)

    # A role with nothing to do yet

    def test_evaluator_before_the_interview_sees_what_comes(self):
        """An interview cannot be scored before it starts (#969): its task is coming, not to do."""
        application = self._admitted()
        start = self.call._ems_now() + timedelta(days=3)
        application.interview_date = start
        interview = self.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': self.evaluator_1.id})
        pending = self._pending(self.evaluator_1)
        self.assertFalse(pending['now'])
        self.assertEqual(pending['todo'], [])
        self.assertEqual([(item['res_model'], item['res_id']) for item in pending['upcoming']],
                         [('ems.erasmus.interview', interview.id)])
        self.assertEqual(pending['upcoming'][0]['available_from'], fields.Datetime.to_string(interview.interview_date))
        self.assertTrue(pending['upcoming'][0]['date'])

    def test_upcoming_only_when_there_is_nothing_to_do(self):
        """The rule "do not overwhelm": what comes is shown only to whoever has nothing to do now."""
        application = self._admitted()
        application.interview_date = self.call._ems_now() + timedelta(days=3)
        self.env['ems.erasmus.interview'].create({'application_id': application.id, 'evaluator_id': self.evaluator_1.id})
        # Another interview, started: something to do now.
        other = self._admitted(self.student.copy({'name': 'Second Erasmus Student', 'student_id': next_student_id()}))
        other.interview_date = self.call._ems_now() - timedelta(hours=1)
        started = self.env['ems.erasmus.interview'].create({'application_id': other.id, 'evaluator_id': self.evaluator_1.id})
        pending = self._pending(self.evaluator_1)
        self.assertEqual((pending['now']['res_model'], pending['now']['res_id']), (started._name, started.id))
        self.assertEqual(pending['upcoming'], [])

    def test_evaluator_once_the_interview_started_has_it_now(self):
        application = self._admitted()
        application.interview_date = self.call._ems_now() - timedelta(hours=1)
        interview = self.env['ems.erasmus.interview'].create({
            'application_id': application.id, 'evaluator_id': self.evaluator_1.id})
        pending = self._pending(self.evaluator_1)
        self.assertEqual((pending['now']['res_model'], pending['now']['res_id']), ('ems.erasmus.interview', interview.id))
        self.assertEqual(pending['upcoming'], [])

    # Only for the team: recent activity
    def test_recent_activity_leaves_out_the_path_sync(self):
        """A step's task closed by the call's path (the hourly sync, as OdooBot: the step changed
        or ended) is not work somebody finished; one marked done by a person is."""
        activity_type = self.env.ref('ems.mail_activity_erasmus_call_step')
        self.call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self.env['ems.erasmus.call']._cron_call_path()
        synced = self.call.activity_ids.filtered(lambda task: task.activity_type_id == activity_type)
        self.assertTrue(synced, "Closed: admitting the applications is the team's to take.")
        self.call.name = 'Renamed call'  # the step's task name changes: the sync closes the old ones
        self.env['ems.erasmus.call']._cron_call_path()
        self.assertFalse(synced.exists())
        mine = self._task(self.call, self.erasmus_user, summary='Check the bases')
        mine.with_user(self.erasmus_user).action_feedback()
        done = [item['body'] for item in self._pending(self.erasmus_user)['recent']
                if item['res_id'] == self.call.id and item['body'].startswith('Done: ')]
        self.assertEqual(done, ['Done: Check the bases'])

    def test_recent_activity_reads_as_a_line(self):
        """What was done, on which record, who and when: a team's task marked done is one line
        "Done: <step>", without the raw history text."""
        technician = create_role_user(self, 'erasmus', 'test_pending_technician')
        self._team_task(self.erasmus_user | technician, f'Erasmus+: {self.call.display_name}: Admission list'
                        ).with_user(self.erasmus_user).action_feedback()
        self.call.message_post(body=Markup('<p>: ' + 'word ' * 60 + '</p>'))
        recent = self._pending(self.erasmus_user)['recent']
        done = [item for item in recent if item['body'] == 'Done: Admission list' and item['res_id'] == self.call.id]
        self.assertEqual(len(done), 1)
        self.assertEqual((done[0]['subtitle'], done[0]['author']), (self.call.display_name, self.erasmus_user.name))
        long_line = next(item['body'] for item in recent if item['body'].startswith('word'))
        self.assertTrue(long_line.endswith('word…'))
        self.assertLessEqual(len(long_line), 160)


    def test_recent_activity_only_for_the_team(self):
        self.call.message_post(body='Bases checked by the coordinator')
        recent = self._pending(self.erasmus_user)['recent']
        self.assertTrue(any('Bases checked by the coordinator' in item['body'] for item in recent))
        self.assertLessEqual(len(recent), 30)
        self.assertEqual(self._pending(self.secretary_user)['recent'], [])
        self.assertEqual(self._pending(self.teacher_user)['joint_review'], [])


@tagged('post_install', '-at_install')
class TestErasmusPendingJointReview(ErasmusPendingMixin, ErasmusMobilityCase):
    """"Revisió conjunta": the mobilities' documents not valid yet, by type, with one reminder to
    the whole batch."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The panel lists every mobility in preparation: the database's own (e.g. test cases somebody
        # is trying by hand) are left out.
        cls.env.cr.execute("UPDATE ems_erasmus_mobility SET state = 'cancelled' WHERE state = 'preparing'")
        cls.env.invalidate_all()

    def _preparing(self):
        first, second = self._accepted()
        self._destinations(2)
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        return first, second

    def test_documents_to_review_grouped_by_type(self):
        first, second = self._preparing()
        lines = (first | second).document_ids.filtered(
            lambda line: line.stage == 'preparation' and not line.confidential and line.review_state != 'valid')
        review = {group['name']: group for group in self._pending(self.erasmus_user)['joint_review']}
        self.assertEqual(set(review), set(lines.mapped('name')))
        name = lines[:1].name
        self.assertEqual(review[name]['count'], len(lines.filtered(lambda line: line.name == name)))
        self.assertEqual(set(review[name]['mobility_ids']), {first.id, second.id})

    def test_confidential_and_valid_documents_are_left_out(self):
        first, second = self._preparing()
        lines = (first | second).document_ids.filtered(lambda line: line.stage == 'preparation')
        confidential = lines.filtered('confidential')
        valid = (lines - confidential).filtered(lambda line: line.handled_by != 'team' and line._ems_is_open())[:1]
        valid_name = valid.name
        same_type = (lines - confidential).filtered(lambda line: line.name == valid_name)
        for line in same_type:
            line.mobility_id._ems_portal_upload({line.call_document_id.id: [('valid.pdf', PDF)]})
        same_type.sudo().write({'review_state': 'valid'})
        names = {group['name'] for group in self._pending(self.erasmus_user)['joint_review']}
        self.assertNotIn(valid_name, names)
        self.assertFalse(names & set(confidential.mapped('name')))

    def test_one_reminder_to_the_whole_batch(self):
        first, second = self._preparing()
        name = first._ems_documents_to_correct().filtered(lambda line: not line.confidential)[:1].name
        self.assertIn(name, second._ems_documents_to_correct().mapped('name'))
        before = len(self._mails(first)), len(self._mails(second))
        reminded = self.env['ems.erasmus.pending'].with_user(self.erasmus_user).action_remind_documents(name)
        self.assertEqual(reminded, 2)
        self.assertEqual((len(self._mails(first)), len(self._mails(second))), (before[0] + 1, before[1] + 1),
                         "One email to each participant of the batch.")

    def test_reminder_only_by_the_team(self):
        first, _second = self._preparing()
        name = first._ems_documents_to_correct().filtered(lambda line: not line.confidential)[:1].name
        with self.assertRaises(AccessError):
            self.env['ems.erasmus.pending'].with_user(self.secretary_user).action_remind_documents(name)


@tagged('post_install', '-at_install')
class TestErasmusPendingForms(ErasmusPendingMixin, ErasmusStaffMobilityCase):
    """"Continua" opens the form of the user's own menu: one's own staff application and a staff
    call read as a teacher in the forms of "My participation"; the team's records in the default
    ones (the team's)."""

    def setUp(self):
        super().setUp()
        self.env['mail.activity'].search([('res_model', 'in', self.env['ems.erasmus.pending']._ems_models())]).unlink()

    def _item(self, user, task):
        pending = self._pending(user)
        return next(item for item in [pending['now']] + pending['todo'] if item and item['activity_id'] == task.id)

    def test_a_teacher_continues_in_the_forms_of_my_participation(self):
        teacher = self.staff_users[0]
        action = self.env(user=teacher)['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()
        application = self.env['ems.erasmus.application'].browse(
            action.get('res_id') or action['context']['default_application_id'])
        on_call = self._task(self.staff_call, teacher, summary='Read the bases')
        on_application = self._task(application, teacher, summary='Fill in the form')
        self.assertEqual(self._item(teacher, on_call)['view_id'], self.env.ref('ems.view_erasmus_call_staff_form').id)
        self.assertEqual(self._item(teacher, on_application)['view_id'],
                         self.env.ref('ems.view_erasmus_application_staff_form').id)

    def test_the_team_continues_in_its_own_forms(self):
        task = self._task(self.staff_call, self.erasmus_user, summary='Check the places')
        self.assertFalse(self._item(self.erasmus_user, task)['view_id'])


@tagged('post_install', '-at_install')
class TestErasmusPendingScores(ErasmusPendingMixin, ErasmusScoringCase):
    """Issue #1054: a score belongs to its evaluator, in one row per call and person instead of one
    per interview."""

    def setUp(self):
        super().setUp()
        shift_ems_clock(self)
        self._without_the_databases_own()
        self.technicians = create_role_user(self, 'erasmus', 'test_pending_scorer_1', name='Anna Scorer') | \
            create_role_user(self, 'erasmus', 'test_pending_scorer_2', name='Berta Scorer')

    def _interviews(self, evaluators, count, call=None, hours=-1):
        """`count` applicants of `call`, interviewed by each of `evaluators`, `hours` from now."""
        call = call or self.call
        applications = self.env['ems.erasmus.application']
        for partner in self.env['res.partner'].create([{
                'name': f'Interviewed {index}', 'contact_type': 'student', 'student_id': next_student_id(),
                'main_group_id': self.group.id, 'birth_date': '2000-01-01'} for index in range(count)]):
            applications |= applications._ems_portal_get_or_create(call, partner)
        applications.interview_date = call._ems_now() + timedelta(hours=hours)
        return self.env['ems.erasmus.interview'].create([
            {'application_id': application.id, 'evaluator_id': user.id}
            for application in applications for user in evaluators])

    def _rows(self, user):
        """Every row of the user's screen: ([own and the team's], [waiting])."""
        pending = self._pending(user)
        return [item for item in [pending['now']] + pending['todo'] if item], pending['waiting']

    def test_the_scores_of_other_members_wait_one_row_per_person(self):
        interviews = self._interviews(self.technicians, 9)
        todo, waiting = self._rows(self.erasmus_user)
        self.assertEqual(todo, [], "A score is its evaluator's, never the rest of the team's.")
        rows = [item for item in waiting if item['res_model'] == interviews._name]
        self.assertEqual([item['title'] for item in rows],
                         ['Waiting for Anna Scorer: 9 interviews', 'Waiting for Berta Scorer: 9 interviews'])
        for item, user in zip(rows, self.technicians.sorted('name')):
            own = interviews.filtered(lambda interview: interview.evaluator_id == user)
            self.assertEqual(set(item['res_ids']), set(own.ids))
            self.assertEqual(set(item['activity_ids']), set(own.activity_ids.ids))
            self.assertEqual((item['subtitle'], item['date']), (self.call.display_name, str(self._today())))

    def test_an_outside_evaluator_waits_by_name_too(self):
        self._interviews(self.evaluator_1, 1)
        _todo, waiting = self._rows(self.erasmus_user)
        self.assertEqual([item['title'] for item in waiting if item['res_model'] == 'ems.erasmus.interview'],
                         [f'Waiting for {self.evaluator_1.name}: 1 interview'])

    def test_ones_own_scores_are_one_row_with_what_is_left(self):
        interviews = self._interviews(self.evaluator_1, 5)
        todo, waiting = self._rows(self.evaluator_1)
        self.assertEqual(([item['title'] for item in todo], waiting), (['Score interviews: 5'], []))
        self.assertEqual(set(todo[0]['res_ids']), set(interviews.ids))
        score_interview(interviews[0].with_user(self.evaluator_1), 3, 3)
        todo, _waiting = self._rows(self.evaluator_1)
        self.assertEqual([item['title'] for item in todo], ['Score interviews: 4'])
        self.assertEqual(set(todo[0]['res_ids']), set(interviews[1:].ids))

    def test_the_last_one_left_keeps_its_own_name(self):
        interview = self._interviews(self.evaluator_1, 1)
        todo, _waiting = self._rows(self.evaluator_1)
        self.assertEqual([(item['res_id'], item['title']) for item in todo], [(interview.id, interview.activity_ids.summary)])

    def test_two_calls_are_two_rows(self):
        second = self.call.copy({'name': 'Second scored call'})
        second.write({'date_open': self.call._ems_now() - timedelta(days=1),
                      'date_close': self.call._ems_now() + timedelta(days=5)})
        second.action_publish()
        self._interviews(self.evaluator_1, 2)
        self._interviews(self.evaluator_1, 3, call=second)
        todo, _waiting = self._rows(self.evaluator_1)
        self.assertEqual({(item['subtitle'], item['title']) for item in todo},
                         {(self.call.display_name, 'Score interviews: 2'), (second.display_name, 'Score interviews: 3')})

    def test_an_interview_not_started_is_not_to_do_for_being_grouped(self):
        coming = self._interviews(self.evaluator_1, 3, hours=48)
        pending = self._pending(self.evaluator_1)
        self.assertFalse(pending['now'] or pending['todo'])
        self.assertEqual([item['title'] for item in pending['upcoming']], ['Score interviews: 3'])
        self.assertEqual(pending['upcoming'][0]['available_from'], fields.Datetime.to_string(coming[0].interview_date))
        started = self._interviews(self.evaluator_1, 2)
        pending = self._pending(self.evaluator_1)
        self.assertEqual(pending['now']['title'], 'Score interviews: 2')
        self.assertEqual(set(pending['now']['res_ids']), set(started.ids))
        # For the team, all of them wait for the evaluator.
        _todo, waiting = self._rows(self.erasmus_user)
        self.assertIn(f'Waiting for {self.evaluator_1.name}: 5 interviews', [item['title'] for item in waiting])

    def test_only_the_scores_are_grouped(self):
        """A path's step another member holds is still the team's to do, and a task added by hand on
        an interview is not a score."""
        interviews = self._interviews(self.technicians[0], 2)
        step = self._task(self.call, self.technicians[0], summary='Admission list')
        by_hand = self._task(interviews[0], self.technicians[0], summary='Book the room')
        by_hand.automated = False
        todo, _waiting = self._rows(self.erasmus_user)
        self.assertEqual(set(self._ids(todo)), {step.id, by_hand.id})

    def test_postponing_a_grouped_row_moves_all_its_tasks(self):
        tasks = self._interviews(self.evaluator_1, 3).activity_ids
        todo, _waiting = self._rows(self.evaluator_1)
        until = self._today() + timedelta(days=2)
        self.env['mail.activity'].browse(todo[0]['activity_ids']).with_user(self.evaluator_1).action_ems_postpone(
            str(until), 'Room taken')
        todo, waiting = self._rows(self.evaluator_1)
        self.assertEqual((todo, [(item['title'], item['postponed_until'], item['postpone_reason']) for item in waiting]),
                         ([], [('Score interviews: 3', str(until), 'Room taken')]))
        self.assertEqual(set(waiting[0]['activity_ids']), set(tasks.ids))
        self.env['mail.activity'].browse(waiting[0]['activity_ids']).with_user(self.evaluator_1).action_ems_recover()
        todo, waiting = self._rows(self.evaluator_1)
        self.assertEqual(([item['title'] for item in todo], waiting), (['Score interviews: 3'], []))

    def test_no_query_per_task_or_person(self):
        def queries():
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self._pending(self.erasmus_user)
            return self.env.cr.sql_log_count - before

        self._interviews(self.technicians[0], 2)
        queries()  # warm: the user's groups and the views' ids are cached
        few = queries()
        self._interviews(self.technicians | self.evaluator_1 | self.evaluator_2, 8)
        queries()
        self.assertLessEqual(queries(), few)


@tagged('post_install', '-at_install')
class TestErasmusPendingPanel(ErasmusPendingMixin, ErasmusStaffCase):
    """Issue #1054: the panel's plans to rate, one row per member under the call's own (#1056)."""

    def setUp(self):
        super().setUp()
        shift_ems_clock(self)
        self.staff_call.sudo().committee_asked = False  # its reminder: test_erasmus_committee
        self.staff_call.panel_ids.filtered(lambda member: member.user_id == self.staff_users[2]).unlink()
        for index in (0, 1):
            self._admitted(index)
        self.staff_call.date_close = fields.Datetime.now() - timedelta(minutes=5)
        self.staff_call.action_close()
        self._publish('admission')
        self.staff_call.with_user(self.erasmus_user).action_send_to_panel()
        self.ratings = self.staff_call.application_ids.plan_rating_ids
        self.env['mail.activity'].search([
            ('res_model', 'in', self.env['ems.erasmus.pending']._ems_models()),
            ('id', 'not in', self.ratings.activity_ids.ids)]).unlink()

    def _of_the_call(self):
        """(titles of the plan rows, what the call's own row says and who it waits for) for the
        coordinator."""
        pending = self._pending(self.erasmus_user)
        row = next(row for row in pending['rows'] if row['res_id'] == self.staff_call.id)
        return (sorted(item['title'] for item in pending['waiting'] if item['res_model'] == self.ratings._name),
                (row['title'], row['waiting_for']))

    def test_the_call_waits_for_the_panel_and_each_member_has_a_row(self):
        self.assertEqual(self._of_the_call(), (sorted(
            f'Waiting for {user.name}: 2 plans' for user in (self.hos_user, self.panel_teacher)),
            ('Panel ratings: 0 of 4', 'the panel')))

    def test_ones_own_plans(self):
        pending = self._pending(self.panel_teacher)
        self.assertEqual((pending['now']['title'], pending['todo']), ('Rate mobility plans: 2', []))
