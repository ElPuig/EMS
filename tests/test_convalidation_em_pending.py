from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import Form, TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email
from .test_convalidation import create_convalidation_fixtures


class TestConvalidationEmPending(TransactionCase):
    """Issue #1079: a subject convalidated with its work placement (EM) pending. The Head of Studies
    enters the grade of every learning outcome; the subject stays pending qualification on the
    academic record until the placement is graded, and then gets its final grade."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_convalidation_fixtures(cls)
        # The subject: 90% centre (RA1 25%, RA2 75%) + 10% placement. The other one has none.
        cls.outcome_2 = cls.env['ems.outcome'].create({
            'code': 'TCVL01_02RA', 'acronym': 'RA2', 'name': 'Second outcome', 'subject_id': cls.subject.id})
        cls.planning = cls.env['ems.planning'].search([('subject_id', '=', cls.subject.id)])
        cls.planning.planning_outcome_ids = [
            (1, cls.planning.planning_outcome_ids.id, {'ponderation': 25.0}),
            (0, 0, {'outcome_id': cls.outcome_2.id, 'ponderation': 75.0})]
        cls.tutor = create_role_user(cls, 'tutor', 'test_em_pending_tutor', name='EM Pending Tutor')
        cls.group.tutor_id = create_role_employee(cls, cls.tutor)

    # --- helpers -------------------------------------------------------------

    def _request(self, subject=None):
        return self.env['ems.convalidation'].create({
            'student_id': self.student.id, 'study_id': self.study.id, 'course_id': self.course.id,
            'line_ids': [(0, 0, {'subject_id': (subject or self.subject).id})]})

    def _dialog(self, line, user=None):
        user = user or self.head_of_studies
        action = line.with_user(user).action_open_grant()
        return Form(self.env[action['res_model']].with_user(user).with_context(action['context']))

    def _grant(self, line, grades=('6', '8')):
        form = self._dialog(line)
        form.mode = 'em_pending'
        for index, grade in enumerate(grades):
            with form.outcome_line_ids.edit(index) as outcome:
                outcome.grade = grade
        form.save().action_grant()

    def _completed(self, grades=('6', '8')):
        request = self._request()
        self._grant(request.line_ids, grades)
        request.with_user(self.head_of_studies).action_propose()
        request.with_user(self.director).action_resolve()
        request.with_user(self.secretary).action_complete()
        return request

    def _subject_record(self):
        return self.env['ems.student.year_record.subject'].search([
            ('record_id.student_id', '=', self.student.id), ('record_id.course_id', '=', self.course.id),
            ('subject_id', '=', self.subject.id)])

    def _grade_line(self, state='final', placement=None):
        """The student's line in a session of the subject, which its state keeps on completion."""
        session = self.env['ems.grade_subject'].create({'group_id': self.group.id, 'subject_id': self.subject.id})
        session.fill_students()
        line = session.grade_subject_line_ids.filtered(lambda line: line.student_id == self.student)
        if placement is not None:
            line.write({'external_score': placement, 'external_is_scored': True})
        session.evaluation_id.state = state
        return line

    def _grade_placement(self, score, user=None):
        form = Form(self.env['ems.em_grading_wizard'].with_user(user or self.tutor))
        form.group_id = self.group
        with form.student_line_ids.edit(0) as student:
            student.score = score
            student.to_apply = True
        form.save().action_apply()

    def _values(self, record):
        return (record.result_state, record.final_display, record.final_pending)

    # --- deciding ------------------------------------------------------------

    def test_the_dialog_lists_every_outcome_blank(self):
        form = self._dialog(self._request().line_ids)
        form.mode = 'em_pending'
        self.assertEqual([(outcome['outcome_id'], outcome['weight'], outcome['grade'])
                          for outcome in form.outcome_line_ids._records],
                         [(self.outcome.id, 25.0, False), (self.outcome_2.id, 75.0, False)])
        self.assertIn('em_pending', form.available_modes)

    def test_granting_keeps_the_grade_of_each_outcome(self):
        line = self._request().line_ids
        self._grant(line)
        self.assertEqual((line.state, line.grade_type), ('granted', 'em_pending'))
        self.assertEqual(line.outcomes_summary, "RA1:\u00a06, RA2:\u00a08")
        self.assertEqual(line.centre_grade, 8)  # 6 x 25% + 8 x 75% = 7.5
        # Opened again, the dialog starts from them.
        form = self._dialog(line)
        self.assertEqual((form.mode, form.centre_grade), ('em_pending', 8))
        self.assertEqual([outcome['grade'] for outcome in form.outcome_line_ids._records], ['6', '8'])

    def test_a_missing_outcome_is_refused(self):
        line = self._request().line_ids
        wizard = self.env['ems.convalidation.grant_wizard'].with_user(self.head_of_studies).create({
            'line_id': line.id, 'mode': 'em_pending'})
        wizard.outcome_line_ids[0].grade = '7'
        with self.assertRaises(ValidationError) as refused:
            wizard.action_grant()
        self.assertIn('RA2', str(refused.exception))
        self.assertEqual(line.state, 'pending')

    def test_a_subject_without_placement_cannot_leave_it_pending(self):
        line = self._request(self.other_subject).line_ids
        self.assertNotIn('em_pending', self._dialog(line).available_modes)
        with self.assertRaises(ValidationError):
            line.with_user(self.head_of_studies)._ems_grant_em_pending({self.other_outcome: 7})

    def test_the_mode_cannot_be_set_without_the_dialog(self):
        """Straight by RPC: neither the mode alone nor the outcomes' grades."""
        line = self._request().line_ids.with_user(self.head_of_studies)
        with self.assertRaises(ValidationError):
            line.write({'state': 'granted', 'grade_type': 'em_pending'})
        line.invalidate_recordset()
        for values in ({'outcome_id': self.outcome.id, 'grade': 9}, {'outcome_id': self.outcome.id, 'grade': 3}):
            with self.assertRaises(AccessError):
                line.write({'outcome_ids': [(0, 0, values)]})

    def test_out_of_range_grades_are_refused(self):
        line = self._request().line_ids.with_user(self.head_of_studies)
        for grade in (4, 11):
            with self.assertRaises(Exception), self.env.cr.savepoint():
                line._ems_grant_em_pending({self.outcome: grade, self.outcome_2: 7})

    def test_only_while_under_review_and_by_the_head_of_studies(self):
        request = self._request()
        grades = {self.outcome: 6, self.outcome_2: 8}
        with self.assertRaises(UserError):
            request.line_ids.with_user(self.secretary)._ems_grant_em_pending(grades)
        self._grant(request.line_ids)
        request.with_user(self.head_of_studies).action_propose()
        with self.assertRaises(UserError):
            request.line_ids.with_user(self.head_of_studies)._ems_grant_em_pending(grades)

    def test_another_mode_drops_the_outcomes(self):
        line = self._request().line_ids
        self._grant(line)
        form = self._dialog(line)
        form.mode = 'grade'
        form.grade = 7
        form.save().action_grant()
        self.assertFalse(line.outcome_ids)
        self.assertEqual((line.grade_type, line._ems_resolved_grade()), ('grade', 7))

    def test_the_weights_are_frozen_when_deciding(self):
        line = self._request().line_ids
        self._grant(line)
        first, second = self.planning.planning_outcome_ids
        self.planning.planning_outcome_ids = [(1, first.id, {'ponderation': 90.0}), (1, second.id, {'ponderation': 10.0})]
        self.assertEqual(line.centre_grade, 8)

    def test_a_resolved_request_takes_no_more_subjects(self):
        request = self._request()
        extra = {'convalidation_id': request.id, 'subject_id': self.other_subject.id}
        Line = self.env['ems.convalidation.line'].with_user(self.secretary)
        Line.create(extra).unlink()  # still under review
        self._grant(request.line_ids)
        request.with_user(self.head_of_studies).action_propose()
        request.with_user(self.director).action_resolve()
        with self.assertRaises(UserError):
            Line.create(extra)
        pending = Line.sudo().create(extra)
        with self.assertRaises(UserError):
            pending.with_user(self.secretary).unlink()

    # --- what everybody reads ------------------------------------------------

    def test_the_resolution_and_the_email_state_it(self):
        request = self._completed()
        html = self.env['ir.actions.report'].with_context(lang='en_US')._render_qweb_html(
            'ems.report_convalidation_resolution', request.ids)[0].decode()
        self.assertIn("RA1:\u00a06, RA2:\u00a08", html)
        # The resolution is always in Catalan, where that language is installed.
        self.assertRegex(html, "(Centre grade|Nota del centre): 8")
        template = self.env.ref('ems.email_template_convalidation_resolved')
        centre_grade = {'en_US': "centre grade", 'ca_ES': "nota del centre", 'es_ES': "nota del centro"}
        for lang in self.env['res.lang'].search([('code', 'in', list(centre_grade))]).mapped('code'):
            body = template.with_context(lang=lang)._render_field('body_html', request.ids)[request.id]
            self.assertIn(f"({centre_grade[lang]}: 8; RA1:\u00a06, RA2:\u00a08)", body, lang)
        summary = request.with_context(lang='en_US').student_view_html
        self.assertIn("RA1:\u00a06, RA2:\u00a08", summary)
        self.assertIn("Centre grade: 8", summary)

    def test_the_tutor_is_told_the_placement_is_pending(self):
        self._completed()
        notice = self.env['ems.info_notice'].sudo().search([
            ('res_model', '=', 'res.partner'), ('res_id', '=', self.student.id), ('user_id', '=', self.tutor.id)])
        self.assertIn("work placement (EM) pending", notice.body)

    # --- the academic record and the placement -------------------------------

    def test_completed_waits_for_the_placement(self):
        self._completed()
        record = self._subject_record()
        self.assertEqual(self._values(record), ('pending', 'PQ', True))
        self.assertEqual((record.internal_grade, record.internal_weight, record.external_weight), (8, 90.0, 10.0))
        self.assertEqual(record.outcome_record_ids.mapped('final_score'), [6, 8])
        self.assertTrue(record.is_convalidated)
        self.assertEqual(record.with_context(lang='en_US').external_display, 'PQ')
        # They stop taking the subject, as with any other convalidation.
        self.assertNotIn(self.subject, self.student.enrollment_ids.subject_id)

    def test_only_a_convalidation_leaves_the_placement_out(self):
        """The secretariat can write on the academic record, but not that by RPC."""
        self._completed()
        record = self._subject_record().with_user(self.secretary)
        with self.assertRaises(UserError):
            record.write({'convalidated_without_em': False})
        with self.assertRaises(UserError):
            record.create({'record_id': record.record_id.id, 'subject_name': 'Forged', 'convalidated_without_em': True})

    def test_the_tutor_grades_the_placement(self):
        self._completed()
        self._grade_placement(3)
        record = self._subject_record()
        self.assertEqual(self._values(record), ('failed', '4', True))
        # Done again, and corrected afterwards while the course is running.
        self._grade_placement(10)
        self.assertEqual(self._values(record), ('passed', '8', False))
        self._grade_placement(5)
        self.assertEqual(record.external_grade, 5)

    def test_the_secretary_grades_the_placement(self):
        self._completed(('10', '10'))
        self._grade_placement(5, self.secretary)
        self.assertEqual(self._subject_record().final_display, '10')  # 9 + 0.5, rounded half up

    def test_a_student_with_nothing_else_in_the_group_is_offered(self):
        """Even when the record was opened before they had a group."""
        self._completed()
        self.student.enrollment_ids.unlink()
        self._subject_record().record_id.group_id = False
        self._grade_placement(9)
        self.assertEqual(self._subject_record().external_grade, 9)

    def test_closing_the_course_keeps_the_placement(self):
        self._completed()
        self._grade_placement(3)
        record = self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        self.assertFalse(record.is_provisional)
        subject_record = self._subject_record()
        self.assertEqual(self._values(subject_record), ('failed', '4', True))
        self.assertEqual(subject_record.outcome_record_ids.mapped('final_score'), [6, 8])
        # Still pending once the course is over, and graded from the same screen.
        self._grade_placement(7)
        self.assertEqual(self._values(self._subject_record()), ('passed', '8', False))

    def test_a_placement_graded_before_the_resolution_counts(self):
        self._grade_line(state='open', placement=9)
        self._completed()
        self.assertEqual(self._values(self._subject_record()), ('passed', '8', False))

    def test_a_closed_evaluation_follows_the_placement(self):
        line = self._grade_line()
        self._completed()
        self.assertTrue(line.is_convalidated)
        self.assertFalse(line.has_final)
        # Its teachers, who cannot read convalidations, see the outcomes of the resolution.
        self.assertEqual(line.with_user(self.tutor).convalidated_outcomes,
                         {str(self.outcome.id): 6, str(self.outcome_2.id): 8})
        self._grade_placement(3)
        self.assertEqual((line.has_final, line.final_score), (True, 4))
        passed = self.env['ems.grade_outcome_line']._ems_subjects_passed_in
        domain = [('student_id', '=', self.student.id)]
        key = (self.student.id, self.subject.id)
        self.assertFalse(passed(domain)[key])
        self.assertTrue(passed(domain, placement=False)[key])
        self._grade_placement(10)
        self.assertEqual(line.final_score, 8)
        # The year is closed from the convalidation's outcomes, not from the ones graded here.
        self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        self.assertEqual(self._subject_record().outcome_record_ids.mapped('final_score'), [6, 8])
        self.assertEqual(self._subject_record().final_display, '8')

    def test_a_placement_graded_in_the_evaluation_reaches_the_record(self):
        line = self._grade_line(state='board')
        self._completed()
        record = self._subject_record()
        line.write({'external_score': 9, 'external_is_scored': True})
        self.assertEqual(self._values(record), ('passed', '8', False))
        line.write({'external_score': 0, 'external_is_scored': False})
        self.assertEqual(self._values(record), ('pending', 'PQ', True))

    def test_the_portal_grades_follow_the_placement(self):
        line = self._grade_line(state='published')
        self._completed()

        def status():
            subjects = [subject for grade_round in self.student._ems_portal_grade_rounds()
                        for subject in grade_round['subjects'] if subject['code'] == self.subject.code]
            return subjects[0]['status'], subjects[0]['score']
        self.assertEqual(status(), ('placement_pending', None))
        outcomes = self.student._ems_portal_grade_rounds()[0]['subjects'][0]['outcomes']
        self.assertEqual([(outcome['acronym'], outcome['score']) for outcome in outcomes], [('RA1', 6), ('RA2', 8)])
        self._grade_placement(3)
        self.assertEqual(status(), ('fail', 4))
        self._grade_placement(10)
        self.assertEqual(status(), ('convalidated', 8))
        self.assertTrue(line.exists())

    def test_a_late_resolution_reaches_a_frozen_year_and_can_be_revoked(self):
        line = self._grade_line(state='open')
        line.grade_subject_id.grade_outcome_line_ids.filtered(
            lambda outcome: outcome.student_id == self.student and outcome.outcome_id == self.outcome).write(
                {'score': 3, 'is_scored': True})
        self.env['ems.student.year_record'].generate_for_students(self.student, self.course)
        record = self._subject_record()
        self.assertEqual(record.state, 'failed')
        request = self._completed()
        self.assertEqual(self._values(record), ('pending', 'PQ', True))
        self.assertEqual(record.outcome_record_ids.mapped('final_score'), [6, 8])
        request.sudo().write({'state': 'cancelled'})
        self.assertFalse(record.is_convalidated or record.convalidated_without_em)
        self.assertEqual(record.state, 'failed')
        self.assertEqual(record.internal_grade, 3)
        self.assertEqual(record.outcome_record_ids.mapped('final_is_scored'), [True, False])

    def test_the_ministry_can_resolve_it_too(self):
        request = self._request()
        request.with_user(self.head_of_studies).action_send_to_ministry()
        self._grant(request.line_ids)
        request.with_user(self.head_of_studies).action_ministry_resolved()
        request.with_user(self.secretary).action_complete()
        self.assertTrue(self._subject_record().final_pending)
