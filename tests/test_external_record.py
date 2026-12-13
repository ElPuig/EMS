# -*- coding: utf-8 -*-

import base64
import io
from datetime import date

from reportlab.pdfgen import canvas

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import Form, TransactionCase

from .common import (build_academic_record_pdf, create_level_study, create_level_study_group,
                     create_role_user, next_student_id)


class TestExternalRecord(TransactionCase):
    """A course taken at another centre, added to the academic history from its academic
    certificate (issue #585): the record is opened by its own wizard and its modules are added,
    per learning outcome, through the grade review."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Course = cls.env['ems.course']
        cls.past_course = Course.create({'start': 2080, 'end': 2081})
        cls.other_past_course = Course.create({'start': 2081, 'end': 2082})
        cls.current_course = Course.create({'start': 2082, 'end': 2083})
        cls.future_course = Course.create({'start': 2083, 'end': 2084})
        cls.env.company.current_course_id = cls.current_course
        # Fixed, so the "this centre" blocks of the certificates below do not depend on the database.
        cls.env.company.center_code = '08000777'

        cls.level, cls.study = create_level_study(cls, 'EXR', level={'name': 'External Record Level'},
                                                  study={'code': 'CFGM_EXR1', 'acronym': 'EXR',
                                                         'name': 'External Record Study'})
        # A study with no teaching plan of learning outcomes (ESO and BTX today).
        cls.level_no_plan, cls.study_no_plan = create_level_study(cls, 'EXRN')
        # Module A carries a work placement weight, module B is internal only, and module C is
        # part of the study but has no teaching plan that course.
        cls.subject_a, cls.subject_b, cls.subject_c = [cls.env['ems.subject'].create({
            'code': f'EXRSUB{suffix}', 'acronym': f'EXR{suffix}',
            'name': f'External Record Subject {suffix}', 'study_ids': [(4, cls.study.id)],
        }) for suffix in 'ABC']
        # The study's own optional module, coded "OPT..." like the real ones, 99 hours long.
        cls.subject_opt = cls.env['ems.subject'].create({
            'code': 'OPTEXR', 'acronym': 'OPTEXR', 'name': 'External Record Optional',
            'internal_hours': 99, 'study_ids': [(4, cls.study.id)]})
        cls.outcomes_a = [cls.env['ems.outcome'].create({
            'code': f'EXRSUBA_0{index}RA', 'acronym': f'RA{index}', 'name': f'Outcome A{index}',
            'subject_id': cls.subject_a.id}) for index in (1, 2)]
        cls.outcome_b = cls.env['ems.outcome'].create({
            'code': 'EXRSUBB_01RA', 'acronym': 'RA1', 'name': 'Outcome B1',
            'subject_id': cls.subject_b.id})
        cls.env['ems.planning'].create([{
            'study_id': cls.study.id, 'subject_id': cls.subject_a.id, 'course_id': cls.past_course.id,
            'internal_ponderation': 90.0, 'external_ponderation': 10.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': outcome.id, 'ponderation': 50.0})
                                     for outcome in cls.outcomes_a],
        }, {
            'study_id': cls.study.id, 'subject_id': cls.subject_b.id, 'course_id': cls.past_course.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': cls.outcome_b.id, 'ponderation': 100.0})],
        }, {
            # Module B is planned the next course too: a record of this centre from before EMS.
            'study_id': cls.study.id, 'subject_id': cls.subject_b.id,
            'course_id': cls.other_past_course.id,
            'internal_ponderation': 100.0, 'external_ponderation': 0.0,
            'planning_outcome_ids': [(0, 0, {'outcome_id': cls.outcome_b.id, 'ponderation': 100.0})],
        }])

        cls.secretary = create_role_user(cls, 'secretary', 'test_secretary_external_record')
        cls.head_of_studies = create_role_user(cls, 'head_of_studies', 'test_hos_external_record')
        cls.teacher = create_role_user(cls, 'teacher', 'test_teacher_external_record')

    def setUp(self):
        super().setUp()
        self.student = self.env['res.partner'].create({
            'name': 'External Record Student', 'contact_type': 'student',
            'student_id': next_student_id()})

    # --- fixtures ------------------------------------------------------------

    def _form(self, user=None):
        Wizard = self.env['ems.external_record_wizard']
        if user:
            Wizard = Wizard.with_user(user)
        return Form(Wizard.with_context(default_student_id=self.student.id),
                    view='ems.view_external_record_wizard_form')

    def _create(self, user=None):
        """What the secretariat fills in from the certificate's heading. Returns the record and
        the action the wizard answers with."""
        form = self._form(user)
        form.course_id = self.past_course
        form.study_id = self.study
        form.origin_centre_name = 'Institut Extern'
        form.origin_centre_code = '08000000'
        form.notes = 'Transfer of academic file.'
        action = form.save().action_create()
        record = self.env['ems.student.year_record'].search([('student_id', '=', self.student.id)])
        return record, action

    def _review_form(self, action, user=None):
        """The grade review the external record wizard hands over to, opened with that action's
        own context, as the web client does."""
        Wizard = self.env['ems.grade_review_wizard']
        if user:
            Wizard = Wizard.with_user(user)
        return Form(Wizard.with_context(**action['context']),
                    view='ems.view_grade_review_wizard_form')

    def _available_subjects(self, record):
        return self.env['ems.grade_review_wizard'].new(
            {'record_id': record.id, 'operation': 'add'}).available_subject_ids._origin

    def _type_grades(self, form, scores):
        for index, score in enumerate(scores):
            with form.line_ids.edit(index) as line:
                line.score = score

    # --- opening the record --------------------------------------------------

    def test_create_opens_an_external_record(self):
        record, _action = self._create(user=self.secretary)
        self.assertEqual(len(record), 1)
        self.assertTrue(record.is_external)
        self.assertEqual(record.course_id, self.past_course)
        self.assertEqual(record.study_id, self.study)
        self.assertEqual(record.study_name, self.study.display_name)
        self.assertEqual(record.level_id, self.level)
        self.assertEqual(record.origin_centre_name, 'Institut Extern')
        self.assertEqual(record.origin_centre_code, '08000000')
        self.assertFalse(record.group_id)
        self.assertFalse(record.subject_record_ids)

    def test_create_logs_it_in_the_student_chatter(self):
        self._create(user=self.secretary)
        body = self.student.message_ids[0].body
        self.assertIn('Institut Extern (08000000)', body)
        self.assertIn('Transfer of academic file.', body)

    def test_create_hands_over_to_the_grade_review_to_add_modules(self):
        record, action = self._create(user=self.secretary)
        self.assertEqual(action['res_model'], 'ems.grade_review_wizard')
        self.assertEqual(action['context']['default_record_id'], record.id)
        self.assertEqual(action['context']['default_operation'], 'add')
        self.assertIn('Institut Extern', action['context']['default_resolution'])

    def test_only_courses_already_over_and_not_in_the_history_are_offered(self):
        self.env['ems.student.year_record'].create({
            'student_id': self.student.id, 'course_id': self.other_past_course.id})
        offered = self.env['ems.external_record_wizard'].new(
            {'student_id': self.student.id}).available_course_ids._origin
        self.assertIn(self.past_course, offered)
        self.assertNotIn(self.other_past_course, offered)
        self.assertNotIn(self.current_course, offered)
        self.assertNotIn(self.future_course, offered)

    def test_only_studies_with_a_teaching_plan_that_course_are_offered(self):
        offered = self.env['ems.external_record_wizard'].new(
            {'student_id': self.student.id, 'course_id': self.past_course.id}).available_study_ids._origin
        self.assertIn(self.study, offered)
        self.assertNotIn(self.study_no_plan, offered)

    def test_an_archived_teaching_plan_and_subject_are_still_found(self):
        # Issue #868: a past course's plan, or a subject retired since, may be archived.
        planning = self.env['ems.planning'].search([
            ('subject_id', '=', self.subject_a.id), ('course_id', '=', self.past_course.id)])
        planning.action_archive()
        self.subject_a.action_archive()
        wizard = self.env['ems.external_record_wizard'].new(
            {'student_id': self.student.id, 'course_id': self.past_course.id, 'study_id': self.study.id})
        self.assertIn(self.study, wizard.available_study_ids._origin)
        self.assertEqual(wizard._planning(self.subject_a, self.past_course), planning)
        self.assertEqual(wizard._subject_from_code('EXRSUBA', ''), self.subject_a)

    def test_a_course_already_in_the_history_is_rejected(self):
        self._create()
        wizard = self.env['ems.external_record_wizard'].create({
            'student_id': self.student.id, 'course_id': self.past_course.id,
            'study_id': self.study.id, 'origin_centre_name': 'Another one'})
        with self.assertRaises(UserError):
            wizard.action_create()

    def test_the_head_of_studies_may_add_one(self):
        # Read-only on the history otherwise: the wizard writes it with elevated rights.
        record, _action = self._create(user=self.head_of_studies)
        self.assertTrue(record.is_external)

    def test_a_teacher_may_not_add_one(self):
        with self.assertRaises(AccessError):
            self.env['ems.external_record_wizard'].with_user(self.teacher).create({
                'student_id': self.student.id, 'course_id': self.past_course.id,
                'study_id': self.study.id, 'origin_centre_name': 'Institut Extern'})
        wizard = self.env['ems.external_record_wizard'].create({
            'student_id': self.student.id, 'course_id': self.past_course.id,
            'study_id': self.study.id, 'origin_centre_name': 'Institut Extern'})
        with self.assertRaises(UserError):
            wizard.with_user(self.teacher).action_create()

    # --- adding its modules --------------------------------------------------

    def test_only_modules_with_a_teaching_plan_that_course_are_offered(self):
        record, _action = self._create()
        offered = self._available_subjects(record)
        self.assertEqual(offered, self.subject_a | self.subject_b)

    def test_add_a_module_per_learning_outcome(self):
        record, action = self._create(user=self.secretary)
        form = self._review_form(action, user=self.secretary)
        form.subject_id = self.subject_b
        self._type_grades(form, [8])
        form.save().action_apply()
        subject_record = record.subject_record_ids
        self.assertEqual(subject_record.subject_id, self.subject_b)
        self.assertEqual(subject_record.state, 'passed')
        self.assertEqual(subject_record.internal_grade, 8)
        self.assertEqual(subject_record.final_grade, 8)
        self.assertEqual(subject_record.outcome_record_ids.final_score, 8)
        self.assertEqual(subject_record.review_user_id, self.secretary)

    def test_a_module_without_its_placement_grade_stays_pending(self):
        record, action = self._create()
        form = self._review_form(action)
        form.subject_id = self.subject_a
        self._type_grades(form, [7, 6])
        form.save().action_apply()
        subject_record = record.subject_record_ids
        self.assertEqual(subject_record.state, 'passed')
        self.assertFalse(subject_record.has_final)
        self.assertTrue(subject_record.final_pending)
        # ...which is what makes the EM grading wizard offer it to the student's current tutor.
        self.assertIn(subject_record,
                      self.env['ems.em_grading_wizard']._pending_subject_records(self.student))

    def test_the_internal_grade_can_be_forced_to_the_certificates(self):
        record, action = self._create()
        form = self._review_form(action)
        form.subject_id = self.subject_a
        self._type_grades(form, [7, 6])
        form.preview_internal_grade = 6
        form.save().action_apply()
        self.assertEqual(record.subject_record_ids.internal_grade, 6)
        self.assertTrue(record.subject_record_ids.is_overridden)

    def test_apply_and_add_reopens_on_the_same_record_and_resolution(self):
        record, action = self._create()
        form = self._review_form(action)
        form.subject_id = self.subject_b
        form.review_date = date(2081, 7, 1)
        self._type_grades(form, [6])
        wizard = form.save()
        next_action = wizard.action_apply_and_add()
        self.assertEqual(next_action['context']['default_record_id'], record.id)
        self.assertEqual(next_action['context']['default_operation'], 'add')
        self.assertEqual(next_action['context']['default_resolution'], wizard.resolution)
        self.assertEqual(next_action['context']['default_review_date'], date(2081, 7, 1))
        # The module just added is no longer offered.
        self.assertEqual(self._available_subjects(record), self.subject_a)
        self.assertEqual(record.academic_result, 'full')

    # --- the rest of EMS leaves it alone --------------------------------------

    def test_the_generator_never_rewrites_it(self):
        record, action = self._create()
        form = self._review_form(action)
        form.subject_id = self.subject_b
        self._type_grades(form, [6])
        form.save().action_apply()
        _level, _study, group = create_level_study_group(self, 'EXRG')
        regenerated = self.env['ems.student.year_record'].generate_for_students(
            self.student, self.past_course, group=group)
        self.assertEqual(regenerated, record)
        self.assertTrue(record.is_external)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject_b)
        self.assertFalse(record.group_id)

    def test_a_title_from_another_centre_is_not_a_title_of_this_centre(self):
        record, _action = self._create()
        record.title_obtained = True
        convalidation = self.env['ems.convalidation'].new({'student_id': self.student.id})
        self.assertFalse(convalidation.has_centre_title)

    # --- a record without modules, kept with its document (issue #983) -----------

    def _document_form(self, user=None, accredited_year=2072, study=None):
        """What the secretariat fills in from, e.g., a homologation of foreign studies."""
        form = self._form(user)
        form.record_kind = 'document'
        form.accredited_year = accredited_year
        form.study_id = study or self.study_no_plan
        form.document_type = 'homologation'
        form.document_studies_name = 'Educación Secundaria (Marruecos)'
        form.origin_country_id = self.env.ref('base.ma')
        form.certificate_file = base64.b64encode(b'%PDF-1.4 homologation')
        form.title_obtained = True
        form.title_date = date(2072, 7, 1)
        form.average_grade = 7.5
        return form

    def _create_document(self, user=None, **kwargs):
        action = self._document_form(user, **kwargs).save().action_create()
        record = self.env['ems.student.year_record'].search([('student_id', '=', self.student.id)])
        return record, action

    def test_a_document_record_keeps_the_document_without_modules(self):
        record, action = self._create_document(user=self.secretary)
        self.assertEqual(action, {'type': 'ir.actions.act_window_close'})
        self.assertEqual(len(record), 1)
        self.assertTrue(record.is_external)
        self.assertTrue(record.is_document_only)
        self.assertEqual(record.course_id.name, '2071-2072')
        self.assertEqual(record.study_id, self.study_no_plan)
        self.assertEqual(record.level_id, self.level_no_plan)
        self.assertEqual(record.document_type, 'homologation')
        self.assertEqual(record.document_studies_name, 'Educación Secundaria (Marruecos)')
        self.assertEqual(record.origin_country_id, self.env.ref('base.ma'))
        self.assertTrue(record.certificate_file)
        self.assertTrue(record.title_obtained)
        self.assertEqual(record.title_date, date(2072, 7, 1))
        self.assertEqual(record.average_grade, 7.5)
        self.assertFalse(record.subject_record_ids)
        self.assertIn('2071-2072', self.student.message_ids[0].body)

    def test_a_document_record_creates_its_course_once(self):
        Course = self.env['ems.course']
        self.assertFalse(Course.search([('start', '=', 2071)]))
        self._create_document(user=self.secretary)
        course = Course.search([('start', '=', 2071)])
        self.assertEqual((len(course), course.end), (1, 2072))
        other = self.env['res.partner'].create({
            'name': 'Second Document Student', 'contact_type': 'student',
            'student_id': next_student_id()})
        self.student = other
        record, _action = self._create_document()
        self.assertEqual(record.course_id, course)
        self.assertEqual(len(Course.search([('start', '=', 2071)])), 1)

    def test_a_document_record_reuses_an_existing_course(self):
        record, _action = self._create_document(accredited_year=2081)
        self.assertEqual(record.course_id, self.past_course)

    def test_a_document_record_takes_any_study(self):
        # No teaching plan is needed: every study is offered.
        wizard = self.env['ems.external_record_wizard'].new(
            {'student_id': self.student.id, 'record_kind': 'document'})
        self.assertIn(self.study_no_plan, wizard.available_study_ids._origin)
        self.assertIn(self.study, wizard.available_study_ids._origin)

    def test_a_document_record_only_of_a_course_already_over(self):
        # 2083 is the current course (2082-2083); 2082 would be the course just before it.
        for accredited_year in (2083, 2090):
            with self.subTest(accredited_year=accredited_year), self.assertRaises(UserError):
                self._create_document(accredited_year=accredited_year)

    def test_a_document_record_of_a_course_already_in_the_history_is_rejected(self):
        self._create()
        with self.assertRaises(UserError):
            self._create_document(accredited_year=2081)

    def test_a_document_record_needs_its_document(self):
        # Required in the view too: checked again on the server.
        wizard = self.env['ems.external_record_wizard'].create({
            'student_id': self.student.id, 'record_kind': 'document', 'accredited_year': 2072,
            'study_id': self.study_no_plan.id, 'document_type': 'homologation',
            'origin_centre_name': 'Lycée Inventé'})
        with self.assertRaises(UserError):
            wizard.action_create()

    def test_a_document_record_needs_a_centre_or_a_country(self):
        form = self._document_form()
        form.origin_country_id = self.env['res.country']
        wizard = form.save()
        with self.assertRaises(UserError):
            wizard.action_create()
        wizard.origin_centre_name = 'Lycée Inventé'
        wizard.action_create()
        self.assertEqual(self.student.year_record_ids.origin_centre_name, 'Lycée Inventé')

    # --- one entry for every previous record (issue #983) ------------------------

    def test_a_previous_curriculum_goes_on_to_its_own_import(self):
        form = self._form(user=self.secretary)
        form.record_kind = 'previous_curriculum'
        action = form.save().action_create()
        self.assertEqual(action['res_model'], 'ems.previous_curriculum_wizard')
        self.assertEqual(action['context']['default_student_id'], self.student.id)
        self.assertFalse(self.student.year_record_ids)

    def test_a_record_with_or_without_modules_needs_its_study(self):
        # Required in the view only, so that a previous curriculum can go on without one.
        for kind in ('modules', 'document'):
            wizard = self.env['ems.external_record_wizard'].create({
                'student_id': self.student.id, 'record_kind': kind, 'course_id': self.past_course.id,
                'accredited_year': 2072, 'document_type': 'homologation',
                'origin_centre_name': 'Lycée Inventé', 'certificate_file': base64.b64encode(b'%PDF')})
            with self.subTest(kind=kind), self.assertRaises(UserError):
                wizard.action_create()

    def test_a_document_is_never_read_as_an_esfera_certificate(self):
        form = self._document_form()
        form.certificate_file = base64.b64encode(self._certificate())
        wizard = form.save()
        self.assertFalse(wizard.line_ids)
        self.assertFalse(wizard.certificate_message)

    def test_a_document_records_title_has_no_effect_on_the_student(self):
        # Kept for consultation only: no graduation, and never a title of this centre, even when
        # this centre's code is typed.
        group = create_level_study_group(self, 'EXRD')[2]
        self.student.main_group_id = group
        record, _action = self._create_document()
        record.write({'origin_centre_code': self.env.company.center_code, 'title_obtained': True})
        self.assertFalse(self.student.has_graduated)
        self.assertEqual(self.student.main_group_id, group)
        convalidation = self.env['ems.convalidation'].new({'student_id': self.student.id})
        self.assertFalse(convalidation.has_centre_title)

    def test_a_document_records_average_grade_is_out_of_ten(self):
        form = self._document_form()
        form.average_grade = 11
        wizard = form.save()
        with self.assertRaises(Exception):
            wizard.action_create()

    def test_a_teacher_may_not_add_a_document_record(self):
        wizard = self._document_form().save()
        with self.assertRaises(UserError):
            wizard.with_user(self.teacher).action_create()

    # --- reading the Esfera academic record PDF ----------------------------------

    def _certificate(self, identifier=None, rows=None, own_centre_block=False):
        """An invented certificate of the past course: module A with its placement still pending,
        module B whose grade differs from what this centre's RA weights give, module C (no
        teaching plan that course) and an optional module of the other centre."""
        rows = rows or [
            ('EXRSUBA_EXR1', 'Module A', 'MP', 'Pendent de qualificar'),
            ('EXRSUBA_EXR1_01EM', "Estada a l'empresa", 'EM', 'Pendent'),
            ('EXRSUBA_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-7'),
            ('EXRSUBA_EXR1_02RA', 'Outcome two', 'RA', 'Assolit-6'),
            ('EXRSUBB_EXR1', 'Module B', 'MP', '9'),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-8'),
            ('EXRSUBC_EXR1', 'Module C', 'MP', '6'),
            ('EXRSUBC_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-6'),
            ('M_OP_09', 'Other optional', 'MP_', 'No presentat'),
        ]
        courses = [('08999999', 'Institut Inventat', '2080/2081', rows)]
        if own_centre_block:
            courses.append(('08000777', 'This centre', '2081/2082', [
                ('EXRSUBB_EXR1', 'Module B', 'MP', '7'),
                ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-7'),
            ]))
        return build_academic_record_pdf(identifier or self.student.student_id, 'EXR1', courses)

    def _read(self, pdf, user=None):
        form = self._form(user)
        form.certificate_file = base64.b64encode(pdf)
        return form

    def _module_line(self, wizard, code):
        return wizard.line_ids.filtered(lambda line: line.certificate_code == code)

    def test_the_certificate_fills_in_the_record(self):
        wizard = self._read(self._certificate()).save()
        self.assertEqual(wizard.origin_centre_name, 'Institut Inventat')
        self.assertEqual(wizard.origin_centre_code, '08999999')
        self.assertEqual(wizard.study_id, self.study)
        self.assertEqual(wizard.course_id, self.past_course)
        self.assertEqual(wizard.certificate_student_identifier, self.student.student_id)
        module_a = self._module_line(wizard, 'EXRSUBA_EXR1')
        self.assertEqual(module_a.subject_id, self.subject_a)
        self.assertTrue(module_a.to_import)
        self.assertEqual(module_a.certificate_text, 'Pendent de qualificar')
        outcome = self._module_line(wizard, 'EXRSUBA_EXR1_01RA')
        self.assertEqual((outcome.kind, outcome.score, outcome.is_scored), ('outcome', 7, True))
        self.assertEqual(outcome.label, self.outcomes_a[0].display_name)
        self.assertEqual(self._module_line(wizard, 'EXRSUBA_EXR1_01EM').kind, 'placement')

    def test_the_review_grid_flags_what_needs_attention(self):
        wizard = self._read(self._certificate()).save()
        self.assertFalse(self._module_line(wizard, 'EXRSUBA_EXR1').warning)
        self.assertIn('9', self._module_line(wizard, 'EXRSUBB_EXR1').warning)
        module_c = self._module_line(wizard, 'EXRSUBC_EXR1')
        self.assertEqual(module_c.subject_id, self.subject_c)
        self.assertFalse(module_c.to_import)
        self.assertTrue(module_c.warning)
        optional = self._module_line(wizard, 'M_OP_09')
        self.assertFalse(optional.subject_id)
        self.assertFalse(optional.to_import)
        self.assertTrue(optional.warning)

    def test_a_learning_outcome_not_achieved_is_left_ungraded(self):
        wizard = self._read(self._certificate(rows=[
            ('EXRSUBB_EXR1', 'Module B', 'MP', '3'),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'No assolit'),
        ])).save()
        outcome = self._module_line(wizard, 'EXRSUBB_EXR1_01RA')
        self.assertEqual((outcome.score, outcome.is_scored), (0, False))
        wizard.action_create()
        subject_record = self.student.year_record_ids.subject_record_ids
        self.assertEqual(subject_record.state, 'failed')
        self.assertEqual(self.student.year_record_ids.academic_result, 'partial')

    def test_create_from_the_certificate_adds_every_module_at_once(self):
        self._read(self._certificate(), user=self.secretary).save().action_create()
        record = self.student.year_record_ids
        self.assertTrue(record.is_external)
        self.assertEqual(record.course_id, self.past_course)
        self.assertEqual(record.subject_record_ids.subject_id, self.subject_a | self.subject_b)
        self.assertTrue(record.certificate_file)
        self.assertEqual(record.academic_result, 'full')
        by_subject = {line.subject_id: line for line in record.subject_record_ids}
        # Module A: placement still pending, so it waits for the current tutor's EM grade.
        module_a = by_subject[self.subject_a]
        self.assertEqual(module_a.state, 'passed')
        self.assertTrue(module_a.final_pending)
        self.assertEqual(module_a.outcome_record_ids.mapped('final_score'), [7, 6])
        self.assertEqual(module_a.review_user_id, self.secretary)
        # Module B: the certificate's 9 prevails over the 8 this centre's weights give.
        module_b = by_subject[self.subject_b]
        self.assertEqual((module_b.internal_grade, module_b.final_grade), (9, 9))
        self.assertTrue(module_b.is_overridden)
        body = self.student.message_ids[0].body
        self.assertIn('Institut Inventat', body)
        self.assertIn(module_b.subject_name, body)

    def test_a_course_already_in_the_history_is_left_out(self):
        self.env['ems.student.year_record'].create({
            'student_id': self.student.id, 'course_id': self.other_past_course.id})
        wizard = self._read(self._certificate(own_centre_block=True)).save()
        self.assertEqual(wizard.line_ids.course_id, self.past_course)

    def test_a_record_of_this_centre_from_before_ems_is_offered_too(self):
        # A former student from before EMS: the certificate's course was graded here.
        wizard = self._read(self._certificate(own_centre_block=True)).save()
        self.assertEqual(wizard.line_ids.course_id, self.past_course | self.other_past_course)
        wizard.action_create()
        own = self.student.year_record_ids.filtered(lambda record: record.course_id == self.other_past_course)
        self.assertEqual(own.origin_centre_code, '08000777')
        other = self.student.year_record_ids - own
        self.assertEqual(other.origin_centre_code, '08999999')
        # A title this centre granted before EMS is this centre's title.
        own.title_obtained = True
        self.assertTrue(self.env['ems.convalidation'].new({'student_id': self.student.id}).has_centre_title)

    def test_a_course_missing_from_ems_is_flagged_and_not_imported(self):
        pdf = build_academic_record_pdf(self.student.student_id, 'EXR1', [(
            '08999999', 'Institut Inventat', '2070/2071', [
                ('EXRSUBB_EXR1', 'Module B', 'MP', '9'),
                ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-8'),
            ])])
        wizard = self._read(pdf).save()
        module_b = self._module_line(wizard, 'EXRSUBB_EXR1')
        self.assertFalse(module_b.to_import)
        self.assertIn('2070-2071', module_b.warning)
        with self.assertRaises(UserError):
            wizard.action_create()

    def test_another_students_certificate_is_rejected(self):
        form = self._form()
        form.certificate_file = base64.b64encode(self._certificate(identifier='TEST999999'))
        wizard = form.save()
        with self.assertRaises(UserError):
            wizard.action_create()
        self.assertFalse(self.student.year_record_ids)

    def test_a_certificate_whose_student_identifier_cannot_be_read_is_rejected(self):
        pdf = build_academic_record_pdf('', 'EXR1', [('08999999', 'Institut Inventat', '2080/2081', [
            ('EXRSUBB_EXR1', 'Module B', 'MP', '9'),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-8'),
        ])])
        wizard = self._read(pdf).save()
        self.assertFalse(wizard.certificate_student_identifier)
        with self.assertRaises(UserError):
            wizard.action_create()
        self.assertFalse(self.student.year_record_ids)

    def test_a_student_without_an_idalu_cannot_take_a_certificate(self):
        # A legacy student, from before the IDALU was required (issue #460).
        self.env.cr.execute("UPDATE res_partner SET student_id = NULL WHERE id = %s", [self.student.id])
        self.student.invalidate_recordset(['student_id'])
        wizard = self._read(self._certificate(identifier='TEST999998')).save()
        with self.assertRaises(UserError):
            wizard.action_create()
        self.assertFalse(self.student.year_record_ids)

    def test_a_module_ticked_without_a_teaching_plan_is_rejected(self):
        wizard = self._read(self._certificate()).save()
        self._module_line(wizard, 'EXRSUBC_EXR1').to_import = True
        with self.assertRaises(UserError):
            wizard.action_create()

    def test_a_file_that_is_not_an_academic_record_falls_back_to_the_manual_way(self):
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.drawString(20, 800, 'Any other document')
        pdf.save()
        form = self._read(buffer.getvalue())
        self.assertTrue(form.certificate_message)
        self.assertFalse(form.line_ids)

    # --- the other centre's optional modules -----------------------------------

    def _optional_certificate(self, second_qualification):
        return self._certificate(rows=[
            ('EXRSUBB_EXR1', 'Module B', 'MP', '8', 66),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'Assolit-8'),
            ('M_OP_01', 'Other optional one', 'MP_', '7', 66),
            ('M_OP_02', 'Other optional two', 'MP_', second_qualification, 33),
        ])

    def _recognition_line(self, wizard):
        return wizard.line_ids.filtered(lambda line: line.kind == 'optional')

    def test_passed_optional_modules_covering_the_hours_pass_this_centres_one(self):
        wizard = self._read(self._optional_certificate('9')).save()
        line = self._recognition_line(wizard)
        self.assertEqual(line.subject_id, self.subject_opt)
        self.assertEqual(line.hours, 99)
        # (7 * 66 + 9 * 33) / 99 = 7.67, hours-weighted and rounded.
        self.assertEqual(line.score, 8)
        self.assertTrue(line.to_import)
        # The other centre's optional modules are never imported as such.
        self.assertFalse(self._module_line(wizard, 'M_OP_01').to_import)
        self.assertTrue(self._module_line(wizard, 'M_OP_01').warning)
        wizard.action_create()
        recognized = self.student.year_record_ids.subject_record_ids.filtered('is_recognized')
        self.assertEqual(recognized.subject_id, self.subject_opt)
        self.assertEqual((recognized.state, recognized.internal_grade, recognized.final_grade),
                         ('passed', 8, 8))
        self.assertFalse(recognized.outcome_record_ids)
        self.assertIn('M_OP_01', recognized.notes)
        # A recognised module has no learning outcomes for a grade review to correct...
        review = self.env['ems.grade_review_wizard'].create({
            'record_id': recognized.record_id.id, 'operation': 'correct',
            'subject_record_id': recognized.id, 'resolution': 'Test'})
        with self.assertRaises(UserError):
            review.action_apply()
        # ...and recomputing the record's subjects from their outcomes leaves it alone.
        recognized._recompute_from_outcomes()
        self.assertEqual(recognized.state, 'passed')

    def test_passed_optional_modules_short_of_the_hours_are_not_imported(self):
        wizard = self._read(self._optional_certificate('No presentat')).save()
        line = self._recognition_line(wizard)
        self.assertEqual(line.hours, 66)
        self.assertFalse(line.to_import)
        self.assertIn('66', line.warning)
        wizard.action_create()
        self.assertFalse(self.student.year_record_ids.subject_record_ids.filtered('is_recognized'))

    def test_no_passed_optional_module_no_recognition(self):
        # The default certificate's only optional module (M_OP_09) was not sat.
        wizard = self._read(self._certificate()).save()
        self.assertFalse(self._recognition_line(wizard))

    # --- Esfera's record screen printed to PDF (issue #705) ---------------------

    def _printed_certificate(self, rows):
        return build_academic_record_pdf(self.student.student_id, 'EXR1', [
            ('08999999', 'Institut Inventat', '2080/2081', rows)], printed=True)

    def test_a_printed_record_is_read_and_imported_like_the_issued_one(self):
        wizard = self._read(self._printed_certificate([
            ('EXRSUBA_EXR1', 'Module A', 'MP', 'PQ', 99),
            ('EXRSUBA_EXR1_01EM', "Estada a l'empresa", 'EM', 'PDT', 33),
            ('EXRSUBA_EXR1_01RA', 'Outcome one', 'RA', 'A7'),
            ('EXRSUBA_EXR1_02RA', 'Outcome two', 'RA', 'A6'),
            ('EXRSUBB_EXR1', 'Module B', 'MP', 'A9', 66),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'A8'),
            ('EXRSUBC_EXR1', 'Module C', 'MP', 'A6', 33),
            ('EXRSUBC_EXR1_01RA', 'Outcome one', 'RA', 'NA'),
        ]), user=self.secretary).save()
        # No study token in the heading: the study comes from the module codes.
        self.assertEqual(wizard.study_id, self.study)
        self.assertEqual((wizard.origin_centre_code, wizard.origin_centre_name),
                         ('08999999', 'Institut Inventat'))
        self.assertEqual(wizard.course_id, self.past_course)
        self.assertEqual(wizard.certificate_student_identifier, self.student.student_id)
        # The short codes read as the issued PDF's wording.
        self.assertEqual(self._module_line(wizard, 'EXRSUBA_EXR1').certificate_text, 'Pendent de qualificar')
        self.assertEqual(self._module_line(wizard, 'EXRSUBA_EXR1_01EM').kind, 'placement')
        outcome = self._module_line(wizard, 'EXRSUBA_EXR1_01RA')
        self.assertEqual((outcome.kind, outcome.score, outcome.is_scored), ('outcome', 7, True))
        not_achieved = self._module_line(wizard, 'EXRSUBC_EXR1_01RA')
        self.assertEqual((not_achieved.certificate_text, not_achieved.is_scored), ('No assolit', False))
        self.assertEqual(self._module_line(wizard, 'EXRSUBB_EXR1').hours, 66)
        wizard.action_create()
        record = self.student.year_record_ids
        self.assertEqual(record.subject_record_ids.subject_id, self.subject_a | self.subject_b)
        by_subject = {line.subject_id: line for line in record.subject_record_ids}
        self.assertTrue(by_subject[self.subject_a].final_pending)
        self.assertEqual((by_subject[self.subject_b].internal_grade, by_subject[self.subject_b].final_grade),
                         (9, 9))

    def test_another_centres_opt_module_counts_towards_this_centres_optional(self):
        # A printed record types the other centre's optional module "MP", not "MP_OP_CEN".
        wizard = self._read(self._printed_certificate([
            ('EXRSUBB_EXR1', 'Module B', 'MP', 'A8', 66),
            ('EXRSUBB_EXR1_01RA', 'Outcome one', 'RA', 'A8'),
            ('OPTX_EXR1', 'Other optional', 'MP', 'A8', 99),
            ('OPTX_EXR1_01RA', 'Outcome one', 'RA', 'A8'),
        ])).save()
        other_optional = self._module_line(wizard, 'OPTX_EXR1').filtered(lambda line: line.kind == 'module')
        self.assertTrue(other_optional.is_optional)
        self.assertFalse(other_optional.to_import)
        line = self._recognition_line(wizard)
        self.assertEqual((line.subject_id, line.hours, line.score), (self.subject_opt, 99, 8))
        self.assertTrue(line.to_import)
