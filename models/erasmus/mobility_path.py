# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date
from odoo.tools.misc import formatLang

from .mobility import OPEN_STATES
from .payee import FIRST_PAYMENT_KINDS
from .workflow import staff_wizard


class EmsErasmusMobility(models.Model):
    """Issue #1002 - an individual mobility's path, with the steps mixin of the call's (#1000): six
    blocks as the V13 prototype's (Destinació, Estada, Expedient, Sortida, Seguiment, Tornada), the
    current step with its one button for the Erasmus team, and who else has it when it waits for
    somebody. It replaces the free sentence of issue #787 (`step_note`). See
    docs/en/developers/erasmus/erasmus.md, "The mobility's path"."""
    _name = 'ems.erasmus.mobility'
    _inherit = ['ems.erasmus.mobility', 'ems.erasmus.steps.mixin', 'ems.erasmus.step.source',
                'ems.erasmus.path.documents', 'ems.erasmus.refund']

    _ems_steps_manual_page = 'mobility-preparation'

    # The staff member's own "What to do now" (staff_next_step, issue #810) already has the label.
    step_text = fields.Char(string="What the step needs")
    # The banner on top of the form (the prototype's "GM · MENOR", the place and the dates).
    # As superuser: the Secretary reads the banner, not the application it takes the level from.
    path_eyebrow = fields.Char(string="Banner label", compute='_compute_path_banner', compute_sudo=True)
    path_subtitle = fields.Char(string="Banner subtitle", compute='_compute_path_banner', compute_sudo=True)
    path_documents_html = fields.Html(string="Documents of the step", compute='_compute_path_documents_html',
                                      sanitize=False)
    # Issue #1065: a staff activity as whoever validates it sees it (only them: `decision_due`).
    decision_due = fields.Boolean(string="Waiting for your validation", compute='_compute_decision')
    decision_subtitle = fields.Char(string="Proposal to validate", compute='_compute_decision')
    decision_text = fields.Char(string="What validating it does", compute='_compute_decision')
    proposal_where = fields.Char(string="Where", compute='_compute_decision')
    proposal_when = fields.Char(string="When", compute='_compute_decision')

    @api.depends('audience', 'level_id', 'application_id.is_minor', 'city', 'country_id', 'date_start', 'date_end',
                 'state')
    def _compute_path_banner(self):
        for mobility in self:
            if mobility.audience == 'staff':
                eyebrow = _("Staff")
            else:
                eyebrow = mobility.level_id.acronym or mobility.modality_id.name or _("Students")
                if mobility.application_id.is_minor:
                    eyebrow = _("%s · Minor", eyebrow)
            place = " · ".join(filter(None, [mobility.city, mobility.country_id.name]))
            dates = mobility._ems_date_range(mobility.date_start, mobility.date_end)
            mobility.path_eyebrow = eyebrow
            mobility.path_subtitle = " · ".join(filter(None, [place, dates])) or (
                _("Cancelled") if mobility.state == 'cancelled' else _("Destination pending"))

    @api.depends_context('uid')
    @api.depends('can_validate', 'audience', 'state', 'proposal_state', 'proposal_date', 'proposal_host', 'proposal_city',
                 'proposal_country_id', 'proposal_date_start', 'proposal_date_end', 'leave_declaration', 'path_subtitle')
    def _compute_decision(self):
        to_local = self.env['ems.datetime_utils'].utc_datetime_to_local
        for mobility in self:
            start, end, sent = mobility.proposal_date_start, mobility.proposal_date_end, mobility.proposal_date
            mobility.decision_due = (mobility.audience == 'staff' and mobility.proposal_state == 'pending'
                                     and mobility.state in OPEN_STATES and mobility.can_validate)
            mobility.decision_subtitle = _("Mobility proposal, sent on %s", format_date(self.env, to_local(sent))) if sent \
                else _("Mobility proposal")
            if mobility.state == 'preparing':
                # A change of a validated activity: it stays as it was until decided.
                mobility.decision_text = _("They have changed it. Until you decide, what was validated stays: %s.",
                                           mobility.path_subtitle)
            else:
                mobility.decision_text = mobility.leave_declaration and _(
                    "If you validate it, EMS requests their absence for these days.")
            place = _("%(city)s (%(country)s)", city=mobility.proposal_city, country=mobility.proposal_country_id.name) \
                if mobility.proposal_city and mobility.proposal_country_id \
                else mobility.proposal_city or mobility.proposal_country_id.name
            mobility.proposal_where = ", ".join(filter(None, (mobility.proposal_host, place)))
            days = start and end and (end - start).days + 1
            mobility.proposal_when = days and ", ".join(
                (mobility._ems_date_range(start, end), _("1 day") if days == 1 else _("%s days", days)))

    @api.depends('state')
    def _compute_card_group(self):
        for record in self:
            record.card_group = 'finished' if record.state in ('done', 'cancelled') else 'active'

    # --- the path -----------------------------------------------------------------------------

    def _ems_steps_now(self):
        return self.env['ems.erasmus.call']._ems_now()

    def _ems_steps_can_act(self):
        return self._ems_can_manage()

    def _ems_step_turn(self, step):
        # The Direction validates a proposal without being in the team: `by` is off for whoever can.
        if step and step['key'] == 'direction' and step['state'] != 'blocked':
            return ('late' if step['state'] == 'late' else 'mine'), _("Your turn")
        return super()._ems_step_turn(step)

    def _ems_step_blocks(self):
        # "Mobility stay" and "Return home": the plain "Stay" and "Return" are buttons elsewhere ("Queda't").
        # A cancelled mobility never comes back: what is left of its last block is the refund.
        cancelled = len(self) == 1 and self.state == 'cancelled'
        return [('destination', _("Destination")), ('stay', _("Mobility stay")), ('record', _("Record")),
                ('departure', _("Departure")), ('followup', _("Follow-up")),
                ('return', _("Refund") if cancelled else _("Return home"))]

    def _ems_steps_by_record(self):
        # Read as superuser: the payments, signatures and surveys are the team's and the Secretary's,
        # and the path is only counts and names whoever reads the mobility may see.
        mobilities = self.sudo()
        self._ems_prefetch_documents(mobilities.document_ids)
        mobilities.mapped('payment_ids')
        mobilities.mapped('satisfaction_ids')
        # Whether the reader validates a proposal is theirs, not the superuser's: the superuser (who
        # syncs the team's tasks) may validate anything, and the Direction's step looked the team's.
        return {mobility: mobility.sudo()._ems_mobility_steps(not self.env.su and mobility.can_validate)
                for mobility in self}

    def _ems_mobility_steps(self, can_validate):
        """The steps of this mobility, in the order of its process (see the developer doc).
        `can_validate`: whether the reader decides on its proposal."""
        self.ensure_one()
        staff, state, phase = self.audience == 'staff', self.state, self.phase
        cancelled, decided = state == 'cancelled', state != 'choosing'
        steps = []

        def add(key, block, label, done, text, skip=False, count_text=None, deadline=False, by=False, action=False):
            # A cancelled mobility keeps only what it did before leaving (the stay, agreed or not,
            # never took place as planned), and the refund it may owe.
            if cancelled and key != 'refund':
                skip = skip or not done or block in ('stay', 'followup', 'return')
            steps.append(self._ems_step(key, block, label, done, text, skip=skip, count_text=count_text,
                                        deadline=deadline, by=by, action=action))

        # Destination.
        pending_proposal = self.proposal_state == 'pending'
        if staff:
            add('propose', 'destination', _("Activity proposal"), decided or pending_proposal,
                _("The staff member proposes the activity, its host entity and its exact dates from their mobility, "
                  "with the responsible declaration.") if self.proposal_state != 'rejected' else
                _("The Direction did not validate the activity: the staff member proposes another one."),
                by=_("the participant"))
            add('direction', 'destination', _("Direction's validation"), decided and not pending_proposal,
                _("The Direction validates the activity and its dates, or rejects it with a reason."),
                by=not can_validate and _("the Direction"), action='action_validate_proposal')
        else:
            turn = {'by': _("the participant")}
            if self.turn_deadline:
                turn['text'] = _("It is their turn to choose the destination on the portal.")
                turn['deadline'] = self.turn_deadline
            elif self.free_choice:
                turn['text'] = _("Everybody else has chosen: they choose among the destinations left, with no "
                                 "deadline.")
            elif self.turn_missed:
                turn = {'text': _("They did not choose in their turn. Recover it with a reason and they get it back in "
                                  "their rank order; otherwise they choose among what is left once the others have "
                                  "chosen."), 'action': 'action_open_recover_turn_wizard'}
            elif not self.call_id.choice_open:
                turn = {'text': _("The destination choice is not open yet: the call opens it once the places are "
                                  "accepted."), 'by': _("the call's destination choice")}
            else:
                turn['text'] = _("They choose on the portal when their turn comes, in their rank order.")
            label = _("Recover the turn") if self.turn_missed and not self.free_choice and not decided \
                else _("Choose the destination")
            add('turn', 'destination', label, decided, skip=pending_proposal, **turn)
            add('proposal', 'destination', _("Validate the own destination"),
                decided and self.proposal_state == 'validated',
                _("The participant proposes their own destination with the host entity's commitment: validate it, "
                  "or reject it with a reason and they go back to the centre's destinations."),
                skip=not pending_proposal and self.proposal_state != 'validated', action='action_validate_proposal')

        # Stay: where, when and on which project, and the grant.
        host_done = bool(self.host_partner_id and self.date_start and self.date_end and self.project_id)
        add('host', 'stay', _("Confirm the host entity"), decided and host_done,
            _("Check the host entity, its contact person, the dates and the project that pays the place."),
            action='action_ems_confirm_host')
        add('grant', 'stay', _("Record the grant"), decided and bool(self.grant_amount),
            _("Copy the grant from the Beneficiary Module; the services the centre pays are taken off it."),
            action='action_ems_confirm_grant')

        # Record: what has to be in it before leaving.
        self._ems_add_document_steps(add, 'record', 'preparation')
        if self.commitment_pending or self.commitment_guardian_pending or self.commitment_signed_date:
            add('commitment', 'record', _("Commitment letter"),
                not self.commitment_pending and not self.commitment_guardian_pending,
                _("The commitment letter is signed on the portal."),
                by=_("the participant") if self.commitment_pending else _("the family"))
        self._ems_add_checklist_step(add, 'record', 'preparation', _("Checklist before leaving"))

        # Departure.
        payments = self.payment_ids
        first = payments.filtered(lambda payment: payment.kind in FIRST_PAYMENT_KINDS)
        add('prefinancing', 'departure', _("Request the advance"), bool(first) or not self.grant_net,
            _("Request the advance (the percentage before leaving of what the participant receives): the Secretary "
              "transfers it."), skip=not self.grant_net and not first, action='action_request_prefinancing')
        add('transfer', 'departure', _("Transfer of the advance"), bool(first) and all(
            payment.state != 'to_pay' for payment in first), _("The Secretary transfers the advance."),
            skip=not first and not self.grant_net, by=_("the Secretary"))
        add('leave', 'departure', _("Ready to leave"), phase in ('stay', 'return', 'done'),
            _("Everything is ready: the stay starts on %s.", format_date(self.env, self.date_start))
            if self.date_start else _("Everything is ready."),
            by=_("the start of the stay"))

        # Follow-up during the stay.
        weeks = self._ems_self_assessment_weeks() if not staff else []
        add('stay', 'followup', _("Follow the stay"), phase in ('return', 'done'),
            _("The participant answers a self-assessment every week on the portal; read them as they arrive "
              "(Record, Self-assessment).") if weeks else _("The stay is going on until its last day."),
            count_text=weeks and _("%(done)s of %(total)s weeks", done=len(self.self_assessment_ids),
                                   total=len(weeks)),
            by=_("the end of the stay"))

        # Return.
        self._ems_add_document_steps(add, 'return', 'return')
        self._ems_add_checklist_step(add, 'return', 'return', _("Checklist on return"))
        add('eu_survey', 'return', _("Validate the EU Survey") if self.eu_survey_state == 'done' else _("EU Survey"),
            self.eu_survey_state == 'validated',
            _("The participant has answered the EU Survey: check it and validate it.")
            if self.eu_survey_state == 'done' else _("The participant answers the EU Survey (European Commission) "
                                                      "and says so on the portal."),
            deadline=self._ems_end_of_day(self.eu_survey_deadline),
            by=self.eu_survey_state == 'pending' and _("the participant"), action='action_eu_survey_validate')
        add('satisfaction', 'return', _("Satisfaction survey"),
            self.satisfaction_state in ('answered', 'not_answered'),
            _("The participant answers the centre's satisfaction survey, a different one from the EU Survey."),
            by=_("the participant"))
        refund = self.refund_pending
        if refund or self.recovered_amount:
            add('refund', 'return', _("Refund"), not refund,
                _("The participant has to give back %s: record each refund as it arrives.",
                  formatLang(self.env, refund, currency_obj=self.currency_id)),
                count_text=refund and _("%s pending", formatLang(self.env, refund, currency_obj=self.currency_id)),
                action='action_open_refund_wizard')
        add('final_payment', 'return', _("Request the final payment"),
            bool(payments.filtered(lambda payment: payment.kind == 'final')) or (
                bool(first) and self.currency_id.compare_amounts(
                    self.grant_net - sum(payments.mapped('amount')), 0) <= 0),
            _("Request the rest of what the participant receives: the Secretary transfers it."),
            skip=not self.grant_net or (self.prefinancing_percent >= 100 and bool(first)),
            action='action_request_final_payment')
        final = payments.filtered(lambda payment: payment.kind == 'final')
        add('final_transfer', 'return', _("Transfer of the final payment"),
            bool(final) and all(payment.state != 'to_pay' for payment in final),
            _("The Secretary transfers the final payment."), skip=not final, by=_("the Secretary"))
        add('close', 'return', _("Close the mobility"), state == 'done',
            _("Check the summary and close the mobility: it stays as a record."), action='action_close')
        return steps

    def _ems_add_checklist_step(self, add, block, stage, label):
        """The checklist's required steps of `stage`, which closing the mobility waits for."""
        tasks = self.task_ids.filtered(lambda task: task.stage == stage and task.is_required)
        if tasks:
            done = tasks.filtered('done')
            add('checklist' if stage == 'preparation' else f'{stage}_checklist', block, label, done == tasks,
                _("Tick the steps of the checklist as they are done (Record, below)."),
                count_text=self._ems_progress(done, tasks))

    @api.depends_context('uid', 'lang')
    def _compute_path_documents_html(self):
        """The documents of the current step's stage, in the card, with what each is at."""
        for mobility in self:
            key = mobility.step_key or ''
            stage = 'preparation' if key.startswith('preparation_') or key in ('commitment', 'checklist') else \
                'return' if key.startswith('return_') else False
            lines = mobility.document_ids.filtered(lambda line: line.stage == stage and line.is_required) \
                if stage else mobility.document_ids.browse()
            labels = dict(lines._fields['todo_state']._description_selection(self.env))
            mobility.path_documents_html = mobility._ems_render_rows([(
                line.name, labels.get(line.todo_state, ''), 'text-bg-success' if line.todo_state == 'complete'
                else 'text-bg-warning' if line.todo_state in ('to_review', 'needs_change') else 'text-bg-light border',
                line.todo_state) for line in lines])

    # --- the steps' buttons -------------------------------------------------------------------

    def _ems_check_open(self):
        for mobility in self:
            if mobility.state not in OPEN_STATES:
                raise UserError(_("The mobility of %s is no longer open.", mobility.partner_id.name))

    def action_ems_confirm_host(self):
        """The host step's button: the card shows the fields, saving the form saves them; this says
        what is still missing."""
        self._ems_check_manager()
        self._ems_check_open()
        for mobility in self:
            missing = [label for field, label in (
                ('host_partner_id', _("the host entity")), ('date_start', _("the start")),
                ('date_end', _("the end")), ('project_id', _("the project"))) if not mobility[field]]
            if missing:
                raise UserError(_("Fill in %s first.", ", ".join(missing)))
            if mobility.date_end < mobility.date_start:
                raise UserError(_("The end date cannot be before the start date."))
            mobility.chatter(_("Host entity confirmed: %(host)s, %(start)s - %(end)s.",
                               host=mobility.host_partner_id.name, start=format_date(self.env, mobility.date_start),
                               end=format_date(self.env, mobility.date_end)))

    def action_ems_confirm_grant(self):
        self._ems_check_manager()
        self._ems_check_open()
        for mobility in self:
            if not mobility.grant_amount:
                raise UserError(_("Write the grant of %s first.", mobility.partner_id.name))
            if mobility.currency_id.compare_amounts(mobility.grant_net, 0) < 0:
                raise UserError(_("The services the centre pays are more than the grant of %s: check the amounts.",
                                  mobility.partner_id.name))

    def _ems_check_turn_missed(self):
        if not (self.state == 'choosing' and self.turn_missed and not self.free_choice):
            raise UserError(_("%s has not missed their turn.", self.partner_id.name))

    def action_open_recover_turn_wizard(self):
        self.ensure_one()
        self._ems_check_manager()
        self._ems_check_turn_missed()
        return staff_wizard(self.env, 'ems.erasmus.mobility.turn.wizard', _("Recover the turn"), mobility_id=self.id)

    def _ems_recover_turn(self, reason):
        """The team gives the turn back to a participant who missed it: they go back to the queue in
        their rank order, and get it now if nobody else holds one."""
        self.ensure_one()
        self._ems_check_manager()
        self._ems_check_turn_missed()
        self.sudo().write({'turn_missed': False})
        self.chatter(_("Turn recovered: %s", reason))
        self.call_id._ems_advance_choice()

    # --- shared with a group mobility's path (path_shared.py) ----------------------------------

    def _ems_path_lines(self):
        return self.document_ids

    def _ems_path_stage(self):
        return 'return' if self.phase in ('return', 'done') else 'preparation'

    def _ems_check_reviewer(self):
        self._ems_check_manager()

    def _ems_review_link(self):
        return {'mobility_id': self.id}

    def _ems_hand_in_step(self, lines, names):
        return {'label': _("Documents of the participant"), 'by': _("the participant"),
                'text': _("The participant hands in %s on the portal.", names)}

    def _ems_refund_depends(self):
        return super()._ems_refund_depends() + ['state', 'grant_net', 'grant_paid']

    def _ems_refund_owed(self):
        """More transferred than what the grant leaves them, or what was transferred to a cancelled
        mobility."""
        return self.grant_paid - (0.0 if self.state == 'cancelled' else self.grant_net)

    def _ems_refund_link(self):
        return {'mobility_id': self.id}

    def _ems_check_refund_role(self):
        self._ems_check_manager()

    # --- the team's tasks ---------------------------------------------------------------------

    def _ems_step_activities(self, key):
        """EMS already asks for these: the Direction (or the team, for a student's own destination)
        to validate a proposal, the team to validate the EU Survey, the Secretary to transfer, and
        a staff member to hand in what is missing. Only EMS's own to-dos (`automated`)."""
        activities = super()._ems_step_activities(key)
        mobility = self.sudo()
        if key in ('transfer', 'final_transfer'):
            return mobility.payment_ids.filtered(lambda payment: payment.state == 'to_pay').activity_ids
        xmlid = {'direction': 'mail.mail_activity_data_todo', 'proposal': 'mail.mail_activity_data_todo',
                 'eu_survey': 'mail.mail_activity_data_todo', 'preparation_hand_in': 'ems.mail_activity_erasmus_documents',
                 'return_hand_in': 'ems.mail_activity_erasmus_documents',
                 'commitment': 'ems.mail_activity_erasmus_documents'}.get(key)
        if not xmlid:
            return activities
        activity_type = self.env.ref(xmlid)
        return mobility.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type
                                              and activity.automated)

    def _ems_sync_path_tasks(self):
        super()._ems_sync_path_tasks()
        self._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_mobility_step'))

    def _ems_step_owners(self):
        return [self]

    @api.model
    def _cron_mobility_path(self):
        """Issue #1002, hourly with the call's: the Erasmus team's task for each open mobility's
        current step while it is theirs (_ems_sync_step_tasks), done once it is not. Every change
        syncs it at once (ems.erasmus.step.source): this is for what the dates change. A cancelled
        mobility counts while the participant may owe what was transferred."""
        activity_type = self.env.ref('ems.mail_activity_erasmus_mobility_step')
        self.sudo().search([
            '|', '|', ('state', 'in', OPEN_STATES), '&', ('state', '=', 'cancelled'), ('payment_ids.state', '=', 'paid'),
            ('activity_ids.activity_type_id', '=', activity_type.id)])._ems_sync_path_tasks()

    def action_close(self):
        for mobility in self:
            if mobility.refund_pending:
                raise UserError(_("%(name)s still has %(amount)s to give back: record the refund first.",
                                  name=mobility.partner_id.name,
                                  amount=formatLang(self.env, mobility.refund_pending, currency_obj=mobility.currency_id)))
        return super().action_close()


class EmsErasmusMobilityTurnWizard(models.TransientModel):
    """Issue #1002: the team gives a missed turn back, saying why."""
    _name = 'ems.erasmus.mobility.turn.wizard'
    _description = 'Erasmus+ recover a missed turn'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', required=True,
                                  ondelete='cascade')
    partner_id = fields.Many2one(string="Participant", related='mobility_id.partner_id')
    reason = fields.Text(string="Reason", required=True,
                         help="Why they get the turn back (e.g. they were ill). It stays in the mobility's history.")

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or '').strip()
        if not reason:
            raise UserError(_("Write the reason first."))
        self.mobility_id._ems_recover_turn(reason)
        return {'type': 'ir.actions.act_window_close'}
