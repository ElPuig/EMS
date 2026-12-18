# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date
from odoo.tools.misc import formatLang

from .mobility import OPEN_STATES
from .payee import FIRST_PAYMENT_KINDS
from .staff_backend import staff_wizard


class EmsErasmusMobility(models.Model):
    """Issue #1002 - an individual mobility's path, with the steps mixin of the call's (#1000): six
    blocks as the V13 prototype's (Destinació, Estada, Expedient, Sortida, Seguiment, Tornada), the
    current step with its one button for the Erasmus team, and who else has it when it waits for
    somebody. It replaces the free sentence of issue #787 (`step_note`). See
    docs/en/developers/erasmus/erasmus.md, "The mobility's path"."""
    _name = 'ems.erasmus.mobility'
    _inherit = ['ems.erasmus.mobility', 'ems.erasmus.steps.mixin', 'ems.erasmus.step.source']

    # The staff member's own "What to do now" (staff_next_step, issue #810) already has the label.
    step_text = fields.Char(string="What the step needs")
    # The banner on top of the form (the prototype's "GM · MENOR", the place and the dates).
    path_eyebrow = fields.Char(string="Banner label", compute='_compute_path_banner')
    path_subtitle = fields.Char(string="Banner subtitle", compute='_compute_path_banner')
    # What the participant has to give back: more transferred than the grant leaves them, or what
    # was transferred to a cancelled mobility, minus what they already returned.
    refund_pending = fields.Monetary(string="To give back", compute='_compute_refund_pending', compute_sudo=True,
                                     help="What the participant has to return: more was transferred than what they "
                                          "receive, or the mobility was cancelled after a payment. It goes down with "
                                          "every refund recorded.")
    path_documents_html = fields.Html(string="Documents of the step", compute='_compute_path_documents_html',
                                      sanitize=False)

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
            dates = mobility.date_start and mobility.date_end and "%s – %s" % (
                format_date(self.env, mobility.date_start), format_date(self.env, mobility.date_end))
            mobility.path_eyebrow = eyebrow
            mobility.path_subtitle = " · ".join(filter(None, [place, dates])) or (
                _("Cancelled") if mobility.state == 'cancelled' else _("Destination pending"))

    @api.depends('state', 'grant_net', 'grant_paid', 'recovered_amount')
    def _compute_refund_pending(self):
        for mobility in self:
            owed = mobility.grant_paid - (0.0 if mobility.state == 'cancelled' else mobility.grant_net)
            mobility.refund_pending = max(mobility.currency_id.round(owed - mobility.recovered_amount), 0.0)

    # --- the path -----------------------------------------------------------------------------

    def _ems_steps_now(self):
        return self.env['ems.erasmus.call']._ems_now()

    def _ems_steps_can_act(self):
        return self._ems_can_manage()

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
        mobilities.mapped('document_ids.signature_ids')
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
            steps.append({'key': key, 'block': block, 'label': label, 'text': text,
                          'state': 'skip' if skip else 'done' if done else 'pending',
                          'count': None, 'total': None, 'count_text': count_text, 'deadline': deadline or False,
                          'by': by or False, 'action': action or False, 'optional': False})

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
            deadline=False, by=_("the start of the stay"))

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
        add('eu_survey', 'return', _("EU Survey"), self.eu_survey_state == 'validated',
            _("The participant has answered the EU Survey: check it and validate it.")
            if self.eu_survey_state == 'done' else _("The participant answers the EU Survey (European Commission) "
                                                      "and says so on the portal."),
            deadline=False, by=self.eu_survey_state == 'pending' and _("the participant"),
            action='action_eu_survey_validate')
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

    def _ems_add_document_steps(self, add, block, stage):
        """The documents of `stage`: what the team prepares, what the participant hands in, the
        signatures somebody else gives and the review. None is done while one of its documents is
        still to prepare, hand in, sign or check. The review comes first while there is something to
        review (it is the team's to do now, whatever else is missing), last otherwise."""
        lines = self.document_ids.filtered(lambda line: line.stage == stage and line.is_required)
        if not lines:
            return
        complete = lines.filtered(lambda line: line.file_state == 'complete')
        review = lines.filtered(lambda line: line.todo_state == 'to_review')

        review_step = {
            'key': f'{stage}_review', 'block': block, 'done': complete == lines,
            'label': _("Review the return documents") if stage == 'return' else _("Review the documents"),
            'text': _("Check each document handed in: valid, or send it back with what to correct."),
            'count_text': _("%s to review", len(review)) if review else self._ems_progress(complete, lines),
            'action': 'action_open_review_wizard'}
        if review:
            add(**review_step)
        prepared = lines.filtered(lambda line: line.handled_by != 'participant')
        to_prepare = prepared.filtered(lambda line: line.todo_state == 'waiting_team' or (
            line.handled_by == 'team' and line.todo_state == 'needs_change'))
        add(f'{stage}_team', block, _("Upload the team's documents"), not to_prepare,
            _("Upload the documents the Erasmus team prepares (Record, below): %s.",
              ", ".join(to_prepare.mapped('name'))),
            skip=not prepared, count_text=self._ems_progress(prepared - to_prepare, prepared))
        own = lines.filtered(lambda line: line.handled_by != 'team')
        to_hand_in = own.filtered(lambda line: line.file_state in ('missing', 'needs_change'))
        add(f'{stage}_hand_in', block, _("Documents of the participant"), not to_hand_in,
            _("The participant hands in %s on the portal.", ", ".join(to_hand_in.mapped('name'))),
            skip=not own, count_text=self._ems_progress(own - to_hand_in, own), by=_("the participant"))
        signed = lines.filtered('signature_progress')
        to_sign = signed.filtered(lambda line: line.signatures_missing and line.file_state != 'complete')
        signers = sorted({signer for line in to_sign for signer in line.signatures_missing.split(", ")})
        add(f'{stage}_signatures', block, _("Signatures"), not to_sign,
            _("Waiting for the signatures of %s.", ", ".join(to_sign.mapped('name'))),
            skip=not signed, count_text=self._ems_progress(signed - to_sign, signed), by=", ".join(signers))
        if not review:
            add(**review_step)

    @api.depends_context('uid', 'lang')
    def _compute_path_documents_html(self):
        """The documents of the current step's stage, in the card, with what each is at."""
        for mobility in self:
            key = mobility.step_key or ''
            stage = 'preparation' if key.startswith('preparation_') or key in ('commitment', 'checklist') else \
                'return' if key.startswith('return_') else False
            lines = mobility.document_ids.filtered(lambda line: line.stage == stage and line.is_required) \
                if stage else mobility.document_ids.browse()
            if not lines:
                mobility.path_documents_html = False
                continue
            labels = dict(lines._fields['todo_state']._description_selection(self.env))
            rows = Markup('').join(Markup(
                "<li class='d-flex justify-content-between py-1 border-bottom' data-state='{state}'>"
                "<span>{name}</span><span class='badge align-self-start flex-shrink-0 ms-2 {css}'>{label}</span></li>").format(
                state=line.todo_state, name=line.name, label=labels.get(line.todo_state, ''),
                css='text-bg-success' if line.todo_state == 'complete' else 'text-bg-warning'
                if line.todo_state in ('to_review', 'needs_change') else 'text-bg-light border')
                for line in lines)
            mobility.path_documents_html = Markup("<ul class='list-unstyled mb-0 o_ems_path_documents'>{}</ul>").format(
                rows)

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

    def action_open_recover_turn_wizard(self):
        self.ensure_one()
        self._ems_check_manager()
        if not (self.state == 'choosing' and self.turn_missed and not self.free_choice):
            raise UserError(_("%s has not missed their turn.", self.partner_id.name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.turn.wizard', _("Recover the turn"), mobility_id=self.id)

    def _ems_recover_turn(self, reason):
        """The team gives the turn back to a participant who missed it: they go back to the queue in
        their rank order, and get it now if nobody else holds one."""
        self.ensure_one()
        self._ems_check_manager()
        if not (self.state == 'choosing' and self.turn_missed and not self.free_choice):
            raise UserError(_("%s has not missed their turn.", self.partner_id.name))
        self.sudo().write({'turn_missed': False})
        self.chatter(_("Turn recovered: %s", reason))
        self.call_id._ems_advance_choice()

    def action_open_refund_wizard(self):
        self.ensure_one()
        self._ems_check_manager()
        if not self.refund_pending:
            raise UserError(_("%s has nothing to give back.", self.partner_id.name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.refund.wizard', _("Record a refund"),
                            mobility_id=self.id, amount=self.refund_pending)

    def _ems_record_refund(self, amount):
        self.ensure_one()
        self._ems_check_manager()
        if self.currency_id.compare_amounts(amount, 0) <= 0:
            raise UserError(_("Write the amount the participant gave back."))
        if self.currency_id.compare_amounts(amount, self.refund_pending) > 0:
            raise UserError(_("%(name)s only has %(amount)s to give back.", name=self.partner_id.name,
                              amount=formatLang(self.env, self.refund_pending, currency_obj=self.currency_id)))
        self.sudo().recovered_amount += amount
        self.chatter(_("Refund recorded: %(amount)s. Still to give back: %(left)s.",
                       amount=formatLang(self.env, amount, currency_obj=self.currency_id),
                       left=formatLang(self.env, self.refund_pending, currency_obj=self.currency_id)))

    def action_open_review_wizard(self):
        """The documents handed in, one after the other: valid, send it back, or skip it."""
        self.ensure_one()
        self._ems_check_manager()
        lines = self._ems_lines_to_review()
        if not lines:
            raise UserError(_("No document of %s is waiting for review.", self.partner_id.name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.review.wizard', _("Review the documents"),
                            mobility_id=self.id, line_id=lines[0].id)

    def _ems_lines_to_review(self, after=None):
        """The documents handed in and not checked yet, of the stage on the path now, the ones still
        to sign out (nothing to check until every signature is there). `after`: the ones that come
        after that line (the review's Skip)."""
        self.ensure_one()
        stage = 'return' if self.phase in ('return', 'done') else 'preparation'
        lines = self.document_ids.filtered(lambda line: line.stage == stage and line.todo_state == 'to_review') \
            .sorted(lambda line: (line.sequence, line.id))
        if after:
            lines = lines.filtered(lambda line: (line.sequence, line.id) > (after.sequence, after.id))
        return lines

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
        self._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_mobility_step'),
                                  self.env['ems.erasmus.call']._ems_erasmus_team())

    def _ems_step_owners(self):
        return [self]

    @api.model
    def _cron_mobility_path(self):
        """Issue #1002, hourly with the call's: the Erasmus team's task for each open mobility's
        current step while it is theirs (_ems_sync_step_tasks), done once it is not. Every change
        syncs it at once (ems.erasmus.step.source): this is for what the dates change. A cancelled
        mobility counts while the participant may owe what was transferred."""
        self = self.with_env(self.env['res.company']._ems_centre_env())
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


class EmsErasmusMobilityRefundWizard(models.TransientModel):
    """Issue #1002: what a participant gave back, recorded as it arrives."""
    _name = 'ems.erasmus.mobility.refund.wizard'
    _description = 'Erasmus+ record a refund'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', required=True,
                                  ondelete='cascade')
    partner_id = fields.Many2one(string="Participant", related='mobility_id.partner_id')
    currency_id = fields.Many2one(string="Currency", related='mobility_id.currency_id')
    refund_pending = fields.Monetary(string="To give back", related='mobility_id.refund_pending')
    amount = fields.Monetary(string="Amount given back", required=True)

    def action_confirm(self):
        self.ensure_one()
        self.mobility_id._ems_record_refund(self.amount)
        return {'type': 'ir.actions.act_window_close'}


class EmsErasmusMobilityReviewWizard(models.TransientModel):
    """Issue #1002: the documents handed in, reviewed one after the other, as the prototype's
    "Revisió": valid and the next one, send it back with what to correct, or skip it for now. A new
    file from the participant is a new version: it puts the document back to review and the earlier
    one stops counting (`_ems_add_files`)."""
    _name = 'ems.erasmus.mobility.review.wizard'
    _description = 'Erasmus+ review a mobility\'s documents'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', required=True,
                                  ondelete='cascade')
    line_id = fields.Many2one(string="Document", comodel_name='ems.erasmus.application.document', required=True,
                              ondelete='cascade')
    partner_id = fields.Many2one(string="Participant", related='mobility_id.partner_id')
    description = fields.Text(string="Instructions", related='line_id.description')
    current_attachment_ids = fields.Many2many(string="Files", related='line_id.current_attachment_ids')
    responsible = fields.Selection(string="Who", related='line_id.responsible')
    signature_progress = fields.Char(string="Signatures", related='line_id.signature_progress')
    comment = fields.Char(string="What to correct", help="The participant reads it on the portal.")
    position = fields.Char(string="Document under review", compute='_compute_position')

    @api.depends('line_id')
    def _compute_position(self):
        for wizard in self:
            lines = wizard.mobility_id._ems_lines_to_review()
            wizard.position = _("%(name)s (%(left)s left to review)", name=wizard.line_id.name, left=len(lines))

    def _ems_next(self):
        """The next document to review after this one, or the dialog closes."""
        self.ensure_one()
        lines = self.mobility_id._ems_lines_to_review(after=self.line_id)
        if not lines:
            return {'type': 'ir.actions.act_window_close'}
        return staff_wizard(self.env, self._name, _("Review the documents"), mobility_id=self.mobility_id.id,
                            line_id=lines[0].id)

    def _ems_check(self):
        self.ensure_one()
        self.mobility_id._ems_check_manager()
        if self.line_id.mobility_id != self.mobility_id or self.line_id.file_state != 'to_review':
            raise UserError(_("%s is no longer waiting for review.", self.line_id.name))

    def action_valid_next(self):
        self._ems_check()
        self.line_id.action_mark_valid()
        return self._ems_next()

    def action_correction_next(self):
        self._ems_check()
        comment = (self.comment or '').strip()
        if not comment:
            raise UserError(_("Write what to correct: the participant reads it."))
        self.line_id.write({'review_comment': comment})
        self.line_id.action_mark_needs_change()
        return self._ems_next()

    def action_skip(self):
        self.ensure_one()
        return self._ems_next()
