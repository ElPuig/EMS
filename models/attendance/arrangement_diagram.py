import io
import logging
import os

from PIL import Image, ImageDraw, ImageFont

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
SCALE = 2  # drawn at twice the size and shrunk: smooth edges without any renderer
BAND = 44
FONT_DIR = '/usr/share/fonts/truetype/dejavu'
BACKGROUND, BURGUNDY, ORANGE = '#f5f5f5', '#970a2c', '#ef902a'


class EmsArrangementDiagram(models.AbstractModel):
    """The picture of an internal arrangement (issue #991): the group's day as it was (left) and as
    it is now (right), one arrow per lesson that moves, one colour per teacher. Email clients draw
    neither SVG nor `<details>`, so it is a PNG drawn here with Pillow (no external renderer to
    install) that travels inside the message; the text of the message (the teacher's own move, the
    list of moves) is the same information without it."""
    _name = 'ems.arrangement_diagram'
    _description = "Picture of an internal arrangement: the group's day before and after"

    @api.model
    def _build_days(self, covers):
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
    def _has_moves(self, days):
        return any(arrows for _group, _rows, arrows in days)

    @staticmethod
    def _colours(days):
        """One colour per teacher who moves, in the order they first appear."""
        colours = {}
        for _group, _rows, arrows in days:
            for _start, _end, teacher in arrows:
                colours.setdefault(teacher.id, PALETTE[len(colours) % len(PALETTE)])
        return colours

    def _cell_labels(self, cell, hour, subjects, absent=False):
        """`(title, who)` of one hour of the diagram, the same words in the picture of the email
        and on the guard duty board."""
        kind = cell.get('kind')
        who = format_list(self.env, cell['teachers'])
        if absent:
            return f"{hour} · {format_list(self.env, subjects) or '-'}", self.env._("%s (absent)", who)
        if kind == 'none':
            return hour, self.env._("No class")
        if kind == 'manual':
            return hour, cell.get('note') or who
        return (f"{hour} · {format_list(self.env, subjects) or '-'}",
                self.env._("Guard: %s", who) if kind == 'guard' else who)

    @api.model
    def _day_memory(self, day):
        """What the guard duty board's memory of changes shows for `day` (issue #991): the groups
        with an effective internal arrangement, each as its timetable before and after with an
        arrow per lesson that moves, and a summary of the day. False when no arrangement is in
        effect. JSON-safe; only classes of those groups are read."""
        covers = self.env['ems.absence_cover'].sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('cover_type', '=', 'arrangement')]).filtered('is_effective')
        if not covers:
            return False
        course = self.env['ems.course']
        days = self._build_days(covers)
        colours = self._colours(days)
        moves = covers.filtered(lambda cover: cover.arrangement_type in ('swap', 'move'))
        groups = []
        for group, rows, arrows in days:
            arrival = {end: colours[teacher.id] for _start, end, teacher in arrows}
            cells = []
            for row, data in enumerate(rows):
                hour = course._format_report_time(data['slot'][0])
                before, after = data['before'], data['after']
                subjects = after['subjects'] or before['subjects']
                cells.append({
                    'time': hour,
                    'before': dict(zip(('title', 'who'), self._cell_labels(before, hour, before['subjects'], before.get('absent'))),
                                   state='absent' if before.get('absent') else ''),
                    'after': dict(zip(('title', 'who'), self._cell_labels(after, hour, subjects)),
                                  state=after.get('kind') or '', colour=arrival.get(row, '')),
                })
            groups.append({'id': group.id, 'name': group.name, 'rows': cells,
                           'arrows': [{'from': start, 'to': end, 'colour': colours[teacher.id]} for start, end, teacher in arrows]})
        return {
            'groups': groups,
            'summary': {
                'moves': len(self._decisions(moves)),
                'manual': len(covers.filtered(lambda cover: cover.arrangement_type == 'manual')),
                'hours': self._moved_hours(moves),
            },
        }

    @staticmethod
    def _moved_hours(moves):
        """The hours `moves` keep as a normal class instead of a guard teacher, as text: each hour
        of a group once, however many co-teachers or absent teachers it has."""
        return f"{sum(end - start for _group, start, end in {(move.group_id.id, move.hour_from, move.hour_to) for move in moves}):g}"

    @staticmethod
    def _decisions(moves):
        """The distinct moves of `moves`: the covers of one lesson taken to one gap (its co-teachers
        and its absent teachers) are one."""
        return {(cover.group_id.id, cover.hour_from, cover.vacated_hour_from) for cover in moves}

    @api.model
    def _render_png(self, days):
        """The diagram as PNG bytes in the language of the environment, or None when there is no
        move to draw."""
        if not self._has_moves(days):
            return None
        course = self.env['ems.course']
        fonts = self._fonts()
        colours = self._colours(days)
        heights = [BAND + TOP + len(rows) * ROW_HEIGHT + 6 for _group, rows, _arrows in days]
        image = Image.new('RGB', (IMAGE_WIDTH * SCALE, sum(heights) * SCALE), BACKGROUND)
        draw = ImageDraw.Draw(image)
        offset = 0
        for (group, rows, arrows), height in zip(days, heights):
            top = offset + BAND
            draw.rectangle(self._box(0, offset, IMAGE_WIDTH, BAND - 4), fill=BURGUNDY)
            draw.rectangle(self._box(0, offset + BAND - 4, IMAGE_WIDTH, 4), fill=ORANGE)
            draw.text(self._point(LEFT_X, offset + 12), group.name, font=fonts['bold'], fill='#ffffff')
            for x, label in ((LEFT_X, self.env._("ORIGINAL TIMETABLE")), (RIGHT_X, self.env._("NEW TIMETABLE"))):
                draw.text(self._point(x, top + 24), label, font=fonts['bold'], fill=BURGUNDY)
            arrival = {end: colours[teacher.id] for _start, end, teacher in arrows}
            for row, data in enumerate(rows):
                y = top + TOP + row * ROW_HEIGHT
                hour = course._format_report_time(data['slot'][0])
                self._card(draw, fonts, LEFT_X, y, data['before'], hour, data['before']['subjects'], absent=data['before'].get('absent'))
                after = data['after']
                self._card(draw, fonts, RIGHT_X, y, after, hour, after['subjects'] or data['before']['subjects'], colour=arrival.get(row))
            for start, end, teacher in arrows:
                self._arrow(draw, top + TOP, start, end, colours[teacher.id])
            offset += height
        image = image.resize((IMAGE_WIDTH, offset), Image.LANCZOS)
        output = io.BytesIO()
        # Flat colours: a 256-colour palette is the same picture at about 2% of the size.
        image.quantize(colors=256).save(output, format='PNG', optimize=True)
        return output.getvalue()

    @staticmethod
    def _fonts():
        """DejaVu Sans (apt-requirements.txt installs it); Pillow's own font when it is missing."""
        def load(name, size):
            path = os.path.join(FONT_DIR, name)
            try:
                return ImageFont.truetype(path, size * SCALE)
            except OSError:
                _logger.warning("Font %s not found: the arrangement diagram uses Pillow's default one", path)
                return ImageFont.load_default(size * SCALE)
        return {'bold': load('DejaVuSans-Bold.ttf', 13), 'regular': load('DejaVuSans.ttf', 12)}

    @staticmethod
    def _point(x, y):
        return x * SCALE, y * SCALE

    @staticmethod
    def _box(x, y, width, height):
        return x * SCALE, y * SCALE, (x + width) * SCALE - 1, (y + height) * SCALE - 1

    @staticmethod
    def _fit(text, font, width):
        """`text` cut with an ellipsis so that it fits in `width` (already scaled) pixels."""
        if font.getlength(text) <= width:
            return text
        while text and font.getlength(text + '…') > width:
            text = text[:-1]
        return text + '…'

    def _card(self, draw, fonts, x, y, cell, hour, subjects, absent=False, colour=None):
        kind = cell.get('kind')
        outline, fill, width, dashes = '#e3ddde', '#ffffff', 1, None
        if absent:
            outline, fill, width = '#e11d48', '#fbd5dc', 2
        elif kind == 'none':
            outline, fill, dashes = '#9a9a9a', '#eeeeee', (5, 4)
        elif kind == 'guard':
            outline, width, dashes = BURGUNDY, 2, (6, 4)
        elif kind == 'manual':
            outline, fill, width, dashes = '#d4a017', '#fff8d6', 2, (2, 3)
        elif colour:
            outline, width = colour, 3
        title, who = self._cell_labels(cell, hour, subjects, absent)
        box = self._box(x, y, CARD_WIDTH, CARD_HEIGHT)
        draw.rounded_rectangle(box, radius=8 * SCALE, fill=fill, outline=None if dashes else outline, width=width * SCALE)
        if dashes:
            self._dashed_outline(draw, box, 8 * SCALE, outline, width * SCALE, [dash * SCALE for dash in dashes])
        room = (CARD_WIDTH - 24) * SCALE
        draw.text(self._point(x + 12, y + 8), self._fit(title, fonts['bold'], room), font=fonts['bold'], fill='#2f2f2f')
        draw.text(self._point(x + 12, y + 28), self._fit(who, fonts['regular'], room), font=fonts['regular'], fill='#4a4a48')

    @staticmethod
    def _dashed_outline(draw, box, radius, colour, width, dashes):
        """The outline of a rounded box in dashes: straight edges dashed, corners as arcs."""
        left, top, right, bottom = box
        dash, gap = dashes
        for start, end in (((left + radius, top), (right - radius, top)), ((left + radius, bottom), (right - radius, bottom)),
                           ((left, top + radius), (left, bottom - radius)), ((right, top + radius), (right, bottom - radius))):
            length = max(abs(end[0] - start[0]), abs(end[1] - start[1]))
            step = (((end[0] > start[0]) - (end[0] < start[0])), ((end[1] > start[1]) - (end[1] < start[1])))
            position = 0
            while position < length:
                stop = min(position + dash, length)
                draw.line([(start[0] + step[0] * position, start[1] + step[1] * position),
                           (start[0] + step[0] * stop, start[1] + step[1] * stop)], fill=colour, width=width)
                position += dash + gap
        diameter = 2 * radius
        for corner, angles in (((left, top), (180, 270)), ((right - diameter, top), (270, 360)),
                               ((left, bottom - diameter), (90, 180)), ((right - diameter, bottom - diameter), (0, 90))):
            draw.arc((corner[0], corner[1], corner[0] + diameter, corner[1] + diameter), *angles, fill=colour, width=width)

    def _arrow(self, draw, top, start, end, colour):
        x1, x2 = LEFT_X + CARD_WIDTH, RIGHT_X
        y1 = top + start * ROW_HEIGHT + CARD_HEIGHT / 2
        y2 = top + end * ROW_HEIGHT + CARD_HEIGHT / 2
        controls = ((x1, y1), (x1 + 110, y1), (x2 - 110, y2), (x2 - 4, y2))
        points = []
        for step in range(61):
            t = step / 60
            weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t ** 2 * (1 - t), t ** 3)
            points.append(self._point(sum(weight * control[0] for weight, control in zip(weights, controls)),
                                      sum(weight * control[1] for weight, control in zip(weights, controls))))
        draw.line(points, fill=colour, width=3 * SCALE, joint='curve')
        draw.polygon([self._point(x2, y2), self._point(x2 - 10, y2 - 6), self._point(x2 - 10, y2 + 6)], fill=colour)
