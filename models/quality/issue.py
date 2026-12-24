# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import SQL

from .common import MANAGER_GROUPS, QUALITY_STATE_CLOSED, QUALITY_STATES


# The registries' own prefixes: improvements, observations and change plans share one registry
# (08.02), and so one counter.
CODE_PREFIXES = {'risk': 'RISC', 'nc': 'NC', 'om': 'OM', 'obs': 'OM', 'change': 'OM'}

# The factors' range in each registry's scale (risks were revised to 1-5 on 30/11/2026).
RISK_RANGE, OPPORTUNITY_RANGE = (1, 5), (0, 10)

# The selections sorted in the order they are declared, which means something (low to high, new to
# closed), and not by their key.
RANKED_FIELDS = ('type', 'state', 'rating')


class EmsQualityIssue(models.Model):
    _name = "ems.quality.issue"
    _description = "Quality record: a risk, nonconformity, improvement opportunity, observation or change plan."
    _inherit = ['ems.quality.can.edit', 'ems.quality.deadline', 'mail.thread', 'mail.activity.mixin']
    _order = "entry_date desc, id desc"
    _sql_constraints = [
        ('unique_code', 'unique (code)', "Another record already uses this code."),
    ]

    _ems_deadline_path = 'action_ids.deadline_date'

    code = fields.Char(string="Code", readonly=True, copy=False, index=True)
    # One model for the four registries: the same form with a different rating (issue #889).
    type = fields.Selection(
        string="Type",
        selection=[
            ('risk', "Risk"),
            ('nc', "Nonconformity"),
            ('om', "Improvement opportunity"),
            ('obs', "Observation"),
            ('change', "Change plan"),
        ],
        required=True,
        default='om',
        tracking=True,
    )
    entry_date = fields.Date(string="Entry date", required=True, default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    course_id = fields.Many2one(
        string="Course",
        comodel_name="ems.course",
        required=True,
        default=lambda self: self.env['ems.course'].search([('is_current', '=', True)], limit=1),
    )
    process_id = fields.Many2one(string="Process", comodel_name="ems.quality.process", tracking=True,
                                 help="The process it concerns. Quality coordination sets it on analysing a proposal.")
    description = fields.Text(string="Description", required=True)
    impact = fields.Integer(string="Impact on the system", tracking=True)
    probability = fields.Integer(string="Probability", tracking=True)
    opportunity = fields.Integer(string="Opportunity assessment", tracking=True)
    total = fields.Integer(string="Total", compute="_compute_rating", store=True)
    rating = fields.Selection(
        string="Rating",
        selection=[('low', "Low"), ('medium', "Medium"), ('high', "High")],
        compute="_compute_rating",
        store=True,
    )
    origin_id = fields.Many2one(string="Origin", comodel_name="ems.quality.origin")
    # Until phase 5 brings the indicator model, as the registries write them (PE3_4, PC1.02...).
    indicators = fields.Char(string="Indicators that trigger it")
    links = fields.Html(string="Documents and links", help="Links to the documents behind it: titles, addresses or both, as written.")
    document_ids = fields.Many2many(string="Controlled documents", comodel_name="ems.quality.document",
                                    relation="ems_quality_issue_document_rel", column1="issue_id", column2="document_id")
    minute_ids = fields.Many2many(string="Minutes and records", comodel_name="ems.minute",
                                  relation="ems_quality_issue_minute_rel", column1="issue_id", column2="minute_id")
    proposal_date = fields.Date(string="Date of the proposal", help="When the actions were proposed.")
    analysis = fields.Text(string="Root cause analysis")
    completion_criteria = fields.Text(string="When will it be finished")
    efficacy_criteria = fields.Text(string="How will efficacy be measured")
    # The plan worked out on analysing it: its actions have no follow-up of their own and take its state.
    action_ids = fields.One2many(string="Actions", comodel_name="ems.quality.action", inverse_name="issue_id")
    # Its evolution, which drives its state.
    followup_ids = fields.One2many(string="Evolution", comodel_name="ems.quality.followup", inverse_name="issue_id")
    state = fields.Selection(
        string="State",
        selection=QUALITY_STATES,
        compute="_compute_state",
        store=True,
        tracking=True,
        help="New until it has actions, then the state of its latest evolution entry.",
    )
    # Optional by design: a change plan may derive from an observation, an improvement or a nonconformity.
    parent_id = fields.Many2one(string="Derives from", comodel_name="ems.quality.issue", index=True, ondelete='set null')
    child_ids = fields.One2many(string="Records derived from it", comodel_name="ems.quality.issue", inverse_name="parent_id")
    # The type as the short proposal form offers it: only those the user may open (issue #889).
    proposal_type = fields.Selection(string="What is it", selection='_selection_proposal_type',
                                     compute='_compute_proposal_type', inverse='_inverse_proposal_type')
    legacy_ref = fields.Char(string="Import reference", readonly=True, copy=False, index=True,
                             help="The reference the record had in the template it was imported from.")
    is_my_process = fields.Boolean(string="My processes", compute='_compute_is_my_process', search='_search_is_my_process')
    active = fields.Boolean(string="Active", default=True)

    @api.model
    def _ems_proposable_types(self):
        """The types the current user may open: any member of staff an improvement or an
        observation, a Department or Seminar Chief a nonconformity too; quality, every type."""
        user = self.env.user
        if self.env.su or any(user.has_group(group) for group in MANAGER_GROUPS):
            return [key for key, _label in self._fields['type'].selection]
        return ['om', 'obs', 'nc'] if user.has_group('ems.group_department_chief') else ['om', 'obs']

    @api.model
    def _selection_proposal_type(self):
        labels = dict(self._fields['type']._description_selection(self.env))
        return [(key, labels[key]) for key in self._ems_proposable_types()]

    @api.model
    def _ems_my_process_domain(self):
        """The records of the processes whose owner is a post the user holds. Those with no process yet
        (the staff's proposals) are quality coordination's, which has to give them one: otherwise a new
        proposal would be under nobody's processes."""
        processes = self.env['ems.quality.process'].sudo().search([('owner_role_id.employee_ids.user_id', '=', self.env.uid)])
        domain = [('process_id', 'in', processes.ids)]
        if self.env.user.has_group('ems.group_quality_admin'):
            domain = expression.OR([domain, [('process_id', '=', False)]])
        return domain

    @api.depends('process_id')
    @api.depends_context('uid')
    def _compute_is_my_process(self):
        mine = self.filtered_domain(self._ems_my_process_domain())
        for issue in self:
            issue.is_my_process = issue in mine

    def _search_is_my_process(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported search on \"My processes\"."))
        domain = self._ems_my_process_domain()
        return domain if (operator == '=') == bool(value) else ['!', *expression.normalize_domain(domain)]

    def _rank_to_sql(self, field_name, sql_field):
        """ The position of a selection's value in its list; one with no value, before the first. """
        keys = [key for key, _label in self._fields[field_name].selection]
        return SQL("COALESCE(array_position(%s::text[], %s::text), 0)", keys, sql_field)

    def _order_field_to_sql(self, alias, field_name, direction, nulls, query):
        if field_name not in RANKED_FIELDS:
            return super()._order_field_to_sql(alias, field_name, direction, nulls, query)
        sql_field = self._field_to_sql(alias, field_name, query)
        if query.groupby:
            query.groupby = SQL('%s, %s', query.groupby, sql_field)
        return SQL("%s %s %s", self._rank_to_sql(field_name, sql_field), direction, nulls)

    def _read_group_orderby(self, order, groupby_terms, query):
        """ The groups (a list's, a kanban's columns) in that same order. """
        return super()._read_group_orderby(order, {
            term: self._rank_to_sql(term, sql_field) if term in RANKED_FIELDS else sql_field
            for term, sql_field in groupby_terms.items()}, query)

    @api.model
    def get_dashboard(self, my_processes=True, origin_id=False, rating=False):
        """What Quality > Records > Dashboard paints: how many records there are of each type in each
        state, and how many open ones each process has, among those the user may read. `rating` is a
        band, or 'none' for those not rated yet."""
        domain = []
        if my_processes:
            domain.append(('is_my_process', '=', True))
        if origin_id:
            domain.append(('origin_id', '=', origin_id))
        if rating:
            domain.append(('rating', '=', False if rating == 'none' else rating))
        open_domain = [*domain, ('state', '!=', QUALITY_STATE_CLOSED)]

        states = self._fields['state']._description_selection(self.env)
        types = {
            key: {'key': key, 'label': label, 'open': 0, 'closed': 0, 'high': 0,
                  'states': {state: 0 for state, _label in states if state != QUALITY_STATE_CLOSED}}
            for key, label in self._fields['type']._description_selection(self.env)
        }
        for kind, state, band, count in self._read_group(domain, ['type', 'state', 'rating'], ['__count']):
            card = types[kind]
            if state == QUALITY_STATE_CLOSED:
                card['closed'] += count
                continue
            card['open'] += count
            card['states'][state] += count
            if band == 'high':
                card['high'] += count

        processes = {}
        for process, kind, count in self._read_group(open_domain, ['process_id', 'type'], ['__count']):
            row = processes.setdefault(process.id, {'id': process.id, 'name': process.display_name or '', 'open': 0, 'types': {}})
            row['open'] += count
            row['types'][kind] = count

        cards = list(types.values())
        return {
            'types': cards,
            'states': [{'key': key, 'label': label} for key, label in states if key != QUALITY_STATE_CLOSED],
            'totals': {
                'open': sum(card['open'] for card in cards),
                'new': sum(card['states']['new'] for card in cards),
                'review': sum(card['states']['review'] for card in cards),
                'high': sum(card['high'] for card in cards),
                'late': self.search_count([*domain, ('deadline_state', '=', 'late')]),
            },
            'processes': sorted(processes.values(), key=lambda row: -row['open']),
            # The origins in use, whatever the filters: choosing one must not empty the list of the rest.
            'origins': [{'id': origin.id, 'name': origin.display_name}
                        for origin, in self._read_group([('origin_id', '!=', False)], ['origin_id'])],
            'ratings': [{'key': key, 'label': label} for key, label in self._fields['rating']._description_selection(self.env)],
        }

    @api.depends('type')
    def _compute_proposal_type(self):
        for issue in self:
            issue.proposal_type = issue.type

    def _inverse_proposal_type(self):
        for issue in self.filtered('proposal_type'):
            issue.type = issue.proposal_type

    @api.depends('type', 'impact', 'probability', 'opportunity')
    def _compute_rating(self):
        for issue in self:
            issue.total, issue.rating = issue._ems_rating()

    def _ems_rating(self):
        """(total, band) as the record's registry computes them, with the upper bound of the low and
        medium bands; no band until it is rated."""
        self.ensure_one()
        if self.type == 'nc':
            total = self.impact
            bands = (4, 7)
        elif self.type == 'risk':
            total = self.impact * self.probability
            bands = (8, 15)
        else:
            total = self.impact * self.opportunity
            bands = (29, 69)
        if not total:
            return total, False
        return total, 'low' if total <= bands[0] else 'medium' if total <= bands[1] else 'high'

    @api.depends('action_ids', 'followup_ids', 'followup_ids.state', 'followup_ids.date')
    def _compute_state(self):
        """The rule of the centre's registries: the state of the latest evolution entry, after
        "New" (no action proposed yet) and "Analysed" (actions, no entry yet)."""
        for issue in self:
            latest = issue.followup_ids.sorted(key=lambda entry: (entry.date, entry.id))[-1:]
            issue.state = latest.state if latest else 'analysed' if issue.action_ids else 'new'

    @api.constrains('type', 'impact', 'probability', 'opportunity')
    def _check_scale(self):
        """Each registry's scale. Unrated (all 0) is allowed until the record is analysed, but a
        rated risk uses 1-5 for both factors."""
        for issue in self:
            if issue.type == 'risk':
                if not (issue.impact or issue.probability):
                    continue
                factors, (low, high) = {_("Impact on the system"): issue.impact, _("Probability"): issue.probability}, RISK_RANGE
            else:
                factors, (low, high) = {_("Impact on the system"): issue.impact}, OPPORTUNITY_RANGE
                if issue.type != 'nc':
                    factors[_("Opportunity assessment")] = issue.opportunity
            for label, value in factors.items():
                if not low <= value <= high:
                    raise ValidationError(_("%(factor)s goes from %(low)s to %(high)s.", factor=label, low=low, high=high))

    @api.model
    def _ems_check_manager(self):
        """The plan of a record (its actions) is quality's to decide: the record's own rules let its
        author write it while New, but adding actions is analysing it."""
        user = self.env.user
        if not self.env.su and not any(user.has_group(group) for group in MANAGER_GROUPS):
            raise AccessError(_("Only quality coordination, the quality committee and the Director plan the actions of a quality record."))

    @api.model_create_multi
    def create(self, vals_list):
        issues = super().create(vals_list)
        for issue in issues.filtered(lambda issue: not issue.code):
            issue.code = issue._ems_next_code()
        issues.action_ids._ems_code_from_issue()
        return issues

    def write(self, vals):
        # The record rules let the author write their proposal while it is New: not into a type
        # they could not have opened.
        if vals.get('type') and vals['type'] not in self._ems_proposable_types():
            raise AccessError(_("You may not turn this record into that type."))
        self._ems_check_identity(vals)
        return super().write(vals)

    def _ems_check_identity(self, vals):
        """A record keeps the type it was opened with, whoever asks: its code, its registry's counter
        and its rating scale all come from it. The code is what tells an open record from one still
        being created (create() issues it last, after the short form's type has been applied)."""
        for issue in self.filtered('code'):
            if 'type' in vals and vals['type'] != issue.type:
                raise ValidationError(_(
                    "%(code)s is already open and its type cannot be changed. Open a new record of the right type and, "
                    "if it comes from this one, choose it in \"Derives from\".", code=issue.code))
            if 'code' in vals and vals['code'] != issue.code:
                raise ValidationError(_("The code of %(code)s cannot be changed.", code=issue.code))

    def _ems_next_code(self):
        """NC-2026-27-007: one sequence per registry and course, created on demand. An
        ir.sequence, not max+1: two records saved at once must not get the same number."""
        self.ensure_one()
        prefix = CODE_PREFIXES[self.type]
        short_code = self.course_id.short_code or (self.course_id.name or '').replace(' ', '')
        sequence_code = f"ems.quality.issue.{prefix}.{short_code}"
        Sequence = self.env['ir.sequence'].sudo()
        sequence = Sequence.search([('code', '=', sequence_code)], limit=1) or Sequence.create({
            'name': f"Quality records {prefix} {short_code}",
            'code': sequence_code,
            'prefix': f"{prefix}-{short_code}-",
            'padding': 3,
            'implementation': 'no_gap',
        })
        return sequence.next_by_id()

    @api.depends('code', 'description')
    def _compute_display_name(self):
        for issue in self:
            summary = " ".join((issue.description or "").split())
            summary = summary if len(summary) <= 80 else f"{summary[:79]}…"
            issue.display_name = " ".join(part for part in (issue.code, summary) if part)
