from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email, next_student_id
from .test_convalidation import create_convalidation_fixtures


class TestConvalidationRequestedGrade(TransactionCase):
    """Issue #1091: while a convalidation is requested the subject cannot be graded ("VR"); what was
    typed before is kept, hidden, and comes back if the request is refused."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_convalidation_fixtures(cls)
        cls.classmate = cls.env['res.partner'].create({
            'name': 'Requested Classmate', 'contact_type': 'student', 'student_id': next_student_id(), 'main_group_id': cls.group.id})
        cls.env['ems.enrollment'].create({
            'student_id': cls.classmate.id, 'group_id': cls.group.id, 'subject_id': cls.subject.id})
        cls.tutor = create_role_user(cls, 'tutor', 'test_requested_tutor', name='Requested Tutor')
        cls.group.tutor_id = create_role_employee(cls, cls.tutor)
        cls.session = cls._session(cls.subject)
        cls.line = cls._line(cls.session, cls.student)
        cls.outcome_line = cls.session.grade_outcome_line_ids.filtered(lambda line: line.student_id == cls.student)

    @classmethod
    def _session(cls, subject, **vals):
        session = cls.env['ems.grade_subject'].create({
            'group_id': cls.group.id, 'subject_id': subject.id, 'teacher_id': cls.teacher.employee_ids.id, **vals})
        session.fill_students()
        return session

    @staticmethod
    def _line(session, student):
        return session.grade_subject_line_ids.filtered(lambda line: line.student_id == student)

    def _request(self, course=None):
        return self.env['ems.convalidation'].create({
            'student_id': self.student.id, 'study_id': self.study.id, 'course_id': (course or self.course).id,
            'line_ids': [(0, 0, {'subject_id': self.subject.id})]})

    # --- when --------------------------------------------------------------------------------------

    def test_requested_until_the_request_is_closed(self):
        self.assertFalse(self.line.convalidation_requested)
        request = self._request()
        self.assertTrue(self.line.convalidation_requested)
        self.assertFalse(self._line(self.session, self.classmate).convalidation_requested)
        # Returned for documentation, and with the subject already refused: still to be resolved.
        request.sudo().write({'state': 'documentation'})
        self.assertTrue(self.line.convalidation_requested)
        request.sudo().write({'state': 'cancelled'})
        self.assertFalse(self.line.convalidation_requested)

    def test_refusing_gives_the_grades_back(self):
        self.outcome_line.write({'score': 7, 'is_scored': True})
        request = self._request()
        self.assertEqual((self.outcome_line.score, self.outcome_line.is_scored), (7, True))
        request.sudo().write({'state': 'rejected'})
        self.assertFalse(self.line.convalidation_requested)
        self.assertEqual((self.line.internal_score, self.line.internal_is_scored), (7, True))

    def test_convalidated_is_no_longer_requested(self):
        request = self._request()
        request.line_ids.sudo().write({'state': 'granted', 'grade_type': 'without_grade'})
        self.assertTrue(self.line.convalidation_requested)
        request.sudo().write({'state': 'completed'})
        self.assertEqual((self.line.is_convalidated, self.line.convalidation_requested), (True, False))

    def test_deleting_the_request_or_its_line(self):
        self._request().sudo().unlink()
        self.assertFalse(self.line.convalidation_requested)

    def test_a_session_created_later_and_a_published_one(self):
        self.session.evaluation_id.state = 'published'
        self._request()
        self.assertTrue(self.line.convalidation_requested)
        second = self._session(self.subject, round='2')
        self.assertTrue(self._line(second, self.student).convalidation_requested)
        self.assertFalse(self._line(second, self.classmate).convalidation_requested)

    def test_a_request_for_next_course_blocks_nothing_now(self):
        self._request(self.env['ems.course'].create({'start': 2095, 'end': 2096}))
        self.assertFalse(self.line.convalidation_requested)

    def test_backfill(self):
        self._request()
        self.env.cr.execute("UPDATE ems_grade_subject_line SET convalidation_requested = false WHERE id = %s", [self.line.id])
        self.line.invalidate_recordset()
        self.env['ems.convalidation.line']._ems_backfill_requested()
        self.assertTrue(self.line.convalidation_requested)

    # --- blocking ----------------------------------------------------------------------------------

    def test_nobody_grades_it_and_the_comments_stay_open(self):
        self._request()
        forged = {'ems_grade_import_bypass_lock': True, 'ems_convalidation_sync': True, 'ems_grade_claim_apply': True}
        for user in (self.teacher, self.tutor, self.head_of_studies):
            line, outcome_line = self.line.with_user(user), self.outcome_line.with_user(user)
            for record, vals in ((outcome_line, {'score': 6, 'is_scored': True}), (outcome_line, {'is_pdac': True}),
                                 (line, {'external_score': 6, 'external_is_scored': True}), (line, {'is_overridden': True})):
                with self.assertRaises(UserError):
                    record.write(vals)
                with self.assertRaises(UserError):
                    record.with_context(**forged).write(vals)
        self.line.with_user(self.teacher).write({'notes': 'Waiting for the resolution'})
        self.assertEqual(self.line.notes, 'Waiting for the resolution')
        with self.assertRaises(UserError):
            self.line.with_user(self.teacher).write({'convalidation_requested': False})
        mate = self.session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.classmate)
        mate.with_user(self.teacher).write({'score': 6, 'is_scored': True})
        self.assertEqual(mate.score, 6)

    # --- not evaluated -----------------------------------------------------------------------------

    def test_no_grade_is_asked_for(self):
        self._request()
        mate = self.session.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.classmate)
        third = self._session(self.subject, round='3')
        self.assertFalse(third._ems_with_board_grades())
        third.grade_outcome_line_ids.filtered(lambda line: line.student_id == self.classmate).write({'score': 5, 'is_scored': True})
        self.assertEqual(third._ems_with_board_grades(), third)
        self.assertTrue(self.session._ems_empty_grades_summary())
        mate.write({'score': 6, 'is_scored': True})
        self.assertFalse(self.session._ems_empty_grades_summary())

    def test_a_session_with_nobody_to_evaluate(self):
        other = self._session(self.other_subject)
        self.env['ems.convalidation'].create({
            'student_id': self.student.id, 'study_id': self.study.id, 'course_id': self.course.id,
            'line_ids': [(0, 0, {'subject_id': self.other_subject.id})]})
        self.assertFalse(other._ems_empty_grades_summary())
        self.assertFalse(other._ems_required_analysis())

    def test_the_placement_dialog_leaves_the_student_out(self):
        self._request()
        wizard = self.env['ems.em_grading_wizard'].with_user(self.tutor).create({'group_id': self.group.id})
        self.assertNotIn(self.line, wizard._live_subject_lines(self.student))
        self.assertIn(self._line(self.session, self.classmate), wizard._live_subject_lines(self.classmate))

    def test_portal(self):
        self.outcome_line.write({'score': 4, 'is_scored': True})
        self.session.evaluation_id.write({'state': 'published', 'claim_date_from': fields.Datetime.now() - timedelta(days=1),
                            'claim_date_to': fields.Datetime.now() + timedelta(days=3)})
        self.assertTrue(self.env['ems.grade_claim']._ems_claimable_items(self.student, self.student))
        self._request()
        [grade_round] = self.student._ems_portal_grade_rounds()
        [subject] = [subject for subject in grade_round['subjects'] if subject['code'] == self.subject.code]
        self.assertEqual((subject['status'], subject['score'], subject['outcomes'], subject['locked']),
                         ('convalidation_requested', None, [], False))
        self.assertFalse(self.env['ems.grade_claim']._ems_claimable_items(self.student, self.student))
        html = str(self.env['ir.qweb']._render('ems.student_grades_round', {'grade_round': grade_round}))
        self.assertIn('Convalidation requested and pending resolution', html)
        self.assertIn('>VR<', html)
