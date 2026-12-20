# -*- coding: utf-8 -*-
"""Issue #463: the "does not bring a phone" declaration (auth_type 'phone').

Specification: docs/en/developers/enrollment/authorization.md and
docs/en/developers/attendance/student_phone_check.md. The declaration is only asked of students
whose level is in res.company.phone_storage_level_ids, and an accepted one sets
res.partner.auth_phone.
"""
from odoo.tests.common import TransactionCase

from .common import create_level_study, mock_outgoing_email, next_student_id

FAKE_PDF = 'ZmFrZQ=='


class TestAuthorizationPhone(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        cls.level, cls.study = create_level_study(cls, 'TAP')
        cls.other_level, cls.other_study = create_level_study(cls, 'TAQ')
        cls.env.company.phone_storage_level_ids = [(6, 0, cls.level.ids)]
        cls.course = cls.env['ems.course'].search([('is_current', '=', True)], limit=1) \
            or cls.env['ems.course'].create({'start': 2096, 'end': 2097, 'is_current': True})
        Template = cls.env['ems.authorization.template']
        cls.phone = Template.create({
            'name': 'Test No Phone', 'legal_text': '<p>No phone</p>', 'auth_type': 'phone',
            'sendable_during_course': True})
        cls.trip = Template.create({
            'name': 'Test Trip (Phone)', 'legal_text': '<p>Trip</p>', 'auth_type': 'trip',
            'sendable_during_course': True})
        cls.student = cls.env['res.partner'].create({
            'name': 'Phone Auth Student', 'contact_type': 'student', 'student_id': next_student_id()})

    def _answer(self, template, status, course=None):
        authorization = self.env['ems.authorization'].create({
            'partner_id': self.student.id, 'course_id': (course or self.course).id, 'template_id': template.id})
        if status != 'pending':
            authorization.write({'status': status, 'signed_document': FAKE_PDF, 'signed_document_name': 'x.pdf'})
        return authorization

    # --- auth_phone ---------------------------------------------------------------------------

    def test_auth_phone_follows_an_accepted_phone_declaration(self):
        self.assertFalse(self.student.auth_phone)
        self._answer(self.phone, 'yes')
        self.assertTrue(self.student.auth_phone)

    def test_a_rejected_or_pending_declaration_is_not_a_declaration(self):
        authorization = self._answer(self.phone, 'pending')
        self.assertFalse(self.student.auth_phone)
        authorization.write({'status': 'no', 'signed_document': FAKE_PDF, 'signed_document_name': 'x.pdf'})
        self.assertFalse(self.student.auth_phone)

    def test_another_type_does_not_set_it(self):
        self._answer(self.trip, 'yes')
        self.assertFalse(self.student.auth_phone)
        self.assertTrue(self.student.auth_trip)

    def test_a_declaration_of_another_course_does_not_count(self):
        past = self.env['ems.course'].create({'start': 2090, 'end': 2091})
        self._answer(self.phone, 'yes', course=past)
        self.assertFalse(self.student.auth_phone)

    # --- who is asked ---------------------------------------------------------------------------

    def test_it_is_only_asked_of_the_levels_that_store_their_phones(self):
        self.assertTrue(self.phone._matches_student(self.student, self.level, self.study))
        self.assertFalse(self.phone._matches_student(self.student, self.other_level, self.other_study))

    def test_other_forms_are_not_limited_by_that_setting(self):
        self.assertTrue(self.trip._matches_student(self.student, self.other_level, self.other_study))

    def test_with_no_levels_in_the_setting_nobody_is_asked(self):
        self.env.company.phone_storage_level_ids = [(5, 0, 0)]
        self.assertFalse(self.phone._matches_student(self.student, self.level, self.study))

    def test_the_form_can_still_be_scoped_further_by_its_own_levels(self):
        self.phone.ems_study_ids = [(6, 0, self.other_study.ids)]
        self.assertFalse(self.phone._matches_student(self.student, self.level, self.study))
