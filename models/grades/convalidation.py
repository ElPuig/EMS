# -*- coding: utf-8 -*-

from collections import defaultdict
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression
from odoo.tools import SQL

# Grade a convalidated subject gets when nobody says otherwise. The Head of Studies (or the
# secretariat afterwards) can replace it with the one the previous studies actually hold, or
# convalidate it another way (see GRADE_TYPES).
CONVALIDATED_GRADE = 5

# How a subject is convalidated. Without grade, it reads as a plain "Convalidated" (CV) and does
# not count towards the average. With a fixed 5 (issue #738), it counts as a 5 whatever the
# previous studies hold, and the resolution says so: the secretariat registers it differently
# in Esfera. With the placement pending (issue #1079), only the centre part is convalidated, with
# the grade of every learning outcome: the module stays pending qualification until its work
# placement (EM) is graded.
GRADE_TYPES = [
    ('grade', 'With grade'),
    ('without_grade', 'Without grade'),
    ('fixed_five', 'With a fixed 5'),
    ('em_pending', 'With the work placement pending'),
]
GRADE_TYPE_HELP = ("Without grade, the resolution shows the subject as \"Convalidated (CV)\" and the grades as "
                   "CV, and it does not count towards the average. With a fixed 5, it counts as a 5 whatever the "
                   "previous studies hold, and the resolution shows it as \"Convalidated (5)\". With the work "
                   "placement pending, every learning outcome gets its grade and the subject has no final grade "
                   "until the placement is graded.")

# States a request can no longer move on from.
CLOSED_STATES = ('completed', 'rejected', 'cancelled')

# States in which the resolution is official, registered by the secretariat (issue #719): only
# then does the applicant see what was decided for each subject. Until then any decision can
# still change, so the portal only shows how far the request has got.
OFFICIAL_STATES = ('completed', 'rejected')

# Issue #864: who reads what was decided before it is official. A tutor reads the requests of their
# tutees but, like the applicant, only the original request and the step it has reached (see
# student_view_html); the decisions - subjects, grades, remarks, resolution documents - are only
# for these groups. The Heads of Studies imply the tutor's group, so a field cannot exclude "the
# tutor": each decision field names the groups allowed instead.
DECISION_GROUPS = 'ems.group_head_of_studies,ems.group_secretary,ems.group_academic_admin'

# What the applicant filed, fixed once the request exists.
FILED_FIELDS = {'student_id', 'course_id', 'study_id', 'basis', 'prior_studies_origin', 'student_notes'}

# What the circuit's own actions stamp, in sudo.
CIRCUIT_FIELDS = {
    'state', 'name', 'submission_date', 'requester_id', 'attendance_notice_accepted', 'attendance_notice_date',
    'resolved_by_ministry', 'ministry_date', 'info_request_date', 'cancel_reason', 'return_reason',
    'validation_date', 'validated_by_id', 'signature_date', 'signed_by_id', 'resolution_pdf_id',
    'resolution_date', 'resolved_by_id',
}

# What the staff write on a requested subject: the rest comes from its request.
LINE_FIELDS = {'subject_id', 'attendance_choice', 'state', 'grade', 'grade_type', 'rejection_reason_id',
               'rejection_reason', 'resolution_notes'}

# States in which the Head of Studies still decides the subjects, and in which the applicant can
# be asked for (and send) more documentation: before the resolution exists.
REVIEW_STATES = ('pending', 'documentation', 'verification', 'ministry')

# States in which the resolution comments can still change (issue #657): until the Director
# issues the resolution, whose PDF prints them. From then on the PDF, the email the secretariat's
# step sends and the portal must all say the same.
RESOLUTION_NOTES_STATES = REVIEW_STATES + ('direction',)

# Whose turn each state is (issue #610): what each role finds when opening the list. 'ministry' is
# the Head of Studies' too (they record the Ministry's answer); 'documentation' is nobody's - the
# request waits for the applicant - and the closed states need no one. 'verification' is the
# secretariat's: the original documents they have to check (issue #1080).
HEAD_OF_STUDIES_STATES = ('pending', 'ministry')
DIRECTOR_STATES = ('direction',)
SECRETARY_STATES = ('verification', 'in_progress')


class EmsConvalidation(models.Model):
    _name = 'ems.convalidation'
    _description = "Convalidation request: a student asks for some of their study's subjects to be convalidated."
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'submission_date desc, id desc'

    name = fields.Char(string="Registration number", readonly=True, copy=False, index=True,
                       help="Registry entry of the request, e.g. CONV-2026-27-0001: the course it applies "
                            "to and a number that starts again every course. Assigned on submission.")
    student_id = fields.Many2one(string="Student", comodel_name='res.partner', required=True,
                                 ondelete='restrict', index=True, tracking=True,
                                 domain="[('contact_type', 'in', ('student', 'applicant'))]")
    student_idalu = fields.Char(string="Student ID", related='student_id.student_id',
                                help="The student's IDALU, to look up their academic record in Esfera.")
    student_document_id = fields.Char(string="Document ID", related='student_id.document_id',
                                      help="The student's identity document, to look them up in other applications.")
    # Issue #657: what the student studied before, for whoever decides the subjects and for the
    # secretariat, who keeps it. Field-level groups too, not only the page's: nobody else reads it
    # by RPC either.
    student_year_record_ids = fields.One2many(
        string="Academic history", related='student_id.year_record_ids',
        groups='ems.group_head_of_studies,ems.group_secretary,ems.group_academic_admin')
    # What the tab shows: the history above together with the previous curriculum records (issue
    # #672), often what the request is based on.
    student_history_line_ids = fields.One2many(
        string="Whole academic history", related='student_id.history_line_ids',
        groups='ems.group_head_of_studies,ems.group_secretary,ems.group_academic_admin')
    requester_id = fields.Many2one(string="Requested by", comodel_name='res.partner', ondelete='set null',
                                   help="Portal user who submitted the request: the student or a family contact.")
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', required=True,
                                ondelete='restrict', index=True,
                                default=lambda self: self._default_course_id())
    study_id = fields.Many2one(string="Study", comodel_name='ems.study', required=True, ondelete='restrict',
                               domain="[('level_id.allows_convalidation', '=', True)]")
    submission_date = fields.Datetime(string="Submission date", required=True, readonly=True,
                                      default=fields.Datetime.now)
    basis = fields.Selection(string="Grounds", required=True, default='prior_studies', selection=[
        ('prior_studies', 'Prior vocational training or university studies'),
        ('certificate', 'Professional certificate or accreditation of competences'),
        ('other', 'Other'),
    ])
    # Where prior studies were passed (issue #579): studies passed here need nothing attached - the
    # centre looks the record up itself -, anything else has to come with its supporting documents.
    prior_studies_origin = fields.Selection(string="Studies passed", selection=[
        ('centre', 'At this centre'),
        ('elsewhere', 'At another centre or university'),
    ], help="Only for prior studies. Studies passed at this centre need no supporting documents: the "
            "centre looks the student's record up itself.")
    student_notes = fields.Text(string="Applicant's comments")
    attachment_ids = fields.Many2many(string="Supporting documents", comodel_name='ir.attachment',
                                      relation='ems_convalidation_attachment_rel',
                                      column1='convalidation_id', column2='attachment_id')
    line_ids = fields.One2many(string="Subjects", comodel_name='ems.convalidation.line',
                               inverse_name='convalidation_id', copy=True,
                               groups=DECISION_GROUPS)
    # Issue #644: the applicant read and accepted the attendance notice (Settings) when filing it
    # from the portal: attendance stays compulsory until the resolution, and absences count if a
    # subject is refused.
    attendance_notice_accepted = fields.Boolean(string="Attendance notice accepted", readonly=True, copy=False)
    attendance_notice_date = fields.Datetime(string="Attendance notice accepted on", readonly=True, copy=False)
    allowed_subject_ids = fields.Many2many(string="Allowed subjects", comodel_name='ems.subject',
                                           compute='_compute_allowed_subject_ids')
    # The circuit (issue #529): the Deputy Head of Studies reviews the request, which stays theirs
    # until it is resolved - by the centre, through a proposal the Director turns into the official
    # resolution, or by the Ministry, which the request waits for. Every resolution then goes to
    # the secretariat, who registers it in Esfera and closes the request. Only then does the grade
    # reach the student's own grades. While under review it can wait for the applicant's
    # documentation (issue #577), or for the secretariat to verify the originals of what was asked
    # for (issue #1080), then goes back to where it was.
    state = fields.Selection(string="State", default='pending', required=True, index=True,
                             copy=False, readonly=True, tracking=True, selection=[
                                 ('pending', 'Pending'),
                                 ('documentation', 'Pending documentation'),
                                 ('verification', 'Pending verification'),
                                 ('ministry', 'In process at the Ministry'),
                                 ('direction', 'Pending the Director'),
                                 ('in_progress', 'Pending the secretariat'),
                                 ('completed', 'Completed'),
                                 ('rejected', 'Rejected'),
                                 ('cancelled', 'Cancelled'),
                             ])
    resolution_notes = fields.Text(string="Resolution comments",
                                   help="Shown to the student in the portal and in the resolution email.",
                                   groups=DECISION_GROUPS)
    resolved_by_ministry = fields.Boolean(string="Resolved by the Ministry", readonly=True, copy=False,
                                          help="The request was filed with the Ministry, whose resolution "
                                               "goes straight to the secretariat, without the Director.")
    ministry_date = fields.Date(string="Filed with the Ministry on", readonly=True, copy=False)
    is_pending_for_me = fields.Boolean(string="Pending for me", compute='_compute_is_pending_for_me',
                                       search='_search_is_pending_for_me')
    ministry_resolution = fields.Binary(string="Ministry resolution", attachment=True, copy=False,
                                        help="The Ministry's own resolution (PDF), when it has arrived.",
                                        groups=DECISION_GROUPS)
    ministry_resolution_filename = fields.Char(string="Ministry resolution file name", copy=False,
                                               groups=DECISION_GROUPS)
    # What the applicant was asked for (issue #1080), one record per document, each holding its own
    # files, whoever provided them. `attachment_ids` is what came with the request, without being asked.
    document_ids = fields.One2many(string="Documents asked for", comodel_name='ems.convalidation.document',
                                   inverse_name='convalidation_id', readonly=True, copy=False,
                                   groups=DECISION_GROUPS)
    unverified_html = fields.Html(string="Documents that could not be verified",
                                  compute='_compute_unverified_html', sanitize=False, groups=DECISION_GROUPS)
    info_request_date = fields.Date(string="Documentation requested on", readonly=True, copy=False)
    cancel_reason = fields.Text(string="Reason for cancelling", readonly=True, copy=False,
                                help="Why the centre cancelled the request, shown to the student too. "
                                     "Empty when the applicant cancelled it from the portal.")
    return_reason = fields.Text(string="Returned by the Director", readonly=True, copy=False,
                                help="Why the Director sent the last proposal back for review.",
                                groups=DECISION_GROUPS)
    validation_date = fields.Date(string="Proposal date", readonly=True, copy=False,
                                  groups=DECISION_GROUPS)
    validated_by_id = fields.Many2one(string="Proposed by", comodel_name='res.users', readonly=True, copy=False,
                                      groups=DECISION_GROUPS)
    signature_date = fields.Date(string="Resolution date", readonly=True, copy=False,
                                 groups=DECISION_GROUPS)
    signed_by_id = fields.Many2one(string="Resolved by", comodel_name='res.users', readonly=True, copy=False,
                                   help="Who issued the centre's official resolution: the Director, or "
                                        "whoever signs on their behalf when signing by delegation.",
                                   groups=DECISION_GROUPS)
    # The official resolution the student gets: the centre's PDF, or the Ministry's own when the
    # Head of Studies attached it (it is optional).
    resolution_pdf_id = fields.Many2one(string="Resolution PDF", comodel_name='ir.attachment', readonly=True,
                                        copy=False, ondelete='set null',
                                        groups=DECISION_GROUPS)
    # The resolution's file name as a link that opens the PDF in a new tab, rather than the
    # attachment's own form a many2one would open.
    resolution_pdf_link = fields.Html(string="Resolution", compute='_compute_resolution_pdf_link', sanitize=False,
                                      groups=DECISION_GROUPS)
    resolution_date = fields.Date(string="Registration date", readonly=True, copy=False,
                                  groups=DECISION_GROUPS)
    resolved_by_id = fields.Many2one(string="Registered by", comodel_name='res.users', readonly=True, copy=False,
                                     groups=DECISION_GROUPS)
    granted_count = fields.Integer(string="Convalidated", compute='_compute_line_counts',
                                   groups=DECISION_GROUPS)
    pending_count = fields.Integer(string="To resolve", compute='_compute_line_counts',
                                   groups=DECISION_GROUPS)
    # Issue #864: what the applicant sees (see DECISION_GROUPS), for whoever may read the request
    # without its decisions: the portal's own card, rendered here.
    can_see_decisions = fields.Boolean(string="Can see the decisions", compute='_compute_can_see_decisions')
    student_view_html = fields.Html(string="As the student sees it", compute='_compute_student_view_html',
                                    sanitize=False)
    has_centre_title = fields.Boolean(string="Holds a title from this centre", compute='_compute_has_centre_title',
                                      help="The student's academic history records a title obtained here, so "
                                           "their previous grades can be looked up. Its absence proves nothing: "
                                           "only recent years are in EMS.")

    @api.model
    def _ems_documents_required(self, basis, prior_studies_origin):
        """Whether a request on these grounds must come with supporting documents (issue #579):
        always, except for prior studies passed at this centre, whose record is looked up here.
        Enforced on the portal only: the secretariat or the Head of Studies can still register a
        request without them from the backend and ask for the documents afterwards."""
        return not (basis == 'prior_studies' and prior_studies_origin == 'centre')

    @api.model
    def _default_course_id(self):
        """The course a request applies to: the one being enrolled into, else the running one.
        Requests are made while enrolling, so the enrollment course comes first - the same order
        the portal's enrollment page uses."""
        Course = self.env['ems.course']
        return Course.search([('is_enrollment_default', '=', True)], limit=1) \
            or Course.search([('is_current', '=', True)], limit=1)

    @api.depends('study_id', 'student_id')
    def _compute_allowed_subject_ids(self):
        for convalidation in self:
            convalidation.allowed_subject_ids = self._ems_enrolled_subjects(
                convalidation.student_id, convalidation.study_id)

    @api.depends('state')
    @api.depends_context('uid')
    def _compute_is_pending_for_me(self):
        states = self._ems_states_pending_for_user()
        for convalidation in self:
            convalidation.is_pending_for_me = convalidation.state in states

    def _search_is_pending_for_me(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise NotImplementedError(f"Unsupported search on is_pending_for_me: {operator} {value!r}")
        states = list(self._ems_states_pending_for_user())
        return [('state', 'in' if (operator == '=') == value else 'not in', states)]

    @api.depends('line_ids.state')
    def _compute_line_counts(self):
        for convalidation in self:
            convalidation.granted_count = len(convalidation.line_ids.filtered(lambda line: line.state == 'granted'))
            convalidation.pending_count = len(convalidation.line_ids.filtered(lambda line: line.state == 'pending'))

    @api.depends('document_ids.state', 'document_ids.verification_notes', 'document_ids.is_superseded')
    def _compute_unverified_html(self):
        for convalidation in self:
            unverified = convalidation.document_ids.filtered(
                lambda document: document.state == 'not_verified' and not document.is_superseded)
            convalidation.unverified_html = self.env['ems.base'].build_html_list(
                [f"{document.display_name} - {document.verification_notes}" for document in unverified]
            ) if unverified else False

    @api.depends('resolution_pdf_id')
    def _compute_resolution_pdf_link(self):
        for convalidation in self:
            attachment = convalidation.resolution_pdf_id
            convalidation.resolution_pdf_link = Markup(
                '<a href="/web/content/{}" target="_blank"><i class="fa fa-file-pdf-o me-1"/>{}</a>'
            ).format(attachment.id, attachment.name) if attachment else False

    @api.model
    def _ems_user_sees_decisions(self):
        """Whether the current user reads the decisions before they are official (DECISION_GROUPS)."""
        return self.env.su or any(self.env.user.has_group(group) for group in DECISION_GROUPS.split(','))

    @api.depends_context('uid')
    def _compute_can_see_decisions(self):
        can_see = self._ems_user_sees_decisions()
        for convalidation in self:
            convalidation.can_see_decisions = can_see

    @api.depends('state', 'line_ids', 'document_ids.state')
    @api.depends_context('uid', 'lang')
    def _compute_student_view_html(self):
        """The request as the portal shows it to the student (same template, so the two never
        drift apart). sudo: a tutor cannot read the subjects, and the template only draws them
        once the resolution is official."""
        QWeb = self.env['ir.qweb']
        values = {
            'state_labels': dict(self._fields['state']._description_selection(self.env)),
            'line_state_labels': dict(self.env['ems.convalidation.line']._fields['state']._description_selection(self.env)),
        }
        for convalidation in self:
            convalidation.student_view_html = QWeb._render(
                'ems.convalidation_request_summary', {**values, 'convalidation': convalidation.sudo()})

    def _get_mail_message_access(self, res_ids, operation, model_name=None):
        """Issue #864: the chatter holds notes and tracking that reveal decisions before they are
        official, so reading it takes the right to write the request, which a tutor lacks."""
        return super()._get_mail_message_access(res_ids, 'write' if operation == 'read' else operation, model_name)

    @api.depends('student_id')
    def _compute_has_centre_title(self):
        # sudo: the academic history is not readable by everyone who resolves convalidations.
        records = self.env['ems.student.year_record'].sudo().search([
            ('student_id', 'in', self.student_id.ids), ('title_obtained', '=', True),
            # A record without modules (issue #983) is for consultation only, it never counts.
            ('is_document_only', '=', False),
            # A previous record (issue #585) counts only when this centre granted the title.
            '|', ('is_external', '=', False),
            ('origin_centre_code', '=', self.env.company.center_code or False)])
        # And a previous curriculum's title granted here (issue #672).
        previous = self.env['ems.student.previous_curriculum_record'].sudo().search([
            ('student_id', 'in', self.student_id.ids), ('title_obtained', '=', True),
            ('centre_code', '=', self.env.company.center_code or False)])
        with_title = set((records.student_id | previous.student_id).ids)
        for convalidation in self:
            convalidation.has_centre_title = convalidation.student_id.id in with_title

    @api.depends('name', 'student_id', 'course_id')
    def _compute_display_name(self):
        for convalidation in self:
            label = f"{convalidation.student_id.display_name or ''} ({convalidation.course_id.name or ''})"
            convalidation.display_name = f"{convalidation.name} - {label}" if convalidation.name else label

    @api.constrains('study_id')
    def _check_study_allows_convalidation(self):
        for convalidation in self:
            if not convalidation.study_id.level_id.allows_convalidation:
                raise ValidationError(_("Convalidations cannot be requested for %s.")
                                      % convalidation.study_id.display_name)

    # study_id too: a constraint only fires for the fields being written, and a request created
    # without subjects carries no line_ids at all.
    @api.constrains('line_ids', 'study_id')
    def _check_has_lines(self):
        for convalidation in self:
            if not convalidation.line_ids:
                raise ValidationError(_("Select at least one subject to convalidate."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            # Dropped, not refused: a duplicated request carries some of them.
            vals_list = [{name: value for name, value in vals.items() if name not in CIRCUIT_FIELDS}
                         for vals in vals_list]
        for vals in vals_list:
            if not vals.get('name'):
                course = self.env['ems.course'].browse(vals.get('course_id')) or self._default_course_id()
                vals['name'] = self._ems_next_registration_number(course)
        # Nobody follows a request on creation: the portal creates it on the student's behalf,
        # and a follower would get an email for every message posted to the student's
        # Communications page (see _ems_post_communication) on top of the resolution email.
        convalidations = super(EmsConvalidation, self.with_context(mail_create_nosubscribe=True)).create(vals_list)
        convalidations._ems_link_attachments()
        for convalidation in convalidations:
            convalidation._ems_post_communication(
                _("Convalidation request submitted"),
                Markup("<p>{}</p>{}").format(
                    _("Subjects requested:"),
                    self.env['ems.base'].build_html_list(convalidation.line_ids.subject_id.mapped('display_name'))))
        convalidations._ems_schedule_task('ems.mail_activity_convalidation_review')
        convalidations.line_ids.filtered(lambda line: line.attendance_choice == 'not_attend')._ems_notify_not_attending()
        return convalidations

    def write(self, vals):
        if not self.env.su:
            # What the applicant filed - who for, which course and study, on what grounds (and where
            # prior studies were passed) and in their own words - is the request itself: nobody
            # rewrites it afterwards.
            if FILED_FIELDS & set(vals):
                raise UserError(_("The student, course, study, grounds, where the studies were passed and "
                                  "applicant's comments cannot be changed once the request is submitted."))
            # The state only moves through the circuit's own actions, which write it with sudo.
            if 'state' in vals:
                raise UserError(_("The state of a request only changes through its buttons."))
            if CIRCUIT_FIELDS & set(vals):
                raise UserError(_("The dates, the people and the reasons of each step are recorded by its buttons."))
            if {'ministry_resolution', 'ministry_resolution_filename'} & set(vals) \
                    and set(self.mapped('state')) - {'ministry'}:
                raise UserError(_("The Ministry's resolution is attached while the request is in process at the Ministry."))
            # The scans go on the document they verify, never among the applicant's own files.
            if 'attachment_ids' in vals and 'verification' in self.mapped('state'):
                raise UserError(_("The applicant's files cannot be changed while the secretariat verifies the "
                                  "originals: attach each scan to its document."))
            if 'resolution_notes' in vals and self.filtered(
                    lambda convalidation: convalidation.state not in RESOLUTION_NOTES_STATES):
                raise UserError(_("The resolution comments cannot be changed once the resolution is issued."))
        res = super().write(vals)
        if 'attachment_ids' in vals:
            self._ems_link_attachments()
        if 'state' in vals:
            self.line_ids._ems_sync_grades()
        return res

    def unlink(self):
        # The lines' own unlink keeps the grades in sync, and the documents' deletes their files;
        # the database cascade would do neither.
        self.line_ids.unlink()
        self.sudo().document_ids.unlink()
        return super().unlink()

    def _ems_link_attachments(self):
        """Attachments uploaded from the form's many2many widget are created unlinked
        (res_id 0): tie them to the request so they follow its access rights and show in the
        chatter's attachment box."""
        for convalidation in self:
            convalidation.attachment_ids._ems_link_to(convalidation)

    @api.model
    def _ems_next_registration_number(self, course):
        """Next registry entry for `course`: CONV-<start>-<end, two digits>-<4-digit counter>,
        the counter starting again every course. One ir.sequence per course, created the first
        time that course gets a request, so nothing has to be prepared before a new year opens.
        sudo: the request is usually filed from the portal."""
        return self.env['ems.base'].next_course_number('ems.convalidation', "Convalidations", 'CONV', course)

    # --- who may do what -----------------------------------------------------

    def _ems_is_head_of_studies(self):
        """The Head of Studies (Director included, it implies the group) reviews and grades."""
        return self.env.su or self.env.user.has_group('ems.group_head_of_studies') \
            or self.env.user.has_group('ems.group_academic_admin')

    def _ems_is_director(self):
        """The Director turns the Head of Studies' proposal into the centre's official resolution."""
        return self.env.su or self.env.user.has_group('ems.group_director') \
            or self.env.user.has_group('ems.group_academic_admin')

    def _ems_is_secretary(self):
        """The secretariat registers the resolution in Esfera and closes the request."""
        return self.env.su or self.env.user.has_group('ems.group_secretary') \
            or self.env.user.has_group('ems.group_academic_admin')

    def _ems_states_pending_for_user(self):
        """The states in which a request waits for the current user (issue #610), which is what
        the list opens on: the Head of Studies' review and the Ministry's answer they record, the
        Director's resolution, the secretariat's registration. The Director implies the Head of
        Studies' group but only gets their own step - the review is the (Deputy) Head of Studies'
        work. The administrator, who can do every step, gets them all, and so does anybody who
        reads the list without owning a step."""
        user = self.env.user
        everything = HEAD_OF_STUDIES_STATES + DIRECTOR_STATES + SECRETARY_STATES
        if self.env.su or user.has_group('ems.group_academic_admin'):
            return everything
        states = ()
        if user.has_group('ems.group_director'):
            states += DIRECTOR_STATES
        elif user.has_group('ems.group_head_of_studies'):
            states += HEAD_OF_STUDIES_STATES
        if user.has_group('ems.group_secretary'):
            states += SECRETARY_STATES
        return states or everything

    def _ems_check_head_of_studies(self):
        if not self._ems_is_head_of_studies():
            raise UserError(_("Only the Head of Studies can review convalidations."))

    def _ems_check_director(self):
        if not self._ems_is_director():
            raise UserError(_("Only the Director can resolve a convalidation proposal."))

    def _ems_check_secretary(self):
        if not self._ems_is_secretary():
            raise UserError(_("Only the secretariat can register a resolved convalidation."))

    def _ems_check_state(self, expected):
        for convalidation in self:
            if convalidation.state not in expected:
                raise UserError(_("This request cannot be processed in its current state (%s).")
                                % dict(self._fields['state']._description_selection(self.env))[convalidation.state])

    def _ems_check_decided(self):
        """Every subject decided, and every refusal explained: the resolution states why."""
        for convalidation in self:
            if convalidation.pending_count:
                raise UserError(_("Convalidate or reject every subject of the request first."))
            unexplained = convalidation.line_ids.filtered(
                lambda line: line.state == 'rejected' and not line._ems_rejection_text())
            if unexplained:
                raise UserError(_("Write the reason for refusing: %s")
                                % ", ".join(unexplained.subject_id.mapped('display_name')))

    # --- tasks ---------------------------------------------------------------

    # Task type -> the position (ems.role) whose holder gets it. The registration in Esfera and the
    # verification of originals are the whole secretariat's instead, see _ems_task_recipients().
    _EMS_TASK_ROLES = {
        'ems.mail_activity_convalidation_review': 'ems.role_dhos',
        'ems.mail_activity_convalidation_resolution': 'ems.role_director',
    }
    _EMS_TASK_TYPES = (
        'ems.mail_activity_convalidation_review',
        'ems.mail_activity_convalidation_resolution',
        'ems.mail_activity_convalidation_registration',
        'ems.mail_activity_convalidation_verification',
    )

    def _ems_task_recipients(self, xmlid):
        """Who a convalidation task belongs to. All of them are positions of the centre, not a
        configurable list, so they stay out of Academic Management > Configuration > Task
        Assignment on purpose - the same choice docs/en/developers/shared/task_assignment.md
        makes for attendance corrections, whose recipient also comes from the organisation:

        - the review is the Deputy Head of Studies' (ems.role_dhos), who handles vocational
          training;
        - the official resolution is the Director's (ems.role_director);
        - the registration in Esfera and the verification of original documents are the whole
          secretariat's (ems.group_secretary)."""
        base = self.env['ems.base']
        if xmlid in self._EMS_TASK_ROLES:
            return base.role_task_users(self._EMS_TASK_ROLES[xmlid])
        if xmlid in ('ems.mail_activity_convalidation_registration', 'ems.mail_activity_convalidation_verification'):
            return base.secretariat_task_users()
        return self.env['res.users']

    def _ems_schedule_task(self, xmlid):
        """Put the request in the to-do list of whoever the task belongs to.

        ``mail_activity_quick_update`` suppresses Odoo's "X has assigned you the following
        activity" email: the task itself is the notice, and its author would otherwise be the
        family that filed the request from the portal."""
        users = self._ems_task_recipients(xmlid)
        if not users:
            return
        for convalidation in self:
            for user in users:
                convalidation.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                    act_type_xmlid=xmlid,
                    summary=_("Convalidation request: %s") % convalidation.student_id.display_name,
                    user_id=user.id,
                )
            # The to-do is their notice; a follower would also get every message meant for the
            # student's Communications page.
            convalidation.sudo().message_unsubscribe(partner_ids=users.mapped('partner_id').ids)

    def _ems_close_tasks(self):
        """Drop every pending convalidation task of these requests: the step that had to be
        done is done."""
        task_types = self.env['mail.activity.type']
        for xmlid in self._EMS_TASK_TYPES:
            task_types |= self.env.ref(xmlid)
        self.sudo().activity_ids.filtered(lambda activity: activity.activity_type_id in task_types).unlink()

    def _ems_move_on(self, state, task_xmlid, subject, body, **vals):
        """Hand the requests over to the next step: new state, the previous step's task closed,
        the next one's scheduled, and the student told on the portal."""
        self.sudo().write({'state': state, **vals})
        self._ems_close_tasks()
        self._ems_schedule_task(task_xmlid)
        for convalidation in self:
            convalidation._ems_post_communication(subject, body)

    # --- notices -------------------------------------------------------------

    def _ems_stamp_resolution(self):
        self.sudo().write({
            'resolution_date': fields.Date.context_today(self),
            'resolved_by_id': self.env.user.id,
        })

    def _ems_send_resolution(self):
        """Email the resolution, with its official document, to the student and - while a minor
        or when they authorized sharing - their family (res.partner._ems_informed_recipients).
        A recipient without an email is logged in the chatter."""
        self.ensure_one()
        template = self.env.ref('ems.email_template_convalidation_resolved', raise_if_not_found=False)
        if not template:
            return
        recipients = self.student_id._ems_informed_recipients()
        addressable = recipients.filtered('email')
        documents = self.resolution_pdf_id
        for recipient in addressable:
            template.with_context(lang=recipient.lang or self.student_id.lang).sudo().send_mail(
                self.id, force_send=False,
                email_values={'email_to': recipient.email, 'attachment_ids': [(4, doc.id) for doc in documents]})
        # The same text, in the language of whoever reads it, on the Communications page.
        lang = recipients[:1].lang or self.student_id.lang or self.env.lang
        localized = template.with_context(lang=lang).sudo()
        self._ems_post_communication(
            localized._render_field('subject', self.ids)[self.id],
            localized._render_field('body_html', self.ids)[self.id])
        if addressable:
            body = _("Resolution sent to %s.") % ", ".join(addressable.mapped('email'))
        else:
            body = _("The resolution could not be emailed: nobody to notify has an email address.")
        self._ems_post_note(body)

    def _ems_poster(self):
        """The request, ready to post on. Nobody follows a request (see create), and posting
        must keep it that way: message_post() subscribes whoever posts a comment unless told
        not to, which turned the Head of Studies and the secretary who validated or completed
        a request into followers - emailed every later message, the resolution included."""
        return self.sudo().with_context(mail_create_nosubscribe=True)

    def _ems_post_communication(self, subject, body):
        """Record a message the student (or the family) has to see on the portal's
        Communications page, which lists the requests' comments but never their internal
        notes. Nobody follows a request, so posting notifies nobody: the emails are sent on
        their own terms (_ems_send_resolution, the information request)."""
        self.ensure_one()
        self._ems_poster().message_post(subject=subject, body=body, message_type='comment',
                                        subtype_xmlid='mail.mt_comment')

    def _ems_post_note(self, body):
        """An internal note for the staff, never shown on the portal."""
        self.ensure_one()
        self._ems_poster().message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')

    # --- the official resolution ----------------------------------------------

    def _ems_generate_resolution_pdf(self):
        """Render the resolution (ems.report_convalidation_resolution) and keep it on the request,
        replacing any earlier one."""
        self.ensure_one()
        # Issued in the centre language whoever generates it: the report itself is printed in it
        # (models/shared/ir_actions_report.py), and so is the attachment's name.
        centre_env = self.env['res.company']._ems_centre_env()
        pdf, _content_type = self.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'ems.action_report_convalidation_resolution', self.ids)
        previous = self.resolution_pdf_id
        self.sudo().resolution_pdf_id = self.env['ir.attachment'].sudo().create({
            'name': centre_env._("Resolution %s.pdf", self.name),
            'raw': pdf,
            'mimetype': 'application/pdf',
            'res_model': self._name,
            'res_id': self.id,
        })
        previous.sudo().unlink()

    def _ems_resolution_legal_grounds(self):
        """The grounds of law of the request's basis: the text configured for it in the settings,
        or the standard one."""
        self.ensure_one()
        company = self.env.company.sudo()
        configured = {
            'prior_studies': company.convalidation_legal_prior_studies,
            'certificate': company.convalidation_legal_certificate,
            'other': company.convalidation_legal_other,
        }
        standard = {
            'prior_studies': self.env._(
                "Previously passed vocational training modules or university studies: the modules they "
                "correspond to are convalidated, as set out in Royal Decree 1085/2020 and in the royal "
                "decree of the title."),
            'certificate': self.env._(
                "Professional certificate or accreditation of professional competences: the vocational "
                "training modules associated with the accredited units of competence are convalidated, "
                "according to the correspondence set out in the royal decree of the title."),
            'other': self.env._(
                "Other cases provided for by the regulations in force, based on the documentation "
                "provided by the applicant."),
        }
        return configured.get(self.basis) or standard.get(self.basis, '')

    def _ems_resolution_appeal_text(self):
        """The appeal footer: configurable, since the body to appeal to depends on the centre."""
        return self.env.company.sudo().convalidation_appeal_text or self.env._(
            "This resolution does not end the administrative procedure. An ordinary appeal may be "
            "lodged against it before the competent body of the educational Administration the centre "
            "depends on within one month from the day after its notification (articles 121 and 122 of "
            "Law 39/2015, of 1 October, and article 11 of Royal Decree 1085/2020).")

    def _ems_resolution_representative(self):
        """Who represents a minor student: the family contact that filed the request, else the
        first one on file. Nobody for an adult."""
        self.ensure_one()
        student = self.student_id.sudo()
        if student.is_adult:
            return student.browse()
        family = student._ems_family_contacts()
        requester = self.requester_id.sudo()
        return requester if requester in family else family[:1]

    def _ems_resolution_signatory(self):
        """The name under the signature: whoever holds the Director's position, or whoever
        actually resolved it when the centre signs by delegation."""
        self.ensure_one()
        if self.env.company.sudo().convalidation_sign_by_delegation:
            return self.signed_by_id.sudo().name or ''
        role = self.env.ref('ems.role_director', raise_if_not_found=False)
        director = role.sudo().employee_ids[:1] if role else self.env['hr.employee']
        return director.name or self.signed_by_id.sudo().name or ''

    # --- actions -------------------------------------------------------------

    def _ems_is_cancellable(self):
        """The applicant can withdraw a request until the Head of Studies proposes a resolution
        or files it with the Ministry - waiting for their documentation, or for the
        secretariat to verify it, included."""
        self.ensure_one()
        return self.state == 'pending' or (
            self.state in ('documentation', 'verification') and not self.resolved_by_ministry)

    def _ems_resolution_is_official(self):
        """Whether the applicant may see the resolution: what was decided for each subject, the
        comments and the official document (see OFFICIAL_STATES)."""
        self.ensure_one()
        return self.state in OFFICIAL_STATES

    def _ems_check_cancellable(self):
        for convalidation in self:
            if not convalidation._ems_is_cancellable():
                convalidation._ems_check_state(('pending',))

    def action_cancel(self):
        """The staff cancel a request from the backend saying why (issue #720): a dialog asks
        for the reason first."""
        self.ensure_one()
        self._ems_check_cancellable()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Cancel request"),
            'res_model': 'ems.convalidation.cancel_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_convalidation_id': self.id},
        }

    def _ems_cancel(self, reason=False):
        """Cancel the request: with the staff's reason from the backend, without one when the
        applicant withdraws it from the portal. The reason reaches the student too, on the
        portal and on the Communications page."""
        self._ems_check_cancellable()
        self.sudo().write({'state': 'cancelled', 'cancel_reason': reason})
        self._ems_close_tasks()
        self.line_ids._ems_restore_attendance()
        body = _("The request has been cancelled by %s.") % self.env.user.name
        if reason:
            body = Markup("<p>{}</p><p>{}</p>").format(body, reason)
        for convalidation in self:
            convalidation._ems_post_communication(_("Convalidation request cancelled"), body)

    def action_reopen(self):
        # Those who may cancel one from here (the dialog's own access rights).
        if not (self._ems_is_head_of_studies() or self._ems_is_secretary()):
            raise UserError(_("Only the Head of Studies or the secretariat can reopen a request."))
        self._ems_check_state(('cancelled',))
        self.sudo().write({'state': 'pending', 'cancel_reason': False})
        for convalidation in self:
            convalidation._ems_post_communication(
                _("Convalidation request reopened"),
                _("The request has been reopened by %s.") % self.env.user.name)
        self._ems_schedule_task('ems.mail_activity_convalidation_review')
        # Back to waiting for the documents that were still pending when it was cancelled.
        self._ems_sync_documentation_state()

    def action_send_to_ministry(self):
        """The Head of Studies has filed the request with the Ministry, which resolves it. It
        stays theirs - their task included - until the Ministry's answer arrives."""
        self._ems_check_head_of_studies()
        self._ems_check_state(('pending',))
        self.sudo().write({
            'state': 'ministry',
            'resolved_by_ministry': True,
            'ministry_date': fields.Date.context_today(self),
        })
        for convalidation in self:
            convalidation._ems_post_communication(
                _("Convalidation request sent to the Ministry"),
                _("The request has been filed with the Ministry, which will resolve it. It can no "
                  "longer be cancelled; you will be notified once the resolution arrives."))

    def _ems_proposal_stamp(self):
        return {
            'validation_date': fields.Date.context_today(self),
            'validated_by_id': self.env.user.id,
        }

    def action_propose(self):
        """The Head of Studies' resolution proposal: every subject decided (a refusal with its
        reason), handed over to the Director, who issues the official resolution."""
        self._ems_check_head_of_studies()
        self._ems_check_state(('pending',))
        self._ems_check_decided()
        self._ems_move_on(
            'direction', 'ems.mail_activity_convalidation_resolution',
            _("Convalidation request under resolution"),
            _("The Head of Studies has reviewed the request and sent the resolution proposal to the "
              "Director, who will issue the official resolution."),
            return_reason=False, **self._ems_proposal_stamp())

    def action_ministry_resolved(self):
        """The Ministry has answered: the Head of Studies records its outcome subject by subject
        (and attaches its resolution, if they have it), and the request goes straight to the
        secretariat - the Ministry's resolution is already official, so the Director is skipped."""
        self._ems_check_head_of_studies()
        self._ems_check_state(('ministry',))
        self._ems_check_decided()
        for convalidation in self.filtered('ministry_resolution'):
            convalidation.sudo().resolution_pdf_id = self.env['ir.attachment'].sudo().create({
                'name': convalidation.ministry_resolution_filename or _("Ministry resolution.pdf"),
                'datas': convalidation.ministry_resolution,
                'res_model': self._name,
                'res_id': convalidation.id,
            })
        self._ems_move_on(
            'in_progress', 'ems.mail_activity_convalidation_registration',
            _("Convalidation request resolved by the Ministry"),
            _("The Ministry has resolved the request. The secretariat will now register it in your "
              "record, and the grades will be published once it is done."),
            **self._ems_proposal_stamp())

    def action_resolve(self):
        """The Director turns the proposal into the centre's official resolution: its PDF is
        generated and kept on the request, which goes on to the secretariat.

        Not yet a legally signed document: the qualified electronic signature with the
        Director's certificate is future work (issue #530)."""
        self._ems_check_director()
        self._ems_check_state(('direction',))
        self.sudo().write({
            'signature_date': fields.Date.context_today(self),
            'signed_by_id': self.env.user.id,
        })
        for convalidation in self:
            convalidation._ems_generate_resolution_pdf()
        self._ems_move_on(
            'in_progress', 'ems.mail_activity_convalidation_registration',
            _("Convalidation request resolved"),
            _("The Director has issued the official resolution. The secretariat will now register it "
              "in your record, and it will be sent to you once it is done."))

    def action_return(self):
        """Send the proposal back to the Head of Studies, saying why."""
        self.ensure_one()
        self._ems_check_director()
        self._ems_check_state(('direction',))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Return to the Head of Studies"),
            'res_model': 'ems.convalidation.return_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_convalidation_id': self.id},
        }

    def _ems_return(self, reason):
        """Back to the Head of Studies' review, with the Director's reason, which stays on the
        form until the next proposal. An internal matter: the student is not told."""
        self._ems_check_director()
        self._ems_check_state(('direction',))
        self.sudo().write({'state': 'pending', 'return_reason': reason})
        self._ems_close_tasks()
        self._ems_schedule_task('ems.mail_activity_convalidation_review')
        for convalidation in self:
            convalidation._ems_post_note(Markup("<p>{}</p><p>{}</p>").format(
                _("Proposal returned to the Head of Studies by the Director:"), reason))

    def action_complete(self):
        """The secretariat's step, for every resolution alike: it is registered in Esfera, so
        the request closes - completed when something was convalidated, rejected otherwise - the
        grades are published and the student notified."""
        self._ems_check_secretary()
        self._ems_check_state(('in_progress',))
        granted = self.filtered('granted_count')
        granted.sudo().write({'state': 'completed'})
        (self - granted).sudo().write({'state': 'rejected'})
        self._ems_stamp_resolution()
        self._ems_close_tasks()
        for convalidation in self:
            convalidation._ems_send_resolution()
        granted._ems_withdraw_convalidated_subjects()
        self.line_ids.filtered(lambda line: line.state == 'rejected')._ems_restore_attendance()

    def _ems_withdraw_convalidated_subjects(self):
        """The student stops taking every subject the request convalidated: their subject
        enrollment is deleted - grades already written included, the convalidation replaces them
        - which drops them from the attendance lists and from the open grade sessions, the same
        cascade as any other deleted enrollment. The history keeps the subject all the same
        (ems.student.year_record adds it from the convalidation), and whoever teaches it, plus
        the group's tutor, is told with a notice.

        Resolved before deleting: the enrollment is what says which group the subject was taught
        in. A request completed before the student is placed has nothing to delete yet; the
        placement itself skips convalidated subjects (sale.order._ems_apply_destination_placement)."""
        Enrollment = self.env['ems.enrollment'].sudo().with_context(ems_bypass_grade_guard=True)
        for convalidation in self:
            lines = convalidation.line_ids.filtered(lambda line: line.state == 'granted')
            student = convalidation.student_id.sudo()
            staff = student._ems_teaching_staff(lines.subject_id)
            notices = {user: lines.filtered(lambda line, subjects=subjects: line.subject_id in subjects)
                       for user, subjects in staff.items()}
            Enrollment.search([('student_id', '=', student.id), ('subject_id', 'in', lines.subject_id.ids)]).unlink()
            convalidation._ems_notify_teaching_staff(notices)

    def _ems_notify_teaching_staff(self, notices):
        """Tells each teacher of a convalidated subject and the group's tutor ({user: lines})
        which of their subjects the student no longer takes, once per request. Nothing for them
        to do and not urgent, so an informative notice that reaches them in their daily summary
        (issue #644), not a to-do. It is about the student, whom teachers can open (not the
        request, which they cannot)."""
        self.ensure_one()
        for user, lines in notices.items():
            if not lines:
                continue
            student = self.student_id.sudo().with_context(lang=user.lang or self.env.lang)
            env = student.env
            items = [line.with_env(env)._ems_notice_item() for line in lines]
            body = Markup("<p>{}</p>{}").format(
                env._("%(student)s no longer takes these subjects, convalidated by request %(number)s. They "
                      "are no longer in their attendance lists or grades:", student=student.name, number=self.name),
                self.env['ems.base'].build_html_list(items))
            self.env['ems.info_notice']._ems_queue(user, student, lambda _user, body=body: body)

    def action_request_info(self):
        """Ask the student (or the family) for documents, by email and on the portal."""
        self.ensure_one()
        self._ems_check_state(REVIEW_STATES)
        return {
            'type': 'ir.actions.act_window',
            'name': _("Request documentation"),
            'res_model': 'ems.convalidation.info_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_convalidation_id': self.id},
        }

    def _ems_sync_documentation_state(self):
        """Put each request under review where its pending documents say: with the secretariat while
        there is an original to verify, waiting for the applicant while something is to be attached,
        and otherwise back where it was - the Ministry's hands, or the Head of Studies' review. The
        task follows: the previous step's is closed and the next one's, if any, scheduled."""
        for convalidation in self.filtered(lambda convalidation: convalidation.state in REVIEW_STATES):
            pending = convalidation.sudo().document_ids.filtered(lambda document: document.state == 'pending')
            under_review = not pending
            if pending.filtered('requires_verification'):
                state, task = 'verification', 'ems.mail_activity_convalidation_verification'
            elif pending:
                state, task = 'documentation', False
            else:
                state = 'ministry' if convalidation.resolved_by_ministry else 'pending'
                task = 'ems.mail_activity_convalidation_review'
            if convalidation.state == state:
                continue
            convalidation.sudo().state = state
            convalidation._ems_close_tasks()
            if task:
                convalidation._ems_schedule_task(task)
            if under_review:
                convalidation._ems_post_note(_("Documentation received: the request is back under review."))

    def action_documentation_received(self):
        """What was to be attached on the portal arrived some other way (on paper, by email). The
        originals still need the secretariat's own result."""
        self._ems_check_head_of_studies()
        self._ems_check_state(('documentation',))
        self._ems_portal_pending_documents().state = 'received'
        self._ems_sync_documentation_state()

    # --- portal helpers ------------------------------------------------------

    @api.model
    def _ems_enrollment_order(self, student):
        """The student's non-cancelled enrollment order of the course being enrolled into, if any."""
        course = self._default_course_id()
        return self.env['sale.order'].sudo().search([
            ('partner_id', '=', student.id),
            ('ems_course_id', '=', course.id),
            ('state', '!=', 'cancel'),
        ], limit=1) if course and student else self.env['sale.order']

    @api.model
    def _ems_portal_study(self, student):
        """The study a portal student can request convalidations for, or an empty recordset.

        The enrollment of the course being enrolled into wins over the current group: a
        student finishing SMX and enrolling into DAM asks for DAM's modules. Only studies
        whose level allows convalidations qualify."""
        study = self._ems_enrollment_order(student).ems_study_id or student.sudo().main_group_id.study_id
        return study if study.level_id.allows_convalidation else study.browse()

    @api.model
    def _ems_enrolled_subjects(self, student, study):
        """The convalidable subjects of `study` the student is enrolled in (issue #1035): only
        those can be requested. While enrolling, the order says what they take (an applicant has
        no ems.enrollment until placed, and the order also carries a repeater's modules of earlier
        courses); with no order, their enrollments do. Tolerates empty recordsets."""
        convalidable = study._ems_convalidable_subjects()
        if not student or not convalidable:
            return convalidable.browse()
        order = self._ems_enrollment_order(student)
        if order:
            enrolled = self.env['ems.subject'].sudo().search([
                ('product_id', 'in', order._ems_module_lines().filtered('product_uom_qty').product_id.ids)])
        else:
            enrolled = self.env['ems.enrollment'].sudo().search([('student_id', '=', student.id)]).subject_id
        return convalidable & enrolled

    @api.model
    def _ems_portal_requestable_subjects(self, student, study):
        """Subjects the student can still ask for: the ones they are enrolled in, minus those
        already requested and not officially rejected (a rejected subject can be asked for again
        with new documents, once the refusal is official: before that, freeing it would give a
        decision that can still change away, issue #719)."""
        enrolled = self._ems_enrolled_subjects(student, study)
        taken = self.env['ems.convalidation.line'].sudo().search([
            ('student_id', '=', student.id),
            ('subject_id', 'in', enrolled.ids),
            ('convalidation_id.state', '!=', 'cancelled'),
            '|', ('state', '!=', 'rejected'), ('convalidation_id.state', 'not in', OFFICIAL_STATES),
        ]).mapped('subject_id')
        return enrolled - taken

    def _ems_portal_pending_documents(self):
        """What the applicant still has to attach on the portal."""
        return self.sudo().document_ids.filtered(
            lambda document: document.state == 'pending' and not document.requires_verification)

    def _ems_portal_add_documents(self, attachments, message, by_document=None):
        """A reply from the portal: the text lands in the chatter, where the Head of Studies reads it,
        and each file on the document it was asked for as (`by_document`, {document: its files, already
        among `attachments`}), or among the request's own files when it answers none. One answer is
        enough for the portal's part: whatever it leaves out reads as not provided, so an applicant
        who does not have a document can say so, and the Head of Studies asks again if needed."""
        self.ensure_one()
        by_document = by_document or {}
        general = attachments.filtered(lambda attachment: not any(attachment in files for files in by_document.values()))
        for document in self._ems_portal_pending_documents():
            files = by_document.get(document, attachments.browse())
            document.write({
                'state': 'received' if files or general else 'missing',
                'attachment_ids': [(6, 0, files.ids)],
            })
        if general:
            self.sudo().attachment_ids = [(4, attachment.id) for attachment in general]
        body = Markup("<p>{}</p>{}").format(
            message or _("New documentation attached."),
            self.env['ems.base'].build_html_list(attachments.mapped('name')) if attachments else Markup(""))
        self._ems_post_communication(_("Documentation added by the applicant"), body)
        self._ems_sync_documentation_state()


class EmsConvalidationLine(models.Model):
    _name = 'ems.convalidation.line'
    _description = "Convalidation request line: one subject and its resolution."
    _order = 'convalidation_id, subject_id'
    _sql_constraints = [
        ('unique_subject_per_request', 'unique (convalidation_id, subject_id)',
         'A subject can only be requested once per convalidation request.'),
    ]

    convalidation_id = fields.Many2one(string="Request", comodel_name='ems.convalidation', required=True,
                                       ondelete='cascade', index=True)
    student_id = fields.Many2one(string="Student", related='convalidation_id.student_id', store=True, index=True)
    course_id = fields.Many2one(string="Course", related='convalidation_id.course_id', store=True)
    request_state = fields.Selection(related='convalidation_id.state', string="Request state")
    subject_id = fields.Many2one(string="Subject", comodel_name='ems.subject', required=True, ondelete='restrict')
    state = fields.Selection(string="Resolution", required=True, default='pending', selection=[
        ('pending', 'Pending'),
        ('granted', 'Convalidated'),
        ('rejected', 'Rejected'),
    ])
    grade = fields.Integer(string="Grade", default=CONVALIDATED_GRADE,
                           help="Grade the convalidated subject is recorded with. It only reaches the "
                                "student's grades once the secretariat completes the request.")
    grade_type = fields.Selection(string="Grade type", selection=GRADE_TYPES, required=True, default='grade',
                                  help=GRADE_TYPE_HELP)
    # Issue #1079: the grade of every learning outcome, when the work placement stays pending. Only
    # written by _ems_grant_em_pending(), in sudo after checking who decides.
    outcome_ids = fields.One2many(string="Learning outcomes", comodel_name='ems.convalidation.line.outcome',
                                  inverse_name='line_id', readonly=True)
    centre_grade = fields.Integer(string="Centre grade", compute='_compute_centre_grade',
                                  help="What the learning outcomes' grades yield with the teaching plan's weights.")
    outcomes_summary = fields.Char(string="Learning outcomes' grades", compute='_compute_centre_grade')
    resolution_notes = fields.Char(string="Remarks",
                                   help="Where the resolution comes from, e.g. \"Granted by the Department, "
                                        "file no. 1234\". Shown to the student with the resolution.")
    rejection_reason_id = fields.Many2one(string="Reason for refusal",
                                          comodel_name='ems.convalidation.rejection_reason', ondelete='restrict',
                                          help="Why the subject is not convalidated. Required to refuse it: "
                                               "the resolution states it.")
    rejection_reason = fields.Text(string="Refusal details",
                                   help="Optional details after the reason for refusal, stated with it on "
                                        "the resolution.")
    # Issue #644: what the applicant chose when filing it. "I won't attend" takes the student off
    # that subject's roll-calls ("not required to attend") while the request is open; the
    # sessions become absences if the subject is refused or the request cancelled.
    attendance_choice = fields.Selection(string="Attendance meanwhile", required=True, default='attend', selection=[
        ('attend', "I will attend"),
        ('not_attend', "I won't attend"),
    ], help="What the applicant chose when filing the request: attending the subject until the resolution, "
            "or not (they are then not required to attend it, and the absences count if it is refused).")

    @api.depends('subject_id')
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.subject_id.display_name or ""

    @api.depends('grade_type', 'outcome_ids.grade', 'outcome_ids.weight')
    def _compute_centre_grade(self):
        GradeLine = self.env['ems.grade_subject_line']
        for line in self:
            outcomes = line.outcome_ids if line.grade_type == 'em_pending' else line.outcome_ids.browse()
            line.centre_grade = GradeLine._internal_from_outcomes(
                [(outcome.grade, outcome.weight) for outcome in outcomes])
            # A no-break space, so that no line ends between an outcome and its grade.
            line.outcomes_summary = ", ".join(
                f"{outcome.outcome_id.acronym}:\u00a0{outcome.grade}" for outcome in outcomes)

    def _ems_planning(self):
        """The teaching plan the subject is convalidated against: which outcomes it has, how much
        each weighs, and whether it has a work placement."""
        self.ensure_one()
        convalidation = self.convalidation_id
        return self.env['ems.planning']._ems_of_course(
            convalidation.study_id, self.subject_id, convalidation.course_id, or_latest=True)

    @api.constrains('subject_id', 'convalidation_id')
    def _check_subject_in_study(self):
        for line in self:
            if line.subject_id not in line.convalidation_id.study_id._ems_convalidable_subjects():
                raise ValidationError(_("%(subject)s is not a subject of %(study)s that can be convalidated.") % {
                    'subject': line.subject_id.display_name,
                    'study': line.convalidation_id.study_id.display_name,
                })

    def _ems_check_enrolled(self):
        """Issue #1035: a subject is requested only while the student is enrolled in it. Checked when
        the subject is set, not on every write: completing the request withdraws the student from
        what it convalidated, and that must not lock its own lines."""
        for convalidation in self.convalidation_id:
            lines = self.filtered(lambda line: line.convalidation_id == convalidation)
            enrolled = self.env['ems.convalidation']._ems_enrolled_subjects(
                convalidation.student_id, convalidation.study_id)
            missing = lines.subject_id - enrolled
            if missing:
                raise ValidationError(_("%(student)s is not enrolled in: %(subjects)s. Only enrolled subjects "
                                        "can be requested.") % {
                    'student': convalidation.student_id.display_name,
                    'subjects': ", ".join(missing.mapped('display_name')),
                })

    @api.constrains('grade', 'grade_type')
    def _check_grade(self):
        for line in self.filtered(lambda line: line.grade_type == 'grade'):
            if not CONVALIDATED_GRADE <= line.grade <= 10:
                raise ValidationError(_("A convalidated subject's grade must be between %(min)s and 10.")
                                      % {'min': CONVALIDATED_GRADE})

    @api.constrains('state', 'grade_type', 'subject_id')
    def _check_em_pending(self):
        """Convalidated with the work placement pending: the subject must have one, and every
        learning outcome its grade."""
        for line in self.filtered(lambda line: line.state == 'granted' and line.grade_type == 'em_pending'):
            planning = line._ems_planning()
            if not planning.external_ponderation:
                raise ValidationError(_("%s has no work placement in its teaching plan: convalidate it another way.")
                                      % line.subject_id.display_name)
            missing = planning.planning_outcome_ids.outcome_id - line.sudo().outcome_ids.outcome_id
            if missing or not line.sudo().outcome_ids:
                raise ValidationError(_("Enter the grade of every learning outcome. Missing: %s")
                                      % ", ".join(missing.mapped('acronym')))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [{name: value for name, value in vals.items() if name in LINE_FIELDS | {'convalidation_id'}}
                         for vals in vals_list]
        decided = [vals for vals in vals_list if vals.get('state', 'pending') != 'pending']
        if decided:
            self._ems_check_can_decide()
        # Nobody adds a subject to a request that is already proposed or resolved.
        self.env['ems.convalidation'].browse(
            [vals['convalidation_id'] for vals in (decided if self.env.su else vals_list) if vals.get('convalidation_id')]
        )._ems_check_state(REVIEW_STATES)
        lines = super().create(vals_list)
        lines._ems_check_enrolled()
        lines._ems_sync_grades()
        return lines

    def write(self, vals):
        if not self.env.su:
            self._ems_check_line_write(vals)
        # The attendance choice is the applicant's, made when filing the request (issue #644).
        if 'attendance_choice' in vals and not self.env.su \
                and self.filtered(lambda line: line.attendance_choice != vals['attendance_choice']):
            raise UserError(_("The attendance choice is the applicant's and cannot be changed once the request is submitted."))
        if 'subject_id' in vals:
            # The previous subject's sessions the student was taken off go back on the roll-call.
            self.filtered(lambda line: line.subject_id.id != vals['subject_id'])._ems_restore_attendance()
        # The grade and the reason for refusing belong to the decision itself: nobody touches
        # them once the resolution exists.
        if not {'state', 'subject_id', 'grade', 'grade_type', 'rejection_reason_id',
                'rejection_reason'} & set(vals):
            return super().write(vals)
        self._ems_check_can_decide()
        # A changed subject leaves its previous one to be re-evaluated too.
        previous_pairs, courses = self._ems_grade_keys()
        moved = self.filtered(lambda line: line.subject_id.id != vals.get('subject_id', line.subject_id.id))
        # The outcomes' grades belong to that subject, convalidated that way.
        stale = moved if vals.get('grade_type', 'em_pending') == 'em_pending' else self
        stale.sudo().outcome_ids.unlink()
        res = super().write(vals)
        moved._ems_check_enrolled()
        self._ems_sync_grades(previous_pairs, courses)
        return res

    def unlink(self):
        if self.filtered(lambda line: line.state != 'pending'):
            self._ems_check_can_decide()
        if not self.env.su:
            self.convalidation_id._ems_check_state(REVIEW_STATES)
        self._ems_restore_attendance()
        pairs, courses = self._ems_grade_keys()
        res = super().unlink()
        self.browse()._ems_sync_grades(pairs, courses)
        return res

    def _ems_check_line_write(self, vals):
        moved = 'convalidation_id' in vals and self.filtered(
            lambda line: line.convalidation_id.id != vals['convalidation_id'])
        if moved or set(vals) - LINE_FIELDS - {'convalidation_id'}:
            raise UserError(_("A subject cannot be moved to another request."))
        if 'subject_id' in vals and self.filtered(
                lambda line: line.state != 'pending' and line.subject_id.id != vals['subject_id']):
            raise UserError(_("A subject already decided cannot be replaced by another one: put it back to pending first."))
        if 'resolution_notes' in vals:
            self.convalidation_id._ems_check_state(REVIEW_STATES)

    def _ems_check_can_decide(self):
        """Convalidating or rejecting a subject is the Head of Studies' call, and only while the
        request is still under their review (pending, or waiting for the Ministry): once
        proposed, the decision is the Director's to issue and then the secretariat's to register.

        sudo bypasses both checks: the request's own actions write the lines that way, after
        checking who is acting on the request as a whole. The group check runs on an empty
        recordset too (a line created already resolved has no record to read yet)."""
        if self.env.su:
            return
        self.env['ems.convalidation']._ems_check_head_of_studies()
        for line in self:
            line.convalidation_id._ems_check_state(REVIEW_STATES)

    # --- actions -------------------------------------------------------------

    def action_open_grant(self):
        """The Head of Studies convalidates the subject: a dialog asks for its grade first."""
        self.ensure_one()
        self._ems_check_can_decide()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Convalidate %s") % self.subject_id.display_name,
            'res_model': 'ems.convalidation.grant_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_line_id': self.id,
                        'default_grade': self.grade,
                        'default_mode': self.grade_type},
        }

    def action_open_reject(self):
        """The Head of Studies refuses the subject: a dialog asks for the reason first."""
        self.ensure_one()
        self._ems_check_can_decide()
        context = {'default_line_id': self.id, 'default_details': self.rejection_reason}
        if self.rejection_reason_id:
            context['default_reason_id'] = self.rejection_reason_id.id
        return {
            'type': 'ir.actions.act_window',
            'name': _("Reject %s") % self.subject_id.display_name,
            'res_model': 'ems.convalidation.reject_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': context,
        }

    def action_grant(self):
        self.write({'state': 'granted'})

    def _ems_grant_em_pending(self, grades):
        """Convalidate the centre part of the subject with the grade of each learning outcome
        ({outcome: grade}), leaving its work placement to be graded (issue #1079). Each outcome's
        weight is frozen with it: the teaching plan may change after the resolution."""
        self.ensure_one()
        self._ems_check_can_decide()
        line = self.sudo()
        line.outcome_ids.unlink()
        line.outcome_ids = [(0, 0, {
            'outcome_id': planned.outcome_id.id,
            'weight': planned.ponderation,
            'grade': grades[planned.outcome_id],
        }) for planned in self._ems_planning().planning_outcome_ids if grades.get(planned.outcome_id)]
        self.write({'state': 'granted', 'grade_type': 'em_pending'})

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_reset(self):
        self.write({'state': 'pending'})

    def _ems_notice_item(self):
        """The subject as the teachers' notice lists it, with how it was convalidated."""
        self.ensure_one()
        subject = self.subject_id.display_name
        if self.grade_type == 'without_grade':
            return self.env._("%(subject)s, convalidated (CV)", subject=subject)
        if self.grade_type == 'fixed_five':
            return self.env._("%(subject)s, convalidated (5)", subject=subject)
        if self.grade_type == 'em_pending':
            return self.env._("%(subject)s, convalidated with the work placement (EM) pending", subject=subject)
        return self.env._("%(subject)s, with a %(grade)s", subject=subject, grade=self.grade)

    def _ems_rejection_text(self):
        """Why the subject is refused, in the current language: the reason followed by the
        details. Empty when nothing explains it."""
        self.ensure_one()
        reason = (self.rejection_reason_id.name or '').strip()
        details = (self.rejection_reason or '').strip()
        if reason and details:
            return f"{reason.rstrip('.')}. {details}"
        return reason or details

    def _ems_resolved_grade(self):
        """The grade the subject reaches the student's grades with: 0 when convalidated without
        a grade, which the grades read as a plain CV, 5 when the 5 is fixed, and the centre part's
        grade when the work placement is pending."""
        self.ensure_one()
        if self.grade_type == 'em_pending':
            return self.centre_grade
        return {'without_grade': 0, 'fixed_five': CONVALIDATED_GRADE}.get(self.grade_type, self.grade)

    # --- grades sync ---------------------------------------------------------

    @api.model
    def _ems_convalidation_line(self, student, subject):
        """The line 'subject' is convalidated through for 'student', or an empty recordset: only
        a granted subject of a completed request counts, since the resolution is not official
        until the secretariat has registered it. sudo: grade lines are created by teachers too,
        who cannot read convalidations."""
        return self.sudo().search([
            ('student_id', '=', student.id),
            ('subject_id', '=', subject.id),
            ('state', '=', 'granted'),
            ('convalidation_id.state', '=', 'completed'),
        ], limit=1)

    @api.model
    def _ems_convalidated_outcomes(self, students):
        """{(student id, subject id): {outcome id, as text: grade}} of the subjects these students have
        convalidated with the work placement pending. One search, in sudo as _ems_convalidation_line."""
        grades = defaultdict(dict)
        for outcome in self.env['ems.convalidation.line.outcome'].sudo().search([
                ('line_id.student_id', 'in', students.ids),
                ('line_id.state', '=', 'granted'),
                ('line_id.convalidation_id.state', '=', 'completed')]):
            grades[(outcome.line_id.student_id.id, outcome.line_id.subject_id.id)][str(outcome.outcome_id.id)] = outcome.grade
        return grades

    @api.model
    def _ems_requested_pairs(self, students, subjects):
        """{(student, subject)} whose convalidation is requested and still to be resolved (issue #1091),
        whatever is decided for the subject meanwhile. Not one asked for a course to come, while
        enrolling: it says nothing about the grades of the one in progress. One search, in sudo as
        _ems_convalidation_line."""
        lines = self.sudo().search([
            ('student_id', 'in', students.ids), ('subject_id', 'in', subjects.ids),
            ('convalidation_id.state', 'not in', CLOSED_STATES),
            ('course_id.start', '<=', self.env.company.current_course_id.start)])
        return {(line.student_id.id, line.subject_id.id) for line in lines}

    @api.model
    def _ems_backfill_requested(self):
        """Block the grades of the requests already under way when issue #1091 is installed."""
        self.sudo().search([('convalidation_id.state', 'not in', CLOSED_STATES)])._ems_sync_grades()

    def _ems_grade_mirror(self):
        """What the student's grades and history copy from the line their subject is convalidated
        through; the empty recordset when it is not."""
        return {
            'is_convalidated': bool(self),
            'convalidation_grade': self._ems_resolved_grade() if self else 0,
            'convalidated_without_em': self.grade_type == 'em_pending',
        }

    @api.model
    def _ems_is_convalidated(self, student, subject):
        """Whether 'subject' is convalidated for 'student'."""
        return bool(self._ems_convalidation_line(student, subject))

    def _ems_grade_keys(self):
        """The (student, subject) pairs and the courses these lines touch, read before a change
        that may make the lines themselves unreadable (an unlink)."""
        return {(line.student_id, line.subject_id) for line in self}, self.mapped('course_id')

    def _ems_sync_grades(self, extra_pairs=(), extra_courses=None):
        """Mirror each affected (student, subject)'s convalidation onto its grades: every live
        grade line, and the subject in the year record of the request's course when that
        history has already been frozen (a resolution can arrive after the year is closed)."""
        pairs, courses = self._ems_grade_keys()
        pairs |= set(extra_pairs)
        courses |= extra_courses or self.env['ems.course']
        GradeLine = self.env['ems.grade_subject_line'].sudo().with_context(ems_convalidation_sync=True)
        SubjectRecord = self.env['ems.student.year_record.subject'].sudo()
        YearRecord = self.env['ems.student.year_record'].sudo()
        requested_pairs = self._ems_requested_pairs(
            self.env['res.partner'].union(*(student for student, __ in pairs)),
            self.env['ems.subject'].union(*(subject for __, subject in pairs)))
        for student, subject in pairs:
            line = self._ems_convalidation_line(student, subject)
            mirror = line._ems_grade_mirror()
            convalidated = mirror['is_convalidated']
            requested = not convalidated and (student.id, subject.id) in requested_pairs
            GradeLine.search([
                ('student_id', '=', student.id), ('grade_subject_id.subject_id', '=', subject.id),
                ('convalidation_requested', '!=', requested),
            ]).write({'convalidation_requested': requested})
            differs = expression.OR([[(field, '!=', value)] for field, value in mirror.items()])
            GradeLine.search(expression.AND([differs, [
                ('student_id', '=', student.id),
                ('grade_subject_id.subject_id', '=', subject.id),
            ]])).write(mirror)
            changed = SubjectRecord.search(expression.AND([differs, [
                ('record_id.student_id', '=', student.id),
                ('record_id.course_id', 'in', courses.ids),
                ('subject_id', '=', subject.id),
            ]]))
            # Revoked on a course still running: the subject was only there because of the
            # convalidation, so it goes (and the record with it once nothing is left).
            dropped = changed.filtered(lambda record: record.record_id.is_provisional and not convalidated)
            if dropped:
                records = dropped.record_id
                dropped.unlink()
                records.filtered(lambda record: not record.subject_record_ids).unlink()
            (changed - dropped)._ems_set_convalidated(line)
            # The convalidation's own course records the subject, whether its history is frozen
            # already (the student was withdrawn before any round was graded) or not generated
            # yet: then a provisional record is opened, so the grade shows in the history - the
            # one place teachers look it up - from the day the request is completed.
            if convalidated:
                year_records = YearRecord.search([('student_id', '=', student.id),
                                                  ('course_id', '=', line.course_id.id)]) \
                    or YearRecord._ems_provisional_record(student, line.course_id, line.convalidation_id.study_id)
                for year_record in year_records:
                    if subject not in year_record.subject_record_ids.subject_id:
                        year_record.subject_record_ids = [
                            (0, 0, SubjectRecord._convalidated_vals(
                                line, year_record.study_id, GradeLine._ems_placement_grade(student, subject)))]

    # --- attendance while the request is open (issue #644) --------------------------------------

    def _ems_staff_notice(self, compose):
        """Queues an informative notice per student of these lines for whoever teaches them the
        lines' subjects (and their tutor): `compose(student, lines)` writes it, the student in the
        recipient's language."""
        for student in self.student_id:
            lines = self.filtered(lambda line, student=student: line.student_id == student)
            student._ems_queue_staff_notice(
                lambda student_env, subjects, lines=lines: compose(
                    student_env, lines.filtered(lambda line: line.subject_id in subjects)),
                subjects=lines.subject_id)

    def _ems_notify_not_attending(self):
        """The applicant won't attend these subjects meanwhile: their teachers and tutor are told,
        in their daily summary, that the student won't be in those roll-calls."""
        lines = self.filtered(lambda line: line.attendance_choice == 'not_attend'
                              and line.student_id.contact_type == 'student')
        lines._ems_staff_notice(lambda student, lines: Markup("<p>{}</p>{}").format(
            student.env._("%(student)s has asked to convalidate these subjects and won't attend them while the request "
                          "is processed: they appear in your roll-calls as not required to attend.",
                          student=student.name),
            self.env['ems.base'].build_html_list(lines.subject_id.with_env(student.env).mapped('display_name'))))

    def _ems_restore_attendance(self):
        """These subjects won't be convalidated (refused, request cancelled, subject removed from
        it): the sessions the student was taken off for them become absences, without notifying the
        family, and their teachers and tutor are told."""
        lines = self.filtered(lambda line: line.attendance_choice == 'not_attend')
        for student in lines.student_id:
            student.sudo()._ems_restore_not_expected_lines([
                ('convalidation_line_id', 'in', lines.filtered(lambda line, student=student: line.student_id == student).ids)])
        # An applicant has no roll-call yet: nobody to tell.
        lines.filtered(lambda line: line.student_id.contact_type == 'student')._ems_staff_notice(
            lambda student, lines: Markup("<p>{}</p>{}").format(
                student.env._("%(student)s's request no longer covers these subjects (refused or cancelled): they appear "
                              "in your roll-calls again, and the sessions they were not required to attend count as "
                              "absences.", student=student.name),
                self.env['ems.base'].build_html_list(lines.subject_id.with_env(student.env).mapped('display_name'))))


class EmsConvalidationLineOutcome(models.Model):
    """Read-only for everybody: ems.convalidation.line._ems_grant_em_pending() writes it."""
    _name = 'ems.convalidation.line.outcome'
    _description = "Convalidation request line: the grade of one learning outcome, with the work placement pending."
    _order = 'outcome_id'
    _sql_constraints = [
        ('unique_outcome_per_line', 'unique (line_id, outcome_id)',
         'A learning outcome is only graded once per convalidated subject.'),
        ('grade_range', f'CHECK (grade BETWEEN {CONVALIDATED_GRADE} AND 10)',
         'The grade of a convalidated learning outcome must be between 5 and 10.'),
    ]

    line_id = fields.Many2one(string="Subject", comodel_name='ems.convalidation.line', required=True,
                              ondelete='cascade', index=True)
    outcome_id = fields.Many2one(string="Learning outcome", comodel_name='ems.outcome', required=True,
                                 ondelete='restrict')
    grade = fields.Integer(string="Grade", required=True)
    weight = fields.Float(string="Weight (%)", help="The outcome's weight in the teaching plan when it was decided.")

    @api.depends('outcome_id')
    def _compute_display_name(self):
        for line_outcome in self:
            line_outcome.display_name = line_outcome.outcome_id.display_name or ""


class EmsConvalidationAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None):
        """Issue #864: the resolution document exists from the proposal on, before it is official,
        and hangs from a request the tutor of the student may read. Odoo reads an attachment by
        searching for it, so whoever cannot see the decisions never gets it back until the request
        is completed or rejected."""
        Convalidation = self.env['ems.convalidation']
        if not (self.env.su or Convalidation._ems_user_sees_decisions()):
            # A subquery, not a filter on the result: no extra round trip on every attachment
            # search, and a page (limit/offset) never comes back short.
            pending = Convalidation.sudo()._search(
                [('state', 'not in', OFFICIAL_STATES), ('resolution_pdf_id', '!=', False)])
            domain = expression.AND([domain, [
                ('id', 'not in', pending.subselect(SQL.identifier(pending.table, 'resolution_pdf_id')))]])
        return super()._search(domain, offset, limit, order)


class EmsConvalidationAttendancePartner(models.Model):
    """Issue #644: a subject the student asked to convalidate and chose not to attend meanwhile
    leaves them off its roll-calls while the request is open."""
    _inherit = 'res.partner'

    @api.model
    def _ems_not_expected_reasons(self, students, subject, start):
        reasons = super()._ems_not_expected_reasons(students, subject, start)
        pending = students.filtered(lambda student: student.id not in reasons)
        if not pending or not subject:
            return reasons
        lines = self.env['ems.convalidation.line'].sudo().search([
            ('student_id', 'in', pending.ids), ('subject_id', '=', subject.id),
            ('attendance_choice', '=', 'not_attend'),
            ('convalidation_id.state', 'not in', CLOSED_STATES),
            ('convalidation_id.create_date', '<=', start),
        ])
        for line in lines:
            reasons[line.student_id.id] = {
                'active': False, 'not_expected_reason': 'convalidation', 'convalidation_line_id': line.id}
        return reasons

    @api.depends('withdrawal_expected', 'enrollment_ids.subject_id')
    def _compute_not_expected_schedule(self):
        super()._compute_not_expected_schedule()
        open_lines = self.env['ems.convalidation.line'].sudo().search([
            ('student_id', 'in', self.filtered(lambda partner: not partner.withdrawal_expected).ids),
            ('attendance_choice', '=', 'not_attend'),
            ('convalidation_id.state', 'not in', CLOSED_STATES),
        ])
        for partner in self:
            subjects = open_lines.filtered(lambda line, partner=partner: line.student_id == partner).subject_id
            if subjects and not partner.withdrawal_expected:
                partner.not_expected_subject_ids = subjects
                partner.not_expected_legend = _("Convalidation in process: not required to attend while it is resolved.")


class EmsConvalidationAttendanceLine(models.Model):
    _inherit = 'ems.attendance_session_line'

    not_expected_reason = fields.Selection(selection_add=[('convalidation', 'Convalidation in process')],
                                           ondelete={'convalidation': 'set null'})
    # The request line the student was taken off the roll-call for, so refusing that subject only
    # restores its own sessions.
    convalidation_line_id = fields.Many2one(string="Convalidation request subject", comodel_name='ems.convalidation.line',
                                            ondelete='set null', index='btree_not_null', copy=False)
