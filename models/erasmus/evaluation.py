# -*- coding: utf-8 -*-

from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.osv import expression
from odoo.tools.misc import formatLang

from .workflow import check_kept, check_workflow_create, check_workflow_write


class EmsErasmusEvaluation(models.AbstractModel):
    """Issue #686 - what an interview (students, #684) and a mobility plan rating (staff) share:
    one evaluator scores a rubric (`_ems_criteria`), submits it, and can reopen it until the
    call's review deadline or the provisional resolution; afterwards only the Erasmus team
    reopens it, with a rectification note. Whoever has one assigned is in
    ems.group_erasmus_evaluator (an interview) or ems.group_erasmus_panel (a plan rating)."""
    _name = 'ems.erasmus.evaluation'
    _description = 'Erasmus+ evaluation'
    _inherit = ['ems.base']

    # The rubric fields, required to submit, and what an evaluator may write besides them.
    _ems_criteria = ()
    _ems_evaluator_extra_fields = {'notes'}

    application_id = fields.Many2one(string="Application", comodel_name='ems.erasmus.application', required=True,
                                     ondelete='cascade', index=True)
    evaluator_id = fields.Many2one(string="Evaluator", comodel_name='res.users', ondelete='restrict',
                                   index=True, tracking=True, domain="[('share', '=', False)]")
    partner_id = fields.Many2one(string="Applicant", related='application_id.partner_id', store=True)
    call_name = fields.Char(string="Call", related='application_id.call_id.name')
    state = fields.Selection(string="State", required=True, default='draft', tracking=True, copy=False,
                             selection=[('draft', "To score"), ('submitted', "Submitted")])
    submit_date = fields.Datetime(string="Submitted on", readonly=True, copy=False)
    is_locked = fields.Boolean(string="Locked", compute='_compute_is_locked', compute_sudo=True,
                               help="The call's review deadline has passed, or the provisional resolution is "
                                    "published: only the Erasmus team can reopen it, with a rectification note.")
    notes = fields.Text(string="Evaluator's notes")
    rectification_note = fields.Text(string="Rectification note",
                                     help="Why the Erasmus team reopens the evaluation after the review deadline.")

    @api.depends('application_id.call_id.interview_deadline', 'application_id.call_id.resolution_ids.state')
    def _compute_is_locked(self):
        """Locked at the review deadline, or when the provisional resolution is published if that
        comes first (issue #685)."""
        for evaluation in self:
            call = evaluation.application_id.call_id
            deadline = call.interview_deadline
            evaluation.is_locked = (bool(deadline) and deadline <= call._ems_now()) or bool(
                call.resolution_ids.filtered(lambda resolution: resolution.state == 'published'
                                             and resolution.kind != 'admission'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self._ems_can_manage():
            raise AccessError(_("Only the Erasmus team assigns evaluations."))
        check_workflow_create(self, vals_list)
        evaluations = super().create(vals_list)
        for evaluation in evaluations.filtered('evaluator_id'):
            evaluation._ems_schedule_activity()
        evaluations.evaluator_id._ems_sync_erasmus_evaluator_group()
        return evaluations

    def write(self, vals):
        check_workflow_write(self, vals)
        if not self.env.su and not self._ems_can_manage():
            if set(vals) - set(self._ems_criteria) - self._ems_evaluator_extra_fields:
                raise AccessError(_("An evaluator only scores the rubric of their evaluations."))
            for evaluation in self:
                evaluation._ems_check_evaluator_can_change()
        if set(vals) & set(self._ems_criteria) and self.filtered(lambda evaluation: evaluation.state == 'submitted'):
            raise UserError(_("Reopen the evaluation before changing its scores."))
        previous_evaluators = self.evaluator_id if 'evaluator_id' in vals else self.env['res.users']
        result = super().write(vals)
        if 'evaluator_id' in vals:
            self.activity_ids.sudo().unlink()
            for evaluation in self.filtered(lambda evaluation: evaluation.evaluator_id and evaluation.state == 'draft'):
                evaluation._ems_schedule_activity()
            (previous_evaluators | self.evaluator_id)._ems_sync_erasmus_evaluator_group()
        return result

    def unlink(self):
        """A submitted evaluation is part of the selection (audit R-10): reopen it to change it, never
        delete it. One still to score is deleted, e.g. assigned by mistake."""
        check_kept(self, self.filtered(lambda evaluation: evaluation.state == 'submitted'))
        evaluators = self.evaluator_id
        result = super().unlink()
        evaluators._ems_sync_erasmus_evaluator_group()
        return result

    def action_submit(self):
        for evaluation in self:
            evaluation._ems_check_evaluator_can_change()
            if evaluation.state == 'submitted':
                raise UserError(_("The evaluation is already submitted."))
            if not evaluation.evaluator_id:
                raise UserError(_("Assign who evaluates first."))
            missing = [evaluation._fields[name].string for name in self._ems_criteria if not evaluation[name]]
            if missing:
                raise UserError(_("Score every criterion first: %s", ", ".join(missing)))
            evaluation._ems_check_submit_time()
        self.sudo().write({'state': 'submitted', 'submit_date': fields.Datetime.now()})
        self.sudo().activity_feedback(['mail.mail_activity_data_todo'])

    def action_reopen(self):
        """The evaluator reopens their own evaluation until the review deadline; afterwards only
        the Erasmus team can, writing why (a rectification)."""
        for evaluation in self:
            if evaluation.state != 'submitted':
                raise UserError(_("The evaluation is not submitted."))
            if not evaluation.is_locked:
                evaluation._ems_check_evaluator_can_change()
                continue
            if not self._ems_can_manage():
                raise UserError(_("The review deadline has passed: only the Erasmus team can reopen it."))
            if not (evaluation.rectification_note or '').strip():
                raise UserError(_("Write the rectification note before reopening after the review deadline."))
            evaluation.chatter(_("Reopened after the review deadline: %s", evaluation.rectification_note))
        self.sudo().write({'state': 'draft', 'rectification_note': False})

    def _ems_check_evaluator_can_change(self):
        """An evaluator changes only their own evaluation, before the review deadline; the
        Erasmus team any of them."""
        self.ensure_one()
        if self.env.su or self._ems_can_manage():
            return
        if self.evaluator_id != self.env.user:
            raise AccessError(_("This evaluation is assigned to someone else."))
        if self.is_locked:
            raise UserError(_("The review deadline has passed: the evaluation can no longer be changed."))

    def _ems_check_submit_time(self):
        """Hook: raise if it is too early to submit this evaluation."""

    def _ems_schedule_activity(self):
        self.ensure_one()
        self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=self.evaluator_id.id, **self._ems_activity_values())

    def _ems_activity_values(self):
        """The due date and text of the evaluator's task, in the evaluator's language."""
        self.ensure_one()
        evaluation = self.with_context(lang=self.evaluator_id.lang or self.env.lang)
        return {'date_deadline': evaluation._ems_activity_date(), 'summary': evaluation._ems_activity_summary(),
                'ems_undated': not evaluation._ems_activity_deadline()}

    def _ems_refresh_activities(self):
        """The open tasks of these evaluations follow a change of date or place. Only the ones EMS
        scheduled (`automated`): a task someone added by hand keeps its own date and text."""
        for evaluation in self.sudo():
            activities = evaluation.activity_ids.filtered('automated')
            if activities:
                activities.write(evaluation._ems_activity_values())

    def _ems_activity_date(self):
        """The due date of the evaluator's task: the day of the deadline in the company's timezone."""
        self.ensure_one()
        utils = self.env['ems.datetime_utils']
        deadline = self._ems_activity_deadline()
        return utils.utc_datetime_to_local(UTC.localize(deadline)).date() if deadline else utils.get_local_today()

    def _ems_activity_deadline(self):
        return self.application_id.call_id.interview_deadline

    def _ems_activity_summary(self):
        raise NotImplementedError()

    @api.model
    def _ems_pending_title(self, count, person=False):
        """"Pendent" (issue #1054): the name of the row with `count` evaluations left in a call, one's
        own or, with `person`, those of whoever the team waits for."""
        raise NotImplementedError()

    @api.model
    def _ems_own(self, domain=()):
        """The user's own evaluations, in the model's order."""
        return self.search(expression.AND([[('evaluator_id', '=', self.env.uid)], list(domain)]))

    def _ems_can_submit_now(self):
        """Whether the evaluator can submit it today: not locked, and not too early."""
        self.ensure_one()
        if self.is_locked and not self.sudo(False)._ems_can_manage():
            return False
        try:
            self._ems_check_submit_time()
        except UserError:
            return False
        return True

    @api.model
    def ems_score_board(self, domain=()):
        """Issue #1065: the evaluator's own list, per call: what is done, what comes next and each line.
        `domain` (the search bar) only narrows the lines, never the progress. Only one's own
        evaluations, searched with one's own rights; sudo reads their call's name and deadline."""
        own = self._ems_own()
        shown = set(self._ems_own(domain).ids) if domain else set(own.ids)
        own = own.sudo()
        texts = self._ems_score_texts()
        utils = self.env['ems.datetime_utils']
        now = self.env['ems.erasmus.call'].sudo()._ems_now()
        by_call = own.grouped(lambda evaluation: evaluation.application_id.call_id)

        def order(item):
            call, evaluations = item
            done = all(evaluation.state == 'submitted' for evaluation in evaluations)
            stamp = call.interview_deadline.timestamp() if call.interview_deadline else float('inf')
            # Calls with something left first, the nearest deadline on top; then the latest finished.
            return (done, -stamp if done else stamp, call.id)

        calls, next_id, pending, open_call = [], False, False, False
        for call, evaluations in sorted(by_call.items(), key=order):
            done, lines, offered = 0, [], False
            for evaluation in evaluations:
                submitted = evaluation.state == 'submitted'
                done += submitted
                ready = not submitted and evaluation._ems_can_submit_now()
                if ready and not next_id:
                    next_id, offered = evaluation.id, True
                if evaluation.id not in shown:
                    continue
                if submitted:
                    status, link, points = texts['submitted'], False, evaluation._ems_score_points()
                else:
                    points = False
                    status = False if ready else (
                        _("Deadline passed") if evaluation.is_locked else _("Not started yet"))
                    link = ready and texts['link']
                lines.append({'id': evaluation.id, 'name': evaluation.partner_id.name,
                              'when': evaluation._ems_score_when(), 'status': status, 'link': link,
                              'points': points})
            total = len(evaluations)
            pending = pending or done < total
            deadline = call.interview_deadline
            open_call = open_call or not deadline or deadline > now
            subtitle = call.name
            if deadline:
                local = utils.utc_datetime_to_local(UTC.localize(deadline))
                subtitle = _("%(call)s. Until %(date)s at %(time)s.", call=call.name,
                             date=local.strftime('%d/%m/%Y'), time=local.strftime('%H:%M'))
            segments = False
            if total <= 20:
                current = ['next'] if offered else []
                segments = ['done'] * done + current + ['rest'] * (total - done - len(current))
            calls.append({'id': call.id, 'subtitle': subtitle, 'segments': segments,
                          'percent': round(100 * done / total), 'lines': lines,
                          'progress': texts['progress'] % {'done': done, 'total': total}})
        return {
            'title': texts['title'], 'calls': calls, 'next_id': next_id, 'ids': own.ids,
            'button': bool(next_id) and _("Continue with the next one"),
            'all_done': bool(own) and not pending and _("All done"),
            'note': open_call and bool(own) and _("You can change a submitted evaluation until the deadline."),
        }

    @api.model
    def _ems_score_texts(self):
        """The words of the evaluator's list: title, progress (with %(done)s and %(total)s), link and
        the status of a submitted line."""
        raise NotImplementedError()

    def _ems_score_points(self):
        """One's own points, as the list says them."""
        raise NotImplementedError()

    def _ems_score_when(self):
        """When and where it takes place, if it does."""
        return False

    def _ems_points_text(self, value):
        return formatLang(self.env, value, digits=1)

    def _ems_can_manage(self):
        return self.env['ems.erasmus.application']._ems_can_manage()


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _ems_sync_erasmus_evaluator_group(self):
        """*Erasmus+ > My evaluations* is for whoever has an interview to score (issue #684), and
        *Erasmus+ > My plan ratings* for whoever has a staff mobility plan to rate (issue #686): two
        groups, so nobody sees an entry with nothing in it."""
        for model, xmlid in (('ems.erasmus.interview', 'ems.group_erasmus_evaluator'),
                             ('ems.erasmus.plan_rating', 'ems.group_erasmus_panel')):
            group = self.env.ref(xmlid)
            assigned = self.env[model].sudo().search([('evaluator_id', 'in', self.ids)]).evaluator_id
            (self & (assigned - group.users)).sudo().write({'groups_id': [(4, group.id)]})
            ((self - assigned) & group.users).sudo().write({'groups_id': [(3, group.id)]})
