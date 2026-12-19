# -*- coding: utf-8 -*-
"""Issue #1002 - what the paths of an individual mobility (mobility_path.py) and of a group mobility
(group_path.py) share: the steps of their documents, reviewing them one after the other, and what a
participant has to give back. See docs/en/developers/erasmus/erasmus.md, "The mobility's path"."""

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from .staff_backend import staff_wizard


class EmsErasmusPathDocuments(models.AbstractModel):
    """The documents of a path: what the team prepares, what the participants hand in, the signatures
    and the review."""
    _name = 'ems.erasmus.path.documents'
    _description = 'Erasmus+ documents on a path'

    # --- to implement -------------------------------------------------------------------------

    def _ems_path_lines(self):
        """The document lines on this path."""
        raise NotImplementedError()

    def _ems_path_stage(self):
        """The stage whose documents are checked now: 'preparation' or 'return'."""
        raise NotImplementedError()

    def _ems_check_reviewer(self):
        """Raise for whoever does not check this path's documents."""
        raise NotImplementedError()

    def _ems_review_link(self):
        """The review dialog's field pointing at this record."""
        raise NotImplementedError()

    def _ems_hand_in_step(self, lines, names):
        """What the step of the documents handed in says, with the pending `lines` and their `names`."""
        raise NotImplementedError()

    # --- shared -------------------------------------------------------------------------------

    def _ems_add_document_steps(self, add, block, stage):
        """The documents of `stage`: what the team prepares, what the participants hand in, the
        signatures somebody else gives and the review. None is done while one of its documents is
        still to prepare, hand in, sign or check. The review comes first while there is something to
        review (it is the team's to do now, whatever else is missing), last otherwise."""
        def names(records):
            return ", ".join(dict.fromkeys(records.mapped('name')))

        lines = self._ems_path_lines().filtered(lambda line: line.stage == stage and line.is_required)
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
            _("Upload the documents the Erasmus team prepares (Record, below): %s.", names(to_prepare)),
            skip=not prepared, count_text=self._ems_progress(prepared - to_prepare, prepared))
        own = lines.filtered(lambda line: line.handled_by != 'team')
        to_hand_in = own.filtered(lambda line: line.file_state in ('missing', 'needs_change'))
        add(f'{stage}_hand_in', block, done=not to_hand_in, skip=not own,
            count_text=self._ems_progress(own - to_hand_in, own), **self._ems_hand_in_step(to_hand_in, names(to_hand_in)))
        signed = lines.filtered('signature_progress')
        to_sign = signed.filtered(lambda line: line.signatures_missing and line.file_state != 'complete')
        signers = sorted({signer for line in to_sign for signer in line.signatures_missing.split(", ")})
        add(f'{stage}_signatures', block, _("Signatures"), not to_sign,
            _("Waiting for the signatures of %s.", names(to_sign)),
            skip=not signed, count_text=self._ems_progress(signed - to_sign, signed), by=", ".join(signers))
        if not review:
            add(**review_step)

    @api.model
    def _ems_prefetch_documents(self, lines):
        """What the document steps read of every line, in one go: each path reads only its own lines,
        so a list of mobilities would fetch their files and signatures mobility by mobility."""
        lines.mapped('file_state')
        lines.mapped('signatures_missing')

    @api.model
    def _ems_render_rows(self, rows):
        """The lines under the current step, [(name, label, css of its badge, state or False)]."""
        if not rows:
            return False
        return Markup("<ul class='list-unstyled mb-0 o_ems_path_documents'>{}</ul>").format(
            Markup('').join(Markup(
                "<li class='d-flex justify-content-between py-1 border-bottom'{state}><span>{name}</span>"
                "<span class='badge align-self-start flex-shrink-0 ms-2 {css}'>{label}</span></li>").format(
                name=name, label=label, css=css,
                state=Markup(" data-state='{}'").format(state) if state else '') for name, label, css, state in rows))

    def action_open_review_wizard(self):
        """The documents handed in, one after the other: valid, send it back, or skip it."""
        self.ensure_one()
        self._ems_check_reviewer()
        lines = self._ems_lines_to_review()
        if not lines:
            raise UserError(_("No document of %s is waiting for review.", self.display_name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.review.wizard', _("Review the documents"),
                            line_id=lines[0].id, **self._ems_review_link())

    def _ems_lines_to_review(self, after=None):
        """The documents handed in and not checked yet, of the stage on the path now, the ones still
        to sign out (nothing to check until every signature is there). `after`: the ones that come
        after that line (the review's Skip)."""
        self.ensure_one()
        stage = self._ems_path_stage()
        lines = self._ems_path_lines().filtered(lambda line: line.stage == stage and line.todo_state == 'to_review') \
            .sorted(self._ems_review_key)
        if after:
            lines = lines.filtered(lambda line: self._ems_review_key(line) > self._ems_review_key(after))
        return lines

    @api.model
    def _ems_review_key(self, line):
        return line.sequence, line.id


class EmsErasmusRefund(models.AbstractModel):
    """What a participant has to give back of what was transferred to them, recorded as it arrives:
    an individual mobility's participant or a group mobility's. The amounts returned are the model's
    own `recovered_amount`."""
    _name = 'ems.erasmus.refund'
    _description = 'Erasmus+ refund of a participant'

    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency', compute='_compute_currency_id')
    refund_pending = fields.Monetary(string="To give back", compute='_compute_refund_pending', compute_sudo=True,
                                     help="What the participant has to return: more was transferred than what they "
                                          "receive, or they leave after a payment. It goes down with every refund "
                                          "recorded.")

    def _compute_currency_id(self):
        self.currency_id = self.env.company.currency_id

    def _ems_refund_depends(self):
        return ['recovered_amount']

    def _ems_refund_owed(self):
        """What was transferred in excess, before what they already returned."""
        raise NotImplementedError()

    def _ems_refund_link(self):
        """The refund dialog's field pointing at this record."""
        raise NotImplementedError()

    def _ems_check_refund_role(self):
        """Raise for whoever does not record a refund."""
        raise NotImplementedError()

    @api.depends(lambda self: self._ems_refund_depends())
    def _compute_refund_pending(self):
        for payee in self:
            payee.refund_pending = max(self.env.company.currency_id.round(payee._ems_refund_owed() - payee.recovered_amount), 0.0)

    def action_open_refund_wizard(self):
        self.ensure_one()
        self._ems_check_refund_role()
        if not self.refund_pending:
            raise UserError(_("%s has nothing to give back.", self.partner_id.name))
        return staff_wizard(self.env, 'ems.erasmus.mobility.refund.wizard', _("Record a refund"),
                            amount=self.refund_pending, **self._ems_refund_link())

    def _ems_record_refund(self, amount):
        self.ensure_one()
        self._ems_check_refund_role()
        if self.currency_id.compare_amounts(amount, 0) <= 0:
            raise UserError(_("Write the amount the participant gave back."))
        if self.currency_id.compare_amounts(amount, self.refund_pending) > 0:
            raise UserError(_("%(name)s only has %(amount)s to give back.", name=self.partner_id.name,
                              amount=formatLang(self.env, self.refund_pending, currency_obj=self.currency_id)))
        self.sudo().recovered_amount += amount
        self.sudo().chatter(_("Refund recorded: %(amount)s. Still to give back: %(left)s.",
                              amount=formatLang(self.env, amount, currency_obj=self.currency_id),
                              left=formatLang(self.env, self.refund_pending, currency_obj=self.currency_id)))


class EmsErasmusMobilityRefundWizard(models.TransientModel):
    """Issue #1002: what a participant gave back, recorded as it arrives: of an individual mobility, or
    one of a group's who left after being paid."""
    _name = 'ems.erasmus.mobility.refund.wizard'
    _description = 'Erasmus+ record a refund'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', ondelete='cascade')
    group_participant_id = fields.Many2one(string="Participant of the group", ondelete='cascade',
                                           comodel_name='ems.erasmus.group.participant')
    owing_participant_ids = fields.Many2many(
        string="Participants who owe", comodel_name='ems.erasmus.group.participant', compute='_compute_payee',
        help="The participants of the group who still have something to give back.")
    partner_id = fields.Many2one(string="Participant", comodel_name='res.partner', compute='_compute_payee')
    currency_id = fields.Many2one(string="Currency", comodel_name='res.currency', compute='_compute_payee')
    refund_pending = fields.Monetary(string="To give back", compute='_compute_payee')
    amount = fields.Monetary(string="Amount given back", required=True)

    def _ems_payee(self):
        return self.mobility_id or self.group_participant_id

    @api.depends('mobility_id', 'group_participant_id')
    def _compute_payee(self):
        for wizard in self:
            payee = wizard._ems_payee()
            wizard.owing_participant_ids = wizard.group_participant_id.group_mobility_id.participant_ids.filtered(
                'refund_pending')
            wizard.partner_id = payee.partner_id
            wizard.currency_id = payee.currency_id or self.env.company.currency_id
            wizard.refund_pending = payee.refund_pending

    @api.onchange('group_participant_id')
    def _onchange_group_participant_id(self):
        if self.group_participant_id:
            self.amount = self.refund_pending

    def action_confirm(self):
        self.ensure_one()
        payee = self._ems_payee()
        if not payee:
            raise UserError(_("Say who gives it back first."))
        payee._ems_record_refund(self.amount)
        return {'type': 'ir.actions.act_window_close'}


class EmsErasmusMobilityReviewWizard(models.TransientModel):
    """Issue #1002: the documents handed in, reviewed one after the other, as the prototype's
    "Revisió": valid and the next one, send it back with what to correct, or skip it for now. A new
    file from the participant is a new version: it puts the document back to review and the earlier
    one stops counting (`_ems_add_files`). For an individual mobility, or a group one with the
    documents it shares and every participant's."""
    _name = 'ems.erasmus.mobility.review.wizard'
    _description = 'Erasmus+ review a mobility\'s documents'

    mobility_id = fields.Many2one(string="Mobility", comodel_name='ems.erasmus.mobility', ondelete='cascade')
    group_mobility_id = fields.Many2one(string="Group mobility", comodel_name='ems.erasmus.group.mobility',
                                        ondelete='cascade')
    line_id = fields.Many2one(string="Document", comodel_name='ems.erasmus.application.document', required=True,
                              ondelete='cascade')
    partner_id = fields.Many2one(string="Participant", comodel_name='res.partner', compute='_compute_partner_id')
    description = fields.Text(string="Instructions", related='line_id.description')
    current_attachment_ids = fields.Many2many(string="Files", related='line_id.current_attachment_ids')
    responsible = fields.Selection(string="Who", related='line_id.responsible')
    signature_progress = fields.Char(string="Signatures", related='line_id.signature_progress')
    comment = fields.Char(string="What to correct", help="The participant reads it on the portal.")
    position = fields.Char(string="Document under review", compute='_compute_position')

    def _ems_owner(self):
        return self.mobility_id or self.group_mobility_id

    @api.depends('line_id')
    def _compute_partner_id(self):
        for wizard in self:
            wizard.partner_id = wizard.mobility_id.partner_id or wizard.line_id.group_participant_id.partner_id

    @api.depends('line_id')
    def _compute_position(self):
        for wizard in self:
            lines = wizard._ems_owner()._ems_lines_to_review()
            wizard.position = _("%(name)s (%(left)s left to review)", name=wizard.line_id.name, left=len(lines))

    def _ems_next(self):
        """The next document to review after this one, or the dialog closes."""
        self.ensure_one()
        owner = self._ems_owner()
        lines = owner._ems_lines_to_review(after=self.line_id)
        if not lines:
            return {'type': 'ir.actions.act_window_close'}
        return staff_wizard(self.env, self._name, _("Review the documents"), line_id=lines[0].id,
                            **owner._ems_review_link())

    def _ems_check(self):
        self.ensure_one()
        owner = self._ems_owner()
        owner._ems_check_reviewer()
        if self.line_id not in owner._ems_path_lines() or self.line_id.file_state != 'to_review':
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
