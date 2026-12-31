# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, email_normalize, format_date
from odoo.osv import expression
from ..shared import base
from .coming_of_age import ADULT_AGE
from .google_workspace_integration import EX_STUDENT_TYPES
from .portal import STUDENT_LIKE_TYPES
import re
from dateutil.relativedelta import relativedelta
from markupsafe import Markup

# The only fields guidance (Orientació) may write on a student or applicant it could not edit
# otherwise - see rule_contact_orientation_special_needs and _ems_check_orientation_write() (issue #465).
ORIENTATION_WRITABLE_FIELDS = {'special_needs', 'stored_special_needs'}
# Who sees a student's sensitive details whoever their tutor is (issue #544); everybody else, only
# those of the students in their own tutor scope - see _ems_sees_student_detail().
SPECIAL_NEEDS_GROUPS = ('ems.group_academic_admin', 'ems.group_secretary', 'ems.group_head_of_studies',
                        'ems.group_orientation')
BENEFITS_GROUPS = ('ems.group_academic_admin', 'ems.group_secretary', 'ems.group_head_of_studies',
                   'ems.group_student_data_reader')
DOCUMENTS_GROUPS = ('ems.group_academic_admin', 'ems.group_secretary', 'ems.group_tac')
SPECIAL_NEEDS_TYPES = [('nee_a', 'NEE-A'), ('nee_b', 'NEE-B')]
BENEFIT_STATUSES = [('none', 'None'), ('bonification', 'Bonification'), ('exemption', 'Exemption')]
# Stored, but always calculated by EMS: a value sent by the client is ignored.
STORED_CALCULATED_FIELDS = ('tutor_id', 'stored_benefit_status')
# Read and write every student's private notes (issue #511); the student's tutor and the chiefs
# above them do too, through hr.employee.tutor_scope_user_ids - see _ems_can_access_private_notes().
PRIVATE_NOTES_GROUPS = ('ems.group_academic_admin', 'ems.group_orientation', 'ems.group_coexistence')

# Contact types whose 'email' is a personal address, so it can never be a corporate one (issue
# #514). Staff work contacts (no contact_type) are left out: their email IS the corporate account.
PERSONAL_EMAIL_CONTACT_TYPES = ('student', 'family', 'applicant', 'alumni', 'withdrawal', 'expelled')
# Enrollments that still count: anything but cancelled.
LIVE_ENROLLMENT_STATES = ['draft', 'sent', 'sale']


class EmsStudentBenefit(models.Model):
    _name = 'ems.student.benefit'
    _description = 'Student Benefits and Exemptions'
    _order = 'student_id, benefit_type'

    student_id = fields.Many2one('res.partner', string="Student", required=True, ondelete='cascade')
    
    benefit_type = fields.Selection([
        # Bonificaciones
        ('large_family_gen', 'Large Family (General)'),
        ('single_parent_gen', 'Single Parent (General)'),
        ('scholarship', 'Ministry Scholarship'),
        # Exenciones
        ('large_family_spec', 'Large Family (Special)'),
        ('single_parent_spec', 'Single Parent (Special)'),
        ('disability', 'Disability (>33%)'),
        ('other', 'Other Exemption')
    ], string="Type", required=True)
    
    category = fields.Selection([
        ('bonification', 'Bonification (Partial)'),
        ('exemption', 'Exemption (Total)')
    ], string="Category", compute="_compute_category", store=True)

    document = fields.Binary(string="Document", required=True)
    document_name = fields.Char(string="File Name")
    renewal_date = fields.Date(string="Renewal/Review Date")
    notes = fields.Char(string="Notes")

    @api.depends('benefit_type')
    def _compute_category(self):
        for benefit in self:
            if not benefit.benefit_type:
                # If no type is selected, there is no Bonification or Exemption.
                benefit.category = False
            elif benefit.benefit_type in ['large_family_gen', 'single_parent_gen', 'scholarship']:
                benefit.category = 'bonification'
            else:
                benefit.category = 'exemption'

    @api.onchange('benefit_type')
    def _onchange_benefit_type(self):
        if self.benefit_type:
            today = self.env['ems.datetime_utils'].get_local_today()
            
            # Scholarship case: 9 months
            if self.benefit_type == 'scholarship':
                self.renewal_date = today + relativedelta(months=9)
            # Other cases: 2 years
            else:
                self.renewal_date = today + relativedelta(years=2)

    # Searching students by whether they have benefits, or by given ones (benefit_ids '=', '!=' or
    # 'in'), makes Odoo query this table past its record rules, whatever the model the search starts
    # from, which would tell any teacher who has them (issue #544). These two are what it calls.
    def _where_calc(self, domain, active_test=True):
        query = super()._where_calc(domain, active_test)
        if self.env.su or self.has_access('read'):
            self._apply_ir_rules(query, 'read')
        else:
            query.add_where(SQL('FALSE'))
        return query

    def _as_query(self, ordered=True):
        records = self if self.env.su else self._filtered_access('read')
        return super(EmsStudentBenefit, records)._as_query(ordered)


# Every contact_type of a student's lifecycle. A contact of any of them is identified by its
# Student ID (IDALU), which must be unique (issue #460).
STUDENT_LIFECYCLE_TYPES = ('student', 'applicant', 'alumni', 'withdrawal', 'expelled')
# Contacts whose name is a person's, given capital initials when typed all in capitals or all in
# lower case (issue #472): students and families. Providers and staff are left as they are.
PERSON_NAME_CONTACT_TYPES = STUDENT_LIFECYCLE_TYPES + ('family',)
PERSON_NAME_FIELDS = ('name', 'firstname', 'lastname')
# Partial unique index on res_partner.record_number (issue #1004), built in ResPartner.init().
RECORD_NUMBER_INDEX = 'res_partner_record_number_unique'
# Words kept in lower case inside a name ("de la Fuente", "Puig i Cadafalch"), unless they start it.
# Not "el": here it mostly starts an Arabic surname ("El Maazouzi"), which keeps its capital.
NAME_PARTICLES = frozenset({'de', 'del', 'la', 'las', 'les', 'los', 'i', 'y', 'da', 'das', 'do', 'dos',
                            'di', 'du', 'van', 'von', 'der'})

class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner', 'ems.quality.can.edit'] # NOTE: unable to inherit also from ems.base, I got an error like 'TypeError: Many2many fields ResPartner.channel_ids and res.partner.channel_ids use the same table and columns'.
    # Database backstop for _ems_check_student_id_available() (issue #460). NULLs never
    # collide, so contacts without an IDALU (families, providers, legacy students) are fine.
    _sql_constraints = [
        ('student_id_unique', 'UNIQUE(student_id)',
         "This Student ID (IDALU) already belongs to another contact."),
    ]
            
    # view-oriented fields:
    # level_id and study_id are used for form view purposes (linked dropdowns: level > study > group) and will be computed on save.
    level_id = fields.Many2one(string='Level', comodel_name='ems.level')    
    study_id = fields.Many2one(string='Studies', comodel_name='ems.study') 
    # The student's tutor: the tutor of their tutorship group (issue #807), the one every tutor
    # rule, check and notice goes by. readonly=True (bug found 2026-09-06): without it Odoo builds a
    # write-through inverse, and editing it from a student's form reassigned the WHOLE group's
    # tutor. To change a tutor, edit it on the ems.group record. Stored, so the ~40 record rules
    # matching on 'tutor_id.tutor_scope_user_ids' resolve it without joining the groups.
    tutor_id = fields.Many2one(string='Tutor', related="tutorship_group_id.tutor_id", readonly=True, store=True,
                               index=True)

    # model-data fields:
    main_group_id = fields.Many2one(string='Main Group', comodel_name='ems.group')
    # Tutorship transfer (issue #807): a student who drops every subject of their group (a 2nd-year
    # student left with the 1st-year subjects they failed) stays in it in Esfer@, but is followed by
    # the tutor of the group they now attend. main_group_id stays the official (Esfer@) group, which
    # the enrollment, the grades, the year record and the schedule declaration go by; everything a
    # tutor does follows the transferred group's tutor instead.
    transferred_group_id = fields.Many2one(
        string='Tutorship transferred to', comodel_name='ems.group', index='btree_not_null',
        domain="[('group_type', '=', 'main'), ('id', '!=', main_group_id), ('study_id', '=', study_id)]",
        help="The group whose tutor follows this student (attendance, family, notices), when it isn't "
             "their main group: the main group and its tutor remain the official ones (Esfer@, grades).")
    tutorship_group_id = fields.Many2one(
        string='Tutorship group', comodel_name='ems.group', compute='_compute_tutorship_group_id',
        store=True, index='btree_not_null')
    official_tutor_id = fields.Many2one(string='Official tutor (Esfer@)', related='main_group_id.tutor_id',
                                        help="The main group's tutor, the one in Esfer@.")
    can_transfer_tutorship = fields.Boolean(string='Can transfer the tutorship',
                                            compute='_compute_can_transfer_tutorship')
    # Domain helper for main_group_id on the form - see _compute_allowed_main_group_ids.
    allowed_main_group_ids = fields.Many2many(string='Allowed main groups', comodel_name='ems.group',
                                              compute='_compute_allowed_main_group_ids')
    enrollment_ids = fields.One2many(string='Enrollment', comodel_name='ems.enrollment', inverse_name='student_id')
    strike_ids = fields.One2many(string='Strikes', comodel_name='ems.strike', inverse_name='student_id')
    strike_count = fields.Integer(string='Strike count', compute='_compute_strike_count')
    convalidation_count = fields.Integer(string='Convalidation count', compute='_compute_convalidation_count')
    # Study granted at pre-enrollment (GEDAC), for a student the centre already has:
    # the internal continuer changing studies next course (ESO4 -> SMX1). Only active
    # students use it -- an applicant's destination already lives in study_id, which is
    # free because it has no current study. Always read it via _ems_destination_study().
    preinscription_study_id = fields.Many2one(
        comodel_name='ems.study', string='Preinscription study',
        help="Study granted by the preinscription (GEDAC) for the next course. Only set "
             "on students already enrolled in another study; an applicant keeps its "
             "granted study in the study field.")
    # Shift granted at pre-enrollment (GEDAC/preinscription), stored on the applicant
    # who still has no group to derive it from. Consumed by the enrollment proposal to
    # pre-fill the enrollment shift and pick the destination group.
    preinscription_shift = fields.Selection(
        selection=[('morning', 'Morning'), ('afternoon', 'Afternoon')],
        string='Preinscription shift',
        help="Shift granted to the applicant at pre-enrollment (before having a group).")
    # Course the applicant is admitted into, from the preinscription. Lets the
    # enrollment proposal preselect the right-course template (some applicants join
    # directly beyond 1st course) and lets the intake list group by course. Covers
    # up to 4th course (ESO); FP/BTX only use 1st-2nd.
    preinscription_course = fields.Selection(
        selection=[('1', '1r'), ('2', '2n'), ('3', '3r'), ('4', '4t')],
        string='Preinscription course',
        help="Course granted to the applicant at pre-enrollment (1st to 4th).")
    # Specific educational support needs typology, as reported by the preinscription ("Tipus
    # alumne"). Sensitive data, never rendered on the portal. Empty = ordinary. An ORM `groups`
    # can't tell a tutor's own students from the rest, so the value is stored in a field only the
    # centre-wide readers have (the one to sort and group by, and the one the server's own code
    # uses), and `special_needs` gives each user what they may see of it: the type for the
    # student's tutor scope and those readers, nothing for anybody else (issue #544).
    stored_special_needs = fields.Selection(
        selection=SPECIAL_NEEDS_TYPES, string='Specific educational support needs (all students)',
        groups=','.join(SPECIAL_NEEDS_GROUPS))
    special_needs = fields.Selection(
        selection=SPECIAL_NEEDS_TYPES,
        string='Specific educational support needs',
        compute='_compute_special_needs', inverse='_inverse_special_needs', search='_search_special_needs',
        compute_sudo=True, groups=','.join(('ems.group_tutor',) + SPECIAL_NEEDS_GROUPS),
        help="Specific educational support needs typology from the preinscription: type A "
             "(disability, ASD, serious behavioural/developmental/mental disorders); "
             "type B (specially disadvantaged socio-economic or socio-cultural "
             "situation). Leave empty for ordinary students.")
    # All a teacher gets of a student outside their tutor scope: whether there are any, not which.
    has_special_needs = fields.Boolean(
        string='Has specific educational support needs', compute='_compute_has_special_needs', compute_sudo=True,
        groups='ems.group_teacher,ems.group_secretary')
    can_see_special_needs = fields.Boolean(
        string='Can see the type of support needs', compute='_compute_can_see_special_needs')
    # Contact lifecycle: applicant -> student -> alumni (graduated at least once)
    #                                         \-> withdrawal (never graduated)
    #                                         \-> expelled (permanently expelled).
    # The ~25 domains filtering by contact_type == 'student' exclude applicant,
    # alumni, withdrawal and expelled automatically (no changes needed elsewhere).
    contact_type = fields.Selection(string='Contact Type', selection=[
        ('provider', 'Provider'),
        # Issue #835: a company that takes students for their workplace training (FCT). Its own
        # type, not a provider: the centre buys from providers, and the two lists never mix.
        ('company', 'Collaborating company'),
        ('student', 'Student'),
        ('family', 'Family'),
        ('applicant', 'Applicant'),
        ('alumni', 'Alumni'),
        ('withdrawal', 'Withdrawal'),
        ('expelled', 'Expelled'),
    ])
    # Permanent graduation mark: set to True when the graduation is registered and
    # never reset to False. It is the key that decides alumni vs withdrawal in
    # _ems_convert_to_ex_student() (an explicit 'expulsion' kind overrides both).
    has_graduated = fields.Boolean(string="Has graduated", default=False)
    # Exit metadata (written by the graduation/withdrawal wizards).
    exit_type = fields.Selection([
        ('graduation', 'Graduation'),
        ('withdrawal', 'Withdrawal'),
        ('expulsion', 'Expulsion'),
    ], string="Exit type")
    # A withdrawal's mode (issue #726): ex officio only when processed from its case file. Empty
    # for the withdrawals registered before it existed.
    withdrawal_mode = fields.Selection(string="Withdrawal mode", selection=[
        ('voluntary', 'Voluntary'), ('ex_officio', 'Ex officio')])
    exit_course_id = fields.Many2one('ems.course', string="Exit course")
    exit_date = fields.Date(string="Exit date")
    exit_reason = fields.Text(string="Exit reason")
    # Academic history: one frozen record per course (see models/grades/year_record.py).
    year_record_ids = fields.One2many(string="Academic history",
                                      comodel_name='ems.student.year_record',
                                      inverse_name='student_id')
    # Academic history under a previous curriculum, imported from its document (issue #672).
    previous_curriculum_record_ids = fields.One2many(
        string="Previous curricula", comodel_name='ems.student.previous_curriculum_record',
        inverse_name='student_id')
    # Both of them in one list, the "Academic history" the student form shows (issue #672).
    history_line_ids = fields.One2many(string="Whole academic history", comodel_name='ems.student.history_line',
                                       inverse_name='student_id')
    # Derived transition state (not stored). Consumed by the "no destination" report.
    transition_status = fields.Selection([
        ('enrolled', 'Enrolled next course'),
        ('unplaced', 'Enrolled without group'),
        ('graduated', 'Graduated'),
        ('former', 'Former student'),
        ('missing', 'No destination'),
    ], string="Transition status", compute='_compute_transition_status',
        search='_search_transition_status', store=False)
    # Backs the "My students" search facet the Students action applies by default (issue #421).
    # Never rendered as a field in any view - it exists so the facet has something to search on.
    is_my_student = fields.Boolean(string="Taught by me", compute='_compute_is_my_student',
        search='_search_is_my_student', store=False)
    # Feeds the shared 'ems_archived_reason_ribbon' field widget (form + kanban, same widget
    # used by hr.employee's departure_reason_id - see static/src/js/backend/
    # archived_reason_ribbon_field.js). Empty/False when there's nothing specific to show
    # (not archived, or archived with no specific lifecycle reason - family/provider/applicant).
    archived_reason_label = fields.Char(string="Archived reason", compute='_compute_archived_reason')
    archived_reason_color = fields.Char(string="Archived reason color", compute='_compute_archived_reason')
    family_relation = fields.Char(string="Family relation")
    document_id = fields.Char(string="Document ID")
    # Issue #1005: the NIE of a student or family contact who later got a DNI, kept by write()
    # (_ems_previous_documents_to_keep) so they're still found and recognised by it.
    previous_document_id = fields.Char(
        string="Previous DNI/NIE", copy=False,
        help="The identity document this person had before the current one, e.g. the NIE of someone "
             "who later got a DNI. Filled in by itself the first time a NIE is replaced by a DNI.")
    passport_id = fields.Char(string="Passport")
    student_email = fields.Char(string="Student email")
    # Set by the form's own save (static/src/js/backend/form_controller_custom.js) after the user
    # answered the "update the portal access?" dialog of a main email change (issue #842); never
    # stored, write() consumes it. Without it (imports, other code) an active access still moves
    # to the new email by itself.
    portal_email_decision = fields.Selection(
        [('apply', 'Update the portal access'), ('keep', "Don't change the portal access")],
        string="Portal access decision", store=False)

    @api.constrains('email', 'student_email')
    def _check_email_format(self):
        for partner in self:
            if partner.email and not email_normalize(partner.email):
                raise ValidationError(_("%(email)s is not a valid email address.", email=partner.email))
            if partner.student_email and not email_normalize(partner.student_email):
                raise ValidationError(_("%(email)s is not a valid student email address.", email=partner.student_email))

    @api.constrains('email')
    def _check_email_not_corporate(self):
        # Only on 'email' itself, not 'contact_type': a legacy corporate address must not block
        # a type change (applicant -> student, graduation...) that doesn't touch the email.
        for partner in self.filtered(lambda p: p.contact_type in PERSONAL_EMAIL_CONTACT_TYPES):
            (partner.company_id or self.env.company)._ems_check_personal_email(partner.email)

    def _check_email_not_shared_with_family(self):
        """A student's personal email can never be a family contact's (issue #842): each of them
        gets a portal login of their own, and a login is unique. Called by write() only for the
        partners whose email really changes: a constraint would also fire when something
        rewrites the same value (the portal grant does), which would block a legacy shared pair
        the student form already warns about."""
        candidates = self.filtered(lambda p: p.email_normalized and (
            p.contact_type in STUDENT_LIKE_TYPES or p.contact_type == 'family'))
        if not candidates:
            return
        related = self.env['res.partner.relation.all'].sudo().search([
            ('this_partner_id', 'in', candidates.ids),
            ('other_partner_id.email_normalized', 'in', candidates.mapped('email_normalized')),
        ])
        for relation in related:
            partner, other = relation.this_partner_id, relation.other_partner_id
            if partner._ems_is_family_email_clash(other):
                raise ValidationError(_(
                    "%(email)s is already the email of %(other)s, linked to %(partner)s: a student "
                    "and their family must have different emails (each gets a portal login of "
                    "their own).", email=partner.email, other=other.name, partner=partner.name))

    student_id = fields.Char(string="Student ID", copy=False)
    # Issue #1004: the correlative number the centre has given each new student since it opened
    # (número d'expedient). Filled in by the secretariat for now; 0 means not assigned yet.
    record_number = fields.Integer(
        string="Record number", copy=False,
        help="The centre's correlative number, given to each new student since the centre opened.")
    medical_id = fields.Char(string="Medical ID")
    nuss = fields.Char(string="NUSS")

    @api.depends('main_group_id', 'transferred_group_id')
    def _compute_tutorship_group_id(self):
        for partner in self:
            partner.tutorship_group_id = partner.transferred_group_id or partner.main_group_id

    @api.depends_context('uid')
    def _compute_can_transfer_tutorship(self):
        can_transfer = self._ems_user_can_transfer_tutorship()
        for partner in self:
            partner.can_transfer_tutorship = can_transfer

    @api.model
    def _ems_user_can_transfer_tutorship(self):
        """The secretary's office and Heads of Studies (Director included), with the academic
        administrator above everyone. A system administrator without it edits no student (record
        rules), so they aren't offered this either - the same criterion as editing enrollments."""
        return (base.EmsBase.get_user_is_admin(self) or base.EmsBase.get_user_is_secretary(self)
                or base.EmsBase.get_user_is_head_of_studies(self))

    @api.constrains('transferred_group_id', 'main_group_id')
    def _check_transferred_group(self):
        for partner in self.filtered('transferred_group_id'):
            if partner.transferred_group_id == partner.main_group_id:
                raise ValidationError(_("The tutorship can only be transferred to a group other than the main one."))
            if partner.transferred_group_id.group_type != 'main':
                raise ValidationError(_("The tutorship can only be transferred to a main group."))
            if partner.main_group_id and partner.transferred_group_id.study_id != partner.main_group_id.study_id:
                raise ValidationError(_("The tutorship can only be transferred to a group of the student's own study."))

    def _ems_end_stale_tutorship_transfers(self, values):
        """Ends the tutorship transfer of the students whose new main group (values['main_group_id'],
        as write() is about to store it) no longer fits it: none at all (a withdrawal), the transferred
        group itself, or a group of another study. Before the write, so _check_transferred_group never
        sees the stale pair."""
        if 'main_group_id' not in values or 'transferred_group_id' in values:
            return
        new_group = self.env['ems.group'].browse(values['main_group_id'] or [])
        ending = self.filtered(lambda partner: partner.transferred_group_id and (
            not new_group or partner.transferred_group_id == new_group
            or partner.transferred_group_id.study_id != new_group.study_id))
        if ending:
            # sudo: a consequence of the group change, which a tutor may make (issue #534).
            ending.sudo().write({'transferred_group_id': False})

    @api.constrains('nuss')
    def _check_nuss(self):
        for partner in self:
            if partner.nuss and not re.fullmatch(r'\d{12}', partner.nuss):
                raise ValidationError(_("The NUSS must be exactly 12 numeric digits."))
    birth_date = fields.Date(string="Birth Date")
    birth_country_id = fields.Many2one(string="Birth Country", comodel_name='res.country')
    citizenship_id =  fields.Many2one(string="Citizenship", comodel_name='res.country')
    auth_image = fields.Boolean(string="Image Rights", compute="_compute_auth_booleans", store=True)
    auth_trip  = fields.Boolean(string="Scholar Trips", compute="_compute_auth_booleans", store=True)
    auth_healt = fields.Boolean(string="Health Data", compute="_compute_auth_booleans", store=True)
    auth_share = fields.Boolean(string="Share with family", compute="_compute_auth_booleans", store=True, help="If marked, the student (even if adult) allows to share its educational information with its family.")
    # Read with is_adult by can_leave_centre (student_card.py), which the student card prints.
    auth_leave = fields.Boolean(string="Leave the Centre", compute="_compute_auth_booleans", store=True, help="The family authorizes the student to leave the centre.")
    # Issue #463: the family (or the adult student) certifies that the student does not bring a phone, so
    # there is nothing to store in the phone closet (ems.student_phone_check).
    auth_phone = fields.Boolean(string="Does not bring a phone", compute="_compute_auth_booleans", store=True, help="The family certifies that the student does not bring a phone to the centre.")
    
    car_plate = fields.Char(string="Car Plate")
    is_adult = fields.Boolean(string="Adult", compute="_compute_is_adult", store=False)
    wpi_enrolled = fields.Boolean(string="WPI enrolled")

    document_ids = fields.One2many('ems.student.document', 'partner_id', string='Documents')
    # Shows the Secretary tab's Documentation section only to whoever the ems.student.document rules
    # let read something of this student - admin/secretary (all), TAC (credentials), the student's
    # tutor scope (credentials) - so nobody else gets an empty list that looks as if there were none.
    can_see_documents = fields.Boolean(string='Can see documents', compute='_compute_can_see_documents')
    # Adding a document there is for whoever may create one (secretary's office, academic
    # administration; issue #717): Odoo doesn't drop an embedded list's "Add a line" by access rights.
    can_add_documents = fields.Boolean(string='Can add documents', compute='_compute_can_see_documents')
    # Same for the Bonifications & Exemptions section: mirrors the ems.student.benefit record rules
    # (security/rules/contacts.xml) - admin, secretary, Head of Studies, guidance, coexistence, and
    # the student's tutor scope.
    can_see_benefits = fields.Boolean(string='Can see benefits', compute='_compute_can_see_benefits')
    # Which of the form's Actions dropdown entries apply to this student for the current user, with
    # the same rule each assistant applies on its own (it drops someone else's student anyway, so
    # offering the entry there only opened an assistant with nothing to do). Portal access: the
    # portal wizard's _user_can_manage (admin, secretary, tutor scope); authorizations and contact
    # data requests: ems.student.scope.mixin's _scope_acts_on_student (also Head of Studies).
    can_manage_portal_access = fields.Boolean(
        string='Can manage portal access', compute='_compute_student_action_rights')
    can_send_student_requests = fields.Boolean(
        string='Can send authorizations and data requests', compute='_compute_student_action_rights')
    # "Undo withdrawal" entry of the same dropdown (issue #592); action_undo_withdrawal()
    # re-checks the same rule server-side.
    can_undo_withdrawal = fields.Boolean(
        string='Can undo withdrawal', compute='_compute_can_undo_withdrawal')

    selected_student_id = fields.Many2one(
        'res.partner',
        string='Selected student (portal)',
        domain=[('contact_type', '=', 'student')],
        ondelete='set null',
    )

    # Fields to store student Benefits:
    benefit_ids = fields.One2many(string='Benefits & Exemptions', comodel_name='ems.student.benefit', inverse_name='student_id')
    # Family economic data: stored for the centre-wide readers and the server's own code (enrollment
    # prices), while `benefit_status` is empty for whoever can't see this student's benefits (same
    # split as the specific educational support needs above, issue #544).
    stored_benefit_status = fields.Selection(
        BENEFIT_STATUSES, string="Benefits (all students)", compute="_compute_stored_benefit_status", store=True,
        groups=','.join(BENEFITS_GROUPS))
    benefit_status = fields.Selection(
        BENEFIT_STATUSES, string="Benefits", compute='_compute_benefit_status', search='_search_benefit_status',
        compute_sudo=True, groups=','.join(('ems.group_tutor',) + BENEFITS_GROUPS))

    # The real relation, now that ems.authorization is anchored on the student rather than
    # on the enrollment (issue #443) - it is what the two computes below hang their
    # @api.depends on, and it spans every academic year.
    ems_authorization_all_ids = fields.One2many(
        'ems.authorization', 'partner_id', string='All Authorizations',
    )
    ems_authorization_ids = fields.Many2many(
        'ems.authorization',
        compute='_compute_ems_authorization_ids',
        string='Authorizations'
    )

    ems_current_enrollment_id = fields.Many2one(
        'sale.order',
        string='Current Enrollment',
        compute='_compute_current_enrollment',
        store=False,
        search='_search_current_enrollment',
    )
    ems_enrollment_state = fields.Selection(related='ems_current_enrollment_id.state', store=False, string='Enrollment State')
    # Any enrollment still alive (draft, sent or confirmed), whatever its course: what tells
    # apart the applicants who never got an offer (Pre-inscripció's "Without enrollment" filter).
    ems_has_enrollment = fields.Boolean(string='Has enrollment', compute='_compute_ems_has_enrollment',
                                        search='_search_ems_has_enrollment')

    # NOTE: this field is computed when loaded within a form or list
    read_only_user = fields.Boolean(default=lambda self:self._get_read_only_user(), store=False)
    is_tutor_readonly = fields.Boolean(default=lambda self:self._get_is_tutor_readonly(), store=False)
    # Drives the Studies tab's "saving will move this student's enrollments" warning
    # (issue #395) - unlike the two booleans above, this one must react live to an
    # on-screen, not-yet-saved edit of main_group_id, so it needs a real compute/depends,
    # not the default()-only idiom (which only ever evaluates once, at load time).
    main_group_pending_change = fields.Boolean(compute='_compute_main_group_pending_change', store=False)

    # Public notes (teachers), issue #511: the native field, restricted to internal users - a
    # portal student or family can read their own partner record, and the form's own note under
    # the tab promises them these notes are never visible to them.
    comment = fields.Html(groups='base.group_user')

    # Private notes (tutoring), issue #511: stored in ems.student.private_note, which only the
    # academic admin can reach directly. Unlike the public notes (comment, read by every teacher),
    # this field is empty for anyone _ems_can_access_private_notes() rejects, and writing it is
    # handled by create()/write() themselves (_ems_store_private_notes) - not an inverse - so
    # guidance and coexistence can write it on students whose partner record they cannot write.
    private_notes = fields.Html(
        string='Private notes (tutoring)', compute='_compute_private_notes', readonly=False, store=False)
    can_access_private_notes = fields.Boolean(
        string='Can access private notes', compute='_compute_private_notes', store=False)

    def _ems_enrollment_in_force(self):
        """The student's enrollment that governs what may be done with them now.

        What rules an authorization is the year being TAUGHT, not the one being
        enrolled into, so the running course comes first. The fallback exists for the
        one window where that yields nothing: between transitioning a study and the
        global flip, the student has already been moved into the incoming course and
        holds no enrollment for the outgoing one — which is exactly what left 122 of
        122 SMX students showing every signed authorization as unsigned.

        Preferring the enrollment-default course instead would break later on: once
        27-28 is opened for enrolment halfway through 26-27, the flags would start
        reading a draft enrollment nobody has signed yet and fall back to false in
        the middle of the school year.

        Shared with ems_current_enrollment_id so the two cannot drift apart, which is
        how the discrepancy arose in the first place.
        """
        self.ensure_one()
        Course = self.env['ems.course']
        running = Course.search([('is_current', '=', True)], limit=1)
        orders = self.sale_order_ids.filtered(
            lambda order: order.state in LIVE_ENROLLMENT_STATES)
        in_force = orders.filtered(lambda order: order.ems_course_id == running)
        if in_force:
            return in_force[0]
        enrolling = Course.search([('is_enrollment_default', '=', True)], limit=1)
        return orders.filtered(lambda order: order.ems_course_id == enrolling)[:1]

    def _ems_running_course(self):
        """The centre's academic year right now: the one being taught, falling back to the
        one being enrolled into. Model-level - the same answer for everybody - so it is
        callable on an empty recordset (ems.authorization.send.wizard's default course).
        """
        Course = self.env['ems.course']
        return (Course.search([('is_current', '=', True)], limit=1)
                or Course.search([('is_enrollment_default', '=', True)], limit=1))

    def _ems_course_in_force(self):
        """The academic year that governs what may be done with THIS student now.

        Per student, not per centre, and that distinction is the whole point: during the
        summer a student's enrollment is already the incoming course while the running one
        is still the outgoing one, so keying on the centre's running course alone left every
        signed authorization invisible - 122 of 122 SMX students after the first real
        transition. _ems_enrollment_in_force() already encodes that rule; this reads the
        course off it and only falls back to the centre's own when the student holds no
        enrollment at all, which is how a student who only ever received authorizations sent
        during the course still resolves to something.

        Shared by the authorization flags, the Secretary tab's list and
        ems.authorization.send.wizard so the three cannot drift apart.
        """
        self.ensure_one()
        return self._ems_enrollment_in_force().ems_course_id or self._ems_running_course()

    def _ems_level_study_in_force(self):
        """(level, study) this student is attending right now.

        From the enrollment in force when there is one - it is the authoritative statement
        of what the student signed up for - and from the main group otherwise, which is what
        a student still has between the course transition and the global flip. Feeds
        ems.authorization.template._matches_scope() from the student side, the same predicate
        the enrollment side already uses.
        """
        self.ensure_one()
        enrollment = self._ems_enrollment_in_force()
        if enrollment:
            return enrollment.ems_level_id, enrollment.ems_study_id
        group = self.main_group_id
        return group.level_id, group.study_id

    @api.depends(
    'sale_order_ids.ems_course_id',
    'sale_order_ids.state',
    'ems_authorization_all_ids.status',
    'ems_authorization_all_ids.course_id',
    'ems_authorization_all_ids.template_id.auth_type',
    )
    def _compute_auth_booleans(self):
        """Read from the student's own authorizations rather than from the enrollment's:
        one accepted mid-year (issue #443) counts exactly as much as one accepted at
        enrollment time, and before this it could not be seen at all.

        Still scoped to the course in force - these flags answer "may we do this with this
        student now", which is a per-year statement.

        Note the depends does not cover the course flip itself (nothing here watches
        ems.course.is_current), exactly as before this change: tests/test_contact.py
        invalidates the cache explicitly for that case.
        """
        for student in self:
            course = student._ems_course_in_force()
            accepted_types = set(student.ems_authorization_all_ids.filtered(
                lambda auth: auth.status == 'yes' and auth.course_id == course
            ).mapped('template_id.auth_type'))
            student.auth_image = 'image' in accepted_types
            student.auth_trip = 'trip' in accepted_types
            student.auth_healt = 'health' in accepted_types
            student.auth_share = 'share' in accepted_types
            student.auth_leave = 'leave' in accepted_types
            student.auth_phone = 'phone' in accepted_types

    @api.depends('sale_order_ids.ems_course_id', 'sale_order_ids.state',
                 'ems_authorization_all_ids.course_id')
    def _compute_ems_authorization_ids(self):
        # Same course the flags above read, so the Secretary tab cannot show an empty list
        # next to a green badge: both come from _ems_course_in_force().
        for partner in self:
            course = partner._ems_course_in_force()
            partner.ems_authorization_ids = partner.ems_authorization_all_ids.filtered(
                lambda auth: auth.course_id == course)

    def _search_current_enrollment(self, operator, value):
        return [('sale_order_ids.name', operator, value)]

    def _compute_ems_has_enrollment(self):
        for partner in self:
            partner.ems_has_enrollment = any(
                order.state in LIVE_ENROLLMENT_STATES for order in partner.sale_order_ids)

    def _search_ems_has_enrollment(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported search on 'Has enrollment'."))
        domain = [('sale_order_ids.state', 'in', LIVE_ENROLLMENT_STATES)]
        return domain if (operator == '=') == bool(value) else ['!'] + domain

    def _compute_current_enrollment(self):
        for partner in self:
            partner.ems_current_enrollment_id = partner._ems_enrollment_in_force()

    def action_open_current_enrollment(self):
        self.ensure_one()
        if not self.ems_current_enrollment_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.ems_current_enrollment_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_convalidations(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_convalidation')
        action['domain'] = [('student_id', '=', self.id)]
        action['context'] = {'default_student_id': self.id}
        return action

    def action_view_strikes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_strike_list')
        action['domain'] = [('student_id', '=', self.id)]
        # Not default_student_id: the web client drops default_* keys from the list's context
        # before running its "New strike" header button (action_service.js), so the dialog
        # would open with no student. ems.strike reads this key for its default and to lock it.
        action['context'] = {'strike_student_id': self.id}
        return action

    def action_view_attendance_reports(self):
        """The attendance 'Reports' screen, with the same role-based scope as its menu, filtered on
        this student (removable facet). Without "My subjects": every subject of the student the
        user can see, e.g. all of them for their tutor."""
        self.ensure_one()
        action = self.env['ems.attendance_session_line']._get_reports_action()
        # display_name too: read() returns it and the breadcrumb shows it over 'name'.
        action['name'] = action['display_name'] = _("Attendance - %(student)s", student=self.display_name)
        action['context'].pop('search_default_my_subjects', None)
        action['context']['search_default_student_id'] = self.id
        return action

    def action_new_enrollment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_partner_id': self.id,
                'default_ems_study_id': self.study_id.id if self.study_id else False,
                'default_shift': (self.main_group_id.shift if self.main_group_id
                                  else self.preinscription_shift),
            }
        }

    def action_enrollment_proposal(self):
        students = self.filtered(lambda p: p.contact_type in ('student', 'applicant'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Enrollment proposal'),
            'res_model': 'ems.enrollment_proposal_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_ids': students.ids,
            },
        }

    def action_authorization_send_bulk(self):
        """Open the authorization send assistant for the selected students/applicants.

        Same reason as action_portal_access_bulk() below for living here rather than inline
        in the server action: safe_eval's context has no `_`, so a translatable message is
        only possible from real Python.
        """
        students = self.filtered(lambda p: p.contact_type in ('student', 'applicant'))
        if not students:
            raise UserError(_("Please select at least one student or applicant."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send authorizations'),
            'res_model': 'ems.authorization.send.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_ids': students.ids, 'active_model': 'res.partner',
                        'default_target': 'students'},
        }

    def action_portal_access_bulk(self):
        """Open the bulk portal-access wizard for the selected students/applicants.

        Lives here rather than inline in the `action_portal_access_bulk` server
        action because safe_eval's context has no `_`, so a translatable error
        message is only possible from real Python (an inline `_(...)` raised a
        NameError that masked the real "nothing selected" cause).
        """
        students = self.filtered(lambda p: p.contact_type in ('student', 'applicant'))
        if not students:
            raise UserError(_(
                "Please select at least one student or applicant. Send their new "
                "enrollment to a withdrawal or a graduate and they become an "
                "applicant, which is what allows granting portal access; confirming "
                "that enrollment then makes them a student again."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Portal access'),
            'res_model': 'ems.portal.access.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_ids': students.ids},
        }

    def action_graduation_wizard(self):
        students = self.filtered(lambda p: p.contact_type == 'student')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Graduation'),
            'res_model': 'ems.graduation_wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_ids': students.ids},
        }

    def action_ems_close_unconfirmed(self):
        return self.env['ems.enrollment_close_wizard'].action_open(self)

    def action_withdrawal_wizard(self):
        students = self.filtered(lambda p: p.contact_type == 'student')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Withdrawal'),
            'res_model': 'ems.withdrawal_wizard',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'new',
            'context': {'active_ids': students.ids},
        }

    @api.model
    def _ems_user_can_register_exits(self):
        """Withdrawals and expulsions, and undoing a withdrawal: the secretary, the academic admin
        and the Head of Studies (the one group shared by Head of Studies, Deputy Head of Studies
        and Director)."""
        return any(self.env.user.has_group(xmlid) for xmlid in (
            'ems.group_academic_admin', 'ems.group_secretary', 'ems.group_head_of_studies'))

    def _ems_withdrawal_undo_order(self):
        """The confirmed enrollment a withdrawal of this student can be undone from, or an empty
        recordset (issue #592). Only a withdrawal (never an expulsion) of the running course: one
        of an earlier course is a new enrollment, not a mistake to undo. The enrollment, confirmed
        and with a group, is what says where the student was: the withdrawal only cancels the
        draft/sent ones, so it survives. A graduate withdrawn afterwards is alumni, hence the check
        on exit_type rather than on contact_type alone. sudo: whoever may register exits may undo
        them, whatever their own rights over sale.order."""
        self.ensure_one()
        course = self.env.company.current_course_id
        if not (course and self._origin and self.contact_type in ('withdrawal', 'alumni')
                and self.exit_type == 'withdrawal' and self.exit_course_id == course):
            return self.env['sale.order']
        return self.env['sale.order'].sudo().search([
            ('partner_id', '=', self._origin.id),
            ('state', '=', 'sale'),
            ('ems_course_id', '=', course.id),
            ('ems_group_id', '!=', False),
        ], order='date_order desc, id desc', limit=1)

    def action_undo_withdrawal(self):
        """Undo a withdrawal registered by mistake (issue #592): the student goes back to the
        group and subjects of their confirmed enrollment of the current course, as before the
        withdrawal. See docs/en/developers/contacts/exit_wizards.md."""
        self.ensure_one()
        if not self._ems_user_can_register_exits():
            raise UserError(_("Only the secretary, the head of studies or an administrator can undo withdrawals."))
        order = self._ems_withdrawal_undo_order()
        if not order:
            raise UserError(_(
                "Only a withdrawal of the current course can be undone, and only for a student whose "
                "enrollment of that course is confirmed and has a group."))
        withdrawal_date = self.exit_date
        # The year record first: it is found by the exit course, which the conversion clears.
        frozen_grades = self.env['ems.student.year_record'].sudo().search([
            ('student_id', '=', self.id), ('course_id', '=', self.exit_course_id.id),
        ])._ems_reopen_after_undone_withdrawal()
        self._ems_convert_to_student()
        order._ems_apply_destination_placement()
        portal = self._ems_grant_student_portal()

        body = Markup("<p>{}</p>").format(_(
            "Withdrawal of %(date)s undone by %(user)s: back in %(group)s.",
            date=format_date(self.env, withdrawal_date), user=self.env.user.name,
            group=order.ems_group_id.name))
        if frozen_grades:
            body += Markup("<p>{}</p>").format(_(
                "The withdrawal deleted these grades and they cannot be restored: enter them again "
                "in the evaluation."))
            body += self.env['ems.base'].build_html_list(frozen_grades)
        self.message_post(body=body)

        message = _("Withdrawal undone: %(student)s is back in %(group)s.",
                    student=self.name, group=order.ems_group_id.name)
        if portal['granted']:
            message += " " + _("%s access(es) granted") % len(portal['granted'])
        if portal['issues']:
            message += "\n" + _("Issues:") + "\n- " + "\n- ".join(portal['issues'])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Undo withdrawal"),
                'message': message,
                'type': 'warning' if portal['issues'] else 'success',
                'sticky': bool(portal['issues']),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_external_record_wizard(self):
        """Add to the student's academic history a course taken at another centre (issue #585)."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_external_record_wizard')
        action['context'] = {'dialog_size': 'extra-large', 'default_student_id': self.id}
        return action

    def action_previous_curriculum_wizard(self):
        """Import the student's academic history under a previous curriculum (issue #672)."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_previous_curriculum_wizard')
        action['context'] = {'dialog_size': 'extra-large', 'default_student_id': self.id}
        return action

    def action_suggest_destination_group(self):
        """Fill the destination group on the selected students' next-course
        enrollments that still have none. Students without an enrollment are
        skipped (there is no matrícula to place). Used from the "students without
        destination" report."""
        enrollments = self.mapped('ems_current_enrollment_id')
        filled = enrollments._ems_fill_suggested_group()
        skipped = len(self.filtered(lambda p: not p.ems_current_enrollment_id))
        message = _("%(filled)s destination group(s) filled.", filled=filled)
        if skipped:
            message += " " + _("%(skipped)s skipped (no enrollment).", skipped=skipped)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Suggest destination group"),
                'message': message,
                'type': 'success',
                'sticky': False,
                # Without this the list keeps showing the rows as they were, which
                # reads as if nothing had happened. 'soft_reload' restores the very
                # same controller (action.restore), so the search filters, the
                # group-by and the search panel all survive; the row selection does
                # not, because the records are read again.
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _ems_transition_course(self):
        """The course a transition status looks at: the one being enrolled into."""
        return self.env['ems.course'].search([('is_enrollment_default', '=', True)], limit=1)

    @api.depends('contact_type', 'exit_type', 'sale_order_ids.ems_course_id',
                 'sale_order_ids.state', 'sale_order_ids.ems_group_id')
    def _compute_transition_status(self):
        # One read of the next-course enrollments for the whole batch (a list of students), not
        # one search per row. A partner holds at most one live enrollment per course.
        next_course = self._ems_transition_course()
        partner_ids = [partner_id for partner_id in self.ids if isinstance(partner_id, int)]
        enrollments = {}
        if next_course and partner_ids:
            for order in self.env['sale.order'].search([
                    ('partner_id', 'in', partner_ids),
                    ('ems_course_id', '=', next_course.id),
                    ('state', '!=', 'cancel')]):
                enrollments.setdefault(order.partner_id.id, order)
        for partner in self:
            if partner.contact_type in EX_STUDENT_TYPES:
                partner.transition_status = 'former'
            elif partner.exit_type == 'graduation':
                # A still-active student with a graduation mark is a pending graduate
                # (once executed it becomes alumni, caught by 'former' above).
                partner.transition_status = 'graduated'
            else:
                enrollment = enrollments.get(partner.id)
                if not enrollment:
                    # No next-course enrollment at all.
                    partner.transition_status = 'missing'
                elif enrollment.ems_group_id:
                    partner.transition_status = 'enrolled'
                else:
                    # Enrolled but not placeable yet (no destination group).
                    partner.transition_status = 'unplaced'

    def _search_transition_status(self, operator, value):
        """The compute's own rules as a domain, resolved by the database in one query: the
        Students without destination view filters on this, over every student (issue #643)."""
        if operator not in ('=', '!='):
            raise NotImplementedError(_("Unsupported search on transition_status"))
        domain = self._ems_transition_status_domain(value)
        return domain if operator == '=' else ['!'] + expression.normalize_domain(domain)

    def _ems_transition_status_domain(self, status):
        """Lifecycle contacts (students and ex-students) whose transition status is `status`."""
        if status == 'former':
            return [('contact_type', 'in', EX_STUDENT_TYPES)]
        if status == 'graduated':
            return [('contact_type', '=', 'student'), ('exit_type', '=', 'graduation')]
        pending = [('contact_type', '=', 'student'), ('exit_type', '!=', 'graduation')]
        next_course = self._ems_transition_course()
        if not next_course:
            return pending if status == 'missing' else expression.FALSE_DOMAIN
        live = [('ems_course_id', '=', next_course.id), ('state', '!=', 'cancel')]
        if status == 'missing':
            return pending + [('sale_order_ids', 'not any', live)]
        if status == 'enrolled':
            return pending + [('sale_order_ids', 'any', live + [('ems_group_id', '!=', False)])]
        if status == 'unplaced':
            return pending + [('sale_order_ids', 'any', live + [('ems_group_id', '=', False)])]
        return expression.FALSE_DOMAIN

    def _ems_my_students_domain(self):
        """Domain matching the students of the current user's own groups, shared by the
        compute and the search below so the two can never disagree (issue #421).

        Returns an EMPTY domain - not a domain matching nothing - for a user with no groups
        at all, so administration and secretariat are not filtered even though the Students
        action applies the facet to them too. An ir.actions.act_window's context is a string
        evaluated client-side and has no ORM access, so it cannot decide per user whether to
        add 'search_default_my_students'; making the search inert for those users is what
        keeps that action a plain act_window. See the developer doc for the full rationale.
        """
        employee = self.env.user.sudo().employee_id
        groups = employee._get_own_groups() if employee else self.env['ems.group']
        if not groups:
            return []
        # Two branches, deliberately of different width.
        #
        # 'tutorship_group_id' covers the groups themselves: everyone whose group is one of mine,
        # whatever they happen to be enrolled in there - their main group, or the one their
        # tutorship was transferred to (issue #807), which is where they now attend.
        #
        # ems.enrollment covers the students who reach one of my groups WITHOUT it being their
        # main one - a reinforcement group (nobody's main group is a reinforcement one, its
        # students are attached through ems.enrollment only) and a repeater carrying a failed
        # subject down into a lower course's group. Matching those by group alone was too wide
        # (found 2026-09-09 by a teacher of SMX1A/SMX1B, who was shown 19 students of SMX2A and
        # SMX2B whose only link was some other teacher's subject taught in SMX1A/SMX1B): what
        # actually makes such a student mine is the exact (group, subject) pair I teach, the
        # ternary ems.enrollment mirrors from ems.teaching. Only 4 of those 19 survive the pair
        # match, which are precisely the repeaters sitting in one of this teacher's own classes.
        #
        # The pair match is built from 'teaching_ids' alone, not from 'groups': a group that is
        # only in scope because the employee tutors it (no ems.teaching row) contributes no
        # subject of theirs, and its own tutorands are already covered by the branch above.
        #
        # active_test=False because the Students action itself runs with it: archived alumni and
        # withdrawals must stay reachable once the 'students_only' facet is removed.
        pairs = {(teaching.group_id.id, teaching.subject_id.id)
                 for teaching in employee.teaching_ids}
        enrolled = self.env['ems.enrollment'].sudo().with_context(active_test=False).search([
            ('group_id', 'in', [group_id for group_id, _subject_id in pairs]),
            ('subject_id', 'in', [subject_id for _group_id, subject_id in pairs]),
        ]).filtered(lambda enrollment: (enrollment.group_id.id, enrollment.subject_id.id) in pairs)
        return ['|', ('tutorship_group_id', 'in', groups.ids), ('id', 'in', enrolled.student_id.ids)]

    @api.depends('tutorship_group_id')
    def _compute_is_my_student(self):
        mine = self.filtered_domain(self._ems_my_students_domain())
        for partner in self:
            partner.is_my_student = partner in mine

    def _search_is_my_student(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise NotImplementedError(_("Unsupported search on is_my_student"))
        domain = self._ems_my_students_domain()
        if (operator == '=') == value:
            return domain
        # Negated: with no groups every student is "mine", so "not mine" matches nobody.
        return ['!'] + domain if domain else [('id', '=', False)]

    @api.depends('contact_type', 'withdrawal_expected', 'active')
    def _compute_archived_reason(self):
        # Fixed color constants (confirmed with the developer 2026-08-01) - 'expelled' is
        # deliberately left with no color, falling back to the widget's own default red, same
        # reasoning as leaving hr.departure.reason's "Fired" record uncolored (see
        # docs/en/developers/contacts/contact.md). Labels use _() directly rather than reading
        # contact_type's own selection metadata, since that isn't translated by plain attribute
        # access (only _description_selection(env) is) - simpler to just translate here.
        reasons = {
            'alumni': (_("Alumni"), '#4C7A5D'),
            'withdrawal': (_("Withdrawal"), '#C97B3D'),
            'expelled': (_("Expelled"), False),
        }
        for partner in self:
            label, color = reasons.get(partner.contact_type, (False, False))
            # Issue #644: the same ribbon on a student still active whose withdrawal is expected.
            if partner.active and partner.withdrawal_expected:
                label, color = _("Expected withdrawal"), '#D9A21B'
            partner.archived_reason_label = label
            partner.archived_reason_color = color

    @api.depends('benefit_ids', 'benefit_ids.category')
    def _compute_stored_benefit_status(self):
        for partner in self:
            if not partner.benefit_ids:
                partner.stored_benefit_status = 'none'
            else:
                categories = partner.benefit_ids.mapped('category')
                # Priority 1: If there is an exemption, the status will be Exemption.
                if 'exemption' in categories:
                    partner.stored_benefit_status = 'exemption'
                # Priority 2: If there is a bonus, the status will be Exemption.
                elif 'bonification' in categories:
                    partner.stored_benefit_status = 'bonification'
                # If there are lines but no defined category
                else:
                    partner.stored_benefit_status = 'none'

    def _compute_convalidation_count(self):
        # Issue #864: counted with the user's own rights (a tutor only reads their tutees'), so the
        # button never shows a number the list behind it would not open. Nothing to count without
        # read access at all.
        Convalidation = self.env['ems.convalidation']
        counts = dict(Convalidation._read_group(
            [('student_id', 'in', self._origin.ids)], ['student_id'], ['__count'])
        ) if Convalidation.has_access('read') else {}
        for partner in self:
            partner.convalidation_count = counts.get(partner._origin, 0)

    @api.depends('strike_ids')
    def _compute_strike_count(self):
        for partner in self:
            partner.strike_count = len(partner.strike_ids)

    @api.depends('birth_date')
    def _compute_is_adult(self):
        for partner in self:
            partner.is_adult = bool(partner.birth_date) and (
                relativedelta(self.env['ems.datetime_utils'].get_local_today(), partner.birth_date).years >= ADULT_AGE)

    @api.depends('main_group_id')
    def _compute_main_group_pending_change(self):
        # '_origin' is the persisted (last-saved) record even while 'main_group_id' itself
        # holds an on-screen, not-yet-saved edit - the same distinction the actual write()
        # cascade (_migrate_enrollments_on_group_change) makes between the old and new group,
        # just evaluated live in the form instead of at save time.
        for partner in self:
            old_group = partner._origin.main_group_id
            partner.main_group_pending_change = bool(
                old_group and partner.main_group_id and old_group != partner.main_group_id)

    @api.onchange('level_id')
    def _onchange_level_id(self):
        for partner in self:
            partner.study_id = False

    @api.onchange('study_id')
    def _onchange_study_id(self):
        for partner in self:
            partner.main_group_id = False
     
    # Student ID (IDALU) rules (issue #460). Run from create()/write() instead of as
    # @api.constrains for two reasons: the uniqueness check must run before the INSERT/UPDATE
    # (the student_id_unique database constraint would otherwise fire first, unable to say
    # who holds the IDALU), and "required" only applies going forward - it depends on the
    # value a contact had before the write, which a constraint cannot see.
    @api.model
    def _ems_normalize_student_id(self, values):
        """Strip the Student ID (IDALU) and store a blank one as empty, so ' 123 ' and '123'
        are the same identifier for the uniqueness check."""
        if 'student_id' in values:
            values['student_id'] = (values['student_id'] or '').strip() or False

    @api.model
    def _ems_normalize_person_name(self, value):
        """`value` with capital initials if it was typed all in capitals or all in lower case
        ("ASHLEY BUENO", "laila" -> "Ashley Bueno", "Laila"), the particles in lower case unless
        they start it, and a capital after a hyphen or an apostrophe ("D'Amico", "Pérez-Luna"). A
        value with mixed case was written that way on purpose ("McKenzie") and is returned as is, and
        so is a word with digits, a code rather than a name."""
        if not isinstance(value, str) or not any(char.isalpha() for char in value) \
                or value not in (value.upper(), value.lower()):
            return value

        def normalize_word(index, word):
            if any(char.isdigit() for char in word):
                return word  # a code, not a name ("E2E")
            word = word.lower()
            if index and word in NAME_PARTICLES:
                return word
            return re.sub(r"(^|[-'’])(\w)", lambda match: match.group(1) + match.group(2).upper(), word)
        return ' '.join(normalize_word(index, word) for index, word in enumerate(value.split(' ')))

    @api.model
    def _ems_normalize_person_name_values(self, values):
        for field in ('firstname', 'lastname'):
            if field in values:
                values[field] = self._ems_normalize_person_name(values[field])
        name = values.get('name')
        if isinstance(name, str) and self._ems_normalize_person_name(name) != name:
            # Decided on the whole name ("E2E Import Test" has mixed case: left alone), then
            # normalized the way partner_firstname splits it with the centre's "first_last" order
            # (first word, then the last names), so the last names come out the same as when they
            # are typed on their own: "maria de la fuente" -> "Maria" + "De la Fuente".
            values['name'] = ' '.join(self._ems_normalize_person_name(part) for part in name.split(' ', 1))

    @api.model
    def _ems_normalize_stored_person_names(self):
        """Give capital initials to the students' and families' names stored before they were
        normalized on the way in (issue #472): run once by migrations/18.0.0.40.0. Through the ORM,
        so the complete name follows and a student's Google account is renamed too (#542)."""
        partners = self.with_context(active_test=False).search([('contact_type', 'in', PERSON_NAME_CONTACT_TYPES)])
        fixed = 0
        for partner in partners:
            values = {field: self._ems_normalize_person_name(partner[field]) for field in ('firstname', 'lastname')}
            values = {field: value for field, value in values.items() if value != partner[field]}
            if values:
                partner.write(values)
                fixed += 1
        return fixed

    def _ems_identifier_holder(self, field_name, value):
        """The contact other than `self`, archived ones included, that already has `value` in the
        unique identifier `field_name`, and its contact type to name it in the message
        ("Student, archived"). Empty recordset and False when nobody has it."""
        holder = self.sudo().with_context(active_test=False).search(
            [(field_name, '=', value), ('id', 'not in', self.ids)], limit=1)
        if not holder:
            return holder, False
        contact_types = dict(holder._fields['contact_type']._description_selection(self.env))
        status = contact_types.get(holder.contact_type) or _("Contact")
        if not holder.active:
            status = _("%(contact_type)s, archived", contact_type=status)
        return holder, status

    def _ems_check_student_id_available(self, student_id):
        """Raise if `student_id` already belongs to a contact other than `self`, archived
        contacts included. Naming the holder is what sends the user to the existing record of
        a returning former student instead of creating a duplicate."""
        if not student_id:
            return
        holder, status = self._ems_identifier_holder('student_id', student_id)
        if not holder:
            return
        raise ValidationError(_(
            "The Student ID (IDALU) %(student_id)s already belongs to %(name)s (%(status)s). "
            "Open that contact instead of creating a new one.",
            student_id=student_id, name=holder.display_name, status=status))

    @api.model
    def _ems_user_manages_identifiers(self):
        """The roles that change a contact's record number and previous DNI/NIE: those the form
        lets edit them (not read_only_user nor is_tutor_readonly), with the administrator on top
        (the superuser included)."""
        return (base.EmsBase.get_user_is_top_admin(self) or base.EmsBase.get_user_is_secretary(self)
                or base.EmsBase.get_user_is_head_of_studies(self))

    def _ems_check_record_number(self, values):
        """Record number (issue #1004): a positive whole number, unique among every contact,
        archived ones included; 0 is "not assigned yet" and any number of contacts share it.
        Checked before the INSERT/UPDATE, like the IDALU, so the message names who has it
        instead of the unique index refusing it first."""
        if 'record_number' not in values:
            return
        number = int(values['record_number'] or 0)
        # The form only lets these roles edit it; a tutor can write their tutorands by RPC.
        changing = self.filtered(lambda partner: partner.record_number != number) if self else number
        if changing and not self._ems_user_manages_identifiers():
            raise AccessError(_("Only the secretary's office, the Head of Studies and academic "
                                "administration can change a student's record number."))
        if number < 0:
            raise ValidationError(_("The record number must be a positive whole number."))
        if not number:
            return
        if len(self) > 1:
            raise ValidationError(_(
                "The record number %(number)s cannot be given to several contacts at once.", number=number))
        holder, status = self._ems_identifier_holder('record_number', number)
        if holder:
            raise ValidationError(_(
                "The record number %(number)s already belongs to %(name)s (%(status)s).",
                number=number, name=holder.display_name, status=status))

    def _ems_check_previous_document(self, values):
        """Previous DNI/NIE (issue #1005): changed by hand only by the roles that change the record
        number; a write that keeps the current value passes."""
        if 'previous_document_id' not in values:
            return
        value = values['previous_document_id'] or False
        changing = self.filtered(lambda partner: (partner.previous_document_id or False) != value) if self else value
        if changing and not self._ems_user_manages_identifiers():
            raise AccessError(_("Only the secretary's office, the Head of Studies and academic "
                                "administration can change a contact's previous DNI/NIE."))

    def _ems_previous_documents_to_keep(self, values):
        """[(partner, old NIE)] for the student and family contacts this write moves from a valid NIE
        to a valid DNI while their previous DNI/NIE is still empty (issue #1005). A write that also
        sets the previous one keeps nothing: both stay as written. Check letters included, so fixing
        a typo is not taken for a new document."""
        if 'document_id' not in values or 'previous_document_id' in values:
            return []
        Request = self.env['ems.contact.data.request']

        def kind(value):
            key = self._ems_document_key(value)
            if not Request._ems_valid_dni_nie(key):
                return False
            return 'nie' if key[0] in 'XYZ' else 'dni'

        if kind(values['document_id']) != 'dni':
            return []
        return [(partner, partner.document_id) for partner in self
                if partner.contact_type in PERSON_NAME_CONTACT_TYPES and not partner.previous_document_id
                and kind(partner.document_id) == 'nie']

    @api.model
    def _ems_raise_student_id_required(self, name):
        raise ValidationError(_(
            "%(name)s needs a Student ID (IDALU) to be registered as a student.", name=name))

    def _ems_check_student_id_on_write(self, values):
        """Contacts that already lacked an IDALU (created before it became required) stay
        editable, and can still move along the student lifecycle. Only removing an IDALU, or
        turning a non-student contact into a student without one, is refused."""
        if 'student_id' in values:
            changing = self.filtered(lambda partner: partner.student_id != values['student_id'])
            if changing:
                changing._ems_check_student_id_available(values['student_id'])
        for partner in self:
            student_id = values['student_id'] if 'student_id' in values else partner.student_id
            if student_id or (values.get('contact_type') or partner.contact_type) not in STUDENT_LIFECYCLE_TYPES:
                continue
            if partner.student_id:
                raise ValidationError(_(
                    "The Student ID (IDALU) of %(name)s cannot be removed.", name=partner.display_name))
            if partner.contact_type not in STUDENT_LIFECYCLE_TYPES:
                partner._ems_raise_student_id_required(partner.display_name)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """Academic management > Enrollment > Preinscription and Students without destination,
        and the contact form they open, are read only for whoever does not edit enrollments
        (issue #654): the Heads of Studies only read them, though they manage contacts
        elsewhere."""
        return base.EmsBase.view_read_only_for_non_enrollment_editors(
            self, super().get_view(view_id, view_type, **options),
            ('ems.view_applicant_list', 'ems.view_enrollment_contact_form'), ('create', 'edit', 'delete'))

    def init(self):
        """Database backstop for _ems_check_record_number() (issue #1004), which cannot see a
        number given at the same moment in another transaction. Partial, so it cannot be a
        _sql_constraints entry: 0 and empty both mean "not assigned yet" and are shared."""
        super().init()
        self.env.cr.execute(SQL(
            "CREATE UNIQUE INDEX IF NOT EXISTS %s ON res_partner (record_number) WHERE record_number > 0",
            SQL.identifier(RECORD_NUMBER_INDEX)))

    @api.model_create_multi
    def create(self, values):
        # Fired when the model is created (Source: https://www.cybrosys.com/blog/how-to-override-create-write-and-unlink-methods-in-odoo-17)
        # NOTE: values is a list of dicts (method fired only once)
        # Auto-place a brand-new student the same way write() already does for an EXISTING
        # one on a study_id change (see write()'s own 'study_refresh_candidates' block for the
        # full rationale) - mirrored entry-by-entry here instead of recordset-wide, since
        # create() never has a "previous main_group_id" to compare against: every study_id
        # given at create time is inherently a first placement, so - unlike write() - an
        # explicit main_group_id given alongside it is never excluded here: there is no
        # "previous group" a create() could ever be migrating enrollments away FROM. Same
        # two remaining exclusions as write(): not self.env.su (system flows) and a
        # non-'student' contact_type (applicant_import_wizard). student_import_wizard stays
        # excluded too, since it never sets study_id in the first place.
        private_notes = [entry.pop('private_notes', False) for entry in values]
        is_su = self.env.su
        study_refresh_flags = []
        for entry in values:
            is_candidate = not is_su and 'study_id' in entry and entry.get('contact_type') == 'student'
            study_refresh_flags.append(is_candidate)
            if is_candidate and not entry.get('main_group_id'):
                entry['main_group_id'] = self._ems_auto_group_for_study(entry.get('study_id')).id

            for field in STORED_CALCULATED_FIELDS:  # ignored, as in write()
                entry.pop(field, None)
            self._compute_group_data(entry)

            # NOTE: I don't know why, but the 'contact_type' value does not arrive for contact data (contact within student
            #       form) so the value will be manually setup here.
            if 'parent_id' in entry and entry['parent_id']:
                parent = self.env['res.partner'].browse(entry['parent_id'])
                if parent.contact_type == 'student':
                    entry['contact_type'] = 'family'
                elif parent.contact_type in ('provider', 'company'):
                    entry['contact_type'] = parent.contact_type

            # Checked after the parent_id block above: a contact added under a student arrives
            # with the Students action's default_contact_type='student' but becomes a family.
            self._ems_normalize_student_id(entry)
            contact_type = entry.get('contact_type', self.env.context.get('default_contact_type'))
            if contact_type in PERSON_NAME_CONTACT_TYPES:
                self._ems_normalize_person_name_values(entry)
            if contact_type in STUDENT_LIFECYCLE_TYPES and not entry.get('student_id'):
                name = entry.get('name') or ' '.join(
                    filter(None, (entry.get('firstname'), entry.get('lastname'))))
                self._ems_raise_student_id_required(name or _("This contact"))
            self._ems_check_student_id_available(entry.get('student_id'))
            self._ems_check_record_number(entry)
            self._ems_check_previous_document(entry)

        # Nobody follows a contact for having created it (issue #586): whoever registers students
        # and families would get an email for every message a teacher later exchanges with them
        # on the contact's chatter. Writing a message there is what makes someone a follower.
        # with_env(): the flag must not outlive the creation, or it would also stop that.
        contact = super(ResPartner, self.with_context(mail_create_nosubscribe=True)).create(values).with_env(self.env)
        contact._sync_category()
        for record, notes in zip(contact, private_notes):
            if notes:
                record._ems_store_private_notes(notes)

        # zip() relies on api.model_create_multi's guaranteed order-preservation between the
        # input values and the returned recordset.
        study_refresh_candidates = self.browse(
            record.id for record, is_candidate in zip(contact, study_refresh_flags) if is_candidate)
        if study_refresh_candidates:
            study_refresh_candidates._ems_refresh_enrollments_from_template()

        # Google Workspace: enqueue account creation for brand-new students without
        # a corporate email yet (skips CSV imports of existing students that already have one).
        # Google Workspace: enqueue account creation only when the student has all
        # the required data (covers mass imports created with full data at once).
        contact._gw_enqueue_if_ready()

        return contact

    def write(self, values):
        # Fired when the model is updated (Source: https://www.cybrosys.com/blog/how-to-override-create-write-and-unlink-methods-in-odoo-17)
        # Note: values is a dict (method fired once per entry)
        # Private notes first, and without going through super(): they are checked on their own
        # (_ems_can_access_private_notes), so they must not need write access on the partner.
        if 'private_notes' in values:
            values = dict(values)
            self._ems_store_private_notes(values.pop('private_notes'))
            if not values:
                return True
        portal_decision = False
        if 'portal_email_decision' in values:
            values = dict(values)
            portal_decision = values.pop('portal_email_decision')
        if set(PERSON_NAME_FIELDS) & set(values) and self and (
                values.get('contact_type') in PERSON_NAME_CONTACT_TYPES
                or all(partner.contact_type in PERSON_NAME_CONTACT_TYPES for partner in self)):
            values = dict(values)
            self._ems_normalize_person_name_values(values)
        self._ems_normalize_student_id(values)
        self._ems_check_student_id_on_write(values)
        self._ems_check_record_number(values)
        self._ems_check_previous_document(values)
        self._ems_check_orientation_write(values)
        previous_documents = self._ems_previous_documents_to_keep(values)
        # tutor_id is the tutorship group's tutor, stored (issue #807): a write to it would overwrite
        # the stored value instead of being ignored, as it was while it wasn't stored. A tutor is
        # changed on the group. The same goes for the benefit status, which comes from the benefit
        # lines and sets the price of the enrollment (issue #544).
        if not values.keys().isdisjoint(STORED_CALCULATED_FIELDS):
            values = {key: value for key, value in values.items() if key not in STORED_CALCULATED_FIELDS}
        if 'transferred_group_id' in values and not self.env.su and not self._ems_user_can_transfer_tutorship():
            raise AccessError(_("Only the secretary's office, academic administration and the Head of Studies "
                                "can transfer a student's tutorship."))
        # Capture (before the write) the students/families whose main email is about
        # to change while they hold active portal access: their access must be moved
        # from the old email to the new one (see _apply_portal_email_change).
        portal_email_changed = self.env['res.partner']
        portal_email_granted = self.env['res.partner']
        email_changed = self.env['res.partner']
        if 'email' in values:
            new_email = email_normalize(values.get('email'))
            email_changed = self.filtered(lambda p: email_normalize(p.email) != new_email)
            if portal_decision != 'keep':
                portal_email_changed = email_changed.filtered(
                    lambda p: p.contact_type in ('student', 'family') and p._has_active_portal_user())
            if portal_decision == 'apply' and new_email:
                portal_email_granted = (email_changed - portal_email_changed)._ems_portal_grantable()
        # Capture (before the write) the previous main group of every partner about to
        # change it, so their subject enrollments in that group can follow them to the new
        # one (see _migrate_enrollments_on_group_change below). Skipped under env.su: that
        # flag is what tells apart an interactive group change (tutor/admin/secretary on the
        # form, or a bulk re-import) from a system flow acting on the user's behalf, chiefly
        # sale.order._ems_apply_destination_placement() (course transition / enrollment
        # placement), which moves a student to a new group ON PURPOSE without touching the
        # outgoing group's enrollments - those are the ending year's history, not something
        # to repoint. Same env.su vs. env.user distinction already used for the same reason
        # in ems.enrollment.default_get().
        if 'main_group_id' in values and not self.env.su:
            self._ems_check_main_group_change(values['main_group_id'])
        # Only a student actually coming back (out of the archive, or from ex-student to
        # student) gets their Google account reactivated: writing active=True on an active
        # student - the Esfera import does it for every existing one, to bring back former
        # students - must not reach Google at all.
        returning = self.filtered(lambda partner: (
            values.get('active') and not partner.active
        ) or (
            values.get('contact_type') == 'student'
            and partner.contact_type in EX_STUDENT_TYPES
        ))
        old_main_groups = {}
        if 'main_group_id' in values and not self.env.su:
            old_main_groups = {partner.id: partner.main_group_id for partner in self}

        # Refresh ems.enrollment from the matching enrollment template whenever a
        # student's study_id actually changes interactively (see
        # _ems_refresh_enrollments_from_template). Scoped narrowly on purpose:
        # - 'not self.env.su': excludes system flows acting on the user's behalf that
        #   already resolve their own group/subjects, chiefly sale.order.
        #   _ems_apply_destination_placement() (always writes main_group_id and
        #   study_id together, so it never matches this branch anyway) - same
        #   env.su distinction already used for old_main_groups above and in
        #   ems.enrollment.default_get().
        # - contact_type == 'student' (effective, after this same write): excludes
        #   applicants (applicant_import_wizard, the course transition wizard's pending
        #   graduates) which also write study_id without a group, on purpose - they are
        #   not placed yet, so there is nothing to enroll them into.
        # - An explicit main_group_id in the same write is only excluded when the partner
        #   ALREADY had a group before this write (a genuine group change, not a first
        #   placement): that case is handled by the pre-existing old_main_groups/
        #   _migrate_enrollments_on_group_change mechanism above instead, which repoints
        #   the OLD (same-study) enrollments into the new group. A partner with NO
        #   previous group has nothing to migrate FROM, so the template refresh runs
        #   anyway, using the explicitly given group instead of auto-picking one - found
        #   the hard way (issue #455 follow-up): filling Studies then Main Group before
        #   the very first save is the normal way to place a new/unplaced student, and
        #   used to silently produce zero enrollments.
        study_refresh_candidates = self.env['res.partner']
        if 'study_id' in values and not self.env.su:
            new_study_id = values.get('study_id')
            new_group_id = values.get('main_group_id')
            study_refresh_candidates = self.filtered(
                lambda partner: values.get('contact_type', partner.contact_type) == 'student'
                and partner.study_id.id != new_study_id
                and (not new_group_id or not partner.main_group_id)
            )
            if study_refresh_candidates and not new_group_id:
                # Resolved explicitly either way (a found group, or False) rather than left
                # as whatever it already was: otherwise a direct write() bypassing the form's
                # own _onchange_study_id (which clears it client-side) would leave main_group_id
                # stuck on a group belonging to the OLD study - the exact "incongruence between
                # main_group, level and studies" _compute_group_data already guards against for
                # every other path. See _ems_auto_group_for_study() for how the group is picked.
                values['main_group_id'] = self._ems_auto_group_for_study(new_study_id).id

        self._ems_end_stale_tutorship_transfers(values)
        self._compute_group_data(values)
        self._ems_check_study_matches_enrollment(values)
        contact = super(ResPartner, self).write(values)
        # The system's own write, past _ems_check_previous_document(): a tutor who types the
        # tutorand's new DNI can't set the previous one by hand, but the NIE is still kept.
        for partner, nie in previous_documents:
            super(ResPartner, partner).write({'previous_document_id': nie})
        if 'contact_type' in values:
            self._sync_category()

        if old_main_groups:
            self._migrate_enrollments_on_group_change(old_main_groups)

        if study_refresh_candidates:
            study_refresh_candidates._ems_refresh_enrollments_from_template()

        email_changed._check_email_not_shared_with_family()
        for partner in portal_email_changed:
            partner._apply_portal_email_change()
        portal_email_granted._ems_grant_portal_after_email_change()

        # Google Workspace: with form autosave the student is created with partial
        # data; enqueue once the required fields are completed (deduplicated).
        self._gw_enqueue_if_ready()

        # Google Workspace: when the birth date arrives/changes on a student that
        # already has an account, re-place it in the minor/adult OU accordingly
        # (accounts created without a birth date start in the minors OU).
        if 'birth_date' in values:
            self._gw_enqueue_relocate()

        # Google Workspace: a name fixed in EMS is fixed on the Google account too (#542).
        if {'name', 'firstname', 'lastname'} & set(values):
            self._gw_enqueue_rename()

        # Google Workspace: the IDALU is the account's Employee ID (#609).
        if 'student_id' in values:
            self._gw_enqueue_sync_idalu()

        # Google Workspace: archive -> schedule the suspension after a grace period
        # (issue #388); coming back -> call it off, or reactivate if the cron got there
        # first and the account is already suspended.
        if returning:
            # Unarchiving someone who stays an ex-student does not bring them back: their
            # suspension stays scheduled, and only postponing it keeps the account (#1013).
            returning.filtered(lambda partner: partner.contact_type not in EX_STUDENT_TYPES
                               )._gw_cancel_scheduled_deactivation()
            returning._gw_enqueue_reactivate()
        if 'active' in values and not values['active']:
            self._gw_schedule_deactivation()

        return contact

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        # No Archive/Unarchive for a plain teacher: see EmsBase.fields_get_active_readonly_for_teachers.
        return base.EmsBase.fields_get_active_readonly_for_teachers(
            self, super().fields_get(allfields, attributes))

    def toggle_active(self):
        """Archiving one or several students opens the withdrawal wizard instead
        of archiving directly, mirroring hr.employee (archiving asks for a reason
        via hr.departure.wizard) — from the list (single or multi-selection) or
        from the form, same as the "Withdrawal" button. Unlike the employee flow
        — which archives first and only then attaches an optional reason — the
        student is archived by the wizard itself once confirmed (see
        EmsWithdrawalWizard.action_apply): withdrawal already changes more state
        atomically (contact_type, operational records, portal) than a bare
        active flip, so none of it may run before the reason is captured, and
        nothing should happen at all if the wizard is cancelled.
        """
        students = self.filtered(lambda p: p.contact_type == 'student' and p.active)
        if students and not self.env.context.get('no_wizard'):
            others = self - students
            if others:
                others.toggle_active()
            return students.action_withdrawal_wizard()
        return super().toggle_active()

    def _has_active_portal_user(self):
        """True when the partner has a non-archived portal user (access enabled now)."""
        self.ensure_one()
        return any(u._is_portal() for u in self.user_ids)

    def _apply_portal_email_change(self):
        """Move portal access from the old email to the partner's current email.

        Reuses the EMS portal access wizard so the (already tested) revoke + grant
        path runs, including the login/email resync done in _sync_user_login. Runs
        with sudo because tutors lack rights over res.users.
        """
        self.ensure_one()
        wizard = self.env['ems.portal.access.wizard'].sudo().new({'mode': 'revoke'})
        wizard._apply_one(self)
        wizard.mode = 'grant'
        wizard._apply_one(self)
        self._post_portal_email_change_message()

    def _post_portal_email_change_message(self):
        """Log the email change as a portal-visible comment on the related student(s).

        The portal "communications" page lists messages addressed to the student
        (partner_ids) and excludes internal notes, so we post a comment targeting
        each student. For a family contact, that means every related student.
        """
        self.ensure_one()
        if self.contact_type == 'student':
            students = self
        else:
            students = self.relation_all_ids.other_partner_id.filtered(
                lambda p: p.contact_type == 'student')
        body = _(
            "The main email of %(name)s has changed to %(email)s. The portal access "
            "has been updated accordingly: the previous access has been revoked and a "
            "new invitation has been sent to the new email.") % {
                'name': self.display_name, 'email': self.email}
        for student in students:
            student.sudo().message_post(
                body=body,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                partner_ids=student.ids,
            )

    def _ems_destination_study(self):
        """Study these contacts are heading to next course.

        Hides the storage asymmetry between the two ways in: the internal continuer
        keeps its current study in study_id, so its GEDAC destination needs a field of
        its own, while an applicant has no current study and already holds the granted
        one in study_id. Everything reasoning about "where is this contact going" must
        go through here instead of reading either field directly.
        """
        return self.mapped(lambda partner: partner.preinscription_study_id or partner.study_id)

    def _ems_convert_to_student(self):
        """Convert applicants or ex-students back into active students.

        Invoked by the sale.order confirmation (applicant admission), the
        transition wizard and the final Esfer@ re-import. Clears the exit
        metadata but never touches has_graduated, which is a permanent mark.
        Unarchives: an ex-student converted back is by definition active again,
        and _ems_convert_to_ex_student() is what archived it in the first place.
        """
        self.write({
            'active': True,
            'contact_type': 'student',
            'exit_type': False,
            'withdrawal_mode': False,
            'exit_course_id': False,
            'exit_date': False,
            'exit_reason': False,
        })

    def _ems_convert_to_ex_student(self, kind=None):
        """Convert students into alumni, withdrawal or expelled.

        With no explicit `kind`, a partner who has graduated from any study at least
        once becomes alumni forever; one who never graduated becomes a withdrawal
        (unchanged, existing behaviour for every caller that doesn't pass `kind`).
        Passing `kind='expulsion'` overrides that entirely - an expelled student is
        never alumni regardless of has_graduated. In every case the student is
        detached from its group/level/study so it no longer occupies a place. Used
        by the withdrawal wizard (immediate) and the transition wizard.
        """
        for partner in self:
            if kind == 'expulsion':
                new_contact_type = 'expelled'
            else:
                new_contact_type = 'alumni' if partner.has_graduated else 'withdrawal'
            partner.write({
                'contact_type': new_contact_type,
                'main_group_id': False,
                'level_id': False,
                'study_id': False,
            })
            # Schedule the corporate Google account's suspension (issue #388): the
            # student is warned now and the account is only suspended once the grace
            # period runs out. sudo: the secretary running the withdrawal has no rights
            # over the mail template / queue job. Guarded internally by
            # google_ws_enabled and student_email.
            partner.sudo()._gw_schedule_deactivation()

    def _ems_cancel_pending_enrollments(self):
        """Cancel the draft/sent enrollments of students leaving the centre. A confirmed one
        is kept: it is what a withdrawal registered by mistake is undone from."""
        orders = self.env['sale.order'].search([
            ('partner_id', 'in', self.ids), ('state', 'in', ['draft', 'sent'])])
        if orders:
            orders.sudo()._action_cancel()

    def _ems_register_exit(self, kind, exit_date, exit_reason, mode='voluntary'):
        """Withdraw or expel ('withdrawal'/'expulsion') this student now, as of the current
        course: what the withdrawal wizard applies to each line, and what
        ems.enrollment_close_wizard applies to a student who never confirmed (issue #643).
        `mode`: a withdrawal's, 'ex_officio' only from its case file, which it then closes; any
        other exit cancels an open case file (issue #726). Returns _ems_leave_centre()'s summary."""
        self.ensure_one()
        course = self.env.company.current_course_id \
            or self.env['ems.course'].search([('is_current', '=', True)], limit=1)
        self.write({
            'exit_type': 'expulsion' if kind == 'expulsion' else 'withdrawal',
            'withdrawal_mode': False if kind == 'expulsion' else mode,
            'exit_course_id': course.id if course else False,
            'exit_date': exit_date,
            'exit_reason': exit_reason,
        })
        self.env['ems.ex_officio_withdrawal']._ems_on_student_exit(self, kind, mode)
        self._ems_cancel_pending_enrollments()
        # Freeze the academic history NOW, while the student still has its
        # group: the transition wizard captures by main_group_id, so without
        # this a mid-course withdrawal would never get a year record. Sudo:
        # the generator reads grade/attendance models the secretary cannot.
        if course:
            self.env['ems.student.year_record'].sudo().generate_for_students(self, course)
        return self._ems_leave_centre(kind=kind)

    def _ems_return_to_ex_student(self):
        """Send an applicant who was a student before back to where they were: the reverse of
        sale.order._ems_offer_to_ex_student(), for an offer they never confirmed (issue #643).

        The offer cleared the exit data; it comes back from the newest academic history record
        that kept one. Then the usual exit: alumni if they ever graduated, withdrawal otherwise,
        Google grace period, portal revoked, archived. Returns _ems_leave_centre()'s summary."""
        self.ensure_one()
        records = self.year_record_ids.sorted(lambda record: record.course_id.start, reverse=True)
        record = records.filtered('exit_type')[:1] or records[:1]
        self.write({
            'exit_type': record.exit_type or ('graduation' if self.has_graduated else 'withdrawal'),
            'exit_course_id': record.course_id.id,
            'exit_date': record.exit_date,
        })
        return self._ems_leave_centre()

    def _ems_leave_centre(self, kind=None):
        """The steps every exit shares once the academic history is frozen: the withdrawal
        wizard and a title registered for a student with no group (issue #635).

        Deletes the operational records, converts the student (see
        _ems_convert_to_ex_student() for `kind`), revokes the portal and archives the contact.
        Returns {'revoked': int, 'skipped': int, 'issues': [str]} for the caller's summary.
        """
        self.ensure_one()
        # An expected withdrawal (issue #644) has done its job once the student leaves.
        self._ems_clear_withdrawal_expected()
        # Must run BEFORE the conversion, which detaches the student from its group.
        self._ems_clear_operational_records()
        self._ems_convert_to_ex_student(kind=kind)
        # Student + families without another enrolled child.
        summary = self._ems_revoke_student_portal()
        issues = list(summary['issues'])
        # Archive last, mirroring hr.employee (archiving an employee registers its departure):
        # res.partner.write() refuses to archive a contact still linked to an active portal
        # user. If the revoke failed (logged in issues instead of raising, so a batch is not
        # aborted), skip the archive rather than let that guard roll back the whole batch.
        if self._has_active_portal_user():
            issues.append(_("%(student)s: portal access could not be revoked, kept active",
                            student=self.display_name))
        else:
            self.write({'active': False})
        return {'revoked': len(summary['revoked']), 'skipped': len(summary['skipped']),
                'issues': issues}

    def _ems_clear_operational_records(self):
        """Delete the operational records of a student leaving the centre.

        Called ONLY after the academic history has been frozen (ems.student.year_record):
        the history keeps what the student studied, the grades per learning outcome and the
        attendance rate, so the live records have nothing left to say. Leaving them behind is
        what makes an ex-student keep showing up where they no longer belong: enrolled in the
        group's subjects, in the evaluation matrix, in the attendance sessions still to be
        taken, or as the group's delegate or sub-delegate.

        sudo: the secretary running the withdrawal has no write rights over grades or
        attendance, but detaching a student who has left is a legitimate system cleanup.
        Used by the withdrawal wizard (immediate) and, later, by the transition wizard.
        """
        for partner in self:
            group = partner.main_group_id
            # Subject enrollments: without this the student stays in group.enrolled_student_ids
            # and grade_subject.fill_students() would put them back in every new round.
            # ems_bypass_grade_guard: this withdrawal flow runs AFTER the academic history has
            # already been frozen (see docstring above) and deliberately clears the live grade
            # lines itself right below, so ems.enrollment.unlink()'s usual "has scored grades"
            # guard must not block it here.
            self.env['ems.enrollment'].sudo().with_context(ems_bypass_grade_guard=True).search(
                [('student_id', '=', partner.id)]).unlink()
            # Grade lines of the live sessions (the grades are copied in the year record).
            self.env['ems.grade_outcome_line'].sudo().search(
                [('student_id', '=', partner.id)]).unlink()
            self.env['ems.grade_subject_line'].sudo().search(
                [('student_id', '=', partner.id)]).unlink()
            # Attendance lines (the attendance rate is copied in the year record).
            self.env['ems.attendance_session_line'].sudo().search(
                [('student_id', '=', partner.id)]).unlink()
            # Attendance schedule lines: student_ids is a materialised M2m, never recomputed.
            # Moved from ems.attendance_template.student_ids (removed) 2026-08-11 - see
            # plans/calendar_driven_attendance_templates.md, point 1.
            schedules = self.env['ems.attendance_schedule'].sudo().search(
                [('student_ids', 'in', partner.id)])
            schedules.student_ids = [(3, partner.id)]
            # Attendance issues: the year record already froze attendance_issue_count, so
            # the live notifications have nothing left to say about a student who has gone.
            # Dropping its rows can leave a tutor notification with no student at all;
            # remove_if_empty() disposes of it and cancels its pending queue job.
            issue_students = self.env['ems.attendance_issue_student'].sudo().search(
                [('student_id', '=', partner.id)])
            tutor_issues = issue_students.attendance_issue_tutor_id
            issue_students.unlink()
            for tutor_issue in tutor_issues.exists():
                tutor_issue.remove_if_empty()
            partner._ems_clear_stale_delegate(group)
        # A tutorship transfer (issue #807) belongs to the year that ends: leaving the centre or
        # moving on to the next course (the transition wizard runs this for every student) ends it.
        self.filtered('transferred_group_id').sudo().write({'transferred_group_id': False})

    def _ems_clear_stale_delegate(self, group):
        """Clears 'group.delegate_id' (and 'subdelegate_id', issue #574) if it still points at one
        of these partners, who is no
        longer actually a member of it. Shared by '_ems_clear_operational_records()' above (a
        student leaving the centre entirely) and course_transition_wizard._apply_detach_unplaced()
        (a student stranded with no placement target, e.g. the last cohort of a finishing cycle) -
        both leave a student's OWN group behind without the group record itself going anywhere
        (groups are reused across years), so only the now-invalid delegate reference needs
        clearing, never the group. Must be called with 'group' captured BEFORE 'main_group_id'
        is written away - once cleared, there is nothing left to read it from."""
        for partner in self:
            for field in ('delegate_id', 'subdelegate_id'):
                if group[field] == partner:
                    group.sudo()[field] = False

    @api.model
    def _ems_unfollow_contact_creators(self):
        """Takes off the followers of every contact whoever follows it only for having created
        it (issue #586), back when creating a contact made you follow it: they received by email
        every message a teacher exchanged with that student or family. Someone who has written
        on the contact's chatter stays, that is a conversation of theirs. The administrator
        account stops following every contact, whatever it wrote: its mailbox is the EMS one,
        which nobody reads as a person. Returns how many follows were removed."""
        self.env['mail.followers'].flush_model()
        self.env['mail.message'].flush_model()
        self.env.cr.execute("""
            SELECT follower.id
              FROM mail_followers follower
              JOIN res_partner contact ON contact.id = follower.res_id
              JOIN res_users creator ON creator.partner_id = follower.partner_id AND creator.share IS NOT TRUE
             WHERE follower.res_model = 'res.partner'
               AND (follower.partner_id = %(admin)s
                    OR (creator.id = contact.create_uid
                        AND NOT EXISTS (
                            SELECT 1 FROM mail_message message
                             WHERE message.model = 'res.partner' AND message.res_id = contact.id
                               AND message.author_id = follower.partner_id
                               AND message.message_type = 'comment')))
        """, {'admin': self.env.ref('base.user_admin').partner_id.id})
        followers = self.env['mail.followers'].sudo().browse(row[0] for row in self.env.cr.fetchall())
        count = len(followers)
        followers.unlink()
        return count

    def _sync_category(self):
        # The "student" category doubles as the shared student-lifecycle marker: the
        # four lifecycle types (student, applicant, alumni, withdrawal) all carry it,
        # so the family-relation conditions (right side = student category) stay valid
        # through every transition, while family/provider never get it (no
        # family-to-family relations). Ex-students and applicants additionally carry
        # their own distinctive tag.
        student = self.env.ref('ems.partner_category_student')
        category_map = {
            'student': student,
            'family': self.env.ref('ems.partner_category_family'),
            'provider': self.env.ref('ems.partner_category_provider'),
            'company': self.env.ref('ems.partner_category_company'),
            'applicant': student | self.env.ref('ems.partner_category_applicant'),
            'alumni': student | self.env.ref('ems.partner_category_alumni'),
            'withdrawal': student | self.env.ref('ems.partner_category_withdrawal'),
            'expelled': student | self.env.ref('ems.partner_category_expelled'),
        }
        all_managed = self.env['res.partner.category']
        for categories in category_map.values():
            all_managed |= categories
        for record in self:
            categories = category_map.get(record.contact_type)
            if categories:
                record.category_id = (record.category_id - all_managed) | categories

    @api.model
    def _ems_resync_lifecycle_categories(self):
        """Re-tag applicants and ex-students so they carry the shared student
        category the family-relation conditions rely on. Idempotent; invoked from a
        data <function> on upgrade to heal partners created before the shared marker."""
        partners = self.search([('contact_type', 'in', ('applicant', 'alumni', 'withdrawal', 'expelled'))])
        partners._sync_category()

    def _ems_check_main_group_change(self, new_group_id):
        """Issue #534: moving a student to another main group moves their enrollments with them, and
        only the secretary's office and academic administration change enrollments freely. Anybody
        else allowed to edit the student (the tutor and the chiefs above them) may only move them
        between equivalent groups - same study, course and shift (SMX1A <-> SMX1B, not SMX1C nor
        DAM2B) - the choices '_compute_allowed_main_group_ids' offers them."""
        # Clearing the group (a withdrawal or graduation detaching the student) moves no enrollment.
        if not new_group_id or self.env['ems.base'].get_user_can_edit_enrollments():
            return
        new_group = self.env['ems.group'].browse(new_group_id)
        for partner in self:
            if new_group != partner.main_group_id and new_group not in partner._ems_equivalent_main_groups():
                raise UserError(_(
                    "You can only move %(student)s to a group of the same study, course and shift as "
                    "%(group)s. Ask the secretary's office for any other change.",
                    student=partner.display_name, group=partner.main_group_id.display_name or _("(none)"),
                ))

    def _ems_equivalent_main_groups(self):
        """The groups equivalent to this student's current (saved) main group: same study, course
        and shift."""
        self.ensure_one()
        current = self._origin.main_group_id if self._origin else self.main_group_id
        if not current:
            return self.env['ems.group']
        return self.env['ems.group'].sudo().search([
            ('group_type', '=', 'main'), ('study_id', '=', current.study_id.id),
            ('course', '=', current.course), ('shift', '=', current.shift),
        ])

    @api.depends('study_id')
    @api.depends_context('uid')
    def _compute_allowed_main_group_ids(self):
        """The main groups the form offers: every group of the student's study to whoever edits
        enrollments, the equivalent ones only to anybody else (see '_ems_check_main_group_change')."""
        can_edit = self.env['ems.base'].get_user_can_edit_enrollments()
        for partner in self:
            if can_edit:
                partner.allowed_main_group_ids = self.env['ems.group'].search([('study_id', '=', partner.study_id.id)])
            else:
                partner.allowed_main_group_ids = partner._ems_equivalent_main_groups()

    def _migrate_enrollments_on_group_change(self, old_main_groups):
        """For each partner whose main group actually changed (old_main_groups maps
        partner id -> its previous main_group_id, captured before write()), moves its
        subject enrollments from the old group to the new one - see
        ems.enrollment._ems_move_group(). A partner with no previous group (a first
        placement) or whose group ended up unchanged is skipped: there is nothing to
        move."""
        Enrollment = self.env['ems.enrollment']
        for partner in self:
            old_group = old_main_groups.get(partner.id)
            if old_group and partner.main_group_id and old_group != partner.main_group_id:
                Enrollment._ems_move_group(partner, old_group, partner.main_group_id)

    def _ems_refresh_enrollments_from_template(self):
        """Regenerates each student's ems.enrollment lines from the enrollment template
        matching its (new) study + main group's course - called by write() right after
        an interactive study_id change (see there for the exact gating). Mirrors the
        subject/group resolution sale.order._ems_apply_destination_placement() already
        uses (same product->subject lookup, same _ems_equivalent_for_course() fallback
        for a subject taught in a different course), so both flows land on the same
        result for the same template. Idempotent: an existing (student, group, subject)
        already matching the template is left untouched.

        A student with no main_group_id (the new study has no group yet) is skipped
        without error - nothing to enroll into. A stale enrollment (not part of the new
        template) is removed unless the student already has scored grades on it, in
        which case it is left alone and reported via a chatter note.
        """
        Enrollment = self.env['ems.enrollment'].sudo()
        for student in self:
            group = student.main_group_id
            if not group:
                continue
            template = self.env['sale.order.template']._ems_find_for(student.study_id, group.course)
            if not template:
                continue

            new_pairs = set()
            for subject in self.env['ems.subject'].sudo().search([
                ('product_id', 'in', template.sale_order_template_line_ids.product_id.ids)
            ]):
                subject_group = group._ems_group_for_subject(subject)
                new_pairs.add((subject_group.id, subject.id))
                if not Enrollment.search_count([
                    ('student_id', '=', student.id), ('group_id', '=', subject_group.id), ('subject_id', '=', subject.id)
                ]):
                    Enrollment.create({'student_id': student.id, 'group_id': subject_group.id, 'subject_id': subject.id})

            stale = Enrollment.search([('student_id', '=', student.id)]).filtered(
                lambda enrollment: (enrollment.group_id.id, enrollment.subject_id.id) not in new_pairs)
            student._ems_remove_enrollments(stale, _(
                "The study change refreshed this student's enrollments from the "
                "%(template)s template, but the following subjects already have "
                "grades and were kept as-is:",
                template=template.display_name,
            ))

    def _ems_remove_enrollments(self, enrollments, intro):
        """Removes `enrollments` (ems.enrollment rows of this student), except those that already
        have scored grades: those are kept and listed in a chatter note opened by `intro`. Shared by
        the template refresh above and the enrollment's change of studies (issue #875)."""
        self.ensure_one()
        GradeSubject = self.env['ems.grade_subject']
        kept = enrollments.filtered(lambda enrollment: GradeSubject._ems_has_scored_grades(
            self.id, enrollment.group_id.id, enrollment.subject_id.id))
        (enrollments - kept).unlink()
        if kept:
            items = kept.mapped(
                lambda enrollment: f"{enrollment.subject_id.display_name} ({enrollment.group_id.display_name})")
            self.message_post(body=Markup("<p>{}</p>").format(intro) + base.EmsBase.build_html_list(self, items))
        return kept

    def _ems_check_study_matches_enrollment(self, values):
        """Issue #875: a student with a confirmed enrollment in force only takes that enrollment's
        study, whether written directly or through a main group (`values` already carries the study a
        group implies, see _compute_group_data). Changing it goes through the enrollment's "Change
        studies" wizard, which moves both together. System flows (sudo) place students themselves;
        students whose enrollment isn't managed in EMS are not affected."""
        study_id = values.get('study_id')
        if self.env.su or not study_id:
            return
        for partner in self.filtered(lambda partner: partner.contact_type == 'student'):
            enrollment = partner._ems_enrollment_in_force()
            if enrollment.state == 'sale' and enrollment.ems_study_id and enrollment.ems_study_id.id != study_id:
                raise UserError(_(
                    "%(student)s is enrolled in %(study)s (%(enrollment)s). To move them to another study, "
                    "use \"Change studies\" on that enrollment: it updates the enrollment and the student together.",
                    student=partner.display_name, study=enrollment.ems_study_id.display_name,
                    enrollment=enrollment.name,
                ))

    @api.model
    def _ems_auto_group_for_study(self, study_id):
        """First ems.group alphabetically for the given study (or an empty recordset if
        study_id is falsy or no group exists yet for it) - no course filter needed: a main
        group's own name is built as study.acronym + course + acronym (see
        ems.group._compute_name), so ordering by name within the study already lands on its
        lowest course first. Shared by write()'s and create()'s own study_id-driven
        main_group_id auto-placement - see both callers for the full placement rationale."""
        if not study_id:
            return self.env['ems.group']
        return self.env['ems.group'].search([('study_id', '=', study_id)], order='name', limit=1)

    def _compute_group_data(self, values):
        # Avoids incongruences between the main_group, level and studies.     
        if 'main_group_id' in values and values.get('main_group_id'):   
            group = self.env["ems.group"].search([("id", "=", values.get('main_group_id'))]) or False                 
            values["level_id"] = group.level_id.id
            values["study_id"] = group.study_id.id

        elif 'study_id' in values and values.get('study_id'):
            study = self.env["ems.study"].search([("id", "=", values.get('study_id'))]) or False            
            values["level_id"] = study.level_id.id

    def _get_read_only_user(self):
        is_admin = base.EmsBase.get_user_is_admin(self)
        is_secretary = base.EmsBase.get_user_is_secretary(self)
        is_head_of_studies = base.EmsBase.get_user_is_head_of_studies(self)
        return not (is_admin or is_secretary or is_head_of_studies or self._user_is_tutor_of_record())

    @api.depends('tutor_id')
    @api.depends_context('uid')
    def _compute_can_see_benefits(self):
        for partner in self:
            partner.can_see_benefits = partner._ems_sees_student_detail(BENEFITS_GROUPS)

    @api.depends('tutor_id')
    @api.depends_context('uid')
    def _compute_can_see_special_needs(self):
        for partner in self:
            partner.can_see_special_needs = partner._ems_sees_student_detail(SPECIAL_NEEDS_GROUPS)

    def _ems_sees_student_detail(self, groups):
        """Whether the current user sees a detail of this student kept to `groups` and to the
        student's tutor scope. The tutor is the saved one: a form's unsaved values reach the server
        in onchange(), where a changed tutor would open any student's data."""
        self.ensure_one()
        user = self.env.user
        return (any(user.has_group(group) for group in groups)
                or base.EmsBase.user_acts_as_tutor(self, self._origin.tutor_id))

    @api.depends('stored_special_needs', 'can_see_special_needs')
    @api.depends_context('uid')
    def _compute_special_needs(self):
        for partner in self:
            partner.special_needs = partner.can_see_special_needs and partner.stored_special_needs

    def _inverse_special_needs(self):
        if not all(partner._ems_sees_student_detail(SPECIAL_NEEDS_GROUPS) for partner in self):
            raise AccessError(_("You can only change the specific educational support needs of your own students."))
        for special_needs, partners in self.grouped('special_needs').items():
            partners.sudo().stored_special_needs = special_needs

    def _search_special_needs(self, operator, value):
        return self._ems_search_student_detail('stored_special_needs', SPECIAL_NEEDS_GROUPS, operator, value)

    @api.depends('stored_special_needs')
    def _compute_has_special_needs(self):
        for partner in self:
            partner.has_special_needs = bool(partner.stored_special_needs)

    @api.depends('stored_benefit_status', 'can_see_benefits')
    @api.depends_context('uid')
    def _compute_benefit_status(self):
        for partner in self:
            partner.benefit_status = partner.can_see_benefits and partner.stored_benefit_status

    def _search_benefit_status(self, operator, value):
        return self._ems_search_student_detail('stored_benefit_status', BENEFITS_GROUPS, operator, value)

    @api.model
    def _ems_search_student_detail(self, stored_field, groups, operator, value):
        """Search on what _ems_sees_student_detail() lets the user see of `stored_field`: a student
        whose detail is hidden from them matches as one without a value, so a search never tells it."""
        if operator not in ('=', '!=', 'in', 'not in'):
            raise UserError(_("This field can only be searched by its exact values."))
        values = value if isinstance(value, (list, tuple, set)) else [value]
        keys = [key for key, __ in self._fields[stored_field].selection]
        negative = operator in ('!=', 'not in')
        matched = [key for key in keys if (key in values) != negative]
        empty_matches = any(not key for key in values) != negative
        user = self.env.user
        scope = ([] if any(user.has_group(group) for group in groups)
                 else [('tutor_id.tutor_scope_user_ids', '=', user.id)])
        visible_keys = [key for key in keys if key not in matched] if empty_matches else matched
        # As the superuser: the user may hold no access to the stored field.
        visible = self.sudo().with_context(active_test=False)._search(scope + [(stored_field, 'in', visible_keys)])
        return [('id', 'not in' if empty_matches else 'in', visible)]

    @api.depends('contact_type', 'tutor_id')
    @api.depends_context('uid')
    def _compute_student_action_rights(self):
        portal = self.env['ems.portal.access.wizard']
        scope = self.env['ems.student.scope.mixin']
        for partner in self:
            is_student = partner.contact_type in ('student', 'applicant')
            partner.can_manage_portal_access = is_student and portal._user_can_manage(partner)
            partner.can_send_student_requests = is_student and scope._scope_acts_on_student(partner)

    @api.depends('contact_type', 'exit_type', 'exit_course_id')
    @api.depends_context('uid')
    def _compute_can_undo_withdrawal(self):
        can_register = self._ems_user_can_register_exits()
        for partner in self:
            partner.can_undo_withdrawal = can_register and bool(partner._ems_withdrawal_undo_order())

    @api.depends('tutor_id')
    @api.depends_context('uid')
    def _compute_can_see_documents(self):
        can_add = self.env['ems.student.document'].has_access('create')
        for partner in self:
            partner.can_see_documents = partner._ems_sees_student_detail(DOCUMENTS_GROUPS)
            partner.can_add_documents = can_add

    @api.depends('tutor_id')
    @api.depends_context('uid')
    def _compute_private_notes(self):
        notes = {note.partner_id.id: note.notes for note in self.env['ems.student.private_note'].sudo().search(
            [('partner_id', 'in', self._origin.ids)])}
        for partner in self:
            partner.can_access_private_notes = partner._ems_can_access_private_notes()
            partner.private_notes = partner.can_access_private_notes and notes.get(partner._origin.id, False)

    def _ems_can_access_private_notes(self):
        self.ensure_one()
        return self.env.su or self._ems_sees_student_detail(PRIVATE_NOTES_GROUPS)

    def _ems_store_private_notes(self, notes):
        PrivateNote = self.env['ems.student.private_note'].sudo()
        for partner in self:
            if not partner._ems_can_access_private_notes():
                raise AccessError(_(
                    "Only the student's tutor, the chiefs above them, the guidance and coexistence teams "
                    "and the academic administrators can change the private notes of %(name)s.",
                    name=partner.display_name))
            note = PrivateNote.search([('partner_id', '=', partner.id)])
            if note:
                note.notes = notes
            elif notes:
                PrivateNote.create({'partner_id': partner.id, 'notes': notes})
        # Stored outside res.partner, so nothing else tells the ORM this compute is stale.
        self.invalidate_recordset(['private_notes'])

    @api.depends_context('uid')
    def _compute_can_edit(self):
        # The private notes are written on their own path (_ems_store_private_notes), which needs
        # no write access on the student: keep the form editable for whoever may change them.
        super()._compute_can_edit()
        for partner in self.filtered(lambda p: not p.can_edit and p.id and p.contact_type == 'student'):
            partner.can_edit = partner._ems_can_access_private_notes()

    def _ems_check_orientation_write(self, values):
        """The field-level half of 'rule_contact_orientation_special_needs' (issue #465).

        That rule lets guidance write every student and applicant, because an ir.rule cannot name
        fields; this closes it back down to ORIENTATION_WRITABLE_FIELDS on the records guidance
        reaches only through that rule - the ones its user is neither admin, secretary, Head of
        Studies nor tutor of. Same pattern as hr.leave._ems_check_own_approved_write().
        """
        if self.env.su or not (values.keys() - ORIENTATION_WRITABLE_FIELDS):
            return
        if not self.env.user.has_group('ems.group_orientation') or not self._get_read_only_user():
            return
        blocked = self.filtered(
            lambda partner: partner.contact_type in ('student', 'applicant') and not partner._user_is_tutor_of_record())
        if blocked:
            raise AccessError(_(
                "As a member of the guidance team you can only change a student's specific educational support needs."))

    def _user_is_tutor_of_record(self):
        # True when the current user is a tutor of this student, or a tutor of a
        # student related to this family contact (so tutors can also edit the
        # profiles of their students' parents/legal guardians).
        return any(base.EmsBase.user_acts_as_tutor(self, tutor)
                   for tutor in self.tutor_id | self.relation_all_ids.other_partner_id.tutor_id)

    def _get_is_tutor_readonly(self):
        # True only when the user acts as tutor of this student (the tutor or a chief above them,
        # see hr.employee.tutor_scope_user_ids) and is NOT admin/secretary/HoS.
        # Used to make non-contact fields read-only for tutors while admin/secretary/HoS
        # keep full edit access.
        is_admin = base.EmsBase.get_user_is_admin(self)
        is_secretary = base.EmsBase.get_user_is_secretary(self)
        is_head_of_studies = base.EmsBase.get_user_is_head_of_studies(self)
        if is_admin or is_secretary or is_head_of_studies:
            return False
        return base.EmsBase.user_acts_as_tutor(self, self.tutor_id)

    def open_form(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': self.id,
            'view_id': self.env.ref('ems.view_contact_form').id,
            'view_mode': 'form',
        }

    def action_open_relation_wizard(self):
        wizard = self.env['ems.contact.relation.wizard'].create({
            'student_id': self.id,
            'street': self.street,
            'street2': self.street2,
            'city': self.city,
            'state_id': self.state_id.id,
            'zip': self.zip,
            'country_id': self.country_id.id,
        })
        return {
            'name': _('New student contact'),
            'type': 'ir.actions.act_window',
            'res_model': 'ems.contact.relation.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }