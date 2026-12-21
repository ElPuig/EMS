# -*- coding: utf-8 -*-
"""Issue #1017 - a project's path, from its grant to its closure, and the closed agreement: archived,
read-only and ready for an audit. See docs/en/developers/erasmus/economy.md, "The project's path"."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date
from odoo.tools.misc import formatLang

from .economy import ECONOMY_READERS, _check_manager
from .workflow import check_workflow_create, check_workflow_write, staff_wizard

CLOSED_STATES = ('done', 'cancelled')
# The category each of the path's documents goes in, inside the project's ZIP.
DOCUMENT_CATEGORIES = {'agreement': '03_Economia', 'interim_report': '05_Informe_final_i_auditoria',
                       'final_report': '05_Informe_final_i_auditoria'}
# What may still change on a closed project: keeping its papers for an audit.
CLOSED_PROJECT_FIELDS = {'retention_hold', 'retention_note', 'retention_notice_date'}
# What of a mobility counts in its project's economy.
MOBILITY_FIELDS = {'project_id', 'grant_amount', 'recovered_amount', 'support_type', 'date_start', 'date_end', 'state'}


class EmsErasmusProject(models.Model):
    """Issue #1017 - a project's path, with the steps mixin of the call's (#1000) and the mobilities'
    (#1002): what is still pending of the grant, the payments, the improvement, the balance, the
    reports and the closure. It names people and documents, never amounts: the Head of Studies reads
    the project but not its economy."""
    _name = 'ems.erasmus.project'
    _inherit = ['ems.erasmus.project', 'ems.erasmus.steps.mixin', 'ems.erasmus.step.source']

    _ems_steps_manual_page = 'economy'

    closed_date = fields.Date(string="Closed on", readonly=True, copy=False, tracking=True)
    closed_by_id = fields.Many2one(string="Closed by", comodel_name='res.users', readonly=True, copy=False)
    path_eyebrow = fields.Char(string="Banner label", compute='_compute_path_banner')
    path_subtitle = fields.Char(string="Banner subtitle", compute='_compute_path_banner')
    path_rows_html = fields.Html(string="What the step asks for", compute='_compute_path_rows_html', sanitize=False,
                                 groups=ECONOMY_READERS)

    @api.depends('kind', 'name', 'date_start', 'date_end', 'closed_date')
    def _compute_path_banner(self):
        kinds = dict(self._fields['kind']._description_selection(self.env))
        for project in self:
            dates = project.date_start and project.date_end and "%s – %s" % (
                format_date(self.env, project.date_start), format_date(self.env, project.date_end))
            closed = project.closed_date and _("Closed on %s", format_date(self.env, project.closed_date))
            project.path_eyebrow = kinds.get(project.kind)
            project.path_subtitle = " · ".join(filter(None, [project.name, dates, closed]))

    @api.depends('active', 'closed_date')
    def _compute_card_group(self):
        for record in self:
            record.card_group = 'finished' if record.closed_date or not record.active else 'active'

    @api.depends_context('uid', 'lang')
    def _compute_path_rows_html(self):
        """The amounts of the current step, in its card: the invoices to review, what has to come back
        (until it reaches 0) or what the Secretary has to transfer."""
        for project in self:
            records = {
                'invoices': lambda: [(project.sudo()._ems_invoices().filtered(
                    lambda invoice: invoice.state == 'to_review'), 'amount')],
                'refunds': lambda: [(records, 'to_reconcile_amount' if records._name == 'ems.erasmus.expense'
                                     else 'refund_pending') for records in project.sudo()._ems_refunds_pending()],
                'transfers': lambda: [(records, 'amount') for records in project.sudo()._ems_transfers()[1]],
            }.get(project.step_key, list)()
            project.path_rows_html = self.env['ems.erasmus.path.documents']._ems_render_rows([
                (record.display_name, formatLang(self.env, record[field], currency_obj=project.currency_id),
                 'text-bg-light border', False) for group, field in records for record in group])

    # --- the path -----------------------------------------------------------------------------

    def _ems_steps_can_act(self):
        return self.env['ems.erasmus.application']._ems_can_manage()

    def _ems_step_blocks(self):
        return [('grant', _("Subsidy")), ('payments', _("Payments")), ('improvement', _("Improvement")),
                ('balance', _("Balance")), ('report', _("Reports")), ('closure', _("Closure"))]

    def _ems_steps_by_record(self):
        # As superuser: counts and names only, of records some of the readers do not open.
        low = dict(self.env['ems.erasmus.satisfaction'].sudo()._read_group(
            [('project_id', 'in', self.ids), ('is_low', '=', True)], ['project_id'], ['id:recordset']))
        none = self.env['ems.erasmus.satisfaction']
        return {project: project.sudo()._ems_project_steps(low.get(project, none)) for project in self}

    def _ems_refunds_pending(self):
        """What somebody still has to settle: expenses paid above their corrected amount and
        participants who have to give something back."""
        self.ensure_one()
        return [records for records in (
            self.expense_ids.filtered('to_reconcile_amount'), self.mobility_ids.filtered('refund_pending'),
            self.group_mobility_ids.participant_ids.filtered('refund_pending')) if records]

    def _ems_transfers(self):
        """What the Secretary pays of the project: (its records, the ones requested and not paid)."""
        self.ensure_one()
        records = [self.payment_ids, self._ems_invoices(), self.expense_ids, self.partner_payment_ids]
        return records, [group.filtered(lambda record: record.state == 'to_pay') for group in records]

    def _ems_typed_documents(self, document_type):
        return self.document_ids.filtered(lambda document: document.document_type == document_type
                                          and document.attachment_ids)

    def _ems_project_steps(self, low_scores):
        """The steps of this project, in the order of its process. `low_scores`: its low satisfaction
        surveys."""
        self.ensure_one()
        steps = []

        def add(*args, optional=False, **kwargs):
            steps.append({**self._ems_step(*args, **kwargs), 'optional': optional})

        add('grant', 'grant', _("Write the grant awarded"), self.budget > 0,
            _("Copy the grant of the agreement: every figure of the project starts from it."),
            action='action_ems_confirm_budget')
        add('agreement', 'grant', _("Add the grant agreement"), bool(self._ems_typed_documents('agreement')),
            _("Add the agreement signed with SEPIE: it is the first document an audit asks for."),
            action='action_add_agreement')

        invoices = self._ems_invoices()
        to_review = invoices.filtered(lambda invoice: invoice.state == 'to_review')
        add('invoices', 'payments', _("Review the invoices"), not to_review,
            _("Check %s and request the payment: the Secretary pays it.", ", ".join(to_review.mapped('name'))),
            skip=not invoices, count_text=to_review and _("%s to review", len(to_review)) or None,
            action='action_review_invoices')
        owed = self._ems_refunds_pending()
        settled = self.expense_ids.reconciliation_ids or any(
            records.filtered('recovered_amount') for records in (self.mobility_ids, self.group_mobility_ids.participant_ids))
        add('refunds', 'payments', _("Settle what has to come back"), not owed,
            _("Record what each one gives back, or accept the difference of an expense: %s.", ", ".join(
                name for records in owed for name in (
                    records.mapped('name') if records._name == 'ems.erasmus.expense' else records.partner_id.mapped('name')))),
            skip=not owed and not settled, count_text=owed and _("%s pending", sum(map(len, owed))) or None,
            action='action_settle_refund')
        records, requested = self._ems_transfers()
        count = sum(map(len, requested))
        add('transfers', 'payments', _("The Secretary pays"), not count,
            _("The Secretary transfers the payments requested."), skip=not any(records),
            count_text=count and _("%s to transfer", count) or None, by=_("the Secretary"))
        mobilities, groups = self.mobility_ids, self.group_mobility_ids
        still_open = [group.filtered(lambda mobility: mobility.state not in CLOSED_STATES) for group in (mobilities, groups)]
        total = len(mobilities) + len(groups)
        over = self.date_end and self.date_end < self.env['ems.datetime_utils'].get_local_today()
        back = not any(still_open) and bool(total or over)
        # `role`: each open mobility has its own row in "Pendent" already (pending._ems_waiting_steps).
        add('mobilities', 'payments', _("Close the mobilities"), back,
            _("The mobilities of the project are under way: each one is closed from its own path."),
            count_text=total and _("%(count)s of %(total)s", count=total - sum(map(len, still_open)), total=total) or None,
            by=_("the mobilities still open"), role='mobilities')

        to_improve = low_scores.filtered(lambda survey: not survey.improvement_action_id)
        add('improvement', 'improvement', _("Act on the low scores"), not to_improve,
            _("A survey scored 6 or lower asks for an improvement action: create it from the survey."),
            skip=not low_scores, parallel=True, action='action_open_low_surveys',
            count_text=low_scores and self._ems_progress(low_scores - to_improve, low_scores) or None)

        add('balance', 'balance', _("Record the balance"), bool(self.final_payment_date),
            _("When SEPIE pays the balance (or asks for part of the grant back), record it here with the final grant."),
            by=_("SEPIE"))
        add('interim_report', 'report', _("Interim report"), bool(self._ems_typed_documents('interim_report')),
            _("Only when SEPIE asks for it."), optional=True, action='action_add_interim_report')
        # SEPIE pays the balance after reading the report: it is done while the balance is awaited.
        add('final_report', 'report', _("Add the final report"), bool(self._ems_typed_documents('final_report')),
            _("Add the final report sent to SEPIE."), parallel=back, action='action_add_final_report')
        add('close', 'closure', _("Close the project"), bool(self.closed_date),
            _("Everything is done: closing archives the project, read-only and ready for an audit."),
            action='action_close')
        if self.closed_date:
            # Its support is still spent (issue #1048): an expense to transfer does not open its path again.
            for step in steps:
                if step['state'] == 'pending' and not step['optional']:
                    step.update(state='done', count_text=None)
        return steps

    # --- the steps' buttons -------------------------------------------------------------------

    def _ems_check_team(self):
        self.ensure_one()
        _check_manager(self.env)

    def action_ems_confirm_budget(self):
        """The grant step's button: the card shows the field, saving the form saves it."""
        self._ems_check_team()
        if self.budget <= 0:
            raise UserError(_("Write the grant awarded first."))

    def _ems_open_document(self, document_type):
        """The dialog of the path's document: the one already there without its file, or a new one."""
        self._ems_check_team()
        types = dict(self.document_ids._fields['document_type']._description_selection(self.env))
        pending = self.document_ids.filtered(lambda document: document.document_type == document_type)[:1]
        action = staff_wizard(
            self.env, 'ems.erasmus.project.document', types[document_type], project_id=self.id, name=types[document_type],
            document_type=document_type, category=DOCUMENT_CATEGORIES[document_type])
        return {**action, 'res_id': pending.id, 'views': [(self.env.ref('ems.view_erasmus_project_document_form').id, 'form')]}

    def action_add_agreement(self):
        return self._ems_open_document('agreement')

    def action_add_interim_report(self):
        return self._ems_open_document('interim_report')

    def action_add_final_report(self):
        return self._ems_open_document('final_report')

    def action_review_invoices(self):
        self._ems_check_team()
        return self.env['ems.erasmus.invoice']._ems_open_to_review([('id', 'in', self._ems_invoices().ids)])

    def action_settle_refund(self):
        """The next refund to settle: the step lists them all."""
        self._ems_check_team()
        owed = self._ems_refunds_pending()
        if not owed:
            raise UserError(_("Nothing has to come back in %s.", self.display_name))
        record = owed[0][0]
        return record.action_open_reconcile_wizard() if record._name == 'ems.erasmus.expense' \
            else record.action_open_refund_wizard()

    def action_open_low_surveys(self):
        self._ems_check_team()
        action = self.env['ir.actions.act_window']._for_xml_id('ems.action_erasmus_satisfaction_low')
        return {**action, 'domain': [('is_low', '=', True), ('project_id', '=', self.id)],
                'context': {'search_default_no_action': 1}}

    def action_open_balance_wizard(self):
        self._ems_check_team()
        if self.final_payment_date:
            raise UserError(_("The balance of %s is already recorded.", self.display_name))
        return staff_wizard(self.env, 'ems.erasmus.project.balance.wizard', _("Record the balance"), project_id=self.id,
                            final_grant=self.grant_current)

    # --- the closure --------------------------------------------------------------------------

    def action_close(self):
        """Every step done: the project is archived and nothing of it changes any more."""
        self._ems_check_team()
        steps = self._ems_steps_by_record()[self]
        if missing := [step['label'] for step in steps
                       if step['state'] == 'pending' and not step['optional'] and step['key'] != 'close']:
            raise UserError(_("%(project)s cannot be closed yet. Still pending: %(steps)s.", project=self.display_name,
                              steps=", ".join(missing)))
        if self.closed_date:
            raise UserError(_("%s is already closed.", self.display_name))
        self.sudo().write({'closed_date': self.env['ems.datetime_utils'].get_local_today(),
                           'closed_by_id': self.env.uid, 'active': False})
        self.sudo().chatter(_("Project closed by %s: archived and read-only.", self.env.user.name))

    def action_open_reopen_wizard(self):
        self._ems_check_team()
        if not self.closed_date:
            raise UserError(_("%s is not closed.", self.display_name))
        return staff_wizard(self.env, 'ems.erasmus.project.reason.wizard', _("Reopen the project"), project_id=self.id)

    def _ems_reopen(self, reason):
        self._ems_check_team()
        self.sudo().write({'closed_date': False, 'closed_by_id': False, 'active': True})
        self.sudo().chatter(_("Project reopened by %(user)s: %(reason)s", user=self.env.user.name, reason=reason))

    def _ems_check_not_closed(self):
        """Raise when any of these projects is closed. For everyone, EMS's own actions included: they
        write as superuser, and a closed agreement is what an audit reads."""
        if closed := self.sudo().filtered('closed_date'):
            raise UserError(_("%s is closed: it is kept as it is for an audit. Reopen it first, saying why.",
                              ", ".join(closed.mapped('display_name'))))

    @api.model_create_multi
    def create(self, vals_list):
        check_workflow_create(self, vals_list)
        return super().create(vals_list)

    def write(self, vals):
        check_workflow_write(self, vals)
        if not self.env.su and set(vals) - CLOSED_PROJECT_FIELDS:
            self._ems_check_not_closed()
        return super().write(vals)

    def unlink(self):
        self._ems_check_not_closed()
        return super().unlink()

    # --- the team's tasks ---------------------------------------------------------------------

    def _ems_step_activities(self, key):
        """EMS already asks for these: the team to review each invoice, the Secretary to transfer."""
        project = self.sudo()
        if key == 'invoices':
            return project._ems_invoices().filtered(lambda invoice: invoice.state == 'to_review').activity_ids
        if key == 'transfers':
            return self.env['mail.activity'].union(*(records.activity_ids for records in project._ems_transfers()[1]))
        return super()._ems_step_activities(key)

    def _ems_sync_path_tasks(self):
        super()._ems_sync_path_tasks()
        self._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_project_step'))

    def _ems_step_owners(self):
        return [self]

    @api.model
    def _cron_project_path(self):
        """Hourly with the mobilities': what the dates change (the project's end). Every other change
        syncs its path at once (ems.erasmus.step.source)."""
        self.sudo().search([])._ems_sync_path_tasks()


# --- the records of a closed project, and what moves its path ----------------------------------

class EmsErasmusClosedGuard(models.AbstractModel):
    """Issue #1017 - a record of a project: none is added, changed nor deleted once it is closed."""
    _name = 'ems.erasmus.closed.guard'
    _description = 'Erasmus+ record of a project that may be closed'

    def _ems_guarded_projects(self):
        return self.sudo().project_id

    def _ems_guarded_fields(self):
        """The fields that do not change once closed; None: any."""
        return None

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._ems_guarded_projects()._ems_check_not_closed()
        return records

    def write(self, vals):
        guarded = self._ems_guarded_fields()
        if guarded is not None and not guarded & set(vals):
            return super().write(vals)
        self._ems_guarded_projects()._ems_check_not_closed()
        result = super().write(vals)
        # Nor is a record moved into a closed project.
        if 'project_id' in vals or 'mobility_ids' in vals:
            self._ems_guarded_projects()._ems_check_not_closed()
        return result

    def unlink(self):
        self._ems_guarded_projects()._ems_check_not_closed()
        return super().unlink()


class EmsErasmusProjectAmendment(models.Model):
    _name = 'ems.erasmus.project.amendment'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.project.amendment', 'ems.erasmus.step.source']


class EmsErasmusProjectIncome(models.Model):
    _name = 'ems.erasmus.project.income'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.project.income', 'ems.erasmus.step.source']


class EmsErasmusProjectDocument(models.Model):
    _name = 'ems.erasmus.project.document'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.project.document', 'ems.erasmus.step.source']


class EmsErasmusExpense(models.Model):
    """Issue #1048: the support a project generated stays with the centre and is spent for years, so its
    expenses are registered, paid, corrected and cancelled on a closed project too. None is deleted, nor
    becomes another kind of expense."""
    _name = 'ems.erasmus.expense'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.expense', 'ems.erasmus.step.source']

    def _ems_guarded_projects(self):
        return self.sudo().filtered(lambda expense: expense.category != 'organisational_support').project_id

    def write(self, vals):
        if vals.get('category', 'organisational_support') != 'organisational_support':
            self.sudo().project_id._ems_check_not_closed()
        return super().write(vals)

    def unlink(self):
        self.sudo().project_id._ems_check_not_closed()
        return super().unlink()


class EmsErasmusExpenseReconciliation(models.Model):
    _name = 'ems.erasmus.expense.reconciliation'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.expense.reconciliation', 'ems.erasmus.step.source']

    def _ems_guarded_projects(self):
        return self.sudo().expense_id._ems_guarded_projects()


class EmsErasmusPartnerShare(models.Model):
    _name = 'ems.erasmus.partner.share'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.partner.share', 'ems.erasmus.step.source']


class EmsErasmusPartnerPayment(models.Model):
    _name = 'ems.erasmus.partner.payment'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.partner.payment', 'ems.erasmus.step.source']


class EmsErasmusPayment(models.Model):
    _name = 'ems.erasmus.payment'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.payment']


class EmsErasmusInvoice(models.Model):
    """An invoice is of its own project, of its participants' and of its group mobility's."""
    _name = 'ems.erasmus.invoice'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.invoice']

    def _ems_guarded_projects(self):
        invoices = self.sudo()
        return invoices.project_id | invoices.mobility_ids.project_id | invoices.group_mobility_id.project_id

    def _ems_step_owners(self):
        return super()._ems_step_owners() + [self._ems_guarded_projects()]


class EmsErasmusProvision(models.Model):
    _name = 'ems.erasmus.provision'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.provision']


class EmsErasmusPathMember(models.AbstractModel):
    """A mobility, individual or of a group, or a group's participant: its state and its money move its
    project's path, and do not change once the project is closed."""
    _name = 'ems.erasmus.project.member'
    _description = 'Erasmus+ record counted in a project'
    _inherit = ['ems.erasmus.closed.guard']

    def _ems_guarded_fields(self):
        return MOBILITY_FIELDS

    def write(self, vals):
        projects = self._ems_guarded_projects() if MOBILITY_FIELDS & set(vals) else self.env['ems.erasmus.project']
        result = super().write(vals)
        if projects or 'project_id' in vals:
            (projects | self._ems_guarded_projects())._ems_queue_path_sync()
        return result


class EmsErasmusMobility(models.Model):
    _name = 'ems.erasmus.mobility'
    _inherit = ['ems.erasmus.project.member', 'ems.erasmus.mobility']


class EmsErasmusGroupMobility(models.Model):
    _name = 'ems.erasmus.group.mobility'
    _inherit = ['ems.erasmus.project.member', 'ems.erasmus.group.mobility']


class EmsErasmusGroupParticipant(models.Model):
    _name = 'ems.erasmus.group.participant'
    _inherit = ['ems.erasmus.project.member', 'ems.erasmus.group.participant']

    def _ems_guarded_projects(self):
        return self.sudo().group_mobility_id.project_id


class EmsErasmusApplicationDocument(models.Model):
    """The documents of a participant's record, part of the project's ZIP."""
    _name = 'ems.erasmus.application.document'
    _inherit = ['ems.erasmus.closed.guard', 'ems.erasmus.application.document']

    def _ems_guarded_projects(self):
        lines = self.sudo()
        return lines.mobility_id.project_id | lines.group_mobility_id.project_id


# --- the dialogs -------------------------------------------------------------------------------

class EmsErasmusProjectBalanceWizard(models.TransientModel):
    """Issue #1017 - SEPIE's answer to the final report: the final grant and, against what it had
    already transferred, the balance it pays or the part the centre gives back."""
    _name = 'ems.erasmus.project.balance.wizard'
    _description = 'Erasmus+ project balance'

    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', required=True,
                                 ondelete='cascade')
    currency_id = fields.Many2one(string="Currency", related='project_id.currency_id')
    final_grant = fields.Monetary(string="Final grant", required=True,
                                  help="What SEPIE finally recognises after the final report.")
    received_amount = fields.Monetary(string="Received", related='project_id.received_amount')
    balance = fields.Monetary(string="Balance", compute='_compute_balance',
                              help="The final grant minus what SEPIE has already transferred: below zero, the centre "
                                   "gives it back.")
    review_partners = fields.Boolean(string="Review the partners' part", compute='_compute_review_partners')
    date = fields.Date(string="Date", required=True,
                       default=lambda self: self.env['ems.datetime_utils'].get_local_today(),
                       help="The documents are kept from this date on.")

    @api.depends('final_grant', 'received_amount')
    def _compute_balance(self):
        for wizard in self:
            wizard.balance = wizard.final_grant - wizard.received_amount

    @api.depends('final_grant', 'project_id')
    def _compute_review_partners(self):
        """Issue #1048: SEPIE recognises less than it granted, and part of the grant is somebody else's."""
        for wizard in self:
            wizard.review_partners = bool(wizard.project_id.partner_share_ids) \
                and wizard.currency_id.compare_amounts(wizard.final_grant, wizard.project_id.grant_current) < 0

    def action_confirm(self):
        self.ensure_one()
        _check_manager(self.env)
        project = self.project_id
        if project.final_payment_date:
            raise UserError(_("The balance of %s is already recorded.", project.display_name))
        if self.final_grant <= 0:
            raise UserError(_("Write the final grant first."))
        balance = self.balance
        project._ems_check_not_closed()
        if not self.currency_id.is_zero(balance):
            self.env['ems.erasmus.project.income'].create({
                'project_id': project.id, 'kind': 'balance', 'amount': balance, 'date': self.date,
                'name': _("Given back to SEPIE") if balance < 0 else False})
        project.sudo().write({'final_grant': self.final_grant, 'final_payment_date': self.date})
        project.sudo().chatter(_("Balance recorded: final grant %(grant)s, balance %(balance)s.",
                                 grant=formatLang(self.env, self.final_grant, currency_obj=self.currency_id),
                                 balance=formatLang(self.env, balance, currency_obj=self.currency_id)))
        return {'type': 'ir.actions.act_window_close'}


class EmsErasmusProjectReasonWizard(models.TransientModel):
    """Issue #1017 - why an expense is cancelled, or a closed project reopened."""
    _name = 'ems.erasmus.project.reason.wizard'
    _description = 'Erasmus+ reason of a project action'

    expense_id = fields.Many2one(string="Expense", comodel_name='ems.erasmus.expense', ondelete='cascade')
    project_id = fields.Many2one(string="Project", comodel_name='ems.erasmus.project', ondelete='cascade')
    reason = fields.Text(string="Reason", required=True, help="It stays in the history.")

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or '').strip()
        if not reason:
            raise UserError(_("Write the reason first."))
        if self.expense_id:
            self.expense_id._ems_cancel(reason)
        else:
            self.project_id._ems_reopen(reason)
        return {'type': 'ir.actions.act_window_close'}
