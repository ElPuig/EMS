import base64

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase

from .common import (close_yearly_period, create_level_study, create_role_employee, create_role_user,
                     mock_outgoing_email, next_student_id, open_yearly_period, set_yearly_period)


def set_convalidation_period(env, start, end):
    """The portal request period, as (day, month, time) tuples for its opening and its closing."""
    set_yearly_period(env, 'convalidation', start, end)


def open_convalidation_period(env):
    """Open all year long, so the portal accepts requests whenever the suite runs."""
    open_yearly_period(env, 'convalidation')


def close_convalidation_period(env):
    """Closed whenever the suite runs, so the portal refuses requests."""
    close_yearly_period(env, 'convalidation')


def ask_for_documents(env, request, *lines):
    """Ask for documents through the dialog: (catalog entry, details, verified by the secretariat)
    each. Returns the new ones."""
    before = request.sudo().document_ids
    env['ems.convalidation.info_wizard'].create({
        'convalidation_id': request.id,
        'line_ids': [(0, 0, {'reason_id': env.ref(f'ems.convalidation_info_reason_{name}').id,
                             'details': details, 'requires_verification': verified})
                     for name, details, verified in lines],
    }).action_send()
    request.invalidate_recordset()
    return request.document_ids - before


def create_convalidation_fixtures(cls):
    """A vocational training study (its level allows convalidations) with two graded subjects and a
    tutorship, a group, the running course, and one user per role involved (Head of Studies,
    secretary, teacher). Shared with the portal and tour tests. The portal request period is open
    all year long."""
    open_convalidation_period(cls.env)
    Course = cls.env['ems.course']
    cls.course = Course.create({'start': 2094, 'end': 2095})
    cls.env.company.current_course_id = cls.course
    cls.level, cls.study = create_level_study(cls, 'TCVL', level={
        'name': 'Test Level (Convalidation)', 'allows_convalidation': True,
    }, study={'code': 'TCVL001', 'acronym': 'TCVL', 'name': 'Test Study (Convalidation)'})
    cls.subject, cls.other_subject, cls.tutorship = cls.env['ems.subject'].create([{
        'code': code, 'acronym': acronym, 'name': name, 'is_tutorship': is_tutorship,
        'study_ids': [(6, 0, cls.study.ids)],
    } for code, acronym, name, is_tutorship in (
        ('TCVL01', 'TCV1', 'Test Subject One (Convalidation)', False),
        ('TCVL02', 'TCV2', 'Test Subject Two (Convalidation)', False),
        ('TCVL03', 'TCVT', 'Test Tutorship (Convalidation)', True),
    )])
    cls.outcome, cls.other_outcome = cls.env['ems.outcome'].create([{
        'code': f'{subject.code}_01RA', 'acronym': 'RA1', 'name': f'Outcome of {subject.name}',
        'subject_id': subject.id,
    } for subject in (cls.subject, cls.other_subject)])
    for subject, outcome, external in ((cls.subject, cls.outcome, 10.0), (cls.other_subject, cls.other_outcome, 0.0)):
        cls.env['ems.planning'].create({
            'study_id': cls.study.id, 'subject_id': subject.id,
            'internal_ponderation': 100.0 - external, 'external_ponderation': external,
            'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 100.0})],
        })
    cls.group = cls.env['ems.group'].create({
        'course': 2, 'acronym': 'TCV', 'level_id': cls.level.id, 'study_id': cls.study.id, 'shift': 'morning',
    })
    cls.student = cls.env['res.partner'].create({
        'name': 'Convalidation Student', 'contact_type': 'student', 'student_id': next_student_id(),
        'main_group_id': cls.group.id, 'email': 'convalidation.student@example.com',
        'birth_date': '2000-01-01',
    })
    # Issue #1035: only what the student is enrolled in can be requested.
    cls.env['ems.enrollment'].create([{
        'student_id': cls.student.id, 'group_id': cls.group.id, 'subject_id': subject.id,
    } for subject in (cls.subject, cls.other_subject)])
    cls.head_of_studies = create_role_user(cls, 'head_of_studies', 'test_convalidation_hos',
                                           name='Convalidation Head of Studies')
    create_role_employee(cls, cls.head_of_studies)
    cls.secretary = create_role_user(cls, 'secretary', 'test_convalidation_secretary',
                                     name='Convalidation Secretary')
    create_role_employee(cls, cls.secretary, employee_type='asp')
    cls.teacher = create_role_user(cls, 'teacher', 'test_convalidation_teacher', name='Convalidation Teacher')
    create_role_employee(cls, cls.teacher)
    cls.director = create_role_user(cls, 'director', 'test_convalidation_director', name='Convalidation Director')
    create_role_employee(cls, cls.director)


def hold_position(env, role_xmlid, user):
    """Give `user`'s employee the position `role_xmlid` (ems.role_dhos, ems.role_director). The
    roles are hierarchy-managed (set from the top-level department's form); tests write them
    through the sync's own context, as tests/test_absence.py does."""
    env.ref(role_xmlid).sudo().with_context(ems_syncing_roles=True).write(
        {'employee_ids': [(6, 0, user.employee_ids.ids)]})


class TestConvalidation(TransactionCase):
    """Issues #276 and #529 - subject convalidation requests and the circuit that resolves them:
    the Head of Studies reviews (and grades) them; the Director issues the centre's resolution, or
    the Ministry resolves them; the secretariat registers every resolution in Esfera and closes the
    request. See docs/en/developers/grades/convalidation.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mail_transport = mock_outgoing_email(cls)
        create_convalidation_fixtures(cls)

    # --- helpers -------------------------------------------------------------

    def _request(self, subjects=None, student=None, user=None, enroll=True, **vals):
        Convalidation = self.env['ems.convalidation']
        if user:
            Convalidation = Convalidation.with_user(user)
        student = student or self.student
        subjects = subjects or self.subject
        # Only what the student is enrolled in can be requested (issue #1035).
        for subject in subjects if enroll else ():
            if not self.env['ems.enrollment'].search_count([
                    ('student_id', '=', student.id), ('subject_id', '=', subject.id)]):
                self.env['ems.enrollment'].create({
                    'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        return Convalidation.create({
            'student_id': student.id,
            'study_id': self.study.id,
            'course_id': self.course.id,
            'line_ids': [(0, 0, {'subject_id': subject.id}) for subject in subjects],
            **vals,
        })

    def _line(self, request, subject=None):
        return request.line_ids.filtered(lambda line: line.subject_id == (subject or self.subject))

    def _refuse(self, lines, reason="Not equivalent"):
        lines = lines.with_user(self.head_of_studies)
        lines.write({'rejection_reason': reason})
        lines.action_reject()

    def _proposed(self, subjects=None, grade=None, grade_type='grade', **kwargs):
        """A request whose subjects are all granted by the Head of Studies and proposed to the
        Director."""
        request = self._request(subjects, **kwargs)
        lines = request.line_ids.with_user(self.head_of_studies)
        lines.action_grant()
        if grade is not None:
            lines.write({'grade': grade})
        if grade_type != 'grade':
            lines.write({'grade_type': grade_type})
        request.with_user(self.head_of_studies).action_propose()
        return request

    def _resolved(self, subjects=None, grade=None, **kwargs):
        """A request the Director has resolved: the state the secretariat picks it up in."""
        request = self._proposed(subjects, grade, **kwargs)
        request.with_user(self.director).action_resolve()
        return request

    def _completed(self, subjects=None, grade=None, **kwargs):
        request = self._resolved(subjects, grade, **kwargs)
        request.with_user(self.secretary).action_complete()
        return request

    def _close(self, request):
        """Take a request whose subjects are all decided through the Director and the
        secretariat."""
        request.with_user(self.head_of_studies).action_propose()
        request.with_user(self.director).action_resolve()
        request.with_user(self.secretary).action_complete()
        return request

    def _tutor_of(self, student=None):
        """A tutor whose tutorship is the student's group (issue #864)."""
        student = student or self.student
        tutor = create_role_user(self, 'tutor', f'test_convalidation_tutor_{student.id}', name='Convalidation Tutor')
        employee = create_role_employee(self, tutor)
        student.main_group_id.sudo().tutor_id = employee
        return tutor

    def _enroll_and_grade(self, subject=None, student=None, state='open'):
        subject = subject or self.subject
        student = student or self.student
        self.env['ems.enrollment'].search([
            ('student_id', '=', student.id), ('group_id', '=', self.group.id),
            ('subject_id', '=', subject.id)]) or self.env['ems.enrollment'].create({
                'student_id': student.id, 'group_id': self.group.id, 'subject_id': subject.id})
        session = self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', subject.id)], limit=1)
        if not session:
            session = self.env['ems.grade_subject'].create({
                'group_id': self.group.id, 'subject_id': subject.id})
            session.fill_students()
        if state != 'open':
            session.evaluation_id.state = state
        return session.grade_subject_line_ids.filtered(lambda line: line.student_id == student)

    # --- requests ------------------------------------------------------------

    def test_new_request_is_pending(self):
        request = self._request(self.subject | self.other_subject)
        self.assertEqual(request.state, 'pending')
        self.assertEqual(request.pending_count, 2)
        self.assertEqual(set(request.line_ids.mapped('state')), {'pending'})
        self.assertEqual(request.line_ids.student_id, self.student)
        self.assertIn(self.student.name, request.display_name)

    def test_study_level_must_allow_convalidations(self):
        _level, study = create_level_study(self, 'TCVN', study={'code': 'TCVN001'})
        with self.assertRaises(ValidationError):
            self._request(study_id=study.id)

    def test_subject_must_belong_to_the_study(self):
        foreign = self.env['ems.subject'].create({'code': 'TCVX01', 'acronym': 'TCVX', 'name': 'Foreign subject'})
        with self.assertRaises(ValidationError):
            self._request(foreign)

    def test_tutorship_cannot_be_convalidated(self):
        self.assertNotIn(self.tutorship, self.study._ems_convalidable_subjects())
        with self.assertRaises(ValidationError):
            self._request(self.tutorship)

    def test_request_needs_a_subject(self):
        with self.assertRaises(ValidationError):
            self.env['ems.convalidation'].create({
                'student_id': self.student.id, 'study_id': self.study.id, 'course_id': self.course.id})

    def test_subject_once_per_request(self):
        request = self._request()
        with self.assertRaises(Exception):
            with self.env.cr.savepoint():
                request.line_ids = [(0, 0, {'subject_id': self.subject.id})]

    # --- the circuit ---------------------------------------------------------

    def test_full_circuit_through_the_director(self):
        request = self._request(self.subject | self.other_subject)
        lines = request.line_ids.with_user(self.head_of_studies)
        lines.action_grant()
        # Deciding the subjects is not yet the proposal: the request stays with the Head.
        self.assertEqual(request.state, 'pending')
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')
        self.assertEqual(request.validated_by_id, self.head_of_studies)
        self.assertTrue(request.validation_date)
        self.assertFalse(request.resolution_pdf_id)
        request.with_user(self.director).action_resolve()
        self.assertEqual(request.state, 'in_progress')
        self.assertEqual(request.signed_by_id, self.director)
        self.assertTrue(request.signature_date)
        self.assertFalse(request.resolution_date)
        self.assertEqual(request.resolution_pdf_id.mimetype, 'application/pdf')
        self.assertEqual(request.resolution_pdf_id.res_id, request.id)
        request.with_user(self.secretary).action_complete()
        self.assertEqual(request.state, 'completed')
        self.assertEqual(request.resolved_by_id, self.secretary)
        self.assertTrue(request.resolution_date)
        self.assertEqual(request.granted_count, 2)

    def test_proposal_needs_every_subject_decided(self):
        request = self._request(self.subject | self.other_subject)
        self._line(request).with_user(self.head_of_studies).action_grant()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_propose()

    def test_refusal_needs_its_reason(self):
        request = self._request()
        self._line(request).with_user(self.head_of_studies).action_reject()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_propose()
        self._line(request).with_user(self.head_of_studies).write({'rejection_reason': "Different hours"})
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')

    def test_full_refusal_goes_through_the_director_and_the_secretariat(self):
        """A refusal is a resolution too: the Director issues it, the secretariat registers it."""
        request = self._request(self.subject | self.other_subject)
        self._refuse(request.line_ids)
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')
        request.with_user(self.director).action_resolve()
        self.assertEqual(request.state, 'in_progress')
        self.assertFalse(self._resolution_mails(request))
        request.with_user(self.secretary).action_complete()
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(request.resolved_by_id, self.secretary)
        self.assertEqual(len(self._resolution_mails(request)), 1)

    def test_partially_granted_request_is_completed(self):
        request = self._request(self.subject | self.other_subject)
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._refuse(self._line(request, self.other_subject))
        self._close(request)
        self.assertEqual(request.state, 'completed')
        self.assertEqual(request.granted_count, 1)

    def test_director_returns_the_proposal(self):
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        request = self._proposed()
        wizard = self.env['ems.convalidation.return_wizard'].with_user(self.director).create({
            'convalidation_id': request.id, 'reason': "Check the hours of the previous module"})
        wizard.action_return()
        self.assertEqual(request.state, 'pending')
        self.assertEqual(request.return_reason, "Check the hours of the previous module")
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_review').user_id, self.head_of_studies)
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_resolution'))
        # An internal matter: an internal note, nothing for the student's Communications page.
        note = request.message_ids.filtered(lambda message: 'Check the hours' in (message.body or ''))
        self.assertEqual(note.subtype_id, self.env.ref('mail.mt_note'))
        # The Head can change the decision again and propose anew, which clears the reason.
        self._line(request).with_user(self.head_of_studies).write({'grade': 7})
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')
        self.assertFalse(request.return_reason)

    def test_only_the_director_resolves(self):
        request = self._proposed()
        for user in (self.head_of_studies, self.secretary):
            with self.assertRaises(UserError):
                request.with_user(user).action_resolve()
            with self.assertRaises(UserError):
                request.with_user(user).action_return()
        self.assertEqual(request.state, 'direction')

    def test_nobody_changes_the_decision_once_proposed(self):
        request = self._proposed()
        line = self._line(request)
        for user in (self.head_of_studies, self.director):
            with self.assertRaises(UserError):
                line.with_user(user).action_reject()
            with self.assertRaises(UserError):
                line.with_user(user).write({'grade': 9})
            # Issue #738: how it is convalidated is part of the decision too.
            with self.assertRaises(UserError):
                line.with_user(user).write({'grade_type': 'fixed_five'})
        request.with_user(self.director).action_resolve()
        with self.assertRaises(UserError):
            line.with_user(self.secretary).write({'grade': 9})
        with self.assertRaises(UserError):
            line.with_user(self.secretary).write({'grade_type': 'fixed_five'})

    # --- resolved by the Ministry ----------------------------------------------

    def test_ministry_circuit_skips_the_director(self):
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        request = self._request()
        request.with_user(self.head_of_studies).action_send_to_ministry()
        self.assertEqual(request.state, 'ministry')
        self.assertTrue(request.resolved_by_ministry)
        self.assertTrue(request.ministry_date)
        # Still the Head's: the review task stays open while the Ministry answers.
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_review').user_id, self.head_of_studies)
        # The applicant can no longer cancel it, but can still be asked for documents.
        with self.assertRaises(UserError):
            request.action_cancel()
        self._ask_for_documentation(request, "Send the Ministry's form")
        # Waiting for it, still cancellable by nobody; once it arrives it is back with the Ministry.
        self.assertEqual(request.state, 'documentation')
        with self.assertRaises(UserError):
            request.action_cancel()
        request.with_user(self.head_of_studies).action_documentation_received()
        self.assertEqual(request.state, 'ministry')
        self._line(request).with_user(self.head_of_studies).write({'state': 'granted', 'grade': 8})
        request.with_user(self.head_of_studies).write({
            'ministry_resolution': base64.b64encode(b'%PDF-1.4 ministry'),
            'ministry_resolution_filename': 'ministry.pdf'})
        request.with_user(self.head_of_studies).action_ministry_resolved()
        self.assertEqual(request.state, 'in_progress')
        self.assertFalse(request.signed_by_id)
        self.assertEqual(request.resolution_pdf_id.name, 'ministry.pdf')
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_review'))
        self.assertIn(self.secretary, self._tasks(request, 'ems.mail_activity_convalidation_registration').user_id)
        request.with_user(self.secretary).action_complete()
        self.assertEqual(request.state, 'completed')
        mail = self._resolution_mails(request).filtered(lambda mail: mail.attachment_ids)
        self.assertEqual(mail.attachment_ids.name, 'ministry.pdf')

    def test_ministry_resolution_document_is_optional(self):
        request = self._request()
        request.with_user(self.head_of_studies).action_send_to_ministry()
        self._refuse(request.line_ids, "Refused by the Ministry")
        request.with_user(self.head_of_studies).action_ministry_resolved()
        self.assertFalse(request.resolution_pdf_id)
        request.with_user(self.secretary).action_complete()
        self.assertEqual(request.state, 'rejected')

    def test_only_a_pending_request_goes_to_the_ministry(self):
        request = self._proposed()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_send_to_ministry()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_ministry_resolved()

    # --- the resolution document ---------------------------------------------

    def _resolution_html(self, request, centre_lang=None):
        """The resolution as issued: always in the centre language (`centre_lang` sets it)."""
        if centre_lang:
            self.env.company.ems_lang = centre_lang
        return self.env['ir.actions.report']._render_qweb_html(
            'ems.action_report_convalidation_resolution', request.ids)[0].decode()

    def test_resolution_shows_each_subject_and_its_outcome(self):
        request = self._request(self.subject | self.other_subject)
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._refuse(self._line(request, self.other_subject), "Different competences")
        html = self._resolution_html(request)
        self.assertIn(request.name, html)
        self.assertIn(self.subject.code, html)
        self.assertIn(self.other_subject.name, html)
        self.assertIn("Different competences", html)
        self.assertIn("1085/2020", html)

    def test_the_resolution_shows_how_each_subject_is_convalidated(self):
        """Issues #580 and #738: the grade, "Convalidated (CV)" without one and "Convalidated (5)"
        with a fixed 5, as the DOIGC record them."""
        request = self._request(self.subject | self.other_subject)
        self._line(request).with_user(self.head_of_studies).action_grant()
        other = self._line(request, self.other_subject).with_user(self.head_of_studies)
        other.write({'state': 'granted', 'grade_type': 'without_grade'})
        for grade_type, label in (('without_grade', 'Convalidated (CV)'), ('fixed_five', 'Convalidated (5)'),
                                  ('grade', None)):
            other.write({'grade_type': grade_type})
            cells = [cell.split('<')[0].strip() for cell in self._resolution_html(request, centre_lang='en_US').split('<td>')[1:]]
            self.assertIn('5', cells)
            self.assertEqual([cell for cell in cells if cell.startswith('Convalidated')], [label] if label else [])

    def test_legal_grounds_and_appeal_are_configurable(self):
        request = self._request(basis='certificate')
        standard = request._ems_resolution_legal_grounds()
        self.assertTrue(standard)
        self.env.company.write({
            'convalidation_legal_certificate': "Custom grounds for certificates",
            'convalidation_appeal_text': "Custom appeal text",
        })
        self.assertEqual(request._ems_resolution_legal_grounds(), "Custom grounds for certificates")
        self.assertNotEqual(self._request(self.other_subject)._ems_resolution_legal_grounds(),
                            "Custom grounds for certificates")
        html = self._resolution_html(request)
        self.assertIn("Custom grounds for certificates", html)
        self.assertIn("Custom appeal text", html)

    def test_signatory_is_the_director_unless_signed_by_delegation(self):
        hold_position(self.env, 'ems.role_director', self.director)
        request = self._proposed()
        request.sudo().signed_by_id = self.head_of_studies
        self.assertEqual(request._ems_resolution_signatory(), self.director.employee_ids[:1].name)
        self.env.company.convalidation_sign_by_delegation = True
        self.assertEqual(request._ems_resolution_signatory(), self.head_of_studies.name)

    def test_minor_resolution_names_the_representative(self):
        minor, family = self._minor_with_family()
        request = self._request(student=minor, requester_id=family.id)
        self.assertEqual(request._ems_resolution_representative(), family)
        self.assertFalse(self._request(self.other_subject)._ems_resolution_representative())

    def _cancel(self, request, user, reason="Test the student has dropped out"):
        """Cancel from the backend, as the staff do: the button opens the dialog asking why."""
        action = request.with_user(user).action_cancel()
        wizard = self.env[action['res_model']].with_user(user).with_context(action['context']).create(
            {'reason': reason})
        return wizard.action_cancel()

    def test_cancelling_from_the_backend_asks_for_a_reason(self):
        """Issue #720: the staff say why they cancel a request, and everybody sees it."""
        request = self._request()
        action = request.with_user(self.head_of_studies).action_cancel()
        self.assertEqual(action['res_model'], 'ems.convalidation.cancel_wizard')
        self.assertEqual(request.state, 'pending', 'the button alone cancels nothing')
        self._cancel(request, self.head_of_studies, "Test filed twice by mistake")
        self.assertEqual(request.state, 'cancelled')
        self.assertEqual(request.cancel_reason, "Test filed twice by mistake")
        # On the student's Communications page too.
        comment = request.message_ids.filtered(
            lambda message: message.subject == 'Convalidation request cancelled')
        self.assertEqual(comment.subtype_id, self.env.ref('mail.mt_comment'))
        self.assertIn("Test filed twice by mistake", comment.body)
        # Reopening clears it: it no longer describes the request.
        request.with_user(self.head_of_studies).action_reopen()
        self.assertEqual(request.state, 'pending')
        self.assertFalse(request.cancel_reason)

    def test_a_blank_cancel_reason_is_refused(self):
        request = self._request()
        with self.assertRaises(UserError):
            self._cancel(request, self.secretary, "   ")
        self.assertEqual(request.state, 'pending')

    def test_the_cancel_dialog_checks_the_state_first(self):
        request = self._proposed()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_cancel()
        wizard = self.env['ems.convalidation.cancel_wizard'].with_user(self.head_of_studies).create({
            'convalidation_id': request.id, 'reason': "Test too late"})
        with self.assertRaises(UserError):
            wizard.action_cancel()
        self.assertEqual(request.state, 'direction')

    def test_cannot_cancel_once_proposed(self):
        request = self._proposed()
        with self.assertRaises(UserError):
            request.action_cancel()

    def test_completed_request_is_closed(self):
        request = self._completed()
        with self.assertRaises(UserError):
            request.with_user(self.secretary).action_complete()
        with self.assertRaises(UserError):
            self._line(request).with_user(self.head_of_studies).action_reject()

    # --- access --------------------------------------------------------------

    def test_secretary_cannot_propose(self):
        request = self._request()
        self._line(request).with_user(self.head_of_studies).action_grant()
        with self.assertRaises(UserError):
            request.with_user(self.secretary).action_propose()
        with self.assertRaises(UserError):
            request.with_user(self.secretary).action_send_to_ministry()

    def test_what_was_filed_cannot_be_changed(self):
        request = self._request(user=self.secretary, student_notes="Passed in SMX")
        later_course = self.env['ems.course'].create({'start': 2095, 'end': 2096})
        other_student = self.env['res.partner'].create({
            'name': 'Convalidation Other Student', 'contact_type': 'student', 'student_id': next_student_id()})
        _level, other_study = create_level_study(self, 'TCVO', level={'allows_convalidation': True},
                                                 study={'code': 'TCVO001'})
        for vals in ({'student_notes': "Rewritten"}, {'basis': 'other'}, {'course_id': later_course.id},
                     {'student_id': other_student.id}, {'study_id': other_study.id}, {'state': 'completed'}):
            for user in (self.secretary, self.head_of_studies, self.director):
                with self.assertRaises(UserError):
                    request.with_user(user).write(vals)
        self.assertEqual(request.student_notes, "Passed in SMX")
        self.assertEqual(request.basis, 'prior_studies')

    def test_secretary_cannot_decide_a_subject(self):
        request = self._request(user=self.secretary)
        request.with_user(self.secretary).write({'resolution_notes': 'Received on paper'})
        self._line(request).with_user(self.secretary).write({'resolution_notes': 'Certificate attached'})
        with self.assertRaises(UserError):
            self._line(request).with_user(self.secretary).action_grant()
        with self.assertRaises(UserError):
            self.env['ems.convalidation.line'].with_user(self.secretary).create({
                'convalidation_id': request.id, 'subject_id': self.other_subject.id, 'state': 'granted'})

    def test_head_of_studies_cannot_complete(self):
        request = self._resolved()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_complete()

    def test_academic_history_on_the_request(self):
        """Issue #657: the request shows the student's academic history to whoever decides the
        subjects (the Head of Studies, and the Director and the administrator above them) and to
        the secretariat, who keeps it."""
        request = self._request()
        record = self.env['ems.student.year_record'].create({
            'student_id': self.student.id, 'course_id': self.course.id})
        admin = create_role_user(self, 'academic_admin', 'test_convalidation_history_admin')
        for user in (self.head_of_studies, self.director, self.secretary, admin):
            self.assertEqual(request.with_user(user).student_year_record_ids, record)

    def test_resolution_comments_frozen_once_resolved(self):
        """Issue #657: the resolution's PDF prints the comments, so they can change until the
        Director issues it - the Director too, right before - and never afterwards, so the PDF,
        the email and the portal say the same."""
        request = self._proposed()
        request.with_user(self.director).write({'resolution_notes': "Bring the original certificate"})
        request.with_user(self.director).action_resolve()
        for user in (self.secretary, self.head_of_studies, self.director):
            with self.assertRaises(UserError):
                request.with_user(user).write({'resolution_notes': "Rewritten"})
        self.assertEqual(request.resolution_notes, "Bring the original certificate")

    def test_director_can_review(self):
        request = self._request()
        self._line(request).with_user(self.director).action_grant()
        request.with_user(self.director).action_propose()
        self.assertEqual(request.state, 'direction')

    def test_secretary_cannot_delete_requests(self):
        request = self._request()
        with self.assertRaises(AccessError):
            request.with_user(self.secretary).unlink()

    def test_teacher_has_no_access(self):
        request = self._request()
        with self.assertRaises(AccessError):
            request.with_user(self.teacher).read(['state'])

    def test_student_form_count_is_readable_by_a_teacher(self):
        # Issue #864: the count follows the user's own rights, so a teacher with no access to
        # convalidations opens the student's form (and gets 0) instead of a counted number.
        self._request()
        student = self.student.with_user(self.teacher)
        self.assertEqual(student.convalidation_count, 0)

    # --- the grade -----------------------------------------------------------

    def test_grade_defaults_to_five_and_is_set_by_the_head_of_studies(self):
        request = self._request()
        line = self._line(request).with_user(self.head_of_studies)
        self.assertEqual(line.grade, 5)
        line.write({'grade': 8})
        self.assertEqual(line.grade, 8)

    def test_secretary_cannot_touch_the_grade_of_a_pending_request(self):
        request = self._request()
        with self.assertRaises(UserError):
            self._line(request).with_user(self.secretary).write({'grade': 9})

    # --- convalidating asks for the grade (issue #580) ------------------------

    def _grant_dialog(self, line, **vals):
        action = line.with_user(self.head_of_studies).action_open_grant()
        return self.env[action['res_model']].with_user(self.head_of_studies).with_context(
            action['context']).create(vals)

    def test_convalidating_asks_for_the_grade_five_by_default(self):
        line = self._line(self._request())
        wizard = self._grant_dialog(line)
        self.assertEqual(wizard.grade, 5)
        self.assertEqual(wizard.mode, 'grade')
        wizard.action_grant()
        self.assertEqual(line.state, 'granted')
        self.assertEqual(line.grade, 5)
        self.assertEqual(line.grade_type, 'grade')

    def test_convalidating_with_the_previous_studies_grade(self):
        line = self._line(self._request())
        self._grant_dialog(line, grade=8).action_grant()
        self.assertEqual((line.state, line.grade), ('granted', 8))

    def test_convalidating_without_a_grade(self):
        line = self._line(self._request())
        self._grant_dialog(line, mode='without_grade').action_grant()
        self.assertEqual(line.state, 'granted')
        self.assertEqual(line.grade_type, 'without_grade')


    def test_convalidating_with_a_fixed_five(self):
        """Issue #738: a 5 whatever the previous studies hold, which the dialog keeps next time."""
        line = self._line(self._request())
        self._grant_dialog(line, grade=8).action_grant()
        self._grant_dialog(line, mode='fixed_five', grade=8).action_grant()
        self.assertEqual((line.state, line.grade_type, line.grade), ('granted', 'fixed_five', 5))
        line.with_user(self.head_of_studies).action_reset()
        self.assertEqual(self._grant_dialog(line).mode, 'fixed_five')

    def test_the_dialog_refuses_a_failing_grade(self):
        line = self._line(self._request())
        with self.assertRaises(ValidationError):
            self._grant_dialog(line, grade=4).action_grant()

    def test_the_dialog_starts_from_the_line_grade(self):
        """A subject sent back to pending keeps what it was graded with."""
        line = self._line(self._request())
        self._grant_dialog(line, mode='without_grade').action_grant()
        line.with_user(self.head_of_studies).action_reset()
        self.assertEqual(self._grant_dialog(line).mode, 'without_grade')

    def test_secretary_cannot_open_the_dialog(self):
        with self.assertRaises(UserError):
            self._line(self._request()).with_user(self.secretary).action_open_grant()

    # --- refusing asks for the reason (issue #580) ----------------------------

    def _reject_dialog(self, line, **vals):
        action = line.with_user(self.head_of_studies).action_open_reject()
        return self.env[action['res_model']].with_user(self.head_of_studies).with_context(
            action['context']).create(vals)

    def test_refusing_preselects_the_most_usual_reason(self):
        # First by order whatever reasons the database already holds (a centre adds its own).
        self.env.ref('ems.convalidation_rejection_reason_contents').sequence = 0
        line = self._line(self._request())
        wizard = self._reject_dialog(line)
        self.assertEqual(wizard.reason_id, self.env.ref('ems.convalidation_rejection_reason_contents'))
        wizard.action_reject()
        self.assertEqual(line.state, 'rejected')
        self.assertEqual(line.rejection_reason_id, wizard.reason_id)
        self.assertFalse(line.rejection_reason)

    def test_the_reason_alone_explains_a_refusal(self):
        request = self._request()
        self._reject_dialog(self._line(request)).action_reject()
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')

    def test_the_resolution_states_the_reason_and_its_details(self):
        request = self._request()
        reason = self.env['ems.convalidation.rejection_reason'].create({'name': 'Test refusal reason'})
        self._reject_dialog(self._line(request), reason_id=reason.id, details="Only 40 hours.").action_reject()
        self.assertEqual(self._line(request)._ems_rejection_text(), "Test refusal reason. Only 40 hours.")
        self.assertIn("Test refusal reason. Only 40 hours.", self._resolution_html(request, centre_lang='en_US'))

    def test_the_reject_dialog_starts_from_the_line(self):
        line = self._line(self._request())
        reason = self.env.ref('ems.convalidation_rejection_reason_hours')
        self._reject_dialog(line, reason_id=reason.id, details="Fewer hours").action_reject()
        line.with_user(self.head_of_studies).action_reset()
        wizard = self._reject_dialog(line)
        self.assertEqual((wizard.reason_id, wizard.details), (reason, "Fewer hours"))

    def test_secretary_cannot_open_the_reject_dialog(self):
        with self.assertRaises(UserError):
            self._line(self._request()).with_user(self.secretary).action_open_reject()

    def test_grade_must_be_a_passing_one(self):
        request = self._request()
        line = self._line(request).with_user(self.head_of_studies)
        with self.assertRaises(ValidationError):
            line.write({'grade': 4})
        with self.assertRaises(ValidationError):
            line.write({'grade': 11})

    def test_remarks_record_where_the_resolution_comes_from(self):
        request = self._request()
        line = self._line(request).with_user(self.head_of_studies)
        line.write({'resolution_notes': "Granted by the Department, file no. 1234"})
        self.assertEqual(line.resolution_notes, "Granted by the Department, file no. 1234")

    # --- the student's notice ------------------------------------------------

    def _resolution_mails(self, request):
        return self.env['mail.mail'].sudo().search([
            ('model', '=', 'ems.convalidation'), ('res_id', '=', request.id)])

    def test_only_the_final_outcome_is_emailed(self):
        request = self._resolved(self.subject | self.other_subject)
        # Proposing and resolving are internal steps: the student sees them on the portal, without
        # an email.
        self.assertFalse(self._resolution_mails(request))
        request.with_user(self.secretary).action_complete()
        mails = self._resolution_mails(request)
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails.email_to, self.student.email)
        # With the official resolution attached.
        self.assertEqual(mails.attachment_ids, request.resolution_pdf_id)
        self.assertTrue(request.message_ids.filtered(lambda message: self.student.email in (message.body or '')))
        # Editing a completed request does not notify again.
        # (Not its resolution comments, frozen since the Director resolved it - issue #657.)
        request.with_user(self.secretary).write({'attachment_ids': [(0, 0, {
            'name': 'esfera.pdf', 'datas': base64.b64encode(b'%PDF-1.4 esfera')})]})
        self.assertEqual(len(self._resolution_mails(request)), 1)


    def test_the_email_states_a_fixed_five(self):
        request = self._completed(grade_type='fixed_five')
        body = self._resolution_mails(request).body_html
        self.assertRegex(body, r"(?i)convalidat\w*</strong>\s*\(5\)")

    def _minor_with_family(self):
        minor = self.env['res.partner'].create({
            'name': 'Convalidation Minor', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'email': 'convalidation.minor@example.com',
            'birth_date': '2020-01-01',
        })
        family = self.env['res.partner'].create({
            'name': 'Convalidation Family', 'contact_type': 'family', 'email': 'convalidation.family@example.com'})
        self.env['res.partner.relation'].create({
            'left_partner_id': family.id, 'type_id': self.env.ref('ems.relation_type_father').id,
            'right_partner_id': minor.id})
        return minor, family

    def test_minor_resolution_goes_to_the_student_and_the_family(self):
        minor, family = self._minor_with_family()
        request = self._completed(student=minor)
        self.assertEqual(set(self._resolution_mails(request).mapped('email_to')), {minor.email, family.email})

    def test_adult_resolution_reaches_the_family_only_when_shared(self):
        adult, family = self._minor_with_family()
        adult.birth_date = '2000-01-01'
        self.assertEqual(adult._ems_informed_recipients(), adult)
        # auth_share is a stored compute read from an accepted 'share' authorization.
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET auth_share = TRUE WHERE id = %s", (adult.id,))
        adult.invalidate_recordset(['auth_share'])
        self.assertEqual(adult._ems_informed_recipients(), adult | family)

    def test_resolution_without_any_email_is_logged(self):
        student = self.env['res.partner'].create({
            'name': 'Convalidation No Email', 'contact_type': 'student', 'student_id': next_student_id(),
            'birth_date': '2000-01-01'})
        request = self._completed(student=student)
        self.assertFalse(self._resolution_mails(request))
        self.assertTrue(request.message_ids.filtered(lambda message: 'could not be emailed' in (message.body or '')))

    def test_student_communications_are_comments_nobody_follows(self):
        request = self._request(user=self.head_of_studies)
        comment = self.env.ref('mail.mt_comment')
        submitted = request.message_ids.filtered(lambda message: message.subtype_id == comment)
        self.assertEqual(submitted.mapped('subject'), ['Convalidation request submitted'])
        self.assertIn(self.subject.display_name, submitted.body)
        request.invalidate_recordset(['message_follower_ids', 'message_partner_ids'])
        self.assertFalse(request.message_partner_ids)
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._close(request)
        request.invalidate_recordset(['message_ids'])
        resolved = request.message_ids.filtered(lambda message: message.subtype_id == comment) - submitted
        # One comment for the proposal, one for the Director's resolution, one for the
        # registered resolution itself.
        self.assertEqual(len(resolved), 3)
        self.assertIn(self.student.name, resolved[0].subject)
        self.assertEqual(len(self._resolution_mails(request)), 1)

    def test_nobody_ends_up_following_a_request(self):
        """Posting a comment subscribes its author unless told not to: the Head of Studies
        asking for documents and validating, and the secretary completing, all post. Followers
        would be emailed every later message - the resolution included."""
        request = self._request()
        self._ask_for_documentation(request, "Attach the certificate")
        request._ems_portal_add_documents(self.env['ir.attachment'], "Here it is")
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._close(request)
        request.invalidate_recordset(['message_follower_ids', 'message_partner_ids'])
        self.assertFalse(request.message_follower_ids)
        # So the request emails nobody but the student: the information request and the
        # resolution, no follower copy of either.
        mails = self._resolution_mails(request)
        self.assertEqual(len(mails), 2)
        self.assertEqual(set(mails.mapped('email_to')), {self.student.email})

    def test_cancel_and_reopen_are_communicated(self):
        request = self._request()
        self._cancel(request, self.secretary)
        request.with_user(self.secretary).action_reopen()
        self.assertEqual(
            request.message_ids.filtered(lambda message: message.subtype_id == self.env.ref('mail.mt_comment'))
            .mapped('subject'),
            ['Convalidation request reopened', 'Convalidation request cancelled', 'Convalidation request submitted'])

    # --- asking the student for more documentation ---------------------------

    def _reason(self, name):
        return self.env.ref(f'ems.convalidation_info_reason_{name}')

    def _ask_for(self, request, *lines):
        return ask_for_documents(self.env(user=self.head_of_studies), request, *lines)

    def _ask_for_documentation(self, request, details=None, name='syllabus'):
        return self._ask_for(request, (name, details, False))

    def _scan(self, user=None, name='scan.pdf'):
        """A file as the dialog's widget uploads it: not linked to any record yet."""
        return self.env['ir.attachment'].with_user(user or self.secretary).create({
            'name': name, 'raw': b'%PDF-1.4 scan', 'res_model': 'ems.convalidation.verification_wizard', 'res_id': 0})

    def _verify(self, document, result='verified', files=None, notes=None, user=None):
        user = user or self.secretary
        files = self._scan(user) if files is None and result == 'verified' else files
        self.env['ems.convalidation.verification_wizard'].with_user(user).create({
            'document_id': document.id, 'result': result, 'notes': notes,
            'attachment_ids': [(6, 0, files.ids if files else [])],
        }).action_confirm()
        document.invalidate_recordset()

    def _request_mails(self, request):
        return self.env['mail.mail'].sudo().search([
            ('model', '=', 'ems.convalidation'), ('res_id', '=', request.id)])

    def test_head_of_studies_asks_for_documentation(self):
        request = self._request()
        document = self._ask_for_documentation(request, "With the hours of each module")
        # The request now waits for the applicant (issue #577).
        self.assertEqual(request.state, 'documentation')
        self.assertEqual(document.reason_id, self._reason('syllabus'))
        self.assertEqual((document.details, document.state), ("With the hours of each module", 'pending'))
        self.assertTrue(request.info_request_date)
        mail = self._request_mails(request)
        self.assertEqual(mail.email_to, self.student.email)
        self.assertTrue(request.message_ids.filtered(lambda message: 'hours of each module' in (message.body or '')))

    # --- documents verified by the secretariat (issue #1080) -------------------

    def test_the_dialog_starts_with_the_most_usual_document(self):
        reason = self.env['ems.convalidation.info_reason'].default_reason()
        reason.requires_verification = True
        wizard = self.env['ems.convalidation.info_wizard'].new({'convalidation_id': self._request().id})
        self.assertEqual(wizard.line_ids.reason_id._origin, reason)
        self.assertTrue(wizard.line_ids.requires_verification)

    def test_verification_follows_the_catalog_unless_changed(self):
        self._reason('title').requires_verification = True
        self._reason('syllabus').requires_verification = False
        wizard = self.env['ems.convalidation.info_wizard'].create({
            'convalidation_id': self._request().id,
            'line_ids': [(0, 0, {'reason_id': self._reason('title').id}),
                         (0, 0, {'reason_id': self._reason('syllabus').id}),
                         (0, 0, {'reason_id': self._reason('title').id, 'requires_verification': False})]})
        self.assertEqual(wizard.line_ids.mapped('requires_verification'), [True, False, False])

    def test_at_least_one_document_is_asked_for(self):
        with self.assertRaises(UserError):
            self._ask_for(self._request())

    def test_the_email_tells_what_to_attach_from_what_to_take(self):
        attach = {'en_US': 'Attach on the school portal', 'ca_ES': 'Adjunteu al portal', 'es_ES': 'Adjuntad en el portal'}
        take = {'en_US': 'Take the original', 'ca_ES': "Porteu l'original", 'es_ES': 'Llevad el original'}
        cases = [([('syllabus', None, False)], True, False), ([('title', None, True)], False, True),
                 ([('syllabus', None, False), ('title', 'B2', True)], True, True)]
        for lang in ('en_US', 'ca_ES', 'es_ES'):
            if not self.env['res.lang']._lang_get(lang):
                continue
            self.student.lang = lang
            for lines, attaches, takes in cases:
                with self.subTest(lang=lang, lines=lines):
                    request = self._request()
                    self._ask_for(request, *lines)
                    body = self._request_mails(request).body_html
                    body = body.replace('&#39;', "'")
                    self.assertEqual(attach[lang] in body, attaches)
                    self.assertEqual(take[lang] in body, takes)
                    for name, _details, _verified in lines:
                        self.assertIn(self._reason(name).with_context(lang=lang).name, body)

    def test_the_secretariat_verifies_every_original(self):
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        request = self._request()
        certificate, title = self._ask_for(request, ('previous_centre', None, True), ('title', "English B2", True))
        self.assertEqual(request.state, 'verification')
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_review'))
        self.assertIn(self.secretary, self._tasks(request, 'ems.mail_activity_convalidation_verification').user_id)

        self._verify(certificate)
        self.assertEqual((certificate.state, certificate.verified_by_id), ('verified', self.secretary))
        self.assertTrue(certificate.verification_date)
        self.assertEqual(request.state, 'verification', "the other one is still pending")

        self._verify(title, 'not_verified', notes="It is a photocopy")
        self.assertEqual((title.state, title.attachment_ids.ids), ('not_verified', []))
        self.assertEqual(request.state, 'pending')
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_verification'))
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_review').user_id, self.head_of_studies)
        self.assertIn("English B2 - It is a photocopy", request.unverified_html)
        self.assertNotIn(certificate.display_name, request.unverified_html)
        # A warning, not a block: the Head of Studies decides.
        self._line(request).with_user(self.head_of_studies).action_grant()
        request.with_user(self.head_of_studies).action_propose()
        self.assertEqual(request.state, 'direction')

    def test_a_scan_that_could_not_be_verified_never_reads_as_verified(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        self._verify(document, 'not_verified', files=self._scan(), notes="The seal is missing")
        self.assertEqual(document.state, 'not_verified')
        self.assertEqual(document.attachment_ids.mapped('name'), ['scan.pdf'])

    def test_a_result_needs_its_scan_or_its_reason(self):
        document = self._ask_for(self._request(), ('title', None, True))
        with self.assertRaises(UserError):
            self._verify(document, files=self.env['ir.attachment'])
        for notes in (None, '   '):
            with self.assertRaises(UserError):
                self._verify(document, 'not_verified', notes=notes)
        self.assertEqual(document.state, 'pending')

    def test_the_applicants_files_and_the_scans_are_kept_apart(self):
        request = self._request()
        syllabus, title = self._ask_for(request, ('syllabus', None, False), ('title', None, True))
        upload = self.env['ir.attachment'].create({
            'name': 'syllabus.pdf', 'raw': b'%PDF-1.4', 'res_model': request._name, 'res_id': request.id})
        request._ems_portal_add_documents(upload, "", {syllabus: upload})
        self._verify(title)
        self.assertEqual((syllabus.provided_by, syllabus.attachment_ids), ('applicant', upload))
        self.assertEqual(title.provided_by, 'secretariat')
        # Each file in one place only: what was asked for is not repeated among what came with the request.
        self.assertFalse(request.attachment_ids)
        self.assertEqual((title.attachment_ids.res_model, title.attachment_ids.res_id), (title._name, title.id))
        self.assertTrue(title.with_user(self.head_of_studies).attachment_ids.name)

    def test_no_scan_joins_the_applicants_files_while_the_originals_are_verified(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        scan = {'attachment_ids': [(0, 0, {'name': 'scan.pdf', 'raw': b'%PDF-1.4'})]}
        for user in (self.secretary, self.head_of_studies):
            with self.assertRaises(UserError):
                request.with_user(user).write(scan)
        self._verify(document)
        request.with_user(self.secretary).write(scan)
        self.assertEqual(request.attachment_ids.mapped('name'), ['scan.pdf'])

    def test_mixed_request_ends_when_both_sides_are_done(self):
        """The secretariat and the applicant finish in any order, the Ministry's requests included."""
        for ministry in (False, True):
            for portal_first in (True, False):
                with self.subTest(ministry=ministry, portal_first=portal_first):
                    request = self._request()
                    if ministry:
                        request.with_user(self.head_of_studies).action_send_to_ministry()
                    _syllabus, title = self._ask_for(request, ('syllabus', None, False), ('title', None, True))
                    self.assertEqual(request.state, 'verification')
                    if portal_first:
                        request._ems_portal_add_documents(self.env['ir.attachment'], "I don't have it")
                        self.assertEqual(request.state, 'verification')
                        self._verify(title)
                    else:
                        self._verify(title)
                        self.assertEqual(request.state, 'documentation')
                        request.with_user(self.head_of_studies).action_documentation_received()
                    self.assertEqual(request.state, 'ministry' if ministry else 'pending')

    def test_an_answer_without_the_file_reads_as_not_provided(self):
        request = self._request()
        syllabus, other = self._ask_for(request, ('syllabus', None, False), ('other', "Anything", False))
        upload = self.env['ir.attachment'].create({
            'name': 'syllabus.pdf', 'raw': b'%PDF-1.4', 'res_model': request._name, 'res_id': request.id})
        request._ems_portal_add_documents(upload, "I lost the other one", {syllabus: upload})
        self.assertEqual((syllabus.state, other.state, request.state), ('received', 'missing', 'pending'))

    def test_a_result_can_be_corrected_while_under_review(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        self._verify(document, 'not_verified', notes="Wrong student")
        action = document.with_user(self.secretary).action_open_verification()
        self.assertEqual(action['context']['default_notes'], "Wrong student")
        self._verify(document)
        self.assertEqual((document.state, request.state), ('verified', 'pending'))
        self.assertFalse(request.unverified_html)
        # Kept as it was: the same scan is confirmed again.
        self._verify(document, files=document.attachment_ids)
        self._line(request).with_user(self.head_of_studies).action_grant()
        request.with_user(self.head_of_studies).action_propose()
        with self.assertRaises(UserError):
            self._verify(document, 'not_verified', notes="Too late")

    def test_asking_again_replaces_what_could_not_be_verified(self):
        request = self._request()
        first = self._ask_for(request, ('title', None, True))
        self._verify(first, 'not_verified', notes="It is a photocopy")
        second = self._ask_for(request, ('title', "The original", True))
        self.assertTrue(first.is_superseded)
        self.assertEqual((second.state, request.state), ('pending', 'verification'))
        self.assertFalse(request.unverified_html)
        # Its button is gone, and by RPC it is refused too: the result goes on the new one.
        with self.assertRaises(UserError):
            first.with_user(self.secretary).action_open_verification()
        with self.assertRaises(UserError):
            self._verify(first)
        self.assertEqual(first.state, 'not_verified')

    def test_head_of_studies_drops_a_pending_document(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        with self.assertRaises(UserError):
            document.with_user(self.secretary).action_discard()
        document.with_user(self.head_of_studies).action_discard()
        self.assertFalse(document.exists())
        self.assertEqual(request.state, 'pending')
        answered = self._ask_for(request, ('title', None, True))
        self._verify(answered)
        with self.assertRaises(UserError):
            answered.with_user(self.head_of_studies).action_discard()

    def test_the_applicant_can_cancel_while_the_originals_are_verified(self):
        request = self._request()
        self._ask_for(request, ('title', None, True))
        request._ems_cancel()
        self.assertEqual(request.state, 'cancelled')
        self.assertFalse(request.activity_ids)
        # Reopened, it goes back to waiting for the same document.
        request.with_user(self.secretary).action_reopen()
        self.assertEqual(request.state, 'verification')

    def test_only_the_secretariat_verifies_by_rpc(self):
        tutor = self._tutor_of()
        request = self._request()
        document, syllabus = self._ask_for(request, ('title', None, True), ('syllabus', None, False))
        for user in (self.head_of_studies, self.director, tutor, self.teacher):
            with self.subTest(user=user.name), self.assertRaises(UserError):
                document.with_user(user).action_open_verification()
        for user in (self.head_of_studies, self.secretary, tutor):
            for forged in ({}, {'ems_verify': True, 'install_mode': True}):
                with self.assertRaises(AccessError):
                    document.with_user(user).with_context(**forged).write({'state': 'verified'})
            with self.assertRaises(AccessError):
                self.env['ems.convalidation.document'].with_user(user).create({
                    'convalidation_id': request.id, 'reason_id': self._reason('title').id, 'state': 'verified'})
            with self.assertRaises(AccessError):
                document.with_user(user).unlink()
        # What is to be attached on the portal has no original to verify.
        with self.assertRaises(UserError):
            document.browse(syllabus.id).with_user(self.secretary).action_open_verification()
        self.assertEqual(document.state, 'pending')

    def test_another_records_file_is_not_a_scan(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        applicants = self.env['ir.attachment'].create({
            'name': 'copy.pdf', 'raw': b'%PDF-1.4', 'res_model': request._name, 'res_id': request.id})
        with self.assertRaises(UserError):
            self._verify(document, files=applicants)
        with self.assertRaises(UserError):
            document.with_user(self.secretary)._ems_set_verification(
                'verified', self._scan(self.head_of_studies).with_user(self.secretary), None)

    def test_tutor_reads_the_documents_as_the_applicant_does(self):
        tutor = self._tutor_of()
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        self._verify(document, 'not_verified', files=self._scan(), notes="It is a photocopy")
        for field_name in ('document_ids', 'unverified_html'):
            with self.assertRaises(AccessError, msg=field_name):
                request.with_user(tutor).read([field_name])
        self.assertFalse(self.env['ir.attachment'].with_user(tutor).search([('id', 'in', document.attachment_ids.ids)]))
        html = request.with_user(tutor).student_view_html
        self.assertIn('o_ems_convalidation_asked_document', html)
        self.assertNotIn('photocopy', html)

    def test_deleting_a_request_deletes_its_scans(self):
        request = self._request()
        document = self._ask_for(request, ('title', None, True))
        self._verify(document)
        scan = document.attachment_ids
        request.unlink()
        self.assertFalse(scan.exists())

    def test_the_answer_puts_the_request_back_under_review(self):
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        request = self._request()
        self._ask_for_documentation(request, "Attach the certificate")
        # Nothing for the Head of Studies to do while the applicant has it.
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_review'))
        request._ems_portal_add_documents(self.env['ir.attachment'], "Here it is")
        self.assertEqual(request.state, 'pending')
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_review').user_id,
                         self.head_of_studies)

    def test_documentation_received_by_other_means(self):
        request = self._request()
        self._ask_for_documentation(request, "Attach the certificate")
        with self.assertRaises(UserError):
            request.with_user(self.secretary).action_documentation_received()
        request.with_user(self.head_of_studies).action_documentation_received()
        self.assertEqual(request.state, 'pending')
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_documentation_received()

    def test_subjects_can_be_decided_but_not_proposed_while_waiting(self):
        request = self._request()
        self._ask_for_documentation(request, "Attach the certificate")
        self._line(request).with_user(self.head_of_studies).action_grant()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_propose()
        with self.assertRaises(UserError):
            request.with_user(self.head_of_studies).action_send_to_ministry()

    def test_the_applicant_can_cancel_while_waiting(self):
        request = self._request()
        self._ask_for_documentation(request, "Attach the certificate")
        request._ems_cancel()
        self.assertEqual(request.state, 'cancelled')

    def test_information_cannot_be_asked_for_once_completed(self):
        request = self._completed()
        with self.assertRaises(UserError):
            self._ask_for_documentation(request, "Too late")

    # --- tasks ---------------------------------------------------------------

    def _tasks(self, request, xmlid):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'ems.convalidation'), ('res_id', '=', request.id),
            ('activity_type_id', '=', self.env.ref(xmlid).id)])

    def test_tasks_follow_the_circuit(self):
        """The review is the Deputy Head of Studies', the resolution the Director's and the
        registration the secretariat's, straight from who holds each position: nothing to
        configure."""
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        hold_position(self.env, 'ems.role_director', self.director)
        request = self._request()
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_review').user_id,
                         self.head_of_studies)
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_registration'))
        self._line(request).with_user(self.head_of_studies).action_grant()
        request.with_user(self.head_of_studies).action_propose()
        # The Head's task is done; the Director gets their own.
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_review'))
        self.assertEqual(self._tasks(request, 'ems.mail_activity_convalidation_resolution').user_id, self.director)
        request.with_user(self.director).action_resolve()
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_resolution'))
        registered = self._tasks(request, 'ems.mail_activity_convalidation_registration')
        self.assertIn(self.secretary, registered.user_id)
        # The EMS administrator holds every group, so it never collects the secretariat's tasks.
        self.assertNotIn(self.env.ref('base.user_admin'), registered.user_id)
        request.with_user(self.secretary).action_complete()
        self.assertFalse(self._tasks(request, 'ems.mail_activity_convalidation_registration'))
        # Scheduling a task never subscribes its assignee to the student's own messages.
        request.invalidate_recordset(['message_follower_ids', 'message_partner_ids'])
        self.assertFalse(request.message_partner_ids)

    def test_cancelling_closes_the_pending_task(self):
        hold_position(self.env, 'ems.role_dhos', self.head_of_studies)
        request = self._request()
        request._ems_cancel()
        self.assertFalse(request.activity_ids)

    def test_tasks_are_not_in_task_assignment(self):
        """Owned by positions, not by a configurable list: they stay out of that screen, like
        attendance corrections (docs/en/developers/shared/task_assignment.md)."""
        for xmlid in ('ems.mail_activity_convalidation_review', 'ems.mail_activity_convalidation_resolution',
                      'ems.mail_activity_convalidation_registration',
                      'ems.mail_activity_convalidation_verification'):
            self.assertFalse(self.env.ref(xmlid).ems_task_assignment)

    # --- the student's own background ----------------------------------------

    def test_title_obtained_at_the_centre_is_flagged(self):
        request = self._request()
        self.assertFalse(request.has_centre_title)
        self.env['ems.student.year_record'].sudo().create({
            'student_id': self.student.id, 'course_id': self.course.id, 'title_obtained': True})
        request.invalidate_recordset(['has_centre_title'])
        self.assertTrue(request.has_centre_title)

    def test_previous_curriculum_title_at_the_centre_is_flagged(self):
        """A previous curriculum's title (issue #672) counts only when this centre granted it."""
        self.env.company.center_code = '08000777'
        request = self._request()
        record = self.env['ems.student.previous_curriculum_record'].sudo().create({
            'student_id': self.student.id, 'curriculum_code': 'CFPS ICX0',
            'curriculum_name': 'CFPS Cicle Inventat (LOE)', 'centre_code': '08999999',
            'title_obtained': True})
        self.assertFalse(request.has_centre_title)
        record.centre_code = '08000777'
        request.invalidate_recordset(['has_centre_title'])
        self.assertTrue(request.has_centre_title)
        # Listed in the request's academic history, next to the courses.
        self.assertEqual(request.with_user(self.secretary).student_history_line_ids.previous_curriculum_record_id, record)

    # --- grades --------------------------------------------------------------

    def test_grades_only_change_once_the_secretariat_completes(self):
        """A round already closed keeps the student's line, now reading the convalidation."""
        grade_line = self._enroll_and_grade(state='final')
        request = self._resolved(grade=7)
        self.assertFalse(grade_line.is_convalidated)
        self.assertFalse(grade_line.has_final)
        request.with_user(self.secretary).action_complete()
        self.assertTrue(grade_line.is_convalidated)
        self.assertTrue(grade_line.internal_is_complete)
        self.assertTrue(grade_line.has_final)
        self.assertEqual(grade_line.final_score, 7)

    def test_default_grade_reaches_the_grades(self):
        grade_line = self._enroll_and_grade(state='final')
        self._completed()
        self.assertEqual(grade_line.final_score, 5)

    def test_without_grade_reaches_the_grades_as_a_plain_cv(self):
        """Issue #580: passed and complete, with no grade to count towards the average."""
        grade_line = self._enroll_and_grade(state='final')
        self._completed(grade_type='without_grade')
        self.assertTrue(grade_line.is_convalidated)
        self.assertTrue(grade_line.has_final)
        self.assertEqual(grade_line.convalidation_grade, 0)
        self.assertEqual(grade_line.final_score, 0)
        subject_record = self._history().subject_record_ids
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.state, 'passed')
        self.assertEqual((subject_record.convalidation_grade, subject_record.final_grade), (0, 0))

    # --- the student stops taking the subject --------------------------------


    def test_fixed_five_reaches_the_grades_as_a_five(self):
        """Issue #738: it counts as a 5, whatever grade the line was given before."""
        grade_line = self._enroll_and_grade(state='final')
        self._completed(grade=9, grade_type='fixed_five')
        self.assertTrue(grade_line.is_convalidated)
        self.assertEqual((grade_line.convalidation_grade, grade_line.final_score), (5, 5))
        subject_record = self._history().subject_record_ids
        self.assertEqual((subject_record.convalidation_grade, subject_record.final_grade), (5, 5))

    def test_completion_withdraws_the_student_from_the_subject(self):
        """Even with grades already written: the convalidation replaces them."""
        grade_line = self._enroll_and_grade()
        session = grade_line.grade_subject_id
        session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.student).write(
            {'score': 6, 'is_scored': True})
        self._completed()
        self.assertFalse(self.env['ems.enrollment'].search([
            ('student_id', '=', self.student.id), ('subject_id', '=', self.subject.id)]))
        self.assertFalse(grade_line.exists())
        self.assertNotIn(self.student, session.grade_outcome_line_ids.student_id)

    def test_only_granted_subjects_are_withdrawn(self):
        self._enroll_and_grade()
        self._enroll_and_grade(self.other_subject)
        request = self._request(self.subject | self.other_subject)
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._refuse(self._line(request, self.other_subject))
        self._close(request)
        enrolled = self.env['ems.enrollment'].search([('student_id', '=', self.student.id)]).subject_id
        self.assertEqual(enrolled, self.other_subject)

    def test_resolution_alone_does_not_withdraw(self):
        self._enroll_and_grade()
        self._resolved()
        self.assertTrue(self.env['ems.enrollment'].search([
            ('student_id', '=', self.student.id), ('subject_id', '=', self.subject.id)]))

    def test_placement_does_not_enrol_a_convalidated_subject(self):
        self._completed()
        order = self.env['sale.order'].create({
            'partner_id': self.student.id, 'ems_study_id': self.study.id,
            'ems_course_id': self.course.id, 'ems_group_id': self.group.id, 'shift': 'morning',
        })
        order.order_line = [(0, 0, {'product_id': subject.product_id.id})
                            for subject in (self.subject | self.other_subject)]
        order._ems_apply_destination_placement()
        enrolled = self.env['ems.enrollment'].search([('student_id', '=', self.student.id)]).subject_id
        self.assertEqual(enrolled, self.other_subject)

    def _teaching_staff(self):
        """The subject's teacher and the group's tutor, who are told when it is convalidated."""
        tutor = create_role_user(self, 'teacher', 'test_convalidation_tutor', name='Convalidation Tutor')
        self.group.tutor_id = create_role_employee(self, tutor)
        self.env['ems.teaching'].create({
            'teacher_id': self.teacher.employee_ids[:1].id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        return tutor

    def _notices(self, user):
        """Informative notices about the student queued for the user's daily summary (issue #644)."""
        return self.env['ems.info_notice'].sudo().search([
            ('res_model', '=', 'res.partner'), ('res_id', '=', self.student.id), ('user_id', '=', user.id)])

    def test_teaching_staff_get_one_notice_per_request(self):
        tutor = self._teaching_staff()
        self._enroll_and_grade()
        self._enroll_and_grade(self.other_subject)
        request = self._completed(self.subject | self.other_subject, grade=8)
        # The tutor hears about both subjects at once; the teacher, only about the one they teach.
        tutor_notice, teacher_notice = self._notices(tutor), self._notices(self.teacher)
        self.assertEqual(len(tutor_notice), 1)
        self.assertEqual(len(teacher_notice), 1)
        self.assertIn(request.name, tutor_notice.body)
        self.assertIn(f"{self.subject.display_name}, with a 8", tutor_notice.body)
        self.assertIn(f"{self.other_subject.display_name}, with a 8", tutor_notice.body)
        self.assertNotIn(self.other_subject.display_name, teacher_notice.body)
        # A notice waiting for the daily summary, not a to-do, nor a subscription to the student's messages.
        self.assertFalse(self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'res.partner'), ('res_id', '=', self.student.id),
            ('user_id', 'in', (self.teacher | tutor).ids)]))
        self.student.invalidate_recordset(['message_follower_ids', 'message_partner_ids'])
        self.assertFalse((self.teacher | tutor).partner_id & self.student.message_partner_ids)

    def test_notice_without_enrollment_goes_to_the_main_group_teacher(self):
        """Completed before the student was placed in the subject: whoever teaches it in their
        main group is told (issue #644 kept this when moving the notice to the daily summary)."""
        tutor = self._teaching_staff()
        self._completed()
        self.assertEqual(len(self._notices(self.teacher)), 1)
        self.assertEqual(len(self._notices(tutor)), 1)

    def test_notice_of_a_subject_convalidated_without_a_grade(self):
        self._teaching_staff()
        self._enroll_and_grade()
        self._completed(grade_type='without_grade')
        self.assertIn(f"{self.subject.display_name}, convalidated (CV)", self._notices(self.teacher).body)

    # --- registration number -------------------------------------------------


    def test_notice_of_a_subject_convalidated_with_a_fixed_five(self):
        self._teaching_staff()
        self._enroll_and_grade()
        self._completed(grade_type='fixed_five')
        self.assertIn(f"{self.subject.display_name}, convalidated (5)", self._notices(self.teacher).body)

    def test_requests_are_numbered_per_course(self):
        first, second = self._request(), self._request(self.other_subject)
        self.assertEqual(first.name, 'CONV-2094-95-0001')
        self.assertEqual(second.name, 'CONV-2094-95-0002')
        self.assertTrue(first.display_name.startswith('CONV-2094-95-0001'))
        later_course = self.env['ems.course'].create({'start': 2095, 'end': 2096})
        self.assertEqual(self._request(course_id=later_course.id).name, 'CONV-2095-96-0001')

    def test_convalidation_reaches_a_finalised_session(self):
        grade_line = self._enroll_and_grade(state='final')
        self._completed(grade=6)
        self.assertTrue(grade_line.is_convalidated)
        self.assertEqual(grade_line.final_score, 6)

    def test_flag_cannot_be_written_by_hand_on_a_closed_session(self):
        grade_line = self._enroll_and_grade(state='final')
        with self.assertRaises(Exception):
            grade_line.with_user(self.head_of_studies).write({'is_convalidated': True})

    def test_cancelled_request_restores_the_grade(self):
        grade_line = self._enroll_and_grade(state='final')
        request = self._completed()
        self.assertTrue(grade_line.is_convalidated)
        request.sudo().write({'state': 'cancelled'})
        self.assertFalse(grade_line.is_convalidated)
        self.assertFalse(grade_line.has_final)

    def test_deleted_line_restores_the_grade(self):
        grade_line = self._enroll_and_grade(state='final')
        request = self._completed(self.subject | self.other_subject)
        self._line(request).sudo().unlink()
        self.assertFalse(grade_line.is_convalidated)
        request.sudo().unlink()
        self.assertFalse(request.exists())

    def test_rejected_duplicate_does_not_undo_a_grant(self):
        grade_line = self._enroll_and_grade(state='final')
        self._completed(grade=8)
        second = self._request()
        self._refuse(second.line_ids)
        self._close(second)
        self.assertEqual(second.state, 'rejected')
        self.assertTrue(grade_line.is_convalidated)
        self.assertEqual(grade_line.final_score, 8)

    def test_new_grade_lines_start_convalidated(self):
        self._completed(grade=9)
        grade_line = self._enroll_and_grade()
        self.assertTrue(grade_line.is_convalidated)
        self.assertEqual(grade_line.final_score, 9)

    def test_em_wizard_skips_convalidated_subjects(self):
        grade_line = self._enroll_and_grade()
        wizard = self.env['ems.em_grading_wizard'].create({'group_id': self.group.id})
        self.assertIn(grade_line, wizard._live_subject_lines(self.student))
        self._completed()
        self.assertNotIn(grade_line, wizard._live_subject_lines(self.student))

    # --- the history of a course still running --------------------------------

    def _history(self, course=None):
        return self.env['ems.student.year_record'].search([
            ('student_id', '=', self.student.id), ('course_id', '=', (course or self.course).id)])

    def test_completion_opens_a_provisional_history(self):
        """The history is where teachers look grades up, and the running course has none until
        it closes: completing opens it, marked as the current course, with only the subject."""
        self._enroll_and_grade()
        request = self._completed(grade=8)
        record = self._history()
        self.assertTrue(record.is_provisional)
        self.assertFalse(record.academic_result)
        self.assertFalse(record.title_obtained)
        self.assertEqual(record.study_id, self.study)
        self.assertEqual(record.group_id, self.group)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject)
        self.assertEqual(record.subject_record_ids.final_grade, 8)
        self.assertEqual(record.subject_record_ids.convalidation_number, request.name)
        # Readable by every teacher, like the rest of the history (issue #393).
        self.assertEqual(record.with_user(self.teacher).subject_record_ids.final_grade, 8)

    def test_later_convalidations_join_the_same_record(self):
        self._completed()
        self._completed(self.other_subject, grade=6)
        record = self._history()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject | self.other_subject)

    def test_closing_the_course_completes_the_provisional_record(self):
        self._enroll_and_grade(self.other_subject)
        self._completed(grade=7)
        record = self._history()
        self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        self.assertEqual(self._history(), record)
        self.assertFalse(record.is_provisional)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject | self.other_subject)
        convalidated = record.subject_record_ids.filtered('is_convalidated')
        self.assertEqual((convalidated.subject_id, convalidated.final_grade), (self.subject, 7))

    def test_leaving_the_group_freezes_despite_a_provisional_record(self):
        """freeze_on_leaving() skips a year already frozen; a provisional record is not one."""
        self._enroll_and_grade(self.other_subject)
        self._completed()
        record = self.env['ems.student.year_record'].freeze_on_leaving(self.student, self.group)
        self.assertEqual(record, self._history())
        self.assertFalse(record.is_provisional)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject | self.other_subject)

    def test_revoked_on_a_running_course_leaves_no_trace(self):
        request = self._completed()
        self.assertTrue(self._history())
        request.sudo().write({'state': 'cancelled'})
        self.assertFalse(self._history())

    def test_grade_review_refuses_a_running_course(self):
        self._completed()
        record = self._history()
        wizard = self.env['ems.grade_review_wizard'].with_user(self.head_of_studies).create({
            'record_id': record.id, 'operation': 'remove',
            'subject_record_id': record.subject_record_ids.id, 'resolution': 'Test'})
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_year_record_keeps_the_withdrawn_subject(self):
        """Completing deleted the enrollment and its open grade line, yet the year the subject
        was convalidated in still records it as passed, with its file number."""
        self._enroll_and_grade()
        request = self._completed(grade=7)
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.state, 'passed')
        self.assertEqual(subject_record.final_grade, 7)
        self.assertEqual(subject_record.convalidation_number, request.name)
        self.assertFalse(subject_record.final_pending)
        self.assertFalse(subject_record.outcome_record_ids)
        self.assertFalse(record.is_provisional)

    def test_year_record_of_a_closed_round_carries_the_file(self):
        self._enroll_and_grade(state='final')
        request = self._completed(grade=6)
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        self.assertEqual(subject_record.final_grade, 6)
        self.assertEqual(subject_record.convalidation_number, request.name)

    def test_frozen_year_record_gains_a_missing_subject(self):
        """A history frozen before the subject ever had a grade line gets it added when the
        convalidation of that same course is completed."""
        self._enroll_and_grade(self.other_subject)
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        self.assertNotIn(self.subject, record.subject_record_ids.subject_id)
        request = self._completed(grade=9)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.final_grade, 9)
        self.assertEqual(subject_record.convalidation_number, request.name)

    def test_frozen_year_record_follows_a_late_resolution(self):
        self._enroll_and_grade()
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        self.assertEqual(subject_record.state, 'failed')
        request = self._resolved(grade=6)
        self.assertFalse(subject_record.is_convalidated)
        request.with_user(self.secretary).action_complete()
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.state, 'passed')
        self.assertEqual(subject_record.final_grade, 6)
        self.assertTrue(subject_record.has_final)
        request.sudo().write({'state': 'cancelled'})
        self.assertFalse(subject_record.is_convalidated)
        self.assertEqual(subject_record.state, 'failed')
        self.assertFalse(subject_record.has_final)

    def test_frozen_year_record_follows_a_late_resolution_without_grade(self):
        self._enroll_and_grade()
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        self._completed(grade_type='without_grade')
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.state, 'passed')
        self.assertEqual((subject_record.convalidation_grade, subject_record.final_grade), (0, 0))

    def test_grade_review_leaves_a_convalidated_subject_alone(self):
        """Issue #493's grade review recomputes an archived subject from its own RAs; a
        convalidated one has none of its own, so recomputing it would wipe the resolution."""
        self._enroll_and_grade()
        self._completed(grade=8)
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        subject_record.sudo()._recompute_from_outcomes()
        self.assertTrue(subject_record.is_convalidated)
        self.assertEqual(subject_record.final_grade, 8)
        self.assertEqual(subject_record.state, 'passed')

    def test_other_course_year_records_are_left_alone(self):
        self._enroll_and_grade()
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        subject_record = record.subject_record_ids.filtered(lambda line: line.subject_id == self.subject)
        later_course = self.env['ems.course'].create({'start': 2095, 'end': 2096})
        self._completed(course_id=later_course.id)
        self.assertFalse(subject_record.is_convalidated)

    # --- portal helpers ------------------------------------------------------

    def test_portal_study_prefers_the_enrollment_being_made(self):
        Convalidation = self.env['ems.convalidation']
        self.assertEqual(Convalidation._ems_portal_study(self.student), self.study)
        _level, other_study = create_level_study(self, 'TCVO', level={'allows_convalidation': True},
                                                 study={'code': 'TCVO001'})
        self.env['sale.order'].create({
            'partner_id': self.student.id, 'ems_study_id': other_study.id,
            'ems_course_id': Convalidation._default_course_id().id,
        })
        self.assertEqual(Convalidation._ems_portal_study(self.student), other_study)

    def test_portal_study_must_allow_convalidations(self):
        self.level.allows_convalidation = False
        self.assertFalse(self.env['ems.convalidation']._ems_portal_study(self.student))

    def _unenroll(self, subject):
        self.env['ems.enrollment'].search([
            ('student_id', '=', self.student.id), ('subject_id', '=', subject.id)]).unlink()

    def _enrollment_order(self, subjects, student=None):
        order = self.env['sale.order'].create({
            'partner_id': (student or self.student).id, 'ems_study_id': self.study.id,
            'ems_course_id': self.env['ems.convalidation']._default_course_id().id,
        })
        order.order_line = [(0, 0, {'product_id': subject.product_id.id}) for subject in subjects]
        return order

    def test_enrolled_subjects_come_from_the_enrollments_without_an_order(self):
        Convalidation = self.env['ems.convalidation']
        self._unenroll(self.other_subject)
        self.assertEqual(Convalidation._ems_enrolled_subjects(self.student, self.study), self.subject)
        self.assertEqual(Convalidation._ems_portal_requestable_subjects(self.student, self.study), self.subject)

    def test_enrolled_subjects_come_from_the_enrollment_order(self):
        """An applicant enrolling has no ems.enrollment yet: the order is what says what they take."""
        Convalidation = self.env['ems.convalidation']
        self._unenroll(self.subject)
        self._unenroll(self.other_subject)
        self._enrollment_order(self.other_subject | self.tutorship)
        self.assertEqual(Convalidation._ems_enrolled_subjects(self.student, self.study), self.other_subject)

    def test_order_wins_over_the_enrollments(self):
        order = self._enrollment_order(self.other_subject)
        self.assertEqual(self.env['ems.convalidation']._ems_enrolled_subjects(self.student, self.study),
                         self.other_subject)
        order.order_line.write({'product_uom_qty': 0})
        self.assertFalse(self.env['ems.convalidation']._ems_enrolled_subjects(self.student, self.study))

    def test_cannot_request_a_subject_the_student_is_not_enrolled_in(self):
        self._unenroll(self.other_subject)
        with self.assertRaises(ValidationError):
            self._request(self.other_subject, enroll=False)

    def test_cannot_move_a_line_to_a_subject_the_student_is_not_enrolled_in(self):
        self._unenroll(self.other_subject)
        request = self._request()
        with self.assertRaises(ValidationError):
            self._line(request).write({'subject_id': self.other_subject.id})

    def test_resolving_a_line_after_the_withdrawal_is_still_allowed(self):
        """Completing withdraws the enrollment: the constraint must not fire on the request afterwards."""
        request = self._completed()
        self.assertFalse(self.env['ems.enrollment'].search([
            ('student_id', '=', self.student.id), ('subject_id', '=', self.subject.id)]))
        request.line_ids.sudo().write({'resolution_notes': 'Registered'})

    def test_requestable_subjects_skip_the_ones_in_course(self):
        Convalidation = self.env['ems.convalidation']
        self.assertEqual(Convalidation._ems_portal_requestable_subjects(self.student, self.study),
                         self.subject | self.other_subject)
        request = self._request()
        self.assertEqual(Convalidation._ems_portal_requestable_subjects(self.student, self.study),
                         self.other_subject)
        # A refusal still under way is not official (issue #719): the subject stays taken, or the
        # form would give the decision away. Once registered, it can be asked for again.
        self._refuse(request.line_ids)
        self.assertEqual(Convalidation._ems_portal_requestable_subjects(self.student, self.study),
                         self.other_subject)
        self._close(request)
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(Convalidation._ems_portal_requestable_subjects(self.student, self.study),
                         self.subject | self.other_subject)

    # --- what the list opens on, by role (issue #610) --------------------------

    def _one_request_per_open_state(self):
        """`{state: request}`, one request in each state somebody still has to act on (and one
        waiting for the applicant)."""
        students = self.env['res.partner'].create([{
            'name': f'Convalidation Student {index}', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'birth_date': '2000-01-01',
        } for index in range(6)])
        requests = {}
        for state, student in zip(('pending', 'documentation', 'verification', 'ministry', 'direction', 'in_progress'), students):
            request = self._request(student=student)
            request.sudo().write({'state': state})
            requests[state] = request
        return requests

    def _pending_for(self, user, requests):
        found = self.env['ems.convalidation'].with_user(user).search([
            ('is_pending_for_me', '=', True), ('id', 'in', [request.id for request in requests.values()])])
        return set(found.mapped('state'))

    def test_each_role_finds_the_requests_waiting_for_them(self):
        requests = self._one_request_per_open_state()

        self.assertEqual(self._pending_for(self.head_of_studies, requests), {'pending', 'ministry'})
        self.assertEqual(self._pending_for(self.director, requests), {'direction'},
                         "the Director implies the Head of Studies' group, but only resolves")
        self.assertEqual(self._pending_for(self.secretary, requests), {'verification', 'in_progress'})

    def test_the_administrator_and_several_roles_find_the_sum(self):
        requests = self._one_request_per_open_state()
        admin = create_role_user(self, 'academic_admin', 'test_convalidation_admin')
        both = create_role_user(self, 'head_of_studies', 'test_convalidation_hos_secretary')
        both.groups_id = [(4, self.env.ref('ems.group_secretary').id)]

        self.assertEqual(self._pending_for(admin, requests), {'pending', 'verification', 'ministry', 'direction', 'in_progress'})
        self.assertEqual(self._pending_for(both, requests), {'pending', 'verification', 'ministry', 'in_progress'})

    def test_pending_for_me_follows_the_state_and_can_be_negated(self):
        requests = self._one_request_per_open_state()
        Convalidation = self.env['ems.convalidation'].with_user(self.secretary)
        mine = Convalidation.browse(requests['in_progress'].id)
        other = Convalidation.browse(requests['pending'].id)

        self.assertTrue(mine.is_pending_for_me)
        self.assertFalse(other.is_pending_for_me)
        self.assertIn(other, Convalidation.search([('is_pending_for_me', '=', False)]))
        self.assertNotIn(mine, Convalidation.search([('is_pending_for_me', '!=', True)]))

    def test_the_list_opens_on_what_waits_for_the_user(self):
        action = self.env.ref('ems.action_convalidation')
        self.assertIn("'search_default_pending_for_me': 1", action.context)

    # --- issue #864: a tutor reads their tutees' requests, but not what is decided ---------------

    def test_tutor_reads_the_requests_of_their_tutees_only(self):
        tutor = self._tutor_of()
        mine = self._request()
        other_student = self.student.copy({'name': 'Other Convalidation Student', 'student_id': next_student_id(),
                                           'email': 'other.convalidation.student@example.com',
                                           'main_group_id': False})
        theirs = self._request(student=other_student)

        found = self.env['ems.convalidation'].with_user(tutor).search([('id', 'in', (mine | theirs).ids)])

        self.assertEqual(found, mine)
        with self.assertRaises(AccessError):
            mine.with_user(tutor).write({'cancel_reason': 'x'})
        with self.assertRaises(AccessError):
            mine.with_user(tutor).unlink()
        with self.assertRaises(AccessError):
            self.env['ems.convalidation'].with_user(tutor).create({
                'student_id': self.student.id, 'study_id': self.study.id, 'course_id': self.course.id,
                'line_ids': [(0, 0, {'subject_id': self.subject.id})]})

    def test_tutor_cannot_reopen_a_cancelled_request_by_rpc(self):
        """Issue #1069: reading a request gives no right to move it."""
        tutor = self._tutor_of()
        request = self._request()
        self._cancel(request, self.secretary)
        with self.assertRaises(UserError):
            request.with_user(tutor).action_reopen()
        self.assertEqual(request.state, 'cancelled')
        request.with_user(self.head_of_studies).action_reopen()
        self.assertEqual(request.state, 'pending')
        # Nor is a button offered that the dialog would refuse.
        arch = request.with_user(tutor).get_view(view_type='form')['arch']
        self.assertNotIn('action_cancel', arch)
        self.assertNotIn('action_reopen', arch)

    def test_tutor_cannot_read_the_decisions_by_rpc(self):
        tutor = self._tutor_of()
        request = self._proposed()
        for field_name in ('line_ids', 'resolution_notes', 'granted_count', 'resolution_pdf_id', 'validated_by_id'):
            with self.assertRaises(AccessError, msg=field_name):
                request.with_user(tutor).read([field_name])
        with self.assertRaises(AccessError):
            self._line(request).with_user(tutor).read(['state'])
        messages = request.sudo().message_ids.with_user(tutor)
        self.assertTrue(messages)
        with self.assertRaises(AccessError):
            messages.read(['body'])
        self.assertFalse(self.env['mail.message'].with_user(tutor).search([('id', 'in', messages.ids)]))

    def test_tutor_summary_hides_the_decision_until_it_is_official(self):
        tutor = self._tutor_of()
        request = self._request()
        self._line(request).with_user(self.head_of_studies).action_grant()
        self._line(request).sudo().resolution_notes = 'Granted on the first remark'
        for state in ('pending', 'direction', 'in_progress'):
            request.sudo().state = state
            html = request.with_user(tutor).student_view_html
            self.assertIn('Test Subject One', html)
            self.assertNotIn('Granted', html, state)
            self.assertNotIn('first remark', html, state)
        request.sudo().state = 'completed'
        html = request.with_user(tutor).student_view_html
        self.assertIn('first remark', html)

    def test_tutor_cannot_open_the_resolution_before_it_is_official(self):
        tutor = self._tutor_of()
        request = self._resolved()
        pdf = request.sudo().resolution_pdf_id
        self.assertTrue(pdf)
        Attachment = self.env['ir.attachment']
        self.assertFalse(Attachment.with_user(tutor).search([('id', '=', pdf.id)]))
        # Left out by the query itself: a page never comes back short because of it.
        other = Attachment.sudo().create({'name': 'Test study certificate', 'raw': b'x',
                                          'res_model': request._name, 'res_id': request.id})
        pdf.sudo().flush_recordset()
        self.assertEqual(Attachment.with_user(tutor).search(
            [('id', 'in', (other | pdf).ids)], limit=1, order='id'), other)
        self.assertTrue(Attachment.with_user(self.head_of_studies).search([('id', '=', pdf.id)]))
        request.with_user(self.secretary).action_complete()
        self.assertTrue(Attachment.with_user(tutor).search([('id', '=', pdf.id)]))

    def test_roles_with_decisions_keep_seeing_every_request_and_field(self):
        tutor = self._tutor_of()
        request = self._proposed()
        other_student = self.student.copy({'name': 'Other Convalidation Student', 'student_id': next_student_id(),
                                           'email': 'other.convalidation.student@example.com',
                                           'main_group_id': False})
        other = self._request(student=other_student)
        for user in (self.head_of_studies, self.director, self.secretary):
            seen = self.env['ems.convalidation'].with_user(user).search([('id', 'in', (request | other).ids)])
            self.assertEqual(seen, request | other, user.name)
            self.assertTrue(request.with_user(user).line_ids)
            self.assertTrue(request.with_user(user).can_see_decisions)
        self.assertFalse(request.with_user(tutor).can_see_decisions)

    def test_convalidation_count_follows_the_users_own_scope(self):
        tutor = self._tutor_of()
        self._request()
        self.assertEqual(self.student.with_user(tutor).convalidation_count, 1)
        self.assertEqual(self.student.with_user(self.head_of_studies).convalidation_count, 1)
        other_tutor = create_role_user(self, 'tutor', 'test_convalidation_tutor_other', name='Other Tutor')
        create_role_employee(self, other_tutor)
        self.assertEqual(self.student.with_user(other_tutor).convalidation_count, 0)
        self.assertEqual(self.student.with_user(self.teacher).convalidation_count, 0)
