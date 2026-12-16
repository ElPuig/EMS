# -*- coding: utf-8 -*-

from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date

from .application import STAFF_ACTIVITIES
from .call import PROJECTS
from .payee import check_prefinancing_percent
from .records import check_upload
from .workflow import check_applicant_action, check_kept, check_workflow_create, check_workflow_write

# A mobility still going on: its place is held and a graduate keeps the portal (issue #687).
OPEN_STATES = ('choosing', 'preparing')

STAGES = [('preparation', "Before leaving"), ('return', "On return")]
PROPOSAL_FIELDS = ('proposal_activity', 'proposal_host', 'proposal_contact', 'proposal_country_id', 'proposal_city',
                   'proposal_date_start', 'proposal_date_end', 'proposal_notes')
# What the Direction writes on a staff proposal before validating or rejecting it.
DECISION_FIELDS = {'decision_note'}
# A KA131-HED stay of this many days or fewer is a short blended mobility: it has a virtual component.
SHORT_BLENDED_MAX_DAYS = 30
# Audit D-8: days after the end of the stay to answer the EU Survey, unless the team sets another deadline.
EU_SURVEY_DAYS = 30
# A student's stay: curricular work placement (sBID, with academic recognition), or not.
PLACEMENT_TYPES = [('curricular', "Curricular work placement (sBID)"), ('extracurricular', "Extracurricular"),
                   ('graduate', "Recent graduate")]
TASK_REQUIREMENTS = [('required', "Required"), ('optional', "Optional"),
                     ('short_blended', "Short blended mobilities only")]


def host_place_vals(record, host):
    """Issue #788 (13.6): the host entity's country and city for a mobility (or the agreed
    destination's dialog) that has none yet, so they are not written twice."""
    return {**({'country_id': host.country_id} if host.country_id and not record.country_id else {}),
            **({'city': host.city} if host.city and not record.city else {})}


class EmsErasmusDestination(models.Model):
    """Issue #687 - a destination the centre offers in a modality of a students' call, with its
    places and the levels it suits (art. 15 of the students' call)."""
    _name = 'ems.erasmus.destination'
    _description = 'Erasmus+ destination'
    _order = 'call_id, modality_id, sequence, id'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    modality_id = fields.Many2one(string="Modality", comodel_name='ems.erasmus.call.modality', required=True,
                                  ondelete='cascade', domain="[('call_id', '=', call_id)]")
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Name", required=True)
    country_id = fields.Many2one(string="Country", comodel_name='res.country')
    city = fields.Char(string="City")
    places = fields.Integer(string="Places")
    level_ids = fields.Many2many(string="Levels", comodel_name='ems.level',
                                 help="The levels whose students this destination suits. Empty: every level of the "
                                      "modality.")
    date_start = fields.Date(string="Start")
    date_end = fields.Date(string="End")
    host_partner_ids = fields.Many2many(string="Host entities", comodel_name='res.partner',
                                        domain="[('is_erasmus_host', '=', True)]")
    notes = fields.Text(string="Notes", help="Shown to the students when they choose.")
    mobility_ids = fields.One2many(string="Mobilities", comodel_name='ems.erasmus.mobility',
                                   inverse_name='destination_id')
    free_places = fields.Integer(string="Free places", compute='_compute_free_places')

    @api.depends('places', 'mobility_ids.state')
    def _compute_free_places(self):
        for destination in self:
            taken = destination.mobility_ids.filtered(lambda mobility: mobility.state != 'cancelled')
            destination.free_places = destination.places - len(taken)

    @api.constrains('modality_id', 'call_id')
    def _check_modality(self):
        for destination in self:
            if destination.modality_id.call_id != destination.call_id:
                raise ValidationError(_("A destination belongs to a modality of its own call."))

    def _ems_offer_label(self):
        """The destination as a student reads it before accepting a place: where, when and how
        many places, so they know what they may get when their turn to choose comes."""
        self.ensure_one()
        where = ', '.join(part for part in (self.city, self.country_id.name) if part)
        label = f"{self.name} ({where})" if where else self.name
        if self.date_start and self.date_end:
            label = f"{label}, {format_date(self.env, self.date_start)} - {format_date(self.env, self.date_end)}"
        if self.places == 1:
            return _("%(destination)s: 1 place", destination=label)
        return _("%(destination)s: %(places)s places", destination=label, places=self.places)

    def _ems_suits(self, mobility):
        """Free and suitable for `mobility`'s level and modality."""
        self.ensure_one()
        return (self.modality_id == mobility.modality_id and self.free_places > 0
                and (not self.level_ids or mobility.level_id in self.level_ids))


class EmsErasmusCallTask(models.Model):
    """Issue #687 - a step of the checklist of a mobility that is not a document (preparation
    sessions, OLS, EU Survey...), for every modality or only some."""
    _name = 'ems.erasmus.call.task'
    _description = 'Erasmus+ call checklist step'
    _order = 'call_id, stage, sequence, id'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Name", required=True, translate=True)
    stage = fields.Selection(string="When", selection=STAGES, required=True, default='preparation')
    requirement = fields.Selection(string="Requirement", selection=TASK_REQUIREMENTS, required=True, default='required',
                                   help="Short blended mobilities only: KA131-HED stays of 30 days or fewer (e.g. "
                                        "the virtual component).")
    modality_ids = fields.Many2many(string="Only for modalities", comodel_name='ems.erasmus.call.modality',
                                    domain="[('call_id', '=', call_id)]", help="Empty: every modality.")
    project = fields.Selection(string="Only for project", selection=PROJECTS,
                               help="Only for the modalities of this project. Empty: both projects.")
    description = fields.Text(string="Instructions", translate=True, help="Shown to the participant on the portal.")


class EmsErasmusMobility(models.Model):
    """Issue #687 - what happens after a place is accepted: the destination (chosen by turns on the
    portal, or an own proposal the Erasmus team validates; for staff, the activity the Director
    validates), the host entity and dates, and the documents and checklist before leaving and on
    return. See docs/en/developers/erasmus/erasmus.md."""
    _name = 'ems.erasmus.mobility'
    _description = 'Erasmus+ mobility'
    _inherit = ['ems.base', 'ems.erasmus.commitment', 'ems.erasmus.eu.survey', 'ems.erasmus.payee']
    _ems_commitment_guardian_template = 'ems.email_template_erasmus_commitment_guardian'
    _order = 'call_id desc, modality_id, rank, id'
    _sql_constraints = [
        ('application_unique', 'unique(application_id)', "An application has only one mobility."),
    ]

    application_id = fields.Many2one(string="Application", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='restrict', index=True, readonly=True)
    call_id = fields.Many2one(string="Call", related='application_id.call_id', store=True, index=True)
    audience = fields.Selection(string="Applicants", related='application_id.audience', store=True)
    partner_id = fields.Many2one(string="Participant", related='application_id.partner_id', store=True, index=True)
    modality_id = fields.Many2one(string="Modality", related='application_id.modality_id', store=True)
    rank = fields.Integer(string="Rank", related='application_id.rank', store=True)
    level_id = fields.Many2one(string="Level", comodel_name='ems.level', readonly=True,
                               help="The participant's level when the place was accepted: which destinations suit.")
    state = fields.Selection(string="State", required=True, default='choosing', tracking=True, readonly=True,
                             selection=[('choosing', "Defining the mobility"), ('preparing', "Preparing"),
                                        ('done', "Closed"), ('cancelled', "Cancelled")])
    # Issue #785 (5.5, 5.7): what the status bar shows. "Preparing" covered everything from the
    # destination to the closing; the stay and the return come from the dates, refreshed daily by
    # _cron_update_phase (stored, so the lists and the kanban can group by it).
    phase = fields.Selection(string="Phase", compute='_compute_phase', store=True, index=True,
                             selection=[('choosing', "Defining"), ('preparing', "Preparation"),
                                        ('stay', "Mobility stay"), ('return', "Return home"), ('done', "Closed"),
                                        ('cancelled', "Cancelled")])
    cancel_reason = fields.Text(string="Reason for cancelling", tracking=True)

    # Students: destination choice by turns (art. 15).
    destination_id = fields.Many2one(string="Destination", comodel_name='ems.erasmus.destination', readonly=True,
                                     tracking=True, domain="[('call_id', '=', call_id)]")
    turn_deadline = fields.Datetime(string="Choose before", readonly=True,
                                    help="Set while it is this participant's turn to choose the destination.")
    turn_missed = fields.Boolean(string="Missed their turn", readonly=True,
                                 help="Did not choose in their turn: chooses among the destinations left once the "
                                      "others have chosen.")
    free_choice = fields.Boolean(string="Choosing among what is left", readonly=True,
                                 help="Missed their turn and the others have already chosen: can choose any destination "
                                      "still free, without a deadline.")

    # Own proposal (students) or the activity proposal (staff), and its decision.
    proposal_state = fields.Selection(string="Proposal", readonly=True, tracking=True, selection=[
        ('pending', "Waiting for validation"), ('validated', "Validated"), ('rejected', "Not validated")])
    proposal_activity = fields.Selection(string="Proposed activity", selection=STAFF_ACTIVITIES)
    proposal_host = fields.Char(string="Proposed host entity or course")
    proposal_contact = fields.Char(string="Host contact", help="Name and email of the person at the host entity.")
    proposal_country_id = fields.Many2one(string="Proposed country", comodel_name='res.country')
    proposal_city = fields.Char(string="Proposed city")
    proposal_date_start = fields.Date(string="Proposed start")
    proposal_date_end = fields.Date(string="Proposed end")
    proposal_notes = fields.Text(string="Proposal notes")
    proposal_attachment_ids = fields.Many2many(string="Proposal files", comodel_name='ir.attachment',
                                               relation='ems_erasmus_mobility_proposal_attachment_rel',
                                               help="Students: the host entity's written commitment.")
    proposal_date = fields.Datetime(string="Proposal sent on", readonly=True)
    decision_note = fields.Text(string="Comment on the decision",
                                help="Required to reject a proposal, optional to validate it; the participant reads "
                                     "it on the portal and in the email.")
    decided_by_id = fields.Many2one(string="Decided by", comodel_name='res.users', readonly=True)
    decision_date = fields.Datetime(string="Decided on", readonly=True)

    # The mobility as it will happen.
    country_id = fields.Many2one(string="Country", comodel_name='res.country', tracking=True)
    city = fields.Char(string="City", tracking=True)
    host_partner_id = fields.Many2one(string="Host entity", comodel_name='res.partner', tracking=True,
                                      domain="[('is_erasmus_host', '=', True)]")
    host_contact_id = fields.Many2one(string="Host contact person", comodel_name='res.partner',
                                      domain="[('parent_id', '=', host_partner_id)]")
    date_start = fields.Date(string="Start", tracking=True)
    date_end = fields.Date(string="End", tracking=True)
    # Issue #772: a student's comes from their modality; a staff member's, from the project assigned.
    project_kind = fields.Selection(string="Kind of project", selection=PROJECTS, compute='_compute_project_kind')
    placement_type = fields.Selection(
        string="Placement type", selection=PLACEMENT_TYPES, compute='_compute_placement_type', store=True,
        readonly=False, tracking=True,
        help="Students: a curricular work placement managed in sBID requires the sBID documents and, in KA131-HED, "
             "the recognition of ECTS credits; an extracurricular stay or a recent graduate's does not.")
    is_short_blended = fields.Boolean(
        string="Short blended mobility", compute='_compute_is_short_blended',
        help="KA131-HED stay of 30 days or fewer: it has a virtual component.")
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', tracking=True,
                                 domain="[('id', 'in', allowed_project_ids)]",
                                 help="The Erasmus+ project the mobility is charged to: CFGM on a KA121-VET project, "
                                      "CFGS on a KA131-HED one; staff, on one of the projects of the call's places.")
    allowed_project_ids = fields.Many2many(string="Possible projects", comodel_name='ems.erasmus.project',
                                           compute='_compute_allowed_project_ids')
    project_places = fields.Char(string="Places of the project", compute='_compute_project_places',
                                 help="Staff: the places of the assigned project still free in the call.")
    project_places_over = fields.Boolean(string="More mobilities than places", compute='_compute_project_places')
    destination_date = fields.Date(string="Destination set on", readonly=True,
                                   help="When the destination was chosen, agreed or validated: the documents before "
                                        "leaving are due counting from it.")

    document_ids = fields.One2many(string="Documents", comodel_name='ems.erasmus.application.document',
                                   inverse_name='mobility_id')
    task_ids = fields.One2many(string="Checklist", comodel_name='ems.erasmus.mobility.task',
                               inverse_name='mobility_id')
    self_assessment_ids = fields.One2many(string="Weekly self-assessments", comodel_name='ems.erasmus.self_assessment',
                                          inverse_name='mobility_id')
    self_assessment_progress = fields.Char(string="Self-assessments answered",
                                           compute='_compute_self_assessment_progress',
                                           help="Weeks answered out of the weeks of the stay.")
    leave_id = fields.Many2one(string="Training absence", comodel_name='hr.leave', readonly=True, copy=False,
                               help="Staff: the absence for training EMS requests for the dates the Direction "
                                    "validated, approved as any other absence.")
    leave_declaration = fields.Boolean(
        string="Responsible declaration", readonly=True,
        help="Staff: given when sending the proposal; it is the staff member's declaration on the absence for "
             "training EMS requests once the Direction validates the dates.")
    # Audit D-8: once the stay is over the participant answers the EU Survey (by default within 30 days)
    # and says so on the portal; the team validates it before closing the mobility.
    eu_survey_deadline = fields.Date(compute='_compute_eu_survey_deadline', store=True, readonly=False)
    # Issue #784 (5.7): the EU Survey only means something once the stay is over.
    stay_over = fields.Boolean(string="Stay over", compute='_compute_stay_over')
    # Issue #787 (5.3, 8.1): the step in progress and who has it, on top of the team's form.
    step_note = fields.Char(string="Current step", compute='_compute_step_note')
    # Issue #787 (5.12): the grant is copied by hand from the Beneficiary Module; nothing is calculated.
    grant_missing = fields.Boolean(string="Grant amount missing", compute='_compute_grant_missing')
    preparation_complete = fields.Boolean(string="Ready to leave", compute='_compute_complete')
    return_complete = fields.Boolean(string="Return complete", compute='_compute_complete')
    # The participant's record: every document of the call that applies, by category, and the
    # project's documents linked to the mobility (shared with others, never copied).
    application_document_ids = fields.One2many(string="From the application",
                                               comodel_name='ems.erasmus.application.document',
                                               compute='_compute_record',
                                               help="What the participant handed in with the application, part of "
                                                    "the record (data and authorisations).")
    record_missing = fields.Integer(string="Documents missing", compute='_compute_record',
                                    help="Required documents not complete yet: missing, pending review or needing "
                                         "changes.")
    record_progress = fields.Char(string="Record", compute='_compute_record',
                                  help="Required documents complete out of those required.")
    # Issue #784 (5.6, 8.6): one count, as a bar, red only when a document is past its deadline.
    record_done = fields.Integer(string="Complete documents", compute='_compute_record',
                                 help="Required documents complete out of those required.")
    record_total = fields.Integer(string="Required documents", compute='_compute_record')
    record_overdue = fields.Integer(string="Overdue", compute='_compute_record',
                                    help="Required documents not complete whose deadline has passed.")
    project_document_ids = fields.Many2many(string="Other documents", comodel_name='ems.erasmus.project.document',
                                            relation='ems_erasmus_project_document_mobility_rel',
                                            column1='ems_erasmus_mobility_id',
                                            column2='ems_erasmus_project_document_id',
                                            help="Documents of the project about this participant, added by the team, "
                                                 "shared with other participants when they are about several.")
    can_validate = fields.Boolean(string="Can validate the proposal", compute='_compute_can_validate')

    # Issue #697: the grant, the services the centre pays out of it, and what the Secretary transfers.
    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency', compute='_compute_currency_id')
    grant_amount = fields.Monetary(string="Grant", tracking=True,
                                   help="The participant's grant, as calculated in the Beneficiary Module.")
    prefinancing_percent = fields.Float(string="Before leaving (%)", default=80.0, tracking=True,
                                        help="Part of the grant paid before leaving; the rest, on return. 100: a "
                                             "single payment.")
    provision_ids = fields.One2many(string="Services paid directly by the centre", comodel_name='ems.erasmus.provision',
                                    inverse_name='mobility_id',
                                    help="What the centre pays directly out of the grant: flights, accommodation, "
                                         "course fees...")
    # compute_sudo: a teacher reads their own grant (issue #810) without access to the centre's
    # invoices, provisions or payments.
    provision_amount = fields.Monetary(string="Paid directly by the centre", compute='_compute_grant_net',
                                       compute_sudo=True)
    grant_net = fields.Monetary(string="To transfer", compute='_compute_grant_net',
                                compute_sudo=True,
                                help="The grant minus the services the centre pays directly. Below zero, the "
                                     "centre paid more than the grant: the project warns about it.")
    payment_ids = fields.One2many(string="Payments", comodel_name='ems.erasmus.payment', inverse_name='mobility_id')
    # Issue #790 (11.9): what has reached the person's account, and what is still to transfer.
    grant_paid = fields.Monetary(string="Transferred", compute='_compute_grant_paid', compute_sudo=True,
                                 help="What the Secretary has already transferred to the person's account.")
    grant_to_receive = fields.Monetary(string="Pending transfer", compute='_compute_grant_paid', compute_sudo=True,
                                       help="What is to transfer minus what has already been transferred.")
    # Issue #810: the teacher's own record, in words. Only what they hand in themselves counts:
    # neither what the Erasmus team uploads (or prepares for them to sign) nor the application's.
    staff_record_summary = fields.Char(string="Your documents", compute='_compute_staff_record')
    record_has_team_files = fields.Boolean(string="Has files from the team", compute='_compute_staff_record')
    record_has_comments = fields.Boolean(string="Has comments from the team", compute='_compute_staff_record')
    host_contact_email = fields.Char(string="Contact person's email", related='host_contact_id.email')

    def _ems_commitment_depends(self):
        return super()._ems_commitment_depends() + ['call_id.commitment_text', 'audience', 'partner_id.birth_date']

    def _ems_commitment_letter(self):
        """The call's annex 3."""
        return self.call_id.commitment_text

    def _ems_commitment_is_minor(self):
        return self.audience == 'student' and not self.partner_id.is_adult

    def _ems_commitment_open(self):
        return self.state in OPEN_STATES

    @api.depends('self_assessment_ids', 'date_start', 'date_end', 'call_id.self_assessment_question_ids')
    def _compute_self_assessment_progress(self):
        for mobility in self:
            weeks = mobility._ems_self_assessment_weeks()
            mobility.self_assessment_progress = f"{len(mobility.self_assessment_ids)} / {len(weeks)}" if weeks else False

    @api.depends('audience')
    def _compute_placement_type(self):
        """A student's stay is a curricular work placement unless the team says otherwise."""
        for mobility in self:
            mobility.placement_type = mobility.placement_type or (mobility.audience == 'student' and 'curricular')

    @api.depends('modality_id.project', 'project_id.kind')
    def _compute_project_kind(self):
        for mobility in self:
            mobility.project_kind = mobility.modality_id.project or mobility.project_id.kind

    @api.depends('audience', 'modality_id.project', 'call_id.project_place_ids.project_id')
    def _compute_allowed_project_ids(self):
        """Issue #772: a student's mobility, the active projects of its modality's kind; a staff
        member's, the projects of the call's places (read as superuser, the table is the team's)."""
        Project = self.env['ems.erasmus.project']
        by_kind = {kind: Project.search([('kind', '=', kind)]) for kind in set(self.modality_id.mapped('project'))}
        for mobility in self:
            mobility.allowed_project_ids = mobility.call_id.sudo().project_place_ids.project_id \
                if mobility.audience == 'staff' else by_kind.get(mobility.modality_id.project, Project)

    @api.depends('audience', 'project_id', 'call_id.project_place_ids.places', 'call_id.mobility_ids.project_id',
                 'call_id.mobility_ids.state')
    def _compute_project_places(self):
        """Issue #772: e.g. "2026-VET: 1 place left of 2", and whether the project has more
        mobilities assigned than places."""
        for mobility in self:
            line = mobility.audience == 'staff' and mobility.call_id.sudo().project_place_ids.filtered(
                lambda line: line.project_id == mobility.project_id)[:1]
            if not line:
                mobility.update({'project_places': False, 'project_places_over': False})
                continue
            left = line.places - line.assigned_count
            mobility.project_places = _("%(project)s: %(left)s of %(places)s places left", project=line.project_id.display_name,
                                        left=max(left, 0), places=line.places)
            mobility.project_places_over = left < 0

    @api.depends('project_kind', 'date_start', 'date_end')
    def _compute_is_short_blended(self):
        for mobility in self:
            mobility.is_short_blended = bool(
                mobility.project_kind == 'ka131_hed' and mobility.date_start and mobility.date_end
                and (mobility.date_end - mobility.date_start).days + 1 <= SHORT_BLENDED_MAX_DAYS)

    @api.depends('date_end')
    def _compute_eu_survey_deadline(self):
        for mobility in self:
            mobility.eu_survey_deadline = mobility.date_end and mobility.date_end + timedelta(days=EU_SURVEY_DAYS)

    @api.depends('document_ids.file_state', 'task_ids.done', 'task_ids.is_required', 'commitment_pending',
                 'commitment_guardian_pending')
    def _compute_complete(self):
        """A document the team provides is complete once it is uploaded; the others, once valid
        (`file_state`). Before leaving, the commitment letter must be signed too (also by the family
        of a minor)."""
        for mobility in self:
            for stage in ('preparation', 'return'):
                lines = mobility.document_ids.filtered(lambda line: line.stage == stage and line.is_required)
                tasks = mobility.task_ids.filtered(lambda task: task.stage == stage and task.is_required)
                mobility[f'{stage}_complete'] = (
                    all(line.file_state == 'complete' for line in lines)
                    and all(tasks.mapped('done'))
                    and not (stage == 'preparation'
                             and (mobility.commitment_pending or mobility.commitment_guardian_pending)))

    @api.depends('state', 'date_start', 'date_end')
    def _compute_phase(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        for mobility in self:
            phase = mobility.state
            if phase == 'preparing' and mobility.date_end and mobility.date_end < today:
                phase = 'return'
            elif phase == 'preparing' and mobility.date_start and mobility.date_start <= today:
                phase = 'stay'
            mobility.phase = phase

    @api.depends('state', 'phase', 'proposal_state', 'turn_deadline', 'turn_missed', 'free_choice',
                 'call_id.choice_open', 'commitment_pending', 'eu_survey_state', 'document_ids.todo_state')
    def _compute_step_note(self):
        for mobility in self:
            mobility.step_note = mobility._ems_step_note()

    def _ems_step_note(self):
        """What the mobility is waiting for and who has it, in the team's words (issue #787)."""
        self.ensure_one()
        phase = self.phase
        if phase in ('done', 'cancelled'):
            return False
        if phase == 'choosing':
            if self.proposal_state == 'pending':
                return (_("Waiting for the Direction to validate the proposed activity.") if self.audience == 'staff'
                        else _("Own proposal waiting for the Erasmus team to validate it."))
            if self.audience == 'staff':
                return (_("Waiting for the participant to send a new activity proposal.")
                        if self.proposal_state == 'rejected'
                        else _("Waiting for the participant to propose the activity."))
            if self.turn_deadline:
                return _("Their turn to choose the destination, until %s.",
                         self.call_id._ems_local_format(self.turn_deadline))
            if self.free_choice:
                return _("Choosing among the destinations left, with no deadline.")
            if self.turn_missed:
                return _("Missed their turn: chooses among the destinations left once the others have chosen.")
            if not self.call_id.choice_open:
                return _("Waiting for the destination choice to open.")
            return _("Waiting for their turn to choose the destination.")
        lines = self.document_ids
        participant = lines.filtered(lambda line: line.todo_state in ('missing', 'needs_change')
                                     and line.handled_by == 'participant')
        team = lines.filtered(lambda line: line.todo_state in ('missing', 'needs_change')
                              and line.handled_by != 'participant')
        review = lines.filtered(lambda line: line.todo_state == 'to_review')
        parts = []
        if self.commitment_pending:
            parts.append(_("the participant has to sign the commitment letter"))
        if participant:
            parts.append(_("%s documents missing from the participant", len(participant)))
        if team:
            parts.append(_("%s documents for the Erasmus team to upload", len(team)))
        if review:
            parts.append(_("%s documents to review", len(review)))
        if phase == 'return' and self.eu_survey_state == 'pending':
            parts.append(_("the participant has to answer the EU Survey"))
        elif phase == 'return' and self.eu_survey_state == 'done':
            parts.append(_("the EU Survey to validate"))
        if parts:
            return _("Pending: %s.", ", ".join(parts))
        if phase == 'preparing':
            return _("Ready to leave.")
        if phase == 'stay':
            return _("Stay in progress.")
        return _("Back home: check that nothing is left to pay and close the mobility.")

    @api.depends('state', 'country_id', 'destination_id', 'grant_amount')
    def _compute_grant_missing(self):
        for mobility in self:
            mobility.grant_missing = (mobility.state in OPEN_STATES and bool(mobility.country_id or mobility.destination_id)
                                      and not mobility.grant_amount)

    @api.depends('date_end', 'state')
    def _compute_stay_over(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        for mobility in self:
            mobility.stay_over = mobility.state == 'done' or bool(mobility.date_end and mobility.date_end < today)

    @api.depends('application_id.document_ids.file_state', 'document_ids.file_state')
    def _compute_record(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        for mobility in self:
            lines = mobility._ems_record_lines()
            required = lines.filtered('is_required')
            pending = required.filtered(lambda line: line.file_state != 'complete')
            mobility.application_document_ids = lines - mobility.document_ids
            mobility.record_missing = len(pending)
            mobility.record_total = len(required)
            mobility.record_done = len(required) - len(pending)
            mobility.record_progress = f"{mobility.record_done} / {len(required)}"
            mobility.record_overdue = len(pending.filtered(lambda line: line.deadline and line.deadline < today))

    def _ems_record_lines(self):
        """The documents of the participant's record for this mobility: those of the application and
        those of the mobility, never another mobility's."""
        self.ensure_one()
        application = self.application_id.document_ids.filtered(lambda line: line.stage == 'application')
        # _origin: in a form not saved yet (e.g. the project's Economy tab) the lines are new records.
        return (application | self.document_ids).sorted(
            lambda line: (line.file_category or '', line.sequence, line._origin.id or 0))

    @api.constrains('project_id', 'modality_id')
    def _check_project(self):
        for mobility in self:
            # Issue #772: a staff member goes on one of the projects of the call's places.
            if mobility.audience == 'staff' and mobility.project_id and \
                    mobility.project_id not in mobility.call_id.sudo().project_place_ids.project_id:
                raise ValidationError(_("The mobility of %s goes on one of the projects of the call's places.",
                                        mobility.partner_id.name))
            kind = mobility.modality_id.project
            if mobility.project_id and kind and mobility.project_id.kind != kind:
                raise ValidationError(_("The mobility of %(name)s goes on a %(kind)s project.", name=mobility.partner_id.name,
                                        kind=dict(self.env['ems.erasmus.project']._fields['kind'].selection)[kind]))

    def _compute_currency_id(self):
        self.currency_id = self.env.company.currency_id

    @api.depends('grant_amount', 'provision_ids.amount')
    def _compute_grant_net(self):
        for mobility in self:
            mobility.provision_amount = sum(mobility.provision_ids.mapped('amount'))
            mobility.grant_net = mobility.grant_amount - mobility.provision_amount

    @api.depends('grant_net', 'payment_ids.amount', 'payment_ids.state')
    def _compute_grant_paid(self):
        for mobility in self:
            mobility.grant_paid = sum(mobility.payment_ids.filtered(lambda payment: payment.state == 'paid')
                                      .mapped('amount'))
            mobility.grant_to_receive = max(mobility.grant_net - mobility.grant_paid, 0.0)

    @api.depends('document_ids.is_required', 'document_ids.handled_by', 'document_ids.file_state',
                 'document_ids.prepared_attachment_ids', 'document_ids.review_comment')
    def _compute_staff_record(self):
        for mobility in self:
            lines = mobility.document_ids
            own = lines.filtered(lambda line: line.is_required and line.handled_by == 'participant')
            handed_in = own.filtered(lambda line: line.file_state in ('to_review', 'complete'))
            mobility.staff_record_summary = _("You have handed in %(done)s of %(total)s",
                                              done=len(handed_in), total=len(own)) if own else _("Nothing to hand in")
            mobility.record_has_team_files = bool(lines.prepared_attachment_ids)
            mobility.record_has_comments = any(lines.mapped('review_comment'))

    def _ems_payee_depends(self):
        return super()._ems_payee_depends() + ['payment_ids.kind', 'grant_amount']

    @api.onchange('host_partner_id')
    def _onchange_host_partner_id(self):
        """Issue #697: the host entity's tutor, when it has only one contact; issue #788 (13.6): its
        country and city, when the mobility has none yet."""
        if self.host_contact_id.parent_id != self.host_partner_id:
            self.host_contact_id = self._ems_single_contact(self.host_partner_id)
        self.update(host_place_vals(self, self.host_partner_id))

    @api.constrains('prefinancing_percent')
    def _check_prefinancing_percent(self):
        check_prefinancing_percent(self)

    @api.depends_context('uid')
    @api.depends('audience')
    def _compute_can_validate(self):
        for mobility in self:
            mobility.can_validate = mobility._ems_can_validate()

    @api.depends_context('ems_mobility_short_name')
    def _compute_display_name(self):
        # Issue #784 (5.4): the team's screens name a mobility by its participant only; the call is
        # on the form already (and in the breadcrumb, through the call's button).
        short = self.env.context.get('ems_mobility_short_name')
        for mobility in self:
            mobility.display_name = (mobility.partner_id.name if short else
                                     f"{mobility.partner_id.name} - {mobility.call_id.name}")

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        mobilities = super().create(vals_list)
        mobilities._ems_fill_project()
        return mobilities

    def write(self, vals):
        """The state, the destination, the decision on a proposal and the commitment letter's
        signatures only change through the actions (ems.erasmus.workflow, audit R-25)."""
        check_workflow_write(self, vals)
        if not self.env.su:
            touched = set(vals)
            if touched & DECISION_FIELDS and not (self._ems_can_manage() or all(
                    mobility._ems_can_validate() for mobility in self)):
                raise AccessError(_("Only who validates the proposal writes the reason of the decision."))
            if touched - DECISION_FIELDS and not self._ems_can_manage():
                raise AccessError(_("Only the Erasmus team changes a mobility."))
        result = super().write(vals)
        if {'date_start', 'date_end', 'state'} & set(vals):
            self._ems_sync_training_leave()
        if 'project_id' in vals:
            # Issue #772: a staff member's project, assigned after selection, brings its documents.
            self.filtered(lambda mobility: mobility.audience == 'staff')._ems_sync_open_requirements()
        return result

    def unlink(self):
        """A mobility with evidence (a file, a signature, a self-assessment, a payment) is cancelled,
        never deleted: its documents would go in cascade (audit R-01)."""
        check_kept(self, self.filtered(lambda mobility: mobility._ems_has_evidence()))
        return super().unlink()

    def _ems_has_evidence(self):
        self.ensure_one()
        mobility = self.sudo()
        return bool(mobility.document_ids._ems_evidence() or mobility.commitment_signed_date
                    or mobility.commitment_guardian_signed_date or mobility.commitment_version_ids
                    or mobility.self_assessment_ids or mobility.payment_ids or mobility.proposal_attachment_ids)

    # --- creation ----------------------------------------------------------------------------

    @api.model
    def _ems_create_for(self, applications):
        """A mobility for each application whose place was just accepted. Staff start with a
        proposal from their application (its two proposals in the notes, the country named in A),
        which they complete with the exact entity and dates and send to the Direction from the
        portal."""
        mobilities = self.sudo().create([{
            'application_id': application.id,
            'level_id': application.partner_id.main_group_id.level_id.id,
            **(application.audience == 'staff' and {
                'proposal_notes': _("Proposal A: %(a)s\nProposal B: %(b)s", a=application.proposal_a or '',
                                    b=application.proposal_b or ''),
                'proposal_country_id': self._ems_country_in(application.proposal_a).id,
            } or {}),
        } for application in applications])
        mobilities._ems_sync_requirements()
        mobilities.call_id.filtered('choice_open')._ems_advance_choice()
        return mobilities

    @api.model
    def _ems_country_in(self, text):
        """The country named in `text` (the staff application's proposal A), in any of
        the installed languages, or none (the issue-#682 review)."""
        words = f" {' '.join((text or '').lower().replace(',', ' ').replace('(', ' ').replace(')', ' ').split())} "
        if not words.strip():
            return self.env['res.country']
        Country = self.env['res.country'].sudo()
        for lang in self.env['res.lang'].get_installed():
            for country in Country.with_context(lang=lang[0]).search([]):
                if f" {country.name.lower()} " in words:
                    return country.with_env(self.env)
        return self.env['res.country']

    def _ems_sync_requirements(self):
        """Add the preparation and return documents and checklist steps of the call that apply to
        the mobility's modality and are still missing. Never removes a line. Read as superuser: who
        validates a staff proposal doesn't see the confidential documents (the health card), and they
        were added again."""
        Line = self.env['ems.erasmus.application.document'].sudo()
        Task = self.env['ems.erasmus.mobility.task'].sudo()
        for mobility in self.sudo():
            call, modality, kind = mobility.call_id, mobility.modality_id, mobility.project_kind

            def applies(record):
                return (not record.modality_ids or modality in record.modality_ids) and \
                    (not record.project or record.project == kind)

            documents = call.preparation_document_ids.filtered(applies) - mobility.document_ids.call_document_id
            Line.create([{'application_id': mobility.application_id.id, 'mobility_id': mobility.id,
                          'call_document_id': document.id} for document in documents])
            tasks = call.task_ids.filtered(applies) - mobility.task_ids.call_task_id
            Task.create([{'mobility_id': mobility.id, 'call_task_id': task.id} for task in tasks])

    def action_open_application(self):
        """Issue #784 (5.4): the application, from the mobility's button."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'ems.erasmus.application',
                'res_id': self.application_id.id, 'views': [(False, 'form')]}

    def _ems_sync_open_requirements(self):
        """The documents and steps missing on the mobilities still going on, which it returns."""
        mobilities = self.filtered(lambda mobility: mobility.state in OPEN_STATES)
        mobilities._ems_sync_requirements()
        return mobilities

    def _ems_fill_project(self):
        """Issue #788 (5.14, 8.4): the project, when only one is possible (a single active project of
        the modality's kind; for staff, a single project among the call's places). With two or more
        (e.g. the agreements of two call years), the team chooses."""
        for mobility in self.sudo().filtered(lambda mobility: not mobility.project_id):
            if len(mobility.allowed_project_ids) == 1:
                mobility.project_id = mobility.allowed_project_ids

    # --- destination choice (students, art. 15) -----------------------------------------------

    def _ems_choosing(self):
        """Mobilities choosing a centre destination: not waiting for an own proposal's validation."""
        return self.filtered(lambda mobility: mobility.state == 'choosing' and mobility.audience == 'student'
                             and mobility.proposal_state != 'pending')

    def action_choose_destination(self, destination):
        """The participant chooses `destination` during their turn (portal)."""
        check_applicant_action(self)
        self.ensure_one()
        if not (self in self._ems_choosing() and (self.turn_deadline or self.free_choice)):
            raise UserError(_("It is not your turn to choose a destination."))
        if self.turn_deadline and self.turn_deadline <= self.call_id._ems_now():
            raise UserError(_("Your turn to choose has ended."))
        if not destination._ems_suits(self):
            raise UserError(_("This destination has no place for you."))
        self._ems_assign(destination)
        self.call_id._ems_advance_choice()

    @api.model
    def _ems_single_contact(self, host):
        """The host entity's tutor, when it has only one contact."""
        contacts = host.child_ids.filtered(lambda contact: contact.type == 'contact')
        return contacts if len(contacts) == 1 else contacts.browse()

    def _ems_assign(self, destination):
        """The destination's place, dates and, when it has only one, its host entity (and tutor)."""
        host = destination.host_partner_ids
        host_vals = {'host_partner_id': host.id, 'host_contact_id': self._ems_single_contact(host).id} \
            if len(host) == 1 else {}
        self._ems_set_state('preparing', destination_id=destination.id, turn_deadline=False,
                            country_id=destination.country_id.id, city=destination.city,
                            date_start=destination.date_start, date_end=destination.date_end, **host_vals)
        self._ems_send('ems.email_template_erasmus_mobility_assigned')

    def action_agree_destination(self):
        """The Erasmus team sets the destination it agreed with the participant (e.g. one through
        an intermediary organisation, when none of the centre's suited them, art. 15): the place,
        host entity and dates written on the mobility."""
        self._ems_check_manager()
        for mobility in self:
            # Issue #786 (8.2): staff propose their activity and the Direction validates it; setting it
            # here would skip that validation.
            if mobility.audience == 'staff':
                raise UserError(_("A staff member proposes their activity and the Direction validates it."))
            if mobility.state != 'choosing':
                raise UserError(_("The destination of %s is already set.", mobility.partner_id.name))
            if not mobility.country_id:
                raise UserError(_("Write the country of the destination first."))
        self._ems_activities_done()
        for mobility in self:
            mobility._ems_set_state('preparing', turn_deadline=False, free_choice=False,
                                    **(mobility.proposal_state == 'pending' and {'proposal_state': False} or {}))
        self._ems_send('ems.email_template_erasmus_mobility_assigned')
        self.call_id.filtered('choice_open')._ems_advance_choice()

    @api.model
    def _cron_update_phase(self):
        """Issue #785: a mobility in preparation enters its stay on its start date and its return the day
        after its end date. Only those whose phase the dates have overtaken are recomputed."""
        today = self.env['ems.datetime_utils'].get_local_today()
        mobilities = self.search([('state', '=', 'preparing'), '|',
                                  '&', ('phase', '=', 'preparing'), ('date_start', '<=', today),
                                  '&', ('phase', 'in', ('preparing', 'stay')), ('date_end', '<', today)])
        self.env.add_to_compute(self._fields['phase'], mobilities)
        mobilities.flush_recordset(['phase'])

    @api.model
    def _cron_expire_turns(self):
        """No answer in the turn: the turn passes to the next one, and this participant chooses
        among the destinations left once the others have chosen (art. 15). The place is kept."""
        self = self.with_env(self.env['res.company']._ems_centre_env())  # Issue #999: its history in the centre language
        Call = self.env['ems.erasmus.call']
        expired = self.sudo().search([('state', '=', 'choosing'), ('turn_deadline', '<=', Call._ems_now())])
        expired.write({'turn_deadline': False, 'turn_missed': True})
        for mobility in expired:
            mobility.chatter(_("No destination chosen in the turn: chooses among what is left at the end."))
        expired.call_id._ems_advance_choice()

    # --- proposals -----------------------------------------------------------------------------

    def _ems_can_change_proposal(self):
        """Staff can change a validated activity (another course, other dates) until it starts:
        the Direction validates the change again (issue #697)."""
        self.ensure_one()
        return self.audience == 'staff' and self.state == 'preparing' and self.proposal_state != 'pending' and (
            not self.date_start or self.date_start > self.env['ems.datetime_utils'].get_local_today())

    def _ems_can_renounce(self):
        """The participant can renounce the place until the stay starts (issue #786): once it has
        begun, ending it early is the Erasmus team's decision, with them."""
        self.ensure_one()
        return self.state in OPEN_STATES and self.phase in ('choosing', 'preparing')

    def _ems_portal_propose(self, values, files=(), declaration=False):
        """The participant sends a proposal: a student, their own destination with the host's
        written commitment; staff, their activity with its exact dates, again after a rejection,
        or a change of the validated one before it starts (it stays as validated until then)."""
        self.ensure_one()
        changing = self._ems_can_change_proposal()
        if not changing and (self.state != 'choosing' or self.proposal_state == 'pending'):
            raise UserError(_("You cannot send a proposal now."))
        values = {key: value for key, value in values.items() if key in PROPOSAL_FIELDS}
        if values.get('proposal_activity') not in (False, None, *dict(STAFF_ACTIVITIES)):
            raise UserError(_("Choose one of the activities of the call."))
        if not (values.get('proposal_host') and values.get('proposal_country_id')):
            raise UserError(_("Say the host entity and the country."))
        if self.audience == 'student' and not (files or self.proposal_attachment_ids):
            raise UserError(_("Upload the host entity's written commitment."))
        start, end = values.get('proposal_date_start'), values.get('proposal_date_end')
        if self.audience == 'staff' and not (start and end):
            raise UserError(_("Say the exact start and end dates."))
        if start and end and fields.Date.to_date(end) < fields.Date.to_date(start):
            raise UserError(_("The end date cannot be before the start date."))
        if self.audience == 'staff':
            if not declaration:
                raise UserError(_("Accept the responsible declaration first."))
            values['leave_declaration'] = True
        attachments = self.env['ir.attachment'].sudo().create([{
            'name': check_upload(name), 'raw': content, 'res_model': self._name, 'res_id': self.id} for name, content in files])
        self._ems_set_state(self.state if changing else 'choosing', **values, proposal_state='pending',
                            turn_deadline=False, proposal_date=fields.Datetime.now(), decision_note=False,
                            decided_by_id=False, decision_date=False,
                            proposal_attachment_ids=[(4, attachment.id) for attachment in attachments])
        self._ems_ask_validation()
        self.call_id._ems_advance_choice()

    def action_request_revalidation(self):
        """The Erasmus team changed a staff member's validated proposal in the backend: the
        Direction validates it again."""
        self._ems_check_manager()
        for mobility in self:
            if not mobility._ems_can_change_proposal():
                raise UserError(_("Only a staff activity already decided and not started yet is validated again."))
        self._ems_set_state('preparing', proposal_state='pending', proposal_date=fields.Datetime.now(),
                            decision_note=False, decided_by_id=False, decision_date=False)
        self._ems_ask_validation()

    def action_validate_proposal(self):
        for mobility in self:
            mobility._ems_check_decision()
        self._ems_activities_done()
        for mobility in self:
            mobility._ems_set_state('preparing', proposal_state='validated', decided_by_id=self.env.uid,
                                    decision_date=fields.Datetime.now(), country_id=mobility.proposal_country_id.id,
                                    city=mobility.proposal_city, date_start=mobility.proposal_date_start,
                                    date_end=mobility.proposal_date_end)
        self._ems_sync_requirements()
        staff = self.filtered(lambda mobility: mobility.audience == 'staff')
        staff._ems_send('ems.email_template_erasmus_proposal_validated')
        (self - staff)._ems_send('ems.email_template_erasmus_mobility_assigned')

    def action_reject_proposal(self):
        """Not validated, with a reason: a student goes back to the centre's destinations; staff
        propose another activity on the portal."""
        for mobility in self:
            mobility._ems_check_decision()
            if not (mobility.decision_note or '').strip():
                raise UserError(_("Write the reason of the decision first."))
        self._ems_activities_done()
        self.sudo().write({
            'proposal_state': 'rejected', 'decided_by_id': self.env.uid, 'decision_date': fields.Datetime.now()})
        self._ems_send('ems.email_template_erasmus_proposal_rejected')
        self.call_id.filtered('choice_open')._ems_advance_choice()

    def _ems_check_decision(self):
        self.ensure_one()
        if not self._ems_can_validate():
            raise AccessError(_("Only the Direction validates a staff activity, and the Erasmus team a student's "
                                "own destination."))
        if self.state not in ('choosing', 'preparing') or self.proposal_state != 'pending':
            raise UserError(_("There is no proposal waiting for validation."))

    def _ems_can_validate(self):
        """Staff activities: the call's Direction (staff call art. 4, `_ems_validators`); a
        student's own destination: the Erasmus team (students' call art. 15). The administrator,
        always."""
        self.ensure_one()
        user = self.env.user
        if self.env.su or user.has_group('ems.group_academic_admin'):
            return True
        if self.audience == 'staff':
            return user in self._ems_validators()
        return user.has_group('ems.group_erasmus')

    def _ems_validators(self):
        """Who validates the proposal. Staff: the call's Direction (`validator_ids`: the Director
        and the Head of Studies of FP, whatever the organisation chart says), never the participant
        themselves; without anyone, the administrators. Students: the Erasmus team."""
        self.ensure_one()
        if self.audience != 'staff':
            return self.env['ems.erasmus.call']._ems_erasmus_team()
        users = self.sudo().call_id.validator_ids - self.sudo().application_id.employee_id.user_id
        return users or self.env['res.users'].sudo().search(
            [('groups_id', '=', self.env.ref('ems.group_academic_admin').id), ('share', '=', False)])

    def _ems_ask_validation(self):
        activity_type = self.env.ref('mail.mail_activity_data_todo')
        for mobility in self:
            for user in mobility._ems_validators():
                mobility.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                    activity_type_id=activity_type.id, user_id=user.id,
                    summary=self.env['ems.base'].ems_elide(_("Erasmus+: validate the proposal of %s", mobility.partner_id.name)))

    def _ems_activities_done(self, everything=False):
        """The team's tasks on the mobility are done; the participant's own to-do of what is missing
        (`_ems_sync_documents_tasks`) stays, unless `everything` (the mobility is cancelled)."""
        activities = self.sudo().activity_ids
        if not everything:
            documents = self.env.ref('ems.mail_activity_erasmus_documents')
            activities = activities.filtered(lambda activity: activity.activity_type_id != documents)
        activities.action_feedback()

    # --- preparation and return ---------------------------------------------------------------

    @api.model
    def _cron_remind_documents(self):
        """Weekly: remind every participant preparing a mobility of the documents still missing or
        needing changes (the European Health Insurance Card above all), of the commitment letter
        still to sign and, during the stay, of the weekly self-assessments of the weeks already
        over (students by email, staff with a to-do, `_ems_sync_documents_tasks`); and the family of
        a minor, of the letter it has to sign too."""
        mobilities = self.sudo().search([('state', '=', 'preparing')])
        pending = mobilities.filtered(lambda mobility: mobility._ems_documents_to_correct()
                                      or mobility.commitment_pending or mobility._ems_self_assessments_missing())
        staff = pending.filtered(lambda mobility: mobility.audience == 'staff')
        (pending - staff)._ems_send('ems.email_template_erasmus_mobility_documents')
        staff._ems_sync_documents_tasks()
        mobilities._ems_remind_guardians()

    def _ems_sync_documents_tasks(self):
        """Staff (adriamt, 2026-11-03): instead of the weekly email, one to-do of their own on their
        mobility (which opens in their backend form, the 2026-11-04 review) listing what is still to
        hand in, refreshed every week; it goes away once nothing is (`self` being every staff
        mobility with something pending). Students keep the email: they only have the portal."""
        activity_type = self.env.ref('ems.mail_activity_erasmus_documents')
        Activity = self.env['mail.activity'].sudo()
        tasks = Activity.search([('activity_type_id', '=', activity_type.id), ('res_model', '=', self._name)])
        by_mobility = {(task.res_id, task.user_id.id): task for task in tasks}
        kept = Activity
        for mobility in self:
            user = mobility.application_id.employee_id.user_id
            if not user:
                continue
            # In the staff member's language: the weekly cron runs as the system user (English).
            local = mobility.with_context(lang=user.lang or self.env.lang)
            note = local._ems_documents_task_note()
            deadlines = mobility._ems_documents_to_correct().filtered('deadline').mapped('deadline')
            task = by_mobility.get((mobility.id, user.id))
            if task:
                task.write({'note': note, 'date_deadline': min(deadlines) if deadlines else task.date_deadline})
            else:
                task = mobility.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                    activity_type_id=activity_type.id, user_id=user.id, note=note,
                    summary=local._ems_documents_task_summary(),
                    **({'date_deadline': min(deadlines)} if deadlines else {}))
            kept |= task
        (tasks - kept).unlink()

    def _ems_documents_task_summary(self):
        return _("Erasmus+: hand in what is missing")

    def _ems_documents_task_note(self):
        """What the staff member's to-do lists: the documents missing or needing changes, the
        commitment letter and the self-assessments of the weeks already over."""
        self.ensure_one()
        items = [_("%s (needs changes)", line.name) if line.review_state == 'needs_change' else line.name
                 for line in self._ems_documents_to_correct()]
        if self.commitment_pending:
            items.append(_("Accept and sign the commitment letter"))
        weeks = self._ems_self_assessments_missing()
        if weeks:
            items.append(_("Weekly self-assessment: %s week(s)", len(weeks)))
        return Markup("<p>{}</p>{}").format(
            _("Hand it in from your mobility (Erasmus+ > My participation > My mobilities):"),
            self.env['ems.base'].build_html_list(items))

    def action_notify_documents(self):
        """Email the participant the documents still missing or needing changes."""
        self._ems_check_manager()
        for mobility in self:
            if mobility.state != 'preparing':
                raise UserError(_("Only a mobility in preparation has documents to ask for."))
            if not mobility._ems_documents_to_correct():
                raise UserError(_("No document of %s is missing or needs changes.", mobility.partner_id.name))
        self._ems_send('ems.email_template_erasmus_mobility_documents')

    def _ems_portal_upload(self, uploads):
        """Files the participant uploads from the portal: {call document id: [(name, bytes)]},
        while the mobility is open."""
        self.ensure_one()
        if self.state not in OPEN_STATES:
            raise UserError(_("The documents of this mobility can no longer be changed."))
        lines = {line.call_document_id.id: line for line in self.document_ids
                 if line.handled_by != 'team' and line._ems_is_open()}
        for document_id, files in uploads.items():
            if files and document_id in lines:
                lines[document_id]._ems_add_files(files)

    # --- during the stay: the weekly self-assessment ----------------------------------------------

    def _ems_self_assessment_weeks(self):
        """The weeks of the stay, [(week, first day, last day)], counted from its first day; none
        when the call asks for no self-assessment or the dates are not known yet."""
        self.ensure_one()
        if not (self.call_id.self_assessment_question_ids and self.date_start and self.date_end):
            return []
        weeks, first = [], self.date_start
        while first <= self.date_end:
            weeks.append((len(weeks) + 1, first, min(first + timedelta(days=6), self.date_end)))
            first += timedelta(days=7)
        return weeks

    def _ems_self_assessments_open(self):
        """The weeks the participant can answer now: already begun and not answered yet, while the
        mobility is in preparation (it stays so until the team closes it, after the return)."""
        self.ensure_one()
        if self.state != 'preparing':
            return []
        today = self.env['ems.datetime_utils'].get_local_today()
        answered = set(self.self_assessment_ids.mapped('week'))
        return [week for week in self._ems_self_assessment_weeks() if week[1] <= today and week[0] not in answered]

    def _ems_eu_survey_open(self):
        """The participant answers the EU Survey once the stay is over, while the mobility is open."""
        self.ensure_one()
        return self.state == 'preparing' and bool(
            self.date_end and self.date_end < self.env['ems.datetime_utils'].get_local_today())

    def _ems_eu_survey_name(self):
        return self.partner_id.name

    def _ems_portal_eu_survey(self):
        """The participant says on the portal they answered the EU Survey."""
        self.ensure_one()
        if not self._ems_eu_survey_open():
            raise UserError(_("The EU Survey is answered once the stay is over."))
        self._ems_eu_survey_answered()

    def action_eu_survey_done(self):
        """The team records that the participant answered it (e.g. told by email)."""
        self._ems_check_manager()
        for mobility in self:
            if not mobility._ems_eu_survey_open():
                raise UserError(_("The EU Survey of %s is answered once the stay is over.", mobility.partner_id.name))
        self._ems_eu_survey_answered()

    def action_eu_survey_validate(self):
        self._ems_check_manager()
        self._ems_eu_survey_validate()
        self._ems_activities_done()

    def _ems_self_assessments_missing(self):
        """The open weeks already over, for the weekly reminder."""
        today = self.env['ems.datetime_utils'].get_local_today()
        return [week for week in self._ems_self_assessments_open() if week[2] < today]

    def _ems_portal_self_assessment(self, week, answers):
        """The participant answers the self-assessment of `week` from the portal: {question id:
        text, or a rating from 1 to 5}. Every question must be answered, and a week only once."""
        self.ensure_one()
        week = next((open_week for open_week in self._ems_self_assessments_open() if open_week[0] == week), None)
        if not week:
            raise UserError(_("This week's self-assessment cannot be answered now."))
        lines = []
        for question in self.call_id.self_assessment_question_ids:
            value = (answers.get(question.id) or '').strip()
            if question.kind == 'rating' and value not in ('1', '2', '3', '4', '5'):
                value = ''
            if not value:
                raise UserError(_("Answer every question."))
            lines.append((0, 0, {'question_id': question.id, 'question': question.name, 'kind': question.kind,
                                 'rating': int(value) if question.kind == 'rating' else 0,
                                 'text': value[:5000] if question.kind == 'text' else False}))
        self.env['ems.erasmus.self_assessment'].sudo().create({
            'mobility_id': self.id, 'week': week[0], 'date_from': week[1], 'date_to': week[2], 'answer_ids': lines})

    def _ems_mail_self_assessment_list(self):
        return self.env['ems.base'].build_html_list([
            _("Week %(week)s (%(start)s - %(end)s)", week=week, start=start.strftime('%d/%m/%Y'),
              end=end.strftime('%d/%m/%Y'))
            for week, start, end in self._ems_self_assessments_missing()])

    def _ems_choices(self):
        """The destinations the participant can choose now."""
        self.ensure_one()
        return self.call_id.destination_ids.filtered(lambda destination: destination._ems_suits(self))

    def _ems_sync_training_leave(self):
        """Staff: once the Direction has validated the dates, request the absence for training
        (ems.leave_type_training) for them, with the declaration the staff member gave with the
        proposal; whoever approves their absences approves it as usual. A request not decided yet
        follows the dates and is withdrawn if the mobility is cancelled; a decided one is left alone
        and the team is told to correct it."""
        for mobility in self.filtered(lambda mobility: mobility.audience == 'staff'):
            leave = mobility.leave_id.sudo()
            pending = leave and leave.state in ('confirm', 'validate1')
            if mobility.state == 'cancelled':
                if pending:
                    leave.unlink()
                elif leave and leave.state == 'validate':
                    mobility.chatter(_("The mobility was cancelled: cancel its training absence too."))
                continue
            if mobility.state != 'preparing' or not (mobility.date_start and mobility.date_end):
                continue
            dates = {'request_date_from': mobility.date_start, 'request_date_to': mobility.date_end}
            if (not leave or leave.state in ('refuse', 'cancel')) and mobility.leave_declaration:
                leave = self.env['hr.leave'].sudo().create({
                    'employee_id': mobility.application_id.employee_id.id,
                    'holiday_status_id': self.env.ref('ems.leave_type_training').id,
                    'private_name': _("Erasmus+ mobility: %s", mobility.call_id.name),
                    'ems_full_day': True, 'ems_submitted': True, 'ems_responsible_declaration': True, **dates})
                mobility.sudo().leave_id = leave
            elif leave and (leave.request_date_from, leave.request_date_to) != (mobility.date_start, mobility.date_end):
                if pending:
                    leave.write(dates)
                else:
                    mobility.chatter(_("The dates of the mobility changed: correct its training absence too."))

    def _ems_documents_to_correct(self):
        """The documents missing or needing changes: those before leaving, and those on return
        once the mobility has ended; one the team fills in, only once it is uploaded to sign."""
        self.ensure_one()
        ended = self.date_end and self.date_end <= self.env['ems.datetime_utils'].get_local_today()
        return self.document_ids.filtered(lambda line: (
            (line.stage == 'preparation' or ended) and line.handled_by != 'team' and line._ems_is_open()
            and (line.handled_by != 'team_to_sign' or line.prepared_attachment_ids)
            and (line.review_state == 'needs_change' or (line.is_required and not line.attachment_ids))))

    def action_request_prefinancing(self):
        """Issue #697: the first payment for the Secretary, the prefinancing percentage of what
        the participant receives (a single payment at 100 %)."""
        self._ems_check_manager()
        self.env['ems.erasmus.payment'].create(self._ems_first_payment_vals())

    def action_request_final_payment(self):
        """Issue #697: the rest, on return."""
        self._ems_check_manager()
        self.env['ems.erasmus.payment'].create(self._ems_final_payment_vals())

    # ems.erasmus.payee
    def _ems_payee_granted(self):
        return self.grant_amount

    def _ems_payee_amount(self):
        return self.grant_net

    def _ems_payee_percent(self):
        return self.prefinancing_percent

    def _ems_payee_link(self):
        return {'mobility_id': self.id}

    def _ems_payee_check_state(self):
        """Only for a mobility under way or closed, as the form offers it (audit R-13)."""
        if self.state not in ('preparing', 'done'):
            raise UserError(_("The mobility of %s is not under way: no payment can be requested.",
                              self.partner_id.name))

    def _ems_payee_deductions(self):
        """The provisions of services, by concept."""
        concepts = dict(self.env['ems.erasmus.provision']._fields['concept']._description_selection(self.env))
        return [(" - ".join(filter(None, [concepts[provision.concept], provision.description])), provision.amount)
                for provision in self.provision_ids]

    def action_open(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form'}

    def action_export_record(self):
        """The participant's record for this mobility as a ZIP (logged as an export)."""
        self.ensure_one()
        return self.env['ems.erasmus.export']._ems_open_wizard(mobility_id=self.id, project_id=self.project_id.id)

    def action_close(self):
        """The participant is back and the record is complete (audit D-5): before leaving and on return,
        on a project, the EU Survey validated and nothing left to pay to them or for them, the final
        payment included. Closing frees a graduate's portal, so it waits for the last payment."""
        self._ems_check_manager()
        for mobility in self:
            if mobility.state != 'preparing':
                raise UserError(_("Only a mobility in preparation can be closed."))
            name = mobility.partner_id.name
            if not mobility.preparation_complete:
                raise UserError(_("Every required document and step before leaving of %s must be complete first.",
                                  name))
            if not mobility.return_complete:
                raise UserError(_("Every required return document of %s must be valid and every return step done.",
                                  name))
            if not mobility.project_id:
                raise UserError(_("Assign the mobility of %s to its Erasmus+ project first.", name))
            if mobility.eu_survey_state != 'validated':
                raise UserError(_("Validate the EU Survey of %s first.", name))
            if mobility._ems_left_to_pay():
                raise UserError(_("There is still something to pay for the mobility of %s: request and register "
                                  "every payment, the final one included, and every invoice first.", name))
            mobility._ems_check_satisfaction()
        for mobility in self:
            mobility._ems_set_state('done')
        self.partner_id._ems_erasmus_release_graduate()

    def _ems_left_to_pay(self):
        """Also an invoice of this mobility still to pay."""
        return super()._ems_left_to_pay() or bool(self.env['ems.erasmus.invoice'].sudo().search_count(
            [('mobility_ids', 'in', self.ids), ('state', '=', 'to_pay')], limit=1))

    def action_cancel(self):
        """The team cancels the mobility (e.g. travel documents not handed in on time, art. 17)."""
        self._ems_check_manager()
        for mobility in self:
            if not (mobility.cancel_reason or '').strip():
                raise UserError(_("Write the reason for cancelling first."))
        self._ems_cancel(False)

    def action_sign_commitment(self, accepted=False, ip_address=False, guardian=False):
        """The participant (from the portal, or staff from the backend) or their family signs: only
        as the applicant's own step (staff read their own mobility since the 2026-11-04 review)."""
        check_applicant_action(self)
        return super().action_sign_commitment(accepted, ip_address, guardian=guardian)

    def action_renounce(self, reason=False):
        """The participant renounces the place (art. 18 of the call): from the portal, or staff from
        the backend."""
        check_applicant_action(self)
        for mobility in self:
            if not mobility._ems_can_renounce():
                raise UserError(_("The place of %s can no longer be renounced (the stay has begun): talk to the Erasmus "
                                  "team.",
                                  mobility.partner_id.name))
        self._ems_cancel(reason or _("Renounced by the participant."))

    def _ems_cancel(self, reason):
        """Cancel and free the place: the offer stops holding it, so the team can offer it to the
        next reserve with the usual wizard (never automatic)."""
        for mobility in self:
            if mobility.state not in OPEN_STATES:
                raise UserError(_("The mobility of %s is no longer open.", mobility.partner_id.name))
        self._ems_activities_done(everything=True)
        for mobility in self:
            mobility._ems_set_state('cancelled', turn_deadline=False,
                                    **(reason and {'cancel_reason': reason} or {}))
            mobility.application_id.offer_ids.filtered(lambda offer: offer.state == 'accepted').sudo().write(
                {'state': 'renounced'})
            mobility.application_id._ems_set_state('renounced')
        self.partner_id._ems_erasmus_release_graduate()
        self.call_id.filtered('choice_open')._ems_advance_choice()


    # --- helpers -----------------------------------------------------------------------------

    def _ems_set_state(self, state, **vals):
        mobilities = self.sudo()
        if state == 'preparing' and 'destination_date' not in vals:
            # Set when the destination is; a change validated later keeps it.
            mobilities.filtered(lambda mobility: not mobility.destination_date).destination_date = \
                self.env['ems.datetime_utils'].get_local_today()
        mobilities.write({'state': state, **vals})
        if state == 'preparing':
            self._ems_remind_guardians()

    def _ems_can_manage(self):
        return self.env['ems.erasmus.application']._ems_can_manage()

    def _ems_check_manager(self):
        if not self._ems_can_manage():
            raise AccessError(_("Only the Erasmus team manages the mobilities."))

    def _ems_send(self, xmlid):
        self.env['ems.erasmus.application']._ems_mail(self, xmlid)

    def _ems_mail_document_list(self):
        return self.env['ems.erasmus.application']._ems_mail_document_list(self._ems_documents_to_correct())

    def _ems_local_format(self, value):
        return self.env['ems.erasmus.call']._ems_local_format(value)


class EmsErasmusMobilityTask(models.Model):
    """Issue #687 - one checklist step of a mobility, ticked by the Erasmus team."""
    _name = 'ems.erasmus.mobility.task'
    _description = 'Erasmus+ mobility checklist step'
    _order = 'mobility_id, stage, sequence, id'
    _sql_constraints = [
        ('mobility_task_unique', 'unique(mobility_id, call_task_id)', "A step appears once in a mobility."),
    ]

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', required=True,
                                  ondelete='cascade', index=True)
    call_task_id = fields.Many2one(string="Step", comodel_name='ems.erasmus.call.task', required=True,
                                   ondelete='restrict')
    name = fields.Char(string="Name", related='call_task_id.name')
    description = fields.Text(string="Instructions", related='call_task_id.description')
    stage = fields.Selection(string="When", related='call_task_id.stage', store=True)
    sequence = fields.Integer(string="Sequence", related='call_task_id.sequence', store=True)
    is_required = fields.Boolean(string="Required", compute='_compute_is_required')
    done = fields.Boolean(string="Done")
    done_user_id = fields.Many2one(string="Ticked by", comodel_name='res.users', readonly=True)
    done_date = fields.Datetime(string="Ticked on", readonly=True)
    note = fields.Char(string="Note")

    @api.depends('call_task_id.requirement', 'mobility_id.is_short_blended')
    def _compute_is_required(self):
        """A short blended step (the virtual component) only counts in a short KA131-HED stay; an
        optional one (e.g. sharing the stay at a department meeting, issue #780) never does."""
        for task in self:
            requirement = task.call_task_id.requirement
            task.is_required = requirement == 'required' or (
                requirement == 'short_blended' and task.mobility_id.is_short_blended)

    def write(self, vals):
        if 'done' in vals:
            vals.update({'done_user_id': vals['done'] and self.env.uid, 'done_date': vals['done'] and fields.Datetime.now()})
        return super().write(vals)
