# -*- coding: utf-8 -*-

import textwrap

import lxml.html
from pytz import UTC

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext
from odoo.tools.misc import format_date

# How many entries of the recent activity the team reads (the V13 prototype's "Activitat recent").
RECENT_LIMIT = 30
# The longest line of it, cut at a word.
RECENT_LENGTH = 160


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
        """{'now': the one task to do now or False, 'todo': the rest of one's own and, for the team,
        the team's tasks another member holds, 'waiting': what another person or role must do (the
        team reads everyone's) or was postponed, 'upcoming':
        one's tasks that cannot be done yet, only when there is nothing to do, 'joint_review' and
        'recent': the team's only}. Every list comes whole: the screen shows five."""
        today = self.env['ems.datetime_utils'].get_local_today()
        now = fields.Datetime.now()
        is_team = self._ems_is_team()
        Activity = self.env['mail.activity']
        erasmus = self._ems_models()
        own = self._ems_readable(Activity.search([('user_id', '=', self.env.uid), ('res_model', 'in', erasmus)],
                                                 order='date_deadline, id'))
        available_from = self._ems_available_from(own)
        todo, team_todo, waiting, upcoming = [], [], [], []
        for activity in own:
            item = self._ems_activity_item(activity, today)
            start = available_from.get(activity.id, True)
            if self._ems_is_postponed(activity, today):
                waiting.append(self._ems_postponed_item(item, activity))
            elif start is not True and (not start or start > now):
                upcoming.append({**item, 'available_from': start and fields.Datetime.to_string(start)})
            else:
                todo.append(item)
        scores = self._ems_scores(own)
        todo, waiting, upcoming = (self._ems_group_scores(items, scores) for items in (todo, waiting, upcoming))
        self._ems_set_form_views(todo + waiting + upcoming)
        if is_team:
            team_todo, others_waiting, copies = self._ems_others(erasmus, own, today)
            # Postponing one's copy of a team's task postpones the team's.
            for item in todo + waiting + upcoming:
                item['activity_ids'] += [copy for activity_id in item['activity_ids'] for copy in copies.get(activity_id, [])]
            shown = {activity_id for item in todo + team_todo + waiting + others_waiting + upcoming
                     for activity_id in item['activity_ids']}
            waiting += others_waiting + self._ems_waiting_steps(shown)
            waiting.sort(key=lambda item: (item['date'] or '9999', item['key']))
        # Ara toca is one's own task first; the team's tasks held by another member come after.
        queue = todo + team_todo
        rest = sorted(queue[1:], key=lambda item: (item['date'], item['key']))
        return {
            'now': queue[0] if queue else False,
            'todo': rest,
            'waiting': waiting,
            # "Do not overwhelm": what comes only to whoever has nothing to do now.
            'upcoming': upcoming if not queue else [],
            'joint_review': self._ems_joint_review() if is_team else [],
            'recent': self._ems_recent(erasmus) if is_team else [],
        }

    @api.model
    def _ems_activity_item(self, activity, today):
        return {
            'key': f'activity-{activity.id}', 'activity_id': activity.id, 'activity_ids': [activity.id],
            'title': self._ems_task_title(activity.summary or activity.activity_type_id.name, activity.res_name),
            'subtitle': activity.res_name, 'res_model': activity.res_model, 'res_id': activity.res_id,
            'date': str(activity.date_deadline), 'late': activity.date_deadline < today,
            'waiting_for': False, 'postponed_until': False, 'postpone_reason': False,
        }

    @api.model
    def _ems_scores(self, activities):
        """Issue #1054: {activity id: (model, call, evaluator)} of the scores among `activities`: the
        tasks EMS gives an evaluator to score an interview or rate a plan (ems.erasmus.evaluation),
        not one added by hand on the same record. One read per model."""
        records = {model: {record.id: record for record in records.sudo()}
                   for model, records in self._ems_records_by_model(
                       (activity.res_model, activity.res_id) for activity in activities).items()
                   if hasattr(records, '_ems_pending_title')}
        scores = {}
        for activity in activities.filtered(lambda activity: activity.automated and activity.res_model in records):
            evaluation = records[activity.res_model][activity.res_id]
            if evaluation.evaluator_id == activity.user_id:
                scores[activity.id] = activity.res_model, evaluation.application_id.call_id, activity.user_id
        return scores

    @api.model
    def _ems_group_scores(self, items, scores, by_person=False):
        """The rows with the scores of the same kind, call and evaluator in one, at the place of the
        earliest; what is not a score keeps its own row, and so do the ones postponed to another day.
        `by_person` names the evaluator (the others' rows, for the team); without it, the last one of
        one's own left keeps its task's name, which says whose it is."""
        groups = {}
        for item in items:
            score = scores.get(item['activity_id'])
            key = (*score, item['postponed_until'], item['postpone_reason']) if score else item['key']
            groups.setdefault(key, []).append(item)
        rows = []
        for group in groups.values():
            first = group[0]
            score = scores.get(first['activity_id'])
            if not score or (len(group) == 1 and not by_person):
                rows.append(first)
                continue
            model, call, user = score
            row = {**first, 'key': f"scores-{model}-{call.id}-{user.id}-{first['activity_id']}",
                   'activity_ids': [activity_id for item in group for activity_id in item['activity_ids']],
                   'res_ids': [item['res_id'] for item in group],
                   'title': self.env[model]._ems_pending_title(len(group), by_person and user.name),
                   'subtitle': call.display_name}
            if 'available_from' in first:
                row['available_from'] = min(filter(None, (item['available_from'] for item in group)), default=False)
            rows.append(row)
        return rows

    @api.model
    def _ems_set_form_views(self, items):
        """"Continua" opens the form the user's own menu opens: one's own staff application or
        mobility, and a staff call for whoever only reads it as a teacher, in the forms of "My
        participation" (views/erasmus/staff/views.xml); the default ones are the team's, with
        fields a teacher cannot read (e.g. the call's panel). One read per model."""
        forms = {model: self.env.ref(xmlid).id for model, xmlid in (
            ('ems.erasmus.call', 'ems.view_erasmus_call_staff_form'),
            ('ems.erasmus.application', 'ems.view_erasmus_application_staff_form'),
            ('ems.erasmus.mobility', 'ems.view_erasmus_mobility_staff_form'))}
        manager = self._ems_is_team() or self.env.user.has_group('ems.group_head_of_studies')
        staff = set()
        for model, records in self._ems_records_by_model(
                (item['res_model'], item['res_id']) for item in items if item['res_model'] in forms).items():
            if model == 'ems.erasmus.call':
                if not manager:
                    staff.update((model, record_id) for record_id in records.ids)
                continue
            staff.update((model, record.id) for record in records.filtered(
                lambda record: record.audience == 'staff' and self.env.user in record.partner_id.user_ids))
        for item in items:
            item['view_id'] = forms[item['res_model']] if (item['res_model'], item['res_id']) in staff else False

    @api.model
    def _ems_records_by_model(self, pairs):
        """{model: its records} from (model, id) pairs, to read each model once."""
        ids = {}
        for model, record_id in pairs:
            ids.setdefault(model, set()).add(record_id)
        return {model: self.env[model].browse(sorted(record_ids)) for model, record_ids in ids.items()}

    @api.model
    def _ems_readable(self, activities):
        """The tasks on records the user can read: Odoo shows one their own tasks whatever the
        record's rules, but "Continua" opens the record. One check per model."""
        readable = set()
        for model, records in self._ems_records_by_model(
                (activity.res_model, activity.res_id) for activity in activities).items():
            readable.update((model, record_id) for record_id in records.exists()._filtered_access('read').ids)
        return activities.filtered(lambda activity: (activity.res_model, activity.res_id) in readable)

    @api.model
    def _ems_task_key(self, activity):
        """The same task of the same record: a path's step is one task per team member
        (steps._ems_sync_step_tasks), but one row."""
        return activity.res_model, activity.res_id, activity.activity_type_id.id, activity.summary or ''

    @api.model
    def _ems_is_postponed(self, activity, today):
        return bool(activity.ems_postponed_until) and activity.date_deadline > today

    @api.model
    def _ems_postponed_item(self, item, activity):
        return {**item, 'postponed_until': str(activity.date_deadline),
                'postpone_reason': activity.ems_postponed_reason}

    @api.model
    def _ems_others(self, erasmus, own, today):
        """For the team, the others' tasks, one row per record and task whoever holds it, and none
        the user already has: ([to do], [waiting], {own task id: its copies' ids}). A task of the
        team itself, held by another member, is the user's to do too; what another person or role must
        do waits, and so does a score, its evaluator's even in the team (issue #1054)."""
        own_keys = {self._ems_task_key(activity): activity.id for activity in own}
        others = self._ems_readable(self.env['mail.activity'].search(
            [('user_id', 'not in', (False, self.env.uid)), ('res_model', 'in', erasmus)], order='date_deadline, id'))
        scores = self._ems_scores(others)
        groups, copies, waiting_scores = {}, {}, []
        for activity in others:
            key = self._ems_task_key(activity)
            if activity.id in scores:
                item = self._ems_activity_item(activity, today)
                waiting_scores.append(self._ems_postponed_item(item, activity)
                                      if self._ems_is_postponed(activity, today) else item)
            elif key in own_keys:
                copies.setdefault(own_keys[key], []).append(activity.id)
            else:
                groups.setdefault(key, []).append(activity)
        team = self.env['ems.erasmus.call']._ems_erasmus_team()
        labels = self._ems_waiting_labels(others.filtered(lambda activity: activity.id not in scores).user_id)
        todo, waiting = [], self._ems_group_scores(waiting_scores, scores, by_person=True)
        for activities in groups.values():
            first = activities[0]
            item = {**self._ems_activity_item(first, today), 'activity_ids': [activity.id for activity in activities]}
            users = [activity.user_id for activity in activities]
            if self._ems_is_postponed(first, today):
                waiting.append(self._ems_postponed_item(item, first))
            elif any(user in team for user in users):
                todo.append(item)
            else:
                who = list(dict.fromkeys(labels[user] for user in users))
                waiting.append({**item, 'waiting_for': ', '.join(who)})
        return todo, waiting, copies

    @api.model
    def _ems_available_from(self, activities):
        """{activity id: from when it can be done, False if not known yet}, for the models that
        say (`_ems_pending_available_from`, e.g. an interview, scored once it starts). One call
        per model."""
        starts = {model: records.sudo()._ems_pending_available_from()
                  for model, records in self._ems_records_by_model(
                      (activity.res_model, activity.res_id) for activity in activities).items()
                  if hasattr(records, '_ems_pending_available_from')}
        return {activity.id: starts[activity.res_model].get(activity.res_id, True)
                for activity in activities if activity.res_model in starts}

    @api.model
    def _ems_waiting_labels(self, users):
        """{user: who must act}, their role, or "Participant" for a portal user, else their name."""
        # From the most specific role: a Director is a Head of Studies too (ems.group_director implies it).
        roles = (('ems.group_director', _("Direction")), ('ems.group_secretary', _("Secretariat")),
                 ('ems.group_head_of_studies', _("Head of Studies")), ('ems.group_erasmus', _("Erasmus+ team")))
        return {user: next((label for xmlid, label in roles if user.has_group(xmlid)), None)
                or (_("Participant") if user.share else user.name) for user in users}

    @api.model
    def _ems_waiting_steps(self, shown):
        """The calls (#1000), the mobilities, individual and of a group (#1002), and the projects
        (#1017) whose path waits for somebody else: the closing date, the panel, the selected people's answers; a signature, the
        Direction, the family. Not a step somebody's task among the `shown` ones already asks for: one
        thing pending, one row."""
        items = []
        utils = self.env['ems.datetime_utils']
        # Imported here: this module loads before the mobility's (models/erasmus/__init__.py).
        from .mobility import OPEN_STATES
        current_steps = {
            **self.env['ems.erasmus.call'].search([('state', 'in', ('published', 'closed'))])._ems_current_steps(),
            **self.env['ems.erasmus.mobility'].search([('state', 'in', OPEN_STATES)])._ems_current_steps(),
            **self.env['ems.erasmus.group.mobility'].search(
                [('state', 'not in', ('done', 'cancelled'))])._ems_current_steps(),
            **self.env['ems.erasmus.project'].search([])._ems_current_steps()}
        for record, (_steps, current) in current_steps.items():
            # A step of somebody of the staff (`role`) is already a row: their own task.
            if not current or current['state'] != 'blocked' or current.get('role') or \
                    not shown.isdisjoint(record._ems_step_activities(current['key']).ids):
                continue
            deadline = current.get('deadline')
            items.append({
                'key': f"step-{record._name}-{record.id}-{current['key']}", 'activity_id': False,
                'title': current['label'], 'subtitle': record.display_name,
                'res_model': record._name, 'res_id': record.id,
                'date': deadline and str(utils.utc_datetime_to_local(UTC.localize(deadline)).date()) or False,
                'late': False, 'waiting_for': current['by'], 'postponed_until': False, 'postpone_reason': False,
            })
        return items

    @api.model
    def _ems_joint_review_domain(self):
        """The documents of the individual mobilities in preparation not valid yet, except the
        confidential ones. A group mobility's are reviewed together from its own path."""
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
        """The latest messages of the Erasmus+ records the user reads, newest first, one readable
        line each: what was done, on which record, who and when. A team's task marked done for
        every member is one line. A task closed by OdooBot is left out: it is the call's path
        syncing its tasks (call._cron_call_path, a step that changed or ended), not work somebody
        finished."""
        lines, seen = [], set()
        odoobot = self.env.ref('base.partner_root')
        for message in self.env['mail.message'].search(
                [('model', 'in', erasmus), ('message_type', 'in', ('comment', 'notification')), ('body', '!=', False),
                 '|', ('mail_activity_type_id', '=', False), ('author_id', '!=', odoobot.id)],
                order='id desc', limit=RECENT_LIMIT * 3):
            what = self._ems_recent_text(message)
            date = fields.Datetime.to_string(message.date)
            author = message.author_id.name or ''
            key = (message.model, message.res_id, what, author, date[:16])
            if not what or key in seen:
                continue
            seen.add(key)
            lines.append({'id': message.id, 'date': date, 'author': author, 'body': what,
                          'subtitle': message.record_name or '', 'res_model': message.model, 'res_id': message.res_id})
            if len(lines) == RECENT_LIMIT:
                break
        # A message posted without its record's name (e.g. from the portal): read it, one call per model.
        names = {(model, record.id): record.display_name for model, records in self._ems_records_by_model(
            (line['res_model'], line['res_id']) for line in lines if not line['subtitle']).items()
                 for record in records.exists()}
        for line in lines:
            line['subtitle'] = line['subtitle'] or names.get((line['res_model'], line['res_id']), '')
        return lines

    @api.model
    def _ems_task_title(self, task, record_name):
        """A task's name as "Pendent" shows it. EMS names Erasmus+ tasks "Erasmus+: <what>" (a path's
        "Erasmus+: <record>: <step>", steps._ems_sync_step_tasks) so they stand out among other
        areas' tasks in the daily summary and "My activities"; here everything is Erasmus+ and the
        row's second line names the record, so both go, and what is left starts with a capital like
        every other row. Only the shown text: the task keeps its name. The prefix reads the same in
        every language."""
        for prefix in (f"Erasmus+: {record_name}: ", "Erasmus+: "):
            if task.startswith(prefix):
                task = task[len(prefix):]
                return task[:1].upper() + task[1:]
        return task

    @api.model
    def _ems_recent_text(self, message):
        """What the message says, on one line and cut at a word. A task marked done (Odoo's
        mail.message_activity_done) says "Done: <task>", without whom it was assigned to, and the
        task named as in the rows (_ems_task_title)."""
        if message.mail_activity_type_id:
            summary = next(iter(lxml.html.fromstring(message.body).xpath(
                '(//p)[1]/span[preceding-sibling::span[1][normalize-space()=":"]]')), None)
            task = summary is not None and summary.text_content().strip() or message.mail_activity_type_id.name
            text = _("Done: %s", self._ems_task_title(task, message.record_name))
        else:
            text = html2plaintext(message.body).lstrip(' :')
        return textwrap.shorten(' '.join(text.split()), width=RECENT_LENGTH, placeholder='…')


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

    @api.model
    def _ems_task_name(self, activity):
        """The task as "Pendent" names it (no "Erasmus+:"), for the notes its buttons leave: they show
        in "Activitat recent" next to the rows."""
        return self.env['ems.erasmus.pending']._ems_task_title(
            activity.summary or activity.activity_type_id.name, activity.res_name)

    def _ems_note(self, body):
        """A note in each task's record history, by the user, whoever can write on the record: one
        for the copies of a team's task (Pendent's row holds them all)."""
        pending = self.env['ems.erasmus.pending']
        tasks = {}
        for activity in self.sudo():
            tasks.setdefault(pending._ems_task_key(activity), activity)
        for activity in tasks.values():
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
                                          task=self._ems_task_name(activity),
                                          date=format_date(self.env, until), reason=reason))
        self.sudo().write({'date_deadline': until, 'ems_postponed_until': until, 'ems_postponed_reason': reason})

    def action_ems_recover(self):
        self._ems_check_postpone()
        self._ems_note(lambda activity: _("Task \"%s\" brought back.", self._ems_task_name(activity)))
        self.sudo().write({'date_deadline': self.env['ems.datetime_utils'].get_local_today(),
                           'ems_postponed_until': False, 'ems_postponed_reason': False})
