# -*- coding: utf-8 -*-

import logging
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import split_every

from ..shared.server_flag import server_flag

_logger = logging.getLogger(__name__)

STUDENTS_PER_BATCH = 100

# What registering a title does to the student (issue #635), shared by the title wizards.
TITLE_EFFECTS = [
    ('graduate', 'Leaves the centre as a graduate'),
    ('alumni', 'Withdrawal becomes alumni'),
    ('title', 'Title only'),
]

# What gives a previous record without modules its legal validity (issue #983).
DOCUMENT_TYPES = [
    ('certificate', 'Academic certificate'),
    ('homologation', 'Homologation'),
    ('convalidation', 'Convalidation'),
    ('other', 'Other'),
]

# The year record is a frozen COPY of the grades subsystem output — never recalculated
# here. The single source of truth for grade computation is ems.grade_subject_line /
# ems.grade_outcome_line; this model copies their values (and the planning weights in
# force) at generation time, so the history stays self-contained and verifiable after
# the transition wizard deletes the operational records of the outgoing year.


class EmsStudentYearRecord(models.Model):
    _name = 'ems.student.year_record'
    _description = 'Student academic year record: per-course summary of a student.'
    _order = 'student_id asc, study_id asc, course_id asc'
    _sql_constraints = [
        ('unique_student_course', 'unique (student_id, course_id)',
         'A year record already exists for this student and course!'),
        ('average_grade_range', 'CHECK (average_grade IS NULL OR (average_grade >= 0 AND average_grade <= 10))',
         'The average grade goes from 0 to 10.'),
    ]

    student_id = fields.Many2one(string="Student", comodel_name='res.partner',
                                 required=True, ondelete='restrict', index=True)
    course_id = fields.Many2one(string="Course", comodel_name='ems.course',
                                required=True, ondelete='restrict')
    # Snapshot of where the student was that course. The M2o keeps the link while the
    # entity exists; the denormalized name keeps the history readable if it is removed.
    study_id = fields.Many2one(string="Study", comodel_name='ems.study', ondelete='set null')
    study_name = fields.Char(string="Study name")
    level_id = fields.Many2one(string="Level", comodel_name='ems.level', ondelete='set null')
    level_name = fields.Char(string="Level name")
    group_id = fields.Many2one(string="Group", comodel_name='ems.group', ondelete='set null')
    group_name = fields.Char(string="Group name")
    tutor_id = fields.Many2one(string="Tutor", comodel_name='hr.employee', ondelete='set null')
    tutor_name = fields.Char(string="Tutor name")
    shift = fields.Selection(string="Shift", selection=[
        ('morning', 'Morning'),
        ('afternoon', 'Afternoon'),
    ])
    attendance_rate = fields.Float(string="Attendance (%)")
    attendance_issue_count = fields.Integer(
        string="Attendance notifications",
        help="Attendance notifications sent to the family during the course.")
    exit_type = fields.Selection(string="Exit type", selection=[
        ('graduation', 'Graduation'),
        ('withdrawal', 'Withdrawal'),
        ('expulsion', 'Expulsion'),
    ])
    exit_date = fields.Date(string="Exit date")
    # Written by the generator (not computed): admin/secretary may adjust it by hand.
    academic_result = fields.Selection(string="Academic result", selection=[
        ('full', 'Fully passed'),
        ('partial', 'Partially passed'),
        ('repeating', 'Repeating'),
        ('withdrawn', 'Withdrawn'),
    ])
    # The evaluation board's decision (issue #881: the second sitting's, or the 3rd evaluation's),
    # copied when the record is generated.
    # Independent of academic_result, which comes from the destination enrollment and the grades.
    board_decision = fields.Selection(string="Board decision", selection=[
        ('promote', 'Promotes'),
        ('graduate', 'Gets the title'),
        ('repeat', 'Repeats'),
    ], help="What the evaluation board decided for the student that course.")
    # Whether the title was obtained this course. Per record (= per study·course):
    # has_graduated alone is a global, permanent mark that does not say which
    # study/course granted the title. Independent of academic_result: a student can
    # pass everything and still have requirements pending.
    title_obtained = fields.Boolean(string="Title obtained", default=False)
    # A record opened before its course ends, so a subject convalidated during the course is
    # visible in the history straight away (issue #276). It holds only those subjects and no
    # result yet: the generator rewrites it whole when the course is closed (transition,
    # graduation or withdrawal), which is what clears the flag. Until then it does not count
    # as a frozen year - see freeze_on_leaving().
    is_provisional = fields.Boolean(string="Current course", default=False, readonly=True, index=True,
                                    help="The course is still running: the record only holds the subjects "
                                         "convalidated so far, and gets the rest, and its result, when the "
                                         "course is closed.")
    # A course the student took at another centre, typed in from that centre's academic
    # certificate (issue #585) instead of generated from this centre's grade sessions. It has no
    # group, tutor or attendance of ours, and the generator never rewrites it.
    is_external = fields.Boolean(string="Previous record", default=False, readonly=True, index=True,
                                 help="Typed in from an academic certificate (another centre's, or this "
                                      "centre's from before EMS) instead of generated from the grade sessions.")
    # A record created by Odoo's import from a file (issue #998), e.g. the 2024-2025 history
    # imported in August 2026, instead of generated from the grade sessions: like a previous
    # record, it may be deleted if it turns out to be wrong. Set only at creation, see create().
    is_imported = fields.Boolean(string="Imported from a file", default=False, readonly=True,
                                 help="Created by importing a file instead of generated from the grade sessions.")
    origin_centre_name = fields.Char(string="Origin centre", readonly=True)
    origin_centre_code = fields.Char(string="Origin centre code", readonly=True)
    certificate_file = fields.Binary(string="Academic certificate", attachment=True)
    certificate_filename = fields.Char(string="Certificate file name")
    # A previous record without modules (issue #983): studies of any level and year (e.g. foreign
    # studies homologated to ESO), kept with the document that gives them legal validity, for
    # consultation only. Its title has no effect on the student and is never a title of this centre.
    is_document_only = fields.Boolean(string="Document only", default=False, readonly=True, index=True,
                                      help="A previous record kept for consultation only: the document that "
                                           "gives the studies their legal validity, without modules or grades.")
    document_type = fields.Selection(string="Document type", selection=DOCUMENT_TYPES)
    document_studies_name = fields.Char(string="Studies on the document",
                                        help="The studies as the document names them, e.g. a foreign title.")
    origin_country_id = fields.Many2one(string="Origin country", comodel_name='res.country',
                                        ondelete='restrict')
    title_date = fields.Date(string="Title date")
    average_grade = fields.Float(string="Average grade", digits=(4, 2))
    subject_record_ids = fields.One2many(string="Subjects",
                                         comodel_name='ems.student.year_record.subject',
                                         inverse_name='record_id')
    subject_count = fields.Integer(string="Subjects taken", compute='_compute_subject_count')

    @api.depends('subject_record_ids')
    def _compute_subject_count(self):
        for record in self:
            record.subject_count = len(record.subject_record_ids)

    @api.depends('student_id', 'course_id')
    def _compute_display_name(self):
        for record in self:
            record.display_name = \
                f"{record.student_id.display_name or ''} ({record.course_id.name or ''})"

    @api.model_create_multi
    def create(self, vals_list):
        # is_imported comes from Odoo's own importer (base_import sets import_file), never from the
        # caller's values. A forged import_file only flags a record the caller creates itself, which
        # its role could already create as a deletable previous record: it never reaches a record
        # EMS generated, which write() below keeps from being flagged afterwards.
        imported = bool(self.env.context.get('import_file'))
        for vals in vals_list:
            if imported:
                vals['is_imported'] = True
            elif not self.env.su:
                vals.pop('is_imported', None)
        records = super().create(vals_list)
        records.filtered('title_obtained')._ems_register_title()
        return records

    def write(self, vals):
        if 'is_imported' in vals and not self.env.su:
            raise UserError(_("Whether a record of the academic history was imported from a file "
                              "cannot be changed."))
        newly_titled = self.filtered(lambda record: not record.title_obtained) \
            if vals.get('title_obtained') else self.browse()
        result = super().write(vals)
        newly_titled._ems_register_title()
        return result

    # --- titles (issue #635) ---

    def action_title_register_wizard(self):
        """Register the title obtained this course, once the wizard has told what it does to the
        student: the only way to tick it on a record with modules (issue #983)."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_title_register_wizard')
        action['context'] = {'default_record_id': self.id}
        return action

    def _ems_title_effect(self):
        """What registering this record's title does to the student (see TITLE_EFFECTS)."""
        self.ensure_one()
        student = self.student_id
        if student.contact_type == 'withdrawal':
            return 'alumni'
        if student.contact_type == 'student' and student.active and not student.main_group_id:
            return 'graduate'
        return 'title'

    def _ems_register_title(self):
        """Carry a title marked on the history over to the student, whoever marks it: by hand
        on the record, from the student form or with the title import.

        The student is marked as graduated (has_graduated, permanent). A withdrawal becomes
        alumni, keeping its exit data. An active student with no group (not studying here any
        more) leaves the centre as a graduate of the record's course, with the same steps as a
        withdrawal. A student still in a group only gets the mark. Unticking the title undoes
        nothing: has_graduated is permanent.

        Skipped with the 'ems_skip_title_effects' context: the generator (the title comes from
        a graduation the transition or the withdrawal are already processing) and the callers
        that run this method themselves to get its summary.
        Returns {'graduated': int, 'alumni': int, 'revoked': int, 'skipped': int, 'issues': [str]}.
        """
        summary = {'graduated': 0, 'alumni': 0, 'revoked': 0, 'skipped': 0, 'issues': []}
        if server_flag(self.env, 'ems_skip_title_effects'):
            return summary
        today = self.env['ems.datetime_utils'].get_local_today()
        # A record without modules (issue #983) is kept for consultation only: its title has no effect.
        for record in self.filtered(lambda record: not record.is_document_only):
            student = record.student_id
            record_vals = {} if record.academic_result else {'academic_result': 'full'}
            if not student.has_graduated:
                student.write({'has_graduated': True})
            effect = record._ems_title_effect()
            if effect == 'alumni':
                student.write({'contact_type': 'alumni'})
                summary['alumni'] += 1
            elif effect == 'graduate':
                student.write({
                    'exit_type': 'graduation',
                    'exit_course_id': record.course_id.id,
                    'exit_date': today,
                })
                record_vals.update(exit_type='graduation', exit_date=today)
                student._ems_cancel_pending_enrollments()
                leave = student._ems_leave_centre()
                summary['graduated'] += 1
                summary['revoked'] += leave['revoked']
                summary['skipped'] += leave['skipped']
                summary['issues'] += leave['issues']
            if record_vals:
                record.write(record_vals)
        return summary

    # --- generation (called by the withdrawal wizard and the transition wizard) ---

    @api.model
    def generate_for_students(self, students, course, group=None):
        """Create or refresh the year record of each student for the given course.

        Idempotent on (student_id, course_id): an existing record has its copied
        content replaced instead of being duplicated. Must be called while the
        student still has its main_group_id (i.e. before any ex-student conversion),
        unless 'group' names the origin group explicitly — which is what
        freeze_on_leaving() does when the student is already on its way out.
        """
        records = self.browse()
        # The evaluation boards' decisions of every student, read once.
        decisions = self.env['ems.minute.board.student']._ems_final_decisions(students, course)
        # By batches (issue #1100): what the years are copied from is read once for each, and no
        # more than that is ever held in memory.
        for ids in split_every(STUDENTS_PER_BATCH, students.ids):
            batch = students.browse(ids)
            sources = self._ems_year_sources(batch, course)
            records |= self._ems_save_years([self._ems_year_of(student, course, group, decisions, sources) for student in batch])
            self.env.flush_all()
            self.env.invalidate_all()
        return records

    @api.model
    def _ems_year_sources(self, students, course):
        """What the year of each of these students is copied from, read in a few queries for all of
        them: {'rates': {student id: (rate, {subject: rate})}, 'lines': {student id: subject lines},
        'outcomes': {(student id, subject id): outcome lines}, 'passed': {(student id, subject id): bool},
        'records': {student id: their record of the course}, 'issues': {student id: attendance issues},
        'convalidated': {student id: granted convalidation lines}, 'destinations': {student id: next course's enrollment}}."""
        of_students = [('student_id', 'in', students.ids)]
        # Only the fields the copy reads: there are tens of thousands of these lines.
        lines = self.env['ems.grade_subject_line'].search(of_students)
        outcome_lines = self.env['ems.grade_outcome_line'].search_fetch(
            of_students, ['student_id', 'grade_subject_id', 'outcome_id', 'score', 'is_scored', 'ponderation'])
        of_course = [*of_students, ('course_id', '=', course.id)]
        issues = self.env['ems.attendance_issue_student']._read_group(of_students, ['student_id'], ['__count'])
        convalidated = self.env['ems.convalidation.line'].sudo().search(
            [*of_course, ('state', '=', 'granted'), ('convalidation_id.state', '=', 'completed')])
        return {
            'rates': self._ems_attendance_rates(students),
            'lines': {student.id: student_lines for student, student_lines in lines.grouped('student_id').items()},
            'outcomes': outcome_lines.grouped(lambda line: (line.student_id.id, line.grade_subject_id.subject_id.id)),
            'passed': outcome_lines._ems_subjects_passed(),
            'records': {record.student_id.id: record for record in self.search(of_course)},
            'issues': {student.id: count for student, count in issues},
            'convalidated': {student.id: granted for student, granted in convalidated.grouped('student_id').items()},
            'destinations': self._ems_destination_orders(students, course),
        }

    @api.model
    def freeze_on_leaving(self, student, origin_group):
        """Freeze the outgoing course of a student about to be moved out of its group.

        The transition runs study by study, so a student can be pulled out of its
        origin group by the run of its DESTINATION study, before its own study
        transitions. Ordering the runs does not save it: with students finishing ASIX
        to start DAM and others finishing DAM to start ASIX in the same year, whichever
        study goes first strands the other. Once main_group_id is overwritten the origin
        group is gone, and with it the only handle _generate_one() had on the year that
        ended.

        So the history is frozen here instead, at the single choke point every placement
        goes through — bulk and individual alike. Skipped once the origin study has
        transitioned: its own run already froze everybody, and by then the current course
        may well be the incoming one.
        """
        course = self.env.company.current_course_id
        if not course or not origin_group \
                or origin_group.study_id.transition_state == 'transitioned':
            return self.browse()
        # A provisional record (subjects convalidated during the course) is no frozen year: the
        # history of that course still has to be generated here, or it would keep only those.
        if self.search_count([('student_id', '=', student.id), ('course_id', '=', course.id),
                              ('is_provisional', '=', False)]):
            return self.browse()
        return self._generate_one(student, course, group=origin_group)

    @api.model
    def _generate_one(self, student, course, group=None):
        decisions = self.env['ems.minute.board.student']._ems_final_decisions(student, course)
        return self._ems_save_years([
            self._ems_year_of(student, course, group, decisions, self._ems_year_sources(student, course))])

    @api.model
    def _ems_save_years(self, years):
        """Writes what _ems_year_of() returned for each student, and returns their records. What is
        replaced goes in one go and after reading everything: a deletion empties the whole cache."""
        # No effects on the student of the title it may write (see _ems_register_title()): it comes
        # from a graduation already being processed.
        generating = self.with_context(ems_skip_title_effects=True)
        generating.env['ems.student.year_record.subject'].union(*(replaced for _record, _vals, replaced in years)).unlink()
        for record, vals, _replaced in years:
            if record and vals:
                record.with_env(generating.env).write(vals)
        return self.union(*(record for record, _vals, _replaced in years)) | generating.create(
            [vals for record, vals, _replaced in years if vals and not record])

    @api.model
    def _ems_year_of(self, student, course, group, decisions, sources):
        """What the student's record of this course has to hold, for _ems_save_years(): (the record they
        already have, its values or False to leave it as it is, the subjects they replace)."""
        # sudo() the arguments too, not just the model: every caller already reaches this
        # generator through .sudo() (the operator registering an exit is a secretary, who has
        # no rights over grades or attendance), but that only elevates self - a student passed
        # in still carries the caller's own environment, and dereferencing it (group.tutor_id,
        # an hr.employee the secretary cannot read) fails halfway through the withdrawal.
        # Issue #492.
        student = student.sudo()
        group = (group or student.main_group_id).sudo()
        # A record already frozen is never rewritten from an empty group. Once the
        # transition has run, the student has no main_group_id (step 4b detached it) and
        # its live grade lines are gone (step 8 deleted them, precisely because this
        # record replaces them) — so regenerating would overwrite the only surviving
        # trace of the year with blanks. It is not hypothetical: the withdrawal wizard
        # regenerates on every exit, and the manual tells the operator to register the
        # leavers AFTER applying the transition.
        existing = sources['records'].get(student.id, self.browse())
        SubjectRecord = self.env['ems.student.year_record.subject']
        # A course taken at another centre (issue #585) is not this centre's to regenerate:
        # nothing here holds its grades but the record itself.
        if existing and (existing.is_external or not group or existing._ems_is_closed(group)):
            return existing, False, SubjectRecord
        board_line = decisions.get(student.id)
        attendance_rate, subject_rates = sources['rates'].get(student.id, (0.0, {}))
        # The placements graded on the provisional record (issue #1079): nothing else holds them.
        placements = {
            subject_record.subject_id: subject_record.external_grade
            for subject_record in existing.subject_record_ids
            if subject_record.convalidated_without_em and subject_record.external_is_scored}
        subject_vals = self._subject_vals(student, subject_rates, placements, sources)
        subject_vals += self._convalidated_subject_vals(
            student, group.study_id, {vals['subject_id'] for vals in subject_vals}, placements, sources)
        # Grades only the record has: the ones of before a withdrawal, when the student is back.
        kept = existing._ems_subjects_losing_grades(subject_vals)
        if kept:
            _logger.warning("Year record %s: %s saved subject(s) have more grades than the evaluations; kept.",
                            existing.id, len(kept))
            if not existing.exit_type and not any(map(SubjectRecord._ems_graded_count, subject_vals)):
                return existing, False, SubjectRecord
            subject_vals = [vals for vals in subject_vals if vals['subject_id'] not in kept.subject_id.ids]
        all_passed = all(vals['state'] == 'passed' for vals in subject_vals) \
            and all(subject_record.state == 'passed' for subject_record in kept)
        academic_result, title_obtained = self._academic_result(
            student, course, all_passed, sources['destinations'].get(student.id))
        exited_this_course = student.exit_course_id == course
        vals = {
            'student_id': student.id,
            'course_id': course.id,
            'study_id': group.study_id.id,
            'study_name': group.study_id.display_name,
            'level_id': group.level_id.id,
            'level_name': group.level_id.display_name,
            'group_id': group.id,
            'group_name': group.name,
            'tutor_id': group.tutor_id.id,
            'tutor_name': group.tutor_id.name,
            'shift': group.shift,
            'attendance_rate': attendance_rate,
            'attendance_issue_count': sources['issues'].get(student.id, 0),
            'exit_type': student.exit_type if exited_this_course else False,
            'exit_date': student.exit_date if exited_this_course else False,
            'academic_result': academic_result,
            'title_obtained': title_obtained,
            'board_decision': board_line.decision if board_line else False,
            'is_provisional': False,
            'subject_record_ids': [(0, 0, vals) for vals in subject_vals],
        }
        return existing, vals, existing.subject_record_ids - kept

    def _ems_is_closed(self, group):
        """Whether this record is of a year already closed, which the generator never rewrites
        (issue #1106): another course is the current one, or its study has already transitioned
        while others are pending. By then the grades it copied are deleted, and `group`, where the
        student is now, is next course's. Corrections go through the grade review."""
        self.ensure_one()
        current = self.env.company.current_course_id
        return not self.is_provisional and (
            bool(current) and self.course_id != current
            or 'transitioned' in (self.study_id | group.study_id).mapped('transition_state'))

    def _ems_subjects_losing_grades(self, subject_vals):
        """The saved subjects with more grades than `subject_vals`, about to replace them, has. A
        convalidation always replaces: its resolution is the grade."""
        graded = {vals['subject_id']: float('inf') if vals.get('is_convalidated')
                  else self.env['ems.student.year_record.subject']._ems_graded_count(vals) for vals in subject_vals}
        return self.filtered(lambda record: not record.is_provisional).subject_record_ids.filtered(
            lambda subject_record: subject_record._ems_graded_count({
                'internal_grade': subject_record.internal_grade,
                'has_final': subject_record.has_final,
                'external_is_scored': subject_record.external_is_scored,
                'outcome_record_ids': [(0, 0, {'final_is_scored': outcome.final_is_scored})
                                       for outcome in subject_record.outcome_record_ids],
            }) > graded.get(subject_record.subject_id.id, 0))

    @api.model
    def _ems_attendance_rates(self, students):
        """{student id: (global rate, {subject: rate})}, 0-100, of the students with roll-calls. A
        status counts as assistance when its category is 'assistance' (ems.attendance_status), the
        same criterion as the attendance reports. Counted by the database, not line by line."""
        # active_test forced on: the exit wizards run from the students' list, which turns it off,
        # and a session the student was removed from the roll-call of never counts (issue #628).
        counts = self.env['ems.attendance_session_line'].with_context(active_test=True)._read_group(
            [('student_id', 'in', students.ids)], ['student_id', 'subject_id', 'status_id'], ['__count'])
        totals = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for student, subject, status, count in counts:
            for key in (None, subject):
                totals[student.id][key][0] += count
                totals[student.id][key][1] += count if status.category == 'assistance' else 0
        rates = {student_id: {subject: round(100.0 * attended / total, 2) for subject, (total, attended) in by_subject.items()}
                 for student_id, by_subject in totals.items()}
        return {student_id: (by_subject.pop(None), by_subject) for student_id, by_subject in rates.items()}

    @api.model
    def _ems_provisional_record(self, student, course, study):
        """Open the record of a course that is still running, to hold the subjects convalidated
        during it: the history is the one place teachers look a student's grades up, and it
        does not exist until the course is closed. No result, no title, no subjects yet - the
        caller adds the convalidated ones. The group is the student's current one only when it
        belongs to that study (a request completed in summer applies to the next course)."""
        student = student.sudo()
        group = student.main_group_id if student.main_group_id.study_id == study else self.env['ems.group']
        return self.sudo().create({
            'student_id': student.id,
            'course_id': course.id,
            'study_id': study.id,
            'study_name': study.display_name,
            'level_id': study.level_id.id,
            'level_name': study.level_id.display_name,
            'group_id': group.id,
            'group_name': group.name,
            'tutor_id': group.tutor_id.id,
            'tutor_name': group.tutor_id.name,
            'shift': group.shift,
            'is_provisional': True,
        })

    def _ems_reopen_after_undone_withdrawal(self):
        """Undo the freeze a withdrawal applied to the running course (issue #592).

        The course is running again, so its record goes back to what it was before: a
        provisional one holding only the subjects convalidated during it, or nothing at all.
        The grades it froze cannot become grade lines again (the withdrawal deleted those), so
        they are returned as text, one item per graded subject, for the caller to leave in the
        student's chatter."""
        frozen_grades = []
        # Only what the withdrawal froze: the record of a year the transition had already closed is
        # not its doing, and nothing else has those grades (issue #1106).
        for record in self.filtered(lambda record: record.exit_type == 'withdrawal'):
            convalidated = record.subject_record_ids.filtered('is_convalidated')
            for subject_record in record.subject_record_ids - convalidated:
                outcomes = subject_record.outcome_record_ids.filtered('final_is_scored')
                if not (subject_record.has_final or subject_record.internal_grade
                        or subject_record.external_is_scored or outcomes):
                    continue
                grade = subject_record.final_grade if subject_record.has_final \
                    else subject_record.internal_grade
                item = f"{subject_record.subject_name}: {grade}"
                if outcomes:
                    item += " (" + ", ".join(
                        f"{outcome.outcome_name}: {outcome.final_score}" for outcome in outcomes) + ")"
                frozen_grades.append(item)
            if convalidated:
                (record.subject_record_ids - convalidated).unlink()
                record.write({
                    'is_provisional': True,
                    'exit_type': False,
                    'exit_date': False,
                    'academic_result': False,
                    'title_obtained': False,
                    'attendance_rate': 0.0,
                    'attendance_issue_count': 0,
                })
            else:
                record.unlink()
        return frozen_grades

    @api.model
    def _convalidated_subject_vals(self, student, study, taken_subject_ids, placements, sources):
        """One dict per subject convalidated for the course that no grade line accounts for.
        Completing a convalidation deletes the student's enrollment in the subject (issue #276),
        and with it its open grade lines, so the subject would otherwise vanish from the year
        it was convalidated in. `placements`: {subject: work placement grade}, for the ones
        convalidated without it."""
        lines = sources['convalidated'].get(student.id, self.env['ems.convalidation.line']).filtered(
            lambda line: line.subject_id.id not in taken_subject_ids)
        return [self.env['ems.student.year_record.subject']._convalidated_vals(
            line, study, placements.get(line.subject_id)) for line in lines]

    @api.model
    def _subject_vals(self, student, subject_rates, placements, sources):
        """One dict per subject with a grade line, copied from the LAST round's
        ems.grade_subject_line, freezing the planning weights in force. `placements` as in
        _convalidated_subject_vals."""
        lines = sources['lines'].get(student.id, self.env['ems.grade_subject_line'])
        vals_list = []
        for subject in lines.mapped('grade_subject_id.subject_id'):
            subject_lines = lines.filtered(lambda line: line.grade_subject_id.subject_id == subject)
            # round is a single-digit selection, so a string comparison is enough.
            last = max(subject_lines, key=lambda line: line.grade_subject_id.round)
            convalidation_line = self.env['ems.convalidation.line']
            if last.is_convalidated:
                convalidation_line = convalidation_line._ems_convalidation_line(student, subject)
            if last.convalidated_without_em:
                # Its outcomes are the convalidation's, not the ones graded here.
                vals_list.append(dict(
                    self.env['ems.student.year_record.subject']._convalidated_vals(
                        convalidation_line, convalidation_line.convalidation_id.study_id,
                        placements.get(subject, last.external_score if last.external_is_scored else None)),
                    group_name=last.grade_subject_id.group_id.name,
                    notes=last.notes,
                    attendance_rate=subject_rates.get(subject, 0.0)))
                continue
            outcome_vals, state = self._outcome_vals_and_state(student, subject, sources)
            if last.is_convalidated:
                state = 'passed'
            vals_list.append({
                'subject_id': subject.id,
                'subject_name': subject.display_name,
                'group_name': last.grade_subject_id.group_id.name,
                'internal_weight': last.internal_ponderation,
                'external_weight': last.external_ponderation,
                'internal_grade': last.internal_score,
                'is_overridden': last.is_overridden,
                'external_grade': last.external_score,
                'external_is_scored': last.external_is_scored,
                'final_grade': last.final_score,
                'has_final': last.has_final,
                'is_not_sat': last.is_not_sat,
                'is_convalidated': last.is_convalidated,
                'convalidation_grade': last.convalidation_grade,
                'convalidation_number': convalidation_line.convalidation_id.name or False,
                'state': state,
                'notes': last.notes,
                'attendance_rate': subject_rates.get(subject, 0.0),
                'outcome_record_ids': [(0, 0, vals) for vals in outcome_vals],
            })
        return vals_list

    @api.model
    def _outcome_vals_and_state(self, student, subject, sources):
        """One dict per learning outcome (RA) with its scores by round, plus the
        subject's binary state: passed when every RA resolves >= 5 and the work
        placement (EM) is not failed, failed otherwise (issue #927). A pending
        placement fails nothing."""
        lines = sources['outcomes'].get((student.id, subject.id), self.env['ems.grade_outcome_line'])
        vals_list = []
        state = 'passed' if sources['passed'].get((student.id, subject.id)) else 'failed'
        for outcome, outcome_lines in lines.grouped('outcome_id').items():
            outcome_lines = outcome_lines.sorted(key=lambda line: line.grade_subject_id.round)
            vals = {
                'outcome_id': outcome.id,
                'outcome_name': outcome.display_name,
                'weight': outcome_lines[-1].ponderation,
            }
            final_score = 0
            final_is_scored = False
            for line in outcome_lines:
                session_round = line.grade_subject_id.round
                vals[f'round{session_round}_score'] = line.score
                vals[f'round{session_round}_is_scored'] = line.is_scored
                if line.is_scored:
                    # Rounds are visited in order: the resolved grade is the last scored one.
                    final_score = line.score
                    final_is_scored = True
            vals.update({'final_score': final_score, 'final_is_scored': final_is_scored})
            vals_list.append(vals)
        return vals_list, state

    @api.model
    def _academic_result(self, student, course, all_passed, destination):
        """(academic_result, title_obtained) per the transition plan rules. The
        destination enrollment (confirmed sale.order for the enrollment-default
        course) decides promotion vs repetition; the grades decide full vs partial."""
        if student.exit_type in ('withdrawal', 'expulsion') and student.exit_course_id == course:
            return 'withdrawn', False
        if student.has_graduated and student.exit_type == 'graduation' \
                and student.exit_course_id == course:
            return 'full', True
        group = student.main_group_id
        if destination:
            destination_year = destination.ems_group_id.course \
                or destination.sale_order_template_id.study_year
            if destination.ems_study_id == group.study_id \
                    and destination_year and destination_year == group.course:
                return 'repeating', False
            return ('full' if all_passed else 'partial'), False
        if group.study_id.uses_enrollment_flow:
            # Suspicious: a flow study without destination; listed in the transition preview.
            return 'repeating', False
        # No enrollment flow (e.g. ESO): filled by the September re-import if applicable.
        return False, False

    @api.model
    def _ems_destination_orders(self, students, course):
        """{student id: their confirmed enrollment for the enrollment-default course}."""
        target = self.env['ems.course'].search([('is_enrollment_default', '=', True)], limit=1)
        if not target or target == course:
            return {}
        orders = self.env['sale.order'].search([
            ('partner_id', 'in', students.ids), ('ems_course_id', '=', target.id), ('state', '=', 'sale')])
        return {student.id: student_orders[0] for student, student_orders in orders.grouped('partner_id').items()}

    # --- grade reviews (issue #493) ---

    def grade_based_result(self):
        """The academic result the frozen subjects yield: 'full' when every subject is passed,
        'partial' otherwise. Used by the review wizard to propose the new result after a
        correction, never to write it silently.

        'withdrawn' and 'repeating' are returned untouched: they do not come from the grades but
        from the exit and from the destination enrollment (see _academic_result), so a grade review
        on a subject cannot resolve them. An empty record keeps its current result too — there
        is nothing to derive it from."""
        self.ensure_one()
        if self.academic_result in ('withdrawn', 'repeating') or not self.subject_record_ids:
            return self.academic_result
        return 'full' if all(subject_record.state == 'passed'
                             for subject_record in self.subject_record_ids) else 'partial'

    def action_open_delete_wizard(self):
        """The confirmation to delete this record, added by hand or imported from a file by mistake
        (issues #984 and #998)."""
        self.ensure_one()
        return self.env['ems.history_record_delete_wizard'].action_open(self)

    def action_grade_review_add(self, resolution=None, review_date=None):
        """The grade review wizard, set to add a module to this record: how a record from another
        centre gets its modules (issue #585), one after another."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_grade_review_wizard')
        context = {'dialog_size': 'extra-large', 'default_record_id': self.id,
                   'default_operation': 'add'}
        if resolution:
            context['default_resolution'] = resolution
        if review_date:
            context['default_review_date'] = review_date
        action['context'] = context
        return action


# What the history shows as the status of a module (see _ems_result_state).
RESULT_STATES = [
    ('failed', 'Not passed'),
    ('passed', 'Passed'),
    ('pending', 'Pending qualification'),
]


class EmsStudentYearRecordSubject(models.Model):
    _name = 'ems.student.year_record.subject'
    _description = 'Student academic year record: one subject taken that course.'
    # Without a _rec_name, name_search and every auto-generated view fall back to 'id'
    # (see ir.ui.view._get_default_list_view / models._rec_name_fallback), which is what the
    # "Search more..." dialog of the grade review wizard's subject picker was showing.
    _rec_name = 'subject_name'
    _order = 'subject_name asc'

    record_id = fields.Many2one(string="Year record", comodel_name='ems.student.year_record',
                                required=True, ondelete='cascade', index=True)
    subject_id = fields.Many2one(string="Subject", comodel_name='ems.subject', ondelete='set null')
    subject_name = fields.Char(string="Subject name")
    # Group the subject was graded in. For an ESO optative shared by several offers (a generic
    # "Optativa 1r ESO" subject, one group per optative) it is the only trace of which one the
    # student took.
    group_name = fields.Char(string="Group name")
    # Weights frozen from the planning in force when the record was generated.
    internal_weight = fields.Float(string="Internal weight (%)")
    external_weight = fields.Float(string="External weight (%)")
    internal_grade = fields.Integer(string="Internal grade")
    is_overridden = fields.Boolean(string="Overridden", default=False)
    external_grade = fields.Integer(string="External grade (EM)")
    external_is_scored = fields.Boolean(string="External scored", default=False)
    final_grade = fields.Integer(string="Final grade")
    has_final = fields.Boolean(string="Has final", default=False)
    # Binary state: the outcomes and the work placement, which fails the subject when failed
    # (a pending one does not, see _ems_state).
    # 'Not passed' (not 'Failed'): it also covers RAs never scored, and avoids
    # colliding with the 'Failed' msgid already used by the notification states.
    state = fields.Selection(string="State", selection=[
        ('failed', 'Not passed'),
        ('passed', 'Passed'),
    ])
    # What the history shows of the two fields above, as Esfera does (issue #933): never a 0 for a
    # final grade that does not exist, and "pending qualification" (PQ) for a module passed at the
    # centre whose work placement is still to be done. 'state' itself keeps saying passed: the
    # course result and the grade reviews count the outcomes.
    result_state = fields.Selection(string="Status", selection=RESULT_STATES,
                                    compute='_compute_result_display')
    final_display = fields.Char(string="Final", compute='_compute_result_display')
    # Whether the centre grade means anything: the views leave it blank otherwise (issue #934).
    has_internal_grade = fields.Boolean(string="Has centre grade", compute='_compute_has_internal_grade')
    external_display = fields.Char(string="EM grade", compute='_compute_result_display')
    final_pending = fields.Boolean(string="Placement pending", compute='_compute_final_pending',
                                   store=True,
                                   help="The work placement (EM) is still to be done, or done again after a failed one.")
    # Issue #934: a second sitting not sat, read "NP" where the final grade goes (as Esfera).
    is_not_sat = fields.Boolean(string="Did not sit", default=False, readonly=True)
    notes = fields.Char(string="Comments")
    attendance_rate = fields.Float(string="Attendance (%)")
    # Copied from the live grade line, and kept in sync afterwards for a convalidation resolved
    # once the year is already frozen (see _ems_set_convalidated).
    is_convalidated = fields.Boolean(string="Convalidated", default=False)
    convalidation_grade = fields.Integer(string="Convalidation grade", default=0,
                                         help="Grade the convalidation was resolved with, 0 when it has none. "
                                              "Only meaningful while 'Convalidated' is set.")
    # Issue #1079: the convalidation covers the centre part only. The outcomes and the internal grade
    # are the resolution's; the work placement is graded here, and the final grade waits for it.
    convalidated_without_em = fields.Boolean(string="Convalidated without the placement", default=False, readonly=True,
                                             help="The convalidation leaves the work placement (EM) to be graded.")
    # Frozen as text, like the rest of the history (subject_name, tutor_name...): the record must
    # read the same for everyone, and most of its readers (teachers) cannot open a request.
    convalidation_number = fields.Char(string="Convalidation file", readonly=True,
                                       help="Registration number of the convalidation request the subject "
                                            "was passed through, e.g. CONV-2026-27-0001.")
    # An optional module of this centre passed through the optional modules of a previous
    # record's certificate (issue #585): their hours cover this one's, and its grade is their
    # hours-weighted average. Like a convalidated subject, it has no learning outcomes of its own.
    is_recognized = fields.Boolean(string="Recognised", default=False, readonly=True,
                                   help="Optional module passed through the optional modules of the "
                                        "academic certificate of a previous record.")
    # Trace of the last grade review applied to this subject (issue #493). A grade review is a
    # formal, signed resolution taken once the academic file is already closed, so the
    # record keeps who applied it, when and what it resolved; the detail of every change
    # is posted in the student's chatter.
    review_date = fields.Date(string="Review date")
    review_user_id = fields.Many2one(string="Review applied by", comodel_name='res.users',
                                     ondelete='set null')
    review_note = fields.Text(string="Review resolution")
    outcome_record_ids = fields.One2many(string="Outcomes",
                                         comodel_name='ems.student.year_record.outcome',
                                         inverse_name='subject_record_id')

    @api.model_create_multi
    def create(self, vals_list):
        self._ems_check_without_em(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._ems_check_without_em([vals])
        return super().write(vals)

    @api.model
    def _ems_check_without_em(self, vals_list):
        """Only a convalidation leaves the placement out (its sync runs in sudo): the secretariat can
        write on the academic record, and a read-only field is only presentation."""
        if not self.env.su and any('convalidated_without_em' in vals for vals in vals_list):
            raise UserError(_("Only a convalidation can leave the work placement of a subject pending."))

    @api.depends('external_weight', 'external_grade', 'external_is_scored', 'is_convalidated',
                 'convalidated_without_em')
    def _compute_final_pending(self):
        # The work placement is still to be done (or done again): whatever the outcomes, it is
        # only the placement that can be graded afterwards.
        for subject_record in self:
            subject_record.final_pending = (
                subject_record.external_weight > 0
                and not subject_record._ems_fully_convalidated()
                and not (subject_record.external_is_scored and subject_record.external_grade >= 5))

    @api.model
    def _ems_graded_count(self, vals):
        """How many grades the values of an archived subject hold: one per outcome, the subject's
        own and the work placement's."""
        return sum(bool(outcome['final_is_scored']) for __, __, outcome in vals.get('outcome_record_ids', [])) \
            + bool(vals.get('has_final') or vals.get('internal_grade')) + bool(vals.get('external_is_scored'))

    def _ems_fully_convalidated(self):
        """Convalidated with nothing left to grade: not one whose work placement was left out."""
        self.ensure_one()
        return self.is_convalidated and not self.convalidated_without_em

    @api.depends('internal_grade', 'is_overridden', 'outcome_record_ids.final_is_scored')
    def _compute_has_internal_grade(self):
        for subject_record in self:
            subject_record.has_internal_grade = bool(
                subject_record.internal_grade or subject_record.is_overridden
                or any(subject_record.outcome_record_ids.mapped('final_is_scored')))

    @api.depends('state', 'final_grade', 'has_final', 'is_convalidated', 'convalidation_grade',
                 'convalidated_without_em', 'external_grade', 'external_is_scored', 'is_not_sat', 'final_pending')
    def _compute_result_display(self):
        for subject_record in self:
            result_state = self._ems_result_state(
                subject_record.state, subject_record.has_final or subject_record._ems_fully_convalidated())
            final = str(subject_record.final_grade) if subject_record.has_final else ""
            if subject_record._ems_fully_convalidated():
                # Convalidated without a grade: there is none to show.
                final = final if subject_record.convalidation_grade else ""
            elif subject_record.is_not_sat:
                final = "NP"
            elif result_state == 'pending':
                final = _("PQ")
            subject_record.result_state = result_state
            subject_record.final_display = final
            subject_record.external_display = str(subject_record.external_grade) \
                if subject_record.external_is_scored else _("PQ") if subject_record.final_pending else ""

    @api.model
    def _ems_result_state(self, state, has_final):
        """A module passed at the centre with no final grade is pending qualification."""
        return 'pending' if state == 'passed' and not has_final else state

    def _ems_internal_complete(self):
        """Whether the centre part is closed: every outcome graded, or a grade set by hand. A record
        with no outcomes (imported, recognised) only has its internal grade."""
        self.ensure_one()
        return self.is_overridden or self.convalidated_without_em or all(self.outcome_record_ids.mapped('final_is_scored'))

    @api.model
    def _ems_final(self, internal_grade, internal_complete, external_grade, external_is_scored,
                   internal_weight, external_weight):
        """(final grade, has final) of an archived subject: none while an outcome is not graded, as
        in the live evaluations; otherwise the grades model's own formula."""
        if not internal_complete:
            return 0, False
        return self.env['ems.grade_subject_line']._final_from_parts(
            internal_grade, True, external_grade, external_is_scored, internal_weight, external_weight)

    @api.model
    def _ems_state(self, outcomes_passed, external_grade, external_is_scored, external_weight):
        """A subject is passed when its outcomes are and its work placement is not failed."""
        failed_placement = external_weight > 0 and external_is_scored and external_grade < 5
        return 'passed' if outcomes_passed and not failed_placement else 'failed'

    def _ems_outcomes_passed(self):
        """Whether the frozen outcomes are all passed; a record with none (imported, from another
        centre) only has its internal grade to say so."""
        self.ensure_one()
        if self.convalidated_without_em:
            return True
        outcomes = self.outcome_record_ids
        if not outcomes:
            return self.internal_grade >= 5
        return all(outcome.final_is_scored and outcome.final_score >= 5 for outcome in outcomes)

    @api.depends('subject_name')
    def _compute_display_name(self):
        for subject_record in self:
            subject_record.display_name = subject_record.subject_name or ""

    @api.model
    def _convalidated_vals(self, line, study, placement=None):
        """An archived subject passed through a convalidation line: the grade the convalidation was
        resolved with, and the weights of the study's teaching plan so the record reads like any
        other. It has no learning outcomes of its own, unless the work placement was left to be
        graded (issue #1079): then it carries the resolution's, and `placement`, its grade if any."""
        planning = self.env['ems.planning']._ems_of_course(
            study, line.subject_id, line.course_id, or_latest=True)
        internal_weight = planning.internal_ponderation if planning else 100.0
        external_weight = planning.external_ponderation if planning else 0.0
        vals = {
            'subject_id': line.subject_id.id,
            'subject_name': line.subject_id.display_name,
            'internal_weight': internal_weight,
            'external_weight': external_weight,
            **self._ems_resolution_vals(line, placement, internal_weight, external_weight),
        }
        if line.grade_type == 'em_pending':
            vals['outcome_record_ids'] = [(0, 0, self._ems_line_outcome_vals(outcome)) for outcome in line.outcome_ids]
        return vals

    @api.model
    def _ems_resolution_vals(self, line, placement, internal_weight, external_weight):
        """What a convalidation line says of the subject: passed with its grade, or, with the work
        placement pending, the centre grade and whatever `placement` (its grade, None while there is
        none) and the weights yield."""
        grade = line._ems_resolved_grade()
        vals = {
            **line._ems_grade_mirror(),
            'convalidation_number': line.convalidation_id.name or False,
        }
        if line.grade_type != 'em_pending':
            return dict(vals, state='passed', final_grade=grade, has_final=True)
        is_scored = placement is not None
        final_grade, has_final = self._ems_final(
            grade, True, placement or 0, is_scored, internal_weight, external_weight)
        return dict(
            vals, internal_grade=grade, is_overridden=False, is_not_sat=False,
            external_grade=placement or 0, external_is_scored=is_scored,
            state=self._ems_state(True, placement or 0, is_scored, external_weight),
            final_grade=final_grade, has_final=has_final)

    @api.model
    def _ems_line_outcome_vals(self, line_outcome):
        return {
            'outcome_id': line_outcome.outcome_id.id,
            'outcome_name': line_outcome.outcome_id.display_name,
            'weight': line_outcome.weight,
            'final_score': line_outcome.grade,
            'final_is_scored': True,
        }

    def _ems_set_convalidated(self, line):
        """Apply the convalidation `line` completed after this subject was frozen: the subject is
        passed with the grade the resolution carries (0 without a grade), or waits for its work
        placement. An empty `line` revokes it: state and final are rebuilt from what the record
        itself holds (its RAs, internal and external grades), exactly as the generator and
        apply_external_grade() derive them."""
        for subject_record in self:
            if line:
                if line.grade_type == 'em_pending':
                    subject_record._ems_set_line_outcomes(line)
                subject_record.write(self._ems_resolution_vals(
                    line, subject_record.external_grade if subject_record.external_is_scored else None,
                    subject_record.internal_weight, subject_record.external_weight))
                continue
            if subject_record.convalidated_without_em:
                subject_record._ems_restore_round_outcomes()
                subject_record.convalidated_without_em = False
            outcomes = subject_record.outcome_record_ids
            state = self._ems_state(
                bool(outcomes) and subject_record._ems_outcomes_passed(), subject_record.external_grade,
                subject_record.external_is_scored, subject_record.external_weight)
            # No outcomes here: the module only ever existed as a convalidation.
            final_grade, has_final = self._ems_final(
                subject_record.internal_grade, bool(outcomes) and subject_record._ems_internal_complete(),
                subject_record.external_grade, subject_record.external_is_scored,
                subject_record.internal_weight, subject_record.external_weight)
            subject_record.write({
                'is_convalidated': False,
                'convalidation_grade': 0,
                'convalidation_number': False,
                'state': state,
                'final_grade': final_grade,
                'has_final': has_final,
            })

    def _ems_set_line_outcomes(self, line):
        """The outcomes the convalidation graded, over the frozen ones: only their resolved grade
        changes, so the grades of each round stay as the trace _ems_restore_round_outcomes reads."""
        self.ensure_one()
        existing = {outcome.outcome_id: outcome for outcome in self.outcome_record_ids}
        for line_outcome in line.outcome_ids:
            vals = self._ems_line_outcome_vals(line_outcome)
            if line_outcome.outcome_id in existing:
                existing[line_outcome.outcome_id].write(vals)
            else:
                self.outcome_record_ids = [(0, 0, vals)]

    def _ems_restore_round_outcomes(self):
        """Undo _ems_set_line_outcomes: each outcome back to the last round that scored it, and the
        internal grade to what they yield."""
        self.ensure_one()
        for outcome in self.outcome_record_ids:
            scored = [outcome[f'round{number}_score'] for number in range(1, 5) if outcome[f'round{number}_is_scored']]
            outcome.write({'final_score': scored[-1] if scored else 0, 'final_is_scored': bool(scored)})
        self.internal_grade = self.env['ems.grade_subject_line']._internal_from_outcomes(
            [(outcome.final_score, outcome.weight)
             for outcome in self.outcome_record_ids.filtered('final_is_scored')])

    def _recompute_from_outcomes(self):
        """Recompute the internal grade, the state and the final grade of an archived subject
        from its own frozen outcomes (RAs) — what a grade review corrects (issue #493).

        The formulas are the grades model's own, never a rewrite: the internal grade comes from
        ems.grade_subject_line._internal_from_outcomes and the final one from _final_from_parts,
        with the weights frozen in the record. The state follows the same rule the freeze
        applies (ems.student.year_record._outcome_vals_and_state): passed only when every RA is
        resolved at 5 or above. is_overridden is cleared: after a grade review the internal grade
        is the one its RAs yield, no longer a teacher's manual override of them.

        A convalidated subject is left alone (issue #276): its grade comes from a convalidation
        resolution, not from the RAs of a course the student never took here, so recomputing it
        would silently wipe the resolution."""
        # A recognised optional module (issue #585) has no outcomes either: its grade comes from
        # the certificate's optional modules.
        for subject_record in self.filtered(lambda record: not record.is_convalidated
                                            and not record.is_recognized):
            outcomes = subject_record.outcome_record_ids
            subject_record.write(dict(self._values_from_outcomes(
                [(outcome.final_score, outcome.weight)
                 for outcome in outcomes.filtered('final_is_scored')],
                len(outcomes),
                subject_record.external_grade, subject_record.external_is_scored,
                subject_record.internal_weight, subject_record.external_weight), is_not_sat=False))

    @api.model
    def _values_from_outcomes(self, scored_outcomes, outcome_count,
                              external_grade, external_is_scored,
                              internal_weight, external_weight):
        """Internal grade, state and final grade of a subject from the (score, weight) pairs
        of its SCORED outcomes (`outcome_count` being how many it has in total).

        Shared by _recompute_from_outcomes and by the review wizard, which previews the
        result of a correction before applying it — the preview and what gets written must
        come from the very same code."""
        GradeSubjectLine = self.env['ems.grade_subject_line']
        internal_grade = GradeSubjectLine._internal_from_outcomes(scored_outcomes)
        state = self._ems_state(
            outcome_count and len(scored_outcomes) == outcome_count
            and all(score >= 5 for score, _weight in scored_outcomes),
            external_grade, external_is_scored, external_weight)
        final_grade, has_final = self._ems_final(
            internal_grade, bool(outcome_count) and len(scored_outcomes) == outcome_count,
            external_grade, external_is_scored, internal_weight, external_weight)
        return {
            'internal_grade': internal_grade,
            'is_overridden': False,
            'state': state,
            'final_grade': final_grade,
            'has_final': has_final,
        }

    def _force_internal_grade(self, grade):
        """Overwrite the internal grade with a value typed by hand instead of the one the outcomes
        yield (issue #503: to match the grade Esfera or a certificate records), completing the
        final grade with the weights frozen in the record. The state is never touched: the caller
        guarantees the forced value is on the same side of 5 as the outcomes."""
        for subject_record in self:
            final_grade, has_final = self.env['ems.grade_subject_line']._final_from_parts(
                grade, True, subject_record.external_grade, subject_record.external_is_scored,
                subject_record.internal_weight, subject_record.external_weight)
            subject_record.write({
                'internal_grade': grade,
                'is_overridden': True,
                'is_not_sat': False,
                'final_grade': final_grade,
                'has_final': has_final,
            })

    def apply_external_grade(self, score, is_scored=True):
        """Write the work placement (EM) grade on an archived subject (called by the EM
        grading wizard), completing its final grade with the weights frozen in the record.
        A failed placement fails the subject until it is done again and passed (issue #927)."""
        for subject_record in self:
            final_grade, has_final = self._ems_final(
                subject_record.internal_grade, subject_record._ems_internal_complete(), score, is_scored,
                subject_record.internal_weight, subject_record.external_weight)
            if subject_record.is_not_sat:
                final_grade, has_final = 0, False
            subject_record.write({
                'external_grade': score,
                'external_is_scored': is_scored,
                'final_grade': final_grade,
                'has_final': has_final,
                'state': self._ems_state(
                    subject_record._ems_outcomes_passed(), score, is_scored, subject_record.external_weight),
            })
            # The evaluations closed before a convalidation that left the placement pending (issue
            # #1079) still list the module: they show the same final grade.
            if subject_record.convalidated_without_em:
                self.env['ems.grade_subject_line'].sudo().search([
                    ('student_id', '=', subject_record.record_id.student_id.id),
                    ('grade_subject_id.subject_id', '=', subject_record.subject_id.id),
                    ('convalidated_without_em', '=', True),
                ]).with_context(ems_convalidation_sync=True).write(
                    {'external_score': score, 'external_is_scored': is_scored})


class EmsStudentYearRecordOutcome(models.Model):
    _name = 'ems.student.year_record.outcome'
    _description = 'Student academic year record: one learning outcome (RA) of a subject.'
    # Same reason as its parent's _rec_name just above.
    _rec_name = 'outcome_name'
    _order = 'outcome_id, outcome_name'  # the curriculum's order: RA2 before RA10

    subject_record_id = fields.Many2one(string="Subject record",
                                        comodel_name='ems.student.year_record.subject',
                                        required=True, ondelete='cascade', index=True)
    outcome_id = fields.Many2one(string="Outcome", comodel_name='ems.outcome', ondelete='set null')
    outcome_name = fields.Char(string="Outcome name")
    # "The grade as of that round": fill_students() carries the best previous score
    # forward, so each round column shows the standing grade at that point.
    round1_score = fields.Integer(string="Round 1")
    round1_is_scored = fields.Boolean(string="Round 1 scored", default=False)
    round2_score = fields.Integer(string="Round 2")
    round2_is_scored = fields.Boolean(string="Round 2 scored", default=False)
    round3_score = fields.Integer(string="Round 3")
    round3_is_scored = fields.Boolean(string="Round 3 scored", default=False)
    round4_score = fields.Integer(string="Round 4")
    round4_is_scored = fields.Boolean(string="Round 4 scored", default=False)
    final_score = fields.Integer(string="Resolved grade",
                                 help="Grade of the last scored round.")
    final_is_scored = fields.Boolean(string="Resolved scored", default=False)
    # Frozen internal weight of the RA (the subject's RAs sum 100).
    weight = fields.Float(string="Weight (%)")

    @api.depends('outcome_name')
    def _compute_display_name(self):
        for outcome_record in self:
            outcome_record.display_name = outcome_record.outcome_name or ""
