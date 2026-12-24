# -*- coding: utf-8 -*-
"""Issue #1045 - the evaluation committee of a call and the minute that names it: a meeting held by
email (issue #822) EMS prepares filled in, for the Erasmus team to review and open. EMS never sends
it on its own. See docs/en/developers/erasmus/erasmus.md, "The evaluation committee"."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from .steps import PATH_READERS

# School days the members have to answer, proposed in the minute (editable there).
ANSWER_DAYS = 5


class EmsErasmusCall(models.Model):
    _inherit = 'ems.erasmus.call'

    committee_minute_id = fields.Many2one(
        string="Committee's minute", comodel_name='ems.minute', ondelete='set null', copy=False, index='btree_not_null',
        tracking=True, domain="[('type_kind', '=', 'meeting')]", groups=PATH_READERS,
        help="The minute that names the evaluation committee: \"Prepare the minute\" creates it, or link here the one "
             "already written. The same minute can name the committees of two calls.")
    # Set on publishing since this version: a call already published then gets no reminder.
    committee_asked = fields.Boolean(string="Committee's minute asked for", readonly=True, copy=False)
    committee_difference = fields.Char(string="Committee and minute differ", compute='_compute_committee_difference',
                                       compute_sudo=True, groups=PATH_READERS)
    can_write_minutes = fields.Boolean(string="Can write minutes", compute='_compute_can_write_minutes', groups=PATH_READERS)

    # --- who is in it -------------------------------------------------------------------------

    @api.model
    def _ems_proposed_committee(self, audience):
        """The committee a new call starts with: the latest one of its audience, without whoever
        is no longer at the centre."""
        latest = self.sudo().search([('audience', '=', audience), ('panel_ids', '!=', False)], limit=1)
        return [(0, 0, {'sequence': member.sequence, 'user_id': member.user_id.id, 'post': member.post})
                for member in latest.panel_ids if self._ems_is_at_centre(member.user_id)]

    @api.model
    def _ems_is_at_centre(self, user):
        employees = user.sudo().with_context(active_test=False).employee_ids
        return user.active and (not employees or any(employees.mapped('active')))

    def _ems_committee_employees(self):
        """The members who have an employee record: the ones a minute can convene."""
        return self.env['hr.employee.public'].sudo().search([('user_id', 'in', self.sudo().panel_ids.user_id.ids)])

    def _ems_committee_item(self):
        """The minute's first item: who is in the committee, and why. In the centre's language."""
        self.ensure_one()
        call = self.with_env(self.env['res.company']._ems_centre_env()).sudo()
        return call.env._("Members of the committee: %s", ", ".join(
            f"{member.user_id.name} ({member.post})" if member.post else member.user_id.name for member in call.panel_ids))

    @api.depends_context('lang')
    @api.depends('panel_ids.user_id', 'committee_minute_id.modality', 'committee_minute_id.attendee_ids',
                 'committee_minute_id.absentee_ids')
    def _compute_committee_difference(self):
        """Only against a meeting held by email, which convenes the committee itself: one held in
        person and linked by hand may be of a wider team."""
        for call in self:
            minute, parts = call.committee_minute_id, []
            if minute.modality == 'email':
                convened = minute.attendee_ids | minute.absentee_ids
                if missing := call._ems_committee_employees() - convened:
                    parts.append(_("In the committee but not in the minute: %s.", ", ".join(missing.mapped('name'))))
                if extra := convened - minute.erasmus_call_ids._ems_committee_employees():
                    parts.append(_("In the minute but not in the committee: %s.", ", ".join(extra.mapped('name'))))
            call.committee_difference = " ".join(parts)

    def _ems_committee_state(self):
        """What the minute of each call that has one says of its committee, before it changes."""
        return {call: (call._ems_committee_employees(), call._ems_committee_item())
                for call in self if call.sudo().committee_minute_id}

    @api.model
    def _ems_sync_committee_minute(self, before):
        """The committee changed: while its minute, held by email, is in preparation, so do the people
        it convenes and the item that names them, unless that item was rewritten by hand. `before`:
        `_ems_committee_state` from before the change. Once the thread is open the minute is not touched: the
        step says that they differ."""
        for call, (employees, item) in before.items():
            minute = call.sudo().committee_minute_id
            if minute.state != 'draft' or minute.modality != 'email':
                continue
            now = call._ems_committee_employees()
            removed = employees - minute.erasmus_call_ids._ems_committee_employees()
            added = now - employees - minute.absentee_ids
            minute.write({'attendee_ids': [(3, employee.id) for employee in removed] + [(4, employee.id) for employee in added],
                          'absentee_ids': [(3, employee.id) for employee in removed]})
            minute.agenda_ids.filtered(lambda line: line.name == item).name = call._ems_committee_item()

    @api.depends_context('uid')
    def _compute_can_write_minutes(self):
        self.can_write_minutes = self.env['ems.minute'].sudo(False).has_access('create')

    # --- its minute ---------------------------------------------------------------------------

    def write(self, vals):
        if 'committee_minute_id' not in vals:
            return super().write(vals)
        if not self.env.su and vals['committee_minute_id']:
            minute = self.env['ems.minute'].browse(vals['committee_minute_id'])
            minute.check_access('read')
            if minute.type_kind != 'meeting':
                raise UserError(_("Only the minute of a meeting can name the evaluation committee."))
            if any(call.state == 'draft' for call in self):
                raise UserError(_("The committee's minute comes after the call is published."))
        result = super().write(vals)
        self._ems_queue_path_sync()
        return result

    def action_publish(self):
        result = super().action_publish()
        self.sudo().committee_asked = True
        return result

    def action_open_committee_minute(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'ems.minute', 'res_id': self.sudo().committee_minute_id.id,
                'view_mode': 'form', 'views': [(self.env.ref('ems.view_minute_form').id, 'form')], 'target': 'current'}

    def action_prepare_committee_minute(self):
        """Create the minute, held by email and in preparation, and open it; the one already there
        when there is one. It sends nothing: whoever prepares it reviews it and opens its thread."""
        self.ensure_one()
        self._ems_check_manager()
        # One minute per call, also with two clicks at once: the second one waits here, and Odoo
        # retries it once the first has written the call.
        self.flush_recordset()
        self.env.cr.execute("SELECT id FROM ems_erasmus_call WHERE id = %s FOR UPDATE", [self.id])
        if self.sudo().committee_minute_id:
            return self.action_open_committee_minute()
        self._ems_check_can_prepare_minute()
        employees = self._ems_committee_employees()
        minute = self.env['ems.minute'].with_env(self.env['res.company']._ems_centre_env()).create(
            self._ems_committee_minute_vals(employees))
        self.sudo().committee_minute_id = minute.id
        action = self.action_open_committee_minute()
        names = (self.panel_ids.user_id - employees.user_id).mapped('name') \
            + employees.filtered(lambda employee: not employee.work_email).mapped('name')
        if not names:
            return action
        message = _("They will not get the minute's emails, without an employee record or a work email: %s. The minute "
                    "names them all the same.", ", ".join(names))
        self.sudo().chatter(message)
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'warning', 'sticky': True, 'message': message, 'next': action}}

    def _ems_check_can_prepare_minute(self):
        if self.state == 'draft':
            raise UserError(_("The committee's minute comes after the call is published."))
        if not self.panel_ids:
            raise UserError(_("Add the members of the evaluation committee first."))
        if not self.can_write_minutes:
            raise UserError(self._ems_cannot_write_minutes())
        if not self._ems_committee_minute_type():
            raise UserError(_("No generic type of minute you can start has a section of the kind \"Any other business\", "
                              "which a meeting held by email needs. Ask the quality coordination to add it."))

    @api.model
    def _ems_cannot_write_minutes(self):
        return _("You cannot write minutes in EMS: ask a teacher of the Erasmus+ team to prepare it.")

    def _ems_committee_minute_type(self):
        """The first generic type a meeting held by email can use (ems.minute._check_email_modality)."""
        return self.env['ems.minute.type'].search([
            ('kind', '=', 'meeting'), ('scope_kind', '=', 'generic'),
            ('section_ids.section_id.kind', '=', 'requests')]).filtered('can_start')[:1]

    def _ems_committee_minute_vals(self, employees):
        """In the centre's language. It never names an applicant."""
        call = self.with_env(self.env['res.company']._ems_centre_env())
        env = call.env
        deadline = call.interview_deadline and format_date(env, call._ems_local_date(call.interview_deadline))
        if call.audience == 'staff':
            calendar = env._("Calendar: the mobility plans are rated until %s", deadline) if deadline \
                else env._("Calendar of the plan ratings")
        else:
            calendar = env._("Calendar: the interviews are held and scored until %s", deadline) if deadline \
                else env._("Calendar of the interviews")
        items = [
            call._ems_committee_item(),
            env._("Criteria and rubric of this call"),
            calendar,
            env._("Abstention: whoever is a candidate, or has a conflict of interest with one, says so and does not "
                  "evaluate them"),
        ]
        today = env['ems.datetime_utils'].get_local_today()
        return {
            'type_id': self._ems_committee_minute_type().id, 'scope_choice': 'none', 'modality': 'email',
            'name': env._("Evaluation committee: %s", call.name),
            'reply_deadline': env['resource.calendar.leaves']._ems_nth_school_days([today], ANSWER_DAYS)[0],
            'attendee_ids': [(6, 0, employees.ids)],
            'agenda_ids': [(0, 0, {'sequence': index, 'name': item}) for index, item in enumerate(items, 1)],
        }

    # --- its step on the path ------------------------------------------------------------------

    def _ems_committee_step(self, minute_readable):
        """What `_ems_call_steps` adds right after publishing: a reminder (steps mixin), so the call
        never waits for it. `self` is read as superuser; `minute_readable`: whether the reader of the
        path may open the minute."""
        minute, by, action, count_text = self.committee_minute_id, False, False, False
        if not minute:
            count_text = _("minute to prepare")
            text = _("Prepare the minute that names the committee: EMS fills it in and sends nothing until you open its "
                     "thread.") if self.panel_ids else \
                _("Add its members in Configuration, Evaluation committee, then prepare the minute that names them.")
            action = self.panel_ids and 'action_prepare_committee_minute'
            if action and not self.can_write_minutes:
                text, action = self._ems_cannot_write_minutes(), False
        elif minute.state == 'draft':
            count_text = _("minute in preparation")
            text = _("Review the minute, choose who approves it and open its thread: the members get its email then.")
        elif minute.state == 'to_approve':
            text = _("The minute is waiting for approval.")
            by = minute.approver_employee_id.name or minute.approver_role_id.name or _("whoever approves it")
        elif minute.state == 'meeting' and minute.modality == 'email' and minute.reply_deadline \
                and minute.reply_deadline >= self.env['ems.datetime_utils'].get_local_today():
            text = _("The members answer the minute's thread.")
            by = _("answers until %s", format_date(self.env, minute.reply_deadline))
        else:
            count_text = _("minute to send for approval")
            text = _("Finish the minute and send it for approval.")
        if minute and not by and minute.state != 'approved':
            if minute_readable:
                action = 'action_open_committee_minute'
            elif minute.redactor_employee_id:
                text = f"{text} {_('It is written by %s.', minute.redactor_employee_id.name)}"
        if self.committee_difference:
            text = f"{text} {self.committee_difference}"
            count_text = _("the committee and the minute differ")
        return {
            'key': 'committee', 'block': 'open', 'label': _("Evaluation committee"), 'done': minute.state == 'approved',
            'text': text, 'count_text': count_text, 'by': by, 'action': action,
            # A draft call has none yet; one published before this version, only while it is open.
            'skip': self.state == 'draft' or (self.state == 'closed' and not self.committee_asked and not minute),
            'optional': self.phase == 'finished' or not (self.committee_asked or minute),
            # Before the interviews or the plan ratings start: they do once the call closes.
            'deadline': not by and self.date_close, 'reminder': True,
            'link': minute_readable and (f'/odoo/action-ems.action_minute/{minute.id}', minute.code or minute.name),
        }

    def _ems_sync_path_tasks(self):
        super()._ems_sync_path_tasks()
        self._ems_sync_step_tasks(self.env.ref('ems.mail_activity_erasmus_call_step'))


class EmsErasmusCallPanel(models.Model):
    _inherit = 'ems.erasmus.call.panel'

    @api.model_create_multi
    def create(self, vals_list):
        calls = self.env['ems.erasmus.call'].browse({vals.get('call_id') for vals in vals_list} - {None, False})
        before = calls._ems_committee_state()
        members = super().create(vals_list)
        calls._ems_sync_committee_minute(before)
        return members

    def write(self, vals):
        before = self.call_id._ems_committee_state()
        result = super().write(vals)
        self.call_id._ems_sync_committee_minute(before)
        return result

    def unlink(self):
        calls = self.call_id
        before = calls._ems_committee_state()
        result = super().unlink()
        calls._ems_sync_committee_minute(before)
        return result


class EmsMinute(models.Model):
    _inherit = 'ems.minute'

    erasmus_call_ids = fields.One2many(string="Erasmus+ calls", comodel_name='ems.erasmus.call',
                                       inverse_name='committee_minute_id', groups=PATH_READERS,
                                       help="The calls whose evaluation committee this minute names.")

    def write(self, vals):
        result = super().write(vals)
        if {'state', 'reply_deadline'} & set(vals):
            self.sudo().erasmus_call_ids._ems_queue_path_sync()
        return result

    def unlink(self):
        calls = self.sudo().erasmus_call_ids
        result = super().unlink()
        calls.invalidate_recordset(['committee_minute_id'])
        calls._ems_queue_path_sync()
        return result
