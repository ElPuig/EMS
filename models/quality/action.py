# -*- coding: utf-8 -*-

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError, UserError
from odoo.tools.safe_eval import safe_eval

from .common import MANAGER_GROUPS, QUALITY_STATE_CLOSED, QUALITY_STATES, scope_code


# What the responsible people may write on an agreement whose content they do not manage: the
# description, which explains how to carry it out. Its progress goes in follow-up entries.
PROGRESS_FIELDS = {'description'}

# The task each responsible person gets while the agreement is open (issue #753).
AGREEMENT_TASK_XMLID = 'ems.mail_activity_quality_agreement'


class EmsQualityAction(models.Model):
    _name = "ems.quality.action"
    _description = "Quality action: a meeting agreement or an improvement action, which are the same thing."
    _inherit = ['ems.quality.can.edit', 'mail.thread', 'mail.activity.mixin']
    _order = "deadline_date, id desc"
    _sql_constraints = [
        ('unique_code', 'unique (code)', "Another action already uses this code."),
    ]

    code = fields.Char(string="Code", readonly=True, copy=False, index=True)
    name = fields.Char(string="Content", required=True, tracking=True)
    description = fields.Html(string="Description")
    # One model for both because they are the same concept - owner, deadline, follow-up, closure -
    # and unifying them is what makes a single "what do I owe and by when" screen possible.
    type = fields.Selection(
        string="Type",
        selection=[
            ('agreement', "Agreement"),
            ('immediate', "Immediate action"),
            ('repair', "Repair action"),
            ('corrective', "Corrective action"),
            ('preventive', "Preventive action"),
            ('improvement', "Improvement action"),
            ('change', "Change plan"),
        ],
        required=True,
        default='agreement',
        tracking=True,
    )
    responsible_role_id = fields.Many2one(string="Responsible post", comodel_name="ems.role", tracking=True)
    # The centre's own records hold values like "<name> + volunteers" or "management team and
    # department heads", so several people must be expressible alongside the post.
    responsible_employee_ids = fields.Many2many(
        string="Responsible people",
        comodel_name="hr.employee.public",
        relation="ems_quality_action_employee_rel",
        column1="action_id",
        column2="employee_id",
    )
    # A team answers for it as a whole (the management team, the quality committee, an improvement
    # team, issue #889): its members, whoever they are at the moment, are responsible people.
    responsible_workgroup_ids = fields.Many2many(
        string="Responsible workgroups",
        comodel_name="ems.workgroup",
        relation="ems_quality_action_workgroup_rel",
        column1="action_id",
        column2="workgroup_id",
        help="Their members answer for it as responsible people, and whoever joins or leaves the group later too.",
    )
    # Whoever has to do something about it (a whole department updating its syllabuses) without
    # managing it: they read it and its follow-up, and hear of its progress as followers.
    involved_employee_ids = fields.Many2many(
        string="People involved",
        comodel_name="hr.employee.public",
        relation="ems_quality_action_involved_employee_rel",
        column1="action_id",
        column2="employee_id",
        help="They read the agreement and its follow-up and are told of its progress, but do not manage it.",
    )
    # The responsible people (named, or members of a responsible workgroup) and everybody above them
    # in the chain of command (their Department or Seminar Chief, Head or Deputy Head of Studies, the
    # Director): what the record rules match.
    # compute_sudo: Odoo checks record rules in memory (filtered_domain), which computes this very
    # field; computed as the user, its own read of the record would hit that check half-computed.
    responsible_scope_user_ids = fields.Many2many(
        string="Responsible chain of command", comodel_name="res.users",
        compute="_compute_responsible_scope_user_ids", search="_search_responsible_scope_user_ids", compute_sudo=True)
    deadline_date = fields.Date(string="Deadline", tracking=True)
    # Real deadlines are often prose ("by the final meeting of the year"), so both are kept: the
    # date is what the overdue filter uses, the text is what the minute actually said.
    deadline_text = fields.Char(string="Deadline (as agreed)", help="When the deadline was agreed as a description rather than a date.")
    resources = fields.Char(string="Resources")
    completion_criteria = fields.Text(string="When will it be finished")
    efficacy_criteria = fields.Text(string="How will efficacy be measured")
    minute_id = fields.Many2one(
        string="Minute",
        comodel_name="ems.minute",
        ondelete='cascade',
        index=True,
        help="The minute this agreement was taken in. An action of a quality record comes from the record instead.",
    )
    # An action of a quality record's plan (issue #889): it has no follow-up of its own and takes
    # the record's state, which the record's evolution drives.
    issue_id = fields.Many2one(string="Quality record", comodel_name="ems.quality.issue", ondelete='cascade', index=True)
    # A decision nobody has to carry out is closed in the very meeting that takes it.
    is_closed_in_minute = fields.Boolean(
        string="Done", copy=False,
        help="Done in the meeting that takes it, such as a decision nobody has to carry out: its follow-up gets a closing entry dated on the meeting.")
    minute_followup_id = fields.Many2one(string="Closing entry of the minute", comodel_name="ems.quality.followup", ondelete='set null', readonly=True, copy=False)
    course_id = fields.Many2one(
        string="Course",
        comodel_name="ems.course",
        required=True,
        default=lambda self: self.env['ems.course'].search([('is_current', '=', True)], limit=1),
        tracking=True,
    )
    # Scope: drives the code sequence, the search facets and the record rules.
    department_id = fields.Many2one(string="Department", comodel_name="hr.department", tracking=True)
    workgroup_id = fields.Many2one(string="Workgroup", comodel_name="ems.workgroup", tracking=True)
    group_id = fields.Many2one(string="Group", comodel_name="ems.group", tracking=True)
    is_centre = fields.Boolean(string="Centre-wide", tracking=True, help="For agreements of a staff meeting or of the management review, which hang off no department.")
    scope_name = fields.Char(string="Scope", compute="_compute_scope_name", store=True)
    followup_ids = fields.One2many(string="Follow-up", comodel_name="ems.quality.followup", inverse_name="action_id")
    state = fields.Selection(
        string="State",
        selection=QUALITY_STATES,
        compute="_compute_state",
        store=True,
        tracking=True,
        help="Derived from the latest follow-up entry: to move it forward, add one.",
    )
    is_late = fields.Boolean(string="Overdue", compute="_compute_is_late", search="_search_is_late")
    can_manage_content = fields.Boolean(
        string="Can manage the content", compute="_compute_can_manage_content",
        help="Whether the current user may change what was agreed, and not only its description and follow-up.")
    is_responsible = fields.Boolean(
        string="Is responsible", compute="_compute_is_responsible",
        help="Whether the current user answers for the agreement: one of its responsible people, a holder of the "
             "responsible post, somebody above them in the chain of command, or the administrator.")
    can_follow_up = fields.Boolean(string="Can follow it up", compute="_compute_can_follow_up", help="Whether the current user may add follow-up entries.")
    active = fields.Boolean(string="Active", default=True)

    @api.depends('department_id', 'workgroup_id', 'group_id', 'is_centre')
    def _compute_scope_name(self):
        for action in self:
            action.scope_name = action._scope_label()

    @api.depends('followup_ids', 'followup_ids.state', 'followup_ids.date', 'responsible_role_id', 'responsible_employee_ids',
                 'responsible_workgroup_ids', 'deadline_date', 'deadline_text', 'issue_id.state')
    def _compute_state(self):
        """The rule the centre's own spreadsheets implement, kept deliberately.

        There is no editable state field: moving an action forward means adding a follow-up
        entry, which is what keeps the reason on the record. An action of a quality record takes
        the record's state: its evolution is the record's."""
        for action in self:
            latest = action._latest_followup()
            if action.issue_id:
                action.state = action.issue_id.state
            elif latest:
                action.state = latest.state
            elif (action.responsible_role_id or action.responsible_employee_ids or action.responsible_workgroup_ids
                  or action.deadline_date or action.deadline_text):
                action.state = 'analysed'
            else:
                action.state = 'new'

    @api.depends('responsible_employee_ids', 'responsible_workgroup_ids.employee_ids')
    def _compute_responsible_scope_user_ids(self):
        Employee = self.env['hr.employee'].sudo().with_context(active_test=False)
        for action in self:
            action.responsible_scope_user_ids = Employee.browse(action._ems_responsible_employees().ids).tutor_scope_user_ids

    def _search_responsible_scope_user_ids(self, operator, value):
        if operator not in ('=', 'in'):
            raise NotImplementedError(_("Unsupported search on responsible_scope_user_ids"))
        responsibles = self.env['hr.employee'].sudo().with_context(active_test=False).search([('tutor_scope_user_ids', operator, value)])
        return ['|', ('responsible_employee_ids', 'in', responsibles.ids),
                ('responsible_workgroup_ids.employee_ids', 'in', responsibles.ids)]

    def _ems_responsible_employees(self):
        """The people who answer for the agreement by name: its responsible people and the current
        members of its responsible workgroups. Not the holders of its post, which go by the post."""
        self.ensure_one()
        action = self.sudo()
        return action.responsible_employee_ids | action.responsible_workgroup_ids.employee_ids

    @api.depends_context('uid')
    def _compute_can_manage_content(self):
        managed = self._ems_content_managed()
        for action in self:
            action.can_manage_content = not action.id or action in managed

    @api.depends('responsible_employee_ids', 'responsible_workgroup_ids', 'responsible_role_id')
    @api.depends_context('uid')
    def _compute_is_responsible(self):
        """The agreement's form keeps its description for them; the minute's writers edit it from
        the minute instead."""
        user = self.env.user
        is_admin = user.has_group('ems.group_academic_admin')
        for action in self:
            action.is_responsible = (is_admin or user in action.responsible_scope_user_ids
                                     or user in action.responsible_role_id.sudo().employee_ids.user_id)

    @api.depends('responsible_employee_ids', 'responsible_workgroup_ids', 'responsible_role_id')
    @api.depends_context('uid')
    def _compute_can_follow_up(self):
        """Whoever manages the content and whoever answers for the agreement: the same split as
        the follow-up's record rules."""
        for action in self:
            action.can_follow_up = action.can_edit or action.is_responsible

    @api.depends('deadline_date', 'state')
    def _compute_is_late(self):
        # Not stored: it becomes true by the mere passing of a day, with nothing written.
        today = self.env['ems.datetime_utils'].get_local_today()
        for action in self:
            action.is_late = bool(action.deadline_date) and action.state != QUALITY_STATE_CLOSED and action.deadline_date < today

    def _search_is_late(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported search on \"Overdue\"."))
        today = self.env['ems.datetime_utils'].get_local_today()
        domain = ['&', ('state', '!=', QUALITY_STATE_CLOSED), ('deadline_date', '<', today)]
        return domain if (operator == '=') == bool(value) else ['!', *domain]

    @api.model
    def _ems_department_chiefs(self, department):
        """Who answers for what a department agrees when nobody in particular was named: its
        Department Chief and its Seminar Chief, when it has one."""
        department = self.env['hr.department'].sudo().browse(department.id if department else False)
        return self.env['hr.employee.public'].browse((department.manager_id | department.seminar_chief_id).ids)

    @api.onchange('is_centre')
    def _onchange_is_centre(self):
        """One scope at a time: a centre-wide agreement belongs to no department, group or workgroup."""
        if self.is_centre:
            self.department_id = self.workgroup_id = self.group_id = False

    @api.onchange('department_id', 'workgroup_id', 'group_id')
    def _onchange_scope_unit(self):
        if self.department_id or self.workgroup_id or self.group_id:
            self.is_centre = False

    @api.onchange('responsible_role_id')
    def _onchange_responsible_role_id(self):
        """Every holder of the post gets the agreement's task: warn when that is several people,
        since a post such as Tutor reaches the whole centre, not only the scope's own tutor."""
        role = self.responsible_role_id
        count = len(self._ems_task_users(role.employee_ids)) if role else 0
        if count > 1:
            return {'warning': {
                'title': _("The task will reach %(count)s people", count=count),
                'message': _("Everybody holding the post \"%(post)s\" gets the task \"Carry out the agreement\". "
                             "If only some of them have to carry it out, leave the post empty and choose them "
                             "in Responsible people.", post=role.display_name),
            }}

    @api.model
    def default_get(self, fields_list):
        """An agreement added from a department's minute comes with its chiefs as responsible."""
        defaults = super().default_get(fields_list)
        if ('responsible_employee_ids' in fields_list and not defaults.get('responsible_employee_ids')
                and defaults.get('type', 'agreement') == 'agreement' and defaults.get('department_id')):
            chiefs = self._ems_department_chiefs(self.env['hr.department'].browse(defaults['department_id']))
            if chiefs:
                defaults['responsible_employee_ids'] = [(6, 0, chiefs.ids)]
        return defaults

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('issue_id') for vals in vals_list):
            self.env['ems.quality.issue']._ems_check_manager()
        for vals in vals_list:
            # An agreement taken in a minute belongs to that minute's scope and course. Taken from
            # the minute itself, not from the form's defaults: the web client only sends back the
            # fields the agreement's card shows, and the scope is not one of them.
            minute = self.env['ems.minute'].browse(vals.get('minute_id'))
            if minute and not any(vals.get(name) for name in ('department_id', 'workgroup_id', 'group_id', 'is_centre')):
                vals.update({
                    'department_id': minute.department_id.id, 'workgroup_id': minute.workgroup_id.id,
                    'group_id': minute.group_id.id, 'is_centre': minute.is_centre, 'course_id': minute.course_id.id,
                })
            # Same default for an agreement created by code (an import, the minute's own lines):
            # only when nobody was named, neither a post nor a person.
            if (vals.get('type', 'agreement') == 'agreement' and vals.get('department_id')
                    and 'responsible_employee_ids' not in vals and not vals.get('responsible_role_id')):
                chiefs = self._ems_department_chiefs(self.env['hr.department'].browse(vals['department_id']))
                if chiefs:
                    vals['responsible_employee_ids'] = [(6, 0, chiefs.ids)]
            # An action of a quality record is numbered after its record (_ems_code_from_issue), so it
            # leaves no gap in the centre's agreements.
            if not vals.get('code') and not vals.get('issue_id'):
                vals['code'] = self.new(vals)._next_code()
        actions = super().create(vals_list)
        actions._ems_code_from_issue()
        actions._ems_subscribe_people()
        actions.filtered('is_closed_in_minute')._ems_sync_minute_closure()
        # Imported from a template (issue #889): the task, but no notice.
        actions._ems_sync_tasks(announce=not self.env.context.get('ems_quality_import'))
        return actions

    def write(self, vals):
        if 'issue_id' in vals or (self.issue_id and set(vals) - PROGRESS_FIELDS):
            self.env['ems.quality.issue']._ems_check_manager()
        if not self.env.su and set(vals) - PROGRESS_FIELDS and self - self._ems_content_managed():
            raise AccessError(_("Only whoever manages this agreement may change what was agreed: its responsible people "
                                "edit its description and report its progress in the follow-up."))
        result = super().write(vals)
        if {'responsible_employee_ids', 'responsible_workgroup_ids'} & set(vals):
            self._ems_subscribe_people()
        if 'is_closed_in_minute' in vals:
            self._ems_sync_minute_closure()
        if {'responsible_employee_ids', 'responsible_workgroup_ids', 'responsible_role_id', 'deadline_date', 'active'} & set(vals):
            self._ems_sync_tasks()
        return result

    def _ems_content_managed(self):
        """The agreements in self whose content the current user may change. The responsible people
        get write access through a rule of their own (rule_quality_action_progress_write), for the
        description only; the content goes by rule_quality_action_teacher_write, evaluated here
        rather than repeated, and by the groups that oversee them all."""
        user = self.env.user
        if self.env.su or not self:
            return self
        content_rule = self.env.ref('ems.rule_quality_action_teacher_write').sudo()
        oversight = self.env.ref('ems.rule_quality_action_oversight').sudo().groups
        if user.groups_id & oversight or not user.groups_id & content_rule.groups:
            # Overseers manage them all; a user in none of the rules' groups is not narrowed by them.
            return self
        # Whoever manages the quality records plans their actions (rule_quality_action_director_issue).
        planned = self.filtered('issue_id') if any(user.has_group(group) for group in MANAGER_GROUPS) else self.browse()
        domain = safe_eval(content_rule.domain_force, content_rule._eval_context())
        # Only saved agreements: one being created is checked by the create rule itself.
        saved = (self - planned).filtered('id')
        return planned | self.sudo().search([('id', 'in', saved.ids)] + domain).with_env(self.env)

    def _ems_subscribe_people(self):
        """The responsible people follow the agreement. Not the people involved (issue #753): the
        minute already tells them what was agreed, and following it would bring them every message.
        With sudo: subscribing somebody else is not what the record rules decide."""
        for action in self.sudo():
            partners = action._ems_responsible_employees().user_id.partner_id
            if partners:
                action.message_subscribe(partner_ids=partners.ids)

    # --- Telling the responsible people (issue #753) -------------------------------------------

    def _ems_responsible_users(self):
        """Who answers for the agreement in person: its responsible people, the members of its
        responsible workgroups and the holders of its responsible post. Not their chain of command,
        which oversees it from the agreements screen."""
        self.ensure_one()
        return self._ems_task_users(self._ems_responsible_employees() | self.sudo().responsible_role_id.employee_ids)

    def _ems_responsible_label(self):
        """Who answers for it, as one line: the post, the workgroups, then the people named."""
        self.ensure_one()
        return ", ".join(self.responsible_role_id.mapped('name') + self.responsible_workgroup_ids.mapped('name')
                         + self.responsible_employee_ids.mapped('name'))

    @api.model
    def _ems_task_users(self, employees):
        """The users of `employees` who get the agreement's task: the active, internal ones."""
        return employees.sudo().user_id.filtered(lambda user: user.active and not user.share)

    def _ems_is_announced(self):
        """An agreement taken in a minute is told to its people once the minute is approved: until
        then what was agreed, and who answers for it, may still change. Any other, from the start."""
        self.ensure_one()
        return not self.minute_id or self.minute_id.state == 'approved'

    def _ems_sync_tasks(self, announce=True):
        """One "Carry out the agreement" task per responsible person while it is open, due on its
        deadline (today without one) and marked done once it is closed; whoever stops answering for
        it loses theirs (mail.thread._ems_sync_user_tasks). With `announce`, whoever gets a task due
        later is also told of the agreement in their next daily summary, which only lists a task
        once it is due."""
        activity_type = self.env.ref(AGREEMENT_TASK_XMLID)
        today = self.env['ems.datetime_utils'].get_local_today()
        for action in self.sudo().filtered(lambda action: action.active and action._ems_is_announced()):
            deadline = action.deadline_date or today
            new_users = action._ems_sync_user_tasks(activity_type, action._ems_responsible_users(), deadline,
                                                    done=action.state == QUALITY_STATE_CLOSED)
            if announce and deadline > today:
                action._ems_queue_notice(new_users - self.env.user, 'assigned')

    def _ems_queue_notice(self, users, kind, followup=None, once=False):
        """A notice about the agreement for the daily summary of each of `users`, in their own
        language: 'assigned' (they answer for it now), 'followup' (an entry was added to it) or
        'done_in_meeting' (agreed and done in the meeting that took it). With `once`, a user who
        already had a notice about it in exactly these words gets none: a minute approved again
        after being reopened tells only what changed."""
        self.ensure_one()
        Notice = self.env['ems.info_notice'].sudo()

        def words(html):
            # Compared by its text: the stored copy has been through the HTML sanitizer.
            return " ".join(tools.html2plaintext(html or "").split())

        for user in users:
            body = self._ems_notice_body(user, kind, followup)
            if once and words(body) in Notice.search([('user_id', '=', user.id), ('res_model', '=', self._name),
                                                      ('res_id', '=', self.id)]).mapped(lambda notice: words(notice.body)):
                continue
            Notice._ems_queue(user, self, lambda recipient, body=body: body)

    def _ems_notice_body(self, user, kind, followup=None):
        """The notice itself: what happened, and enough about the agreement (its meeting, scope,
        responsible people, deadline and state) to understand it without opening it."""
        self.ensure_one()
        lang = user.lang or self.env.lang
        action = self.sudo().with_context(lang=lang)
        env = action.env
        state_labels = dict(action._fields['state']._description_selection(env))
        followup = followup and followup.sudo().with_context(lang=lang)
        return env['ir.qweb']._render('ems.quality_agreement_notice', {
            'kind': kind,
            'action': action,
            'followup': followup,
            'state': state_labels.get(action.state, ''),
            'responsible': action._ems_responsible_label(),
            'format_date': lambda value: tools.format_date(env, value),
        }, minimal_qcontext=True)

    def _ems_sync_minute_closure(self):
        """Keep the closing entry of "Done" in the minute in step with the tick: added once, dated
        and signed as the minute, and taken back when unticked. With sudo, like the review of an
        agreement in a later minute: whoever writes the minute closes its agreements."""
        for action in self.sudo():
            if not (action.is_closed_in_minute and action.minute_id):
                action.minute_followup_id.unlink()
            elif not action.minute_followup_id:
                minute = action.minute_id
                action.minute_followup_id = self.env['ems.quality.followup'].sudo().with_context(ems_quality_minute_entry=True).create({
                    'action_id': action.id,
                    'date': minute.date,
                    'state': QUALITY_STATE_CLOSED,
                    # Stored text: in the centre's language, not in that of whoever closes it.
                    'description': minute.env['res.company']._ems_centre_env()._("Agreed and done in the meeting %s.", minute.code or minute.name),
                    'author_employee_id': minute.redactor_employee_id.id,
                })

    def action_add_followup(self):
        """A follow-up entry in a dialog: the responsible people report progress from here, on an
        agreement whose content they may only read."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Add follow-up"),
            'res_model': 'ems.quality.followup',
            'view_mode': 'form',
            'views': [(self.env.ref('ems.view_quality_followup_form').id, 'form')],
            'target': 'new',
            # An action of a quality record reports on the record: its evolution is the record's.
            'context': {'default_issue_id': self.issue_id.id} if self.issue_id else {'default_action_id': self.id},
        }

    def _latest_followup(self):
        """The most recent follow-up entry, by date and then by creation order.

        Two entries can share a date (a meeting that reviews several agreements at once), so id
        breaks the tie rather than leaving the state dependent on insertion order."""
        self.ensure_one()
        return self.followup_ids.sorted(key=lambda line: (line.date or self.env['ems.datetime_utils'].get_local_today(), line.id))[-1:]

    def _scope_label(self):
        """Short label of the scope this action belongs to, used in codes and lists."""
        self.ensure_one()
        if self.department_id:
            return self.department_id.name
        if self.workgroup_id:
            return self.workgroup_id.name
        if self.group_id:
            return self.group_id.name
        return "Centre" if self.is_centre else ""

    def _scope_code(self):
        """The scope's short code, for the sequence prefix (see common.scope_code)."""
        self.ensure_one()
        if self.group_id:
            return self.group_id.name.upper().replace(' ', '')
        record = self.department_id or self.workgroup_id
        return (scope_code(record) if record else "") or "CEN"

    def _next_code(self):
        """One sequence per (scope, action type family, course), created on demand.

        An ir.sequence rather than a computed max+1: two people approving records at the same
        time must not get the same number, and only the sequence guarantees that."""
        self.ensure_one()
        course = self.course_id or self.env['ems.course'].search([('is_current', '=', True)], limit=1)
        scope_code = self._scope_code() or "CEN"
        short_code = course.short_code or (course.name or '').replace(' ', '')
        prefix = f"ACORD-{scope_code}-{short_code}-"
        sequence_code = f"ems.quality.action.{scope_code}.{short_code}"
        sequence = self.env['ir.sequence'].sudo().search([('code', '=', sequence_code)], limit=1)
        if not sequence:
            sequence = self.env['ir.sequence'].sudo().create({
                'name': f"Quality actions {scope_code} {short_code}",
                'code': sequence_code,
                'prefix': prefix,
                'padding': 3,
                'implementation': 'no_gap',
            })
        return sequence.next_by_id()

    def _ems_code_from_issue(self):
        """NC-2026-27-007/2: the actions of a quality record are numbered within their record, not
        against the centre's agreements, whose counter must have no gaps. A record created with its
        actions gets its code after them, so it numbers them itself (ems.quality.issue.create())."""
        for action in self.filtered(lambda action: not action.code and action.issue_id.code).sorted('id'):
            prefix = f"{action.issue_id.code}/"
            numbers = [int(code[len(prefix):]) for code in action.issue_id.action_ids.mapped('code')
                       if code and code.startswith(prefix) and code[len(prefix):].isdigit()]
            action.code = f"{prefix}{max(numbers, default=0) + 1}"

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for action in self:
            action.display_name = f"{action.code} {action.name}" if action.code else action.name
