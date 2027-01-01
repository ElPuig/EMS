import json
from datetime import date, datetime, time
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo.exceptions import AccessDenied, AccessError
from odoo.tests.common import HttpCase, TransactionCase, tagged

from odoo.addons.ems.models.contacts.former_student import FORMER_STUDENT_GROUP

from .common import create_level_study_group, create_role_user, mock_outgoing_email, next_student_id

PAGE = '/my/calificaciones/historial'


def setup_former_students(cls, prefix):
    """A group with one graded subject per evaluation (1st: final, 2nd: still open), an adult student
    and a minor with a family that has portal access."""
    mock_outgoing_email(cls)
    cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
    cls.env.company.google_ws_domain = 'centre.example.com'
    cls.course = cls.env['ems.course'].create({'start': 2098, 'end': 2099})
    cls.env.company.current_course_id = cls.course
    cls.level, cls.study, cls.group = create_level_study_group(cls, prefix)
    cls.subject = cls.env['ems.subject'].create({
        'code': f'{prefix}SUB', 'acronym': prefix, 'name': f'{prefix} Databases', 'study_ids': [(4, cls.study.id)]})
    cls.outcome = cls.env['ems.outcome'].create({
        'code': f'{prefix}SUB_01RA', 'acronym': 'RA1', 'name': 'Designs a model', 'subject_id': cls.subject.id})
    cls.env['ems.planning'].create({
        'study_id': cls.study.id, 'subject_id': cls.subject.id, 'internal_ponderation': 100.0, 'external_ponderation': 0.0,
        'planning_outcome_ids': [(0, 0, {'outcome_id': cls.outcome.id, 'ponderation': 100.0})]})
    Partner = cls.env['res.partner']
    cls.adult = Partner.create({
        'name': f'{prefix} Adult', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
        'email': f'{prefix.lower()}.adult@example.com', 'student_email': f'{prefix.lower()}.adult@centre.example.com',
        'birth_date': date.today() - relativedelta(years=20), 'lang': 'en_US'})
    cls.minor = Partner.create({
        'name': f'{prefix} Minor', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id,
        'email': f'{prefix.lower()}.minor@example.com', 'birth_date': date.today() - relativedelta(years=15), 'lang': 'en_US'})
    cls.family = Partner.create({
        'name': f'{prefix} Family', 'contact_type': 'family', 'email': f'{prefix.lower()}.family@example.com', 'lang': 'en_US'})
    cls.env['res.partner.relation'].create({
        'left_partner_id': cls.family.id, 'type_id': cls.env.ref('ems.relation_type_father').id, 'right_partner_id': cls.minor.id})
    cls.adult_user, cls.family_user = cls.env['res.users'].with_context(no_reset_password=True).create([{
        'name': partner.name, 'login': partner.email, 'password': partner.email, 'partner_id': partner.id,
        'lang': 'en_US', 'groups_id': [(6, 0, [cls.env.ref('base.group_portal').id])],
    } for partner in (cls.adult, cls.family)])
    for student in (cls.adult, cls.minor):
        cls.env['ems.enrollment'].create({'student_id': student.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
    cls.first = grade_round(cls, '1', {cls.adult: 4, cls.minor: 3}, 'final')
    cls.second = grade_round(cls, '2', {cls.adult: 9, cls.minor: 8}, 'open')


def grade_round(cls, round_key, scores, state):
    session = cls.env['ems.grade_subject'].create({
        'group_id': cls.group.id, 'subject_id': cls.subject.id, 'round': round_key})
    session.fill_students()
    for student, score in scores.items():
        session.grade_outcome_line_ids.filtered(lambda line: line.student_id == student).write(
            {'score': score, 'is_scored': True})
    session.evaluation_id.state = state
    return session


def leave(student, kind='withdrawal'):
    return student._ems_register_exit(kind, date.today(), 'Moves away')


def shown(student):
    """{round: score} of what the student's page shows of the course just left."""
    return {grade_round['round']: [subject['score'] for subject in grade_round['subjects']]
            for course in student._ems_former_grade_courses() for grade_round in course['rounds']}


@tagged('post_install', '-at_install')
class TestFormerStudentPortal(TransactionCase):
    """Issue #1102: who keeps access to their grades after leaving, with which account, and which
    grades. See docs/en/developers/contacts/former_student_access.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_former_students(cls, 'FSP')

    def _group(self):
        return self.env.ref(FORMER_STUDENT_GROUP)

    def _wizard(self, student, mode, user=None):
        Wizard = self.env['ems.portal.access.wizard']
        if user:
            Wizard = Wizard.with_user(user)
        wizard = Wizard.with_context(active_ids=student.ids).create({'mode': mode})
        wizard.line_ids = [(5, 0, 0)] + wizard._build_lines(student, mode)
        return wizard

    # --- who and with which account ---

    def test_every_exit_gives_access_and_keeps_the_contact_archived(self):
        summary = leave(self.adult)
        self.assertEqual((summary['former'], summary['issues']), (1, []))
        self.assertFalse(self.adult.active)
        self.assertTrue(self.adult_user.active)
        self.assertEqual(self.adult_user.login, 'fsp.adult@example.com')
        self.assertIn(self._group(), self.adult_user.groups_id)
        leave(self.minor, kind='expulsion')
        user = self.minor.with_context(active_test=False).user_ids
        self.assertTrue(user.active)
        self.assertEqual((self.minor.contact_type, self.minor.active), ('expelled', False))
        # Not among the current contacts, whatever its user does next.
        user.write({'login': 'fsp.other@example.com'})
        self.assertNotIn(self.minor, self.env['res.partner'].search([('name', 'like', 'FSP')]))

    def test_a_graduate_retired_by_the_transition(self):
        self.adult.write({'has_graduated': True, 'exit_type': 'graduation', 'exit_course_id': self.course.id})
        self.env['ems.student.year_record'].generate_for_students(self.adult, self.course)
        self.adult._ems_convert_to_ex_student()
        self.assertEqual(self.adult._ems_retire_graduate(), [])
        self.assertTrue(self.adult_user.active)
        self.assertFalse(self.adult.active)
        self.assertEqual(shown(self.adult), {'1': [4]})

    def test_without_a_personal_email_the_exit_says_it_and_goes_on(self):
        for email, reason in ((False, 'no personal email'), ('fsp.adult@centre.example.com', 'corporate')):
            with self.subTest(email=email), self.env.cr.savepoint() as savepoint:
                self.adult.with_context(portal_email_decision='keep').write({'email': email, 'portal_email_decision': 'keep'})
                wizard = self.env['ems.withdrawal_wizard'].with_context(active_ids=self.adult.ids).create({})
                self.assertIn(reason, wizard.line_ids.note)
                result = wizard.action_apply()
                self.assertEqual(result['params']['type'], 'warning')
                self.assertIn(reason, result['params']['message'])
                self.assertEqual(self.adult.contact_type, 'withdrawal')
                self.assertFalse(self.adult_user.active)
                self.adult_user.invalidate_recordset()
                savepoint.rollback()
                self.env.invalidate_all()

    def test_an_address_redirected_by_devel_sh_is_not_the_corporate_one(self):
        self.assertFalse(self.adult._ems_personal_login('somebody@centre.example.com'))
        self.assertEqual(self.adult._ems_personal_login('dev+mine_at_example.com@centre.example.com'),
                         'dev+mine_at_example.com@centre.example.com')

    def test_an_email_used_by_someone_else(self):
        self.minor.email = 'fsp.taken@example.com'
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Somebody', 'login': 'fsp.taken@example.com', 'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])]})
        self.assertIn('already uses', leave(self.minor)['issues'][0])
        self.assertFalse(self.minor.with_context(active_test=False).user_ids)

    def test_two_students_of_a_batch_with_the_same_email(self):
        self.minor.email = 'fsp.same@example.com'
        self.adult.write({'email': 'fsp.same@example.com', 'portal_email_decision': 'keep'})
        self.assertEqual(set((self.adult | self.minor)._ems_former_access_problems()), {self.adult.id, self.minor.id})

    def test_the_problems_of_a_batch_cost_the_same_queries(self):
        students = self.env['res.partner'].create([{
            'name': f'FSP Batch {number}', 'contact_type': 'student', 'student_id': next_student_id(),
            'email': f'fsp.batch{number}@example.com'} for number in range(20)])
        self.env.flush_all()
        self.env.invalidate_all()
        students[:1]._ems_former_access_problems()
        self.env.invalidate_all()
        with self.assertQueryCount(8):
            students._ems_former_access_problems()

    def test_the_corporate_google_account_does_not_open_it(self):
        google = self.env.ref('auth_oauth.provider_google')
        self.adult_user.write({'oauth_provider_id': google.id, 'oauth_uid': 'fsp-google'})
        validation = {'email': 'fsp.adult@centre.example.com', 'email_verified': True, 'user_id': 'fsp-google'}
        Users = self.env['res.users']
        self.assertEqual(Users._ems_student_for_google_signin(google.id, validation), self.adult_user)
        leave(self.adult)
        self.assertFalse(self.adult_user.oauth_uid)
        self.assertFalse(Users._ems_student_for_google_signin(google.id, validation))

    def test_changing_the_personal_email_moves_the_access(self):
        leave(self.adult)
        self.assertTrue(self.env['res.partner'].get_portal_email_question(self.adult.id, 'fsp.new@example.com'))
        self.adult.email = 'fsp.new@example.com'
        self.assertEqual((self.adult_user.login, self.adult_user.active), ('fsp.new@example.com', True))
        self.assertFalse(self.adult.active)

    def test_filling_in_the_missing_email_offers_the_access(self):
        self.minor.email = False
        leave(self.minor)
        self.assertTrue(self.env['res.partner'].get_portal_email_question(self.minor.id, 'fsp.late@example.com'))
        self.minor.write({'email': 'fsp.late@example.com', 'portal_email_decision': 'apply'})
        self.assertEqual(self.minor.with_context(active_test=False).user_ids.login, 'fsp.late@example.com')
        self.assertFalse(self.minor.active)

    # --- the family ---

    def test_the_family_of_a_minor_until_they_turn_18(self):
        leave(self.minor)
        self.assertTrue(self.family_user.active)
        self.assertIn(self._group(), self.family_user.groups_id)
        self.assertEqual(self.family._ems_portal_former_students(), self.minor)
        birthday = self.minor.birth_date + relativedelta(years=18)
        DatetimeUtils = type(self.env['ems.datetime_utils'])
        for day, expected in ((birthday - relativedelta(days=1), self.minor), (birthday, self.minor.browse())):
            self.env.invalidate_all()
            with patch.object(DatetimeUtils, 'get_local_today', return_value=day):
                self.assertEqual(self.family._ems_portal_former_students(), expected, day)
        # What the family answered while the student was a minor doesn't count, what they answer does.
        for answered, expected in ((birthday - relativedelta(days=1), self.minor.browse()), (birthday, self.minor)):
            authorization = self._authorize_sharing(self.minor)
            authorization.response_date = datetime.combine(answered, time(12))
            self.env.invalidate_all()
            with patch.object(DatetimeUtils, 'get_local_today', return_value=birthday):
                self.assertEqual(self.family._ems_portal_former_students(), expected, answered)

    def _authorize_sharing(self, student):
        template = self.env['ems.authorization.template'].create({
            'name': 'FSP Share', 'legal_text': '<p>Text</p>', 'auth_type': 'share'})
        return self.env['ems.authorization'].create({
            'partner_id': student.id, 'course_id': self.course.id, 'template_id': template.id, 'status': 'yes',
            'signed_document': 'UERG', 'signed_document_name': 'signed.pdf'})

    def test_the_family_of_an_adult_loses_it_without_authorization(self):
        self.minor.birth_date = date.today() - relativedelta(years=19)
        leave(self.minor)
        self.assertFalse(self.family_user.active)

    def test_a_family_with_another_child_here_keeps_its_portal(self):
        self.env['res.partner.relation'].create({
            'left_partner_id': self.family.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': self.adult.id})
        leave(self.minor)
        self.assertTrue(self.family_user.active)
        self.assertNotIn(self._group(), self.family_user.groups_id)
        self.assertEqual(self.family._ems_portal_former_students(), self.minor)
        # The other one leaves too, then a third child comes.
        leave(self.adult)
        self.assertIn(self._group(), self.family_user.groups_id)
        self.assertEqual(self.family._ems_portal_former_students(), self.minor)
        sibling = self.env['res.partner'].create({
            'name': 'FSP Sibling', 'contact_type': 'student', 'student_id': next_student_id()})
        self.env['res.partner.relation'].create({
            'left_partner_id': self.family.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': sibling.id})
        self.assertNotIn(self._group(), self.family_user.groups_id)

    # --- coming back ---

    def test_coming_back_gives_the_normal_portal_and_the_same_user(self):
        leave(self.adult)
        leave(self.minor)
        for student in (self.adult, self.minor):
            student._ems_convert_to_student()
            user = student.with_context(active_test=False).user_ids
            self.assertEqual(len(user), 1)
            self.assertTrue(student.active)
            self.assertFalse(student.former_portal_access)
            self.assertNotIn(self._group(), user.groups_id)
        self.assertNotIn(self._group(), self.family_user.groups_id)
        self.assertEqual(self.family._ems_portal_all_students(), self.minor)

    def test_an_offer_gives_the_normal_portal_until_it_is_closed(self):
        leave(self.adult)
        self.adult.write({'active': True, 'contact_type': 'applicant', 'exit_type': False, 'exit_course_id': False})
        self.assertNotIn(self._group(), self.adult_user.groups_id)
        self.adult._ems_return_to_ex_student()
        self.assertIn(self._group(), self.adult_user.groups_id)
        self.assertTrue(self.adult_user.active)

    def test_whoever_left_before_does_not_get_it_by_declining_an_offer(self):
        self.adult.write({'contact_type': 'applicant'})
        self.adult._ems_return_to_ex_student()
        self.assertFalse(self.adult.former_portal_access)
        self.assertFalse(self.adult_user.active)

    def test_the_account_is_not_given_to_whoever_came_back_before_it_was_sent(self):
        leave(self.minor)
        self.minor._ems_convert_to_student()
        user = self.minor.user_ids
        user.active = False
        self.minor._ems_grant_former_access()
        self.assertFalse(user.active)

    # --- which grades ---

    def test_unpublished_grades_appear_when_their_evaluation_is_published(self):
        leave(self.adult)
        self.assertEqual(shown(self.adult), {'1': [4]})
        self.second.evaluation_id.state = 'board'
        self.assertEqual(shown(self.adult), {'1': [4]})
        self.second.evaluation_id.state = 'published'
        self.assertEqual(shown(self.adult), {'1': [4], '2': [9]})
        self.second.evaluation_id.state = 'open'
        self.assertEqual(shown(self.adult), {'1': [4]})

    def test_the_transition_keeps_what_was_published_and_hides_the_rest_for_ever(self):
        leave(self.adult)
        (self.first | self.second).unlink()
        self.assertEqual(shown(self.adult), {'1': [4]})
        # The group is used again the next course: its new evaluations say nothing about this one.
        grade_round(self, '2', {}, 'published')
        self.assertEqual(shown(self.adult), {'1': [4]})

    def test_a_subject_not_graded_when_they_left_is_not_shown(self):
        self.second.grade_outcome_line_ids.write({'score': 0, 'is_scored': False})
        self.first.evaluation_id.state = 'open'
        self.first.grade_outcome_line_ids.write({'score': 0, 'is_scored': False})
        leave(self.adult)
        self.assertEqual(self.adult._ems_former_grade_courses(), [])

    def test_a_later_correction_shows_only_once_published(self):
        leave(self.adult)
        subject_record = self.adult.year_record_ids.subject_record_ids
        subject_record.outcome_record_ids.final_score = 10
        subject_record._recompute_from_outcomes()
        self.assertEqual(shown(self.adult), {'1': [4]})
        self.second.evaluation_id.state = 'published'
        self.assertEqual(shown(self.adult), {'1': [4], '2': [10]})

    def test_a_past_course_and_what_other_centres_graded(self):
        """A continuing student's record of a finished course shows; an external one never does."""
        past, external = self.env['ems.course'].create([{'start': 2096, 'end': 2097}, {'start': 2095, 'end': 2096}])
        vals = {'subject_name': 'Old subject', 'has_final': True, 'final_grade': 7, 'state': 'passed'}
        self.env['ems.student.year_record'].create([
            {'student_id': self.adult.id, 'course_id': past.id, 'subject_record_ids': [
                (0, 0, vals), (0, 0, dict(vals, subject_name='Hidden', grades_unpublished=True))]},
            {'student_id': self.adult.id, 'course_id': external.id, 'is_external': True,
             'subject_record_ids': [(0, 0, vals)]}])
        leave(self.adult)
        courses = self.adult._ems_former_grade_courses()
        self.assertEqual([course['name'] for course in courses], [self.course.name, past.name])
        self.assertEqual([subject['name'] for subject in courses[1]['rounds'][0]['subjects']], ['Old subject'])

    def test_a_convalidated_subject_shows_its_grade(self):
        leave(self.adult)
        record = self.adult.year_record_ids
        self.env['ems.student.year_record.subject'].create({
            'record_id': record.id, 'subject_name': 'Convalidated', 'is_convalidated': True, 'convalidation_grade': 8,
            'final_grade': 8, 'has_final': True, 'state': 'passed'})
        [entry] = self.adult._ems_former_grade_courses()[0]['rounds'][-1]['subjects']
        self.assertEqual((entry['status'], entry['score']), ('convalidated', 8))

    def test_undoing_the_withdrawal_drops_the_kept_evaluations(self):
        leave(self.adult)
        Evaluation = self.env['ems.student.year_record.evaluation']
        domain = [('subject_record_id.record_id.student_id', '=', self.adult.id)]
        self.assertEqual(Evaluation.search_count(domain), 2)
        self.adult.year_record_ids._ems_reopen_after_undone_withdrawal()
        self.assertFalse(Evaluation.search_count(domain))

    # --- who gives it by hand ---

    def _left_before(self):
        """As somebody who left this course before issue #1102."""
        leave(self.adult)
        self.adult.former_portal_access = False
        self.adult_user.active = False
        record = self.adult.year_record_ids
        record.subject_record_ids.evaluation_ids.unlink()
        record.subject_record_ids.grades_unpublished = False
        record.knows_publication = False
        self.assertFalse(self.adult._ems_former_grade_courses())

    def test_who_gives_and_takes_away_the_access(self):
        """The secretary's office and, for any former student, the Head of Studies, the Deputy (same
        group) and the Director: a former student has no tutor left to follow the hierarchy from."""
        for role in ('secretary', 'head_of_studies', 'director', 'academic_admin'):
            with self.subTest(role=role), self.env.cr.savepoint() as savepoint:
                self._left_before()
                user = create_role_user(self, role, f'fsp_{role}')
                student = self.adult.with_user(user)
                self.assertTrue(student.can_manage_portal_access)
                action = student.action_portal_access_bulk()
                wizard = self.env[action['res_model']].with_user(user).with_context(action['context']).create({})
                self.assertEqual(wizard.student_ids, self.adult)
                self._wizard(student, 'grant', user).action_apply()
                self.assertTrue(self.adult_user.active)
                self.assertFalse(self.adult.active)
                # Its only evaluation with a session still here is the 2nd, not published yet.
                self.assertFalse(self.adult._ems_former_grade_courses())
                self.second.evaluation_id.state = 'published'
                self.assertEqual(shown(self.adult), {'2': [9]})
                self.env.invalidate_all()  # taking it away is another request
                self._wizard(student, 'regenerate', user).action_apply()
                self._wizard(student, 'revoke', user).action_apply()
                self.assertFalse(self.adult_user.active)
                self.assertFalse(self.adult._ems_portal_former_students())
                savepoint.rollback()
                self.env.invalidate_all()

    def test_the_head_of_studies_gives_it_to_the_family_too(self):
        """The family's contact and account are written by the flow, not by the role."""
        leave(self.minor)
        user = create_role_user(self, 'head_of_studies', 'fsp_head_of_studies')
        student = self.minor.with_user(user)
        self._wizard(student, 'revoke', user).action_apply()
        self.assertFalse(self.family_user.active)
        self.env.invalidate_all()
        self._wizard(student, 'grant', user).action_apply()
        self.assertTrue(self.family_user.active)
        self.assertEqual(self.family._ems_portal_former_students(), self.minor)

    def test_taking_it_away_from_the_student_takes_it_from_the_family(self):
        leave(self.minor)
        wizard = self._wizard(self.minor, 'revoke')
        self.assertEqual(wizard.line_ids.recipient_id, self.minor | self.family)
        wizard.line_ids.filtered(lambda line: line.recipient_id == self.family).selected = False
        wizard.action_apply()
        self.assertFalse(self.family_user.active)

    def test_nobody_else_gives_it(self):
        self._left_before()
        Wizard = self.env['ems.portal.access.wizard']
        for role in ('teacher', 'tutor', 'department_chief', 'orientation', 'coexistence', 'head_of_studies'):
            user = create_role_user(self, role, f'fsp_{role}')
            student = self.adult.with_user(user)
            with self.subTest(role=role), self.assertRaises(AccessError):
                student.with_context(ems_keep_contact_archived=True).write({'former_portal_access': True})
            if role == 'head_of_studies':  # through the wizard only
                continue
            self.assertFalse(student.can_manage_portal_access, role)
            if not Wizard.with_user(user).has_access('create'):
                continue
            wizard = Wizard.with_user(user).create({
                'mode': 'grant', 'student_ids': [(6, 0, self.adult.ids)],
                'line_ids': [(0, 0, {'student_id': self.adult.id, 'recipient_id': self.adult.id, 'selected': True})]})
            wizard.action_apply()
            self.assertFalse(self.adult_user.active, role)

    def test_a_forged_flag_does_not_keep_a_contact_archived(self):
        leave(self.adult)
        secretary = create_role_user(self, 'secretary', 'fsp_secretary')
        self.adult.with_user(secretary).with_context(ems_keep_contact_archived=True).write({'active': True})
        self.assertTrue(self.adult.active)


@tagged('post_install', '-at_install')
class TestFormerStudentPortalHttp(HttpCase):
    """Issue #1102: a former student's account opens its grades and nothing else, whatever it asks for."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_former_students(cls, 'FSH')
        leave(cls.adult)
        leave(cls.minor)
        cls.minor_user = cls.minor.with_context(active_test=False).user_ids
        cls.adult_user.password = cls.adult_user.login
        cls.env.flush_all()

    def authenticate(self, user, password, **kwargs):
        # The test client signs in as an external API does, which these accounts are refused.
        with patch.object(type(self.env['res.users']), '_ems_rpc_refused', return_value=False):
            return super().authenticate(user, password, **kwargs)

    def _login(self, user):
        self.authenticate(user.login, user.login)

    def _rpc(self, model, method, *args, **kwargs):
        response = self.url_open('/web/dataset/call_kw', data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
            'model': model, 'method': method, 'args': args, 'kwargs': kwargs}}), headers={'Content-Type': 'application/json'})
        return response.json()

    def test_page_and_pdf_only_show_what_is_published(self):
        self._login(self.adult_user)
        page = self.url_open(PAGE).text
        self.assertIn('FSHSUB', page)
        self.assertIn('o_ems_grade_fail', page)
        self.assertNotIn('o_ems_grade_pass', page)
        # Under test Odoo answers the report's HTML instead of the PDF.
        body = self.url_open(f'{PAGE}/pdf').text
        self.assertIn('o_ems_grade_fail', body)
        self.assertNotIn('o_ems_grade_pass', body)
        self.second.evaluation_id.state = 'published'
        self.assertIn('o_ems_grade_pass', self.url_open(PAGE).text)

    def test_another_student_is_never_shown(self):
        self._login(self.adult_user)
        for url in (f'{PAGE}?student={self.minor.id}', f'{PAGE}?student={self.minor.id}&ems_student={self.minor.id}'):
            page = self.url_open(url).text
            self.assertIn(self.adult.name, page)
            self.assertNotIn(self.minor.name, page)
        pdf = self.url_open(f'{PAGE}/pdf?student={self.minor.id}').text
        self.assertIn(self.adult.name, pdf)
        self.assertNotIn(self.minor.name, pdf)

    def test_the_family_sees_its_child(self):
        self._login(self.family_user)
        self.assertIn(self.minor.name, self.url_open('/my').text)
        self.minor.birth_date = date.today() - relativedelta(years=18)
        self.env.flush_all()
        page = self.url_open(f'{PAGE}?student={self.minor.id}').text
        self.assertNotIn(self.minor.name, page)
        self.assertNotIn('FSHSUB', page)

    def test_every_other_page_leads_to_the_grades(self):
        self._login(self.adult_user)
        for rule in self.env['ir.http'].routing_map().iter_rules():
            routing = rule.endpoint.routing
            if '<' in rule.rule or routing['type'] != 'http' or 'GET' not in (routing.get('methods') or ['GET']):
                continue
            if rule.rule in (PAGE, f'{PAGE}/pdf') or not (
                    routing['auth'] == 'user' or f'{rule.rule}/'.startswith('/my/')):
                continue
            with self.subTest(rule=rule.rule):
                self.assertTrue(self.url_open(rule.rule).url.endswith(PAGE))

    def test_no_model_answers_by_rpc(self):
        self._login(self.adult_user)
        for model in ('res.partner', 'ems.student.year_record', 'ems.student.year_record.evaluation', 'sale.order',
                      'ems.authorization', 'res.users'):
            with self.subTest(model=model):
                result = self._rpc(model, 'search_read', [], ['id'], context={'ems_keep_contact_archived': True})
                self.assertIn('error', result)
                self.assertNotIn('result', result)

    def test_the_password_opens_no_external_api(self):
        with self.assertRaises(AccessDenied):
            self.env['res.users'].with_user(self.adult_user)._check_credentials(
                {'type': 'password', 'login': self.adult_user.login, 'password': self.adult_user.login}, {'interactive': False})

    def test_the_account_reads_no_more_models_than_a_visitor(self):
        Access = self.env['ir.model.access']
        visitor = self.env.ref('base.public_user')
        for mode in ('read', 'write', 'create', 'unlink'):
            self.assertLessEqual(Access.with_user(self.adult_user)._get_allowed_models(mode),
                                 Access.with_user(visitor)._get_allowed_models(mode), mode)

    def test_the_password_can_be_reset(self):
        """The contact is archived: the link of the email still has to work."""
        self.env['res.users'].sudo().reset_password(self.adult_user.login)
        token = self.adult.sudo()._generate_signup_token()
        values = self.env['res.partner'].sudo()._signup_retrieve_info(token)
        self.assertEqual(values['login'], self.adult_user.login)
        self.env['res.users'].sudo().signup({'password': 'fsh-new-password'}, token)
        self.authenticate(self.adult_user.login, 'fsh-new-password')
        self.assertIn('FSHSUB', self.url_open('/my').text)
        self.assertFalse(self.adult.active)

    def test_a_family_with_another_child_gets_a_link(self):
        sibling = self.env['res.partner'].create({
            'name': 'FSH Sibling', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': date.today() - relativedelta(years=14)})
        self.env['res.partner.relation'].create({
            'left_partner_id': self.family.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': sibling.id})
        self.env.flush_all()
        self._login(self.family_user)
        self.assertIn(f'{PAGE}?student={self.minor.id}', self.url_open('/my/calificaciones').text)
        self.assertIn('FSHSUB', self.url_open(f'{PAGE}?student={self.minor.id}').text)
        self.assertTrue(self.url_open('/my/asistencia').url.endswith('/my/asistencia'))

    def test_former_student_tour(self):
        self.start_tour('/my', 'ems_portal_former_grades', login=self.adult_user.login)
