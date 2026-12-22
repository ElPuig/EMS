# -*- coding: utf-8 -*-

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .common import QUALITY_STATES


class EmsQualityFollowup(models.Model):
    _name = "ems.quality.followup"
    _description = "Follow-up entry: what happened, when, and which state it left the record in."
    _order = "date desc, id desc"

    # Of an agreement or action, or of a quality record (its evolution, issue #889): exactly one.
    action_id = fields.Many2one(string="Action", comodel_name="ems.quality.action", ondelete='cascade', index=True)
    issue_id = fields.Many2one(string="Quality record", comodel_name="ems.quality.issue", ondelete='cascade', index=True)
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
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
            # An action of a quality record has no follow-up of its own: whatever is reported on it
            # is the record's evolution, whichever screen it comes from.
            issue = self.env['ems.quality.action'].sudo().browse(vals.get('action_id')).issue_id
            if issue and not vals.get('issue_id'):
                vals.update(action_id=False, issue_id=issue.id)
            # Before anything is posted on its owner: the constraint alone runs too late for that.
            self._ems_check_owner(vals.get('action_id'), vals.get('issue_id'))
        followups = super().create(vals_list)
        # The import of the old registries brings years of evolution: nobody is told of it, and
        # the record's own list already shows it (issue #889).
        importing = self.env.context.get('ems_quality_import')
        if not importing:
            followups._ems_record_on_agreement()
        # What a minute writes (an agreement done in it, or reviewed) is told once it is approved,
        # with its final wording (ems.minute._ems_announce_agreements).
        if not (importing or self.env.context.get('ems_quality_minute_entry')):
            followups._ems_queue_notices()
        followups._ems_actions()._ems_sync_tasks(announce=False)
        return followups

    def write(self, vals):
        result = super().write(vals)
        if {'state', 'date'} & set(vals):
            self._ems_actions()._ems_sync_tasks(announce=False)
        return result

    def unlink(self):
        actions = self._ems_actions()
        result = super().unlink()
        actions.exists()._ems_sync_tasks(announce=False)
        return result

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
