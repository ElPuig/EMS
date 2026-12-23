# -*- coding: utf-8 -*-

import json
from collections import Counter
from datetime import datetime, time, timedelta

from markupsafe import Markup
from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date, formatLang
from odoo.tools.safe_eval import safe_eval
from odoo.tools.sql import column_exists

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

from .application import NOT_APPLIED, RANKED_STATES, SUBMITTED_STATES, TAB_ORDER, TEAM
from .default_data import translate_default_lines, translate_default_value
from .offer import HOLDING_STATES
from .records import LEGACY_FOLDER_SQL, PARTICIPANT_CATEGORIES
from .steps import PATH_READERS
from .workflow import check_workflow_create, check_workflow_write

# The centre's two Erasmus+ projects: CFGM goes on KA121-VET, CFGS on KA131-HED.
PROJECTS = [('ka121_vet', "KA121-VET"), ('ka131_hed', "KA131-HED")]
# Issue #767: the deadlines after a call closes, filled in from its closing date: that many days
# after the closing day, at DEADLINE_HOUR in the centre, on the next school day if it is not one. A
# staff call's panel rates the plans until the score correction deadline. The corrections deadline
# is not one of them (issue #979): it is set when the corrections are asked for, and the ones after it
# are not moved then (the date order warning says when they end up out of order). Every deadline whose
# hour nobody chose is at DEADLINE_HOUR too (issue #1003), the closing date included.
DEADLINE_DAYS = {'interview_deadline': 14, 'claims_deadline': 19, 'acceptance_deadline': 25}
DEADLINE_HOUR = 14.0
# The dates of a call, in the order of its process (issue #767, note 2.4 of the 46.0 review).
PROCESS_DATES = ['date_open', 'date_close', 'subsanation_deadline', *DEADLINE_DAYS]
# Issue #1003: moving one of these moves the ones after it.
CALENDAR_DATES = PROCESS_DATES[1:]
# Issue #1003: what the applicants applied with. Fixed once the call is published; so are its
# modalities (but their places) and its application documents (ems.erasmus.call.line). Who validates the
# activities is not here: they do it after the resolution, and the person may change by then.
CONFIG_FIELDS = {'audience', 'course_id', 'min_score', 'staff_level_ids', 'rules_document', 'rules_filename',
                 'description'}
# A duplicated call is for another course: its dates move whole years of 52 weeks, so that each one
# falls on the same day of the week.
REUSE_SHIFT = timedelta(weeks=52)
# Issue #780: the lists a new call starts with, stored in every installed language.
DEFAULT_LINE_FIELDS = ['document_ids', 'preparation_document_ids', 'task_ids',
                       'self_assessment_question_ids']
# The levels whose students go on KA131-HED (higher education); any other level, on KA121-VET.
HED_LEVELS = ['ems.level_cfgs', 'ems.level_efps']
# Who a new staff call is for (art. 6 of the staff call): the teachers of every FP level.
STAFF_LEVELS = ['ems.level_cfgb', 'ems.level_cfgm', 'ems.level_cfgs', 'ems.level_efps', 'ems.level_pfi']
# The reminder before a call closes is emailed from this hour on, in the centre's time.
REMINDER_HOUR = 9

# Issue #1066: what Drive's "General access" lists the centre's accounts as; the default video
# instructions name it too. The company's own name ("INS ...") is not what Drive shows.
DRIVE_ORGANISATION = 'Institut Puig Castellar'


class EmsErasmusCall(models.Model):
    """Issue #683 - one Erasmus+ call: who can apply (its modalities' levels), when, and which
    documents it asks for. Issue #686: a call is for students or for staff (`audience`); a staff
    call has a panel that rates the mobility plans and ranks everyone in one list. See
    docs/en/developers/erasmus/erasmus.md."""
    _name = 'ems.erasmus.call'
    _description = 'Erasmus+ call'
    _inherit = ['ems.base', 'ems.erasmus.steps.mixin']
    _order = 'date_open desc, id desc'
    _sql_constraints = [
        ('subsanation_days_positive', 'CHECK(subsanation_days > 0)',
         "The days to correct must be at least one."),
    ]

    name = fields.Char(string="Name", required=True, tracking=True)
    course_id = fields.Many2one(string="Course", comodel_name='ems.course', ondelete='restrict',
                                default=lambda self: self.env.company.current_course_id)
    audience = fields.Selection(string="Applicants", required=True, default='student', tracking=True,
                                selection=[('student', "Students"), ('staff', "Staff")],
                                help="Students apply in the modality of their level. Staff apply once, are "
                                     "ranked in one list, and the Erasmus team assigns each selected person a "
                                     "project afterwards.")
    state = fields.Selection(string="State", required=True, default='draft', tracking=True, copy=False,
                             selection=[('draft', "Draft"), ('published', "Published"), ('closed', "Closed")])
    # C23 (adriamt, 2026-11-13): the last phase only means no offer waits for an answer (students may
    # still be choosing their destination), so it says "Places assigned", not "Finished".
    # Issue #785 (2.8): "Closed" only meant the applications; the status bar shows the real phases of a
    # closed call from its published resolutions and its offers waiting for an answer.
    phase = fields.Selection(string="Phase", compute='_compute_phase', store=True,
                             selection=[('draft', "Draft"), ('published', "Published"), ('scoring', "Scoring"),
                                        ('resolution', "Resolution"), ('offers', "Offers"),
                                        ('finished', "Places assigned")])
    date_open = fields.Datetime(string="Applications open", required=True, tracking=True)
    date_close = fields.Datetime(string="Applications close", required=True, tracking=True)
    subsanation_deadline = fields.Datetime(string="Corrections deadline", tracking=True, copy=False,
                                           help="Until when applicants can upload the corrections asked for. Set "
                                                "when the corrections are asked for, the same for everybody.")
    # Issue #979: a field, not a constant, so that the rules can change it without a release.
    subsanation_days = fields.Integer(string="Days to correct", default=3, tracking=True,
                                      help="School days the applicants have to correct their documents, counted "
                                           "from the day the corrections are asked for (art. 9 of the rules).")
    interview_deadline = fields.Datetime(string="Interview deadline", tracking=True, copy=False,
                                         help="Until when evaluators can reopen and change their interviews (student "
                                              "calls) or their evaluations of mobility plans (staff calls), and the "
                                              "due date of the panel's tasks.")
    claims_deadline = fields.Datetime(string="Claims deadline", tracking=True, copy=False,
                                      help="Until when applicants can claim against the provisional resolution "
                                           "(shown to them on the portal).")
    acceptance_deadline = fields.Datetime(string="Acceptance deadline", tracking=True, copy=False,
                                          help="Until when the selected can accept the place offered when the "
                                               "definitive resolution is published.")
    min_score = fields.Float(string="Minimum score", default=50.0, tracking=True,
                             help="Score needed to be eligible. The staff call has none.")
    staff_level_ids = fields.Many2many(string="Teachers of", comodel_name='ems.level',
                                       relation='ems_erasmus_call_staff_level_rel', tracking=True,
                                       help="A staff call is only for the teachers who teach a group of these "
                                            "levels, the Director and the Heads of Studies above those teachers. "
                                            "A new one is for every FP level.")
    validator_ids = fields.Many2many(string="Validate the activity (with a place)", comodel_name='res.users',
                                     relation='ems_erasmus_call_validator_rel', tracking=True,
                                     domain=[('share', '=', False)],
                                     help="Staff call: the Direction that validates each selected person's activity "
                                          "and its changes (the Director and the Head of Studies of FP), whatever "
                                          "their place in the organisation chart. They can apply too.")
    description = fields.Html(string="Information for applicants",
                              help="Shown on the portal above the application form.")
    rules_document = fields.Binary(string="Call rules (PDF)", attachment=True,
                                   help="The signed PDF of the call's rules. Applicants open it on the portal "
                                        "with \"Read the call\", and it goes into the project's documents.")
    rules_filename = fields.Char(string="Call rules file name")
    modality_ids = fields.One2many(string="Modalities", comodel_name='ems.erasmus.call.modality',
                                   inverse_name='call_id', copy=True)
    # Issue #772: a staff call has no modalities: one list, and its places split among the projects
    # that pay them, which only the Erasmus team sees (staff see the total).
    project_place_ids = fields.One2many(string="Places per project", comodel_name='ems.erasmus.call.project',
                                        inverse_name='call_id',
                                        groups='ems.group_erasmus,ems.group_academic_admin',
                                        help="Staff call: how many places each active project pays. The call's "
                                             "places are their sum.")
    document_ids = fields.One2many(string="Documents", comodel_name='ems.erasmus.call.document',
                                   inverse_name='call_id', copy=True, domain=[('stage', '=', 'application')])
    # Issue #687: mobility preparation.
    commitment_text = fields.Html(
        string="Commitment letter", sanitize=True, translate=True,
        help="Annex 3 of the call: what the selected accept and sign in EMS before leaving. Empty: no commitment "
             "letter is asked for.")
    preparation_document_ids = fields.One2many(
        string="Mobility documents", comodel_name='ems.erasmus.call.document', inverse_name='call_id', copy=True,
        domain=[('stage', 'in', ('preparation', 'return'))],
        help="What the participants hand in before leaving and on return, once their place is accepted.")
    task_ids = fields.One2many(string="Checklist", comodel_name='ems.erasmus.call.task', inverse_name='call_id',
                               copy=True)
    self_assessment_question_ids = fields.One2many(
        string="Weekly self-assessment", comodel_name='ems.erasmus.call.question', inverse_name='call_id', copy=True,
        help="What the participants answer on the portal every week of the stay. Empty: no self-assessment.")
    destination_ids = fields.One2many(string="Destinations", comodel_name='ems.erasmus.destination',
                                      inverse_name='call_id')
    mobility_ids = fields.One2many(string="Mobilities", comodel_name='ems.erasmus.mobility', inverse_name='call_id')
    choice_open = fields.Boolean(string="Destination choice open", readonly=True, copy=False, tracking=True)
    choice_turn_hours = fields.Integer(string="Hours per choice turn", default=72,
                                       help="How long each selected student has to choose their destination when "
                                            "their turn comes. Without an answer in time, the turn passes on and "
                                            "they choose among what is left at the end (art. 15).")
    application_ids = fields.One2many(string="Applications", comodel_name='ems.erasmus.application',
                                      inverse_name='call_id')
    resolution_ids = fields.One2many(string="Resolutions", comodel_name='ems.erasmus.resolution',
                                     inverse_name='call_id')
    offer_ids = fields.One2many(string="Place offers", comodel_name='ems.erasmus.offer', inverse_name='call_id')
    claim_ids = fields.One2many(string="Claims", comodel_name='ems.erasmus.claim', inverse_name='call_id')
    panel_ids = fields.One2many(string="Evaluation committee", comodel_name='ems.erasmus.call.panel',
                                inverse_name='call_id', copy=True,
                                help="Who interviews the students, or rates the staff's mobility plans (all of them "
                                     "rate every plan). A new call starts with the latest call's.")
    free_places = fields.Integer(string="Free places", compute='_compute_offers',
                                 help="Staff call: places not accepted nor offered to someone still to answer.")
    next_reserve_id = fields.Many2one(string="Next reserve", comodel_name='ems.erasmus.application',
                                      compute='_compute_offers',
                                      help="Staff call: the best-ranked reserve without an offer waiting or accepted.")
    places_total = fields.Integer(string="Places", compute='_compute_offers')
    places_accepted = fields.Integer(string="Places accepted", compute='_compute_offers',
                                     help="Selected applicants who have accepted their place.")
    offers_pending = fields.Integer(string="Offers waiting for an answer", compute='_compute_offers')
    places_without_project = fields.Integer(
        string="Places accepted without a project", compute='_compute_places_without_project',
        help="Staff call: accepted places whose mobility has no project assigned yet.")
    # Audit D-13: the ties left in the ranking after every tie-break, drawn by EMS (as a group mobility's).
    needs_draw = fields.Boolean(string="Tie to resolve", compute='_compute_needs_draw')
    draw_ids = fields.One2many(string="Draws", comodel_name='ems.erasmus.group.draw', inverse_name='call_id',
                               readonly=True)
    has_final_resolution = fields.Boolean(string="Definitive resolution published",
                                          compute='_compute_has_final_resolution')
    has_provisional_resolution = fields.Boolean(string="Provisional resolution published",
                                                compute='_compute_has_final_resolution')
    has_admission_list = fields.Boolean(string="Admission list published", compute='_compute_has_final_resolution')
    application_count = fields.Integer(string="Number of applications", compute='_compute_application_count')
    # Issue #1065: what a call's card says on "Calls". Not stored: it depends on the current course and
    # on the reader's language.
    card_past = fields.Boolean(string="Of an earlier course", compute='_compute_card')
    card_name = fields.Char(string="Short name", compute='_compute_card')
    card_type = fields.Char(string="Kind of call", compute='_compute_card')
    card_state = fields.Char(string="Where the call is", compute='_compute_card')
    applications_text = fields.Char(string="Applications for the places", compute='_compute_card')
    card_context = fields.Char(string="Kind of call and course", compute='_compute_card')
    applications_summary = fields.Char(string="Applications received", compute='_compute_card',
                                       groups=PATH_READERS)
    config_summary = fields.Char(string="Dates of the call", compute='_compute_config_summary')
    card_path_html = fields.Html(string="Path on the card", compute='_compute_card_path', sanitize=False,
                                 groups=PATH_READERS)
    mobility_count = fields.Integer(string="Number of mobilities", compute='_compute_step_counts')
    claim_count = fields.Integer(string="Number of claims", compute='_compute_step_counts')
    resolution_count = fields.Integer(string="Number of resolutions", compute='_compute_step_counts')
    ranked_count = fields.Integer(string="Number ranked", compute='_compute_step_counts')
    interview_count = fields.Integer(string="Number of interviews", compute='_compute_step_counts')
    plan_rating_count = fields.Integer(string="Number of plan ratings", compute='_compute_step_counts')
    # Issue #999: the committee's progress, "done / total" (an abstention is done too).
    plan_rating_done_count = fields.Integer(string="Plan ratings done", compute='_compute_step_counts')
    identity_missing_count = fields.Integer(
        string="Applications without an identity document", compute='_compute_identity_missing_count',
        groups=TEAM,
        help="Admitted and excluded applications (the ones on the lists) whose applicant has no identity document "
             "in EMS: the lists cannot be prepared until it is recorded.")
    is_accepting = fields.Boolean(string="Accepting applications", compute='_compute_is_accepting',
                                  help="Published, and the closing date has not passed yet.")
    # The notice of the open call to whoever can apply, sent by the Erasmus team, and the reminder
    # before it closes to those who have not submitted (the issue-#682 review).
    announce_date = fields.Datetime(string="Notice sent on", readonly=True, copy=False)
    announce_count = fields.Integer(string="Notice sent to", readonly=True, copy=False,
                                    help="How many people the notice of the open call was sent to.")
    reminder_days = fields.Integer(string="Reminder (days before closing)", default=3,
                                   help="That many days before the closing date, EMS reminds whoever can apply and "
                                        "has not submitted an application yet, the same way as the notice of the open "
                                        "call. Only once, and only after that notice. 0: no reminder.")
    reminder_date = fields.Datetime(string="Reminder sent on", readonly=True, copy=False)
    reminder_count = fields.Integer(string="Reminder sent to", readonly=True, copy=False,
                                    help="How many people the reminder before the closing date was sent to.")
    date_order_warning = fields.Char(string="Dates out of order", compute='_compute_date_order_warning')
    # Issue #1003: the dates the form had before the last change, so that moving one moves the ones
    # after it by as much, also several times before saving. Only for the onchange.
    calendar_before = fields.Char(string="Dates before the change", compute='_compute_calendar_before')
    # Issue #1003: criterion 2 is yes or no since this version. A staff call already published then keeps
    # the bands its rules say (set by the migration, never on a new call).
    mobility_bands = fields.Boolean(string="Last mobility by bands", readonly=True, copy=False,
                                    help="A staff call published before criterion 2 was yes or no: it scores when the "
                                         "last mobility was, as its rules say.")

    @api.depends('application_ids')
    def _compute_application_count(self):
        counts = dict(self.env['ems.erasmus.application']._read_group(
            [('call_id', 'in', self.ids)], ['call_id'], ['__count']))
        for call in self:
            call.application_count = counts.get(call, 0)

    @api.depends('audience', 'course_id', 'name', 'phase', 'card_group', 'application_count', 'modality_ids.places',
                 'project_place_ids.places')
    @api.depends_context('company', 'lang', 'uid')
    def _compute_card(self):
        current = self.env.company.current_course_id
        # Two calls of one audience in a course: the call's own name tells them apart.
        same = {(course, audience): count for course, audience, count in self._read_group(
            [('course_id', 'in', self.course_id.ids)], ['course_id', 'audience'], ['__count'])}
        # One read of the places for every card (_ems_places).
        self.sudo().mapped('project_place_ids.places')
        self.mapped('modality_ids.places')
        phases = dict(self._fields['phase']._description_selection(self.env))
        for call in self:
            course = call.course_id
            past = bool(course and current and course.start < current.start)
            audience = call._ems_audience_name()
            call.card_past = past
            call.card_name = f"{audience} {course.name}" if past else audience
            call.card_type = call.name if not course or same.get((course, call.audience), 0) > 1 \
                else call._ems_type_name()
            call.card_state = _("Call finished") if call.card_group == 'finished' else phases.get(call.phase)
            places = call._ems_places()
            call.applications_text = False if past else call._ems_applications_text(call.application_count, places)
            call.card_context = call.name if same.get((course, call.audience), 0) > 1 else call._ems_call_context()
            call.applications_summary = call._ems_received_text(call.application_count, places)

    @api.model
    def _ems_received_text(self, count, places):
        """The form's "Applications" line: "34 received for 16 places"."""
        if not places:
            return _("%s received", count)
        if places == 1:
            return _("%s received for 1 place", count)
        return _("%(count)s received for %(places)s places", count=count, places=places)

    @api.depends('state', 'date_open', 'date_close')
    @api.depends_context('lang')
    def _compute_config_summary(self):
        """The form's "Configuration" line: where the call's dates are, in words."""
        now = self._ems_now()
        for call in self:
            if call.state == 'draft':
                call.config_summary = _("Draft, not published yet")
            elif call.state == 'closed':
                call.config_summary = _("Closed on %(date)s", date=call._ems_day(call.date_close))
            elif call.date_open and call.date_open > now:
                call.config_summary = _("Opens on %s", call._ems_day(call.date_open))
            else:
                call.config_summary = _("Open until %s", call._ems_day(call.date_close))

    def _ems_day(self, value):
        """The centre's day, as the reader writes dates. In figures: a month's name would need Catalan's
        "l'1" and "l'11" in every sentence."""
        return value and format_date(self.env, self._ems_local_date(value))

    @api.depends('card_past', 'phase')
    @api.depends_context('uid', 'lang')
    def _compute_card_path(self):
        """The bar of a card, as "Inici" draws it: the blocks, the current one by whose turn it is, its
        name and its number. A line of an earlier course has none."""
        self.card_path_html = False
        for call, (steps, current) in self.filtered(lambda call: not call.card_past)._ems_current_steps().items():
            bar = call._ems_path_bar(steps, current)
            segments = Markup('').join(Markup(
                "<li class='o_ems_ep_block_{state}' data-block='{key}' title='{label}: {words}'>"
                "<span class='visually-hidden'>{label}: {words}</span></li>").format(**block) for block in bar['blocks'])
            call.card_path_html = Markup(
                "<ol class='o_ems_ep_segments'>{segments}</ol><div class='o_ems_ep_call_phase'>"
                "<span class='o_ems_ep_call_phase_name'>{phase}</span><span>{position}</span></div>").format(
                    segments=segments, phase=bar['phase'], position=bar['position'])

    def _ems_audience_name(self):
        """A card's name."""
        return _("Staff") if self.audience == 'staff' else _("Students")

    def _ems_type_name(self):
        return _("Mobilities") if self.audience == 'staff' else _("Internships")

    def _ems_call_context(self):
        """The second line of a call's card on "Inici": the kind of call and its course."""
        course = self.course_id.name
        if not course:
            return self.name
        return _("Mobilities %s", course) if self.audience == 'staff' else _("Internships %s", course)

    @api.model
    def _ems_applications_text(self, count, places):
        """What follows a card's big number: "applications for 16 places"."""
        if not places:
            return _("application") if count == 1 else _("applications")
        if places == 1:
            return _("application for 1 place") if count == 1 else _("applications for 1 place")
        return _("application for %s places", places) if count == 1 else _("applications for %s places", places)

    @api.model
    def web_read_group(self, domain, fields, groupby, limit=None, offset=0, orderby=False, lazy=True):
        """The cards' headings say "Course 2026-2027"."""
        result = super().web_read_group(domain, fields, groupby, limit=limit, offset=offset, orderby=orderby, lazy=lazy)
        if groupby and groupby[0] == 'course_id':
            for group in result['groups']:
                if group['course_id']:
                    group['course_id'] = (group['course_id'][0], _("Course %s", group['course_id'][1]))
        return result

    def _compute_step_counts(self):
        """Issue #784 (2.7): a number on every button of the call's form. Only counts, so read as
        superuser: each button's own list still applies the reader's rights."""
        counts = {}
        for name, model, call_field, extra in (
                ('mobility_count', 'ems.erasmus.mobility', 'call_id', []),
                ('claim_count', 'ems.erasmus.claim', 'call_id', []),
                ('resolution_count', 'ems.erasmus.resolution', 'call_id', []),
                ('ranked_count', 'ems.erasmus.application', 'call_id', [('state', 'in', RANKED_STATES)]),
                ('interview_count', 'ems.erasmus.interview', 'application_id.call_id', []),
                ('plan_rating_count', 'ems.erasmus.plan_rating', 'application_id.call_id', []),
                ('plan_rating_done_count', 'ems.erasmus.plan_rating', 'application_id.call_id',
                 [('rating_status', '!=', 'draft')])):
            by_call = Counter()
            for record, count in self.env[model].sudo()._read_group(
                    [(call_field, 'in', self.ids), *extra], [call_field.split('.')[0]], ['__count']):
                by_call[record.call_id if '.' in call_field else record] += count
            counts[name] = by_call
        for call in self:
            for name, by_call in counts.items():
                call[name] = by_call.get(call._origin, 0)

    def _ems_identity_missing_by_call(self):
        """{call: how many of its admitted and excluded applications have no identity document}: the
        lists identify everyone by it (resolution._ems_check_can_prepare). One grouped query."""
        return dict(self.env['ems.erasmus.application'].sudo()._read_group([
            ('call_id', 'in', self._origin.ids), ('state', 'in', ('excluded',) + RANKED_STATES),
            '|', '&', ('audience', '=', 'staff'), '&', ('employee_id.identification_id', 'in', (False, '')),
            ('employee_id.passport_id', 'in', (False, '')),
            '&', ('audience', '=', 'student'), '&', ('partner_id.document_id', 'in', (False, '')),
            ('partner_id.passport_id', 'in', (False, ''))], ['call_id'], ['__count']))

    def _compute_identity_missing_count(self):
        """Issue #999: the applications whose identity document is missing, which stops every list,
        said on the call before anyone tries. Not stored: the document is the employee's or the
        contact's, edited outside the call."""
        missing = self._ems_identity_missing_by_call()
        for call in self:
            call.identity_missing_count = missing.get(call._origin, 0)

    @api.depends('application_ids.needs_draw')
    def _compute_needs_draw(self):
        tied = {call for call, in self.env['ems.erasmus.application'].sudo()._read_group(
            [('call_id', 'in', self.ids), ('needs_draw', '=', True)], ['call_id'])}
        for call in self:
            call.needs_draw = call in tied

    @api.depends('state', 'resolution_ids.state', 'resolution_ids.kind', 'offer_ids.state')
    def _compute_phase(self):
        for call in self:
            if call.state != 'closed':
                call.phase = call.state
                continue
            kinds = call._ems_published_resolutions().mapped('kind')
            if 'definitive' in kinds:
                pending = call.offer_ids.filtered(lambda offer: offer.state == 'pending')
                call.phase = 'offers' if pending else 'finished'
            else:
                call.phase = 'resolution' if 'provisional' in kinds else 'scoring'

    @api.depends('phase', 'choice_open', 'destination_ids.places', 'destination_ids.level_ids', 'modality_ids.places',
                 'offer_ids.state', 'application_ids.state', 'mobility_ids.state', 'mobility_ids.project_id',
                 'mobility_ids.destination_id', 'mobility_ids.proposal_state')
    def _compute_card_group(self):
        """Finished once its path has no step left: with every place answered there may still be a free one
        to offer, a project to assign or the destination choice to open."""
        self.card_group = 'active'
        steps = self.sudo().filtered(lambda call: call.phase == 'finished')._ems_current_steps()
        for call, (_steps, current) in steps.items():
            if not current:
                call.card_group = 'finished'

    @api.depends('resolution_ids.state', 'resolution_ids.kind')
    def _compute_has_final_resolution(self):
        for call in self:
            kinds = call._ems_published_resolutions().mapped('kind')
            call.has_final_resolution = 'definitive' in kinds
            call.has_provisional_resolution = 'provisional' in kinds
            call.has_admission_list = 'admission' in kinds

    @api.depends('audience', 'modality_ids.places', 'project_place_ids.places', 'offer_ids.state',
                 'application_ids.state', 'application_ids.rank')
    def _compute_offers(self):
        """Issue #686: a staff call offers its places as one pool, whatever the project. And how
        many places are accepted and how many offers wait for an answer, to know when the destination
        choice can open (the 2026-11-03 review)."""
        for call in self:
            is_staff = call.audience == 'staff'
            call.free_places = is_staff and call._ems_free_places()
            call.next_reserve_id = is_staff and call._ems_next_reserve()
            call.places_total = call._ems_places()
            call.places_accepted = len(call.application_ids.filtered(lambda application: application.state == 'accepted'))
            call.offers_pending = len(call.offer_ids.filtered(lambda offer: offer.state == 'pending'))

    @api.depends('audience', 'mobility_ids.state', 'mobility_ids.project_id')
    def _compute_places_without_project(self):
        """Note 7.1 of the 46.0 review: an accepted staff place (its mobility) still without the
        project that pays it."""
        for call in self:
            call.places_without_project = call.audience == 'staff' and len(call.mobility_ids.filtered(
                lambda mobility: mobility.state != 'cancelled' and not mobility.project_id))

    @api.depends('audience', *PROCESS_DATES)
    def _compute_date_order_warning(self):
        """Note 2.4 of the 46.0 review: the dates set, in the order of the process (e.g. the claims
        deadline after the corrections one). A warning, not an error: a deadline is sometimes moved
        on purpose, e.g. brought forward once every claim is answered."""
        for call in self:
            dates = [(name, call[name]) for name in PROCESS_DATES if call[name]]
            # Each date against the first one of an earlier step that comes after it.
            wrong = [(next(earlier for earlier, before in dates[:index] if before > after), later)
                     for index, (later, after) in enumerate(dates)
                     if any(before > after for _name, before in dates[:index])]
            label = call._ems_date_label
            call.date_order_warning = "; ".join(
                self.env._("%(later)s is before %(earlier)s", later=label(later), earlier=label(earlier).lower())
                for earlier, later in wrong)

    def _ems_date_label(self, name):
        """A date as this call's form names it: in a staff call the interviews' one is the commission's."""
        if name == 'interview_deadline' and self.audience == 'staff':
            return _("Commission's rating deadline")
        return self._fields[name]._description_string(self.env)

    @api.depends('state', 'date_open', 'date_close')
    def _compute_is_accepting(self):
        now = self._ems_now()
        for call in self:
            call.is_accepting = call.state == 'published' and call.date_open <= now < call.date_close

    @api.constrains('date_open', 'date_close')
    def _check_dates(self):
        for call in self:
            if call.date_close <= call.date_open:
                raise ValidationError(_("The call must close after it opens."))

    @api.constrains('reminder_days')
    def _check_reminder_days(self):
        if any(call.reminder_days < 0 for call in self):
            raise ValidationError(_("The reminder cannot be after the closing date."))

    @api.onchange('audience')
    def _onchange_audience(self):
        """A staff call has no minimum score and starts with the documents of art. 8 of the staff call;
        a new call, unsaved, swaps its defaults for those of the audience chosen."""
        staff = self.audience == 'staff'
        self.min_score = 0.0 if staff else 50.0
        if not self._origin.id:
            # Each list is given as new records, not as commands: both document lists are lines of
            # the same model, and replacing one with commands brought back lines of the other.
            for name, value in {**self._ems_audience_defaults(self.audience),
                                'panel_ids': self._ems_proposed_committee(self.audience)}.items():
                field = self._fields[name]
                if field.type == 'one2many':
                    Lines = self.env[field.comodel_name]
                    value = Lines.concat(Lines, *(Lines.new(command[2]) for command in value))
                self[name] = value
        if staff and not self.document_ids:
            self.document_ids = self._ems_staff_documents()
        if self.audience == 'staff' and not self.staff_level_ids:
            self.staff_level_ids = self._ems_staff_levels()
        if self.audience == 'staff' and not self.validator_ids:
            self.validator_ids = self._ems_staff_validators(self.staff_level_ids)

    def _compute_calendar_before(self):
        for call in self:
            call.calendar_before = call._origin._ems_calendar_text()

    def _ems_calendar_text(self):
        """The dates that move together, as text (empty for a call not saved yet)."""
        return json.dumps({name: fields.Datetime.to_string(self[name]) for name in CALENDAR_DATES if self[name]})

    @api.onchange(*CALENDAR_DATES)
    def _onchange_calendar(self):
        """Issue #1003: a deadline moved in the form moves the ones after it (_ems_moved_dates), and
        one given without an hour gets DEADLINE_HOUR."""
        before = {name: fields.Datetime.to_datetime(value)
                  for name, value in json.loads(self.calendar_before or '{}').items()}
        for name in CALENDAR_DATES:
            if self[name] and self[name] != before.get(name):
                self[name] = self._ems_default_hour(self[name], new=name not in before)
        moved = next((name for name in CALENDAR_DATES if self[name] != before.get(name, False)), None)
        if moved:
            self.update({name: value for name, value in self._ems_moved_dates(moved, before).items()
                         if self[name] == before.get(name, False)})
            self.calendar_before = self._ems_calendar_text()

    @api.model
    def _ems_default_hour(self, value, new):
        """`value` (stored UTC) at DEADLINE_HOUR when nobody chose its hour: a date typed without one
        is at 00:00, and the calendar proposes the current hour for a date that was empty (`new`)."""
        utils = self.env['ems.datetime_utils']
        local = utils.utc_datetime_to_local(value.replace(tzinfo=UTC))
        unset = [0, utils.get_local_datetime().hour] if new else [0]
        return self._ems_at_deadline_hour(local.date()) if local.hour in unset and not local.minute else value

    def _ems_moved_dates(self, moved, before):
        """What the dates after `moved` become once it is no longer `before[moved]`: {name: value}.
        `before`: {name: the date each one had}, missing when it had none.

        - Each one set moves as many days, keeping its hour, to the next school day if it is not one.
        - Issue #767: the ones EMS fills in from the closing date (empty, or as EMS left them) are
          filled in again from the new one instead. The corrections deadline is never filled in (#979)."""
        self.ensure_one()
        later = CALENDAR_DATES[CALENDAR_DATES.index(moved) + 1:]
        values = {}
        if moved == 'date_close' and self[moved]:
            filled = self._ems_deadlines(before[moved]) if moved in before else {}
            values = {name: value for name, value in self._ems_deadlines(self[moved]).items()
                      if before.get(name) in (None, filled.get(name))}
        if self[moved] and before.get(moved):
            days = (self._ems_local_date(self[moved]) - self._ems_local_date(before[moved])).days
            dates = {name: before[name] for name in later if name in before and name not in values}
            values.update(self._ems_shift_dates(dates, timedelta(days=days)))
        return values

    @api.model
    def _ems_shift_dates(self, dates, delta):
        """`dates` ({name: stored UTC}) moved by `delta` days, each at its own local hour, on the next
        school day when it falls on a weekend, a holiday or a break (as _ems_deadlines)."""
        if not dates or not delta:
            return dict(dates)
        days = self.env['resource.calendar.leaves']._ems_nth_school_days(
            [self._ems_local_date(value) + delta for value in dates.values()], 1, include_start=True)
        return {name: self._ems_at_day(value, day) for (name, value), day in zip(dates.items(), days)}

    @api.model
    def _ems_at_day(self, value, day):
        """The stored (UTC) `value` on another local `day`, at the same local hour."""
        utils = self.env['ems.datetime_utils']
        local = utils.utc_datetime_to_local(value.replace(tzinfo=UTC))
        return utils.datetime_to_odoo(utils.time_float_to_utc_datetime(day, local.hour + local.minute / 60))

    @api.model
    def _ems_staff_levels(self):
        levels = self.env['ems.level']
        for xmlid in STAFF_LEVELS:
            levels |= self.env.ref(xmlid, raise_if_not_found=False) or levels
        return levels

    @api.model
    def _ems_staff_validators(self, levels):
        """The Director and the Head of Studies of FP: the one above most of the teachers of
        `levels` in the organisation chart."""
        teachers = self.env['hr.employee'].sudo().search([
            ('employee_type', '=', 'teacher'), ('teaching_ids.group_id.level_id', 'in', levels.ids)])
        heads = Counter(teacher.find_head_of_studies() for teacher in teachers)
        heads.pop(self.env['hr.employee'], None)
        head = heads and heads.most_common(1)[0][0] or self.env['hr.employee']
        return (self.env.company.sudo().director_id | head).user_id

    @api.model
    def _ems_deadlines(self, date_close):
        """Issue #767: the deadlines of a call closing at `date_close` (stored UTC), as Odoo stores
        them: each DEADLINE_DAYS after the closing day, at DEADLINE_HOUR in the centre, moved to the
        next school day when it falls on a weekend, a holiday or a break."""
        if not date_close:
            return dict.fromkeys(DEADLINE_DAYS, False)
        close_day = self._ems_local_date(fields.Datetime.to_datetime(date_close))
        # The holidays are read once for the three deadlines, not once for each.
        school_days = self.env['resource.calendar.leaves']._ems_nth_school_days(
            [close_day + timedelta(days=days) for days in DEADLINE_DAYS.values()], 1, include_start=True)
        return {name: self._ems_at_deadline_hour(day) for name, day in zip(DEADLINE_DAYS, school_days)}

    @api.model
    def _ems_at_deadline_hour(self, day):
        """DEADLINE_HOUR of a local `day` of the centre, as Odoo stores it (naive UTC)."""
        utils = self.env['ems.datetime_utils']
        return utils.datetime_to_odoo(utils.time_float_to_utc_datetime(day, DEADLINE_HOUR))

    def _ems_subsanation_deadline(self):
        """Issue #979: one corrections deadline for everybody. The one set if it is still to come;
        otherwise `subsanation_days` school days from today, kept on the call (the later deadlines
        are not moved: the date order warning says when they end up out of order)."""
        self.ensure_one()
        if not (self.subsanation_deadline and self.subsanation_deadline > self._ems_now()):
            today = self.env['ems.datetime_utils'].get_local_today()
            day = self.env['resource.calendar.leaves']._ems_nth_school_days([today], self.subsanation_days)[0]
            self.subsanation_deadline = self._ems_at_deadline_hour(day)
        return self.subsanation_deadline

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        for vals in vals_list:
            audience = vals.get('audience', 'student')
            if audience == 'staff':
                # Its criteria add up to 10 at most: a minimum score would leave everyone out.
                vals.setdefault('min_score', 0.0)
                levels = self._ems_staff_levels()
                vals.setdefault('staff_level_ids', [(6, 0, levels.ids)])
                vals.setdefault('validator_ids', [(6, 0, self._ems_staff_validators(levels).ids)])
            for name, value in self._ems_deadlines(vals.get('date_close')).items():
                if not vals.get(name):
                    vals[name] = value
            # Checked by value, not by key: the form always sends these fields, empty on a new call.
            for name, value in self._ems_audience_defaults(audience).items():
                if not vals.get(name):
                    vals[name] = value
            if 'panel_ids' not in vals:
                vals['panel_ids'] = self._ems_proposed_committee(audience)
        calls = super().create(vals_list)
        calls._ems_translate_defaults()
        return calls

    def _ems_translate_defaults(self, new_lines=None):
        """Issue #780: the default texts in every installed language (see default_data).
        `new_lines`: {field: lines just added to an existing call}, the only ones looked at then;
        by default, all the lines of a new call and its commitment letter."""
        for call in self:
            for name in DEFAULT_LINE_FIELDS:
                lines = call[name] if new_lines is None else call[name] & new_lines.get(name, call[name].browse())
                translate_default_lines(lines, lambda model, name=name, audience=call.audience: (
                    model.env['ems.erasmus.call']._ems_audience_defaults(audience)[name]))
            if new_lines is None and call.audience == 'student':
                translate_default_value(call, 'commitment_text', lambda model: model._ems_commitment_text())

    @api.model
    def default_get(self, fields_list):
        """The 2026-11-04 usage test: a new call shows its default documents, steps and questions
        before it is saved (the Documents tab was empty until then)."""
        values = super().default_get(fields_list)
        for name, value in self._ems_audience_defaults(values.get('audience', 'student')).items():
            if name in fields_list:
                values.setdefault(name, value)
        if 'panel_ids' in fields_list and 'panel_ids' not in values:
            values['panel_ids'] = self._ems_proposed_committee(values.get('audience', 'student'))
        return values

    @api.model
    def _ems_audience_defaults(self, audience):
        """What a new call of `audience` starts with: the documents of art. 8 and (issue #687) the
        documents and checklist of art. 17 (students) and art. 15 (staff), the self-assessment
        questions and the commitment letter, all editable. A staff call has no modalities (issue
        #772): its places are given per project."""
        staff = audience == 'staff'
        return {
            'preparation_document_ids': self._ems_preparation_documents(audience),
            'task_ids': self._ems_preparation_tasks(audience),
            'self_assessment_question_ids': [] if staff else self._ems_self_assessment_questions(),
            'commitment_text': False if staff else self._ems_commitment_text(),
            'document_ids': self._ems_staff_documents() if staff else self._ems_student_documents(),
        }

    @api.model
    def _ems_student_documents(self):
        """The documents art. 8 of the students' call asks for (the 2026-11-03 review): the CV and
        the video first, with what they must contain, then the optional ones; the evidence of fewer
        opportunities only once the student declares them."""
        return [(0, 0, vals) for vals in (
            {'sequence': 1, 'name': _("Europass CV in English"), 'requirement': 'required', 'upload_kind': 'pdf',
             'help_url': 'https://europass.europa.eu/en/create-europass-cv',
             'description': _("Made with the Europass editor, in English and with a photo. Include what you study, "
                              "what you are learning in the cycle, your strong points and a short \"About me\". It "
                              "is the CV we will send to the company of your internship: brief and clear. PDF only.")},
            {'sequence': 2, 'name': _("Presentation video in English"), 'requirement': 'required', 'upload_kind': 'link',
             'description': _("About one minute: why would you like to take part in Erasmus+ and what tasks would you "
                              "like to do in your host company? Save it in Google Drive with your school account, "
                              "click Share and, under General access, choose Institut Puig Castellar as Viewer. Copy "
                              "the link and paste it here.")},
            {'sequence': 3, 'name': _("Official language certificates"), 'requirement': 'language_declared',
             'single_file': False,
             'description': _("Official certificates of foreign languages, if you have any.")},
            {'sequence': 4, 'name': _("Evidence of fewer opportunities"), 'requirement': 'fewer_opportunities',
             'confidential': True,
             'description': _("Confidential: only the Erasmus team sees it (annex 2 of the call).")},
        )]

    @api.model
    def _ems_staff_documents(self):
        """The documents art. 8 of the staff call asks for: only the language certificates,
        required of whoever declares a level (adriamt, 2026-12-23). The mobility plan is written
        in the form (issue #697); the CV is no longer asked for and the identity document only of
        whoever goes (a mobility document, the 2026-11-03 review)."""
        return [(0, 0, {'sequence': 1, 'name': _("Language certificates"), 'requirement': 'language_declared',
                         'single_file': False, 'description': _("Official, B2 or higher.")})]

    @api.model
    def _ems_preparation_documents(self, audience):
        """Travel documents and the OLS certificate: a month after the destination is set. The
        agreements the Erasmus team fills in: signed a month before leaving at the latest (ideally
        three); the insurance policy, uploaded a month before leaving. Return documents: a month
        after the end. The Director signs the grant agreement; the Erasmus coordinator, the learning
        (or staff mobility) agreement and the Europass mobility document (KA121-VET only). The sBID
        documents and the recognition of ECTS credits (KA131-HED) are required for a curricular work
        placement only (the mobility's placement type); the student's virtual component, for a short
        blended KA131-HED stay only."""
        # Health information: confidential, only the Erasmus team sees it and it leaves only in an audit export.
        health_card = {'name': _("European Health Insurance Card"), 'file_category': '01_Dades_i_autoritzacions',
                       'confidential': True,
                       'description': _("Requested at the Social Security's electronic office.")}
        insurance = {'name': _("Insurance policy"), 'handled_by': 'team', 'due_basis': 'before_start',
                     'description': _("The Erasmus team uploads it for you to keep.")}
        agreement = {'due_basis': 'before_start', 'handled_by': 'team_to_sign', 'sign_participant': True,
                     'description': _(
                         "The Erasmus team uploads it filled in. Ideally signed three months before leaving.")}
        grant_agreement = {**agreement, 'name': _("Grant agreement"), 'sign_director': True}
        learning_agreement = {**agreement, 'name': _("Learning agreement"), 'sign_coordinator': True,
                              'sign_host': True}
        europass = {'stage': 'return', 'name': _("Europass mobility document"), 'handled_by': 'team',
                    'project': 'ka121_vet', 'sign_coordinator': True, 'description': _(
                        "It certifies what you learned during the stay. The Erasmus team issues it after the mobility, "
                        "with the learning outcomes and the actual dates of the stay, and uploads it for you to "
                        "download. The Erasmus coordinator signs it on behalf of the centre when authorised to, as "
                        "the Europass model allows.")}
        stay_description = _("It must state the dates, the tasks done and the project number.")
        # Issue #697: the tickets or boarding passes, kept in the participant's record (during the mobility).
        travel_proof = {'stage': 'return', 'name': _("Tickets or boarding passes"), 'requirement': 'optional',
                        'file_category': '03_Durant_la_mobilitat', 'description': _(
                            "Your tickets or boarding passes and, for sustainable travel, the receipts of the means of "
                            "transport. Upload them within a month of your return.")}
        if audience == 'staff':
            documents = [
                # The 2026-11-03 review: asked only of whoever goes, no longer with the application.
                {'name': _("Identity document"), 'file_category': '01_Dades_i_autoritzacions',
                 'description': _("DNI or passport (EU citizens); passport and NIE (non-EU citizens).")},
                health_card,
                grant_agreement,
                insurance,
                {**learning_agreement, 'handled_by': 'participant', 'project': 'ka121_vet', 'description': _(
                    "Activities, dates and expected results, agreed with the host entity.")},
                {**learning_agreement, 'name': _("Mobility agreement"), 'handled_by': 'participant',
                 'project': 'ka131_hed', 'description': _(
                     "The Mobility Agreement for staff training: programme, dates and expected results, agreed with the "
                     "host entity.")},
                # KA121-VET: the Europass mobility document already certifies the activity; the
                # certificate is optional, for when the dates or the activity need proving.
                {'stage': 'return', 'name': _("Certificate of stay or attendance"), 'sign_host': True,
                 'project': 'ka131_hed', 'description': stay_description},
                {'stage': 'return', 'name': _("Certificate of stay or attendance"), 'sign_host': True,
                 'project': 'ka121_vet', 'requirement': 'optional', 'description': _(
                     "Only if needed to prove the dates or the activity: the Europass mobility document already "
                     "certifies it. It must state the dates, the tasks done and the project number.")},
                europass,
                travel_proof,
                {'stage': 'return', 'name': _("Report with evidence"), 'sign_participant': True,
                 'description': _("A short report with evidence, within a month of your return.")},
            ]
        else:
            # sBID (the Department of Education's work placement application): the Erasmus team
            # uploads its agreement (REF5) and activity plan (REF6), signed outside EMS.
            sbid = {'handled_by': 'team', 'requirement': 'curricular', 'due_basis': 'before_start'}
            documents = [
                {**health_card, 'description': _(
                    "Both sides, valid for the whole stay. Requested at the Social Security's electronic office: upload "
                    "it as soon as you have it.")},
                {'name': _("OLS certificate"),
                 'description': _("The certificate of the online language course (OLS), with your English level.")},
                {'name': _("Inclusion documentation"), 'requirement': 'optional', 'confidential': True,
                 'file_category': '01_Dades_i_autoritzacions',
                 'description': _("Only if it applies to you: evidence of fewer opportunities, grants, special needs. "
                                  "Only the Erasmus team sees it.")},
                {'name': _("Authorisation for minors to travel abroad"), 'requirement': 'minor',
                 'file_category': '01_Dades_i_autoritzacions',
                 'description': _("Processed with the Mossos d'Esquadra.")},
                {**grant_agreement, 'sign_guardian': True},
                {**learning_agreement, 'sign_guardian': True, 'description': _(
                    "GM: learning agreement. GS: Learning Agreement for Traineeships. The Erasmus team uploads it "
                    "filled in. Ideally signed three months before leaving.")},
                {**sbid, 'name': _("sBID agreement (REF5)"), 'sign_director': True, 'sign_participant': True,
                 'sign_host': True, 'description': _(
                     "Curricular work placement: the Erasmus team uploads it from sBID.")},
                {**sbid, 'name': _("sBID activity plan (REF6)"), 'sign_tutor': True, 'sign_participant': True,
                 'sign_host': True, 'description': _(
                     "Curricular work placement: the Erasmus team uploads it from sBID.")},
                insurance,
                # The virtual component of a short blended KA131-HED stay: the student's preparation, kept
                # in the record.
                {'name': _("Virtual component"), 'project': 'ka131_hed', 'requirement': 'short_blended',
                 'open_days': 30, 'due_basis': 'before_start', 'due_days': 1,
                 'description': _(
                     "Short stays (30 days or fewer): a PDF with your preparation before leaving. Information about the "
                     "city, how you will get to the company and how much transport costs, and the exercises on the "
                     "technologies and tasks of the host company (the Erasmus coordinator asks the company about "
                     "them).")},
                {'stage': 'return', 'name': _("Certificate of stay"), 'handled_by': 'team_to_sign', 'sign_host': True,
                 'description': _("The Erasmus team uploads it for your tutor at the host company to sign at the end "
                                  "of the stay. It must state the dates, the tasks done and the project number. "
                                  "Upload it signed within a month of your return.")},
                europass,
                {'stage': 'return', 'name': _("Recognition of ECTS credits"), 'handled_by': 'team',
                 'project': 'ka131_hed', 'requirement': 'curricular', 'description': _(
                     "The centre's recognition of the stay's ECTS credits. The Erasmus team uploads it.")},
                travel_proof,
            ]
        defaults = {'preparation': 'destination', 'return': 'after_end'}
        return [(0, 0, {'sequence': index, 'stage': vals.get('stage', 'preparation'), 'requirement': 'required',
                        'due_days': 30, 'due_basis': defaults[vals.get('stage', 'preparation')], **vals})
                for index, vals in enumerate(documents, 1)]

    @api.model
    def _ems_self_assessment_questions(self):
        """The weekly self-assessment of a students' call during the stay, editable."""
        questions = [(_("What did you do this week?"), 'text'), (_("What have you learned?"), 'text'),
                     (_("How do you rate your week?"), 'rating'),
                     (_("What was hardest for you, and what would you improve?"), 'text')]
        return [(0, 0, {'sequence': index, 'name': name, 'kind': kind})
                for index, (name, kind) in enumerate(questions, 1)]

    @api.model
    def _ems_commitment_text(self):
        """Annex 3 of the students' call, accepted and signed in EMS by each selected student."""
        commitments = [
            _("Hand in the travel documents within the deadline."),
            _("Attend the preparation sessions and take the online language course (OLS)."),
            _("Comply with the timetable and rules of the host entity, the accommodation and the destination "
              "country, and with the instructions of the Erasmus coordination."),
            _("Complete the stay on the agreed dates."),
            _("In case of early return, interruption or breaking off the relationship with the host entity by my own "
              "will or for reasons attributable to me, bear the cost of the return trip and return the amounts that "
              "cannot be justified to SEPIE and the expenses already paid that cannot be recovered, except in cases "
              "of force majeure accepted by SEPIE."),
            _("In case of renouncing without a justified cause before leaving, bear the expenses already committed "
              "that cannot be recovered."),
            _("Hand in the certificate of stay, answer the final report (EU Survey) and take part in the "
              "dissemination activities."),
        ]
        # The terms of the "assumpció de responsabilitat" the centre had families and adult students sign
        # on paper before EMS (2026-11-05): the letter replaces it, so the family no longer authorises
        # taking part when applying, but by accepting this letter.
        accepted = [
            _("The responsibility of the centre and, where applicable, of the accompanying teachers is limited to the "
              "activities of the programme agreed with the host entity, and they are not responsible for the "
              "consequences of my inappropriate conduct."),
            _("If I seriously break the rules, I may be sent back immediately, and the extra expenses arising from "
              "it, like the contingencies of the trip, will be borne by me (or by my family, if I am a minor)."),
        ]
        items = Markup("<ol>{}</ol>").format(Markup().join(Markup("<li>{}</li>").format(item) for item in commitments))
        terms = Markup("<ul>{}</ul>").format(Markup().join(Markup("<li>{}</li>").format(item) for item in accepted))
        return Markup("<p>{}</p>{}<p>{}</p>{}<p><em>{}</em></p>").format(
            _("I declare that I know the rules of the call for Erasmus+ internship grants and I commit to:"), items,
            _("And I accept that:"), terms,
            _("If the student is a minor, their father, mother or legal guardian also accepts this letter from their "
              "EMS access and, by doing so, authorises them to take part in the stay."))

    @api.model
    def _ems_preparation_tasks(self, audience):
        if audience == 'staff':
            # Issue #783: no preparation step; teachers have no preparation sessions, and the activities
            # left for their groups go on Moodle, outside EMS. Sharing it is up to them (art. 15).
            names = [('return', _("News item on the centre's website, following the Erasmus+ visual identity")),
                     ('return', _("Share it at a department or cycles meeting, if it is considered necessary"),
                      {'requirement': 'optional'})]
        else:
            names = [('preparation', _("Preparation sessions")),
                     ('return', _("Dissemination activities"))]
        return [(0, 0, {'sequence': index, 'stage': step[0], 'name': step[1], **(step[2] if len(step) > 2 else {})})
                for index, step in enumerate(names, 1)]

    def web_save(self, vals, specification, next_id=None):
        """The form already showed where every date goes (_onchange_calendar): it is saved as shown,
        also a deadline put back to what it was."""
        return super(EmsErasmusCall, self.with_context(ems_calendar_as_shown=True)).web_save(
            vals, specification, next_id=next_id)

    def write(self, vals):
        check_workflow_write(self, vals)
        if CONFIG_FIELDS & set(vals):
            self._ems_check_config_open()
        if 'audience' in vals and self.filtered(
                lambda call: call.audience != vals['audience'] and call.application_ids):
            raise UserError(_("A call with applications cannot change who it is for."))
        # Issues #767 and #1003: the deadlines not written follow the closing date.
        before_dates = {}
        if 'date_close' in vals and not self.env.context.get('ems_calendar_as_shown'):
            before_dates = {call: {name: call[name] for name in CALENDAR_DATES if call[name]} for call in self}
        before = {name: self[name] for name in DEFAULT_LINE_FIELDS if name in vals}
        result = super().write(vals)
        if before:
            # The defaults the form added to an existing call (e.g. on changing who it is for).
            self._ems_translate_defaults(new_lines={name: self[name] - old for name, old in before.items()})
        for call, dates in before_dates.items():
            call.write({name: value for name, value in call._ems_moved_dates('date_close', dates).items()
                        if name not in vals})
        if 'interview_deadline' in vals:
            self._ems_move_evaluation_activities()
        if {'preparation_document_ids', 'task_ids'} & set(vals):
            # Issue #788 (5.17): the mobilities still going on get the documents and steps added on saving.
            self.sudo().mobility_ids._ems_sync_open_requirements()
        return result

    def _ems_move_evaluation_activities(self):
        """The open tasks of the interviews and mobility plan ratings follow the deadline."""
        applications = self.sudo().application_ids
        applications.interview_ids._ems_refresh_activities()
        applications.plan_rating_ids._ems_refresh_activities()

    def _ems_check_config_open(self):
        """Issue #1003: what people applied with doesn't change once the call is published, whatever the
        way in (the form only shows it read-only)."""
        if not self.env.su and (published := self.filtered(lambda call: call.state != 'draft')):
            raise UserError(_("The settings of a published call cannot change: %s. While nobody has submitted an "
                              "application, put it back to draft (Actions, Back to draft).",
                              ", ".join(published.mapped('name'))))

    def copy_data(self, default=None):
        """Reusing a call (issue #1003): its settings, rules and lists for the course it will be in, with every
        date moved as much (REUSE_SHIFT, as many times as it takes to close after today). Its
        applications, interviews and results stay with it."""
        vals_list = super().copy_data(default)
        default = default or {}
        now = self._ems_now()
        for call, vals in zip(self, vals_list):
            if 'name' not in default:
                vals['name'] = _("%s (copy)", call.name)
            if 'panel_ids' not in default:
                vals['panel_ids'] = [command for command in vals.get('panel_ids', ())
                                     if self._ems_is_at_centre(self.env['res.users'].browse(command[2]['user_id']))]
            if {'date_open', 'date_close'} & set(default):
                continue
            delta = REUSE_SHIFT
            while call.date_close + delta < now:
                delta += REUSE_SHIFT
            vals.update({name: call._ems_at_day(call[name], call._ems_local_date(call[name]) + delta)
                         for name in ('date_open', 'date_close')})
            if 'course_id' not in default:
                opening = call._ems_local_date(vals['date_open'])
                vals['course_id'] = self.env['ems.course'].search(
                    [('start', '=', opening.year - (opening.month < 9))], limit=1).id or call.course_id.id
            vals.update(call._ems_shift_dates({name: call[name] for name in DEADLINE_DAYS if call[name]}, delta))
        return vals_list

    def action_publish(self):
        for call in self:
            if call.audience == 'student' and not call.modality_ids:
                raise UserError(_("Add at least one modality before publishing the call."))
            if call.audience == 'student' and call.modality_ids.filtered(lambda modality: not modality.level_ids):
                raise UserError(_("Every modality of a students' call needs the levels whose students apply in it."))
            if call.audience == 'staff' and not call.staff_level_ids:
                raise UserError(_("Say which levels' teachers the staff call is for before publishing it."))
            if call.audience == 'staff' and not call.validator_ids:
                raise UserError(_("Say who validates the staff's activities before publishing the call."))
            # A staff call asks for the form only (the 2026-11-03 review: no CV nor identity document).
            if call.audience == 'student' and not call.document_ids.filtered(
                    lambda document: document.requirement == 'required'):
                raise UserError(_("Add at least one required document before publishing the call."))
        self._ems_set_state('draft', 'published')
        # The 2026-11-04 usage test: a staff call opens without its places (they are added later,
        # with the projects), but it was only noticed when preparing the resolution: warned now.
        without_places = self.filtered(lambda call: call.audience == 'staff' and not call._ems_places())
        if not without_places:
            return None
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'warning', 'sticky': True,
            'message': _("Published without places: add them to the places per project before preparing the "
                         "resolution lists (%s).", ", ".join(without_places.mapped('name'))),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_back_to_draft(self):
        if self.application_ids.filtered(lambda application: application.state != 'draft'):
            raise UserError(_("A call with submitted applications cannot go back to draft."))
        self._ems_set_state('published', 'draft')

    def action_close(self):
        """Close the applications: those never submitted stay as not submitted, and the scoring
        data of the submitted ones is frozen (issue #684)."""
        self._ems_set_state('published', 'closed')
        drafts = self.application_ids.filtered(lambda application: application.state == 'draft')
        drafts._ems_set_state('not_submitted')
        submitted = self.application_ids.filtered(lambda application: application.state in SUBMITTED_STATES)
        students = submitted.filtered(lambda application: application.audience == 'student')
        students._ems_freeze_scoring_data()
        (submitted - students)._ems_freeze_first_mobility()  # issue #1003: the staff's only frozen criterion

    def action_request_subsanation(self):
        """Issue #979: after closing, ask every application with documents to correct for its
        corrections at once, with the same deadline (see `_ems_subsanation_deadline`)."""
        self.ensure_one()
        self._ems_check_manager()
        if self.state != 'closed' or self.has_admission_list:
            raise UserError(_("The corrections are asked for once the call is closed and before the admission list "
                              "is published."))
        applications = self.application_ids.filtered(
            lambda application: application.state == 'submitted' and application._ems_documents_to_correct())
        if not applications:
            raise UserError(_("No application has documents marked as needing changes or missing."))
        return applications.action_request_subsanation_bulk()

    def action_recompute_grade_average(self):
        """Issue #945: the record average (criterion A) again, from the grades EMS has now (e.g. once
        the 1st assessment is in), as many times as the team likes until the provisional resolution
        makes the scores public. The conduct warnings stay the ones frozen at closing. Each run is
        logged in the call's chatter with the averages that changed."""
        self._ems_check_manager()
        for call in self:
            if call.audience != 'student' or call.state != 'closed':
                raise UserError(_("Only a closed students' call recomputes the record average."))
            if call.has_provisional_resolution:
                raise UserError(_("The provisional resolution is published: the record average can no longer change."))
            changes = call.application_ids.filtered(
                lambda application: application.state in SUBMITTED_STATES)._ems_freeze_grade_average()
            pending = _("pending")
            # In the reader's number format (8,00 in Catalan), like the averages on the forms.
            average = lambda value: pending if value is None else formatLang(self.env, value, digits=2)
            lines = [f"{application.partner_id.name}: {average(old)} → {average(new)}"
                     for application, (old, new) in sorted(changes.items(), key=lambda item: item[0].partner_id.name)
                     if old != new]
            call.sudo().chatter(Markup("{}{}").format(
                _("Record average recomputed with the grades in EMS now (1 application).") if len(changes) == 1
                else _("Record average recomputed with the grades in EMS now (%(count)s applications).",
                       count=len(changes)),
                call.build_html_list(lines) if lines else Markup("<p>{}</p>").format(
                    _("No average changed."))))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'message': _("Record average recomputed: the changes are in the call's history."),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_send_to_panel(self):
        """Issue #686: one rating per admitted application and panel member, for those still
        without one. A member who is a candidate in the call abstains (art. 10): their rating has no
        evaluator and does not count."""
        Rating = self.env['ems.erasmus.plan_rating']
        for call in self:
            if call.audience != 'staff' or call.state != 'closed':
                raise UserError(_("Only a closed staff call sends the mobility plans to the panel."))
            # Issue #786 (6.8): the scores are frozen in the provisional resolution, so only before it.
            if call.has_provisional_resolution:
                raise UserError(_("The mobility plans go to the panel before the provisional resolution."))
            if not call.panel_ids:
                raise UserError(_("Add the panel members first."))
            if not call.interview_deadline:
                raise UserError(_("Set the call's score correction deadline first: it is the due date of the "
                                  "panel's tasks."))
            candidates = call._ems_candidate_partners()
            vals_list = []
            for application in call.application_ids.filtered(lambda application: application.state == 'admitted'):
                rated = application.sudo().plan_rating_ids.panel_member_id
                for member in call.panel_ids.user_id - rated:
                    is_candidate = member.partner_id in candidates
                    vals_list.append({
                        'application_id': application.id, 'panel_member_id': member.id,
                        'evaluator_id': not is_candidate and member.id,
                        'abstention_reason': is_candidate and _("Candidate in this call"),
                    })
            if not vals_list:
                raise UserError(_("Every admitted application already has its ratings."))
            Rating.create(vals_list)

    def action_view_rules(self):
        """Open the call's rules PDF in the browser's own viewer (a new tab), never as a download."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self._name}/{self.id}/rules_document?download=false',
            'target': 'new',
        }

    def action_view_ranking(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_ranking')
        action['domain'] = [('call_id', '=', self.id), ('state', 'in', RANKED_STATES)]
        # The menu's list only has what every call has: from here, the call's ranked lines (issue
        # #1065) and, in the view switcher, each kind of call its own criteria.
        list_view = 'ems.view_erasmus_staff_ranking_list' if self.audience == 'staff' else 'ems.view_erasmus_ranking_list'
        action['context'] = {'default_call_id': self.id}
        action['views'] = [(self.env.ref('ems.view_erasmus_ranking_kanban').id, 'kanban'),
                           (self.env.ref(list_view).id, 'list'), (False, 'form')]
        action['view_mode'] = 'kanban,list,form'
        return action

    def action_announce(self):
        """The notice of the open call: the Erasmus team checks how many people get it and sends it."""
        self.ensure_one()
        self._ems_check_manager()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_call_announce')
        action['context'] = {'default_call_id': self.id}
        return action

    def _ems_send_announce(self):
        """Send the notice of the open call to whoever can apply (_ems_announce). Again if asked
        again: the team decides (for example after adding a level)."""
        self.ensure_one()
        self._ems_check_manager()
        if self.state != 'published' or self.date_close <= self._ems_now():
            raise UserError(_("Only a published call that has not closed yet can be announced."))
        count = self._ems_announce(self._ems_eligible_partners(), 'ems.email_template_erasmus_call_open')
        self.sudo().write({'announce_date': self._ems_now(), 'announce_count': count})
        self.sudo().chatter(_("Notice of the open call sent to %(count)s people.", count=count))

    @api.model
    def _cron_remind_closing(self):
        """The reminder before the closing date, once per call: on the first run from `reminder_days`
        days before the closing day on, to whoever can apply and has not submitted an application
        (a draft counts as not submitted), as the notice goes (_ems_announce). Only for a call whose
        notice was sent, so that a call announced some other way never tells anybody on its own.
        Hourly, from 9:00 in the centre: never a mass email at night."""
        local_now = self.env['ems.datetime_utils'].get_local_datetime()
        if local_now.hour < REMINDER_HOUR:
            return
        today = local_now.date()
        calls = self.search([('state', '=', 'published'), ('announce_date', '!=', False),
                             ('reminder_date', '=', False), ('reminder_days', '>', 0)])
        for call in calls.filtered('is_accepting'):
            if today < call._ems_local_date(call.date_close) - timedelta(days=call.reminder_days):
                continue
            submitted = call.application_ids.filtered(lambda application: application.state != 'draft').partner_id
            count = call._ems_announce(call._ems_eligible_partners() - submitted,
                                       'ems.email_template_erasmus_call_reminder')
            call.write({'reminder_date': call._ems_now(), 'reminder_count': count})
            call.chatter(_("Reminder before the closing date sent to %(count)s people.", count=count))

    def _ems_announce(self, partners, xmlid):
        """Tell each of `partners` about the call: the notice of the open call or the reminder before
        it closes (`xmlid`, the students' email template). Returns how many were told.

        - A students' call: the template, rendered on the call, emailed to each student's school
          address (res.partner._ems_erasmus_email), one email each so nobody sees the others'
          addresses, rendered once per language. A student without it gets nothing.
        - A staff call: a notice in each person's next daily summary, never an email on the spot:
          it asks for no action and isn't urgent (the daily summary rule, issue #802)."""
        self.ensure_one()
        if self.audience == 'staff':
            return self._ems_announce_to_staff(partners, xmlid == 'ems.email_template_erasmus_call_reminder')
        template = self.env.ref(xmlid).sudo()
        partners = partners.filtered(lambda partner: partner._ems_erasmus_email())
        Mail = self.env['mail.mail'].sudo()
        for lang, recipients in partners.grouped('lang').items():
            first = Mail.browse(template.with_context(lang=lang).send_mail(
                self.id, email_values={'email_to': recipients[0]._ems_erasmus_email()}))
            values = {name: first[name] for name in ('subject', 'body_html', 'email_from', 'reply_to', 'auto_delete',
                                                      'model', 'res_id')}
            Mail.create([{**values, 'email_to': partner._ems_erasmus_email()} for partner in recipients[1:]])
        return len(partners)

    def _ems_announce_to_staff(self, partners, reminder):
        """The staff call's notice (or its `reminder`) queued for the daily summary of each of
        `partners`' internal users (ems.info_notice), in their language. The summary links the call,
        which opens in the staff's own form (staff_backend.py). Returns how many were told."""
        close = self._ems_local_format(self.date_close)

        def compose(user):
            env = self.with_context(lang=user.lang or self.env.lang).env
            if reminder:
                text = env._("Erasmus+: the call %(call)s closes on %(close)s and you have not submitted an "
                             "application. If you started one, remember to submit it: a draft does not count.",
                             call=self.name, close=close)
            else:
                text = env._("Erasmus+: the call %(call)s for the vocational training staff is open: job shadowing, "
                             "structured courses and teaching assignments abroad. You can apply until %(close)s in "
                             "Erasmus+ > My participation > Staff calls.", call=self.name, close=close)
            return Markup("<p>{}</p>").format(text)

        return len(self.env['ems.info_notice']._ems_queue(partners.user_ids, self, compose))

    def _ems_eligible_partners(self):
        """Whoever can apply to the call, by the portal's rule (res.partner._ems_erasmus_calls): the
        students of its modalities' levels (conduct warnings rule nobody out: art. 6, the team may
        exclude an application, application.conduct_review), or the internal
        users of the teachers of its levels and of the Direction that validates the activities
        (_ems_staff_can_apply). A few queries for the whole centre, never one per person."""
        self.ensure_one()
        if self.audience == 'staff':
            teachers = self.env['hr.employee'].sudo().search([
                ('employee_type', '=', 'teacher'), ('teaching_ids.group_id.level_id', 'in', self.staff_level_ids.ids)])
            return (teachers.user_id | self.validator_ids).filtered(lambda user: not user.share).partner_id
        students = self.env['res.partner'].sudo().search([
            ('contact_type', '=', 'student'), ('main_group_id.level_id', 'in', self.modality_ids.level_ids.ids)])
        return students

    def _ems_local_date(self, value):
        """The day a stored (UTC) datetime falls on in the centre."""
        return self.env['ems.datetime_utils'].utc_datetime_to_local(value.replace(tzinfo=UTC)).date()

    def action_schedule_interviews(self):
        """The issue-#682 review: many interviews at once, in consecutive slots."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_interview_schedule')
        action['context'] = {'default_call_id': self.id}
        return action

    def action_offer_place(self):
        """Issue #685: offer a free place to the next reserve (the team confirms it in the wizard)."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_offer_wizard')
        action['context'] = {'default_call_id': self.id}
        return action

    def action_export_participants(self):
        self.ensure_one()
        return self.application_ids.action_export_participants()

    def action_open_destination_choice(self):
        """Issue #687 - start the destination choice by turns (art. 15 of the students' call)."""
        for call in self:
            if call.audience != 'student' or not call.has_final_resolution:
                raise UserError(_("The destinations are chosen after the definitive resolution of a students' call."))
            if not call.destination_ids:
                raise UserError(_("Add the destinations first."))
        self._ems_check_manager()
        self.sudo().write({'choice_open': True})
        self._ems_advance_choice()

    def _ems_advance_choice(self):
        """Per modality: a modality with one destination assigns it directly, by rank and while it has
        places (art. 15); otherwise the best-ranked student still choosing gets the turn, unless one is
        open. Nobody gets a turn with nothing to choose (issue #1071): they wait for a place, which the
        call's path says (_ems_without_destination) and which goes on by itself once added.
        Who missed their turn waits until the others have chosen, and then chooses among what is
        left, with no turn nor deadline."""
        now = self._ems_now()
        for call in self.filtered(lambda call: call.choice_open and call.audience == 'student'):
            choosing = call.sudo().mobility_ids._ems_choosing()
            for modality in call.modality_ids:
                waiting = choosing.filtered(lambda mobility: mobility.modality_id == modality).sorted('rank')
                destinations = call.destination_ids.filtered(lambda destination: destination.modality_id == modality)
                if len(destinations) == 1:
                    for mobility in waiting:
                        # Asked one by one: each one assigned takes a place.
                        if destinations._ems_suits(mobility):
                            mobility._ems_assign(destinations)
                    continue
                if not destinations or waiting.filtered('turn_deadline'):
                    continue
                waiting = waiting.filtered(lambda mobility: any(
                    destination._ems_suits(mobility) for destination in destinations))
                in_order = waiting.filtered(lambda mobility: not mobility.turn_missed)
                for mobility in in_order[:1]:
                    mobility.write(
                        {'turn_deadline': now + timedelta(hours=call.choice_turn_hours)})
                    mobility._ems_send('ems.email_template_erasmus_choice_turn')
                if not in_order:
                    left = waiting.filtered(lambda mobility: not mobility.free_choice)
                    left.write({'free_choice': True})
                    left._ems_send('ems.email_template_erasmus_choice_turn')

    def _ems_without_destination(self):
        """Issue #1071: the mobilities still choosing that the free places cannot take, the last of the
        ranking. Each one takes a place of the destination that suits the fewest levels, so the ones open
        to every level are left for who has no other."""
        self.ensure_one()
        choosing = self.sudo().mobility_ids._ems_choosing().sorted('rank')
        free = {destination: destination.free_places for destination in self.sudo().destination_ids}
        left = choosing.browse()
        for mobility in choosing:
            suitable = [destination for destination in free if free[destination] > 0
                        and destination._ems_suits(mobility)]
            if suitable:
                free[min(suitable, key=lambda destination: len(destination.level_ids) or float('inf'))] -= 1
            else:
                left |= mobility
        return left

    def _ems_destinations_step(self, has_definitive):
        """The step of the destination choice, which is done once it is open and every student has a place
        to choose or their destination (issue #1071)."""
        without = len(self._ems_without_destination()) if has_definitive and self.destination_ids else 0
        if not self.destination_ids:
            text = _("Add the destinations, then open the destination choice.")
        elif not self.choice_open:
            text = _("Open the destination choice: the selected who accepted choose their destination on the portal, by "
                     "turns.")
        else:
            text = ''
        if without:
            text = ' '.join(filter(None, (text, _(
                "The destinations are %(count)s places short: add places or a destination in Configuration, Destinations, "
                "or agree one with the student in their mobility.", count=without) if without > 1 else _(
                "The destinations are 1 place short: add a place or a destination in Configuration, Destinations, or "
                "agree one with the student in their mobility."))))
        return {'done': self.choice_open and not without, 'text': text or _("The students choose their destination."),
                'count': without or None, 'count_text': (_("1 without a place") if without == 1
                                                         else _("%s without a place", without)) if without else None,
                'action': self.destination_ids and (
                    'action_view_mobilities' if self.choice_open else 'action_open_destination_choice')}

    def _ems_candidate_partners(self):
        """Who applied to this call (submitted at least once): they never rate in it."""
        self.ensure_one()
        return self.sudo().application_ids.filtered(
            lambda application: application.state not in NOT_APPLIED).partner_id

    def _ems_holding_applications(self, modality=None):
        """The applications holding a place (offer waiting or accepted), of `modality` for a
        students' call, of the whole call for a staff one."""
        self.ensure_one()
        offers = self.offer_ids.filtered(lambda offer: offer.state in HOLDING_STATES and (
            self.audience == 'staff' or offer.modality_id == modality))
        return offers.application_id

    def _ems_places(self, modality=None):
        """Issue #772: a staff call's places, those of its projects (one pool, read as superuser: only
        the Erasmus team sees the table); a students' call's, those of `modality`, or of all of them."""
        self.ensure_one()
        if self.audience == 'staff':
            return sum(self.sudo().project_place_ids.mapped('places'))
        return modality.places if modality else sum(self.modality_ids.mapped('places'))

    def _ems_free_places(self, modality=None):
        self.ensure_one()
        return self._ems_places(modality) - len(self._ems_holding_applications(modality))

    def _ems_free_place_names(self):
        """Where a free place can be offered to a reserve: the modalities of a students' call, the
        call itself for a staff one."""
        self.ensure_one()
        if self.audience == 'staff':
            return [self.name] if self._ems_free_places() > 0 and self._ems_next_reserve() else []
        return [modality.name for modality in self.modality_ids
                if self._ems_free_places(modality) > 0 and self._ems_next_reserve(modality)]

    def _ems_sync_free_place_tasks(self):
        """A task for each member of the Erasmus team when a place a reserve can take is free (a
        renunciation, an offer without an answer, a rectification); EMS never offers it on its own
        (offer wizard). Marked done once no such place is left."""
        activity_type = self.env.ref('ems.mail_activity_erasmus_free_place')
        team = self._ems_erasmus_team()
        for call in self.sudo():
            tasks = call.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type)
            names = call._ems_free_place_names()
            if not names:
                tasks.action_feedback()
                continue
            for user in team - tasks.user_id:
                # In each member's language: an offer expired by the cron runs as the system user.
                call.with_context(mail_activity_quick_update=True).activity_schedule(
                    activity_type_id=activity_type.id, user_id=user.id,
                    summary=call.with_context(lang=user.lang or self.env.lang)._ems_free_place_summary(names))

    def _ems_free_place_summary(self, names):
        return _("Erasmus+: a place is free in %s: offer it to the next reserve", ", ".join(names))

    def _ems_next_reserve(self, modality=None):
        """The best-ranked reserve without a place, of `modality` (students) or the call (staff)."""
        self.ensure_one()
        holding = self._ems_holding_applications(modality)
        reserves = self.application_ids.filtered(
            lambda application: application.state == 'reserve' and application not in holding and (
                self.audience == 'staff' or application.modality_id == modality))
        return reserves.sorted('rank')[:1]

    def _ems_published_resolutions(self):
        self.ensure_one()
        return self.resolution_ids.filtered(lambda resolution: resolution.state == 'published')

    def _ems_call_action(self, xmlid, call_field='call_id'):
        """An Erasmus+ list action narrowed to this call: the call's form opens each step of its
        process (the issue-#682 review), instead of a menu entry per step."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = [(call_field, '=', self.id)]
        return action

    def action_view_mobilities(self):
        action = self._ems_call_action('ems.action_erasmus_mobility')
        # Issue #772: a staff call's mobilities have no modality (the column would stay empty).
        action['context'] = {**safe_eval(action.get('context') or '{}'), 'ems_staff_call': self.audience == 'staff'}
        return action

    def action_view_applications(self):
        action = self._ems_call_action('ems.action_erasmus_application')
        # Issue #1065: the calm view first, on the tab with something to do (drafts only in "All"); the
        # full list, with its columns and batch actions, one click away in the view switcher.
        board = self.env['ems.erasmus.application'].ems_review_board(self.id)
        action['context'] = {'default_call_id': self.id, 'ems_staff_call': self.audience == 'staff',
                             **{f'search_default_tab_{group}': 1 for group in TAB_ORDER if board[group]
                                and not any(board[other] for other in TAB_ORDER[:TAB_ORDER.index(group)])}}
        full = 'ems.view_erasmus_application_call_list' if self.audience == 'student' \
            else 'ems.view_erasmus_application_list'
        action['views'] = [(self.env.ref('ems.view_erasmus_application_kanban').id, 'kanban'),
                           (self.env.ref(full).id, 'list'), (False, 'form')]
        action['view_mode'] = 'kanban,list,form'
        return action

    def action_view_interviews(self):
        return self._ems_call_action('ems.action_erasmus_interview', 'application_id.call_id')

    def action_view_plan_ratings(self):
        return self._ems_call_action('ems.action_erasmus_plan_rating', 'application_id.call_id')

    def action_view_claims(self):
        return self._ems_call_action('ems.action_erasmus_claim')

    def action_view_resolutions(self):
        action = self._ems_call_action('ems.action_erasmus_resolution')
        action['context'] = {'default_call_id': self.id}
        return action

    def action_view_offers(self):
        return self._ems_call_action('ems.action_erasmus_offer')

    # --- the call's path (issue #1000) --------------------------------------------------------

    def _ems_steps_now(self):
        return self._ems_now()

    def _ems_steps_can_act(self):
        return self.env['ems.erasmus.application']._ems_can_manage()

    def _ems_step_blocks(self):
        return [('prepare', _("Prepare")), ('open', _("Open")), ('admission', _("Admission")),
                ('scoring', _("Rating") if self[:1].audience == 'staff' else _("Scoring")),
                ('resolutions', _("Resolutions")), ('places', _("Places"))]

    def _ems_step_data(self):
        """The counts of every call's path, in a fixed number of grouped queries whatever the number
        of calls (the list shows the current step of each). Read as superuser: they are only counts,
        and each button's own screen still applies the reader's rights."""
        ids = self._origin.ids
        data = {call_id: self._ems_step_data_empty() for call_id in ids}
        if not ids:
            return data
        Application = self.env['ems.erasmus.application'].sudo()
        for call, state, average_pending, interviewed, complete, merits, count in Application._read_group(
                [('call_id', 'in', ids)],
                ['call_id', 'state', 'score_a_pending', 'interview_complete', 'score_complete', 'merits_checked'],
                ['__count']):
            values = data[call.id]
            values['states'][state] += count
            if state in RANKED_STATES:
                values['ranked'].update({'average': count * (not average_pending), 'interviewed': count * interviewed,
                                         'complete': count * complete, 'merits': count * merits})
        for call, kind in self.env['ems.erasmus.resolution'].sudo()._read_group(
                [('call_id', 'in', ids), ('state', '=', 'published')], ['call_id', 'kind']):
            data[call.id]['published'].add(kind)
        for call, state, count in self.env['ems.erasmus.claim'].sudo()._read_group(
                [('call_id', 'in', ids)], ['call_id', 'state'], ['__count']):
            data[call.id]['claims'][state] += count
        for call, count in self.env['ems.erasmus.offer'].sudo()._read_group(
                [('call_id', 'in', ids), ('state', '=', 'pending')], ['call_id'], ['__count']):
            data[call.id]['offers_pending'] = count
        # Abstentions have no evaluator: they are not rated, so they do not count.
        for application, state, counted in self.env['ems.erasmus.plan_rating'].sudo()._read_group(
                [('application_id.call_id', 'in', ids), ('application_id.state', 'in', RANKED_STATES)],
                ['application_id', 'state'], ['evaluator_id:count']):
            values = data[application.call_id.id]
            values['rated'].add(application.id)
            values['ratings']['total'] += counted
            values['ratings']['done'] += counted * (state == 'submitted')
        for application, state in self.env['ems.erasmus.interview'].sudo()._read_group(
                [('application_id.call_id', 'in', ids), ('application_id.state', 'in', RANKED_STATES)],
                ['application_id', 'state']):
            data[application.call_id.id]['interviewing'].add(application.id)
            data[application.call_id.id]['to_score'] |= state == 'draft'
        for application, in self.env['ems.erasmus.application.document'].sudo()._read_group(
                [('application_id.call_id', 'in', ids), ('application_id.state', '=', 'submitted'),
                 ('stage', '=', 'application'), ('review_state', '=', 'needs_change')], ['application_id']):
            data[application.call_id.id]['to_correct'] += 1
        for call, count in self._ems_identity_missing_by_call().items():
            data[call.id]['missing_id'] = count
        readable = self.sudo().committee_minute_id.sudo(False)._filtered_access('read')
        for call in self.sudo():
            data[call._origin.id]['minute_readable'] = call.committee_minute_id.id in readable.ids
        return data

    def _ems_step_activities(self, key):
        """Issue #1054: the panel's own tasks ask for "Panel ratings", and the evaluators' for the
        interviews, unless a score left has none (e.g. reopened): then only the step says it is missing."""
        activities = super()._ems_step_activities(key)
        model = {'ratings': 'ems.erasmus.plan_rating', 'interviews': 'ems.erasmus.interview'}.get(key)
        if model:
            left = self.env[model].sudo().search([
                ('application_id.call_id', '=', self.id), ('application_id.state', 'in', RANKED_STATES),
                ('evaluator_id', '!=', False), ('state', '=', 'draft')])
            if all(record.activity_ids for record in left):
                activities |= left.activity_ids
        return activities

    def _ems_steps_by_record(self):
        # The steps are counts and flags anyone who reads the call may see, but they read models
        # (draws, destinations, panel) a reader such as a teacher has no access to: read them as sudo.
        data = self._ems_step_data()
        return {call: call.sudo()._ems_call_steps(data.get(call._origin.id) or self._ems_step_data_empty())
                for call in self}

    @api.model
    def _ems_step_data_empty(self):
        return {'states': Counter(), 'ranked': Counter(), 'published': set(), 'claims': Counter(),
                'offers_pending': 0, 'to_correct': 0, 'missing_id': 0, 'rated': set(), 'ratings': Counter(),
                'interviewing': set(), 'to_score': False, 'minute_readable': False}

    def _ems_call_steps(self, data):
        """The steps of this call, in the order of its process: a students' call's or a staff
        call's (see docs/en/developers/erasmus/erasmus.md, "The call's path")."""
        self.ensure_one()
        staff, closed, now = self.audience == 'staff', self.state == 'closed', self._ems_now()
        states, ranked_flags, published = data['states'], data['ranked'], data['published']
        applied = sum(states[state] for state in set(SUBMITTED_STATES) | set(RANKED_STATES))
        undecided = states['submitted'] + states['subsanation']
        ranked = sum(states[state] for state in RANKED_STATES)
        has_admission, has_provisional = 'admission' in published, 'provisional' in published
        has_definitive = 'definitive' in published
        steps = []

        def add(key, block, label, done, text, skip=False, count=None, total=None, count_text=None,
                deadline=False, by=False, action=False, optional=False, reminder=False, link=False):
            if count_text is None and count is not None:
                count_text = self.env._("%(count)s of %(total)s", count=count, total=total) if total is not None \
                    else str(count)
            steps.append({'key': key, 'block': block, 'label': label, 'text': text,
                          'state': 'skip' if skip else 'done' if done else 'pending',
                          'count': count, 'total': total, 'count_text': count_text,
                          'deadline': deadline or False, 'by': by or False, 'action': action or False,
                          'optional': optional, 'parallel': reminder, 'reminder': reminder, 'link': link})

        def scored(value):
            """A scoring step is done once every admitted application has it, or the provisional
            resolution froze the scores."""
            return has_provisional or (has_admission and value == ranked)

        add('publish', 'prepare', _("Publish the call"), self.state != 'draft',
            _("Check the call's settings, documents and dates, then publish it: it shows on the portal from its "
              "opening date."), deadline=self.date_open, action='action_publish')
        # Issue #1045: the minute that names the committee comes after the call (committee.py).
        add(**self._ems_committee_step(data['minute_readable']))
        # Optional: never the current step, it is sent from Actions while the call is open.
        add('announce', 'open', _("Notify the people who can apply"), bool(self.announce_date),
            _("Send the notice of the open call to whoever can apply, from Actions. It is not needed to go on: skip "
              "it if the call is announced some other way."), skip=closed and not self.announce_date,
            optional=True)
        add('applications', 'open', _("Applications closed") if closed or not self.date_close else
            _("Wait for the closing (%s)", self.env['ems.datetime_utils'].format_local_datetime(self.date_close)),
            closed,
            _("The call is taking applications. EMS closes them on its own at the closing date: the drafts become "
              "not submitted and the scoring data is saved."),
            count=applied, count_text=_("%s submitted", applied), deadline=self.date_close,
            by=_("the closing date"))

        # Admission.
        to_correct = data['to_correct']
        asked = bool(self.subsanation_deadline or states['subsanation'])
        add('corrections', 'admission', _("Ask for the corrections"), asked and (not to_correct or has_admission),
            _("Some applications have documents marked as needing changes: ask for every correction at once, with "
              "the same deadline."),
            skip=not asked and (not to_correct or has_admission), count=to_correct,
            count_text=_("%s to correct", to_correct), action='action_request_subsanation')
        correcting = self.subsanation_deadline and self.subsanation_deadline > now
        if states['submitted']:
            admit = {'text': _("Review the documents and admit the applications that are ready: EMS admits every one "
                               "it can and says why it could not admit the others."),
                     'action': 'action_admit_ready'}
        elif correcting:
            admit = {'text': _("The applications left are correcting their documents until the corrections "
                               "deadline."), 'by': _("the applicants correcting")}
        else:
            admit = {'text': _("The corrections deadline has passed: exclude whoever did not correct (Fill in the "
                               "reason writes it for you)."), 'action': 'action_view_applications'}
        add('admit', 'admission', _("Admit or exclude the applications"), closed and not undecided,
            count=applied - undecided, total=applied,
            deadline=states['subsanation'] and self.subsanation_deadline, **admit)
        missing = data['missing_id']
        add('admission_list', 'admission', _("Admission list"), has_admission,
            _("Not every applicant has an identity document recorded: the lists cannot be prepared without it.")
            if missing else _("Open the admission list, already prepared with every application admitted or excluded, "
                              "check it and publish it from the list."),
            count=missing or None, count_text=_("%s without identity document", missing) if missing else None,
            by=missing and _("the Secretary"), action='action_ems_open_admission_list')

        # Scoring (students) or rating (staff).
        if staff:
            rated, ratings = len(data['rated']), data['ratings']
            sent = closed and ranked and rated == ranked
            add('panel', 'scoring', _("Send the plans to the panel"), has_provisional or sent,
                _("Send the mobility plans of the admitted applications to the panel: each member gets a task to rate "
                  "them.") if self.panel_ids else _("Add its members in Configuration, Evaluation committee, then "
                                                     "send them the mobility plans."),
                count=rated, total=ranked, action=self.panel_ids and 'action_send_to_panel')
            add('ratings', 'scoring', _("Panel ratings"),
                has_provisional or (sent and ratings['done'] == ratings['total']),
                _("The panel rates the mobility plans until the deadline."),
                count=ratings['done'], total=ratings['total'], deadline=self.interview_deadline, by=_("the panel"))
            add('merits', 'scoring', _("Merits reviewed"), scored(ranked_flags['merits']),
                _("Review the merits (centre projects) of every admitted application and tick Merits reviewed."),
                count=ranked_flags['merits'], total=ranked, action='action_view_applications')
        else:
            add('average', 'scoring', _("Record average"), scored(ranked_flags['average']),
                _("Some admitted applicants have no record average yet: recompute it once EMS has their grades (e.g. "
                  "after the 1st assessment), or enter it from their certificate."),
                count=ranked_flags['average'], total=ranked, action='action_recompute_grade_average')
            # Issue #1056: once every one is scheduled, only the evaluators' scores are missing.
            scheduled = ranked and data['to_score'] and len(data['interviewing']) == ranked
            add('interviews', 'scoring', _("Interviews"), scored(ranked_flags['interviewed']),
                _("Every interview is scheduled: the evaluators score theirs before the deadline.") if scheduled else
                _("Schedule the interviews of the admitted applicants: each evaluator scores theirs before the "
                  "deadline."), by=scheduled and _("the evaluators"),
                count=ranked_flags['interviewed'], total=ranked, deadline=self.interview_deadline,
                action='action_schedule_interviews')
            add('score', 'scoring', _("Complete scores"), scored(ranked_flags['complete']),
                _("Fill in the team's criteria (language certificate, fewer opportunities, first mobility) of the "
                  "admitted applications: an empty one leaves the application out of the ranking."),
                count=ranked_flags['complete'], total=ranked, action='action_view_applications')
        add('draw', 'scoring', _("Draw the tied applications"), bool(self.draw_ids) and not self.needs_draw,
            _("Some applications are still tied after every tie-break: the Erasmus coordinator draws them."),
            skip=not self.needs_draw and not self.draw_ids, action='action_draw_ties')

        # Resolutions.
        no_places = staff and not self._ems_places()
        add('provisional', 'resolutions', _("Provisional resolution"), has_provisional,
            _("Add the places per project before preparing the provisional resolution.") if no_places
            else _("Open the provisional resolution, already prepared with the ranking, check it and publish it from "
                   "the list."),
            action=not no_places and 'action_ems_open_provisional')
        claims = data['claims']
        claims_total, claims_open = sum(claims.values()), claims['open']
        claiming = self.claims_deadline and self.claims_deadline > now
        add('claims', 'resolutions', _("Claims"), has_provisional and not claims_open and not claiming,
            _("Answer the open claims: the definitive resolution answers them.") if claims_open
            else _("The applicants can claim against the provisional resolution until the claims deadline."),
            count=claims_total - claims_open, total=claims_total, deadline=self.claims_deadline,
            by=not claims_open and _("the claims deadline"), action=claims_open and 'action_view_claims')
        add('definitive', 'resolutions', _("Definitive resolution"), has_definitive,
            _("Open the definitive resolution, already prepared, check it and publish it from the list: the selected "
              "get the place offer. It needs a future acceptance deadline."),
            action='action_ems_open_definitive')

        # Places.
        free = has_definitive and self._ems_free_place_names()
        add('free_place', 'places', _("Offer the free place"), False,
            _("A place is free in %s: offer it to the next reserve.", ", ".join(free or [])),
            skip=not free, action='action_offer_place')
        accepted = states['accepted']
        add('offers', 'places', _("Answers to the place offers"), has_definitive and not data['offers_pending'],
            _("The selected accept or renounce their place until the acceptance deadline. An offer with no answer ends "
              "as No answer on its own."),
            count=accepted, total=self._ems_places(), deadline=self.acceptance_deadline, by=_("the selected"))
        if staff:
            add('projects', 'places', _("Projects of the places"), has_definitive and not self.places_without_project,
                _("Assign each accepted place the project that pays it, in its mobility."),
                count=accepted - self.places_without_project, total=accepted, action='action_view_mobilities')
        else:
            add('destinations', 'places', _("Destination choice"), **self._ems_destinations_step(has_definitive))
        return steps

    def action_admit_ready(self):
        """Issue #1000: the admission step's button, "Admit the ready applications": the list's
        "Admit" (action_admit_bulk) on every application of the call waiting for it."""
        self.ensure_one()
        self._ems_check_manager()
        submitted = self.application_ids.filtered(lambda application: application.state == 'submitted')
        if not submitted:
            raise UserError(_("No application is waiting to be admitted or excluded."))
        return submitted.action_admit_bulk()

    def _ems_open_resolution(self, kind):
        """Issue #1000 (decision 1): the list of `kind` already prepared: its draft, or a new one,
        filled with the applications as they are now. Publishing stays on the list, with its
        confirmation: the path never publishes."""
        self.ensure_one()
        self._ems_check_manager()
        resolution = self.resolution_ids.filtered(
            lambda resolution: resolution.kind == kind and resolution.state == 'draft')[:1] \
            or self.env['ems.erasmus.resolution'].create({'call_id': self.id, 'kind': kind})
        resolution.action_prepare()
        return {'type': 'ir.actions.act_window', 'res_model': 'ems.erasmus.resolution', 'res_id': resolution.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def action_ems_open_admission_list(self):
        return self._ems_open_resolution('admission')

    def action_ems_open_provisional(self):
        return self._ems_open_resolution('provisional')

    def action_ems_open_definitive(self):
        return self._ems_open_resolution('definitive')

    @api.model
    def _cron_call_path(self):
        """Issue #1000, hourly. Closes every published call whose closing date has passed (decision
        2: the one phase EMS changes by itself, there is no decision in it), then keeps the Erasmus
        team's task for each call's current step (_ems_sync_step_tasks)."""
        for call in self.sudo().search([('state', '=', 'published'), ('date_close', '<=', self._ems_now())]):
            call.action_close()
            call.chatter(_("Applications closed by EMS at the closing date."))
        activity_type = self.env.ref('ems.mail_activity_erasmus_call_step')
        calls = self.sudo().search(['|', ('phase', '!=', 'finished'),
                                    ('activity_ids.activity_type_id', '=', activity_type.id)])
        calls.invalidate_recordset()
        calls._ems_sync_step_tasks(activity_type)

    def _ems_set_state(self, from_state, to_state):
        self._ems_check_manager()
        for call in self:
            if call.state != from_state:
                raise UserError(_("The call %s is not in the right state for this action.", call.name))
        self.sudo().write({'state': to_state})

    def action_draw_ties(self):
        """Audit D-13: the Erasmus coordinator resolves the ties left in the ranking after every
        tie-break by a draw EMS runs and keeps (ems.erasmus.group.draw), as in a group mobility: each
        tied set of a modality (a staff call's, of the whole list) in a random order nobody chooses.
        Usually before the provisional resolution, which needs every tie drawn; again when a correction
        (a claim upheld, before a rectification) ties someone with others, the whole set is drawn anew.
        A set already drawn is never drawn again otherwise."""
        self.env['ems.erasmus.group.mobility']._ems_check_coordinator()
        Draw = self.env['ems.erasmus.group.draw']
        for call in self.sudo():
            tied = call.application_ids.filtered('needs_draw')
            if not tied:
                raise UserError(_("There is no tie to draw in %s.", call.name))
            Draw._ems_run(call, [
                (applications, {'score_total': applications[0].score_total})
                for applications in tied.grouped(lambda application: (
                    application.audience == 'student' and application.modality_id,
                    application._ems_rank_key()[:-1])).values()])

    def _ems_check_manager(self):
        """The actions write the call's workflow fields as superuser: only once this is checked."""
        if not self.env['ems.erasmus.application']._ems_can_manage():
            raise AccessError(_("Only the Erasmus team manages a call."))

    def _ems_now(self):
        """Now, from the centre's clock (ems.datetime_utils), as Odoo stores datetimes: naive UTC."""
        utils = self.env['ems.datetime_utils']
        return utils.datetime_to_odoo(utils.local_datetime_to_utc(utils.get_local_datetime()))

    def _ems_local_deadline(self):
        """The corrections deadline as the applicant reads it: in the centre's timezone."""
        self.ensure_one()
        return self._ems_local_format(self.subsanation_deadline)

    @api.model
    def _ems_local_format(self, value):
        """A stored (UTC) datetime as the centre reads it, for the emails."""
        return self.env['ems.datetime_utils'].format_local_datetime(value)

    def _ems_staff_can_apply(self, employee):
        """Art. 6 of the staff call: the teachers of a group of its levels and the Direction that
        validates the activities (the Director and the Head of Studies of FP). Never the
        administration staff nor a teacher of ESO or Batxillerat only."""
        self.ensure_one()
        employee = employee.sudo()
        return employee.user_id in self.validator_ids or (
            employee.employee_type == 'teacher' and bool(employee.teaching_ids.group_id.level_id & self.staff_level_ids))

    def _ems_modality_for(self, partner):
        """The modality `partner` competes in: the one whose levels include their main group's."""
        self.ensure_one()
        level = self.audience == 'student' and partner.contact_type == 'student' and partner.main_group_id.level_id
        if not level:
            return self.env['ems.erasmus.call.modality']
        return self.modality_ids.filtered(lambda modality: level in modality.level_ids)[:1]

    def _ems_course_strike_counts(self, partners):
        """{partner: how many conduct warnings (ems.strike) they have during the call's course}."""
        self.ensure_one()
        return self._ems_partner_course_strike_counts(partners, self.course_id)

    @api.model
    def _ems_partner_course_strike_counts(self, partners, course):
        """{partner: how many conduct warnings they have during `course` (empty: the current one)}, in
        one query; who has none is not in it. Issue #701: group mobilities apply the same rule."""
        start = self._ems_course_start(course)
        students = partners.filtered(lambda partner: partner.contact_type == 'student')
        if not start or not students:
            return {}
        return dict(self.env['ems.strike'].sudo()._read_group(
            [('student_id', 'in', students.ids), ('date', '>=', start)], ['student_id'], ['__count']))

    @api.model
    def _ems_course_start(self, course):
        """The first moment of `course` (empty: the current one) in the centre, as Odoo stores it."""
        course = course or self.env.company.current_course_id
        if not course:
            return False
        utils = self.env['ems.datetime_utils']
        first_day = datetime.combine(course.date_range()[0], time.min, tzinfo=utils.current_tz())
        return utils.datetime_to_odoo(first_day.astimezone(UTC))

    @api.model
    def _ems_conduct_blocked_count(self, count):
        """As many conduct warnings this course as the number that sends the case to the
        coexistence team (res.company.strike_escalation_threshold), or more: a serious conduct
        record. It only warns the team, who may exclude the application (art. 6). No threshold, no
        rule."""
        threshold = self.env.company.strike_escalation_threshold
        return threshold > 0 and count >= threshold

    @api.model
    def _ems_erasmus_team(self):
        """The Erasmus team's users (coordination and mobility technicians)."""
        return self.env.ref('ems.group_erasmus').sudo().users.filtered(lambda user: not user.share)


class EmsErasmusCallLine(models.AbstractModel):
    """Issue #1003 - the lines of a call people apply with: fixed once it is published, as the
    call's own settings (_ems_check_config_open), but the fields in `_ems_config_free`."""
    _name = 'ems.erasmus.call.line'
    _description = 'Erasmus+ call settings line'
    _ems_config_free = frozenset()

    def _ems_config_calls(self):
        """The calls whose settings these lines are."""
        return self.call_id

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._ems_config_calls()._ems_check_config_open()
        return lines

    def write(self, vals):
        if not set(vals) - self._ems_config_free:
            return super().write(vals)
        self._ems_config_calls()._ems_check_config_open()
        result = super().write(vals)
        # Neither moved into a published call.
        self._ems_config_calls()._ems_check_config_open()
        return result

    def unlink(self):
        self._ems_config_calls()._ems_check_config_open()
        return super().unlink()

    def _update_field_translations(self, field_name, translations, digest=None, source_lang=None):
        self._ems_config_calls()._ems_check_config_open()
        return super()._update_field_translations(field_name, translations, digest=digest, source_lang=source_lang)


class EmsErasmusCallModality(models.Model):
    """A selection list of a call, with its own places (e.g. GM and GS), and the levels whose
    students compete in it."""
    _name = 'ems.erasmus.call.modality'
    _description = 'Erasmus+ call modality'
    _inherit = ['ems.erasmus.call.line']
    # How many places there are may still change (a renunciation of a project, a new grant).
    _ems_config_free = frozenset({'places'})
    _order = 'call_id, sequence, id'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Name", required=True, translate=True)
    level_ids = fields.Many2many(string="Levels", comodel_name='ems.level',
                                 help="Students' call: students whose main group is of one of these levels apply in "
                                      "this modality.")
    # Issue #767: a modality takes its project from its levels (CFGM on KA121-VET, CFGS on
    # KA131-HED). Only the kind: the actual project (the year's) is chosen on each mobility.
    project = fields.Selection(string="Project", selection=PROJECTS, compute='_compute_project', store=True,
                               precompute=True)
    places = fields.Integer(string="Places")
    free_places = fields.Integer(string="Free places", compute='_compute_offers',
                                 help="Places not accepted nor offered to someone still to answer.")
    next_reserve_id = fields.Many2one(string="Next reserve", comodel_name='ems.erasmus.application',
                                      compute='_compute_offers',
                                      help="The best-ranked reserve without an offer waiting or accepted.")

    @api.depends('level_ids')
    def _compute_project(self):
        hed = self.env['ems.level']
        for xmlid in HED_LEVELS:
            hed |= self.env.ref(xmlid, raise_if_not_found=False) or hed
        for modality in self:
            # _origin: the levels of a modality being created or edited in a form are new records.
            modality.project = modality.level_ids and ('ka131_hed' if modality.level_ids._origin & hed else 'ka121_vet')

    @api.depends('places', 'call_id.audience', 'call_id.offer_ids.state', 'call_id.application_ids.state',
                 'call_id.application_ids.rank')
    def _compute_offers(self):
        """Issue #685: places still to offer, and to whom EMS proposes offering the next one. A
        staff call offers its places as one pool (the call's own fields), not per modality."""
        for modality in self:
            call = modality.call_id
            is_student = call.audience == 'student'
            modality.free_places = is_student and call._ems_free_places(modality)
            modality.next_reserve_id = is_student and call._ems_next_reserve(modality)

    @api.constrains('level_ids', 'call_id')
    def _check_one_modality_per_level(self):
        for call in self.call_id:
            levels = call.modality_ids.level_ids
            if len(levels) != sum(len(modality.level_ids) for modality in call.modality_ids):
                raise ValidationError(_("A level can only belong to one modality of the call."))

    def _ems_offer_destinations(self):
        """The destinations of the modality shown with a place offer (portal and emails), so the
        student knows what they may choose before accepting. Not personal data: read as sudo, as
        the offer is rendered for the student or by the queue."""
        self.ensure_one()
        return self.sudo().call_id.destination_ids.filtered(lambda destination: destination.modality_id == self)


class EmsErasmusCallProject(models.Model):
    """Issue #772 - the places of a staff call that an Erasmus+ project pays. Staff compete in one
    list for the call's total; the Erasmus team then assigns each selected person's mobility to one
    of these projects."""
    _name = 'ems.erasmus.call.project'
    _description = 'Erasmus+ staff call places per project'
    _order = 'call_id, project_id'
    _sql_constraints = [
        ('call_project_unique', 'unique(call_id, project_id)', "A project is only once in the places of a call."),
        ('places_positive', 'CHECK(places >= 0)', "The places cannot be negative."),
    ]

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', required=True,
                                 ondelete='restrict')
    places = fields.Integer(string="Places")
    assigned_count = fields.Integer(string="Assigned", compute='_compute_assigned_count',
                                    help="Mobilities of the call already assigned to this project (not cancelled).")

    @api.depends('call_id.mobility_ids.project_id', 'call_id.mobility_ids.state')
    def _compute_assigned_count(self):
        groups = self.env['ems.erasmus.mobility'].sudo()._read_group(
            [('call_id', 'in', self.call_id._origin.ids), ('project_id', 'in', self.project_id._origin.ids),
             ('state', '!=', 'cancelled')], ['call_id', 'project_id'], ['__count'])
        counts = {(call.id, project.id): count for call, project, count in groups}
        for line in self:
            line.assigned_count = counts.get((line.call_id._origin.id, line.project_id._origin.id), 0)


class EmsErasmusCallDocument(models.Model):
    """A document the call asks applicants for."""
    _name = 'ems.erasmus.call.document'
    _description = 'Erasmus+ call document'
    _inherit = ['ems.erasmus.call.line']
    _order = 'call_id, sequence, id'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Name", required=True, translate=True)
    description = fields.Text(string="Instructions", translate=True, help="Shown to the applicant next to the upload.")
    requirement = fields.Selection(string="Requirement", required=True, default='required', selection=[
        ('required', "Required"), ('optional', "Optional"), ('minor', "Required for minors"),
        ('curricular', "Required for curricular work placement"), ('short_blended', "Short blended mobilities only"),
        ('fewer_opportunities', "Required if fewer opportunities are declared"),
        ('language_declared', "Required if a language level is declared")],
        help="Required for curricular work placement: when the student's stay is a work placement managed in sBID "
             "(the mobility's Placement type); optional for an extracurricular stay or a recent graduate. Short "
             "blended mobilities only: asked for in a KA131-HED stay of 30 days or fewer, and not shown otherwise. "
             "Required if fewer opportunities are declared: the portal shows it only once the student ticks that "
             "they can prove a situation of fewer opportunities.")
    # The 2026-11-03 review: what the applicant hands in, and a link for its instructions.
    upload_kind = fields.Selection(string="Handed in as", required=True, default='file', selection=[
        ('file', "Files"), ('pdf', "PDF only"), ('link', "A link (e.g. a video on Google Drive)")],
        help="A link: the applicant pastes it on the portal instead of uploading a file.")
    help_url = fields.Char(string="Instructions link",
                           help="Shown with the instructions, e.g. the Europass CV editor.")
    # The 2026-11-04 usage test: uploading a CV twice showed two files with the same name, and
    # nobody knew which one counted. A document handed in as one file counts its newest upload; the
    # earlier ones stay, shown as earlier versions. Some take several (one certificate per language).
    single_file = fields.Boolean(string="One file", default=True,
                                 help="Only the newest file counts: the earlier ones stay as earlier versions and the "
                                      "receipt lists only the newest. Untick it for a document with several files, "
                                      "e.g. one certificate per language.")
    # The 2026-11-04 usage test: a model to download (e.g. the family authorisation of a minor),
    # instead of every family writing its own.
    template_file = fields.Binary(string="Model to download", attachment=True,
                                  help="The applicant downloads it from the portal, fills it in and hands it in.")
    template_filename = fields.Char(string="Model file name")
    confidential = fields.Boolean(string="Confidential",
                                  help="Only the Erasmus team sees these files (e.g. evidence of fewer opportunities).")
    stage = fields.Selection(string="When", required=True, default='application', selection=[
        ('application', "With the application"), ('preparation', "Before leaving"), ('return', "On return")])
    modality_ids = fields.Many2many(string="Only for modalities", comodel_name='ems.erasmus.call.modality',
                                    domain="[('call_id', '=', call_id)]",
                                    help="Mobility documents: empty, every modality.")
    project = fields.Selection(string="Only for project", selection=PROJECTS,
                               help="Mobility documents: only for the modalities of this project (e.g. the Europass "
                                    "mobility document, KA121-VET only). Empty: both projects.")
    sign_participant = fields.Boolean(string="Signed by the participant")
    sign_guardian = fields.Boolean(string="Signed by the legal guardian", help="Only for minors.")
    sign_tutor = fields.Boolean(string="Signed by the centre's tutor",
                                help="The work placement tutor of the centre that appears in sBID.")
    sign_director = fields.Boolean(string="Signed by the Director")
    sign_coordinator = fields.Boolean(string="Signed by the Erasmus coordinator")
    sign_host = fields.Boolean(string="Signed by the host entity")
    signers = fields.Char(string="Signed by", compute='_compute_signers')
    due_basis = fields.Selection(string="Due", selection=[
        ('destination', "After the destination is set"), ('before_start', "Before leaving"),
        ('after_end', "After returning")], help="Mobility documents: what the deadline counts from.")
    due_days = fields.Integer(string="Days", help="Mobility documents: days counted from the Due point.")
    open_days = fields.Integer(string="Opens (days before leaving)",
                               help="Mobility documents before leaving: the participant sees it and can upload it only "
                                    "from this many days before leaving. 0: as soon as the destination is set.")
    handled_by = fields.Selection(string="Handled by", default='participant', required=True, selection=[
        ('participant', "The participant uploads it"), ('team_to_sign', "The team fills it in, the participant signs it"),
        ('team', "The team provides it")],
        help="Mobility documents. Filled in by the team: the Erasmus team uploads it filled in, the participant "
             "downloads it, signs it and uploads it signed, and is not asked for it before. Provided by the team (e.g. "
             "the insurance policy): the team uploads it and the participant only downloads it.")
    file_category = fields.Selection(
        string="Category in the record", selection=PARTICIPANT_CATEGORIES,
        help="Where the document goes in the participant's record and in the exported ZIP. Empty: data and "
             "authorisations (application), before the mobility (before leaving) or after the mobility (on return).")
    panel_visible = fields.Boolean(string="Shown to the panel",
                                   help="Staff call: the panel members see these files when they rate (the mobility "
                                        "plan), and nothing else of the application.")

    def _ems_config_calls(self):
        """Only what is asked for with the application: the mobility documents are prepared later."""
        return self.filtered(lambda document: document.stage == 'application').call_id

    @api.depends('sign_participant', 'sign_guardian', 'sign_director', 'sign_coordinator', 'sign_tutor', 'sign_host')
    def _compute_signers(self):
        """Issue #687: who signs it, outside EMS, before it is uploaded."""
        labels = [('sign_participant', _("participant")), ('sign_guardian', _("legal guardian")),
                  ('sign_director', _("director")), ('sign_coordinator', _("Erasmus coordinator")),
                  ('sign_tutor', _("centre's tutor")), ('sign_host', _("host entity"))]
        for document in self:
            document.signers = ", ".join(label for name, label in labels if document[name])

    def _auto_init(self):
        """A database that still has the SEPIE folder of each document (the dossier before the records,
        never released) gets the record's category from it, before Odoo drops the old column: the health
        card stays with the data and authorisations (and confidential), the tickets during the mobility.
        Nothing to do anywhere else."""
        legacy = column_exists(self.env.cr, self._table, 'sepie_folder')
        result = super()._auto_init()
        if legacy:
            self.env.cr.execute(LEGACY_FOLDER_SQL)
            if self.env.cr.rowcount:
                # Both are stored on the lines: the category, and whether it is confidential (record rules
                # and exports read it there).
                Line = self.env['ems.erasmus.application.document']
                lines = Line.search([])
                for name in ('file_category', 'confidential'):
                    self.env.add_to_compute(Line._fields[name], lines)
        return result

    def unlink(self):
        """Taking a document off a call or a group mobility also removes its empty lines in every
        application and mobility. One somebody already handed in (or the team validated) blocks it
        with a clear message instead of the database error: what is handed in is never deleted."""
        lines = self.env['ems.erasmus.application.document'].sudo().search([('call_document_id', 'in', self.ids)])
        if not self.env.context.get(MODULE_UNINSTALL_FLAG):
            if held := lines._ems_evidence().call_document_id:
                raise UserError(_("These documents can't be removed because someone already handed them in, and "
                                  "what is handed in is always kept: %(documents)s. If one is no longer needed, make "
                                  "it Optional instead.", documents=", ".join(held.mapped('name'))))
            lines.unlink()
        return super().unlink()


class EmsErasmusCallAnnounce(models.TransientModel):
    """The notice of the open call (the issue-#682 review): how many people get it, and when it
    was last sent, before the Erasmus team confirms."""
    _name = 'ems.erasmus.call.announce'
    _description = 'Erasmus+ notice of an open call'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade')
    audience = fields.Selection(string="Applicants", related='call_id.audience')
    recipient_count = fields.Integer(string="People who can apply", compute='_compute_recipients')
    without_email_count = fields.Integer(string="Without a school email address", compute='_compute_recipients',
                                         help="Students who will not get the notice: it goes to the school address only.")
    announce_date = fields.Datetime(string="Notice sent on", related='call_id.announce_date')
    announce_count = fields.Integer(string="Notice sent to", related='call_id.announce_count')
    reminder_days = fields.Integer(string="Reminder (days before closing)", related='call_id.reminder_days')

    @api.depends('call_id')
    def _compute_recipients(self):
        for wizard in self:
            partners = wizard.call_id._ems_eligible_partners() if wizard.call_id else self.env['res.partner']
            wizard.recipient_count = len(partners)
            # Staff get it in their daily summary, which needs no address.
            wizard.without_email_count = 0 if wizard.audience == 'staff' else len(
                partners.filtered(lambda partner: not partner._ems_erasmus_email()))

    def action_send(self):
        self.ensure_one()
        self.call_id._ems_send_announce()
        return {'type': 'ir.actions.act_window_close'}
