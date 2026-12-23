# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import formatLang

from .records import check_upload

# Annex 2 of the staff call (criterion 1, the mobility plan; changed 2026-11-13 and 2026-11-18):
# concreteness and relevance, 1, 0.5 or 0 points each, and the activity of proposal A, 0.5 or 0, so
# that job shadowings and teaching assignments weigh more than courses (adriamt, 2026-11-18). The
# panel picks a description, stored as its points, which its label shows (the 2026-11-04 usage test).
CONCRETENESS_RUBRIC = [
    ('1', "1 point: The activity, the entity or course by name, the place and the dates."),
    ('0.5', "0.5 points: The entity or course, or the dates, are missing."),
    ('0', "0 points: A generic activity, without entity or course or dates."),
]
RELEVANCE_RUBRIC = [
    ('1', "1 point: A clear objective, related to the job, the department or the training cycles."),
    ('0.5', "0.5 points: The objective is general."),
    ('0', "0 points: It doesn't say what they want to learn or the relation with the job."),
]
ACTIVITY_RUBRIC = [
    ('0.5', "0.5 points: Proposal A is a job shadowing or a teaching assignment."),
    ('0', "0 points: Proposal A is a course."),
]
PLAN_CRITERIA = ('concreteness', 'relevance', 'activity_kind')
PLAN_MAX_SCORE = 2.5
# Art. 11 of the staff call, criterion 3: points per merit.
MERIT_POINTS = {'project_collaboration': 0.5, 'project_coordination': 1.0}
PROJECT_MERITS = ('project_collaboration', 'project_coordination')


class EmsErasmusCallPanel(models.Model):
    """Issue #686 - a member of the panel that rates the staff's mobility plans, configured per
    call (art. 10 of the staff call)."""
    _name = 'ems.erasmus.call.panel'
    _description = 'Erasmus+ call panel member'
    _order = 'call_id, sequence, id'
    _sql_constraints = [
        ('call_user_unique', 'unique(call_id, user_id)', "A person can only be once in the panel of a call."),
    ]

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True, ondelete='cascade',
                              index=True)
    sequence = fields.Integer(string="Sequence", default=10)
    user_id = fields.Many2one(string="Member", comodel_name='res.users', required=True, ondelete='restrict',
                              domain="[('share', '=', False)]")
    post = fields.Char(string="Post", help="Why they are in the panel, e.g. Director, Head of department.")


class EmsErasmusPlanRating(models.Model):
    """Issue #686 - one panel member's rating of a staff applicant's mobility plan, with annex 2's
    rubric. Every panel member rates every plan; a member who abstains (a candidate in the call,
    or a conflict of interest) does not, and the plan's score is the mean of the others (decided
    with the coordinator 2026-10-22: no substitutes). The evaluator's workflow is
    ems.erasmus.evaluation's. See
    docs/en/developers/erasmus/erasmus.md."""
    _name = 'ems.erasmus.plan_rating'
    _description = 'Erasmus+ mobility plan rating'
    _inherit = ['ems.erasmus.evaluation']
    _order = 'partner_id, panel_member_id, id'
    _sql_constraints = [
        ('application_member_unique', 'unique(application_id, panel_member_id)',
         "Each panel member rates each plan only once."),
    ]
    _ems_criteria = PLAN_CRITERIA

    panel_member_id = fields.Many2one(string="Panel member", comodel_name='res.users', required=True,
                                      ondelete='restrict', index=True)
    abstention_reason = fields.Text(string="Abstention reason", tracking=True,
                                    help="Why the panel member does not rate this plan. The plan's score is the mean "
                                         "of the other members' ratings.")
    concreteness = fields.Selection(string="Concreteness", selection=CONCRETENESS_RUBRIC, tracking=True,
                                    help="Annex 2 of the staff call: 1, 0.5 or 0 points.")
    relevance = fields.Selection(string="Relevance to the job", selection=RELEVANCE_RUBRIC, tracking=True,
                                 help="Annex 2 of the staff call: 1, 0.5 or 0 points.")
    activity_kind = fields.Selection(string="Activity of proposal A", selection=ACTIVITY_RUBRIC, tracking=True,
                                     help="Annex 2 of the staff call: 0.5 points for a job shadowing or a teaching "
                                          "assignment, 0 for a course. Only proposal A counts.")
    score = fields.Float(string="Score (max 2.5)", digits=(3, 1), compute='_compute_score', store=True, aggregator=None)
    # Issue #1065: what the form says, its header and the bar under the rubric.
    header_line = fields.Char(string="Call and progress", compute='_compute_header_line')
    score_summary = fields.Char(string="Points so far", compute='_compute_score_summary')
    # The issue-#682 review: an abstention is not a plan still to rate (it read "To score", 0.0).
    rating_status = fields.Selection(string="Status", compute='_compute_rating_status', store=True, selection=[
        ('draft', "To score"), ('submitted', "Submitted"), ('abstention', "Abstention")])
    # The list's row per applicant (issue #781). The mean is the application's plan score: averaging
    # the rows would count an abstention and a rating still to come as a 0.
    rated_count = fields.Integer(string="Rated", compute='_compute_rating_status', store=True)
    plan_mean = fields.Float(string="Mean", related='application_id.plan_score', store=True, aggregator='max')
    # Issue #697: the mobility plan (annex 1) as the applicant wrote it in the form, the only part of
    # the application the panel sees.
    # Both proposals, A (main) and B (backup), are rated together with one score.
    rating_deadline = fields.Datetime(string="Rate before", related='application_id.call_id.interview_deadline')
    plan_proposal_a = fields.Text(string="Proposal A", related='application_id.proposal_a')
    plan_proposal_b = fields.Text(string="Proposal B (backup)", related='application_id.proposal_b')
    plan_attachment_ids = fields.Many2many(string="Files for the panel", comodel_name='ir.attachment',
                                           compute='_compute_plan_attachment_ids', compute_sudo=True,
                                           help="The files of the documents the call shows to the panel, if any.")

    @api.depends(*PLAN_CRITERIA)
    def _compute_score(self):
        for rating in self:
            rating.score = sum(float(rating[name] or 0) for name in PLAN_CRITERIA)

    @api.depends('state', 'abstention_reason', *PLAN_CRITERIA)
    def _compute_score_summary(self):
        for rating in self:
            left = sum(not rating[name] for name in PLAN_CRITERIA)
            points = {'score': rating._ems_short_points(rating.score), 'max': rating._ems_short_points(PLAN_MAX_SCORE)}
            if rating.abstention_reason:
                summary = _("Abstention: this member does not rate this plan.")
            elif left == len(PLAN_CRITERIA):
                summary = _("Three answers left")  # not "0 points": a 0 is an answer
            elif left == 1:
                summary = _("%(score)s of %(max)s points. 1 answer left.", **points)
            elif left:
                summary = _("%(score)s of %(max)s points. %(left)s answers left.", left=left, **points)
            elif rating.state == 'submitted':
                summary = _("%(score)s of %(max)s points. Submitted.", **points)
            else:
                summary = _("%(score)s of %(max)s points", **points)
            rating.score_summary = summary

    @api.depends('state', 'evaluator_id', 'panel_member_id')
    @api.depends_context('uid', 'lang')
    def _compute_header_line(self):
        mine = self._ems_own().sudo().grouped(lambda rating: rating.application_id.call_id)
        for rating in self:
            if rating.evaluator_id == self.env.user:
                ratings = mine.get(rating.sudo().application_id.call_id, self.browse())
                words = self._ems_score_texts()['progress'] % {
                    'done': len(ratings.filtered(lambda own: own.state == 'submitted')), 'total': len(ratings)}
            else:
                words = _("Panel member: %s", rating.panel_member_id.name)
            rating.header_line = f"{rating.call_name}. {words}"

    def _ems_short_points(self, value):
        """2 or 2.5, never 2.0, with the reader's decimal mark."""
        return formatLang(self.env, value, digits=0 if value == int(value) else 1)

    @api.depends('state', 'abstention_reason')
    def _compute_rating_status(self):
        for rating in self:
            rating.rating_status = 'abstention' if rating.abstention_reason else rating.state
            rating.rated_count = int(rating.rating_status == 'submitted')

    @api.depends('application_id.document_ids.attachment_ids')
    def _compute_plan_attachment_ids(self):
        for rating in self:
            rating.plan_attachment_ids = rating.application_id.document_ids.filtered(
                'call_document_id.panel_visible').attachment_ids

    @api.constrains('evaluator_id', 'panel_member_id', 'abstention_reason')
    def _check_evaluator(self):
        for rating in self:
            if rating.evaluator_id not in (rating.panel_member_id, self.env['res.users']):
                raise ValidationError(_("Only the panel member rates their plans."))
            if rating.evaluator_id and rating.evaluator_id.partner_id in rating.application_id.call_id \
                    ._ems_candidate_partners():
                raise ValidationError(_("%s is a candidate in this call and cannot rate.", rating.evaluator_id.name))

    def write(self, vals):
        """An abstention (team only, see ems.erasmus.evaluation.write) leaves the rating without
        evaluator; withdrawing it gives it back to the panel member."""
        if 'abstention_reason' not in vals:
            return super().write(vals)
        reason = (vals['abstention_reason'] or '').strip()
        result = True
        for member, ratings in self.grouped('panel_member_id').items():
            result &= super(EmsErasmusPlanRating, ratings).write({**vals, 'evaluator_id': not reason and member.id})
        return result

    def _compute_display_name(self):
        for rating in self:
            rating.display_name = f"{rating.partner_id.name} - {rating.panel_member_id.name}"

    def _ems_activity_summary(self):
        return self.env['ems.base'].ems_elide(_("Rate the Erasmus+ mobility plan of %s", self.partner_id.name))

    @api.model
    def _ems_score_texts(self):
        return {'title': _("Plans to rate"), 'link': _("Rate it"), 'submitted': _("Rating submitted"),
                'progress': _("%(done)s of %(total)s done")}

    def _ems_score_points(self):
        return _("%s points", self._ems_points_text(self.score))

    @api.model
    def _ems_pending_title(self, count, person=False):
        if not person:
            return _("Rate mobility plans: %s", count)
        if count == 1:
            return _("Waiting for %s: 1 plan", person)
        return _("Waiting for %(person)s: %(count)s plans", person=person, count=count)

    def action_submit_next(self):
        """Submit and open the next plan this member still has to rate (each one rates 10 to 30)."""
        self.ensure_one()
        self.action_submit()
        following = self._ems_own([('state', '=', 'draft'), ('id', '!=', self.id)])[:1]
        if not following:
            action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_my_plan_ratings')
            return {**action, 'target': 'main'}
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': following.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}


class EmsErasmusApplicationMerit(models.Model):
    """Issue #686 - a merit of a staff applicant, recorded by the Erasmus team (art. 11 of the staff
    call): a collaboration in a centre project (0.5) or its coordination (1), criterion 3, max 2.
    Issue #1003: with the title of the project, needed to mark the merits as reviewed, and the
    document that proves it."""
    _name = 'ems.erasmus.application.merit'
    _description = 'Erasmus+ staff merit'
    _order = 'application_id, kind, id'

    application_id = fields.Many2one(string="Application", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='cascade', index=True)
    kind = fields.Selection(string="Kind", required=True, selection=[
        ('project_collaboration', "Collaboration in a centre project (0.5)"),
        ('project_coordination', "Coordination of a centre project (1)")])
    name = fields.Char(string="Title", help="Which project, improvement team or commission, and in which course. "
                                            "Needed to mark the merits as reviewed.")
    description = fields.Char(string="Notes", help="Anything else that explains it.")
    document = fields.Binary(string="Document", attachment=True,
                             help="What proves it, e.g. the minutes of the commission or its certificate.")
    document_filename = fields.Char(string="Document name")
    points = fields.Float(string="Points", digits=(3, 1), compute='_compute_points')

    @api.depends('kind')
    def _compute_points(self):
        for merit in self:
            merit.points = MERIT_POINTS.get(merit.kind, 0.0)

    @api.constrains('name', 'application_id')
    def _check_titled_once_reviewed(self):
        self.filtered(lambda merit: merit.application_id.merits_checked)._ems_check_titled()

    def _ems_check_titled(self):
        if untitled := self.filtered(lambda merit: not (merit.name or '').strip()):
            raise ValidationError(_("Give every merit a title before marking the merits as reviewed: %s.",
                                    ", ".join(untitled.application_id.partner_id.mapped('name'))))

    @api.constrains('document_filename')
    def _check_document_kind(self):
        for merit in self.filtered('document_filename'):
            check_upload(merit.document_filename)
