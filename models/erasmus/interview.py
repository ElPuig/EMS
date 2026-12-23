# -*- coding: utf-8 -*-

from datetime import timedelta

from markupsafe import Markup
from pytz import UTC

from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError

# Issue #970: 0 no answer, 1 low, 3 medium, 5 high.
RUBRIC = [('0', '0'), ('1', '1'), ('3', '3'), ('5', '5')]
GENERAL_CRITERIA = ('motivation', 'maturity', 'difficulties', 'money_management')
ENGLISH_CRITERIA = ('comprehension', 'fluency', 'accuracy')


class EmsErasmusInterview(models.Model):
    """Issue #684 - one evaluator's score of an applicant's interview, with annex 4's rubric.
    The Erasmus team assigns two evaluators per applicant; each one sees only their own
    interviews. The evaluator's workflow is ems.erasmus.evaluation's. See
    docs/en/developers/erasmus/erasmus.md."""
    _name = 'ems.erasmus.interview'
    _description = 'Erasmus+ interview'
    _inherit = ['ems.erasmus.evaluation']
    _order = 'interview_date, partner_id, id'
    _sql_constraints = [
        ('application_evaluator_unique', 'unique(application_id, evaluator_id)',
         "An evaluator scores each interview only once."),
    ]
    _ems_criteria = GENERAL_CRITERIA + ENGLISH_CRITERIA

    evaluator_id = fields.Many2one(required=True)
    modality_name = fields.Char(string="Modality", related='application_id.modality_id.name')
    interview_date = fields.Datetime(string="Interview date", related='application_id.interview_date', store=True)
    interview_place = fields.Char(string="Interview place", related='application_id.interview_place')

    # Issue #970: the evaluators read the same question aloud in every interview (the view shows
    # it above each general criterion, and the English conversation's three questions above that
    # part); the level descriptors are the fields' help, the native "?" tooltip.
    motivation = fields.Selection(string="Motivation", selection=RUBRIC, tracking=True,
                                  help="1: mainly living abroad or leisure, unrelated to the cycle. 3: general "
                                       "training motivation. 5: explains what they want to learn, how it relates "
                                       "to the cycle and their future, and how they expect to grow.")
    maturity = fields.Selection(string="Maturity and autonomy", selection=RUBRIC, tracking=True,
                                help="1: would ignore it or leave. 3: would put up with it or complain, without a "
                                     "plan. 5: would talk to the flatmate calmly, agree on rules and tell the "
                                     "coordination if it does not improve.")
    difficulties = fields.Selection(string="Handling difficulties", selection=RUBRIC, tracking=True,
                                    help="1: would give up or keep quiet. 3: aware of difficulties, vague answers. "
                                         "5: would talk to the company and the Erasmus coordination, look for "
                                         "solutions and not give up.")
    money_management = fields.Selection(string="Money management", selection=RUBRIC, tracking=True,
                                        help="1: no idea of costs. 3: a general idea, with gaps. 5: realistic "
                                             "budget for travel, housing and food, knows how and when the grant "
                                             "is paid.")
    comprehension = fields.Selection(string="Comprehension", selection=RUBRIC, tracking=True,
                                     help="1: does not understand most questions. 3: understands simple questions. "
                                          "5: understands without difficulty, work questions too.")
    fluency = fields.Selection(string="Fluency and interaction", selection=RUBRIC, tracking=True,
                               help="1: single words. 3: a simple conversation with pauses and help. 5: fluent, "
                                    "asks and reacts naturally.")
    accuracy = fields.Selection(string="Accuracy, vocabulary and pronunciation", selection=RUBRIC, tracking=True,
                                help="1: constant errors, hard to understand. 3: errors that do not prevent "
                                     "understanding. 5: few errors, varied and professional vocabulary.")
    general_score = fields.Integer(string="General part (max 20)", compute='_compute_scores', store=True)
    english_score = fields.Integer(string="English part (max 15)", compute='_compute_scores', store=True)

    @api.depends(*GENERAL_CRITERIA, *ENGLISH_CRITERIA)
    def _compute_scores(self):
        for interview in self:
            interview.general_score = sum(int(interview[name] or 0) for name in GENERAL_CRITERIA)
            interview.english_score = sum(int(interview[name] or 0) for name in ENGLISH_CRITERIA)

    def write(self, vals):
        """Issue #1065: the scores are saved one by one as they are tapped, so an evaluator's own
        interview never submitted posts no history message per tap: its submission posts one with
        the seven scores. Anyone else's change, and one after a reopening, is tracked as ever."""
        quiet = self.browse()
        if set(vals) <= set(self._ems_criteria) | {'notes'}:
            quiet = self.filtered(lambda interview: interview.state == 'draft' and not interview.submit_date
                                  and interview.evaluator_id == self.env.user)
        result = True
        if quiet:
            result = super(EmsErasmusInterview, quiet.with_context(mail_notrack=True)).write(vals)
        if self - quiet:
            result = super(EmsErasmusInterview, self - quiet).write(vals)
        return result

    def action_submit(self):
        first = self.filtered(lambda interview: not interview.submit_date)
        scores = {interview: self.env['ems.base'].build_html_list([
            f"{interview._fields[name].get_description(self.env)['string']}: {interview[name]}"
            for name in self._ems_criteria]) for interview in first if all(
                interview[name] for name in self._ems_criteria)}
        for interview, body in scores.items():
            # The text of the tracking message of the state: one message, not two.
            interview._track_set_log_message(body)
        return super().action_submit()

    def _compute_display_name(self):
        for interview in self:
            interview.display_name = f"{interview.partner_id.name} - {interview.evaluator_id.name}"

    def _ems_activity_deadline(self):
        return self.interview_date or super()._ems_activity_deadline()

    def _ems_activity_summary(self):
        """With the time and the place (issue #1043): the daily summary shows this text on the day."""
        summary = self.env['ems.base'].ems_elide(_("Score the Erasmus+ interview of %s", self.partner_id.name))
        if not self.interview_date:
            return summary
        local = self.env['ems.datetime_utils'].utc_datetime_to_local(UTC.localize(self.interview_date))
        details = " - ".join(filter(None, [local.strftime('%H:%M'), self.interview_place]))
        return f"{summary} ({details})"

    def _ems_check_submit_time(self):
        """Issue #969: an interview is submitted once it has started, never before, whoever submits
        it. Not at the end of its day: the rubric is filled in during the interview and sent when it
        ends, with Submit and next for the following one the same morning."""
        call = self.application_id.call_id
        if not self.interview_date:
            raise UserError(_("Set the interview date first: an interview is submitted once it has taken place."))
        if self.interview_date > call._ems_now():
            raise UserError(_("The interview starts on %s: it can be submitted from then on.",
                              call._ems_local_format(self.interview_date)))

    def _ems_pending_available_from(self):
        """"Pendent" (issue #1001): an interview is scored once it starts (#969), so until then its
        task is coming, not to do; without a date yet, it is coming with no date."""
        return {interview.id: interview.interview_date or False for interview in self}

    @api.model
    def _ems_score_texts(self):
        return {'title': _("Interviews to score"), 'link': _("Score it"), 'submitted': _("Interview submitted"),
                'progress': _("%(done)s of %(total)s interviews done")}

    def _ems_score_points(self):
        return _("General %(general)s · English %(english)s", general=self.general_score,
                 english=self.english_score)

    def _ems_score_when(self):
        if not self.interview_date:
            return False
        when = self.env['ems.erasmus.call']._ems_local_format(self.interview_date)
        return " · ".join(filter(None, [when, self.interview_place]))

    @api.model
    def _ems_pending_title(self, count, person=False):
        if not person:
            return _("Score interviews: %s", count)
        if count == 1:
            return _("Waiting for %s: 1 interview", person)
        return _("Waiting for %(person)s: %(count)s interviews", person=person, count=count)

    def action_submit_next(self):
        """Submit and open the next interview this evaluator still has to score."""
        self.ensure_one()
        self.action_submit()
        following = self._ems_own([('state', '=', 'draft'), ('id', '!=', self.id)])[:1]
        if not following:
            return self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_my_interviews')
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': following.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}


class EmsErasmusApplicationGrade(models.Model):
    """Issue #684 - a module used for an application's record average (criterion A), copied
    when the call closed."""
    _name = 'ems.erasmus.application.grade'
    _description = 'Erasmus+ application record module'
    _order = 'application_id, course_name, subject_name'

    application_id = fields.Many2one(string="Application", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='cascade', index=True)
    subject_id = fields.Many2one(string="Module", comodel_name='ems.subject', ondelete='set null')
    subject_name = fields.Char(string="Module name")
    course_name = fields.Char(string="Course")
    grade = fields.Integer(string="Grade")
    hours = fields.Integer(string="Hours")


class EmsErasmusInterviewSchedule(models.TransientModel):
    """The issue-#682 review: the interviews of many admitted applicants at once, in consecutive
    slots of the same place and evaluators, instead of application by application."""
    _name = 'ems.erasmus.interview.schedule'
    _description = 'Erasmus+ interview schedule'

    call_id = fields.Many2one(string="Call", comodel_name='ems.erasmus.call', required=True)
    modality_id = fields.Many2one(string="Modality", comodel_name='ems.erasmus.call.modality',
                                  domain="[('call_id', '=', call_id)]",
                                  help="Empty: the admitted applicants of every modality.")
    line_ids = fields.One2many(
        string="Applicants", comodel_name='ems.erasmus.interview.schedule.line', inverse_name='schedule_id',
        compute='_compute_line_ids', store=True, readonly=False,
        help="In this order (drag the rows to change it). By default, the admitted applicants without an "
             "interview date yet.")
    date_start = fields.Datetime(string="First interview", required=True)
    duration = fields.Integer(string="Minutes per interview", required=True, default=20)
    place = fields.Char(string="Place", required=True)
    evaluator_ids = fields.Many2many(string="Evaluators", comodel_name='res.users',
                                     domain="[('share', '=', False)]",
                                     help="The call's evaluation committee: leave only those who do these slots, usually "
                                          "two. Each one scores every interview of them.")
    send_call = fields.Boolean(string="Send the interview calls", default=True,
                               help="Emails each applicant the date and place (at least 24 hours ahead).")
    deadline_warning = fields.Text(string="Deadline warning", compute='_compute_deadline_warning')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        values.setdefault('call_id', self.env.context.get('active_id'))
        if 'evaluator_ids' in fields_list and values['call_id'] and 'evaluator_ids' not in values:
            committee = self.env['ems.erasmus.call'].browse(values['call_id']).panel_ids.user_id
            values['evaluator_ids'] = [(6, 0, committee.ids)]
        return values

    @api.depends('call_id', 'modality_id')
    def _compute_line_ids(self):
        for wizard in self:
            applications = wizard.call_id.application_ids.filtered(
                lambda application: application.state == 'admitted' and not application.interview_date
                and (not wizard.modality_id or application.modality_id == wizard.modality_id)).sorted(
                lambda application: (application.modality_id.sequence, application.partner_id.name))
            wizard.line_ids = [Command.clear()] + [
                Command.create({'sequence': index, 'application_id': application.id})
                for index, application in enumerate(applications)]

    def _ems_applications_in_order(self):
        """The applicants in the order of the list, the one the slots follow."""
        self.ensure_one()
        return self.line_ids.sorted('sequence').application_id

    @api.depends('call_id.interview_deadline', 'line_ids.sequence', 'line_ids.application_id', 'date_start', 'duration')
    def _compute_deadline_warning(self):
        """Issue #969: the applicants whose slot ends after the call's interview/evaluation
        deadline, since their evaluators could not submit it. A warning, not a block: the team may
        move the deadline afterwards."""
        for wizard in self:
            deadline = wizard.call_id.interview_deadline
            late = []
            if deadline and wizard.date_start and wizard.duration > 0:
                late = [application.partner_id.name for index, application in enumerate(wizard._ems_applications_in_order())
                        if wizard.date_start + timedelta(minutes=(index + 1) * wizard.duration) > deadline]
            wizard.deadline_warning = late and _(
                "These interviews end after the call's interview deadline (%(deadline)s), so their "
                "evaluators could not submit them: %(names)s. Schedule them earlier or move the deadline.",
                deadline=wizard.call_id._ems_local_format(deadline), names=", ".join(late)) or False

    def action_confirm(self):
        self.ensure_one()
        if not self.env['ems.erasmus.application']._ems_can_manage():
            raise UserError(_("Only the Erasmus team schedules the interviews."))
        # Rows rather than a many2many, which reads back in the applications' own order (latest
        # submitted first), so the slots did not follow the team's plan.
        applications = self._ems_applications_in_order()
        if not applications:
            raise UserError(_("There is nobody to schedule."))
        if self.duration <= 0:
            raise UserError(_("Each interview needs some minutes."))
        # One task per interview (each one closes when it is scored), scheduled quietly: each
        # evaluator gets a single notice with the whole list instead of an email per interview.
        Interview = self.env['ems.erasmus.interview'].with_context(mail_activity_quick_update=True)
        created = Interview
        for index, application in enumerate(applications):
            application.write({'interview_date': self.date_start + timedelta(minutes=index * self.duration),
                               'interview_place': self.place})
            missing = self.evaluator_ids - application.interview_ids.evaluator_id
            created |= Interview.create([{'application_id': application.id, 'evaluator_id': user.id}
                                         for user in missing])
        self._ems_notify_evaluators(created)
        close = {'type': 'ir.actions.act_window_close'}
        warning = self.send_call and applications.action_send_interview_call()
        if warning:
            warning['params']['next'] = close
        return warning or close

    def _ems_notify_evaluators(self, interviews):
        """One notice per evaluator with the interviews just assigned (date and time, place and
        applicant, in their language), in their next daily summary (ems.info_notice): not urgent,
        so never an email on the spot. It is sent once; the scoring tasks bring each interview back
        on its day, and the notice says so (issue #1043)."""
        Call = self.env['ems.erasmus.call']
        for evaluator in interviews.evaluator_id:
            own = interviews.filtered(lambda interview: interview.evaluator_id == evaluator).sorted('interview_date')
            env = self.with_context(lang=evaluator.lang or self.env.lang).env
            body = Markup("<p>{}</p>{}").format(
                env._("Erasmus+: you have %(count)s interviews to score in %(call)s. EMS will remind you on the day "
                      "of each interview. Until then, you will find them in Erasmus+ > My participation > "
                      "Interviews to score.", count=len(own), call=self.call_id.name),
                self.env['ems.base'].build_html_list([
                    f"{Call._ems_local_format(interview.interview_date)} - {interview.interview_place} - "
                    f"{interview.partner_id.name}" for interview in own]))
            self.env['ems.info_notice']._ems_queue(evaluator, self.call_id, lambda _user, body=body: body)


class EmsErasmusInterviewScheduleLine(models.TransientModel):
    """One applicant of the interview schedule, at its place in the list."""
    _name = 'ems.erasmus.interview.schedule.line'
    _description = 'Erasmus+ interview schedule applicant'
    _order = 'sequence, id'

    schedule_id = fields.Many2one(string="Interview schedule", comodel_name='ems.erasmus.interview.schedule',
                                  required=True, ondelete='cascade')
    sequence = fields.Integer(string="Sequence", default=10)
    application_id = fields.Many2one(string="Applicant", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='cascade')
    modality_id = fields.Many2one(related='application_id.modality_id')
    interview_date = fields.Datetime(related='application_id.interview_date')
