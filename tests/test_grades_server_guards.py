from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase

from .common import create_role_employee, create_role_user, mock_outgoing_email, write_grade_analysis
from .test_convalidation import create_convalidation_fixtures
from .test_grade_claim import build_claim_fixture

REFUSED = (AccessError, UserError)


class GuardCase(TransactionCase):

    def assertRefused(self, method, *args, **kwargs):
        """The call is refused for its rights or its rule. Nothing read by the fixture stays cached,
        which would hide a missing right."""
        self.env.flush_all()
        self.env.invalidate_all()
        try:
            with self.cr.savepoint():
                method(*args, **kwargs)
                self.fail(f"Not refused: {method} {args}")  # inside, so that nothing stays written
        except REFUSED:
            pass
        finally:
            self.env.invalidate_all()

    def assertWritesRefused(self, record, user, values):
        for name, value in values.items():
            with self.subTest(model=record._name, field=name, user=user.name):
                self.assertRefused(record.with_user(user).write, {name: value})


class TestConvalidationServerGuards(GuardCase):
    """Issue #980: what the convalidation screens show read-only is refused by the server too."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_convalidation_fixtures(cls)
        cls.admin = create_role_user(cls, 'academic_admin', 'test_guards_admin')
        cls.request = cls._new_request(cls.subject)

    @classmethod
    def _new_request(cls, subject, user=None, **vals):
        return cls.env['ems.convalidation'].with_user(user or cls.env.user).create({
            'student_id': cls.student.id, 'study_id': cls.study.id, 'course_id': cls.course.id,
            'line_ids': [(0, 0, {'subject_id': subject.id})], **vals})

    def _circuit_values(self):
        return {
            'name': 'CONV-X', 'submission_date': '2020-01-01', 'requester_id': self.student.id,
            'attendance_notice_accepted': True, 'attendance_notice_date': '2020-01-01',
            'resolved_by_ministry': True, 'ministry_date': '2020-01-01', 'info_request_date': '2020-01-01',
            'cancel_reason': 'x', 'return_reason': 'x', 'validation_date': '2020-01-01',
            'validated_by_id': self.director.id, 'signature_date': '2020-01-01', 'signed_by_id': self.director.id,
            'resolution_pdf_id': self.env['ir.attachment'].create({'name': 'x', 'raw': b'x'}).id,
            'resolution_date': '2020-01-01', 'resolved_by_id': self.director.id,
        }

    def test_the_circuit_fields_are_only_written_by_the_circuit(self):
        for user in (self.head_of_studies, self.secretary, self.admin):
            self.assertWritesRefused(self.request, user, self._circuit_values())

    def test_a_new_request_starts_the_circuit_from_its_beginning(self):
        request = self._new_request(self.other_subject, self.secretary, state='ministry', **self._circuit_values())
        self.assertEqual(request.state, 'pending')
        self.assertTrue(request.name.startswith('CONV-') and request.name != 'CONV-X')
        self.assertEqual(request.submission_date.date(), self.env.cr.now().date())
        for name in set(self._circuit_values()) - {'name', 'submission_date'}:
            self.assertFalse(request.sudo()[name], name)

    def test_the_ministry_resolution_is_attached_while_the_ministry_has_the_request(self):
        values = {'ministry_resolution': b'JVBERi0=', 'ministry_resolution_filename': 'r.pdf'}
        self.assertWritesRefused(self.request, self.head_of_studies, values)
        self.request.with_user(self.head_of_studies).action_send_to_ministry()
        self.request.with_user(self.head_of_studies).write(values)
        self.assertTrue(self.request.ministry_resolution)

    def test_a_subject_stays_in_its_request(self):
        other = self._new_request(self.other_subject)
        line = self.request.line_ids
        self.assertWritesRefused(line, self.head_of_studies, {
            'convalidation_id': other.id, 'student_id': self.secretary.partner_id.id, 'course_id': False})
        line.with_user(self.head_of_studies).write({'resolution_notes': 'Remark', 'convalidation_id': self.request.id})

    def test_a_decided_subject_is_not_replaced(self):
        self.request.line_ids.with_user(self.head_of_studies).action_grant()
        self.assertWritesRefused(self.request.line_ids, self.head_of_studies, {'subject_id': self.other_subject.id})

    def test_the_remarks_are_fixed_once_the_request_is_proposed(self):
        self.request.line_ids.with_user(self.head_of_studies).action_grant()
        self.request.with_user(self.head_of_studies).action_propose()
        for user in (self.head_of_studies, self.secretary):
            self.assertWritesRefused(self.request.line_ids, user, {'resolution_notes': 'x'})

    def test_a_line_belongs_to_its_request_from_the_start(self):
        line = self.env['ems.convalidation.line'].with_user(self.secretary).create({
            'convalidation_id': self.request.id, 'subject_id': self.other_subject.id,
            'student_id': self.secretary.partner_id.id})
        self.assertEqual(line.student_id, self.student)


class TestHistoryServerGuards(GuardCase):
    """Issue #980: the academic history is written through its wizards, and by hand only in what its
    screens let edit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_convalidation_fixtures(cls)
        cls.admin = create_role_user(cls, 'academic_admin', 'test_guards_admin')
        cls.writers = (cls.secretary, cls.admin)
        cls.closed_course, cls.other_course = cls.env['ems.course'].create([
            {'start': 2090, 'end': 2091}, {'start': 2091, 'end': 2092}])
        cls.record, cls.other_record = cls.env['ems.student.year_record'].create([
            cls._record_vals(cls.closed_course), cls._record_vals(cls.other_course)])
        cls.document = cls.env['ems.student.year_record'].create({
            'student_id': cls.head_of_studies.partner_id.id, 'course_id': cls.closed_course.id,
            'is_external': True, 'is_document_only': True})

    @classmethod
    def _record_vals(cls, course):
        return {
            'student_id': cls.student.id, 'course_id': course.id, 'study_id': cls.study.id,
            'study_name': 'Study', 'academic_result': 'partial',
            'subject_record_ids': [(0, 0, {
                'subject_id': cls.subject.id, 'subject_name': 'One', 'internal_weight': 100.0, 'state': 'failed',
                'outcome_record_ids': [(0, 0, {
                    'outcome_id': cls.outcome.id, 'outcome_name': 'RA1', 'weight': 100.0,
                    'final_score': 3, 'final_is_scored': True})],
            })],
        }

    def test_the_record_only_changes_in_what_its_screen_edits(self):
        for user in self.writers:
            self.assertWritesRefused(self.record, user, {
                'student_id': self.secretary.partner_id.id, 'course_id': self.course.id, 'study_name': 'x',
                'group_name': 'x', 'attendance_rate': 100.0, 'attendance_issue_count': 0, 'exit_type': 'graduation',
                'exit_date': '2020-01-01', 'board_decision': 'graduate', 'is_provisional': True, 'is_external': True,
                'is_document_only': True, 'origin_centre_name': 'x', 'title_obtained': True, 'average_grade': 9.5,
                'subject_record_ids': [(0, 0, {'subject_name': 'x'})],
            })
            self.record.with_user(user).write({'academic_result': 'full'})
            self.assertWritesRefused(self.document, user, {'academic_result': 'full', 'study_name': 'x'})
            self.document.with_user(user).write({
                'title_obtained': True, 'title_date': '2020-01-01', 'average_grade': 7.5,
                'document_studies_name': 'Studies', 'certificate_filename': 'c.pdf'})

    def test_the_title_is_registered_through_its_wizard(self):
        wizard = self.env['ems.title_register_wizard'].with_user(self.secretary).create({'record_id': self.record.id})
        wizard.action_apply()
        self.assertTrue(self.record.title_obtained)
        self.record.with_user(self.secretary).write({'title_obtained': False})
        self.assertFalse(self.record.title_obtained)

    def test_the_title_import_only_registers_records_of_its_course(self):
        for record in (self.other_record, self.document):
            wizard = self.env['ems.title_import_wizard'].with_user(self.secretary).create({
                'file': b'SURBTFU=', 'course_id': self.closed_course.id,
                'line_ids': [(0, 0, {'record_id': record.id, 'outcome': 'title'})]})
            self.assertRefused(wizard.action_apply)

    def test_modules_and_outcomes_are_only_written_by_the_wizards(self):
        module = self.record.subject_record_ids
        for user in self.writers:
            self.assertWritesRefused(module, user, {'final_grade': 10, 'state': 'passed', 'notes': 'x'})
            self.assertWritesRefused(module.outcome_record_ids, user, {'final_score': 10})
            self.assertRefused(module.with_user(user).apply_external_grade, 10)
            self.assertRefused(module.with_user(user).unlink)
            for context in ({}, {'import_file': True}):
                self.assertRefused(module.with_user(user).with_context(**context).create, {
                    'record_id': self.record.id, 'subject_name': 'x', 'final_grade': 10})
                self.assertRefused(module.outcome_record_ids.with_user(user).with_context(**context).create, {
                    'subject_record_id': module.id, 'outcome_name': 'x', 'final_score': 10})

    def test_a_record_is_only_created_by_the_wizards_or_the_import(self):
        vals = {**self._record_vals(self.course), 'student_id': self.student.id}
        for user in self.writers:
            self.assertRefused(self.record.with_user(user).create, vals)
        imported = self.record.with_user(self.secretary).with_context(import_file=True).create(vals)
        self.assertTrue(imported.is_imported)
        self.assertEqual(len(imported.subject_record_ids.outcome_record_ids), 1)

    def test_a_review_stays_within_its_record(self):
        def review(record, module, outcome):
            return self.env['ems.grade_review_wizard'].with_user(self.head_of_studies).create({
                'record_id': record.id, 'subject_record_id': module.id, 'resolution': 'x',
                'line_ids': [(0, 0, {'outcome_record_id': outcome.id, 'score': 9, 'is_scored': True})]})
        module, other = self.record.subject_record_ids, self.other_record.subject_record_ids
        self.assertRefused(lambda: review(self.record, other, other.outcome_record_ids).action_apply())
        self.assertRefused(lambda: review(self.record, module, other.outcome_record_ids).action_apply())
        self.assertRefused(lambda: self.env['ems.grade_review_wizard'].with_user(self.head_of_studies).create({
            'record_id': self.document.id, 'operation': 'add', 'subject_id': self.subject.id, 'resolution': 'x'}).action_apply())
        review(self.record, module, module.outcome_record_ids).action_apply()
        self.assertEqual(module.internal_grade, 9)

    def test_a_previous_curriculum_record_only_changes_in_what_its_screen_edits(self):
        record = self.env['ems.student.previous_curriculum_record'].create({
            'student_id': self.student.id, 'curriculum_code': 'X', 'curriculum_name': 'Old',
            'line_ids': [(0, 0, {'kind': 'module', 'code': '1', 'name': 'Module', 'grade': '4'})]})
        for user in self.writers:
            self.assertWritesRefused(record, user, {
                'student_id': self.secretary.partner_id.id, 'curriculum_code': 'Y', 'curriculum_name': 'x',
                'study_id': self.study.id, 'source_application': 'x', 'certificate_file': b'eA==',
                'line_ids': [(0, 0, {'kind': 'module', 'name': 'x'})]})
            self.assertWritesRefused(record.line_ids, user, {
                'name': 'x', 'code': 'x', 'hours': 9, 'kind': 'unit', 'is_passed': True})
            self.assertRefused(record.with_user(user).create, {
                'student_id': self.student.id, 'curriculum_code': 'Z', 'curriculum_name': 'x'})
            record.with_user(user).write({'centre_name': 'Centre', 'notes': 'x', 'title_obtained': True,
                                          'line_ids': [(1, record.line_ids.id, {'grade': '7', 'sitting': '1'})]})
        self.assertTrue(record.line_ids.is_passed)


class TestEvaluationServerGuards(GuardCase):
    """Issue #980: evaluations, sessions, claims and the wizards of the grades."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        build_claim_fixture(cls)
        cls.head = create_role_user(cls, 'head_of_studies', 'test_guards_hos')
        create_role_employee(cls, cls.head)
        cls.admin = create_role_user(cls, 'academic_admin', 'test_guards_admin')
        cls.other_tutor = create_role_user(cls, 'tutor', 'test_guards_tutor')
        create_role_employee(cls, cls.other_tutor)
        cls.evaluation = cls.grade_subject.evaluation_id
        write_grade_analysis(cls.grade_subject)

    def test_an_evaluation_only_changes_through_modify_evaluation(self):
        self.evaluation.sudo().state = 'open'
        for user in (self.head, self.admin):
            self.assertWritesRefused(self.evaluation, user, {
                'state': 'board', 'allow_provisional': False, 'claim_date_from': '2020-01-01 10:00:00',
                'claim_date_to': '2020-01-01 10:00:00', 'study_id': False, 'round': '3'})
            with self.subTest(user=user.name):
                self.assertRefused(self.evaluation.with_user(user).with_context(
                    ems_modify_evaluation=True).write, {'state': 'board'})
        self.env['ems.grade_evaluation_state_wizard'].with_user(self.head).create({
            'mode': 'group', 'group_ids': [(6, 0, self.evaluation.group_id.ids)], 'provisional': 'forbid',
        }).action_apply_state()
        self.assertFalse(self.evaluation.allow_provisional)

    def test_evaluations_and_their_sessions_are_created_and_deleted_by_the_wizards(self):
        records = (self.evaluation, self.grade_subject, self.line1, self.grade_subject.grade_subject_line_ids)
        for record in records:
            with self.subTest(model=record._name):
                self.assertRefused(record.with_user(self.admin).unlink)
                self.assertFalse(record.with_user(self.admin).has_access('create'))
        self.assertRefused(self.grade_subject.with_user(self.admin).fill_students)

    def test_what_ems_works_out_of_a_grade_is_nobodys_to_write(self):
        subject_line = self.grade_subject.grade_subject_line_ids[:1]
        for record, values in (
            (self.line1, {'ponderation': 100.0, 'is_lock_released': True, 'is_auto_generated': True}),
            (subject_line, {'final_score': 10, 'computed_score': 10, 'convalidation_grade': 10, 'has_final': True}),
            (self.grade_subject, {'has_planning': False, 'planning_id': False, 'evaluation_id': False}),
        ):
            self.assertWritesRefused(record, self.admin, values)

    def test_claims_and_requests_only_change_through_their_actions(self):
        self.evaluation.sudo().state = 'published'
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'Reason')
        self.assertWritesRefused(claim, self.admin, {'state': 'accepted', 'new_score': 10, 'reason': 'x'})
        self.assertRefused(claim.with_user(self.admin).unlink)
        for name in ('ems.grade_change_request', 'ems.grade_change_request.line'):
            for operation in ('create', 'write', 'unlink'):
                self.assertFalse(self.env[name].with_user(self.admin).has_access(operation), (name, operation))

    def test_the_answer_box_only_shows_a_claim_the_user_may_read(self):
        self.evaluation.sudo().state = 'published'
        claim = self.env['ems.grade_claim'].ems_file_from_portal(
            self.student, self.student, f'outcome-{self.line1.id}', 'Reason')

        def read_as(user):
            box = self.env['ems.grade_claim.answer_wizard'].with_user(user).create({'claim_id': claim.id})
            self.env.invalidate_all()
            return box.read(['claimed_score', 'claim_state', 'kind'])[0]['claimed_score']
        self.assertEqual(read_as(self.teacher_user), claim.claimed_score)
        self.assertRefused(read_as, self.other_tutor)

    def test_the_department_analysis_state_is_computed(self):
        chief = create_role_user(self, 'department_chief', 'test_guards_chief')
        employee = create_role_employee(self, chief)
        department = self.env['hr.department'].create({'name': 'Guards', 'manager_id': employee.id})
        analysis = self.env['ems.grade_department_analysis'].create({
            'course_id': self.env.company.current_course_id.id, 'study_id': self.evaluation.study_id.id,
            'round': '1', 'department_id': department.id})
        for user in (chief, self.admin):
            self.assertWritesRefused(analysis, user, {'is_pending': False})

    def test_the_placement_grid_only_shows_the_groups_of_its_tutor(self):
        Wizard = self.env['ems.em_grading_wizard']
        group = self.evaluation.group_id
        self.grade_subject.planning_id.sudo().write({'internal_ponderation': 90.0, 'external_ponderation': 10.0})
        self.env.flush_all()
        own = Wizard.with_user(self.admin).new({'group_id': group.id})
        own._onchange_group_id()
        foreign = Wizard.with_user(self.other_tutor).new({'group_id': group.id})
        foreign._onchange_group_id()
        self.assertTrue(own.line_ids)
        self.assertFalse(foreign.line_ids or foreign.student_line_ids)

    def test_every_wizard_of_the_grades_is_its_users_own(self):
        """They hold students' data: each user only reaches their own."""
        Rule = self.env['ir.rule'].with_user(self.admin)
        names = [name for name in self.env.registry if self.env[name]._transient
                 and any('.models.grades.' in cls.__module__ for cls in type(self.env[name]).__mro__)
                 and self.env[name]._original_module == 'ems']
        self.assertGreater(len(names), 20)
        for name in names:
            with self.subTest(model=name):
                owner = 'wizard_id.create_uid' if 'wizard_id' in self.env[name]._fields else 'create_uid'
                self.assertIn((owner, '=', self.admin.id), Rule._compute_domain(name, 'read') or [])
