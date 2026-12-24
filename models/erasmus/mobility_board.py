# -*- coding: utf-8 -*-
"""Issue #1065 - "Mobilities", one screen: the students by the month they leave, those with no dates
yet, the staff and the groups, each folded in one line, with whose turn each one is. See
docs/en/developers/erasmus/erasmus.md, "Mobilities, one screen"."""

from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.osv import expression
from odoo.tools import format_date

from .group_path import CLOSED_STATES
from .mobility import OPEN_STATES
from .steps import MY_TURNS, PATH_READERS

# What waits for a date and not for somebody: its name already says it all.
DATE_STEPS = ('leave', 'stay')


class EmsErasmusMobility(models.Model):
    _inherit = 'ems.erasmus.mobility'

    @api.model
    def ems_board(self, domain):
        """{'sections': [{'key', 'title', 'summary', 'mine', 'rows'}], 'finished': how many closed ones
        match, 'can_create_group'}. The mobilities are the ones of `domain` (the screen's search) that
        the reader may read; the groups only show with no search, which is about people. Each path is
        read once, whatever the number of rows."""
        if not self.env.su and not self.env.user.has_groups(PATH_READERS):
            raise AccessError(_("Only the Erasmus+ team and the Direction see the mobilities' paths."))
        open_ones = self.search(expression.AND([domain or [], [('state', 'in', OPEN_STATES)]]))
        finished = self.search_count(expression.AND([domain or [], [('state', 'not in', OPEN_STATES)]]))
        students, staff = {}, []
        paths = open_ones._ems_current_steps()
        for mobility in open_ones.sorted(lambda mobility: (
                not mobility.date_start, str(mobility.date_start or ''), mobility.partner_id.name or '')):
            row = self._ems_board_row(mobility, paths[mobility][1], mobility.partner_id.name)
            if mobility.audience == 'staff':
                staff.append(row)
            else:
                month = mobility.date_start and mobility.date_start.replace(day=1)
                students.setdefault(month, []).append(row)
        sections = [self._ems_board_section(
            f'month-{month:%Y-%m}' if month else 'no-dates',
            _("Departure: %s", format_date(self.env, month, date_format='LLLL yyyy')) if month else _("No dates yet"),
            _("1 student.") if len(rows) == 1 else _("%s students.", len(rows)), rows)
            for month, rows in students.items()]
        if staff:
            sections.append(self._ems_board_section(
                'staff', _("Staff"), _("1 person.") if len(staff) == 1 else _("%s people.", len(staff)), staff))
        if not domain:
            groups = self.env['ems.erasmus.group.mobility'].search([('state', 'not in', CLOSED_STATES)])
            paths = groups._ems_current_steps()
            rows = [self._ems_board_row(group, paths[group][1], group.name) for group in groups.sorted(
                lambda group: (not group.stay_start, str(group.stay_start or ''), group.name or ''))]
            sections.append(self._ems_board_section(
                'groups', _("Groups"), _("1 group.") if len(rows) == 1 else _("%s groups.", len(rows)), rows)
                if rows else {'key': 'groups', 'title': _("Groups"), 'summary': _("None under way"), 'mine': 0,
                              'rows': []})
        return {'sections': sections, 'finished': finished,
                'can_create_group': self._ems_can_manage()}

    @api.model
    def _ems_board_row(self, record, step, name):
        """One mobility or group: who, where, and what comes now, with whom it waits for."""
        turn, words = record._ems_step_turn(step)
        text = step['label'] if step else words
        if turn == 'waiting' and step['by'] and step['key'] not in DATE_STEPS:
            text = _("%(step)s · %(who)s", step=text, who=step['by'])
        late = record._ems_step_is_late(step)
        return {
            'id': record.id, 'model': record._name, 'name': name, 'turn': turn, 'late': late,
            'place': ", ".join(filter(None, (record.city, record.country_id.name))) or _("Destination pending"),
            'text': _("%s · late", text) if late else text, 'step': step and step['key']}

    @api.model
    def _ems_board_section(self, key, title, count, rows):
        """The reader's rows first; the line says how many they are or, with none, what is going on."""
        mine = sum(row['turn'] in MY_TURNS for row in rows)
        late = sum(row['late'] for row in rows)
        direction = sum(row['step'] == 'direction' for row in rows)
        if mine:
            state = _("1 is your turn.") if mine == 1 else _("%s are your turn.", mine)
        elif late:
            state = _("1 is late.") if late == 1 else _("%s are late.", late)
        elif direction:
            state = _("1 waits for the Direction.") if direction == 1 else _("%s wait for the Direction.", direction)
        elif all(row['step'] == 'turn' for row in rows):
            state = _("Choosing their destination.")
        else:
            state = _("All up to date.")
        return {'key': key, 'title': title, 'summary': f"{count} {state}", 'mine': mine,
                'rows': sorted(rows, key=lambda row: row['turn'] not in MY_TURNS)}
