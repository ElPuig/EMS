import importlib.util
import os
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.tests.common import TransactionCase

from .common import create_level_study, create_role_user, mock_outgoing_email, next_student_id


class TestAuthorizationAdultsOnly(TransactionCase):
    """'Share with Family' authorizations are only asked of adult students (issue #525): never
    offered on a minor's enrollment or sent to a minor, and, the day a student turns 18, the
    answer their family gave is cancelled and the student is asked.

    See docs/en/developers/enrollment/authorization.md, "Adults only".
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        Course = cls.env['ems.course']
        cls.course = Course.search([('is_current', '=', True)], limit=1) \
            or Course.create({'start': 2096, 'end': 2097, 'is_current': True})
        cls.level, cls.study = create_level_study(cls, 'TAO', level={'name': 'Test Adults Only Level'}, study={
            'code': 'TAO001', 'acronym': 'TAOS', 'name': 'Test Adults Only Study',
        })
        # Scoped to the test's own study so the centre's real forms never mix into the assertions.
        Template = cls.env['ems.authorization.template']
        cls.share = Template.create({
            'name': 'Test Share With Family', 'legal_text': '<p>Share</p>', 'auth_type': 'share',
            'ems_study_ids': [(6, 0, cls.study.ids)], 'sendable_during_course': True,
        })
        cls.trip = Template.create({
            'name': 'Test Trip', 'legal_text': '<p>Trip</p>', 'auth_type': 'trip',
            'ems_study_ids': [(6, 0, cls.study.ids)], 'sendable_during_course': True,
        })
        cls.sender = create_role_user(cls, 'secretary', 'test_secretary_adults_only')

    @classmethod
    def _student(cls, name, age):
        student = cls.env['res.partner'].create({
            'name': name, 'contact_type': 'student', 'email': f"{name.split()[0].lower()}.tao@example.com",
            'birth_date': date.today() - relativedelta(years=age), 'student_id': next_student_id(),
        })
        cls.env['sale.order'].create({
            'partner_id': student.id, 'ems_study_id': cls.study.id, 'ems_course_id': cls.course.id,
        })
        return student

    def _enrollment_templates(self, student):
        order = self.env['sale.order'].search([('partner_id', '=', student.id)])
        order.apply_authorizations()
        return order.ems_authorization_ids.template_id

    def test_a_minor_enrollment_is_not_offered_the_share_form(self):
        minor = self._student('Minor Tao', 15)
        self.assertEqual(self._enrollment_templates(minor) & (self.share | self.trip), self.trip)

    def test_an_adult_enrollment_is_offered_the_share_form(self):
        adult = self._student('Adult Tao', 19)
        self.assertEqual(self._enrollment_templates(adult) & (self.share | self.trip), self.share | self.trip)

    def test_a_new_template_does_not_reach_a_minor_open_enrollment(self):
        minor = self._student('Newtpl Tao', 16)
        template = self.env['ems.authorization.template'].create({
            'name': 'Test Share Late', 'legal_text': '<p>Share</p>', 'auth_type': 'share',
            'ems_study_ids': [(6, 0, self.study.ids)],
        })
        order = self.env['sale.order'].search([('partner_id', '=', minor.id)])
        self.assertNotIn(template, order.ems_authorization_ids.template_id)

    def test_the_send_wizard_skips_a_minor_for_the_share_form(self):
        minor = self._student('Wizard Tao', 15)
        wizard = self.env['ems.authorization.send.wizard'].with_user(self.sender).create({
            'course_id': self.course.id, 'target': 'students', 'student_ids': [(6, 0, minor.ids)],
            'template_ids': [(6, 0, (self.share | self.trip).ids)],
        })
        in_scope, to_send = wizard._templates_for(minor, set())
        self.assertEqual(in_scope, self.trip)
        self.assertEqual(to_send, self.trip)

    def _signed_by_family(self, student, template):
        return self.env['ems.authorization'].create({
            'partner_id': student.id, 'course_id': self.course.id, 'template_id': template.id,
            'status': 'yes', 'response_uid': self.sender.id, 'signed_document': b'cGRm',
        })

    def test_turning_18_cancels_the_family_answer_and_asks_the_student(self):
        student = self._student('Coming Tao', 18)
        authorization = self._signed_by_family(student, self.share)
        trip = self._signed_by_family(student, self.trip)
        self.assertTrue(student.auth_share)

        student._ems_on_coming_of_age()

        self.assertEqual(authorization.status, 'pending')
        self.assertFalse(authorization.signed_document)
        self.assertFalse(authorization.response_uid)
        self.assertFalse(student.auth_share)
        self.assertEqual(trip.status, 'yes', "only the share form depends on the age")
        mail = self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', student.id)])
        self.assertEqual(mail.mapped('email_to'), [student.email])

    def test_turning_18_without_a_previous_answer_creates_the_pending_form(self):
        student = self._student('Fresh Tao', 18)
        student._ems_on_coming_of_age()
        authorization = self.env['ems.authorization'].search([
            ('partner_id', '=', student.id), ('template_id', '=', self.share.id)])
        self.assertEqual((authorization.status, authorization.course_id), ('pending', self.course))
        self.assertFalse(self.env['ems.authorization'].search([
            ('partner_id', '=', student.id), ('template_id', '=', self.trip.id)]))

    def _post_migrate(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'migrations', '18.0.0.55.7', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('ems_post_migrate_18_0_0_55_7', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        return migration

    def test_migration_drops_only_pending_share_forms_of_minors(self):
        migration = self._post_migrate()
        minor, adult = self._student('Mig Tao', 15), self._student('Migadult Tao', 19)
        orders = {student: self.env['sale.order'].search([('partner_id', '=', student.id)]) for student in (minor, adult)}
        Authorization = self.env['ems.authorization']
        pending = Authorization.create({'enrollment_id': orders[minor].id, 'template_id': self.share.id, 'status': 'pending'})
        answered = Authorization.create({'enrollment_id': orders[minor].id, 'template_id': self.trip.id, 'status': 'yes',
                                         'signed_document': b'cGRm'})
        adults = Authorization.create({'enrollment_id': orders[adult].id, 'template_id': self.share.id, 'status': 'pending'})
        orders[minor].ems_authorization_ids.filtered(lambda authorization: authorization not in pending | answered).unlink()
        migration._drop_pending_share_forms_of_minors(self.env)
        self.assertFalse(pending.exists())
        self.assertTrue(answered.exists())
        self.assertTrue(adults.exists())

    def test_migration_revokes_silently_what_the_family_answered_before_the_18th_birthday(self):
        migration = self._post_migrate()
        adult = self._student('Revoked Tao', 19)
        family_answer = self._signed_by_family(adult, self.share)
        # Answered by the family two years ago, when the student was 17.
        family_answer.response_date = self.env.cr.now() - relativedelta(years=2)
        own = self._student('Own Tao', 19)
        own_answer = self._signed_by_family(own, self.share)
        own_answer.response_date = self.env.cr.now()
        mails_before = self.env['mail.mail'].search_count([])

        migration._revoke_share_answers_given_as_minors(self.env)

        self.assertEqual(family_answer.status, 'pending')
        self.assertFalse(family_answer.signed_document)
        self.assertFalse(adult.auth_share)
        self.assertEqual(own_answer.status, 'yes', "what an adult answered himself stays")
        self.assertEqual(self.env['mail.mail'].search_count([]), mails_before, "silent")
