import base64

from odoo.tests import HttpCase, tagged

from .common import grade_subject_form_url, mock_outgoing_email, next_student_id
from .test_portal_convalidation import create_portal_convalidation_fixtures


@tagged('post_install', '-at_install')
class TestConvalidationTour(HttpCase):
    """Issues #276 and #529 - proves every screen convalidations reach renders in a browser, each
    one for the least-privileged role that uses it: the request list/form for every step of the
    circuit (Head of Studies, Ministry, Director, secretariat), the student form's stat button, CV in both
    grade views (the teacher who is also the group's tutor) and the portal page, where the
    student files a request and answers with more documentation. Logic is covered by
    test_convalidation.py and test_portal_convalidation.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_portal_convalidation_fixtures(cls)
        # The reason the refusal dialog preselects: first by order whatever reasons the database
        # already holds (a centre adds its own).
        cls.env.ref('ems.convalidation_rejection_reason_contents').sequence = 0
        # Issue #1080: the one the documentation dialog starts with, and another to add.
        cls.usual_document, cls.other_document = cls.env['ems.convalidation.info_reason'].create([
            {'name': 'Usual tour document', 'sequence': -10},
            {'name': 'Other tour document', 'sequence': -9, 'requires_verification': True}])
        # Issue #657: the request shows both, to the Head of Studies and the secretariat.
        cls.student.document_id = '00000657T'
        cls.env['ems.student.year_record'].create({
            'student_id': cls.student.id, 'course_id': cls.env['ems.course'].create({'start': 2092, 'end': 2093}).id,
            'study_name': 'Previous Study (Convalidation)', 'is_external': True,
        })
        cls.request = cls.env['ems.convalidation'].create({
            'student_id': cls.student.id, 'study_id': cls.study.id, 'course_id': cls.course.id,
            'line_ids': [(0, 0, {'subject_id': cls.subject.id})],
            'attachment_ids': [(0, 0, {
                'name': 'certificate.pdf', 'datas': base64.b64encode(b'%PDF-1.4 tour'),
            })],
        })

    def _convalidated_session(self, grade_type='grade'):
        """The fixture teacher tutors the group and teaches the subject; the student's subject
        grade, in a closed round, is convalidated."""
        teacher_employee = self.teacher.employee_ids[:1]
        self.group.tutor_id = teacher_employee
        # The shared fixture already enrolls the student; the session below expects to be the one
        # filling it in, as before enrolling became a condition of the request (issue #1035).
        self.env['ems.enrollment'].search([('student_id', '=', self.student.id)]).unlink()
        self.env['ems.enrollment'].create({
            'student_id': self.student.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        session = self.env['ems.grade_subject'].search([
            ('group_id', '=', self.group.id), ('subject_id', '=', self.subject.id)], limit=1) \
            or self.env['ems.grade_subject'].create({'group_id': self.group.id, 'subject_id': self.subject.id})
        session.teacher_id = teacher_employee
        session.fill_students()
        # A round at its evaluation board: completing the convalidation withdraws the student
        # from the subject, which deletes their line in any OPEN session only. The board round
        # keeps it - and it is the one the tutor's view still lists (it skips final rounds).
        session.evaluation_id.state = 'board'
        self._resolve(grade_type)
        self.request.sudo().action_complete()
        self.assertTrue(session.grade_subject_line_ids.filtered(
            lambda line: line.student_id == self.student).is_convalidated)
        return session

    def _propose(self, grade_type='grade'):
        if grade_type == 'em_pending':
            self.request.line_ids.sudo()._ems_grant_em_pending({self.outcome: 8})
        else:
            self.request.line_ids.sudo().write({'state': 'granted', 'grade_type': grade_type})
        self.request.sudo().action_propose()

    def _resolve(self, grade_type='grade'):
        self._propose(grade_type)
        self.request.sudo().action_resolve()

    def test_head_of_studies_proposes(self):
        self.start_tour("/odoo", "ems_convalidation_resolve", login=self.head_of_studies.login)
        self.assertEqual(self.request.state, 'direction')
        self.assertEqual(self.request.line_ids.state, 'granted')
        self.assertEqual(self.request.line_ids.grade, 8)
        self.assertEqual(self.request.line_ids.grade_type, 'grade')

    def test_head_of_studies_records_the_ministry_resolution(self):
        self.start_tour("/odoo", "ems_convalidation_ministry", login=self.head_of_studies.login)
        self.assertEqual(self.request.state, 'in_progress')
        self.assertTrue(self.request.resolved_by_ministry)
        self.assertEqual(self.request.line_ids.rejection_reason, 'Refused by the Ministry')
        self.assertEqual(self.request.line_ids.rejection_reason_id,
                         self.env.ref('ems.convalidation_rejection_reason_contents'))

    def test_head_of_studies_requests_documentation(self):
        self.start_tour("/odoo", "ems_convalidation_request_info", login=self.head_of_studies.login)
        self.assertEqual(self.request.state, 'pending')
        document = self.request.document_ids
        self.assertEqual((document.reason_id, document.details, document.state),
                         (self.usual_document, 'With the hours of each module', 'received'))

    def _ask_for_originals(self):
        self.env['ems.convalidation.info_wizard'].create({
            'convalidation_id': self.request.id,
            'line_ids': [(0, 0, {'reason_id': reason.id, 'requires_verification': True})
                         for reason in (self.usual_document, self.other_document)]}).action_send()

    def test_secretary_verifies_the_originals(self):
        self._ask_for_originals()
        self.start_tour("/odoo", "ems_convalidation_verify", login=self.secretary.login)
        self.assertEqual(self.request.document_ids.mapped('state'), ['verified', 'not_verified'])
        self.assertEqual(self.request.document_ids[0].attachment_ids.mapped('name'), ['scan.pdf'])
        self.assertEqual(self.request.state, 'pending')
        self.start_tour(f"/odoo/action-ems.action_convalidation/{self.request.id}", "ems_convalidation_unverified",
                        login=self.head_of_studies.login)

    def test_portal_shows_the_originals_to_take(self):
        self._ask_for_originals()
        self.start_tour("/my/convalidaciones", "ems_portal_convalidation_originals", login=self.student_user.login)

    def test_director_resolves(self):
        self._propose()
        self.start_tour("/odoo", "ems_convalidation_director_resolves", login=self.director.login)
        self.assertEqual(self.request.state, 'in_progress')
        self.assertTrue(self.request.resolution_pdf_id)
        self.assertEqual(self.request.resolution_notes, 'Bring the original certificate')

    def test_director_returns(self):
        self._propose()
        self.start_tour("/odoo", "ems_convalidation_director_returns", login=self.director.login)
        self.assertEqual(self.request.state, 'pending')
        self.assertEqual(self.request.return_reason, 'Check the hours')

    def test_secretary_cancels_with_a_reason(self):
        self.start_tour(f"/odoo/action-ems.action_convalidation/{self.request.id}", "ems_convalidation_cancel",
                        login=self.secretary.login)
        self.assertEqual(self.request.state, 'cancelled')
        self.assertEqual(self.request.cancel_reason, 'Filed twice by mistake')

    def test_secretary_completes(self):
        self._resolve()
        self.start_tour("/odoo", "ems_convalidation_complete", login=self.secretary.login)
        self.assertEqual(self.request.state, 'completed')

    def test_the_list_opens_on_what_waits_for_the_secretariat(self):
        """Issue #610: each role finds the requests waiting for them. The secretariat's is the
        resolved one; the one still under review only shows after removing the filter."""
        self._resolve()
        other = self.env['res.partner'].create({
            'name': 'Still Under Review Student', 'contact_type': 'student', 'student_id': next_student_id(),
            'main_group_id': self.group.id, 'birth_date': '2000-01-01',
        })
        self.env['ems.enrollment'].create({
            'student_id': other.id, 'group_id': self.group.id, 'subject_id': self.subject.id})
        self.env['ems.convalidation'].create({
            'student_id': other.id, 'study_id': self.study.id, 'course_id': self.course.id,
            'line_ids': [(0, 0, {'subject_id': self.subject.id})],
        })
        self.start_tour("/odoo", "ems_convalidation_default_filter", login=self.secretary.login)

    def test_teacher_reads_the_current_course_history(self):
        self._resolve()
        self.request.sudo().action_complete()
        record = self.env['ems.student.year_record'].search([
            ('student_id', '=', self.student.id), ('course_id', '=', self.course.id)])
        self.assertTrue(record.is_provisional)
        self.start_tour(f"/odoo/action-ems.action_year_record_list/{record.id}",
                        "ems_convalidation_history_current_course", login=self.teacher.login)

    def test_student_form_button(self):
        self.start_tour(f"/odoo/res.partner/{self.student.id}", "ems_convalidation_student_button",
                        login=self.head_of_studies.login)

    def test_grade_matrix_shows_cv(self):
        session = self._convalidated_session()
        self.start_tour(grade_subject_form_url(self.env, session), "ems_convalidation_grade_matrix", login=self.teacher.login)

    def test_grade_tutor_matrix_shows_cv(self):
        self._convalidated_session()
        self.start_tour("/odoo", "ems_convalidation_grade_tutor_matrix", login=self.teacher.login)

    def test_grade_matrix_shows_cv_alone_without_grade(self):
        session = self._convalidated_session(grade_type='without_grade')
        self.start_tour(grade_subject_form_url(self.env, session), "ems_convalidation_grade_matrix_without_grade", login=self.teacher.login)

    def test_grade_tutor_matrix_shows_cv_alone_without_grade(self):
        self._convalidated_session(grade_type='without_grade')
        self.start_tour("/odoo", "ems_convalidation_grade_tutor_matrix_without_grade", login=self.teacher.login)

    def test_head_of_studies_leaves_the_placement_pending(self):
        self.request.line_ids = [(0, 0, {'subject_id': self.other_subject.id})]
        self.start_tour(f"/odoo/action-ems.action_convalidation/{self.request.id}", "ems_convalidation_em_pending",
                        login=self.head_of_studies.login)
        line = self.request.line_ids.filtered(lambda line: line.subject_id == self.subject)
        self.assertEqual((line.state, line.grade_type, line.outcomes_summary), ('granted', 'em_pending', 'RA1:\u00a08'))

    def test_grade_views_wait_for_the_placement(self):
        session = self._convalidated_session(grade_type='em_pending')
        self.start_tour(grade_subject_form_url(self.env, session), "ems_convalidation_grade_matrix_em_pending",
                        login=self.teacher.login)
        self.start_tour("/odoo", "ems_convalidation_grade_tutor_matrix_em_pending", login=self.teacher.login)
        session.grade_subject_line_ids.with_context(ems_em_grading=True).sudo().write(
            {'external_score': 3, 'external_is_scored': True})
        self.start_tour(grade_subject_form_url(self.env, session), "ems_convalidation_grade_matrix_em_failed",
                        login=self.teacher.login)

    def test_tutor_grades_the_pending_placement(self):
        self._convalidated_session(grade_type='em_pending')
        self.start_tour("/odoo", "ems_convalidation_grade_placement", login=self.teacher.login)
        record = self.env['ems.student.year_record.subject'].search([
            ('record_id.student_id', '=', self.student.id), ('subject_id', '=', self.subject.id)])
        self.assertEqual((record.external_grade, record.final_display), (7, '8'))

    def test_portal_student_submits(self):
        self.request._ems_cancel()
        self.start_tour("/my/convalidaciones", "ems_portal_convalidation_submit", login=self.student_user.login)
        submitted = self.env['ems.convalidation'].search([
            ('student_id', '=', self.student.id), ('state', '=', 'pending')])
        self.assertEqual(len(submitted), 1)
        self.assertEqual(submitted.basis, 'certificate')
        self.assertEqual(submitted.line_ids[:1].attendance_choice, 'not_attend')
        self.assertTrue(submitted.attendance_notice_accepted)
        # The certificate filed with the request, plus the one answered with afterwards.
        self.assertEqual(sorted(submitted.attachment_ids.mapped('name')),
                         ['certificate.pdf', 'reply.pdf'])
