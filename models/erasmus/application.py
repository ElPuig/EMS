# -*- coding: utf-8 -*-

import base64
import io
from datetime import datetime, timedelta

import xlsxwriter
from pytz import UTC

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .plan_rating import PROJECT_MERITS
from .records import PARTICIPANT_CATEGORIES, STAGE_CATEGORIES, check_upload
from .workflow import check_applicant_action, check_kept, check_workflow_create, check_workflow_write

# Who reads what only the Erasmus team handles (confidential evidence, the criteria of the score).
TEAM = 'ems.group_erasmus,ems.group_academic_admin'
YES_NO = [('yes', "Yes"), ('no', "No")]
# Criterion C (art. 12): the highest language certificate.
LANGUAGE_SCORES = {'none': 0.0, 'b1': 2.5, 'b2': 5.0, 'c1': 7.5, 'c2': 10.0}
# Criterion D (art. 12): fewer opportunities, once proved.
FEWER_OPPORTUNITIES_SCORE = 10.0
# Issue #982: levels only a student declares (the staff call scores from B2).
STUDENT_ONLY_LEVELS = ('b1',)
# Values set by hand that keep who set them and when (<field>_user_id, <field>_date).
# Issue #1071: whose document it is and which one, never changed by hand.
DOCUMENT_FIXED_FIELDS = ('application_id', 'mobility_id', 'group_mobility_id', 'group_participant_id',
                         'call_document_id', 'confidential', 'stage', 'sequence', 'file_category')
DOCUMENT_REVIEW_FIELDS = {'attachment_ids', 'prepared_attachment_ids', 'review_state', 'review_comment', 'signature_ids'}
STAMPED_FIELDS = ('language_level', 'fewer_opportunities_check', 'first_mobility', 'last_staff_mobility',
                  'seniority', 'merits_checked', 'grade_average_certificate')
# Application states whose data is frozen when the call closes.
SUBMITTED_STATES = ('submitted', 'subsanation', 'admitted', 'excluded')
# Never handed in: a draft, or one still a draft when the call closed.
NOT_APPLIED = ('draft', 'not_submitted')
# Application states that compete in the ranking (issue #685): admitted, and the results after it.
# Issue #999: the emails of these models leave their copy in the application's history (_ems_mail).
MAIL_COPY_MODELS = ('ems.erasmus.application', 'ems.erasmus.resolution.line', 'ems.erasmus.offer',
                    'ems.erasmus.claim')
RANKED_STATES = ('admitted', 'selected', 'reserve', 'not_selected', 'accepted', 'renounced')
# The colour of each state's badge on the portal (the issue-#682 review).
PORTAL_STATE_BADGES = {
    'draft': 'secondary', 'submitted': 'info', 'subsanation': 'warning', 'admitted': 'info', 'excluded': 'danger',
    'not_submitted': 'danger', 'selected': 'success', 'reserve': 'warning', 'not_selected': 'secondary',
    'accepted': 'success', 'renounced': 'secondary',
}
# The criteria and total a resolution freezes on its lines.
SCORE_FIELDS = ('score_a', 'score_b', 'score_c', 'score_d', 'score_e', 'score_f', 'score_total')
# Issue #686: the staff call's criteria (art. 11), frozen too.
STAFF_SCORE_FIELDS = ('score_plan', 'score_last_mobility', 'score_projects', 'score_staff_language',
                      'score_seniority')
# Who is not in the Erasmus team (the Head of Studies, the Director) reads none of these on a staff
# application until the panel has rated every plan of the call (decided with the coordinator
# 2026-10-30): a panel member still to rate would otherwise see the others' mean.
PANEL_PENDING_HIDDEN = ('plan_score', 'score_total') + STAFF_SCORE_FIELDS
# The staff call's criteria since 2026-11-18 (adriamt): the mobility plan gained half a point for the activity
# of proposal A (criterion 1, max 2.5), the last staff mobility went down to max 1, and the internationalisation
# criterion was dropped; the centre projects went up to max 2 and the languages to max 2.5.
# Criterion 4: from B2, the highest certificate.
STAFF_LANGUAGE_SCORES = {'b2': 1.5, 'c1': 2.0, 'c2': 2.5}
# Criterion 2: 1 point for a first staff mobility (yes or no, issue #1003). The bands of when the last one was
# only score the calls published before (ems.erasmus.call.mobility_bands). Criterion 5: continuous
# seniority at the closing date.
FIRST_STAFF_MOBILITY_SCORES = {'yes': 1.0, 'no': 0.0}
LAST_MOBILITY_SCORES = {'never': 1.0, 'older': 1.0, 'two_courses': 0.5, 'recent': 0.0}
SENIORITY_SCORES = {'y0': 0.0, 'y1': 1.0, 'y2': 1.5, 'y5': 2.0}
LAST_MOBILITY_BANDS = [('never', "Never"), ('older', "More than two courses ago"), ('two_courses', "Two courses ago"),
                       ('recent', "Last course or this one")]
SENIORITY_BANDS = [('y0', "Less than 1 year"), ('y1', "1 to less than 2 years"), ('y2', "2 to less than 5 years"),
                   ('y5', "5 years or more")]
# Issue #685: "Export to spreadsheet". An external tool imports the file as is, so the sheet name and
# the headers are fixed, in Spanish, in this order, and are never translated.
PARTICIPANT_SHEET = 'Participantes'
PARTICIPANT_HEADERS = ('Nombre', 'Apellidos', 'DNI', 'Email', 'Teléfono', 'Dirección', 'Fecha de nacimiento',
                       'Nacionalidad', 'Género', 'Ciclo formativo', 'Curso', 'Titular de la cuenta', 'Banco', 'BIC',
                       'IBAN', 'Tutor legal', 'Email del tutor legal', 'Teléfono del tutor legal')
# Answers of the portal form, editable by the applicant while the call accepts applications.
ANSWER_FIELDS = {
    # A student's image consent is their image rights authorisation of the course (res.partner.auth_image,
    # as in the group mobilities): not asked again (the issue-#682 review).
    'student': ('fewer_opportunities', 'declared_language_level', 'applicant_notes'),
    'staff': ('proposal_a', 'proposal_b', 'declared_never_staff_mobility', 'declared_centre_start_date',
              'centre_projects', 'declared_language_level', 'support_needs', 'image_consent', 'applicant_notes'),
}
# Issue #697: the mobility plan of the staff call (annex 1), written in the form and required to
# submit: two proposals in the teacher's own words, A (the main one) and B (the backup if A can't be
# done), each saying the activity, the host entity or course, where, when and what they want to learn
# ("an English course at an academy in Bologna (Italy), in July, to improve my language skills"). How
# it will be applied is not asked for (adriamt, 2026-11-13: the separate text went). The panel reads it
# on screen and gives it one score; once selected, the participant fills in the exact entity, country
# and dates of their mobility's proposal for the Direction. Its dissemination is not asked for either:
# it is the same obligation for everyone (a news item on the website).
PLAN_FIELDS = ('proposal_a', 'proposal_b')
# Criteria 2 and 3 of the staff call, said on the form and the team's record (adriamt, 2026-11-13).
FIRST_MOBILITY_HELP = ("As staff: accompanying student groups and mobilities of other programmes don't count "
                       "(criterion 2).")
CENTRE_PROJECTS_HELP = ("If you coordinate or take part in them: the centre projects, improvement teams or commissions "
                        "of this school year or the last one, one per line; say which ones you coordinate.")
# The activities of a staff mobility's proposal (ems.erasmus.mobility.proposal_activity).
STAFF_ACTIVITIES = [('job_shadowing', "Job shadowing"), ('course', "Structured course"),
                    ('teaching', "Teaching assignment")]
# Issue #1065: the tabs of a call's applications, in the order it opens on them (application_board.py).
TAB_ORDER = ('review', 'ready', 'waiting')


class EmsErasmusApplication(models.Model):
    """Issue #683 - a student's application to an Erasmus+ call; issue #686, also a staff
    member's to a staff call. Filed from the portal (controllers/portal_erasmus.py, with sudo),
    reviewed by the Erasmus team. The state only moves through the actions below. See
    docs/en/developers/erasmus/erasmus.md."""
    _name = 'ems.erasmus.application'
    _description = 'Erasmus+ application'
    _inherit = ['ems.base']
    _order = 'submit_date desc, id desc'
    _sql_constraints = [
        ('call_partner_unique', 'unique(call_id, partner_id)', "A person can only apply once to each call."),
        ('grade_average_certificate_range', 'CHECK(grade_average_certificate BETWEEN 0 AND 10)',
         "The certificate average goes from 0 to 10."),
    ]

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='restrict',
                              index=True)
    partner_id = fields.Many2one(string="Applicant", comodel_name='res.partner', required=True, ondelete='restrict',
                                 index=True)
    audience = fields.Selection(string="Applicants", related='call_id.audience', store=True)
    mobility_bands = fields.Boolean(string="Last mobility by bands", related='call_id.mobility_bands')
    # What the student studies and their shift, from their main group: shown in the list to sort the
    # applications (stored so the team can group and filter by them).
    study_id = fields.Many2one(string="Study", related='partner_id.main_group_id.study_id', store=True)
    shift = fields.Selection(string="Shift", related='partner_id.main_group_id.shift', store=True)
    employee_id = fields.Many2one(string="Employee", comodel_name='hr.employee', ondelete='restrict', readonly=True,
                                  help="Staff call: the applicant's employee file.")
    modality_id = fields.Many2one(string="Modality", comodel_name='ems.erasmus.call.modality', ondelete='restrict',
                                  domain="[('call_id', '=', call_id)]", tracking=True)
    # Issue #772 (note 7.1): a staff member's project, the one the team assigns to their mobility.
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', compute='_compute_project_id',
                                 groups='ems.group_erasmus,ems.group_academic_admin')
    state = fields.Selection(string="State", required=True, default='draft', tracking=True, copy=False, index=True,
                             selection=[
                                 ('draft', "Draft"), ('submitted', "Submitted"), ('subsanation', "Corrections requested"),
                                 ('admitted', "Admitted"), ('excluded', "Excluded"), ('not_submitted', "Not submitted"),
                                 ('selected', "Selected"), ('reserve', "Reserve"), ('not_selected', "Not selected"),
                                 ('accepted', "Place accepted"), ('renounced', "Renounced"),
                             ])
    submit_date = fields.Datetime(string="Submitted on", readonly=True, copy=False)
    is_minor = fields.Boolean(string="Minor", compute='_compute_is_minor')

    # Audit D-4: what the applicant declares is the team's, as the accredited check (the Head of Studies reads
    # the conduct warnings and the exclusion reason, not this).
    fewer_opportunities = fields.Boolean(string="Declares fewer opportunities",
                                         groups=TEAM)
    image_consent = fields.Boolean(string="Image consent")
    applicant_notes = fields.Text(string="Applicant's notes")
    # Issue #686: the staff application form (art. 8 and annex 1 of the staff call); PLAN_FIELDS.
    proposal_a = fields.Text(string="Proposal A",
                             help="The main proposal, in the applicant's words: the activity, the host entity or "
                                  "course, where, when and what they want to learn.")
    proposal_b = fields.Text(string="Proposal B (backup)",
                             help="The backup if proposal A can't be done, in the same way.")
    centre_projects = fields.Text(string="Centre projects", help=CENTRE_PROJECTS_HELP)
    support_needs = fields.Text(string="Support needs", groups=TEAM)
    # Criterion 2 (the 2026-11-03 review): the applicant only says they never had one. EMS checks it
    # against its records and the team corrects it (first_mobility_ems, first_mobility; issue #1003).
    declared_never_staff_mobility = fields.Boolean(
        string="I have not done any Erasmus+ mobility at the Institut Puig Castellar",
        help=FIRST_MOBILITY_HELP)
    declared_centre_start_date = fields.Date(
        string="At the centre since", help="Month and year since when the applicant works at the centre without "
                                           "interruption.")
    declared_last_staff_mobility = fields.Selection(
        string="Declared last staff mobility", selection=LAST_MOBILITY_BANDS, compute='_compute_declared_staff_bands',
        store=True, help="Criterion 2, from what the applicant declared and the call's course.")
    declared_seniority = fields.Selection(
        string="Declared seniority", selection=SENIORITY_BANDS, compute='_compute_declared_staff_bands', store=True,
        help="Criterion 5, from the date the applicant declared, at the call's closing date.")
    # Issue #982: students declare it too, from B1 (criterion C); the staff call starts at B2.
    declared_language_level = fields.Selection(string="Declared language certificate", selection=[
        ('none', "None"), ('b1', "B1"), ('b2', "B2"), ('c1', "C1"), ('c2', "C2")],
        help="The highest official certificate the applicant declares. It scores (students: criterion C, once the "
             "certificate is valid; staff: criterion 4, from B2) unless the Erasmus team records another level "
             "after checking the certificate.")

    document_ids = fields.One2many(string="Documents", comodel_name='ems.erasmus.application.document',
                                   inverse_name='application_id', domain=[('stage', '=', 'application')])
    mobility_ids = fields.One2many(string="Mobility", comodel_name='ems.erasmus.mobility',
                                   inverse_name='application_id')

    # Students' call art. 6: conduct is read from EMS's own conduct warnings, never checked by hand.
    # They rule nobody out (adriamt, 2026-11-03): the team may exclude the application, with the
    # reason, after hearing the teaching team or the coexistence team; each warning still takes
    # points off (criterion F).
    course_strike_count = fields.Integer(string="Conduct warnings this course", compute='_compute_conduct',
                                         help="The applicant's conduct warnings in EMS during the call's course.")
    conduct_review = fields.Boolean(string="Conduct to review", compute='_compute_conduct',
                                    help="As many conduct warnings this course as the number that sends the case "
                                         "to the coexistence team, or more: the Erasmus team may exclude the "
                                         "application (art. 6 of the call).")
    can_manage = fields.Boolean(string="Can manage", compute='_compute_permissions',
                                help="Erasmus team or administrator.")
    exclusion_reason = fields.Text(string="Exclusion reason", tracking=True, copy=False)

    # --- scoring (issue #684, art. 12 of the call) ---
    scoring_frozen_date = fields.Datetime(string="Average and warnings taken on", readonly=True, copy=False,
                                          help="When the call was closed: the record average and the conduct "
                                               "warnings are the ones EMS had then.")
    grade_line_ids = fields.One2many(string="Modules used for the average", comodel_name='ems.erasmus.application.grade',
                                     inverse_name='application_id', readonly=True)
    grade_average_ems = fields.Float(string="Average from EMS", digits=(4, 2), readonly=True, copy=False)
    grade_average_from_ems = fields.Boolean(string="Average from EMS found", readonly=True, copy=False)
    grade_average = fields.Float(string="Record average", digits=(4, 2), compute='_compute_scores', store=True)
    # Issue #945, art. 12: an applicant with no average in EMS (e.g. new this course) brings the one of
    # their previous studies' certificate. 0 is "not entered": nobody passes a cycle with a 0 average.
    grade_average_certificate = fields.Float(
        string="Certificate average", digits=(4, 2), tracking=True, copy=False,
        help="Only when EMS has no average for the applicant: the average of the academic certificate of their "
             "previous studies (0 to 10). An average found in EMS prevails.")
    grade_average_certificate_user_id = fields.Many2one(string="Certificate average entered by",
                                                        comodel_name='res.users', readonly=True, copy=False)
    grade_average_certificate_date = fields.Datetime(string="Certificate average entered on", readonly=True,
                                                     copy=False)
    language_level = fields.Selection(string="Language certificate", tracking=True, copy=False, selection=[
        ('none', "None"), ('b1', "B1"), ('b2', "B2"), ('c1', "C1"), ('c2', "C2")],
        help="The highest official foreign-language certificate the applicant uploaded. Empty: EMS works it out "
             "from the declared level once the certificate is valid.")
    language_level_user_id = fields.Many2one(string="Language checked by", comodel_name='res.users',
                                             readonly=True, copy=False)
    language_level_date = fields.Datetime(string="Language checked on", readonly=True, copy=False)
    fewer_opportunities_check = fields.Selection(
        string="Fewer opportunities accredited", selection=YES_NO, tracking=True, copy=False,
        groups=TEAM, help="Empty: EMS works it out (yes once the declared situation's evidence is valid, no when "
                          "nothing is declared).")
    fewer_opportunities_check_user_id = fields.Many2one(
        string="Fewer opportunities checked by", comodel_name='res.users', readonly=True, copy=False,
        groups=TEAM)
    fewer_opportunities_check_date = fields.Datetime(
        string="Fewer opportunities checked on", readonly=True, copy=False,
        groups=TEAM)
    first_mobility = fields.Selection(string="First mobility", selection=YES_NO, tracking=True, copy=False,
                                      help="GM: no previous Erasmus+ mobility. GS: no previous higher-education one. "
                                           "Staff: none as staff from this centre. Empty: what EMS says counts.")
    # Issue #982: criterion E from the person's Erasmus+ history (a SQL view, which a stored compute
    # would never hear of), frozen with A and F when the call closes: art. 12 counts the mobilities
    # before the closing date.
    first_mobility_ems = fields.Selection(string="EMS says: first mobility", selection=YES_NO, readonly=True,
                                          copy=False,
                                          help="Worked out when the call closes, from the Erasmus+ participations "
                                               "EMS has until then. Staff: yes only if they also declare they have "
                                               "done none, since EMS does not know the ones before it.")
    first_mobility_user_id = fields.Many2one(string="First mobility checked by", comodel_name='res.users',
                                             readonly=True, copy=False)
    first_mobility_date = fields.Datetime(string="First mobility checked on", readonly=True, copy=False)
    erasmus_history_ids = fields.One2many(string="Erasmus+ participations", related='partner_id.erasmus_history_ids',
                                          help="What EMS records of this person: earlier years' participations "
                                               "show here once they have been through EMS.")
    strike_ids = fields.Many2many(string="Conduct warnings", comodel_name='ems.strike',
                                  relation='ems_erasmus_application_strike_rel', readonly=True, copy=False)
    strike_count = fields.Integer(string="Number of conduct warnings", readonly=True, copy=False)

    interview_ids = fields.One2many(string="Interviews", comodel_name='ems.erasmus.interview',
                                    inverse_name='application_id', groups=TEAM)
    interview_date = fields.Datetime(string="Interview date", tracking=True, copy=False)
    interview_place = fields.Char(string="Interview place", tracking=True, copy=False)
    # Issue #1003: before that, the Interview tab says so instead of showing empty fields.
    has_interview = fields.Boolean(string="Interview scheduled", compute='_compute_has_interview')
    interview_call_date = fields.Datetime(string="Interview notice sent on", readonly=True, copy=False)
    single_interview_reason = fields.Text(string="Reason for a single evaluation", tracking=True, copy=False,
                                          help="Only one evaluator could score the interview (annex 4).")
    interview_general = fields.Float(string="Interview, general part", digits=(4, 2),
                                     compute='_compute_interview', store=True)
    interview_english = fields.Float(string="Interview, English part", digits=(4, 2),
                                     compute='_compute_interview', store=True)
    interview_complete = fields.Boolean(string="Interview scored", compute='_compute_interview', store=True)

    # Audit D-14: the Head of Studies sees the total and the rank only, so criterion D (fewer opportunities)
    # cannot be worked out from the others.
    score_a = fields.Float(string="A. Record", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_a_pending = fields.Boolean(string="Record average pending", compute='_compute_scores', store=True)
    score_b = fields.Float(string="B. Interview", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_c = fields.Float(string="C. Languages", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_d = fields.Float(string="D. Fewer opportunities", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_e = fields.Float(string="E. First mobility", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_f = fields.Float(string="F. Conduct warnings", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True,
                           groups=TEAM)
    score_total = fields.Float(string="Total score", digits=(5, 2), aggregator=None, compute='_compute_scores', store=True)
    score_complete = fields.Boolean(string="Score complete", compute='_compute_scores', store=True,
                                    help="Every criterion is in: a pending one never counts as zero.")
    # Issue #999: a half-built score said as such in the lists, not passed off as final.
    score_missing = fields.Char(string="Missing", compute='_compute_score_missing', groups=TEAM,
                                help="What keeps the score from being complete.")
    is_eligible = fields.Boolean(string="Eligible", compute='_compute_scores', store=True,
                                 help="Complete score, at least the call's minimum.")
    draw_order = fields.Integer(string="Draw", tracking=True, copy=False, readonly=True,
                                help="Result of the draw between applications tied after every tie-break "
                                     "(lower goes first), run by the Erasmus coordinator from the call (audit D-13).")
    rank = fields.Integer(string="Rank", aggregator=None, compute='_compute_rank', store=True,
                          help="Position in the modality among the admitted applications. 0 until every one "
                               "of them has a complete score.")
    needs_draw = fields.Boolean(string="Needs a draw", compute='_compute_rank', store=True)
    # The issue-#682 review: the cut of the places in the ranking, and what the team has to review.
    ranking_result = fields.Selection(string="Within the places", compute='_compute_ranking_result', selection=[
        ('selected', "Selected"), ('reserve', "Reserve"), ('not_selected', "Not selected")],
        help="What the ranking gives today: selected within the places of the modality (of the call, for staff), "
             "reserve after them, not selected below the minimum score.")
    documents_to_review = fields.Integer(string="Documents to review", compute='_compute_documents_to_review')
    can_request_subsanation = fields.Boolean(string="Corrections can be requested",
                                             compute='_compute_can_request_subsanation')
    can_notify_changes = fields.Boolean(string="Changes can be notified", compute='_compute_can_notify_changes')
    # Issue #979: stored, so that the list filters on it in SQL; it only changes with the
    # application's own documents.
    documents_to_correct = fields.Integer(string="Documents to correct", compute='_compute_documents_to_correct',
                                          store=True)
    corrections_not_requested = fields.Boolean(string="Corrections not requested yet",
                                               compute='_compute_corrections_not_requested')
    subsanation_expired = fields.Boolean(string="Corrections deadline passed", compute='_compute_subsanation_expired')
    scores_hidden = fields.Boolean(string="Scores hidden", compute='_compute_scores_hidden',
                                   help="Outside the Erasmus team, a staff application's points are hidden until the "
                                        "panel has rated every plan of the call.")

    # --- resolutions, claims and offers (issue #685) ---
    resolution_line_ids = fields.One2many(string="Resolutions", comodel_name='ems.erasmus.resolution.line',
                                          inverse_name='application_id', readonly=True)
    offer_ids = fields.One2many(string="Place offers", comodel_name='ems.erasmus.offer',
                                inverse_name='application_id', readonly=True)
    claim_ids = fields.One2many(string="Claims", comodel_name='ems.erasmus.claim', inverse_name='application_id')

    # --- staff scoring (issue #686, art. 11 of the staff call) ---
    plan_rating_ids = fields.One2many(string="Mobility plan ratings", comodel_name='ems.erasmus.plan_rating',
                                      inverse_name='application_id',
                                      groups=TEAM)
    plan_score = fields.Float(string="Mobility plan score", digits=(4, 2), compute='_compute_plan', store=True,
                              help="Mean of the panel's ratings.")
    plan_complete = fields.Boolean(string="Mobility plan rated", compute='_compute_plan', store=True,
                                   help="Every panel member who does not abstain has submitted their rating.")
    last_staff_mobility = fields.Selection(string="Last staff mobility", tracking=True, copy=False,
                                           selection=LAST_MOBILITY_BANDS,
                                           help="Only when what the applicant declared is wrong: this counts instead.")
    last_staff_mobility_user_id = fields.Many2one(string="Last mobility checked by", comodel_name='res.users',
                                                  readonly=True, copy=False)
    last_staff_mobility_date = fields.Datetime(string="Last mobility checked on", readonly=True, copy=False)
    seniority = fields.Selection(string="Seniority at the centre", tracking=True, copy=False, selection=SENIORITY_BANDS,
                                 help="Only when what the applicant declared is wrong: this counts instead.")
    seniority_user_id = fields.Many2one(string="Seniority checked by", comodel_name='res.users', readonly=True,
                                        copy=False)
    seniority_date = fields.Datetime(string="Seniority checked on", readonly=True, copy=False)
    merit_ids = fields.One2many(string="Merits", comodel_name='ems.erasmus.application.merit',
                                inverse_name='application_id')
    merits_checked = fields.Boolean(string="Merits reviewed", tracking=True, copy=False,
                                    help="Every merit of criterion 3 is recorded with its title (having none is an "
                                         "answer too).")
    merits_checked_user_id = fields.Many2one(string="Merits reviewed by", comodel_name='res.users', readonly=True,
                                             copy=False)
    merits_checked_date = fields.Datetime(string="Merits reviewed on", readonly=True, copy=False)
    score_plan = fields.Float(string="1. Mobility plan", digits=(4, 2), aggregator=None, compute='_compute_scores', store=True)
    score_last_mobility = fields.Float(string="2. First mobility", digits=(4, 2), aggregator=None, compute='_compute_scores',
                                       store=True)
    score_projects = fields.Float(string="3. Centre projects", digits=(4, 2), aggregator=None, compute='_compute_scores', store=True)
    score_staff_language = fields.Float(string="4. Languages", digits=(4, 2), aggregator=None, compute='_compute_scores', store=True)
    score_seniority = fields.Float(string="5. Seniority", digits=(4, 2), aggregator=None, compute='_compute_scores', store=True)

    @api.constrains('merits_checked')
    def _check_merits_titled(self):
        self.filtered('merits_checked').merit_ids._ems_check_titled()

    @api.depends('partner_id.birth_date', 'audience')
    def _compute_is_minor(self):
        for application in self:
            application.is_minor = application.audience == 'student' and not application.partner_id.is_adult

    @api.depends_context('uid')
    def _compute_permissions(self):
        can_manage = self._ems_can_manage()
        for application in self:
            application.can_manage = can_manage

    def _compute_conduct(self):
        students = self.filtered(lambda application: application.audience == 'student')
        counts = {call: call._ems_course_strike_counts(applications.partner_id)
                  for call, applications in students.grouped('call_id').items()}
        for application in self:
            count = counts.get(application.call_id, {}).get(application.partner_id, 0)
            application.course_strike_count = count
            application.conduct_review = application.call_id._ems_conduct_blocked_count(count)

    @api.depends('interview_date', 'interview_ids')
    def _compute_has_interview(self):
        # As superuser: the evaluations are only the Erasmus team's, and this is a flag.
        for application in self:
            application.has_interview = bool(application.interview_date or application.sudo().interview_ids)

    @api.depends('interview_ids.state', 'interview_ids.general_score', 'interview_ids.english_score',
                 'single_interview_reason')
    def _compute_interview(self):
        """Mean of the submitted interviews; complete with two of them, or one and a reason."""
        for application in self:
            interviews = application.interview_ids
            submitted = interviews.filtered(lambda interview: interview.state == 'submitted')
            count = len(submitted)
            application.interview_complete = bool(submitted) and count == len(interviews) and (
                count >= 2 or bool(application.single_interview_reason))
            application.interview_general = sum(submitted.mapped('general_score')) / count if count else 0.0
            application.interview_english = sum(submitted.mapped('english_score')) / count if count else 0.0

    @api.depends('plan_rating_ids.state', 'plan_rating_ids.score', 'plan_rating_ids.panel_member_id',
                 'plan_rating_ids.abstention_reason',
                 'call_id.panel_ids.user_id')
    def _compute_plan(self):
        """Issue #686: the mean of the panel's ratings, complete when every panel member has a
        submitted one (a pending rating blocks, it never counts as zero). Abstentions do not count."""
        for application in self:
            ratings = application.plan_rating_ids
            counted = ratings.filtered(lambda rating: not rating.abstention_reason)
            submitted = counted.filtered(lambda rating: rating.state == 'submitted')
            application.plan_complete = bool(counted) and submitted == counted and not (
                application.call_id.panel_ids.user_id - ratings.panel_member_id)
            application.plan_score = round(sum(submitted.mapped('score')) / len(submitted), 2) if submitted else 0.0

    @api.depends('grade_average_ems', 'grade_average_from_ems', 'grade_average_certificate', 'scoring_frozen_date',
                 'interview_general', 'interview_english', 'interview_complete', 'language_level',
                 'fewer_opportunities_check', 'first_mobility', 'strike_count', 'call_id.min_score', 'audience',
                 'plan_score', 'plan_complete', 'last_staff_mobility', 'seniority', 'merits_checked',
                 'declared_language_level', 'declared_last_staff_mobility', 'declared_seniority',
                 'call_id.mobility_bands', 'merit_ids.kind', 'fewer_opportunities', 'first_mobility_ems',
                 'document_ids.review_state', 'document_ids.call_document_id.requirement')
    def _compute_scores(self):
        """Art. 12: A + B + C + D + E + F, no floor at zero. A pending criterion leaves it incomplete.
        A staff application, criteria 1 to 6 of the staff call instead (`_ems_staff_scores`)."""
        for application in self:
            application.update(dict.fromkeys(SCORE_FIELDS + STAFF_SCORE_FIELDS, 0.0))
            application.update({'grade_average': 0.0, 'score_a_pending': False})
            if application.audience == 'staff':
                application._ems_staff_scores()
                continue
            from_ems = application.grade_average_from_ems
            average = application.grade_average_ems if from_ems else application.grade_average_certificate
            application.grade_average = average
            application.score_a_pending = not (application.scoring_frozen_date and (from_ems or average))
            application.score_a = average * 4
            application.score_b = application.interview_general + application.interview_english
            criteria = application._ems_team_criteria()
            application.score_c = LANGUAGE_SCORES.get(criteria['language_level'], 0.0)
            application.score_d = FEWER_OPPORTUNITIES_SCORE if criteria['fewer_opportunities_check'] == 'yes' else 0.0
            application.score_e = 5.0 if criteria['first_mobility'] == 'yes' else 0.0
            application.score_f = -min(3 * application.strike_count, 9)
            application.score_total = sum(application[f'score_{criterion}'] for criterion in 'abcdef')
            application.score_complete = not application.score_a_pending and application.interview_complete and all(
                criteria.values())
            application.is_eligible = application.score_complete and \
                application.score_total >= application.call_id.min_score

    def _ems_staff_scores(self):
        """Art. 11 of the staff call: 1 + 2 + 3 + 4 + 5, max 10. Criterion 3 adds up the merits, up
        to 2."""
        merits = self.merit_ids
        self.update({
            'score_plan': self.plan_score,
            'score_last_mobility': self._ems_staff_mobility_score(),
            'score_projects': min(sum(merits.filtered(lambda merit: merit.kind in PROJECT_MERITS).mapped('points')),
                                  2.0),
            'score_staff_language': STAFF_LANGUAGE_SCORES.get(self._ems_staff_language_level(), 0.0),
            'score_seniority': SENIORITY_SCORES.get(self._ems_staff_seniority(), 0.0),
        })
        self.score_total = sum(self[name] for name in STAFF_SCORE_FIELDS)
        self.score_complete = self.plan_complete and self.merits_checked and bool(
            self._ems_staff_mobility() and self._ems_staff_seniority())
        self.is_eligible = self.score_complete and self.score_total >= self.call_id.min_score

    @api.depends('declared_never_staff_mobility', 'declared_centre_start_date', 'call_id.date_close')
    def _compute_declared_staff_bands(self):
        """Criteria 2 and 5 from what the applicant declared: never had a staff mobility (else the
        team sets the last one), and seniority in whole months up to the call's closing date."""
        utils = self.env['ems.datetime_utils']
        for application in self:
            application.declared_last_staff_mobility = 'never' if application.declared_never_staff_mobility else False
            start, close = application.declared_centre_start_date, application.call_id.date_close
            seniority = False
            if start and close:
                close = utils.utc_datetime_to_local(close.replace(tzinfo=UTC))
                months = (close.year - start.year) * 12 + close.month - start.month
                seniority = 'y0' if months < 12 else 'y1' if months < 24 else 'y2' if months < 60 else 'y5'
            application.declared_seniority = seniority

    @api.depends('state', 'score_complete', 'score_a_pending', 'interview_complete', 'needs_draw', 'plan_complete',
                 'merits_checked', 'language_level', 'declared_language_level', 'fewer_opportunities_check',
                 'fewer_opportunities', 'first_mobility', 'first_mobility_ems', 'last_staff_mobility',
                 'declared_last_staff_mobility', 'mobility_bands', 'seniority', 'declared_seniority',
                 'document_ids.review_state')
    def _compute_score_missing(self):
        for application in self:
            missing = application._ems_score_missing() if application.state in RANKED_STATES else []
            application.score_missing = ", ".join(missing).capitalize()

    def _ems_score_missing_keys(self):
        """What keeps the score from being complete (the 2026-11-04 usage test: the list only gave
        who, not what), as the keys of `_ems_score_missing_labels`."""
        self.ensure_one()
        if self.audience == 'staff':
            missing = [name for name in ('plan_complete', 'merits_checked') if not self[name]]
            if not self._ems_staff_mobility():
                missing.append('last_staff_mobility' if self.mobility_bands else 'first_mobility')
            missing += ['seniority'] if not self._ems_staff_seniority() else []
        else:
            missing = ['score_a_pending'] if self.score_a_pending else []
            missing += [] if self.interview_complete else ['interview_complete']
            missing += [name for name, value in self._ems_team_criteria().items() if not value]
        return missing + (['needs_draw'] if self.needs_draw else [])

    def _ems_score_missing_labels(self):
        """Issue #999: each missing part in one or two words, short enough for a list column."""
        return {'score_a_pending': _("record"), 'interview_complete': _("interview"),
                'language_level': _("languages"), 'fewer_opportunities_check': _("fewer opportunities"),
                'first_mobility': _("first mobility"), 'plan_complete': _("plan"), 'merits_checked': _("merits"),
                'last_staff_mobility': _("last mobility"), 'seniority': _("seniority"), 'needs_draw': _("draw")}

    def _ems_score_missing(self):
        labels = self._ems_score_missing_labels()
        return [labels[key] for key in self._ems_score_missing_keys()]

    def _ems_team_criteria(self):
        """Issue #982: criteria C, D and E as they count, by the name of the team's field: what the
        Erasmus team set by hand, else what EMS works out (False while it can't yet)."""
        self.ensure_one()
        return {'language_level': self._ems_language_level(),
                'fewer_opportunities_check': self._ems_fewer_opportunities(),
                'first_mobility': self.first_mobility or self.first_mobility_ems}

    def _ems_language_level(self):
        """Criterion C: the team's level; else the declared one, None at once, any other once the
        certificate asked for it is valid."""
        declared = self.declared_language_level
        if self.language_level or declared == 'none':
            return self.language_level or declared
        return declared if self._ems_document_valid('language_declared') else False

    def _ems_fewer_opportunities(self):
        """Criterion D: the team's decision; else no when nothing is declared, yes once the evidence
        is valid."""
        if self.fewer_opportunities_check or not self.fewer_opportunities:
            return self.fewer_opportunities_check or 'no'
        return 'yes' if self._ems_document_valid('fewer_opportunities') else False

    def _ems_document_valid(self, requirement):
        """Whether the application's document of `requirement` is valid (the lines already loaded)."""
        return any(line.review_state == 'valid' for line in self.document_ids
                   if line.call_document_id.requirement == requirement)

    @api.model
    def _ems_language_levels(self, audience):
        """The levels the portal offers `audience`: {key: label}. The staff call starts at B2."""
        labels = dict(self._fields['declared_language_level']._description_selection(self.env))
        return {key: label for key, label in labels.items() if audience == 'student' or key not in STUDENT_ONLY_LEVELS}

    def _ems_check_language_level(self, level):
        if level not in (False, None, *self._ems_language_levels(self.audience)):
            raise UserError(_("Choose one of the language levels."))

    def _ems_staff_mobility(self):
        """Criterion 2: the Erasmus team's correction, else what EMS says: whether it is their first
        staff mobility or, in a call that keeps the bands, when the last one was."""
        if self.mobility_bands:
            return self.last_staff_mobility or self.declared_last_staff_mobility
        return self.first_mobility or self.first_mobility_ems

    def _ems_staff_mobility_score(self):
        scores = LAST_MOBILITY_SCORES if self.mobility_bands else FIRST_STAFF_MOBILITY_SCORES
        return scores.get(self._ems_staff_mobility(), 0.0)

    def _ems_staff_seniority(self):
        """Criterion 5: the Erasmus team's correction, else what the applicant declared."""
        return self.seniority or self.declared_seniority

    def _ems_staff_language_level(self):
        """Criterion 4: the level the Erasmus team recorded after checking the certificate, else
        the one the applicant declared (none if they declared nothing)."""
        return self.language_level or self.declared_language_level or 'none'

    @api.depends('state', 'modality_id', 'score_total', 'score_complete', 'score_d', 'score_e',
                 'interview_english', 'grade_average', 'draw_order', 'score_plan', 'score_seniority',
                 'declared_centre_start_date',
                 'call_id.application_ids.state', 'call_id.application_ids.modality_id',
                 'call_id.application_ids.score_total', 'call_id.application_ids.score_complete',
                 'call_id.application_ids.score_d', 'call_id.application_ids.score_e',
                 'call_id.application_ids.interview_english', 'call_id.application_ids.grade_average',
                 'call_id.application_ids.draw_order', 'call_id.application_ids.score_plan',
                 'call_id.application_ids.score_seniority', 'call_id.application_ids.declared_centre_start_date')
    def _compute_rank(self):
        """Rank among the admitted applications (and their results) of the same modality, by total and art. 12's
        tie-breaks, then the draw. Only once every one of them has a complete score. A staff call ranks
        everyone in one list (issue #686). A tied set needs a draw until each of its applications has
        its own drawn position: also when someone joins a set already drawn (a claim upheld), who would
        otherwise go first with no draw at all."""
        self.rank = 0
        self.needs_draw = False
        for (call, modality), applications in self.grouped(lambda application: (
                application.call_id, application.audience == 'student' and application.modality_id)).items():
            ranked = call.application_ids.filtered(
                lambda application: application.state in RANKED_STATES and (
                    call.audience == 'staff' or application.modality_id == modality))
            if not ranked or not all(ranked.mapped('score_complete')):
                continue
            keys = {application: application._ems_rank_key() for application in ranked}
            ordered = sorted(keys.values())
            tied = ranked.grouped(lambda application: keys[application][:-1])
            for application in applications & ranked:
                application.rank = ordered.index(keys[application]) + 1
                draws = tied[keys[application][:-1]].mapped('draw_order')
                application.needs_draw = len(draws) > 1 and (0 in draws or len(set(draws)) < len(draws))

    def _ems_rank_key(self):
        """Total, then the call's tie-breaks (students: art. 12; staff, art. 11: mobility plan, then
        more seniority at the centre, by the month and year declared in the form, not by the band of
        criterion 5), then the draw."""
        self.ensure_one()
        if self.audience == 'staff':
            start = self.declared_centre_start_date
            return (-self.score_total, -self.score_plan, -self.score_seniority,
                    start.year * 12 + start.month if start else float('inf'), self.draw_order)
        return (-self.score_total, -self.score_d, -self.score_e, -self.interview_english, -self.grade_average,
                self.draw_order)

    def _compute_display_name(self):
        for application in self:
            application.display_name = f"{application.partner_id.name} - {application.call_id.name}"

    @api.model_create_multi
    def create(self, vals_list):
        """One document line per document the call asks for."""
        check_workflow_create(self, vals_list)
        Call = self.env['ems.erasmus.call']
        for vals in vals_list:
            if vals.get('call_id') and 'document_ids' not in vals:
                vals['document_ids'] = [(0, 0, {'call_document_id': document.id})
                                        for document in Call.browse(vals['call_id']).document_ids]
        return super().create(vals_list)

    def write(self, vals):
        """The state, the frozen scoring data and who checked what only change through the actions
        (ems.erasmus.workflow, audit R-25)."""
        check_workflow_write(self, vals)
        if not self.env.su and not self._ems_can_manage():
            raise AccessError(_("Only the Erasmus team changes an application."))
        now = fields.Datetime.now()
        for name in STAMPED_FIELDS:
            if name in vals:
                vals.update({f'{name}_user_id': self.env.uid, f'{name}_date': now})
        result = super().write(vals)
        if 'declared_never_staff_mobility' in vals:
            # Issue #1003: the team corrects the declaration itself once the call is closed.
            self.filtered('first_mobility_ems')._ems_freeze_first_mobility()
        if 'modality_id' in vals:
            # Issue #687: a corrected modality brings its documents; issue #788, its project if only one fits.
            self.mobility_ids._ems_sync_open_requirements()._ems_fill_project()
        if {'interview_date', 'interview_place'} & set(vals):
            # Issue #1043: the evaluators' tasks are their reminder on the day of the interview.
            self.interview_ids._ems_refresh_activities()
        return result

    @api.depends_context('uid')
    def _compute_scores_hidden(self):
        hidden = self.browse() if self.env.su or self._ems_can_manage() else self._ems_panel_pending()
        for application in self:
            application.scores_hidden = application in hidden

    def _ems_panel_pending(self):
        """The staff applications whose call's panel has not rated every plan yet."""
        return self.sudo().filtered(lambda application: application.audience == 'staff' and not all(
            application.call_id.application_ids.filtered(
                lambda other: other.state in RANKED_STATES).mapped('plan_complete'))).with_env(self.env)

    def _read_format(self, fnames, load='_classic_read'):
        """The staff's points read as 0 outside the Erasmus team while the panel is rating
        (PANEL_PENDING_HIDDEN), whatever reads them (read, search_read, the web client). Their rank
        is 0 until then anyway (_compute_rank)."""
        result = super()._read_format(fnames, load=load)
        hidden = set(fnames) & set(PANEL_PENDING_HIDDEN)
        if not hidden or self.env.su or self._ems_can_manage():
            return result
        pending = self._ems_panel_pending()
        for vals in result:
            if vals['id'] in pending.ids:
                vals.update(dict.fromkeys(hidden, 0.0))
        return result

    def unlink(self):
        """An application whose documents are evidence is kept (its lines would go in cascade)."""
        check_kept(self, self.filtered(lambda application: application.document_ids._ems_evidence()))
        return super().unlink()

    # --- team actions ----------------------------------------------------------------------

    def action_open_employee(self):
        """Issue #784 (7.8): the teacher's staff record, from the application's button."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'hr.employee', 'res_id': self.employee_id.id,
                'views': [(False, 'form')]}

    def action_request_subsanation(self):
        """Ask the applicant to correct or complete the documents marked as needing changes or
        missing, and email them the list and the deadline: the call's, the same for everybody
        (issue #979, `_ems_subsanation_deadline`)."""
        self._ems_check_manager()
        for application in self:
            blocker = application._ems_subsanation_blocker()
            if blocker:
                raise UserError(blocker)
        self._ems_request_subsanation()

    def action_request_subsanation_bulk(self):
        """The list's "Request corrections" (issue #979): it asks those that can and says why not
        the rest, like the list's "Admit"."""
        ready, reasons = self._ems_split_ready(lambda application: application._ems_subsanation_blocker())
        messages = [_("Corrections requested: %s.", len(ready))]
        if ready:
            ready._ems_request_subsanation()
            messages.append(_("Deadline: %s.", ", ".join(ready.call_id.mapped(lambda call: call._ems_local_deadline()))))
        return self._ems_bulk_notification(messages, _("Not requested:"), reasons)

    def action_notify_changes(self):
        """Issue #979: while the call is open, tell the applicant which documents to change, with
        the team's comments, in one email for all of them; they correct them from the portal."""
        self._ems_check_manager()
        for application in self:
            blocker = application._ems_notify_changes_blocker()
            if blocker:
                raise UserError(blocker)
        self._ems_send('ems.email_template_erasmus_document_needs_change')
        return self._ems_notification(_("Changes notified: %s.", len(self)), 'success')

    def action_notify_changes_bulk(self):
        """The list's "Tell what to correct": those that can, and why not the rest."""
        ready, reasons = self._ems_split_ready(lambda application: application._ems_notify_changes_blocker())
        if ready:
            ready._ems_send('ems.email_template_erasmus_document_needs_change')
        return self._ems_bulk_notification([_("Changes notified: %s.", len(ready))], _("Not notified:"), reasons)

    def _ems_split_ready(self, blocker):
        """A list action on many applications (issue #979): those with no `blocker` reason, and the
        reasons of the rest."""
        self._ems_check_manager()
        blockers = {application: blocker(application) for application in self}
        ready = self.filtered(lambda application: not blockers[application])
        return ready, [reason for reason in blockers.values() if reason]

    def _ems_bulk_notification(self, messages, heading, reasons):
        """The notification of a list action: what was done, then `heading` and each reason why not."""
        if reasons:
            messages = [*messages, heading, *reasons]
        return self._ems_notification(" ".join(messages), 'warning' if reasons else 'success')

    def action_fill_exclusion_reason(self):
        """Issue #979: once the corrections deadline has passed, write the reason (the documents not
        corrected) for the team to check or edit before excluding, always by hand."""
        self._ems_check_manager()
        for application in self:
            if not application.subsanation_expired:
                raise UserError(self.env['ems.base'].ems_elide(_(
                    "The corrections deadline of %s has not passed yet.", application.partner_id.name)))
            application.exclusion_reason = _(
                "Has not corrected %s within the deadline.",
                ", ".join(application.document_ids.filtered('correction_requested').mapped('name')))

    def _ems_notify_changes_blocker(self):
        """Why the changes of this application cannot be notified now, or an empty string."""
        self.ensure_one()
        name = self.partner_id.name
        if self.state != 'submitted' or not self.call_id.is_accepting:
            return self.env['ems.base'].ems_elide(_(
                "The changes of %s are notified while the call is open; after closing, request the corrections.",
                name))
        to_change = self._ems_documents_to_change()
        if not to_change:
            return _("%s has no document marked as needing changes.", name)
        uncommented = to_change.filtered(lambda line: not (line.review_comment or '').strip())
        if uncommented:
            return self.env['ems.base'].ems_elide(_("Write what to change in %(documents)s of %(name)s first.",
                                                    documents=", ".join(uncommented.mapped('name')), name=name))
        return ''

    def _ems_documents_to_change(self):
        """The document lines marked as needing changes (what "Tell what to correct" emails)."""
        self.ensure_one()
        return self.document_ids.filtered(lambda line: line.review_state == 'needs_change')

    def _ems_subsanation_blocker(self):
        """Why the corrections of this application cannot be asked for now, or an empty string."""
        self.ensure_one()
        name = self.partner_id.name
        if self.state != 'submitted':
            return self.env['ems.base'].ems_elide(_("The application of %s is not pending review.", name))
        if not self.can_request_subsanation:
            # Issue #979: while the call is open the applicant corrects from the portal.
            return self.env['ems.base'].ems_elide(_(
                "The corrections of %s are asked for once the call is closed and before the admission list is "
                "published.", name))
        if not self._ems_documents_to_correct():
            return _("%s has no document marked as needing changes or missing.", name)
        return ''

    def _ems_request_subsanation(self):
        """Ask these applications (already checked) for their corrections."""
        for call in self.call_id:
            call._ems_subsanation_deadline()
        for application in self:
            application._ems_documents_to_correct().sudo().correction_requested = True
        self._ems_activities_done()
        self._ems_set_state('subsanation')
        self._ems_send('ems.email_template_erasmus_application_subsanation')

    def _ems_admit_blocker(self):
        """Why this submitted application cannot be admitted now, or an empty string when it can."""
        self.ensure_one()
        if not self._ems_still_eligible():
            return _("%s no longer meets the call's requirements: not a student of one of its levels (a teacher of "
                     "one of its levels or of the Direction, in a staff call).", self.partner_id.name)
        # Issue #978: the evidence of fewer opportunities stops admitting it until it is valid or the
        # team decides the criterion (e.g. a grant still being processed): No scores D = 0, Yes 10.
        pending = self.document_ids.filtered(lambda line: line.is_required and line.review_state != 'valid' and not (
            line.call_document_id.requirement == 'fewer_opportunities' and self.fewer_opportunities_check))
        if not pending:
            return ''
        states = dict(pending._fields['file_state']._description_selection(self.env))
        reason = self.env['ems.base'].ems_elide(_(
            "The application of %(name)s cannot be admitted yet: %(documents)s.", name=self.partner_id.name,
            documents="; ".join(f"{line.name}: {states[line.file_state].lower()}" for line in pending)))
        if 'fewer_opportunities' in pending.call_document_id.mapped('requirement'):
            reason += " " + _("If the evidence of fewer opportunities does not arrive in time, decide \"%s\" on the "
                              "application.", self._fields['fewer_opportunities_check']._description_string(self.env))
        return reason

    def _ems_still_eligible(self):
        """Whether the applicant still meets the call's requirements (students' art. 5, staff's
        art. 6) when admitted. EMS already checked them when the application was created (only the
        portal creates one, `_ems_portal_get_or_create`), so they are never ticked by hand (issue
        #974); this only catches whoever left the centre or changed level since. A previous
        Erasmus+ mobility rules nobody out: it only scores (criterion E, `first_mobility`)."""
        self.ensure_one()
        if not self.partner_id.active:
            return False
        if self.audience == 'staff':
            return bool(self.employee_id) and self.call_id._ems_staff_can_apply(self.employee_id)
        return bool(self.call_id._ems_modality_for(self.partner_id))

    def action_admit(self):
        self._ems_check_manager()
        for application in self:
            application._ems_check_state(('submitted',))
            blocker = application._ems_admit_blocker()
            if blocker:
                raise UserError(blocker)
        warning = self._ems_admit()
        return self._ems_notification(warning, 'warning') if warning else None

    def action_admit_bulk(self):
        """The list's "Admit" (adriamt, 2026-12-10: a whole call admitted one by one): it admits
        every selected application that is ready and leaves the rest as they are, saying why each
        one was not admitted, instead of failing the whole selection on the first one."""
        to_review = self.filtered(lambda application: application.state == 'submitted')
        ready, not_admitted = to_review._ems_split_ready(lambda application: application._ems_admit_blocker())
        warning = ready._ems_admit() if ready else ''
        messages = [_("Applications admitted: %s.", len(ready)), warning]
        if not_admitted:
            messages += [_("Not admitted:"), *not_admitted]
        if self - to_review:
            messages.append(_("Not pending review, left as they were: %s.", len(self - to_review)))
        return self._ems_notification(" ".join(filter(None, messages)),
                                      'warning' if warning or not_admitted else 'success')

    def _ems_admit(self):
        """Admit these applications (already checked); returns the warning for the team, if any."""
        self._ems_activities_done()
        self._ems_set_state('admitted')
        # The 2026-11-04 usage test: a teacher without a DNI in their employee file stops the list of
        # who goes, so the team is told now, not then. Since issue #999 it is required to submit: only
        # one removed after that gets here.
        missing = self.filtered(lambda application: application.audience == 'staff'
                                and not application._ems_identity_document())
        if not missing:
            return ''
        message = _("Ask the Secretary to fill in the identity document (DNI/NIE or passport) in the employee file "
                    "of: %s. Without it, the resolution lists cannot be prepared.",
                    ", ".join(missing.partner_id.mapped('name')))
        for application in missing:
            application.chatter(message)
        return message

    def _ems_notification(self, message, level):
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': level, 'sticky': level != 'success', 'message': message,
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_exclude(self):
        """Also on an admitted application: not attending the interview excludes (art. 11). The
        evaluations still to score go away with their tasks; once the admission list is published,
        the applicant learns the reason by email instead of waiting for the next list."""
        self._ems_check_manager()
        for application in self:
            application._ems_check_state(('submitted', 'subsanation', 'admitted'))
            if not (application.exclusion_reason or '').strip():
                raise UserError(_("Write the exclusion reason first."))
        self._ems_activities_done()
        self._ems_set_state('excluded')
        for evaluations in (self.sudo().interview_ids, self.sudo().plan_rating_ids):
            evaluations.filtered(lambda evaluation: evaluation.state == 'draft').unlink()
        self.filtered(lambda application: 'admission' in application.call_id._ems_published_resolutions().mapped(
            'kind'))._ems_send('ems.email_template_erasmus_application_excluded')

    def action_back_to_review(self):
        self._ems_check_manager()
        for application in self:
            application._ems_check_state(('admitted', 'excluded'))
        self._ems_set_state('submitted')

    def action_send_interview_call(self):
        """Email the applicant the interview's date and place, at least 24 hours ahead (art. 11). The
        date is only recorded for those it was sent to; the team is told who has no address."""
        self._ems_check_manager()
        limit = self.call_id._ems_now() + timedelta(hours=24)
        for application in self:
            application._ems_check_state(('admitted',))
            if application.audience != 'student':
                raise UserError(_("Only the students' call has interviews."))
            if not application.interview_date:
                raise UserError(_("Set the interview date of %s first.", application.partner_id.name))
            if application.interview_date < limit:
                raise UserError(_("The interview call must be sent at least 24 hours before the interview."))
        sent = self._ems_send('ems.email_template_erasmus_interview_call')
        sent.sudo().write({'interview_call_date': fields.Datetime.now()})
        if self - sent:
            return self._ems_notification(
                _("The interview notice was not sent to: %s. They have no email address: tell them the day, the time "
                  "and the place yourself, or add the address and send the notice again.",
                  ", ".join((self - sent).partner_id.mapped('name'))), 'warning')

    @api.depends('mobility_ids.project_id', 'mobility_ids.state')
    def _compute_project_id(self):
        for application in self:
            application.project_id = application.mobility_ids.filtered(
                lambda mobility: mobility.state != 'cancelled')[:1].project_id

    @api.depends('rank', 'is_eligible', 'score_complete', 'modality_id.places', 'call_id.project_place_ids.places')
    def _compute_ranking_result(self):
        for application in self:
            application.ranking_result = application.score_complete and application.rank and \
                application._ems_ranking_result()

    @api.depends('state', 'document_ids.review_state', 'document_ids.attachment_ids')
    def _compute_documents_to_review(self):
        """A draft is not the team's to review yet (the 2026-11-04 usage test), nor one never
        submitted (issue #978)."""
        for application in self:
            application.documents_to_review = application.state not in NOT_APPLIED and len(application.document_ids.filtered(
                lambda line: line.stage == 'application' and line.file_state == 'to_review'))

    @api.depends('state', 'call_id.state', 'call_id.has_admission_list')
    def _compute_can_request_subsanation(self):
        """Issue #979: only after closing, before the admission list (while open the applicant
        corrects from the portal)."""
        for application in self:
            application.can_request_subsanation = application.state == 'submitted' and \
                application.call_id.state == 'closed' and not application.call_id.has_admission_list

    @api.depends('state', 'call_id.is_accepting', 'document_ids.review_state')
    def _compute_can_notify_changes(self):
        """Issue #979: while the call is open, with a document marked as needing changes."""
        for application in self:
            application.can_notify_changes = application.state == 'submitted' and \
                application.call_id.is_accepting and bool(application._ems_documents_to_change())

    @api.depends('state', 'document_ids.review_state', 'document_ids.attachment_ids', 'document_ids.is_required')
    def _compute_documents_to_correct(self):
        """Issue #979: under review (or correcting), the documents to change or missing."""
        for application in self:
            application.documents_to_correct = application.state in ('submitted', 'subsanation') and \
                len(application._ems_documents_to_correct())

    @api.depends('state', 'call_id.state', 'document_ids.review_state', 'document_ids.correction_requested')
    def _compute_corrections_not_requested(self):
        """Issue #979: after closing, documents marked as needing changes and no corrections asked
        for them yet (the form's warning)."""
        for application in self:
            application.corrections_not_requested = application.state == 'submitted' and \
                application.call_id.state == 'closed' and bool(application._ems_documents_to_change().filtered(
                    lambda line: not line.correction_requested))

    @api.depends('state', 'call_id.subsanation_deadline')
    def _compute_subsanation_expired(self):
        """Issue #979: corrections asked for and their deadline passed (the call warns of them)."""
        for application in self:
            application.subsanation_expired = application.state == 'subsanation' and \
                not application._ems_subsanation_open()

    def _ems_ranking_result(self):
        """Issue #685: selected within the modality's places, reserve after them, not selected
        below the minimum score. A staff call, within the places of all its projects (issue #772)."""
        self.ensure_one()
        if not self.is_eligible:
            return 'not_selected'
        places = self.call_id._ems_places(self.modality_id)
        return 'selected' if self.rank <= places else 'reserve'

    def action_export_participants(self):
        """Issue #685: the spreadsheet of the people who accepted a place, served by
        EmsErasmusExportController (it carries personal data: Erasmus team only)."""
        accepted = self._ems_participants()
        return {
            'type': 'ir.actions.act_url',
            'url': f"/ems/erasmus/participants?application_ids={','.join(map(str, accepted.ids))}",
            'target': 'download',
        }

    def _ems_participants(self):
        """The applications in self whose applicant accepted a place, for the Erasmus team only."""
        if not self._ems_can_manage():
            raise AccessError(_("Only the Erasmus team exports the participants."))
        accepted = self.filtered(lambda application: application.state == 'accepted')
        if not accepted:
            raise UserError(_("Nobody has accepted a place yet."))
        return accepted

    def _ems_participants_xlsx(self):
        """The participants as an .xlsx: one row per application, PARTICIPANT_HEADERS' columns. Each
        download is logged (audit D-10)."""
        applications = self._ems_participants().sudo().sorted(lambda application: application.partner_id.name)
        content = self._ems_participants_workbook([application._ems_participant_row()
                                                   for application in applications])
        for call in applications.call_id:
            self.env['ems.erasmus.export']._ems_log_spreadsheet(
                call, len(applications.filtered(lambda application: application.call_id == call)))
        return content

    @api.model
    def _ems_participants_workbook(self, rows):
        """The participants' spreadsheet, one sheet with PARTICIPANT_HEADERS' columns: the format an
        external tool reads, shared by the calls and the group mobilities (issue #703); never change
        its columns."""
        stream = io.BytesIO()
        workbook = xlsxwriter.Workbook(stream, {'in_memory': True})
        sheet = workbook.add_worksheet(PARTICIPANT_SHEET)
        bold = workbook.add_format({'bold': True})
        date_format = workbook.add_format({'num_format': 'dd/mm/yyyy'})
        sheet.write_row(0, 0, PARTICIPANT_HEADERS, bold)
        for row, values in enumerate(rows, start=1):
            values = list(values)
            birth_date = values.pop(6)
            sheet.write_row(row, 0, values[:6])
            if birth_date:
                sheet.write_datetime(row, 6, birth_date, date_format)
            sheet.write_row(row, 7, values[6:])
        sheet.set_column(0, len(PARTICIPANT_HEADERS) - 1, 18)
        workbook.close()
        return stream.getvalue()

    def _ems_participant_row(self):
        """The values of PARTICIPANT_HEADERS for this applicant, the birth date as a datetime.
        The legal guardian columns, only for minors: every family contact, in the same order."""
        self.ensure_one()
        if self.audience == 'staff':
            return self._ems_staff_row(self.employee_id, self.partner_id)
        return self._ems_student_row(self.partner_id, self.is_minor)

    @api.model
    def _ems_student_row(self, partner, is_minor, bank=True):
        """A student's row, from their contact; `bank` False leaves the bank columns empty."""
        group = partner.main_group_id
        bank = partner.bank_ids[:1] if bank else self.env['res.partner.bank']
        family = partner._ems_family_contacts() if is_minor else self.env['res.partner']
        address = partner._display_address(without_company=True).replace('\n', ', ').strip(', ')
        birth_date = partner.birth_date and fields.Datetime.to_datetime(partner.birth_date)
        return [
            partner.firstname or '', partner.lastname or '', partner.document_id or partner.passport_id or '',
            partner.email or '', partner.phone or partner.mobile or '', address, birth_date,
            partner.citizenship_id.name or '', '', group.study_id.acronym or '', group.course or '',
            bank.acc_holder_name or (bank and partner.name) or '', bank.bank_id.name or '', bank.bank_id.bic or '',
            bank.sanitized_acc_number or '',
            ', '.join(family.mapped('name')), ', '.join(contact.email or '' for contact in family),
            ', '.join(contact.phone or contact.mobile or '' for contact in family),
        ]

    @api.model
    def _ems_staff_row(self, employee, partner, bank=True):
        """Issue #686: a staff member's row, from their employee file. The cycle, the year and the
        legal guardian columns stay empty, and so does the gender (decided 2026-10-22); `bank`
        False leaves the bank columns empty too."""
        bank = employee.bank_account_id if bank else self.env['res.partner.bank']
        address = ', '.join(filter(None, [employee.private_street, employee.private_street2, employee.private_zip,
                                          employee.private_city, employee.private_state_id.name,
                                          employee.private_country_id.name]))
        birth_date = employee.birthday and fields.Datetime.to_datetime(employee.birthday)
        return [
            partner.firstname or employee.name or '', partner.lastname or '',
            employee.identification_id or employee.passport_id or '',
            employee.private_email or employee.work_email or '', employee.private_phone or employee.mobile_phone or '',
            address, birth_date, employee.country_id.name or '', '', '', '',
            bank.acc_holder_name or (bank and employee.name) or '', bank.bank_id.name or '', bank.bank_id.bic or '',
            bank.sanitized_acc_number or '', '', '', '',
        ]

    def _ems_identity_missing_text(self):
        """Issue #999: a staff applicant without a DNI/NIE or passport in their employee file can't
        submit (the lists can't be prepared without it); they fill it in themselves in My Profile."""
        return _("Add your DNI or NIE (or passport) to your profile before submitting the application: My Profile, "
                 "Private Information tab.")

    def _ems_identity_document(self):
        """The applicant's identity document: a student's from their contact, a staff member's
        from their employee file (DNI/NIE, else passport)."""
        self.ensure_one()
        record = self.sudo().employee_id if self.audience == 'staff' else self.sudo().partner_id
        number = record.identification_id if self.audience == 'staff' else record.document_id
        return number or record.passport_id or ''

    def _ems_freeze_scoring_data(self):
        """Copy the record average (A) and the conduct warnings (F) as EMS has them now: what the
        selection is based on. The warnings are never recomputed afterwards; the average, only when
        the Erasmus team asks for it (issue #945, `_ems_freeze_grade_average`)."""
        self._ems_freeze_grade_average()
        self._ems_freeze_first_mobility()
        for application in self.sudo():
            study = application.partner_id.main_group_id.study_id
            strikes = self.env['ems.strike'].sudo().search([
                ('student_id', '=', application.partner_id.id), ('group_id.study_id', '=', study.id),
                ('date', '<=', application.call_id.date_close)]) if study else self.env['ems.strike']
            application.write({'strike_ids': [(6, 0, strikes.ids)], 'strike_count': len(strikes)})

    def _ems_freeze_first_mobility(self):
        """Issue #982, criterion E (art. 12): no earlier Erasmus+ mobility as a student, planned or
        done, starting before the call closed; for a higher-education modality (GS), no earlier
        higher-education one (those of GM don't count). Staff, criterion 2 (issue #1003): they declare
        they have done none from the centre, and EMS has no earlier one as staff (accompanying a group
        doesn't count). One read of the history for every applicant."""
        if not self:
            return
        applications = self.sudo()
        utils = self.env['ems.datetime_utils']
        self.env.flush_all()  # a SQL view over the mobilities: their pending writes first
        earlier = {}
        for line in self.env['ems.erasmus.history'].sudo().search_read(
                [('partner_id', 'in', applications.partner_id.ids), ('role', 'in', ('student', 'staff'))],
                ['partner_id', 'role', 'project', 'date_start']):
            earlier.setdefault((line['partner_id'][0], line['role']), []).append(line)
        for application in applications:
            close = utils.utc_datetime_to_local(application.call_id.date_close.replace(tzinfo=UTC)).date()
            hed = application.modality_id.project == 'ka131_hed'
            counted = [line for line in earlier.get((application.partner_id.id, application.audience), [])
                       if line['date_start'] and line['date_start'] < close
                       and (not hed or line['project'] == 'ka131_hed')]
            declared = application.audience == 'student' or application.declared_never_staff_mobility
            application.first_mobility_ems = 'yes' if declared and not counted else 'no'

    def _ems_freeze_grade_average(self):
        """Copy the record average (A) and its modules as EMS has them now. Returns
        {application: (previous average or None, new average or None)}, None meaning no average in EMS."""
        Grade = self.env['ems.erasmus.application.grade'].sudo()
        now = fields.Datetime.now()
        changes = {}
        for application in self.sudo():
            grades = application._ems_grade_values()
            average, hours = self._ems_grade_average(grades)
            changes[application] = (application.grade_average_ems if application.grade_average_from_ems else None,
                                    average if hours else None)
            application.grade_line_ids.unlink()
            Grade.create([{**vals, 'application_id': application.id} for vals in grades])
            application.write({'scoring_frozen_date': now, 'grade_average_ems': average,
                               'grade_average_from_ems': bool(hours)})
        return changes

    def _ems_grade_values(self):
        self.ensure_one()
        return self._ems_partner_grade_values(
            self.partner_id, self.call_id.course_id.name or self.env.company.current_course_id.name)

    @api.model
    def _ems_grade_average(self, grades):
        """The record average of `_ems_partner_grade_values`' modules, weighted by their hours,
        and those hours (0: nothing to average)."""
        hours = sum(vals['hours'] for vals in grades)
        return (round(sum(vals['grade'] * vals['hours'] for vals in grades) / hours, 2) if hours else 0.0), hours

    @api.model
    def _ems_partner_grade_values(self, partner, course_name):
        """The modules of `partner`'s current cycle for the record average, as values of
        ems.erasmus.application.grade: one per module, its most recent grade (this course's
        grade lines, then the year records from the latest course). Convalidated and recognised
        modules are left out, and so are modules with nothing evaluated. Issue #701: group
        mobilities rank with the same average."""
        study = partner.main_group_id.study_id
        if not study:
            return []
        found = {}  # module -> its values, None when it is left out
        lines = self.env['ems.grade_subject_line'].sudo().search([
            ('student_id', '=', partner.id), ('grade_subject_id.subject_id.study_ids', 'in', study.ids)])
        for subject, subject_lines in lines.grouped(lambda line: line.grade_subject_id.subject_id).items():
            last = max(subject_lines, key=lambda line: line.grade_subject_id.round)
            if last.is_convalidated:
                found[('subject', subject.id)] = None
            elif last.computed_is_scored or last.internal_is_scored:
                grade = last.computed_score if last.computed_is_scored else last.internal_score
                found[('subject', subject.id)] = self._ems_grade_vals(subject, subject.display_name, course_name, grade)
        records = self.env['ems.student.year_record'].sudo().search([
            ('student_id', '=', partner.id), ('study_id', '=', study.id), ('is_provisional', '=', False)])
        for record in records.sorted(lambda record: record.course_id.start, reverse=True):
            for subject_record in record.subject_record_ids:
                key = ('subject', subject_record.subject_id.id) if subject_record.subject_id \
                    else ('name', subject_record.subject_name)
                if key in found:
                    continue
                if subject_record.is_convalidated or subject_record.is_recognized:
                    found[key] = None
                elif subject_record.has_final:
                    grade = subject_record.final_grade
                elif subject_record.is_overridden or subject_record.outcome_record_ids.filtered('final_is_scored'):
                    grade = subject_record.internal_grade
                else:
                    continue
                if key not in found:
                    found[key] = self._ems_grade_vals(subject_record.subject_id, subject_record.subject_name,
                                                      record.course_id.name, grade)
        return [vals for vals in found.values() if vals]

    @api.model
    def _ems_grade_vals(self, subject, subject_name, course_name, grade):
        return {'subject_id': subject.id, 'subject_name': subject_name, 'course_name': course_name,
                'grade': grade, 'hours': subject.total_hours}

    # --- portal ----------------------------------------------------------------------------

    @api.model
    def _ems_portal_get_or_create(self, call, partner):
        """`partner`'s application to `call`, created (as a draft) on the first visit while the
        call accepts applications."""
        application = self.search([('call_id', '=', call.id), ('partner_id', '=', partner.id)])
        if application:
            return application
        if call not in partner._ems_erasmus_calls():
            raise UserError(_("You cannot apply to this call."))
        if not call.is_accepting:
            raise UserError(_("This call is not accepting applications."))
        if call.audience == 'staff':
            # Issue #686: one application per person, its modality assigned by the team after selection.
            return self.create({'call_id': call.id, 'partner_id': partner.id,
                                'employee_id': partner._ems_erasmus_employee().id})
        return self.create({'call_id': call.id, 'partner_id': partner.id,
                            'modality_id': call._ems_modality_for(partner).id})

    def _ems_portal_save(self, answers, uploads, links=None):
        """Save what the applicant sent from the portal. `answers`: values of ANSWER_FIELDS, only
        while the call accepts applications. `uploads`: {call document id: [(file name, bytes)]},
        also during subsanation, until its deadline, for the documents asked for. `links`: {call
        document id: url}, the same way, for a document handed in as a link."""
        self.ensure_one()
        answers = {key: value for key, value in answers.items() if key in ANSWER_FIELDS[self.audience]}
        self._ems_check_language_level(answers.get('declared_language_level'))
        if answers:
            if not self._ems_portal_editable():
                raise UserError(_("The application can no longer be changed."))
            if self.audience == 'student':
                answers['image_consent'] = self.partner_id.auth_image
            self.write(answers)
        lines = {line.call_document_id.id: line for line in self.document_ids}
        editable = self._ems_portal_editable()
        correctable = self._ems_portal_correctable()
        # Every valid document is kept and the refused ones are reported together: a CV that is not a
        # PDF no longer loses the video link pasted in the same form (usage test, 2026-11-04).
        refused = []
        for document_id, content in [*uploads.items(), *(links or {}).items()]:
            line = lines.get(document_id)
            if not content or not line:
                continue
            try:
                if not (editable or line in correctable):
                    raise UserError(_("The document %s can no longer be changed.", line.name))
                if isinstance(content, str):
                    line._ems_add_link(content)
                else:
                    line._ems_add_files(content)
            except UserError as error:
                refused.append(error.args[0])
        if refused:
            raise UserError("\n".join(refused))

    @api.model
    def _ems_portal_document_guide(self, document):
        """Issue #1066: which of the portal's guides a call document gets, from how it is configured
        (the call's default documents): 'cv' (PDF only, with the Europass editor), 'video' (the
        required link) or False, the document's own instructions."""
        if document.upload_kind == 'pdf' and 'europass' in (document.help_url or ''):
            return 'cv'
        if document.upload_kind == 'link' and document.requirement == 'required':
            return 'video'
        return False

    @api.model
    def _ems_portal_checklist(self, call, lines, is_minor, fewer, language_level):
        """Issue #1066: the documents the applicant has to hand in, for the portal's count and "what is
        missing": [{'document', 'when', 'label', 'has_file', 'done', 'active'}], in the call's order.
        `lines`: {call document: application document}. `when`: 'always', or 'fewer' / 'language' for one
        asked for only with that answer (`fewer`, `language_level`), `active` saying whether it is now.
        `has_file` is what sending needs (action_submit); `done` is false too while a change is asked."""
        checklist = []
        for document in call.document_ids:
            requirement = document.requirement
            when = ('fewer' if requirement == 'fewer_opportunities' else
                    'language' if requirement == 'language_declared' else
                    'always' if requirement == 'required' or (requirement == 'minor' and is_minor) else None)
            if not when:
                continue
            line = lines.get(document)
            guide = self._ems_portal_document_guide(document)
            label = (_("the CV") if guide == 'cv' else _("the video") if guide == 'video'
                     else _("the document") if when == 'fewer' else _("the certificate") if when == 'language'
                     else document.name)
            has_file = bool(line and line.attachment_ids)
            checklist.append({
                'document': document, 'when': when, 'label': label, 'has_file': has_file,
                'done': has_file and not (line.correction_requested or line.review_state == 'needs_change'),
                'active': bool(when == 'always' or (when == 'fewer' and fewer)
                               or (when == 'language' and language_level not in (False, None, 'none'))),
            })
        return checklist

    def _ems_portal_editable(self):
        """The applicant can change answers and every document: before the closing date."""
        self.ensure_one()
        return self.state in ('draft', 'submitted') and self.call_id.is_accepting

    def _ems_subsanation_open(self):
        """Corrections requested and their deadline (if any) not passed yet."""
        self.ensure_one()
        deadline = self.call_id.subsanation_deadline
        return self.state == 'subsanation' and not (deadline and deadline <= self.call_id._ems_now())

    def _ems_portal_progress(self):
        """The issue-#682 review: where the applicant is in the call's process, for the portal's
        step bar, and what they have to do now (or what they are waiting for), with its deadline.
        Returns {'steps': [(label, status)], 'position': {'number', 'total', 'label'},
        'next': {'text', 'deadline', 'is_date', 'level', 'key'}, 'task', 'tasks', 'hero'}, a
        status being 'done', 'current', 'todo' or 'failed', the deadline a datetime, a date or False,
        and the level the colour of its box (warning: something to do). Issue #1066 adds 'interview',
        {'date', 'place'} while one is scheduled and not yet held, and 'upcoming', (name, sentence) of
        the milestone after this one, or False."""
        self.ensure_one()
        call, state = self.call_id, self.state
        mobility = self.mobility_ids[:1]
        today = self.env['ems.datetime_utils'].get_local_today()
        labels = [_("Application"), _("Document check"), _("Plan rating") if call.audience == 'staff' else _("Interview"),
                  _("Resolution"), _("Your place"), _("Preparation"), _("Mobility stay"), _("After the stay")]
        provisional = 'provisional' in call._ems_published_resolutions().mapped('kind')
        failed, interview, task = False, False, ''
        # What the participant is asked for, worked out once: the hero, the next step and the cards.
        tasks = mobility._ems_portal_tasks() if mobility.state in ('preparing', 'done') else []
        if state == 'draft':
            current = 0
            nxt = ((_("Complete your application and submit it."), call.date_close, 'warning') if call.is_accepting
                   else (_("The call is not accepting applications."), False, 'secondary'))
        elif state == 'not_submitted':
            current, failed = 0, True
            nxt = (_("The application was not submitted in time."), False, 'secondary')
        elif state == 'submitted':
            current = 1
            nxt = (_("The Erasmus team is reviewing your application."), False, 'info')
        elif state == 'subsanation':
            current = 1
            nxt = (_("Correct the documents marked below."), call.subsanation_deadline, 'warning')
        elif state == 'excluded':
            current, failed = 1, True
            reason = (self.sudo().exclusion_reason or '').strip()
            text = _("Your application has been excluded. Reason: %s", reason) if reason \
                else _("Your application has been excluded.")
            nxt = ((f"{text.rstrip('.')}. {_('If you disagree, you can claim.')}", call.claims_deadline, 'warning')
                   if self._ems_portal_claimable() else (text, False, 'secondary'))
        elif state == 'admitted' and provisional:
            current = 3
            nxt = ((_("Check your provisional result. If you disagree, you can claim."), call.claims_deadline, 'warning')
                   if self._ems_portal_claimable()
                   else (_("Waiting for the definitive resolution."), False, 'info'))
        elif state == 'admitted':
            current = 2
            if call.audience == 'staff':
                nxt = (_("The panel is rating your mobility plan."), False, 'info')
            elif self.interview_call_date and self.interview_date and self.interview_date <= call._ems_now():
                nxt = (_("Your interview is done. Your provisional result will be published here."), False, 'info')
            elif self.interview_call_date:
                interview = {'date': self.interview_date, 'place': self.interview_place}
                nxt = (_("Come to your interview%(place)s. Part of it is in English: please arrive 15 minutes "
                         "early.", place=f" ({self.interview_place})" if self.interview_place else ""),
                       self.interview_date, 'warning')
            else:
                nxt = (_("You will receive an email with the day of your interview."), False, 'info')
        elif state in ('selected', 'reserve'):
            current = 4
            offer = self.offer_ids.filtered(lambda offer: offer.state == 'pending')[:1]
            if offer:
                nxt = (_("A place is offered to you: accept it or renounce it."), offer.deadline, 'warning')
            elif state == 'reserve':
                nxt = (_("You are on the reserve list: you will receive an email if a place becomes free."), False,
                       'info')
            else:
                nxt = (_("Waiting for the place to be offered to you."), False, 'info')
        elif state == 'not_selected':
            current, failed = 3, True
            nxt = (_("You have not been selected in this call."), False, 'secondary')
        elif state == 'renounced' or mobility.state == 'cancelled':
            current, failed = 4 if state == 'renounced' else 5, True
            nxt = (_("You did not answer the place offer in time: the place goes to the next person on the reserve list.")
                   if self._ems_offer_expired() else _("You have renounced the place."), False, 'secondary')
        elif not mobility or mobility.state == 'choosing':
            current = 5
            nxt = self._ems_portal_choosing_next(mobility)
        else:
            current = len(labels) if mobility.state == 'done' else {'before': 5, 'stay': 6, 'after': 7}[
                mobility._ems_portal_phase()]
            *nxt, task = mobility._ems_portal_next(tasks)
        steps = [(label, 'done' if index < current else ('failed' if failed else 'current') if index == current
                  else 'todo') for index, label in enumerate(labels)]
        text, deadline, level = nxt
        # The two moments with their own box before this review keep its class.
        key = 'subsanation' if state == 'subsanation' else 'interview' if interview else ''
        # Issue #785 (A06): a phone shows only the current step, "Step 6 of 8" (the last one once all are done).
        number = min(current, len(labels) - 1)
        return {'steps': steps, 'position': {'number': number + 1, 'total': len(labels), 'label': labels[number]},
                'task': task, 'tasks': tasks,
                'hero': mobility._ems_portal_hero(tasks) if mobility.state in ('preparing', 'done', 'cancelled')
                else False,
                'interview': interview, 'upcoming': not failed and self._ems_portal_upcoming(current, labels),
                'next': {'text': text, 'deadline': deadline, 'level': level, 'key': key,
                         'is_date': bool(deadline) and not isinstance(deadline, datetime)}}

    def _ems_portal_upcoming(self, current, labels):
        """Issue #1066: what comes after step `current`, for the portal's folded line, or False."""
        return {
            1: (labels[2], _("Once your documents are checked, you will know whether you are admitted and, if so, "
                             "when your interview is.")),
            2: (_("Provisional result"), _("After the interviews the provisional list is published here, with "
                                           "some days to claim.")),
            3: (_("Definitive result"), _("Once the claims are answered, the definitive list is published.")),
            4: (labels[5], _("When you accept a place, you choose your destination and prepare your stay.")),
        }.get(current, False)

    def _ems_portal_choosing_next(self, mobility):
        """What the applicant does while their mobility is being defined (destination or proposal)."""
        if mobility.proposal_state == 'pending':
            return (_("Your proposal is waiting for validation."), False, 'info')
        if mobility.audience == 'staff':
            return (_("Complete your proposal with the exact dates and send it."), False, 'warning')
        if mobility.turn_deadline or mobility.free_choice:
            return (_("Choose your destination."), mobility.turn_deadline, 'warning')
        return (_("You will receive an email when it is your turn to choose your destination."), False, 'info')

    def _ems_portal_correctable(self):
        """The document lines the applicant can still upload to during subsanation: those the
        team asked to correct."""
        self.ensure_one()
        if not self._ems_subsanation_open():
            return self.env['ems.erasmus.application.document']
        return self.document_ids.filtered('correction_requested')

    def action_submit(self):
        """Submit (or submit again) the application: every required document needs a file. Emails
        the applicant a receipt with the files received. A correction the team was waiting for
        becomes a task for the Erasmus team to review it."""
        check_applicant_action(self)
        for application in self:
            if not (application._ems_portal_editable() or application._ems_subsanation_open()):
                raise UserError(_("The application can no longer be submitted."))
            missing = application.document_ids.filtered(lambda line: line.is_required and not line.attachment_ids)
            if missing:
                raise UserError(_("Upload the required documents first: %s", ", ".join(missing.mapped('name'))))
            if application.audience == 'staff' and not application._ems_identity_document():
                raise UserError(application._ems_identity_missing_text())
            if application.audience == 'staff' and not application.declared_centre_start_date:
                raise UserError(_("Say since when you work at the centre."))
            if application.audience == 'staff' and not all(application[name] for name in PLAN_FIELDS):
                raise UserError(_("Write both proposals, A and B, each with what you want to learn."))
        corrected = self.filtered(lambda application: application.state == 'subsanation')
        self._ems_set_state('submitted')
        self.sudo().write({'submit_date': fields.Datetime.now()})
        self.document_ids.sudo().correction_requested = False
        self._ems_mail(self, 'ems.email_template_erasmus_application_submitted', family_copy=True)
        corrected._ems_ask_review()

    # --- helpers -----------------------------------------------------------------------------

    def _ems_documents_to_correct(self):
        self.ensure_one()
        return self.document_ids.filtered(
            lambda line: line.review_state == 'needs_change' or (line.is_required and not line.attachment_ids))

    def _ems_check_state(self, states):
        self.ensure_one()
        if self.state not in states:
            raise UserError(_("The application of %s is not in the right state for this action.",
                              self.partner_id.name))

    def _ems_offer_expired(self):
        """Renounced by not answering the place offer in time, not in writing (art. 15)."""
        self.ensure_one()
        return self.state == 'renounced' and self.sudo().offer_ids.sorted('offer_date')[-1:].state == 'expired'

    def _ems_set_state(self, state):
        self.sudo().write({'state': state})

    def _ems_ask_review(self):
        """A task for each member of the Erasmus team to review the corrected application; it is
        marked done when the team admits, excludes or asks for corrections again."""
        activity_type = self.env.ref('mail.mail_activity_data_todo')
        team = self.env['ems.erasmus.call']._ems_erasmus_team()
        for application in self:
            for user in team:
                application.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                    activity_type_id=activity_type.id, user_id=user.id,
                    summary=self.env['ems.base'].ems_elide(_("Erasmus+: review the corrections of %s", application.partner_id.name)))

    def _ems_activities_done(self):
        self.sudo().activity_ids.action_feedback()

    def _ems_portal_claimable(self):
        """The provisional resolution the applicant can claim against from the portal (art. 14):
        published, with them on it, until the call's claims deadline (the issue-#682 review)."""
        self.ensure_one()
        call = self.call_id
        if not (call.claims_deadline and call.claims_deadline > call._ems_now()):
            return self.env['ems.erasmus.resolution']
        return self.resolution_line_ids.resolution_id.filtered(
            lambda resolution: resolution.kind == 'provisional' and resolution.state == 'published').sorted(
            'publish_date')[-1:]

    def _ems_portal_claim(self, description, files=()):
        """The applicant's claim, sent from the portal against their provisional result."""
        self.ensure_one()
        return self.env['ems.erasmus.claim']._ems_portal_create(
            {'application_id': self.id, 'resolution_id': self._ems_portal_claimable().id}, description, files)

    def _ems_check_manager(self):
        """The team's actions write the application's workflow fields as superuser: only once this
        is checked (reading it is not enough: the Head of Studies, and staff their own, read it)."""
        if not self._ems_can_manage():
            raise AccessError(_("Only the Erasmus team changes an application."))

    def _ems_can_manage(self):
        user = self.env.user
        return self.env.su or user.has_group('ems.group_erasmus') or user.has_group('ems.group_academic_admin')

    def _ems_send(self, xmlid):
        return self._ems_mail(self, xmlid)

    @api.model
    def _ems_mail(self, records, xmlid, family_copy=False):
        """Email `xmlid` (a template of `records`' model: applications, resolution lines, offers,
        claims) to each applicant's Erasmus+ address (res.partner._ems_erasmus_email: a student's
        school address); note it in the application's chatter when there is none. `family_copy`: the family gets a copy (the application's receipt, the result, the place
        offered and the answer to it) whenever EMS keeps it informed about the student: a minor, or an adult who authorized
        sharing with it (res.partner._ems_informed_recipients).

        Issue #999: an email about the application stays in its history, the proof of what was
        sent and when (a correction request, an exclusion, a list) for a claim or the SEPIE: Odoo's
        own sent email kept (not auto-deleted) and filed on the application, which shows it with
        its subject and text. Only the application's steps; a mobility's weekly reminders do not.

        Returns the records whose email was queued."""
        sent = records.browse()
        template = self.env.ref(xmlid, raise_if_not_found=False)
        if not template:
            return sent
        for record in records:
            partner = record.partner_id
            address = partner._ems_erasmus_email() if partner else False
            owner = self._ems_mail_owner(record)
            if address:
                email_values = {'email_to': address}
                family = family_copy and (partner._ems_informed_recipients() - partner).filtered('email')
                if family:
                    email_values['email_cc'] = ",".join(family.mapped('email'))
                if owner._name == self._name and record._name in MAIL_COPY_MODELS:
                    email_values.update({'model': owner._name, 'res_id': owner.id, 'auto_delete': False})
                template.with_context(lang=partner.lang).sudo().send_mail(
                    record.id, force_send=False, email_values=email_values)
                sent |= record
            else:
                owner.sudo().chatter(_("No email sent: the applicant has no email address."))
        return sent

    def _ems_mail_owner(self, record):
        """Where the team reads about `record`: the application, or a group mobility's enrolment."""
        owner = record if record._name == self._name else (
            record['application_id'] if 'application_id' in record._fields else self.browse())
        if not owner and 'group_registration_id' in record._fields:
            owner = record.group_registration_id
        return owner or record

    def _ems_portal_remove_file(self, attachment_id):
        """The 2026-11-04 usage test: while the application is a draft, the applicant removes a file
        uploaded by mistake (nobody has reviewed it yet, so it is deleted). Once submitted, only the
        Erasmus team removes one, saying why (Remove a file)."""
        self.ensure_one()
        if self.state != 'draft' or not self._ems_portal_editable():
            raise UserError(_("Once the application is submitted, ask the Erasmus team to remove a file."))
        line = self.document_ids.filtered(lambda line: attachment_id in line.attachment_ids.ids)
        if not line:
            raise UserError(_("The file is not one of your application's."))
        attachment = line.attachment_ids.filtered(lambda attachment: attachment.id == attachment_id)
        line.sudo().write({'attachment_ids': [(3, attachment.id)]})
        attachment.sudo().unlink()

    def _ems_mail_document_list(self, lines):
        """The files of `lines` as an HTML list, for the emails."""
        return self.env['ems.base'].build_html_list(self._ems_mail_document_items(lines))

    def _ems_mail_received_documents(self):
        """Issue #1046: the receipt's list. A confidential document (evidence of fewer opportunities) is
        counted, never named: the family may get a copy, and the portal hides it from them."""
        self.ensure_one()
        received = self.document_ids.filtered('attachment_ids')
        confidential = received.filtered('confidential')
        items = self._ems_mail_document_items(received - confidential)
        if confidential:
            items.append(_("1 confidential document") if len(confidential) == 1
                         else _("%s confidential documents", len(confidential)))
        return self.env['ems.base'].build_html_list(items)

    def _ems_mail_document_items(self, lines):
        """Each document with its files: only those that count (the newest of a document handed in as
        one file), and a link as its address, so the applicant can check it."""
        items = []
        for line in lines:
            files = line._ems_current_files()
            items.append(Markup("{}: {}").format(line.name, ", ".join(files._ems_erasmus_labels()))
                         if files else line.name)
        return items


class EmsErasmusApplicationDocument(models.Model):
    """The files an applicant uploaded for one document of the call, with the team's review.
    Every upload is kept: a new file never replaces the earlier ones."""
    _name = 'ems.erasmus.application.document'
    _inherit = ['ems.erasmus.files.mixin']
    _description = 'Erasmus+ application document'
    _order = 'application_id, file_category, sequence, id'

    application_id = fields.Many2one(string="Application", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='cascade', index=True)
    call_document_id = fields.Many2one(string="Call document", comodel_name='ems.erasmus.call.document',
                                       required=True, ondelete='restrict')
    # Issue #687: the documents of a mobility (before leaving, on return) are lines of its application too.
    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', ondelete='cascade',
                                  index=True)
    stage = fields.Selection(string="When", related='call_document_id.stage', store=True)
    signers = fields.Char(string="Signed by", related='call_document_id.signers')
    handled_by = fields.Selection(string="Handled by", related='call_document_id.handled_by')
    # Issue #782 (8.7): who handles the document, in a word, apart from what it is at now (todo_state).
    responsible = fields.Selection(string="Who", compute='_compute_responsible', selection=[
        ('participant', "Participant"), ('team_to_sign', "Team and participant"), ('team', "Erasmus team")])
    prepared_attachment_ids = fields.Many2many(
        string="Files from the team", comodel_name='ir.attachment',
        relation='ems_erasmus_application_document_prepared_rel',
        help="What the Erasmus team uploads for the participant: the document to sign, or the one it provides (e.g. "
             "the insurance policy).")
    deadline = fields.Date(string="Deadline", compute='_compute_deadline')
    open_date = fields.Date(string="Opens on", compute='_compute_open_date',
                            help="Before this day the participant does not see the document on the portal.")
    description = fields.Text(string="Instructions", related='call_document_id.description')
    name = fields.Char(string="Document", related='call_document_id.name')
    sequence = fields.Integer(string="Sequence", related='call_document_id.sequence', store=True)
    confidential = fields.Boolean(string="Confidential", related='call_document_id.confidential', store=True)
    is_required = fields.Boolean(string="Required", compute='_compute_is_required')
    attachment_ids = fields.Many2many(string="Every version", comodel_name='ir.attachment',
                                      relation='ems_erasmus_application_document_attachment_rel',
                                      help="Every file uploaded, the earlier versions too: none is ever replaced.")
    current_attachment_ids = fields.Many2many(string="Files", comodel_name='ir.attachment',
                                              compute='_compute_current_attachment_ids',
                                              help="The files that count: the newest one, for a document handed in "
                                                   "as one file.")
    link_url = fields.Char(string="Link", compute='_compute_current_attachment_ids',
                           help="A document handed in as a link: the address that counts.")
    review_state = fields.Selection(string="Review", required=True, default='pending', selection=[
        ('pending', "Pending review"), ('valid', "Valid"), ('needs_change', "Needs changes")])
    review_comment = fields.Char(string="Comment for the applicant")
    correction_requested = fields.Boolean(string="Correction requested", readonly=True, copy=False,
                                          help="Asked to the applicant in the current corrections request.")
    file_category = fields.Selection(string="Category", selection=PARTICIPANT_CATEGORIES,
                                     compute='_compute_file_category', store=True,
                                     help="Where it goes in the participant's record.")
    # Issue #810: "To hand in", as todo_state says it, wherever the participant or the family read it.
    file_state = fields.Selection(string="Status", compute='_compute_file_state', selection=[
        ('missing', "To hand in"), ('to_review', "Pending review"), ('needs_change', "Needs changes"),
        ('complete', "Complete"), ('optional', "Optional"), ('not_applicable', "Not applicable")],
        help="Complete: valid after the team's review (a signed document is only complete once checked, not when "
             "uploaded); one the team provides, once it is uploaded.")
    # Issue #1065: on the application's form a checked document reads "Valid"; elsewhere file_state.
    check_state = fields.Selection(string="Status, once checked", compute='_compute_check_state', selection=[
        ('missing', "To hand in"), ('to_review', "Pending review"), ('needs_change', "Needs changes"),
        ('complete', "Complete"), ('valid', "Valid"), ('optional', "Optional"),
        ('not_applicable', "Not applicable")])
    can_mark_needs_change = fields.Boolean(string="Can send it back to correct", compute='_compute_review_actions',
                                           help="The team can send the file back to be corrected.")
    can_reopen = fields.Boolean(string="Can reopen the document", compute='_compute_review_actions',
                                help="A complete document the team can put back to review (the same action).")
    # The issue-#682 review: what the record shows, so that only what the participant has to do now
    # is red. A missing document the Erasmus team uploads, or one that is not due yet (the destination
    # not set, it opens later, a return document before the end of the stay), is not.
    todo_state = fields.Selection(string="To do", compute='_compute_todo_state', selection=[
        ('missing', "To hand in"), ('waiting_team', "Waiting for the team"), ('not_yet', "Not yet"),
        ('to_sign', "Pending signature"), ('to_review', "Pending review"), ('needs_change', "Needs changes"),
        ('complete', "Complete"), ('optional', "Optional"), ('not_applicable', "Not applicable")])

    @api.depends('handled_by')
    def _compute_responsible(self):
        for line in self:
            line.responsible = line.handled_by

    @api.depends('attachment_ids', 'call_document_id.single_file')
    def _compute_current_attachment_ids(self):
        for line in self:
            current = line._ems_current_files()
            line.current_attachment_ids = current
            line.link_url = current.filtered(lambda attachment: attachment.type == 'url')[-1:].url or False

    @api.depends('call_document_id.requirement', 'application_id.is_minor', 'mobility_id.placement_type',
                 'mobility_id.is_short_blended', 'application_id.fewer_opportunities',
                 'application_id.declared_language_level')
    def _compute_is_required(self):
        for line in self:
            requirement = line.call_document_id.requirement
            line.is_required = requirement == 'required' or (requirement == 'minor' and line.application_id.is_minor) \
                or (requirement == 'fewer_opportunities' and line.application_id.fewer_opportunities) \
                or (requirement == 'language_declared'
                    and line.application_id.declared_language_level not in (False, 'none')) \
                or (requirement == 'curricular' and line.mobility_id.placement_type == 'curricular') \
                or (requirement == 'short_blended' and line.mobility_id.is_short_blended)

    @api.depends('call_document_id.file_category', 'call_document_id.stage')
    def _compute_file_category(self):
        for line in self:
            document = line.call_document_id
            line.file_category = document.file_category or STAGE_CATEGORIES.get(document.stage)

    @api.depends('is_required', 'handled_by', 'signers', 'review_state', 'attachment_ids', 'prepared_attachment_ids')
    def _compute_file_state(self):
        """A document is complete once the team checked it (valid). The only exception: one the team
        provides that nobody signs (e.g. the insurance policy), complete once uploaded. A document
        someone has to sign is never complete only because a file is there, whoever uploaded it."""
        for line in self:
            checked = line.handled_by != 'team' or bool(line.signers)
            uploaded = line._ems_has_files()
            if uploaded and (line.review_state == 'valid' or not checked):
                line.file_state = 'complete'
            elif line.review_state == 'needs_change' and checked:
                line.file_state = 'needs_change'
            elif uploaded:
                line.file_state = 'to_review'
            elif line.is_required:
                line.file_state = 'missing'
            else:
                line.file_state = 'optional' if line.call_document_id.requirement == 'optional' else 'not_applicable'

    def _ems_pending(self, stage):
        """The required documents of `stage` still not complete: what every screen calls pending."""
        return self.filtered(lambda line: line.stage == stage and line.is_required and line.file_state != 'complete')

    @api.depends('file_state', 'review_state')
    def _compute_check_state(self):
        for line in self:
            checked = line.file_state == 'complete' and line.review_state == 'valid'
            line.check_state = 'valid' if checked else line.file_state

    @api.depends('file_state', 'review_state', 'handled_by', 'signers')
    def _compute_review_actions(self):
        """One place for what the buttons of every list and form offer: a document the team has
        already sent back, or one it provides that nobody signs (nothing to check), offers neither.
        A complete one says Reopen; the rest, Needs changes."""
        for line in self:
            checked = line.handled_by != 'team' or bool(line.signers)
            offered = checked and line.review_state != 'needs_change'
            line.can_reopen = offered and line.file_state == 'complete'
            line.can_mark_needs_change = offered and line.file_state != 'complete'

    @api.depends('file_state', 'handled_by', 'prepared_attachment_ids', 'stage', 'open_date', 'mobility_id.state',
                 'mobility_id.date_end', 'signatures_missing')
    def _compute_todo_state(self):
        today = self.env['ems.datetime_utils'].get_local_today()
        for line in self:
            mobility = line.mobility_id
            # Nothing to check until every signature is there (issue #1002).
            if line.file_state == 'to_review' and line.signatures_missing:
                line.todo_state = 'to_sign'
            elif line.file_state != 'missing' or not mobility:
                line.todo_state = line.file_state
            elif line.handled_by == 'team' or (line.handled_by == 'team_to_sign' and not line.prepared_attachment_ids):
                line.todo_state = 'waiting_team'
            elif mobility.state == 'choosing' or not line._ems_is_open() or (
                    line.stage == 'return' and not (mobility.date_end and mobility.date_end < today)):
                line.todo_state = 'not_yet'
            else:
                line.todo_state = 'missing'

    @api.depends('call_document_id.due_basis', 'call_document_id.due_days', 'mobility_id.destination_date',
                 'mobility_id.date_start', 'mobility_id.date_end')
    def _compute_deadline(self):
        """Issue #687: a mobility document's deadline, from its call document's rule."""
        for line in self:
            document, mobility = line.call_document_id, line.mobility_id
            basis = {'destination': mobility.destination_date, 'before_start': mobility.date_start,
                     'after_end': mobility.date_end}.get(document.due_basis)
            sign = -1 if document.due_basis == 'before_start' else 1
            line.deadline = basis and basis + timedelta(days=sign * document.due_days)

    @api.depends('call_document_id.open_days', 'mobility_id.date_start')
    def _compute_open_date(self):
        for line in self:
            start, days = line.mobility_id.date_start, line.call_document_id.open_days
            line.open_date = days and start and start - timedelta(days=days)

    def _ems_has_files(self):
        """Whether the document is handed in: a file of the participant, or of the team for one the
        team provides."""
        self.ensure_one()
        return bool(self.attachment_ids or (self.handled_by == 'team' and self.prepared_attachment_ids))

    def _ems_current_files(self):
        """The files that count: every one, or only the newest of a document handed in as one file (the
        earlier ones are kept as earlier versions)."""
        self.ensure_one()
        files = self.attachment_ids.sorted('id')
        return files[-1:] if self.call_document_id.single_file else files

    def _ems_file_state_label(self):
        self.ensure_one()
        name = 'todo_state' if self.todo_state == 'to_sign' else 'file_state'
        return dict(self._fields[name]._description_selection(self.env)).get(self[name], '')

    def _ems_is_open(self):
        """A mobility document that opens some days before leaving: only once the dates are known
        and that day has come."""
        self.ensure_one()
        return not self.call_document_id.open_days or bool(
            self.open_date and self.open_date <= self.env['ems.datetime_utils'].get_local_today())

    def write(self, vals):
        """A record keeps its history: a file is never removed from a valid document nor from a closed
        mobility (a new version is uploaded instead), and every change of review in a mobility is
        written in its chatter, with who made it. It never changes owner nor what it is, and whoever is
        not the Erasmus team (a group mobility's teachers) only changes DOCUMENT_REVIEW_FIELDS (issue
        #1071)."""
        check_workflow_write(self, vals, extra=DOCUMENT_FIXED_FIELDS)
        if not self.env.su and set(vals) - DOCUMENT_REVIEW_FIELDS \
                and not self.env['ems.erasmus.application']._ems_can_manage():
            raise AccessError(_("Only the Erasmus team changes this of a document."))
        files = [name for name in ('attachment_ids', 'prepared_attachment_ids') if name in vals]
        kept = {(line, name): line[name] for line in self for name in files
                if line.review_state == 'valid' or line._ems_record_closed()}
        old_states = {line: line.review_state for line in self} if 'review_state' in vals else {}
        result = super().write(vals)
        for (line, name), attachments in kept.items():
            if attachments - line[name]:
                raise UserError(_("%s is valid or its mobility is closed: its files are kept. Upload a new version "
                                  "instead of removing one.", line.name))
        labels = dict(self._fields['review_state']._description_selection(self.env))
        for line, old_state in old_states.items():
            owner = line._ems_record_owner()
            if owner and line.review_state != old_state:
                owner.sudo().chatter(_("%(document)s: %(state)s.", document=line._ems_record_label(),
                                       state=labels[line.review_state]))
        return result

    def unlink(self):
        check_kept(self, self._ems_evidence())
        return super().unlink()

    def _ems_evidence(self):
        """The lines that are evidence of the record (audit R-01): with a file, or valid."""
        return self.filtered(lambda line: line.attachment_ids or line.prepared_attachment_ids
                             or line.review_state == 'valid')

    def _ems_kept_attachments(self):
        """The files kept as they are (see write()): those of a valid line or of a closed record."""
        lines = self.filtered(lambda line: line.review_state == 'valid' or line._ems_record_closed())
        return lines.attachment_ids | lines.prepared_attachment_ids

    def _ems_record_closed(self):
        """Whether the record this document belongs to is closed: its files are kept as they are."""
        return self.mobility_id.state in ('done', 'cancelled')

    def _ems_record_owner(self):
        """The record whose chatter keeps the history of this document's review."""
        return self.mobility_id

    def _ems_record_label(self):
        return self.name

    def _ems_check_reviewer(self):
        """Who reviews these documents (marks them valid, ticks their signatures, removes a file): the
        Erasmus team."""
        if not self.env['ems.erasmus.application']._ems_can_manage():
            raise AccessError(_("Only the Erasmus team reviews these documents."))

    def _ems_is_minor(self):
        self.ensure_one()
        return self.application_id.is_minor

    def action_mark_valid(self):
        self.write({'review_state': 'valid'})

    def action_mark_needs_change(self):
        self.write({'review_state': 'needs_change'})

    def _ems_add_files(self, files):
        """Attach `files` ([(name, bytes)]) to this line and put it back to review. A document
        handed in as a PDF takes only PDF files (the 2026-11-03 review: the CV sent to companies)."""
        self.ensure_one()
        kind = self.call_document_id.upload_kind
        if kind == 'link':
            raise UserError(_("%s is handed in as a link, not as a file.", self.name))
        if kind == 'pdf' and any(not (name or '').lower().endswith('.pdf') or not content.startswith(b'%PDF')
                                 for name, content in files):
            raise UserError(_("%s: upload it as a PDF file.", self.name))
        attachments = self.env['ir.attachment'].sudo().create([{
            'name': check_upload(name),
            'datas': base64.b64encode(content),
            'res_model': self._name,
            'res_id': self.id,
        } for name, content in files])
        self.sudo().write({'attachment_ids': [(4, attachment.id) for attachment in attachments],
                           'review_state': 'pending'})

    def _ems_add_link(self, url):
        """Hand in a document asked for as a link (e.g. the presentation video on Google Drive): kept
        as a link attachment, like any file of the line (every one is kept), and back to review."""
        self.ensure_one()
        url = (url or '').strip()
        if self.call_document_id.upload_kind != 'link':
            raise UserError(_("%s is handed in as a file, not as a link.", self.name))
        if not url.startswith('https://') or len(url) > 2000 or any(char.isspace() for char in url):
            raise UserError(_("%s: paste the whole link, starting with https://.", self.name))
        if url in self.attachment_ids.mapped('url'):
            return
        attachment = self.env['ir.attachment'].sudo().create({
            'name': _("%s (link)", self.name), 'type': 'url', 'url': url, 'res_model': self._name, 'res_id': self.id})
        self.sudo().write({'attachment_ids': [(4, attachment.id)], 'review_state': 'pending'})
