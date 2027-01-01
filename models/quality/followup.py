# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import format_date

from ..shared.server_flag import server_flag
from .common import EARLIEST_YEAR, IMPORT_FLAG, QUALITY_STATES


class EmsQualityFollowup(models.Model):
    _name = "ems.quality.followup"
    _description = "Follow-up entry: what happened, when, and which state it left the record in."
    _order = "date desc, id desc"

    # Of an agreement or action, or of a quality record (its evolution, issue #889): exactly one.
    action_id = fields.Many2one(string="Action", comodel_name="ems.quality.action", ondelete='cascade', index=True)
    issue_id = fields.Many2one(string="Quality record", comodel_name="ems.quality.issue", ondelete='cascade', index=True)
    date = fields.Date(string="Date", required=True, default=lambda self: self.env['ems.datetime_utils'].get_local_today())
    state = fields.Selection(string="State", selection=QUALITY_STATES, required=True, default='in_progress')
    description = fields.Text(string="What happened", required=True)
    author_employee_id = fields.Many2one(
        string="Written by",
        comodel_name="hr.employee.public",
        default=lambda self: self.env['hr.employee.public'].search([('user_id', '=', self.env.uid)], limit=1),
    )

    @api.constrains('action_id', 'issue_id')
    def _check_owner(self):
        for followup in self:
            followup._ems_check_owner(followup.action_id, followup.issue_id)

    @api.model
    def _ems_check_owner(self, action, issue):
        if bool(action) == bool(issue):
            raise ValidationError(_("A follow-up entry belongs to one agreement or action, or to one quality record."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # The follow-up dialog names what it is about only in its context (the web client does not
            # send a read-only field, nor one the dialog does not show).
            if not vals.get('action_id') and not vals.get('issue_id'):
                vals.update(self.default_get(['action_id', 'issue_id']))
            # An action of a quality record has no follow-up of its own: whatever is reported on it
            # is the record's evolution, whichever screen it comes from.
            issue = self.env['ems.quality.action'].sudo().browse(vals.get('action_id')).issue_id
            if issue and not vals.get('issue_id'):
                vals.update(action_id=False, issue_id=issue.id)
            # Before anything is posted on its owner: the constraint alone runs too late for that.
            self._ems_check_owner(vals.get('action_id'), vals.get('issue_id'))
            # Written by whoever creates it (the field's default), whoever is asked for; a minute (sudo)
            # signs with its writer, and an import leaves it blank.
            if vals.get('author_employee_id') and not self.env.su:
                del vals['author_employee_id']
        issues = self.env['ems.quality.issue'].browse({vals['issue_id'] for vals in vals_list if vals.get('issue_id')})
        with issues._ems_guard_phase():
            followups = super().create(vals_list)
        for followup in followups:
            followup._ems_check_date(followup._ems_siblings().filtered(lambda entry: entry.id < followup.id))
        # An import from a template brings years of evolution: nobody is told of it, and
        # the record's own list already shows it (issue #889).
        importing = server_flag(self.env, IMPORT_FLAG)
        if not importing:
            followups._ems_record_on_agreement()
        # What a minute writes (an agreement done in it, or reviewed) is told once it is approved,
        # with its final wording (ems.minute._ems_announce_agreements).
        if not (importing or server_flag(self.env, 'ems_quality_minute_entry')):
            followups._ems_queue_notices()
        followups._ems_actions()._ems_sync_tasks(announce=False)
        return followups

    def write(self, vals):
        if 'author_employee_id' in vals and not self.env.su and any(
                entry.author_employee_id.id != vals['author_employee_id'] for entry in self):
            raise AccessError(_("Who wrote an entry cannot be changed."))
        moved = self.filtered(lambda entry: entry.date != fields.Date.to_date(vals['date'])) if 'date' in vals else self.browse()
        moved_owner = self if {'action_id', 'issue_id'} & set(vals) else self.browse()
        order = {entry: entry._ems_siblings().sorted(lambda other: (other.date, other.id)) for entry in moved - moved_owner}
        issues = self.issue_id | self.env['ems.quality.issue'].browse(vals.get('issue_id') or [])
        with issues._ems_guard_phase():
            result = super().write(vals)
        for entry in moved_owner:
            entry._ems_check_date(entry._ems_siblings())
        for entry, siblings in order.items():
            position = siblings.ids.index(entry.id)
            entry._ems_check_date(siblings[:position], siblings[position + 1:])
        if {'state', 'date'} & set(vals):
            self._ems_actions()._ems_sync_tasks(announce=False)
        return result

    def unlink(self):
        actions = self._ems_actions()
        result = super().unlink()
        actions.exists()._ems_sync_tasks(announce=False)
        return result

    def _ems_siblings(self):
        """Every entry of the same agreement or record, this one included."""
        self.ensure_one()
        return (self.action_id or self.issue_id).sudo().followup_ids

    def _ems_check_date(self, earlier, later=None):
        """The latest entry sets the state, so an entry's date is a real one, not in the future, and
        keeps the entries in order: not before those `earlier` nor after those `later`. Not checked for
        server code (sudo): what a minute writes carries the meeting's date, whenever it is written up."""
        self.ensure_one()
        if self.env.su:
            return
        today = self.env['ems.datetime_utils'].get_local_today()
        if self.date.year < EARLIEST_YEAR:
            raise ValidationError(_("The date of the entry is wrong: check the year."))
        if self.date > today:
            raise ValidationError(_("The date of the entry cannot be in the future."))
        # A meeting still to come may have left an entry dated ahead: it does not block today's.
        last = max((entry.date for entry in (earlier - self) if entry.date <= today), default=None)
        if last and self.date < last:
            raise ValidationError(_("The entry cannot be dated before one already there, of %s.", format_date(self.env, last)))
        following = min(((later or self.browse()) - self).mapped('date'), default=None)
        if following and self.date > following:
            raise ValidationError(_("The entry cannot be dated after the one that follows it, of %s.", format_date(self.env, following)))

    def _ems_actions(self):
        """The actions whose state these entries drive: their own, or every action of their record."""
        return self.action_id | self.sudo().issue_id.action_ids

    def _ems_record_on_agreement(self):
        """Every entry is kept in the agreement's history, as an internal note: nobody gets an
        email for it, the responsible people hear of it in their daily summary (issue #753). With
        sudo and the writer as author: posting on a record is a write the people reporting progress
        do not have."""
        # Stored text, read by everybody: in the centre's language, not in that of whoever writes it.
        centre_env = self.env['res.company']._ems_centre_env()
        state_labels = dict(self._fields['state']._description_selection(centre_env))
        for followup in self:
            (followup.action_id or followup.issue_id).sudo().message_post(
                body=Markup("<p>%s</p>") % centre_env._("Follow-up (%(state)s): %(description)s",
                                                        state=state_labels.get(followup.state, ''), description=followup.description),
                author_id=self.env.user.partner_id.id,
                subtype_xmlid='mail.mt_note',
            )

    def _ems_queue_notices(self):
        """Each entry reaches the agreement's responsible people in their daily summary, except
        whoever wrote it; an entry of a quality record, the responsible people of its actions, once
        each. Not the people involved: the minutes keep them informed."""
        for followup in self:
            told = self.env.user
            for action in followup._ems_actions().filtered(lambda action: action._ems_is_announced()):
                users = action._ems_responsible_users() - told
                action._ems_queue_notice(users, 'followup', followup)
                told |= users

    @api.depends('date', 'state')
    def _compute_display_name(self):
        state_labels = dict(self._fields['state']._description_selection(self.env))
        for followup in self:
            followup.display_name = f"{followup.date} {state_labels.get(followup.state, '')}".strip()
