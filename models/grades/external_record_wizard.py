# -*- coding: utf-8 -*-

import base64
import re

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..shared import base
from .academic_record_pdf import AcademicRecordPdfError, parse_academic_record
from .year_record import DOCUMENT_TYPES

# A course the student took at another centre - typically the first year of a study whose second
# year they come here to take - typed in from that centre's academic certificate (issue #585).
#
# Two ways in, sharing the same record and the same grading rules:
# - The certificate is the Esfera "Expedient acadèmic" PDF: uploading it fills in the centre, the
#   course, the study and a review grid with every module and learning outcome (RA) it grades,
#   mapped by code to this centre's curriculum. The user checks and corrects the grid, and the
#   record is created with all its modules at once.
# - Any other certificate: the record is opened here and its modules are then added one by one
#   through the grade review's own "add a missing subject" operation.
#
# Either way the grades go through the grading formulas with the weights of the study's teaching
# plan for that course, the internal grade is forced to the certificate's module grade when the
# other centre weighed its RAs differently (issue #503), and a module whose work placement grade
# is still missing is left with its final pending, which is what makes the EM grading wizard
# offer it to the student's current tutor.
#
# A third way, without modules (issue #983): studies of any level and any year (e.g. foreign studies
# homologated to ESO) kept with the document that gives them legal validity, for consultation only.
# Its course is typed as the year of the accredited qualification (2022 is 2021-2022) and created when EMS
# does not have it yet: ems.course stores the two years as numbers and names itself from them, so the
# same year can never be written twice.

_PLAN_OUTCOME_NUMBER_RE = re.compile(r"_(\d{2})RA$")


class EmsExternalRecordWizard(models.TransientModel):
    _name = 'ems.external_record_wizard'
    _description = 'Previous record wizard: academic history of a course typed in from an academic certificate.'

    student_id = fields.Many2one(string="Student", comodel_name='res.partner', required=True,
                                 ondelete='cascade')
    record_kind = fields.Selection(string="Record type", required=True, default='modules', selection=[
        ('modules', "With modules and grades by learning outcome"),
        ('document', "Without modules (document only)"),
        # One entry for every previous record (issue #983): this one goes on to the previous
        # curriculum import (issue #672), a model of its own.
        ('previous_curriculum', "Previous curriculum"),
    ])
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', ondelete='cascade')
    # Courses already over (the record is a course taken elsewhere) for which the student has no
    # record yet: what course_id may pick from.
    available_course_ids = fields.Many2many(string="Available courses", comodel_name='ems.course',
                                            compute='_compute_available_course_ids')
    # Required in the view and checked in action_create(): a previous curriculum goes on to its own
    # import without one.
    study_id = fields.Many2one(string="Study", comodel_name='ems.study', ondelete='cascade')
    # Studies with a teaching plan of learning outcomes for that course: the certificate's grades
    # are typed per RA, so a study without one (ESO and BTX today) has nothing to type them into.
    available_study_ids = fields.Many2many(string="Available studies", comodel_name='ems.study',
                                           compute='_compute_available_study_ids')
    # Required with modules (see the view); without them, the centre or the country is enough.
    origin_centre_name = fields.Char(string="Origin centre")
    origin_centre_code = fields.Char(string="Origin centre code")
    certificate_file = fields.Binary(string="Academic certificate")
    certificate_filename = fields.Char(string="Certificate file name")
    # Who the certificate says it belongs to, checked against the student's own IDALU.
    certificate_student_identifier = fields.Char(string="Certificate student ID", readonly=True)
    certificate_student_name = fields.Char(string="Certificate student", readonly=True)
    certificate_message = fields.Char(string="Certificate reading", readonly=True)
    line_ids = fields.One2many(string="Certificate grades", comodel_name='ems.external_record_wizard.line',
                               inverse_name='wizard_id')
    notes = fields.Text(string="Notes")
    # A record without modules (issue #983).
    accredited_year = fields.Integer(
        string="Year of the accredited qualification",
        help="The year the studies the document accredits ended: 2022 is the 2021-2022 course.")
    document_course_name = fields.Char(string="Course name", compute='_compute_document_course_name')
    document_type = fields.Selection(string="Document type", selection=DOCUMENT_TYPES)
    document_studies_name = fields.Char(string="Studies on the document")
    origin_country_id = fields.Many2one(string="Origin country", comodel_name='res.country')
    title_obtained = fields.Boolean(string="Title obtained")
    title_date = fields.Date(string="Title date")
    average_grade = fields.Float(string="Average grade", digits=(4, 2))

    @api.depends('student_id')
    def _compute_available_course_ids(self):
        for wizard in self:
            wizard.available_course_ids = wizard._free_courses()

    def _free_courses(self):
        """The courses a record may be of: before the current course, and not in the student's
        history yet."""
        self.ensure_one()
        taken = self.env['ems.student.year_record'].sudo().search(
            [('student_id', '=', self.student_id.id)]).course_id
        domain = [('id', 'not in', taken.ids)]
        current_course = self.env.company.current_course_id
        if current_course:
            domain.append(('start', '<', current_course.start))
        return self.env['ems.course'].search(domain)

    @api.depends('accredited_year')
    def _compute_document_course_name(self):
        for wizard in self:
            wizard.document_course_name = f"{wizard.accredited_year - 1}-{wizard.accredited_year}" \
                if wizard.accredited_year > 1 else False

    @api.depends('record_kind', 'course_id', 'line_ids.course_id')
    def _compute_available_study_ids(self):
        for wizard in self:
            if wizard.record_kind == 'document':
                # Any study, of any level: there is nothing to grade.
                wizard.available_study_ids = self.env['ems.study'].search([])
                continue
            courses = wizard.line_ids.course_id or wizard.course_id
            # Archived plannings included: a past course's plan may have been archived since.
            plannings = self.env['ems.planning'].sudo().with_context(active_test=False).search([
                ('course_id', 'in', courses.ids), ('planning_outcome_ids', '!=', False)])
            wizard.available_study_ids = plannings.study_id

    @api.onchange('record_kind', 'course_id')
    def _onchange_course_id(self):
        for wizard in self:
            if not wizard.line_ids and wizard.study_id not in wizard.available_study_ids:
                wizard.study_id = False

    # --- reading the certificate ----------------------------------------------

    @api.onchange('certificate_file')
    def _onchange_certificate_file(self):
        self.ensure_one()
        self.line_ids = [(5, 0, 0)]
        self.certificate_student_identifier = False
        self.certificate_student_name = False
        self.certificate_message = False
        # A record without modules keeps its document as it is: it is never read.
        if not self.certificate_file or self.record_kind == 'document':
            return None
        pdf = base64.b64decode(self.certificate_file)
        if not pdf.startswith(b'%PDF'):
            return None
        try:
            certificate = parse_academic_record(pdf)
        except AcademicRecordPdfError:
            self.certificate_message = _("The file is not an Esfera academic record: fill in the "
                                         "record by hand and add its modules one by one.")
            return None
        # A course the history already holds (generated here by EMS, or added before) is left out;
        # anything else may be a record of this very centre from before EMS, or another centre's.
        taken = set(self.env['ems.student.year_record'].sudo().search(
            [('student_id', '=', self.student_id.id)]).course_id.mapped('name'))
        courses = [course for course in certificate['courses'] if course['course'] not in taken]
        if not courses:
            self.certificate_message = _("Every course of the certificate is already in the student's "
                                         "academic history.")
            return None
        self._mark_other_centre_optionals(courses)
        self.certificate_student_identifier = certificate['student_identifier']
        self.certificate_student_name = certificate['student_name']
        self.origin_centre_code = courses[0]['centre_code']
        self.origin_centre_name = courses[0]['centre_name']
        self.study_id = self.env['ems.study'].find_by_code_token(certificate['study_code'])
        self.line_ids = self._line_commands(courses, certificate['study_code'])
        self.course_id = self.line_ids.course_id[:1]
        return self._certificate_warning()

    def _mark_other_centre_optionals(self, courses):
        """A module coded "OPT..." of another centre is that centre's own optional module, whatever
        its type column says (a printed record shows "MP", not "MP_OP_CEN"): it is read like one."""
        own_code = self.env.company.center_code
        for course in courses:
            if course['centre_code'] == own_code:
                continue
            for module in course['modules']:
                if module['code'].upper().startswith('OPT'):
                    module['is_optional'] = True

    def _course_available(self, course):
        # By id: inside an onchange both sides may be new records wrapping the real ones.
        return bool(course) and course._origin.id in self.available_course_ids._origin.ids

    def _line_commands(self, courses, study_code):
        """One review line per module, learning outcome and work placement of the certificate, in
        its own order, each mapped to this centre's curriculum by code."""
        commands = []
        sequence = 0
        for course in courses:
            ems_course = self.env['ems.course'].search([('name', '=', course['course'])], limit=1)
            for module in course['modules']:
                subject = self._subject_from_code(module['code'], study_code)
                planning = self._planning(subject, ems_course)
                outcome_names = {self._plan_outcome_number(planning_outcome.outcome_id): planning_outcome.outcome_id.display_name
                                 for planning_outcome in planning.planning_outcome_ids}
                module_key = f"{course['course']}/{module['code']}"
                sequence += 1
                commands.append((0, 0, {
                    'sequence': sequence, 'kind': 'module', 'module_key': module_key,
                    'course_id': ems_course.id, 'certificate_course': course['course'],
                    'centre_code': course['centre_code'], 'centre_name': course['centre_name'],
                    'certificate_code': module['code'],
                    'label': module['name'], 'certificate_text': module['text'],
                    'subject_id': subject.id, 'score': module['grade'],
                    'is_scored': module['has_grade'], 'hours': module['hours'],
                    'is_optional': module['is_optional'],
                    'to_import': bool(planning) and self._course_available(ems_course)
                    and not module['is_optional'],
                }))
                for outcome in module['outcomes']:
                    sequence += 1
                    commands.append((0, 0, {
                        'sequence': sequence,
                        'kind': 'outcome' if outcome['kind'] == 'ra' else 'placement',
                        'module_key': module_key, 'course_id': ems_course.id,
                        'certificate_code': outcome['code'], 'outcome_number': outcome['number'],
                        'label': outcome_names.get(outcome['number'], outcome['code'])
                        if outcome['kind'] == 'ra' else _("Work placement"),
                        'certificate_text': outcome['text'],
                        'score': outcome['score'], 'is_scored': outcome['is_scored'],
                    }))
            recognition = self._recognition_vals(course, ems_course)
            if recognition:
                sequence += 1
                commands.append((0, 0, dict(recognition, sequence=sequence)))
        return commands

    def _recognition_vals(self, course, ems_course):
        """The line that passes this centre's optional module through the certificate's own
        optional modules: only the passed ones count, their hours must cover this centre's
        optional module and its grade is their hours-weighted average."""
        passed = [module for module in course['modules']
                  if module['is_optional'] and module['has_grade'] and module['grade'] >= 5]
        if not passed:
            return {}
        hours = sum(module['hours'] for module in passed)
        grade = int(sum(module['grade'] * module['hours'] for module in passed) / hours + 0.5) \
            if hours else max(module['grade'] for module in passed)
        optional = self._own_optional_subject()
        return {
            'kind': 'optional', 'module_key': f"{course['course']}/optional",
            'course_id': ems_course.id, 'certificate_course': course['course'],
            'centre_code': course['centre_code'], 'centre_name': course['centre_name'],
            'certificate_code': " + ".join(module['code'] for module in passed),
            'label': ", ".join(f"{module['code']} {module['name']} ({module['hours']} h)" for module in passed),
            'certificate_text': f"{hours} h", 'hours': hours,
            'subject_id': optional.id, 'score': grade, 'is_scored': True,
            'to_import': bool(optional) and hours >= optional.total_hours
            and self._course_available(ems_course),
        }

    def _own_optional_subject(self):
        """This study's optional module, coded "OPT..." (the Esfera grade import's own rule), when
        it has exactly one."""
        optional = self.study_id.subject_ids.filtered(lambda subject: (subject.code or '').upper().startswith('OPT'))
        return optional if len(optional) == 1 else self.env['ems.subject']

    def _subject_from_code(self, module_code, study_code):
        """A certificate module code ("0156_IC10") is this centre's subject code plus the study's
        token, the same rule as the Esfera grade import."""
        if not self.study_id:
            return self.env['ems.subject']
        code = module_code[:-len(study_code) - 1] if study_code and module_code.endswith(f"_{study_code}") \
            else module_code
        return self.env['ems.subject'].with_context(active_test=False).search([('code', '=', code),
                                               ('study_ids', '=', self.study_id.id)], limit=1)

    def _planning(self, subject, course):
        if not (subject and course and self.study_id):
            return self.env['ems.planning']
        return self.env['ems.planning'].sudo().with_context(active_test=False).search([
            ('study_id', '=', self.study_id.id), ('subject_id', '=', subject.id),
            ('course_id', '=', course.id)], limit=1)

    @api.model
    def _plan_outcome_number(self, outcome):
        match = _PLAN_OUTCOME_NUMBER_RE.search(outcome.code or '')
        return match.group(1) if match else None

    def _certificate_warning(self):
        problem = self._certificate_student_problem()
        if problem:
            return {'warning': {'title': _("Check the certificate's student"), 'message': problem}}
        return None

    def _certificate_student_problem(self):
        return self.env['ems.base'].get_certificate_student_problem(
            self.student_id, self.certificate_student_identifier, self.certificate_student_name)

    @api.onchange('study_id')
    def _onchange_study_id(self):
        # The modules are mapped through the study: picking another one maps them again.
        for wizard in self.filtered('line_ids'):
            wizard._remap_lines()

    def _remap_lines(self):
        self.ensure_one()
        for line in self.line_ids.filtered(lambda line: line.kind == 'optional'):
            line.subject_id = self._own_optional_subject()
            line.to_import = bool(line.subject_id) and line.hours >= line.subject_id.total_hours \
                and self._course_available(line.course_id)
        for line in self.line_ids.filtered(lambda line: line.kind == 'module' and not line.is_optional):
            study_code = (self.study_id.code or '').rsplit('_', 1)[-1]
            line.subject_id = self._subject_from_code(line.certificate_code, study_code)
            line.to_import = bool(self._planning(line.subject_id, line.course_id)) \
                and self._course_available(line.course_id)

    # --- creating the record ----------------------------------------------------

    def action_create(self):
        """Open the record of the course. From a certificate, with all its modules; otherwise, go
        straight on to add its first module through the grade review."""
        self.ensure_one()
        if not self.env['ems.base'].get_user_can_edit_history():
            raise UserError(_("Only the secretariat, the academic administration, the Head of "
                              "Studies and the Director may add a previous record."))
        if self.record_kind == 'previous_curriculum':
            return self.student_id.action_previous_curriculum_wizard()
        if not self.study_id:
            raise UserError(_("Pick the study."))
        if self.record_kind == 'document':
            return self._create_document_record()
        if self.line_ids:
            return self._create_from_certificate()
        if not self.origin_centre_name:
            raise UserError(_("Type the origin centre."))
        if not self.course_id:
            raise UserError(_("Pick the course of the record."))
        record = self._create_record(self.course_id)
        self._log_creation(record)
        return record.with_env(self.env).action_grade_review_add(resolution=self._resolution())

    def _resolution(self):
        return _("Academic certificate of %s", self.origin_centre_name)

    def _create_record(self, course, centre_code=None, centre_name=None, extra_vals=None):
        # Read again rather than from available_course_ids: a record without modules may have just
        # created its course.
        if course not in self._free_courses():
            raise UserError(_("%(student)s already has an academic record for %(course)s, or the "
                              "course is not over yet.",
                              student=self.student_id.display_name, course=course.name))
        # sudo, as the grade review writes the history (see its _history()): the role was checked
        # by the caller, and the Head of Studies has no create right on the history otherwise.
        return self.env['ems.student.year_record'].sudo().create(dict({
            'student_id': self.student_id.id,
            'course_id': course.id,
            'study_id': self.study_id.id,
            'study_name': self.study_id.display_name,
            'level_id': self.study_id.level_id.id,
            'level_name': self.study_id.level_id.display_name,
            'is_external': True,
            'origin_centre_name': centre_name or self.origin_centre_name,
            'origin_centre_code': centre_code or self.origin_centre_code,
            'certificate_file': self.certificate_file,
            'certificate_filename': self.certificate_filename,
        }, **(extra_vals or {})))

    def _create_document_record(self):
        """A record without modules (issue #983): the studies, the document that gives them legal
        validity and its title, of a course that is created if EMS does not have it yet."""
        if not self.certificate_file:
            raise UserError(_("Attach the document that gives the studies their legal validity."))
        if not self.document_type:
            raise UserError(_("Pick the type of document."))
        if not (self.origin_centre_name or self.origin_country_id):
            raise UserError(_("Type the origin centre or pick the origin country."))
        record = self._create_record(self._document_course(), extra_vals={
            'is_document_only': True,
            'document_type': self.document_type,
            'document_studies_name': self.document_studies_name,
            'origin_country_id': self.origin_country_id.id,
            'title_obtained': self.title_obtained,
            'title_date': self.title_obtained and self.title_date,
            'average_grade': self.average_grade or False,
        })
        document = dict(self._fields['document_type']._description_selection(self.env))[self.document_type]
        changes = [_("Document: %s", document)]
        if self.document_studies_name:
            changes.append(_("Studies on the document: %s", self.document_studies_name))
        if self.title_obtained:
            changes.append(_("Title obtained"))
        self._log_creation(record, changes)
        return {'type': 'ir.actions.act_window_close'}

    def _document_course(self):
        """The course that ended in accredited_year (2022 is 2021-2022): one before the current
        course, created when EMS does not have it yet. sudo: the roles that keep the history cannot
        create courses."""
        current = self.env.company.current_course_id
        limit = current.start if current else self.env['ems.datetime_utils'].get_local_today().year
        if not 1 < self.accredited_year <= limit:
            raise UserError(_("Type the year of the accredited qualification, %s at the latest.", limit))
        start = self.accredited_year - 1
        Course = self.env['ems.course'].sudo()
        return Course.search([('start', '=', start)], limit=1) \
            or Course.create({'start': start, 'end': self.accredited_year})

    def _create_from_certificate(self):
        problem = self._certificate_student_problem()
        if problem:
            raise UserError(problem)
        modules = self.line_ids.filtered(lambda line: line.kind in ('module', 'optional') and line.to_import)
        if not modules:
            raise UserError(_("Tick at least one module to import."))
        for module in modules.filtered(lambda line: line.kind == 'module'):
            if not module.subject_id or not self._planning(module.subject_id, module.course_id):
                raise UserError(_("%(module)s has no module of this study with a teaching plan that "
                                  "course: pick one or untick it.", module=module.certificate_code))
        # One centre (the usual case): the header, which the user may have corrected. Several (e.g.
        # this centre before EMS, then another one): each course keeps the centre that graded it.
        several_centres = len(set(modules.mapped('centre_code'))) > 1
        for course in modules.course_id:
            block = modules.filtered(lambda line: line.course_id == course)[:1] if several_centres \
                else self.env['ems.external_record_wizard.line']
            record = self._create_record(course, block.centre_code, block.centre_name)
            changes = [self._create_subject(record, module)
                       for module in modules.filtered(lambda line: line.course_id == course)]
            record.academic_result = record.grade_based_result()
            self._log_creation(record, changes)
        return {'type': 'ir.actions.act_window_close'}

    def _create_subject(self, record, module):
        """The subject record of one certificate module: its outcomes graded as the review grid
        says, through the very same helpers the grade review writes with."""
        if module.kind == 'optional':
            return self._create_recognized_subject(record, module)
        planning = self._planning(module.subject_id, module.course_id)
        siblings = self.line_ids.filtered(lambda line: line.module_key == module.module_key)
        graded = {line.outcome_number: line for line in siblings if line.kind == 'outcome'}
        placement = siblings.filtered(lambda line: line.kind == 'placement')[:1]
        outcome_vals = []
        for planning_outcome in planning.planning_outcome_ids:
            line = graded.get(self._plan_outcome_number(planning_outcome.outcome_id))
            outcome_vals.append((0, 0, {
                'outcome_id': planning_outcome.outcome_id.id,
                'outcome_name': planning_outcome.outcome_id.display_name,
                'weight': planning_outcome.ponderation,
                'final_score': line.score if line else 0,
                'final_is_scored': bool(line and line.is_scored),
            }))
        subject_record = self.env['ems.student.year_record.subject'].sudo().create({
            'record_id': record.id,
            'subject_id': module.subject_id.id,
            'subject_name': module.subject_id.display_name,
            'internal_weight': planning.internal_ponderation,
            'external_weight': planning.external_ponderation,
            'outcome_record_ids': outcome_vals,
            'review_date': fields.Date.context_today(self),
            'review_user_id': self.env.user.id,
            'review_note': self._resolution(),
        })
        subject_record._recompute_from_outcomes()
        if placement.is_scored:
            subject_record.apply_external_grade(placement.score)
        # The certificate's own module grade prevails over the one this centre's RA weights give,
        # as long as both agree on passed / not passed (see _check_override_internal_grade).
        if module.is_scored and module.score != subject_record.internal_grade \
                and (module.score >= 5) == (subject_record.state == 'passed'):
            subject_record._force_internal_grade(module.score)
        return _("%(subject)s: %(state)s, grade %(grade)s",
                 subject=subject_record.subject_name,
                 state=dict(subject_record._fields['result_state']._description_selection(self.env)).get(
                     subject_record.result_state),
                 grade=subject_record.internal_grade)

    def _create_recognized_subject(self, record, line):
        """This centre's optional module, passed through the certificate's optional modules: no
        learning outcomes, the grid's grade as internal and final grade (like a convalidated subject,
        without being one)."""
        if not line.subject_id:
            raise UserError(_("Pick this centre's optional module the certificate's optional modules "
                              "are recognised as."))
        planning = self._planning(line.subject_id, line.course_id)
        passed = line.score >= 5
        subject_record = self.env['ems.student.year_record.subject'].sudo().create({
            'record_id': record.id,
            'subject_id': line.subject_id.id,
            'subject_name': line.subject_id.display_name,
            'internal_weight': planning.internal_ponderation if planning else 100.0,
            'external_weight': planning.external_ponderation if planning else 0.0,
            'internal_grade': line.score,
            'final_grade': line.score,
            'has_final': True,
            'state': 'passed' if passed else 'failed',
            'is_recognized': True,
            'notes': _("Recognised from: %s", line.label),
            'review_date': fields.Date.context_today(self),
            'review_user_id': self.env.user.id,
            'review_note': self._resolution(),
        })
        return _("%(subject)s: recognised from %(modules)s, grade %(grade)s",
                 subject=subject_record.subject_name, modules=line.certificate_code,
                 grade=subject_record.final_grade)

    def _log_creation(self, record, changes=None):
        centre = self.origin_centre_name or ''
        if self.origin_centre_code:
            centre = f"{centre} ({self.origin_centre_code})"
        if self.origin_country_id:
            centre = f"{centre}, {self.origin_country_id.name}" if centre else self.origin_country_id.name
        body = Markup("<p>{}</p>").format(_(
            "Previous academic record of %(course)s (%(study)s) added by %(user)s: %(centre)s",
            course=record.course_id.name, study=self.study_id.display_name,
            user=self.env.user.name, centre=centre))
        if self.notes:
            body += Markup("<p>{}</p>").format(self.notes)
        if changes:
            body += base.EmsBase.build_html_list(self, changes)
        # Same as the grade review's own note: an automatic audit entry, not a message.
        self.student_id._message_log(body=body)


class EmsExternalRecordWizardLine(models.TransientModel):
    _name = 'ems.external_record_wizard.line'
    _description = 'External record wizard: one module, learning outcome or work placement of the certificate.'
    _order = 'sequence asc, id asc'

    wizard_id = fields.Many2one(string="Wizard", comodel_name='ems.external_record_wizard',
                                required=True, ondelete='cascade')
    sequence = fields.Integer(string="Sequence")
    kind = fields.Selection(string="Type", required=True, selection=[
        ('module', 'Module'),
        ('outcome', 'Learning outcome'),
        ('placement', 'Work placement'),
        ('optional', 'Recognised optional module'),
    ])
    # The certificate's course and module this line belongs to: what ties an outcome to its module.
    module_key = fields.Char(string="Module key")
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', ondelete='cascade')
    # As printed on the certificate: what the warning names when the course is not in EMS.
    certificate_course = fields.Char(string="Certificate course")
    # The centre that graded this course: a certificate can hold courses of several centres
    # (this one before EMS included), and each record keeps its own.
    centre_code = fields.Char(string="Centre code")
    centre_name = fields.Char(string="Centre name")
    certificate_code = fields.Char(string="Certificate code", readonly=True)
    label = fields.Char(string="Name", readonly=True)
    certificate_text = fields.Char(string="Certificate grade", readonly=True)
    outcome_number = fields.Char(string="Outcome number")
    hours = fields.Integer(string="Hours")
    # An optional module of the centre that issued the certificate (type MP_OP_CEN): never imported
    # as such, it counts towards this centre's own optional module (kind 'optional').
    is_optional = fields.Boolean(string="Optional module")
    subject_id = fields.Many2one(string="Module", comodel_name='ems.subject', ondelete='cascade')
    score = fields.Integer(string="Grade")
    is_scored = fields.Boolean(string="Graded")
    to_import = fields.Boolean(string="Import")
    warning = fields.Char(string="Warning", compute='_compute_warning')

    @api.depends('subject_id', 'to_import', 'score', 'is_scored', 'hours', 'wizard_id.study_id',
                 'wizard_id.line_ids.score', 'wizard_id.line_ids.is_scored')
    def _compute_warning(self):
        for line in self:
            line.warning = line._module_warning() if line.kind in ('module', 'optional') else False

    def _module_warning(self):
        wizard = self.wizard_id
        if not self.course_id:
            return _("The course %s does not exist in EMS: not imported.", self.certificate_course)
        if not wizard._course_available(self.course_id):
            return _("The course %s is not over yet: not imported.", self.course_id.name)
        if self.is_optional:
            return _("Optional module of the certificate: it only counts towards this centre's own "
                     "optional module, when passed.")
        if self.kind == 'optional':
            if not self.subject_id:
                return _("Pick this centre's optional module.")
            if self.hours < self.subject_id.total_hours:
                return _("The passed optional modules add up to %(hours)s h of the %(needed)s h of "
                         "%(subject)s: not imported.", hours=self.hours,
                         needed=self.subject_id.total_hours, subject=self.subject_id.display_name)
            return False
        if not self.subject_id:
            return _("Not a module of this study: not imported.")
        planning = wizard._planning(self.subject_id, self.course_id)
        if not planning:
            return _("No teaching plan for this module that course.")
        if not self.to_import:
            return False
        siblings = wizard.line_ids.filtered(
            lambda line: line.module_key == self.module_key and line.kind == 'outcome')
        numbers = {wizard._plan_outcome_number(planning_outcome.outcome_id): planning_outcome.ponderation
                   for planning_outcome in planning.planning_outcome_ids}
        missing = len(set(numbers) - set(siblings.mapped('outcome_number')))
        if missing:
            return _("%s learning outcomes of the teaching plan are not on the certificate.", missing)
        scored = [(line.score, numbers[line.outcome_number]) for line in siblings
                  if line.is_scored and line.outcome_number in numbers]
        values = self.env['ems.student.year_record.subject']._values_from_outcomes(
            scored, len(numbers), 0, False, planning.internal_ponderation, planning.external_ponderation)
        if self.is_scored and self.score != values['internal_grade']:
            if (self.score >= 5) != (values['state'] == 'passed'):
                return _("The learning outcomes give %s on the other side of 5: the module grade "
                         "cannot be applied.", values['internal_grade'])
            return _("The learning outcomes give %(grade)s: the certificate's %(certificate)s is applied.",
                     grade=values['internal_grade'], certificate=self.score)
        return False
