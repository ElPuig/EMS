# -*- coding: utf-8 -*-

from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext
from odoo.tools.misc import format_date

# How many entries of the recent activity the team reads (the V13 prototype's "Activitat recent").
RECENT_LIMIT = 30


class EmsErasmusPending(models.AbstractModel):
    """Issue #1001 - "Pendent", the first entry of Erasmus+: what each person has to do now.

    It keeps no data of its own (an abstract model, no table): get_pending() builds it when the
    screen opens, from the Erasmus+ records' tasks (native mail.activity, which every process
    already schedules) and the call's path (#1000, ems.erasmus.steps.mixin), read as the user so
    the record rules decide what they see. The web client (static/src/js/backend/erasmus_pending.js)
    only paints it. See docs/en/developers/erasmus/erasmus.md, "Pendent".

    Why not native: Odoo's "My Activities" lists every app's tasks as one flat list, with no idea
    of whose turn it is, of a task that cannot be done yet, or of the path's steps that wait for
    somebody else; and the systray's counter is the "big global counter" the issue's rule rejects.
    The data stays native: the screen only arranges it."""
    _name = 'ems.erasmus.pending'
    _description = 'Erasmus+ pending work'

    @api.model
    def _ems_models(self):
        """The Erasmus+ models with tasks (mail.activity.mixin)."""
        return [name for name, model in self.env.registry.items()
                if name.startswith('ems.erasmus.') and not model._abstract and not model._transient
                and 'activity_ids' in model._fields]

    @api.model
    def _ems_is_team(self):
        return self.env['ems.erasmus.application']._ems_can_manage()

    @api.model
    def get_pending(self):
        """{'now': the one task to do now or False, 'todo': the rest of one's own, 'waiting':
        what waits for somebody else (the team reads everyone's) or was postponed, 'upcoming':
        one's tasks that cannot be done yet, only when there is nothing to do, 'joint_review' and
        'recent': the team's only}. Every list comes whole: the screen shows five."""
        today = self.env['ems.datetime_utils'].get_local_today()
        now = fields.Datetime.now()
        is_team = self._ems_is_team()
        Activity = self.env['mail.activity']
        erasmus = self._ems_models()
        own = Activity.search([('user_id', '=', self.env.uid), ('res_model', 'in', erasmus)],
                              order='date_deadline, id')
        available_from = self._ems_available_from(own)
        todo, waiting, upcoming = [], [], []
        for activity in own:
            item = self._ems_activity_item(activity, today)
            start = available_from.get(activity.id, True)
            if activity.ems_postponed_until and activity.date_deadline > today:
                waiting.append({**item, 'postponed_until': str(activity.date_deadline),
                                'postpone_reason': activity.ems_postponed_reason})
            elif start is not True and (not start or start > now):
                upcoming.append({**item, 'available_from': start and fields.Datetime.to_string(start)})
            else:
                todo.append(item)
        if is_team:
            others = Activity.search([('user_id', 'not in', (False, self.env.uid)), ('res_model', 'in', erasmus)],
                                     order='date_deadline, id')
            labels = self._ems_waiting_labels(others.user_id)
            waiting += [{**self._ems_activity_item(activity, today), 'waiting_for': labels[activity.user_id]}
                        for activity in others]
            waiting += self._ems_waiting_steps()
            waiting.sort(key=lambda item: (item['date'] or '9999', item['key']))
        return {
            'now': todo[0] if todo else False,
            'todo': todo[1:],
            'waiting': waiting,
            # "Do not overwhelm": what comes only to whoever has nothing to do now.
            'upcoming': upcoming if not todo else [],
            'joint_review': self._ems_joint_review() if is_team else [],
            'recent': self._ems_recent(erasmus) if is_team else [],
        }

    @api.model
    def _ems_activity_item(self, activity, today):
        title = activity.summary or activity.activity_type_id.name
        # A path's task is named "Erasmus+: <record>: <step>" (steps._ems_sync_step_tasks), for the
        # daily summary; here the record is the row's second line already.
        prefix = f"Erasmus+: {activity.res_name}: "
        return {
            'key': f'activity-{activity.id}', 'activity_id': activity.id,
            'title': title[len(prefix):] if title.startswith(prefix) else title,
            'subtitle': activity.res_name, 'res_model': activity.res_model, 'res_id': activity.res_id,
            'date': str(activity.date_deadline), 'late': activity.date_deadline < today,
            'waiting_for': False, 'postponed_until': False, 'postpone_reason': False,
        }

    @api.model
    def _ems_available_from(self, activities):
        """{activity id: from when it can be done, False if not known yet}, for the models that
        say (`_ems_pending_available_from`, e.g. an interview, scored once it starts). One call
        per model."""
        result = {}
        by_model = {}
        for activity in activities:
            by_model.setdefault(activity.res_model, []).append(activity)
        for model, model_activities in by_model.items():
            Model = self.env[model]
            if not hasattr(Model, '_ems_pending_available_from'):
                continue
            starts = Model.browse([activity.res_id for activity in model_activities]).sudo()._ems_pending_available_from()
            result.update({activity.id: starts.get(activity.res_id, True) for activity in model_activities})
        return result

    @api.model
    def _ems_waiting_labels(self, users):
        """{user: who must act}, their role, or "Participant" for a portal user, else their name."""
        # From the most specific role: a Director is a Head of Studies too (ems.group_director implies it).
        roles = (('ems.group_director', _("Direction")), ('ems.group_secretary', _("Secretariat")),
                 ('ems.group_head_of_studies', _("Head of Studies")), ('ems.group_erasmus', _("Erasmus+ team")))
        return {user: next((label for xmlid, label in roles if user.has_group(xmlid)), None)
                or (_("Participant") if user.share else user.name) for user in users}

    @api.model
    def _ems_waiting_steps(self):
        """The calls whose path waits for somebody else (#1000): the closing date, the panel, the
        selected people's answers."""
        items = []
        utils = self.env['ems.datetime_utils']
        calls = self.env['ems.erasmus.call'].search([('state', 'in', ('published', 'closed'))])
        for call, (_steps, current) in calls._ems_current_steps().items():
            if not current or current['state'] != 'blocked':
                continue
            deadline = current.get('deadline')
            items.append({
                'key': f"step-{call.id}-{current['key']}", 'activity_id': False,
                'title': current['label'], 'subtitle': call.display_name,
                'res_model': call._name, 'res_id': call.id,
                'date': deadline and str(utils.utc_datetime_to_local(UTC.localize(deadline)).date()) or False,
                'late': False, 'waiting_for': current['by'], 'postponed_until': False, 'postpone_reason': False,
            })
        return items

    @api.model
    def _ems_joint_review_domain(self):
        """The documents of the individual mobilities in preparation not valid yet, except the
        confidential ones (the group mobilities' are #1016)."""
        return [('mobility_id.state', '=', 'preparing'), ('stage', '=', 'preparation'),
                ('confidential', '=', False), ('review_state', '!=', 'valid')]

    @api.model
    def _ems_joint_review(self):
        """[{'name', 'count', 'mobility_ids'}], one per type of document, in the call's order. One
        grouped query."""
        groups = {}
        for document, mobility, count in self.env['ems.erasmus.application.document']._read_group(
                self._ems_joint_review_domain(), ['call_document_id', 'mobility_id'], ['__count']):
            group = groups.setdefault(document.name, {
                'name': document.name, 'count': 0, 'mobility_ids': [], 'sequence': document.sequence})
            group['count'] += count
            if mobility.id not in group['mobility_ids']:
                group['mobility_ids'].append(mobility.id)
        return [{key: value for key, value in group.items() if key != 'sequence'}
                for group in sorted(groups.values(), key=lambda group: (group['sequence'], group['name']))]

    @api.model
    def action_remind_documents(self, name):
        """"Recorda al lot": one reminder to every participant who still has to hand in (or correct)
        the document `name`, the mobility's own email (action_notify_documents). Returns how many."""
        if not self._ems_is_team():
            raise AccessError(_("Only the Erasmus+ team reminds the participants of their documents."))
        lines = self.env['ems.erasmus.application.document'].search(
            self._ems_joint_review_domain() + [('call_document_id.name', '=', name)])
        mobilities = lines.mobility_id.filtered(
            lambda mobility: name in mobility._ems_documents_to_correct().mapped('name'))
        if mobilities:
            mobilities.action_notify_documents()
        return len(mobilities)

    @api.model
    def _ems_recent(self, erasmus):
        """The latest messages of the Erasmus+ records the user reads, newest first."""
        messages = self.env['mail.message'].search(
            [('model', 'in', erasmus), ('message_type', 'in', ('comment', 'notification')), ('body', '!=', False)],
            order='id desc', limit=RECENT_LIMIT)
        return [{
            'id': message.id, 'date': fields.Datetime.to_string(message.date),
            'author': message.author_id.name or '', 'subtitle': message.record_name or '',
            'body': html2plaintext(message.body or '').strip(),
            'res_model': message.model, 'res_id': message.res_id,
        } for message in messages]


class MailActivity(models.Model):
    """Issue #1001: an Erasmus+ task postponed with a date and a reason (the V13 prototype's
    "Ajorna"), shown in "En espera" until that date, when it comes back on its own; "Recupera"
    brings it back before. The native date change (the due date moves, so the daily summary
    leaves it until then) plus a note in the record's history; the two fields only say it was
    postponed, and why, which the due date alone cannot. Every other app's tasks keep them empty."""
    _inherit = 'mail.activity'

    ems_postponed_until = fields.Date(string="Postponed until", readonly=True, copy=False)
    ems_postponed_reason = fields.Char(string="Reason for postponing", readonly=True, copy=False)

    def _ems_check_postpone(self):
        if any(activity.res_model not in self.env['ems.erasmus.pending']._ems_models() for activity in self):
            raise UserError(_("Only an Erasmus+ task can be postponed with a reason."))
        if not self.env['ems.erasmus.pending']._ems_is_team() and any(
                activity.user_id != self.env.user for activity in self):
            raise AccessError(_("Only whoever has the task, or the Erasmus+ team, can postpone it."))

    def _ems_note(self, body):
        """A note in each task's record history, by the user, whoever can write on the record."""
        for activity in self.sudo():
            self.env[activity.res_model].browse(activity.res_id).sudo().message_post(
                body=body(activity), subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)

    def action_ems_postpone(self, until, reason):
        self._ems_check_postpone()
        until = fields.Date.to_date(until)
        reason = (reason or '').strip()
        if not until or until <= self.env['ems.datetime_utils'].get_local_today():
            raise UserError(_("Postpone it to a later day."))
        if not reason:
            raise UserError(_("Say why it is postponed."))
        self._ems_note(lambda activity: _("Task \"%(task)s\" postponed until %(date)s: %(reason)s",
                                          task=activity.summary or activity.activity_type_id.name,
                                          date=format_date(self.env, until), reason=reason))
        self.sudo().write({'date_deadline': until, 'ems_postponed_until': until, 'ems_postponed_reason': reason})

    def action_ems_recover(self):
        self._ems_check_postpone()
        self._ems_note(lambda activity: _("Task \"%s\" brought back.",
                                          activity.summary or activity.activity_type_id.name))
        self.sudo().write({'date_deadline': self.env['ems.datetime_utils'].get_local_today(),
                           'ems_postponed_until': False, 'ems_postponed_reason': False})
