# -*- coding: utf-8 -*-
"""The course transition in the background and the records it deletes (issue #1100)."""

from datetime import date, timedelta
from unittest.mock import patch

from psycopg2.errors import LockNotAvailable

from odoo import fields
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.tools import mute_logger

from ..models.settings.course_transition import MAX_RESUMES
from .common import ROLE_GROUP_XMLIDS, create_role_user, finish_course_transition
from .test_course_transition import CourseTransitionCase

RUN = 'odoo.addons.ems.models.settings.course_transition'
# A unique constraint without the course or a record that has it, and why it is no problem.
UNIQUE_BY_PARENT = {('ems_grade_claim', 'claim_key'): "its text starts with the id of the evaluation session"}


class CourseDataCase(CourseTransitionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.models = cls.env['ems.course_transition']._course_data_models()
        cls.admin = create_role_user(cls, 'academic_admin', 'ctr_admin')
        # Ex officio withdrawals need an educational stage.
        (cls.group1 | cls.group2 | cls.group_other).study_id.level_id.education_stage = 'post_compulsory'

    def _year_of(self, name, group=None):
        """A student with one record of every model the transition deletes. {model: record}"""
        group = group or self.group1
        student = self._student(name, group=group)
        enrollment = self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': group.id, 'subject_id': self.subject_int.id})
        session = self._session(group, self.subject_int, state='open')
        session._ems_add_students_lines(student)
        outcome_line, subject_line = session.grade_outcome_line_ids, session.grade_subject_line_ids
        outcome_line.write({'score': 7, 'is_scored': True})
        template = self._template([group])
        # Each student at their own time: the teacher is the same one.
        start = 9.0 + self.env['ems.attendance_schedule'].search_count([('space_id', '=', self.space.id)])
        schedule = self.env['ems.attendance_schedule'].with_context(**self.BYPASS).create({
            'attendance_template_id': template.id, 'weekday': '0', 'start_time': start, 'end_time': start + 1, 'space_id': self.space.id})
        slot = self.env['ems.enrollment.slot'].create({
            'enrollment_id': enrollment.id, 'group_id': group.id, 'weekday': '0', 'start_time': start, 'end_time': start + 1})
        header = self.env['ems.attendance_session_header'].create({
            'attendance_schedule_id': schedule.id, 'date': date(2026, 5, 4), 'mode': 'scheduled',
            'session_teacher_id': self.teacher.id})
        line = header.attendance_session_line_ids.filtered(lambda line: line.student_id == student)
        issue_student = self._attendance_issue(student)
        status = self.env['ems.attendance_issue_status'].create({
            'attendance_issue_student_id': issue_student.id, 'attendance_session_line_id': line.id, 'send_to': 'x@example.com'})
        claim = self.env['ems.grade_claim'].sudo().create({
            'grade_subject_id': session.id, 'student_id': student.id, 'subject_line_id': subject_line.id,
            'outcome_line_id': outcome_line.id, 'kind': 'outcome', 'reason': "Test"})
        request = self.env['ems.grade_change_request'].sudo().create({
            'grade_subject_id': session.id, 'student_id': student.id, 'reason': "Test",
            'line_ids': [(0, 0, {'outcome_line_id': outcome_line.id, 'new_score': 9})]})
        case_file = self.env['ems.ex_officio_withdrawal'].sudo().create({
            'student_id': student.id, 'first_absence_date': date(2026, 5, 4)})
        reviews = self.env['ems.ex_officio_withdrawal.review'].sudo()
        review = reviews.search([('withdrawal_id', '=', case_file.id), ('line_id', '=', line.id)]) or reviews.create({
            'withdrawal_id': case_file.id, 'line_id': line.id, 'kind': 'attendance'})
        session.evaluation_id.state = 'final'
        records = (enrollment, slot, session, session.evaluation_id, outcome_line, subject_line, line, issue_student,
                   issue_student.attendance_issue_tutor_id, status, claim, request, request.line_ids, review)
        self.assertTrue(all(len(record) == 1 for record in records), records)
        return student, {record._name: record.sudo(False) for record in records}

    def _launched(self, until=(), **kwargs):
        wizard = self._previewed(**kwargs)
        return self._run(wizard, until)

    def _rows(self, record):
        """Whether the row is still in the database, whatever EMS says."""
        self.env.flush_all()
        self.env.cr.execute(f'SELECT count(*) FROM "{record._table}" WHERE id IN %s', [tuple(record.ids)])
        return self.env.cr.fetchone()[0]


class TestCourseData(CourseDataCase):
    """What every model with the mixin keeps, checked over all of them: a new one is covered from the
    day it is added."""

    def test_the_models_are_every_one_the_transition_reaches(self):
        """Whatever the database deletes with one of these records has to be marked with it, or it would
        still be shown while its parent is gone."""
        names = {model._name for model in self.models}
        for name, model in self.env.registry.items():
            if model._abstract or model._transient or not model._auto or name in names:
                continue
            for field in model._fields.values():
                if field.type == 'many2one' and field.store and field.comodel_name in names:
                    self.assertEqual(field.ondelete, 'set null', f"{field} needs ems.course_data_mixin in {name}")

    def test_no_unique_constraint_forgets_the_course(self):
        """Next course's record must not clash with last year's while that one waits to be deleted."""
        tables = {model._table: model for model in self.models}
        self.env.cr.execute("""
            SELECT tab.relname, array_agg(col.attname::text)
              FROM pg_index idx JOIN pg_class tab ON tab.oid = idx.indrelid
              JOIN pg_attribute col ON col.attrelid = tab.oid AND col.attnum = ANY(idx.indkey)
             WHERE idx.indisunique AND NOT idx.indisprimary AND tab.relname = ANY(%s)
             GROUP BY tab.relname, idx.indexrelid
        """, [list(tables)])
        found = self.env.cr.fetchall()
        self.assertGreaterEqual(len(found), 5)
        for table, columns in found:
            parents = {name for name, _comodel in self.env['ems.course_transition']._parents(tables[table])}
            self.assertTrue('course_id' in columns or parents & set(columns) or any((table, name) in UNIQUE_BY_PARENT for name in columns),
                            f"A unique constraint of {table} needs the course: {columns}")

    def test_a_marked_record_cannot_be_reached_by_any_route(self):
        _student, records = self._year_of('CTR Hidden')
        self.assertEqual(set(records), {model._name for model in self.models})
        kept = self._year_of('CTR Kept', group=self.group2)[1]
        # Every stored relation that points at them.
        fields_to = [(model, field) for name, model in self.env.items() if not model._abstract and model._auto
                     for field in model._fields.values() if field.relational and field.store and field.comodel_name in records]
        run = self._launched(until=('cleaning',), studies=self.study_other)
        self.env.flush_all()
        for name, record in records.items():
            self.env.cr.execute(f'UPDATE "{record._table}" SET pending_deletion_id = %s WHERE id = %s', [run.id, record.id])
        self.env.invalidate_all()
        for name, record in records.items():
            for env in (self.env, self.env(user=self.admin), self.env(context={'active_test': False})):
                with self.subTest(model=name, su=env.su, uid=env.uid):
                    model, domain = env[name], [('id', '=', record.id)]
                    self.assertFalse(model.search(domain))
                    self.assertEqual(model.search_count(domain), 0)
                    self.assertEqual(model._read_group(domain, [], ['__count']), [(0,)])
                    self.assertEqual(model.web_search_read(domain, {'id': {}})['length'], 0)
                    self.assertFalse(model.search_read(domain, ['id']))
                    self.assertFalse(model.name_search('', domain))
                    self.assertTrue(model.search([('id', '=', kept[name].id)]), "Only the marked one")
                    self.assertFalse(model.browse(record.id).exists())
                    self.assertEqual(model.browse([record.id, kept[name].id]).exists(), kept[name])
                    # As with any deleted record: read() leaves it out and a field of it raises.
                    self.env.invalidate_all()
                    self.assertEqual(model.browse(record.id).read(['course_id']), [])
                    self.env.invalidate_all()
                    self.assertEqual(model.browse(record.id).web_read({'course_id': {}}), [])
                    for read in (lambda: model.browse(record.id).course_id, lambda: model.browse(record.id).export_data(['course_id'])):
                        self.env.invalidate_all()
                        with self.assertRaises(MissingError):
                            read()
            self.env.invalidate_all()
            own = self.env(user=self.admin)[name].browse(record.id)
            # assertRaises() of Odoo takes a single class: UserError is the parent of the other two.
            with self.assertRaises(UserError):
                own.write({'pending_deletion_id': False})
            with self.assertRaises(UserError):
                own.unlink()
        for model, field in fields_to:
            if field.groups == '.' or field.type == 'many2one' and model._name in records:
                continue
            with self.subTest(field=str(field)):
                hidden = records[field.comodel_name]
                self.assertFalse(self.env[model._name].with_context(active_test=False).search([(f"{field.name}.id", '=', hidden.id)]))

    def test_a_relation_shows_only_what_is_left(self):
        student, records = self._year_of('CTR Relations')
        run = self._launched(until=('cleaning',), studies=self.study_other)
        session, evaluation = records['ems.grade_subject'], records['ems.grade_evaluation']
        self.assertTrue(student.enrollment_ids and session.grade_subject_line_ids and evaluation.grade_subject_ids)
        for record in (records['ems.enrollment'], records['ems.grade_subject_line']):
            self.env.cr.execute(f'UPDATE "{record._table}" SET pending_deletion_id = %s WHERE id = %s', [run.id, record.id])
        self.env.invalidate_all()
        self.assertFalse(student.enrollment_ids)
        self.assertFalse(session.grade_subject_line_ids)
        self.assertTrue(session.grade_outcome_line_ids)
        self.assertFalse(self.env['res.partner'].search([('enrollment_ids.subject_id', '=', self.subject_int.id), ('id', '=', student.id)]))

    def test_the_mark_of_a_run_not_applied_means_nothing(self):
        student, records = self._year_of('CTR Prepared')
        run = self._launched(until=('applying',))
        self.assertFalse(run.applied)
        for name, record in records.items():
            with self.subTest(model=name):
                self.assertTrue(self.env[name].search([('id', '=', record.id)]))
                self.assertTrue(record.exists())
        self.assertTrue(student.enrollment_ids)

    # --- the course of each record -----------------------------------------------------------------

    def test_within_a_course_a_record_is_still_unique(self):
        student = self._student('CTR Unique')
        for model, vals in (
                ('ems.enrollment', {'student_id': student.id, 'group_id': self.group1.id, 'subject_id': self.subject_int.id}),
                ('ems.grade_subject', {'group_id': self.group1.id, 'subject_id': self.subject_int.id, 'round': '1'}),
                ('ems.grade_evaluation', {'group_id': self.group2.id, 'round': '2'})):
            with self.subTest(model=model):
                self.env[model].create(vals)
                with self.assertRaises(Exception), self.env.cr.savepoint(), mute_logger('odoo.sql_db'):
                    self.env[model].create(vals)

    def test_next_courses_records_do_not_clash_with_the_ones_to_delete(self):
        student, records = self._year_of('CTR Same Again')
        self._order(student, self.group1, state='sale')
        self._launched(until=('cleaning',))
        self.assertEqual(self._rows(records['ems.enrollment']), 1)
        self.assertEqual(student.enrollment_ids.mapped(lambda line: (line.group_id, line.subject_id, line.course_id)),
                         [(self.group1, self.subject_int, self.target_course)])
        session = self._session(self.group1, self.subject_int, state='open')
        self.assertNotEqual(session.evaluation_id, records['ems.grade_evaluation'])
        self.assertEqual(session.evaluation_id.course_id, self.target_course)
        self.assertEqual(self._rows(records['ems.grade_subject']), 1)

    def test_every_creator_sets_the_course_half_way_through_the_transition(self):
        """The studies already transitioned are in the next course; the rest, in the one that ends."""
        moved = self._student('CTR Moved')
        self._order(moved, self.group2, state='sale')
        staying = self._student('CTR Staying', group=self.group_other)
        self._applied()
        self.assertEqual(self.env.company.current_course_id, self.source_course)
        self.assertEqual(moved.enrollment_ids.course_id, self.target_course)
        reinforcement = self.env['ems.group'].create({
            'name': 'CTR Reinforcement', 'group_type': 'reinforcement', 'parent_group_ids': [(6, 0, self.group2.ids)]})
        Enrollment = self.env['ems.enrollment']
        for student, group, course in ((moved, self.group1, self.target_course), (staying, self.group_other, self.source_course),
                                       (self._student('CTR Late', group=self.group1), self.group1, self.target_course),
                                       (staying, reinforcement, self.target_course)):
            with self.subTest(student=student.name, group=group.name):
                self.assertEqual(Enrollment.create({
                    'student_id': student.id, 'group_id': group.id, 'subject_id': self.subject_ext.id}).course_id, course)
        for group, course in ((self.group2, self.target_course), (self.group_other, self.source_course)):
            session = self._session(group, self.subject_int, state='open')
            session.fill_students()
            self.assertEqual(session.course_id, course)
            self.assertEqual(session.evaluation_id.course_id, course)
            self.assertLessEqual(session.grade_subject_line_ids.course_id | session.grade_outcome_line_ids.course_id, course)
        self.assertEqual(self._attendance_issue(moved).course_id, self.target_course)
        self.assertEqual(self._attendance_issue(staying).course_id, self.source_course)

    def test_nobody_chooses_the_course_or_the_mark(self):
        student = self._student('CTR Forged')
        Enrollment = self.env['ems.enrollment'].with_user(self.admin)
        enrollment = Enrollment.create({'student_id': student.id, 'group_id': self.group1.id, 'subject_id': self.subject_int.id,
                                        'course_id': self.target_course.id, 'pending_deletion_id': 1})
        self.assertEqual(enrollment.course_id, self.source_course)
        self.env.cr.execute("SELECT pending_deletion_id FROM ems_enrollment WHERE id = %s", [enrollment.id])
        self.assertEqual(self.env.cr.fetchone(), (None,))
        for vals in ({'course_id': self.target_course.id}, {'pending_deletion_id': 1}):
            with self.assertRaises(AccessError):
                enrollment.write(vals)
        self.assertNotIn('pending_deletion_id', Enrollment.fields_get())

    def test_an_existing_installation_gets_the_course_of_every_record(self):
        """The upgrade: every row is of the current course, those of a transitioned study of the next."""
        _student, records = self._year_of('CTR Upgrade')
        _other, kept = self._year_of('CTR Upgrade Other', group=self.group_other)
        self.study.transition_state = 'transitioned'
        incoming = self.env['ems.course'].search([('is_enrollment_default', '=', True)], limit=1)
        self.env.flush_all()
        for model in self.models:
            with self.subTest(model=model._name), self.env.cr.savepoint(flush=False) as savepoint:
                self.env.cr.execute(f'ALTER TABLE "{model._table}" ALTER COLUMN course_id DROP NOT NULL')
                model._init_column('course_id')
                self.env.cr.execute(f'SELECT id, course_id FROM "{model._table}" WHERE id IN %s', [(records[model._name].id, kept[model._name].id)])
                courses = dict(self.env.cr.fetchall())
                if model._name != 'ems.attendance_issue_tutor':  # the teacher of the fixture tutors no group
                    self.assertEqual(courses[records[model._name].id], incoming.id)
                self.assertEqual(courses[kept[model._name].id], self.source_course.id)
                savepoint.rollback()


class TestCourseTransitionRun(CourseDataCase):

    def _ours(self, run):
        """Every message sent to somebody about the run."""
        return self.env['mail.message'].search([('message_type', '=', 'user_notification'), ('partner_ids', '=', run.user_id.partner_id.id)])

    # --- halfway -----------------------------------------------------------------------------------

    def test_nothing_is_seen_by_any_role_while_it_is_being_deleted(self):
        student, records = self._year_of('CTR Roles')
        self._order(student, self.group2, state='sale')
        users = {role: create_role_user(self, role, f'ctr_{role}') for role in ROLE_GROUP_XMLIDS}
        self.env['hr.employee'].create({'name': 'CTR Tutor', 'employee_type': 'teacher', 'user_id': users['tutor'].id})
        before, Minute = date(2026, 5, 1), self.env['ems.minute']
        records['ems.attendance_session_line'].sudo().status_id = self.env['ems.attendance_status'].search(
            [('category', '=', 'absence'), ('id', '!=', self.env.ref('ems.attendance_status_justified').id)], limit=1)
        self.assertEqual(Minute._ems_board_absences(student, before, before + timedelta(days=30)), (1, 1))
        self.assertTrue(student._ems_portal_grade_claims())
        run = self._launched(until=('cleaning',))
        # Stopped after deleting a single record: the rest is still in the database.
        with patch(f'{RUN}.DELETE_BATCH', 1), patch(f'{RUN}.DELETE_SECONDS', 0.000001):
            run._run_step()
        self.assertEqual(run.state, 'cleaning')
        left = {name: record for name, record in records.items() if self._rows(record)}
        self.assertGreater(len(left), 10)
        for role, user in users.items():
            for name, record in left.items():
                with self.subTest(role=role, model=name):
                    model = self.env[name].with_user(user)
                    if model.has_access('read'):
                        self.assertFalse(model.with_context(active_test=False).search([('id', '=', record.id)]))
                        self.assertEqual(model.search_count([('course_id', '=', self.source_course.id), ('id', '=', record.id)]), 0)
                        self.assertFalse(model.browse(record.id).exists())
        # The screens, reports, portal pages and counts that read them their own way.
        self.assertFalse(student._ems_portal_grade_claims())
        self.assertFalse(student._ems_portal_grade_rounds())
        self.assertFalse(self.env['ems.grade_claim']._ems_claimable_items(student, student))
        self.assertFalse(self.env['ems.grade_evaluation'].get_screen(records['ems.grade_evaluation'].id))
        self.assertFalse(self.env['ems.grade_evaluation'].get_evaluation_view(self.group1.id, '1'))
        self.assertFalse(self.group1.enrolled_student_ids & student)
        self.assertEqual(student.enrollment_ids.course_id, self.target_course)
        self.assertEqual(Minute._ems_board_absences(student, before, before + timedelta(days=30)), (0, 0))
        self.assertNotIn(student.id, self.env['ems.ex_officio_withdrawal']._ems_absence_runs(before, before + timedelta(days=30)))
        header = self.env['ems.attendance_session_header'].with_context(active_test=False).search([('date', '=', date(2026, 5, 4)),
                                                                                                  ('session_teacher_id', '=', self.teacher.id)])
        self.assertTrue(header)
        self.assertFalse(header.attendance_session_line_ids)
        self.assertFalse(self.env['ems.attendance_session_line'].with_context(active_test=False).search([('student_id', '=', student.id)]))
        finish_course_transition(run)
        self.assertEqual(run.state, 'done')
        self.assertEqual([name for name, record in records.items() if self._rows(record)], [])

    def test_the_deletion_goes_on_where_it_was(self):
        _student, records = self._year_of('CTR Interrupted')
        run = self._launched(until=('cleaning',))
        total, steps = run.record_total, 0
        self.assertGreaterEqual(total, len(records))
        with patch(f'{RUN}.DELETE_BATCH', 3), patch(f'{RUN}.DELETE_SECONDS', 0.000001):
            while run.state == 'cleaning':
                run._run_step()
                steps += 1
        self.assertGreater(steps, 3)
        self.assertEqual((run.state, run.record_count, run.progress), ('done', total, 100.0))
        self.assertEqual(sum(self._rows(record) for record in records.values()), 0)

    def test_the_preparation_goes_on_where_it_was(self):
        _student, records = self._year_of('CTR Batches')
        with patch(f'{RUN}.MARK_BATCH', 1), patch(f'{RUN}.MARK_SECONDS', 0.000001):
            run, steps = self._launched(until=('preparing',)), 0
            while run.state == 'preparing':
                run._run_step()
                steps += 1
        self.assertGreater(steps, len(records))
        self.env.cr.execute("SELECT count(*) FROM ems_attendance_session_line WHERE pending_deletion_id = %s", [run.id])
        self.assertEqual(self.env.cr.fetchone()[0], 1)
        self.assertEqual(finish_course_transition(run).state, 'done')

    def test_what_is_written_after_the_preparation_is_deleted_too(self):
        student, _records = self._year_of('CTR Late Record')
        run = self._launched(until=('applying',))
        late = self.env['ems.enrollment'].create({
            'student_id': student.id, 'group_id': self.group1.id, 'subject_id': self.subject_ext.id})
        finish_course_transition(run, until=('cleaning',))
        self.assertFalse(late.exists())
        finish_course_transition(run)
        self.assertFalse(self._rows(late))

    def test_nothing_that_stays_points_at_a_deleted_record(self):
        _student, records = self._year_of('CTR References')
        line = records['ems.attendance_session_line']
        justification = self._past_justification(line.student_id)
        justification.attendance_session_line_ids = [(4, line.id)]
        activity = records['ems.grade_claim'].activity_schedule('mail.mail_activity_data_todo', user_id=self.admin.id)
        attachment = self.env['ir.attachment'].create({
            'name': 'claim.txt', 'raw': b'x', 'res_model': 'ems.grade_claim', 'res_id': records['ems.grade_claim'].id})
        run = self._launched(until=('cleaning',))
        self.assertFalse(justification.attendance_session_line_ids)
        self.assertFalse(activity.exists())
        finish_course_transition(run)
        self.assertFalse(attachment.exists())
        self.assertFalse(self.env['mail.message'].search([('model', '=', 'ems.grade_claim'), ('res_id', '=', records['ems.grade_claim'].id)]))

    def test_the_sessions_of_a_reinforcement_group_go_with_its_parents(self):
        student = self._student('CTR Reinforced')
        reinforcement = self.env['ems.group'].create({
            'name': 'CTR Reinforcement', 'group_type': 'reinforcement', 'parent_group_ids': [(6, 0, self.group1.ids)]})
        shared = self.env['ems.group'].create({
            'name': 'CTR Shared', 'group_type': 'reinforcement', 'parent_group_ids': [(6, 0, (self.group1 | self.group_other).ids)]})
        sessions = {group: self._session(group, self.subject_int) for group in (reinforcement, shared)}
        for session in sessions.values():
            session._ems_add_students_lines(student)
        self._applied()
        self.assertFalse(sessions[reinforcement].exists())
        self.assertTrue(sessions[shared].exists(), "One of its parent groups is still in the course that ends")
        self.assertFalse(sessions[shared].grade_subject_line_ids)

    # --- launching ---------------------------------------------------------------------------------

    def test_the_graduates_leave_the_portal_in_batches(self):
        """The new course does not wait for them, one that fails is told and does not stop the rest,
        and one brought back in the meantime is left alone."""
        names = ('CTR Leaves', 'CTR Fails', 'CTR Is Back')
        leaves, fails, back = graduates = self.env['res.partner'].union(*[self._graduate(name) for name in names])
        run = self._launched(until=('cleaning',))
        self.assertEqual(set(graduates.mapped('contact_type')), {'alumni'})
        self.assertTrue(all(graduates.mapped('active')))
        self.assertIn('3', run.progress_text)
        back._ems_convert_to_student()
        retire = type(graduates)._ems_retire_graduate

        def failing(graduate, **options):
            if graduate == fails:
                raise UserError("Cannot be archived")
            return retire(graduate, **options)
        with patch.object(type(graduates), '_ems_retire_graduate', failing), patch(f'{RUN}.DELETE_SECONDS', 0.000001), \
                mute_logger(RUN):
            run._run_step()
            self.assertEqual(len(run.sudo().graduates_to_retire), 2, "As many as fit in one job")
            finish_course_transition(run)
        self.assertEqual((run.state, leaves.active, fails.active, back.active), ('done', False, True, True))
        self.assertIn("CTR Fails: Cannot be archived", run.warnings)
        notice = self.env['mail.message'].search([('subject', '=', "Graduates to review after the course transition")])
        self.assertEqual(notice.partner_ids, run.user_id.partner_id)

    def test_launching_answers_at_once_and_queues_the_work(self):
        student = self._graded_and_placed('CTR Launched')
        wizard = self._previewed()
        run = self.env['ems.course_transition'].browse(wizard.action_apply()['res_id'])
        self.assertEqual((run.state, run.user_id), ('preparing', self.env.user))
        job = self.env['queue.job'].search([('uuid', '=', run.sudo().job_uuid)])
        self.assertEqual((job.state, job.model_name, job.method_name), ('pending', 'ems.course_transition', '_run_step'))
        self.assertFalse(student.year_record_ids)

    def test_only_one_transition_starts_at_a_time(self):
        self._graded_and_placed('CTR Twice')
        first, second = self._previewed(), self._previewed(self.study_other)
        run = self._run(first, until=('preparing',))
        self._assert_refused(second, "already starting")
        opened = self.env['ems.course_transition'].action_open_transition()
        self.assertEqual((opened['res_model'], opened['res_id']), ('ems.course_transition', run.id))
        # Two at the very same moment do not see each other's: the database refuses the second.
        with patch.object(type(run), '_ems_starting', lambda self: self.browse()), mute_logger('odoo.sql_db'):
            self._assert_refused(second, "already starting")
        # From the moment the new course starts, the next group of studies may go.
        finish_course_transition(run, until=('cleaning',))
        self.assertEqual(self.env['ems.course_transition'].action_open_transition()['res_model'], 'ems.course_transition_wizard')
        self.assertEqual(self._run(second).state, 'done')
        self.assertEqual(finish_course_transition(run).state, 'done')

    def test_a_run_is_only_written_by_the_server(self):
        run = self._launched(until=('preparing',))
        own = run.with_user(self.admin)
        self.assertTrue(own.read(['state', 'progress', 'progress_text', 'result_html']))
        for write in (lambda: own.write({'state': 'done'}), own.unlink, lambda: own.copy(),
                      lambda: own.create({'source_course_id': self.source_course.id, 'target_course_id': self.target_course.id})):
            with self.assertRaises(AccessError):
                write()
        for role in ('teacher', 'head_of_studies', 'secretary'):
            as_role = run.with_user(create_role_user(self, role, f'ctr_run_{role}'))
            for call in (lambda: as_role.read(['state']), as_role.action_open_transition):
                with self.assertRaises(AccessError):
                    call()
        with self.assertRaises(AccessError):
            own.read(['preview'])

    # --- failing -----------------------------------------------------------------------------------

    def test_a_preview_that_no_longer_matches_is_refused_in_the_background(self):
        student = self._graded_and_placed('CTR Changed')
        run = self._launched(until=('applying',))
        self._student('CTR New Arrival')
        finish_course_transition(run)
        self.assertEqual(run.state, 'failed')
        self.assertIn("CTR New Arrival", run.error)
        self.assertFalse(run.applied)
        self.assertEqual(student.main_group_id, self.group1)
        self.assertTrue(student.enrollment_ids)
        self.assertFalse(student.year_record_ids)
        # And it can be launched again, over the marks the first one left.
        again = self._applied()
        self.assertTrue(again.applied)
        self.assertEqual(student.main_group_id, self.group2)

    def test_an_error_half_way_undoes_everything(self):
        student, records = self._year_of('CTR Undone')
        self._order(student, self.group2, state='sale')
        run = self._launched(until=('applying',))
        with patch.object(type(self.env['ems.course_transition_wizard']), '_apply_audit', side_effect=ValueError("boom")), \
                mute_logger(RUN):
            run._run_step()
        self.assertEqual((run.state, run.applied), ('failed', False))
        self.assertTrue(all(record.exists() for record in records.values()))
        self.assertEqual((student.main_group_id, self.study.transition_state), (self.group1, 'active'))

    def test_somebody_writing_the_same_records_only_delays_it(self):
        """The queue tries again: it is not a failure to tell anybody about."""
        self._graded_and_placed('CTR Retried')
        run = self._launched(until=('applying',))
        with patch.object(type(self.env['ems.course_transition_wizard']), '_apply_transition', side_effect=LockNotAvailable()):
            with self.assertRaises(LockNotAvailable):
                run._run_step()
        self.assertEqual(run.state, 'applying')

    def test_the_screen_says_when_it_is_waiting_for_the_queue(self):
        """The queue busy with something else, or stopped: a counter that does not move would say nothing."""
        self._graded_and_placed('CTR Waiting')
        run = self._launched(until=('preparing',)).with_user(self.admin)
        job = self.env['queue.job'].sudo().search([('uuid', '=', run.sudo().job_uuid)])
        now = fields.Datetime.now()
        for state, minutes, waiting in (('pending', 0, False), ('pending', 5, True), ('enqueued', 5, True), ('started', 5, False)):
            with self.subTest(state=state, minutes=minutes):
                self.env.flush_all()
                self.env.cr.execute("UPDATE queue_job SET state = %s, date_created = %s WHERE id = %s",
                                    [state, now - timedelta(minutes=minutes), job.id])
                self.env.invalidate_all()
                self.assertEqual('Waiting for its turn' in run.with_context(lang='en_US').progress_text, waiting)
                if waiting:
                    since = self.env['ems.datetime_utils'].utc_datetime_to_local(now - timedelta(minutes=minutes))
                    self.assertIn(since.strftime('%H:%M'), run.with_context(lang='en_US').progress_text)

    def test_the_notice_goes_only_to_whoever_launched_it(self):
        self._graded_and_placed('CTR Notice')
        bystander = create_role_user(self, 'academic_admin', 'ctr_bystander')
        for fails in (True, False):
            with self.subTest(fails=fails):
                last = self.env['mail.message'].search([], order='id desc', limit=1).id
                mails = self.env['mail.mail'].search([], order='id desc', limit=1).id or 0
                wizard = self._wizard(backup_done=True).with_user(self.admin)
                wizard.action_preview()
                run = self._run(wizard, until=('applying',))
                if fails:
                    self._student('CTR Notice Arrival')
                finish_course_transition(run)
                self.assertEqual(run.state, 'failed' if fails else 'done', run.error)
                messages = self.env['mail.message'].search([('id', '>', last)])
                self.assertEqual(messages.notified_partner_ids | messages.partner_ids, self.admin.partner_id)
                self.assertEqual(len(messages.filtered('partner_ids')), 1)
                # Really sent, although the run works as the very user who gets it.
                self.assertEqual(messages.notified_partner_ids, self.admin.partner_id)
                self.assertEqual(self.env['mail.mail'].search([('id', '>', mails)]).recipient_ids, self.admin.partner_id)
                self.assertNotIn(bystander.partner_id, messages.notified_partner_ids)

    def test_only_the_last_run_says_the_new_course_has_started(self):
        # As if the studies this database already had were done.
        self.env['ems.study'].search([('id', 'not in', (self.study | self.study_other).ids)]).transition_state = 'transitioned'
        for studies, last in ((self.study, False), (self.study_other, True)):
            with self.subTest(last=last):
                wizard = self._previewed(studies)
                self.assertEqual(wizard.will_flip, last)
                run = self._run(wizard)
                self.assertEqual((run.course_changed, self.env.company.current_course_id == self.target_course), (last, last))
                subject = self._ours(run).sorted('id')[-1].subject
                self.assertIn("The new course has started" if last else "The chosen studies are already in the new course", subject)

    def test_a_shortened_list_says_how_many_are_left_out(self):
        wizard = self._wizard()
        names = [f"S{number}" for number in range(12)]
        self.assertEqual(wizard._names(names[:10]), ", ".join(names[:10]))
        self.assertEqual(wizard._names(names), f"{', '.join(names[:10])} and 2 more")
        studies = self.env['ems.study'].create([{'code': f'CTRS{number}', 'acronym': f'CTRS{number}', 'name': f'CTR Study {number}',
                                                 'date': date.today()}
                                                for number in range(12)])
        wizard.write({'pending_study_ids': [(6, 0, studies.ids)], 'will_flip': False})
        warning = wizard._collect_warnings()[-1]
        self.assertTrue(all(study.display_name in warning for study in studies), "Every pending study is named")

    # --- interrupted -------------------------------------------------------------------------------

    def _job(self, run, state):
        job = self.env['queue.job'].search([('uuid', '=', run.sudo().job_uuid)])
        self.env.cr.execute("UPDATE queue_job SET state = %s, exc_message = 'killed' WHERE id = %s", [state, job.id])
        self.env.invalidate_all()
        return job

    def test_a_run_whose_job_is_gone_goes_on(self):
        self._year_of('CTR Restarted')
        run = self._launched(until=('preparing',))
        for state in ('pending', 'started'):
            job = self._job(run, state)
            self.env['ems.course_transition']._cron_resume()
            self.assertEqual(run.sudo().job_uuid, job.uuid, "Its job is still there")
        job = self._job(run, 'failed')
        self.env['ems.course_transition']._cron_resume()
        self.assertEqual(run.state, 'preparing')
        self.assertNotEqual(run.sudo().job_uuid, job.uuid)
        finish_course_transition(run, until=('cleaning',))
        job = self._job(run, 'cancelled')
        self.env['ems.course_transition']._cron_resume()
        self.assertEqual(run.state, 'cleaning')
        self.assertNotEqual(run.sudo().job_uuid, job.uuid)
        self.assertEqual(finish_course_transition(run).state, 'done')

    def test_a_run_that_cannot_start_the_course_is_given_up(self):
        """Never "running" for ever: the launcher is told and may launch it again."""
        student = self._graded_and_placed('CTR Given Up')
        run = self._launched(until=('applying',))
        before = len(self._ours(run))
        self._job(run, 'failed')
        self.env['ems.course_transition']._cron_resume()
        self.assertEqual((run.state, run.error), ('failed', 'killed'))
        self.assertEqual(len(self._ours(run)), before + 1)
        self.assertEqual(student.main_group_id, self.group1)
        self.assertTrue(self._applied().applied)

    def test_a_deletion_that_keeps_failing_is_told_once_and_never_given_up(self):
        self._year_of('CTR Stubborn')
        run = self._launched(until=('cleaning',))
        before = len(self._ours(run))
        for _attempt in range(7):
            self._job(run, 'failed')
            self.env['ems.course_transition']._cron_resume()
        self.assertEqual(run.state, 'cleaning')
        self.assertEqual(len(self._ours(run)), before + 1)
        self.assertEqual(finish_course_transition(run).state, 'done')

    def test_the_cron_writes_in_the_language_of_whoever_launched_it(self):
        """The scheduled job has no language of its own: the reason was told in English."""
        self.env['res.lang']._activate_lang('ca_ES')
        self.admin.lang = 'ca_ES'
        self.env.user.lang = 'en_US'
        cron = self.env['ems.course_transition'].with_context(lang=None)
        self._year_of('CTR Language')

        def launched(state):
            wizard = self._wizard(backup_done=True).with_user(self.admin)
            wizard.action_preview()
            return self._run(wizard, until=(state,))

        run = launched('applying')
        self._job(run, 'cancelled').unlink()
        cron._cron_resume()
        self.assertEqual((run.state, run.error), ('failed', "El servidor es va aturar mentre s'estava fent."))
        run = launched('cleaning')
        run.sudo().resume_count = MAX_RESUMES - 1
        self._job(run, 'cancelled').unlink()
        cron._cron_resume()
        self.assertEqual(self._ours(run)[0].subject, "Els registres del curs passat encara s'han d'esborrar")

    def test_the_note_of_the_company_is_formatted(self):
        """It showed its HTML tags: a plain text is escaped when it is posted."""
        self._student('CTR Note')
        run = self._applied()
        note = self.env.company.partner_id.message_ids[0]
        self.assertIn('<li>', note.body)
        self.assertNotIn('&lt;', note.body)
        self.assertIn('<li>', run.result_html)
