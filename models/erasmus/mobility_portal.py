# -*- coding: utf-8 -*-

from odoo import _, models
from odoo.tools import format_date


def portal_task(today, kind, deadline=False, **values):
    """One thing the portal asks of a participant (the cards and the hero read it)."""
    return {'kind': kind, 'line': False, 'week': False, 'url': False, 'survey': False, **values,
            'deadline': deadline, 'late': bool(deadline) and deadline < today}


def portal_period(env, start, end):
    """"29 March - 12 April 2027", as the hero and the strip under it write dates."""
    if not (start and end):
        return _("Dates to be confirmed")
    return f"{format_date(env, start, date_format='d MMMM')} - {format_date(env, end, date_format='d MMMM yyyy')}"


class EmsErasmusApplicationDocument(models.Model):
    _inherit = 'ems.erasmus.application.document'

    def _ems_portal_todo_state(self):
        """`todo_state`, telling a group mobility's lines apart too: the team's to upload first, or
        only for the return (`todo_state` does that for an internship mobility only)."""
        self.ensure_one()
        group = self.group_mobility_id
        if self.mobility_id or not group or self.todo_state != 'missing':
            return self.todo_state
        if self.handled_by == 'team' or self.handled_by == 'team_to_sign' and not self.prepared_attachment_ids:
            return 'waiting_team'
        today = self.env['ems.datetime_utils'].get_local_today()
        if self.stage == 'return' and group.state not in ('return', 'done') \
                and not (group.stay_end and group.stay_end < today):
            return 'not_yet'
        return self.todo_state

    def _ems_portal_tasks(self, partner):
        """The documents of `self` waiting for `partner`, to sign or to hand in, in the record's order."""
        today = self.env['ems.datetime_utils'].get_local_today()
        tasks = []
        for line in self.sorted(lambda line: (line.file_category or '', line.sequence, line.id)):
            url = line._ems_portal_sign_url(partner)
            if url:
                tasks.append(portal_task(today, 'sign', line=line, url=url, deadline=line.deadline))
            elif line._ems_portal_todo_state() in ('missing', 'needs_change') and line.handled_by != 'team' \
                    and line._ems_is_open() \
                    and (line.handled_by != 'team_to_sign' or line.prepared_attachment_ids):
                tasks.append(portal_task(today, 'document', line=line, deadline=line.deadline))
        return tasks


class EmsErasmusMobility(models.Model):
    """Issue #1066 - what the portal asks of a participant, in order: one list, so the hero and what is
    open below it always speak of the same thing. Whose turn it is comes from EMS's own states
    (commitment pending, the document's `todo_state`, the electronic signature, the EU Survey...)."""
    _inherit = 'ems.erasmus.mobility'

    def _ems_portal_phase(self):
        """'choosing', 'cancelled', 'done', or 'before', 'stay' and 'after' the stay while preparing."""
        self.ensure_one()
        if self.state != 'preparing':
            return self.state
        today = self.env['ems.datetime_utils'].get_local_today()
        if self.date_end and self.date_end < today:
            return 'after'
        return 'stay' if self.date_start and self.date_start <= today else 'before'

    def _ems_portal_tasks(self):
        """What the participant has to do now, most urgent kind first: [{'kind', 'line', 'week',
        'deadline', 'late', 'url', 'survey'}]. Before leaving: the commitment letter, then the documents. During
        the stay the weekly self-assessment comes first; after it, the EU Survey."""
        self.ensure_one()
        phase = self._ems_portal_phase()
        if phase not in ('before', 'stay', 'after', 'done'):
            return []
        today = self.env['ems.datetime_utils'].get_local_today()

        def task(kind, deadline=False, **values):
            return portal_task(today, kind, deadline, **values)
        tasks = []
        if self.state == 'preparing':
            if self.commitment_pending:
                tasks.append(task('commitment'))
            tasks += self.document_ids._ems_portal_tasks(self.partner_id)
        weeks = [task('self_assessment', week=week) for week in self._ems_self_assessments_open()]
        if phase == 'stay':
            tasks = weeks + tasks
        else:
            tasks += weeks
        if phase == 'after' and self._ems_eu_survey_open() and self.eu_survey_state == 'pending':
            tasks.insert(0, task('eu_survey', deadline=self.eu_survey_deadline))
        survey = self.partner_id._ems_erasmus_satisfaction_pending().filtered(
            lambda survey: survey.sudo().mobility_id == self)[:1]
        if survey:
            tasks.append(task('satisfaction', survey=survey))
        return tasks

    def _ems_portal_next(self):
        """The progress's next step for a mobility already defined: (text, deadline, level, task kind)."""
        tasks = self._ems_portal_tasks()
        if tasks:
            first = tasks[0]
            kind, deadline = first['kind'], first['deadline']
            if kind == 'commitment':
                text = _("Accept and sign your commitment letter.")
            elif kind == 'sign':
                text = _("Sign the documents waiting for you.")
            elif kind == 'document':
                missing = [task for task in tasks if task['kind'] == 'document']
                text = _("Upload the documents still missing from your record (%s).", len(missing))
                deadline = min((task['deadline'] for task in missing if task['deadline']), default=False)
            elif kind == 'self_assessment':
                text = _("Fill in this week's self-assessment.") if self._ems_portal_phase() == 'stay' \
                    else _("Fill in your pending self-assessments.")
            elif kind == 'eu_survey':
                text = _("Answer the EU Survey and tell us here.")
            else:
                text = _("Tell us how your stay went.")
            return text, deadline, 'warning', kind
        phase = self._ems_portal_phase()
        if phase == 'done':
            return _("Your mobility is closed. Thank you for taking part!"), False, 'success', ''
        if phase == 'after':
            return _("The Erasmus team will close your mobility once your record is complete."), False, 'info', ''
        if phase == 'stay':
            return _("Enjoy your stay!"), False, 'success', ''
        if self.commitment_guardian_pending:
            return _("Your family has to sign your commitment letter too."), False, 'info', ''
        return _("Your record is up to date. Get ready for your stay!"), self.date_start, 'success', ''

    def _ems_portal_city(self):
        self.ensure_one()
        return (self.city or self.destination_id.city or self.country_id.name or self.destination_id.name
                or False)

    def _ems_portal_dates(self):
        self.ensure_one()
        return portal_period(self.env, self.date_start, self.date_end)

    def _ems_portal_hero(self):
        """The hero's words for a mobility already defined, or cancelled: {'kicker', 'title', 'city'
        (the title is a place), 'dates', 'quiet' (the sentence under it repeats what the page shows),
        'task' (the kind of the first thing asked for)}."""
        self.ensure_one()
        phase = self._ems_portal_phase()
        if phase == 'cancelled':
            return {'kicker': _("Closed"), 'title': _("Mobility cancelled"), 'city': False, 'dates': False,
                    'quiet': False, 'task': ''}
        tasks = self._ems_portal_tasks()
        kind = tasks[0]['kind'] if tasks else ''
        city = self._ems_portal_city()
        place = {'title': city or _("Your mobility"), 'city': bool(city),
                 'dates': self._ems_portal_dates() if city else _("Destination to be confirmed"), 'task': kind}
        if phase == 'before':
            return {**place, 'kicker': _("Your mobility") if city else False, 'quiet': bool(tasks)}
        if phase == 'stay':
            return {**place, 'kicker': _("Your stay"), 'quiet': False}
        if not tasks:
            return {**place, 'kicker': _("All done"), 'quiet': False}
        line = tasks[0]['line']
        title = line.name if line else {
            'commitment': _("Sign your commitment letter"), 'eu_survey': _("Answer the EU Survey"),
            'self_assessment': _("Your self-assessments"), 'satisfaction': _("Tell us how your stay went"),
        }[kind]
        return {'kicker': _("Over to you"), 'title': title, 'city': False, 'dates': False, 'quiet': True,
                'task': kind}
