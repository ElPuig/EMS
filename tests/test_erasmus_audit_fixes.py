from odoo.exceptions import AccessError
from odoo.tests.common import tagged

from .common import create_role_user
from .test_erasmus import PDF
from .test_erasmus_integration import ErasmusGroupRecordsCase
from .test_erasmus_mobility import ErasmusMobilityCase, ErasmusStaffMobilityCase
from .test_erasmus_records import ErasmusRecordsCase


@tagged('post_install', '-at_install')
class TestErasmusStaffFormFiles(ErasmusStaffMobilityCase):
    """Issue #1071 - a staff form takes, and then deletes, only the files uploaded in it."""

    def test_a_form_never_takes_a_file_the_user_only_reads(self):
        env = self.env(user=self.staff_users[0])
        apply = env['ems.erasmus.call'].browse(self.staff_call.id).action_staff_apply()
        application = env[apply['res_model']].browse(apply['res_id']).application_id
        line = application.document_ids.filtered(lambda line: line.call_document_id == self.id_document)
        others = self.env['ir.attachment'].create({'name': 'rules.pdf', 'raw': PDF, 'public': True})
        filed = env['ir.attachment'].sudo().create({
            'name': 'mine.pdf', 'raw': PDF, 'res_model': 'res.partner', 'res_id': self.staff_users[0].partner_id.id})
        forms = [('ems.erasmus.staff.document.wizard', {'line_id': line.id}),
                 ('ems.erasmus.staff.claim.wizard', {'application_id': application.id, 'description': 'Test'})]
        for model, values in forms:
            for attachment in (others, filed):
                form = env[model].create({**values, 'attachment_ids': [(6, 0, attachment.ids)]})
                with self.subTest(model=model, file=attachment.name), self.assertRaises(AccessError):
                    form.action_confirm()
        self.assertTrue(others.exists() and filed.exists())
        self.assertFalse(line.attachment_ids)


@tagged('post_install', '-at_install')
class TestErasmusGroupDocumentLimits(ErasmusGroupRecordsCase):
    """Issue #1071 - what a group mobility's teachers change of its documents."""

    def setUp(self):
        super().setUp()
        self._approved()
        self.student = self._student()
        self.line = self._line(self.student.document_ids, 'Europass mobility document')

    def test_a_document_never_changes_owner(self):
        other = self.mobility.participant_ids.filtered(lambda participant: participant.role == 'student')[1]
        confidential = self.student.document_ids.filtered('confidential')[:1].call_document_id
        for user in (self.leader_user, self.coordinator_user):
            for vals in ({'group_participant_id': other.id}, {'group_mobility_id': False}, {'mobility_id': False},
                         {'call_document_id': confidential.id}, {'confidential': True},
                         {'correction_requested': True}):
                with self.subTest(user=user.login, vals=vals), self.assertRaises(AccessError):
                    self.line.with_user(user).write(vals)

    def test_the_leader_still_uploads_and_reviews(self):
        line = self.line.with_user(self.leader_user)
        upload = self.env['ir.attachment'].with_user(self.leader_user).create({'name': 'stay.pdf', 'raw': PDF})
        line.write({'attachment_ids': [(4, upload.id)], 'review_comment': 'Sign it'})
        line.action_mark_needs_change()
        self.assertEqual((line.attachment_ids, line.review_state), (upload, 'needs_change'))

    def test_a_file_is_only_linked_by_who_can_read_it(self):
        health = self._upload(self.student.document_ids.filtered('confidential')[:1]).attachment_ids
        unsaved = self.env['ir.attachment'].with_user(self.coordinator_user).create({'name': 'draft.pdf', 'raw': PDF})
        for attachment in (health, unsaved):
            for command in ((4, attachment.id), (6, 0, attachment.ids)):
                for name in ('attachment_ids', 'prepared_attachment_ids'):
                    with self.subTest(file=attachment.name, command=command, field=name), \
                            self.assertRaises(AccessError):
                        self.line.with_user(self.leader_user).write({name: [command]})
        with self.assertRaises(AccessError):
            self.mobility.with_user(self.leader_user).write({'eu_survey_attachment_ids': [(4, health.id)]})
        with self.assertRaises(AccessError):
            self.env['ems.erasmus.group.log'].with_user(self.leader_user).create({
                'group_mobility_id': self.mobility.id, 'name': 'Test', 'attachment_ids': [(6, 0, health.ids)]})


@tagged('post_install', '-at_install')
class TestErasmusInitialState(ErasmusRecordsCase):
    """Issue #1071 - a record starts in its initial state, whatever defaults the client brings."""

    def test_a_default_never_sets_the_state(self):
        secretary = create_role_user(self, 'secretary', 'test_audit_secretary')
        values = {'project_id': self.project.id, 'concept': 'Test expense', 'amount': 50}
        Expense = self.env['ems.erasmus.expense'].with_user(secretary)
        self.assertNotEqual(Expense.create(values).state, 'paid')
        forged = Expense.with_context(default_state='paid')
        for vals in (values, {**values, 'state': 'paid'}):
            with self.assertRaises(AccessError):
                forged.create(vals)
        self.env['ir.default'].with_user(secretary).set('ems.erasmus.expense', 'state', 'paid', user_id=True)
        with self.assertRaises(AccessError):
            Expense.create(values)


@tagged('post_install', '-at_install')
class TestErasmusDestinationPlaces(ErasmusMobilityCase):
    """Issue #1071 - fewer places at the destinations than students."""

    def _step(self):
        self.env.invalidate_all()
        steps, current = self.call.with_context(lang='en_US')._ems_current_steps()[self.call]
        return next(step for step in steps if step['key'] == 'destinations'), current

    def test_one_destination_is_never_assigned_beyond_its_places(self):
        first, second = self._accepted()
        destination = self._destinations(1)
        step, _current = self._step()
        self.assertIn("1 place short", step['text'], "Said before opening it.")
        self.call.with_user(self.erasmus_user).action_open_destination_choice()
        self.assertEqual((first.state, second.state), ('preparing', 'choosing'), "By rank.")
        self.assertEqual(destination.free_places, 0)
        step, current = self._step()
        self.assertEqual((step['state'], current['key'], step['count_text']),
                         ('now', 'destinations', "1 without a place"))
        self.assertEqual(self.call.card_group, 'active')

        destination.with_user(self.erasmus_user).places = 2
        self.assertEqual((second.state, second.destination_id), ('preparing', destination), "It goes on by itself.")
        step, current = self._step()
        self.assertEqual((step['state'], current), ('done', None))
        self.assertEqual(self.call.card_group, 'finished')

    def test_no_turn_with_nothing_to_choose(self):
        first, second = self._accepted()
        cyprus, germany = self._destinations(1, 0)
        self.call.action_open_destination_choice()
        first.action_choose_destination(cyprus)
        self.assertFalse(second.turn_deadline)
        self.assertFalse(second.free_choice)
        self.assertEqual(self._step()[0]['state'], 'now')
        germany.places = 1
        self.assertTrue(second.turn_deadline)
        self.assertEqual(self._step()[0]['state'], 'done', "Everyone has a place to choose.")

    def test_who_fits_nowhere_does_not_stop_the_next_one(self):
        first, second = self._accepted()
        cyprus, germany = self._destinations(1, 1)
        (cyprus | germany).level_ids = self.other_level
        second.sudo().level_id = self.other_level
        self.call.action_open_destination_choice()
        self.assertFalse(first.turn_deadline)
        self.assertTrue(second.turn_deadline)
        self.assertEqual(self.call._ems_without_destination(), first)

    def test_an_open_destination_is_left_for_who_has_no_other(self):
        first, second = self._accepted()
        everyone, _limited = self._destinations(1, 1)
        _limited.level_ids = first.level_id
        second.sudo().level_id = self.other_level
        self.assertFalse(self.call._ems_without_destination())
        everyone.places = 0
        self.assertEqual(self.call._ems_without_destination(), second)
