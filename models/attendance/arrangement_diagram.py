import io
import logging
import shutil
import subprocess
from html import escape

from PIL import Image

from odoo import api, models
from odoo.tools import format_list

_logger = logging.getLogger(__name__)

# One colour per teacher who moves (issue #991); the absent hours are pink, the free ones grey.
PALETTE = ('#2563eb', '#d97706', '#059669', '#9333ea', '#db2777', '#0891b2')
ROW_HEIGHT = 58
CARD_HEIGHT = ROW_HEIGHT - 8
LEFT_X, RIGHT_X, CARD_WIDTH = 30, 470, 250
TOP = 70
IMAGE_WIDTH = 750
RENDER_TIMEOUT = 30


class EmsArrangementDiagram(models.AbstractModel):
    """The picture of an internal arrangement (issue #991): the group's day as it was (left) and as
    it is now (right), one arrow per lesson that moves, one colour per teacher. Email clients draw
    neither SVG nor `<details>`, so it is rendered to a PNG that the message links; the text of the
    message (the teacher's own move, the list of moves) is the same information without it."""
    _name = 'ems.arrangement_diagram'
    _description = "Picture of an internal arrangement: the group's day before and after"

    @api.model
    def build_days(self, covers):
        """`[(group, rows, arrows)]`: for each group of `covers` (the covers of one decision, siblings
        included), its day with every effective cover of that group applied. `rows` is one
        `{'slot', 'before', 'after'}` per lesson period, each cell a dict (see _cell) or None;
        `arrows` is `[(from row, to row, teacher)]`."""
        covers = covers.sudo()
        day = covers[:1].date
        groups = covers.group_id.sorted('name')
        course = self.env['ems.course']
        # Only the lessons of these groups that weekday: filtered in the search, not afterwards.
        entries = course._get_guard_duty_board_attendance_ids(
            [('dayofweek', '=', str(day.weekday())), ('group_ids', 'in', groups.ids)])
        day_covers = self.env['ems.absence_cover'].sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('group_id', 'in', groups.ids),
            ('cover_type', 'in', ('guard', 'arrangement'))]).filtered('is_effective')
        return [(group, *self._group_day(group, entries, day_covers.filtered(lambda cover: cover.group_id == group)))
                for group in groups]

    @api.model
    def _group_day(self, group, entries, covers):
        by_slot = {}
        for attendance in entries.filtered(lambda attendance: group in attendance.group_ids):
            slot = by_slot.setdefault((attendance.hour_from, attendance.hour_to), {'subjects': [], 'teachers': []})
            for value, key, name in ((attendance.subject_id, 'subjects', attendance.subject_id.name),
                                     (attendance.employee_id, 'teachers', attendance.employee_id.name)):
                if value and name not in slot[key]:
                    slot[key].append(name)
        slots = sorted(by_slot)
        index = {slot: position for position, slot in enumerate(slots)}

        def position(hour_from, hour_to):
            return next((index[slot] for slot in slots if slot[0] < hour_to and hour_from < slot[1]), None)

        before = [self._cell(by_slot[slot]['subjects'], by_slot[slot]['teachers']) for slot in slots]
        after = list(before)
        arrows = []
        for cover in covers.sorted(lambda other: (other.hour_from, other.id)):
            gap = position(cover.hour_from, cover.hour_to)
            if gap is None:
                continue
            before[gap] = dict(before[gap], absent=True)
            if cover.cover_type == 'guard':
                after[gap] = dict(before[gap], absent=False, kind='guard', teachers=[cover.guard_employee_id.name])
            elif cover.arrangement_type == 'manual':
                after[gap] = {'kind': 'manual', 'subjects': [], 'teachers': [cover.guard_employee_id.name] if cover.guard_employee_id else [],
                              'note': cover.message}
            else:
                lesson = position(cover.vacated_hour_from, cover.vacated_hour_to)
                if lesson is None:
                    continue
                moved = by_slot[slots[lesson]]
                after[gap] = self._cell(moved['subjects'], [cover.guard_employee_id.name], kind='moved')
                arrows.append((lesson, gap, cover.guard_employee_id))
                if cover.arrangement_type == 'swap':
                    gap_lesson = by_slot[slots[gap]]
                    after[lesson] = self._cell(gap_lesson['subjects'], [cover.absent_employee_id.name], kind='moved')
                    arrows.append((gap, lesson, cover.absent_employee_id))
                elif after[lesson].get('kind') is None:
                    after[lesson] = {'kind': 'none', 'subjects': [], 'teachers': []}
        rows = [{'slot': slot, 'before': before[row], 'after': after[row]} for row, slot in enumerate(slots)]
        return rows, list(dict.fromkeys(arrows))

    @staticmethod
    def _cell(subjects, teachers, kind=None):
        return {'kind': kind, 'subjects': subjects, 'teachers': teachers, 'absent': False}

    @api.model
    def has_moves(self, days):
        return any(arrows for _group, _rows, arrows in days)

    @api.model
    def render_html(self, days):
        """The HTML page of the diagram, in the language of the environment."""
        course = self.env['ems.course']
        colours = {}
        blocks = []
        for group, rows, arrows in days:
            for _start, _end, teacher in arrows:
                colours.setdefault(teacher.id, PALETTE[len(colours) % len(PALETTE)])
            shapes = [
                f'<text x="{LEFT_X}" y="40" font-size="14" font-weight="700" fill="#970a2c">{escape(self.env._("ORIGINAL TIMETABLE"))}</text>'
                f'<text x="{RIGHT_X}" y="40" font-size="14" font-weight="700" fill="#970a2c">{escape(self.env._("NEW TIMETABLE"))}</text>']
            arrival = {end: colours[teacher.id] for _start, end, teacher in arrows}
            for row, data in enumerate(rows):
                top = TOP + row * ROW_HEIGHT
                title = f"{course._format_report_time(data['slot'][0])} · {format_list(self.env, data['before']['subjects']) or '-'}"
                shapes.append(self._card(LEFT_X, top, data['before'], title, absent=data['before'].get('absent')))
                after = data['after']
                subjects = after['subjects'] or data['before']['subjects']
                title = f"{course._format_report_time(data['slot'][0])} · {format_list(self.env, subjects) or '-'}"
                shapes.append(self._card(RIGHT_X, top, after, title, colour=arrival.get(row)))
            for start, end, teacher in arrows:
                shapes.append(self._arrow(start, end, colours[teacher.id]))
            height = TOP + len(rows) * ROW_HEIGHT + 6
            blocks.append(
                f'<div style="background:#970a2c;border-bottom:4px solid #ef902a;color:#fff;padding:10px 30px;font-weight:700">'
                f'{escape(group.name)}</div>'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{IMAGE_WIDTH}" height="{height}">{"".join(shapes)}</svg>')
        return ('<html><head><meta charset="utf-8"></head><body style="margin:0;background:#f5f5f5;font-family:Arial,sans-serif">'
                f'<div style="width:{IMAGE_WIDTH}px">{"".join(blocks)}</div></body></html>')

    def _card(self, x, top, cell, title, absent=False, colour=None):
        kind = cell.get('kind')
        if absent:
            style = 'fill="#fbd5dc" stroke="#e11d48" stroke-width="1.5"'
        elif kind == 'none':
            style = 'fill="#eeeeee" stroke="#9a9a9a" stroke-dasharray="5 4"'
        elif kind == 'guard':
            style = 'fill="#fff" stroke="#970a2c" stroke-width="2" stroke-dasharray="6 4"'
        elif kind == 'manual':
            style = 'fill="#fff8d6" stroke="#d4a017" stroke-width="2" stroke-dasharray="2 3"'
        elif colour:
            style = f'fill="#fff" stroke="{colour}" stroke-width="2.5"'
        else:
            style = 'fill="#fff" stroke="#e3ddde"'
        who = format_list(self.env, cell['teachers'])
        if absent:
            who = self.env._("%s (absent)", who)
        elif kind == 'none':
            title, who = title.split(' · ')[0], self.env._("No class")
        elif kind == 'guard':
            who = self.env._("Guard: %s", who)
        elif kind == 'manual':
            title, who = title.split(' · ')[0], (cell.get('note') or who)
        return (f'<rect x="{x}" y="{top}" width="{CARD_WIDTH}" height="{CARD_HEIGHT}" rx="8" {style}/>'
                f'<text x="{x + 12}" y="{top + 22}" font-size="13" font-weight="700" fill="#2f2f2f">{escape(title)}</text>'
                f'<text x="{x + 12}" y="{top + 39}" font-size="12" fill="#4a4a48">{escape(who[:42])}</text>')

    @staticmethod
    def _arrow(start, end, colour):
        x1, x2 = LEFT_X + CARD_WIDTH, RIGHT_X
        y1, y2 = TOP + start * ROW_HEIGHT + CARD_HEIGHT / 2, TOP + end * ROW_HEIGHT + CARD_HEIGHT / 2
        return (f'<path d="M{x1} {y1} C{x1 + 110} {y1},{x2 - 110} {y2},{x2 - 4} {y2}" fill="none" stroke="{colour}" stroke-width="3"/>'
                f'<path d="M{x2} {y2} l-10 -6 l0 12z" fill="{colour}"/>')

    @api.model
    def render_png(self, days):
        """The diagram as PNG bytes, or None when it cannot be drawn (wkhtmltoimage missing or
        failing): the message then carries its text alone."""
        binary = shutil.which('wkhtmltoimage')
        if not binary or not self.has_moves(days):
            return None
        try:
            result = subprocess.run(
                [binary, '--quiet', '--width', str(IMAGE_WIDTH), '--format', 'png', '-', '-'],
                input=self.render_html(days).encode(), capture_output=True, timeout=RENDER_TIMEOUT, check=True)
        except (subprocess.SubprocessError, OSError) as error:
            _logger.warning("The arrangement diagram could not be drawn: %s", error)
            return None
        if not result.stdout:
            return None
        # Flat colours: a 256-colour palette is the same picture at about 2% of the size.
        output = io.BytesIO()
        Image.open(io.BytesIO(result.stdout)).convert('RGB').quantize(colors=256).save(output, format='PNG', optimize=True)
        return output.getvalue()
