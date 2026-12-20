import base64
import io
import logging
import os

from PIL import Image, ImageDraw, ImageFont

from odoo import api, fields, models
from odoo.tools import format_list

from ..shared.schedule_report_mixin import HOUR_EPSILON
from .absence_coverage import CHANGE_SIDES, COMMUNICATED_NOTICE_STATES
from .guard_duty_board import SHIFT_HOURS

_logger = logging.getLogger(__name__)

# One colour per teacher who moves (issue #991); the absent hours are pink, the free ones grey.
PALETTE = ('#2563eb', '#d97706', '#059669', '#9333ea', '#db2777', '#0891b2')
ROW_GAP = 8
CARD_PADDING = 8
LINE_HEIGHT = 18
MAX_LINES = 2  # per text of a card: the lesson, and who gives it
LEFT_X, RIGHT_X, CARD_WIDTH = 16, 434, 300
TOP = 50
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
    def _build_days(self, covers, shift=None, day=None, groups=None):
        """`[(group, rows, arrows)]`: for each group of `covers` (the covers of one decision, siblings
        included), its day with every effective cover of that group applied. `rows` is one
        `{'slot', 'before', 'after'}` per lesson period, each cell a dict (see _cell) or None;
        `arrows` is `[(from row, to row, teacher)]`. With `shift`, only that shift's hours. The
        board's tab also builds the day of `groups` that have no cover at all (issue #1033): `day`
        is then needed, since there is no cover to read it from."""
        covers = covers.sudo()
        day = day or covers[:1].date
        groups = (covers.group_id | (groups or covers.group_id.browse())).sorted('name')
        course = self.env['ems.course']
        # Only the lessons of these groups that weekday: filtered in the search, not afterwards.
        hours = self._shift_domain(shift)
        entries = course._get_guard_duty_board_attendance_ids(
            [('dayofweek', '=', str(day.weekday())), ('group_ids', 'in', groups.ids)] + hours)
        day_covers = self.env['ems.absence_cover'].sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('group_id', 'in', groups.ids),
            ('cover_type', 'in', ('guard', 'arrangement'))] + hours).filtered('is_effective')
        return [(group, *self._group_day(group, entries, day_covers.filtered(lambda cover: cover.group_id == group)))
                for group in groups]

    @staticmethod
    def _shift_domain(shift):
        """The hours of the board's `shift`, for a search on lessons or covers; everything without one."""
        if not shift:
            return []
        start, end = SHIFT_HOURS[shift]
        return [('hour_from', '>=', start), ('hour_to', '<=', end)]

    @api.model
    def _day_arrangements(self, day, shift=None, area_ids=None, with_guards=False):
        """The internal arrangements in effect on `day` (and, with `with_guards`, the guard
        teachers assigned to a group), narrowed down as the guard duty board is: to its shift and
        to the groups of its areas."""
        cover_types = ('arrangement', 'guard') if with_guards else ('arrangement',)
        covers = self.env['ems.absence_cover'].sudo().search([
            ('date', '=', day), ('state', '=', 'assigned'), ('cover_type', 'in', cover_types), ('group_id', '!=', False),
        ] + self._shift_domain(shift)).filtered('is_effective')
        groups = self._groups_in_scope(covers.group_id, area_ids)
        covers = covers.filtered(lambda cover: cover.group_id in groups)
        return covers

    @api.model
    def _groups_in_scope(self, groups, area_ids=None):
        """The `groups` of the board's areas `area_ids` (all of them when it narrows nothing, see
        _narrowing_area_ids)."""
        course = self.env['ems.course']
        area_ids = course._narrowing_area_ids(area_ids)
        if not area_ids or not groups:
            return groups
        areas = course._guard_duty_group_areas(groups)
        return groups.filtered(lambda group: areas[group.id].id in area_ids)

    @api.model
    def _day_permissions(self, day, shift=None, area_ids=None):
        """`{group: {'entry': change, 'leave': change}}` (issue #1033): what the families of each
        group were told about coming in later or leaving earlier, as the board's change tuples -
        the latest notice that was sent about each side of the day, never a draft nor a change
        taken back to the usual timetable."""
        domain = [('absence_date', '=', day), ('state', 'in', COMMUNICATED_NOTICE_STATES)]
        if shift:
            domain += ['|', ('absence_group_id.shift', '=', shift), ('absence_group_id.shift', '=', False)]
        notices = self.env['ems.notice'].sudo().search(domain, order='id')
        groups = self._groups_in_scope(notices.absence_group_id, area_ids)
        told = {}
        for notice in notices.filtered(lambda notice: notice.absence_group_id in groups):
            for change in notice._absence_change_tuples():
                if CHANGE_SIDES[change[0]] in ('entry', 'leave'):
                    told.setdefault(notice.absence_group_id, {})[CHANGE_SIDES[change[0]]] = change
        permissions = {group: {side: change for side, change in sides.items() if change[0] not in ('normal_entry', 'normal_leave')}
                       for group, sides in told.items()}
        return {group: sides for group, sides in permissions.items() if sides}

    @api.model
    def _build_day(self, day, shift=None, area_ids=None):
        """`(covers, permissions, days)` of what the board's "Changes of the day" tab shows for
        `day`: the arrangements and guards in effect, the permissions told to the families and the
        groups' days (see _build_days) with the permissions applied (see _apply_permissions)."""
        day = fields.Date.to_date(day)
        covers = self._day_arrangements(day, shift, area_ids, with_guards=True)
        permissions = self._day_permissions(day, shift, area_ids)
        days = self._build_days(covers, shift, day, self.env['ems.group'].union(*permissions))
        self._apply_permissions(days, permissions)
        return covers, permissions, days

    def _apply_permissions(self, days, permissions):
        """A group that comes in later or leaves earlier has no class in the lessons before its
        entry or from its leave on: they are not drawn in the new timetable, and the mark that says
        so takes the place of the first of them. The teacher missing from those lessons is the
        reason they are empty, so they are absent in the original one."""
        for group, rows, _arrows in days:
            for side, change in permissions.get(group, {}).items():
                label = self.env['ems.course']._absence_change_label(change)
                if side == 'entry':
                    skipped = [row for row, data in enumerate(rows) if change[0] == 'no_classes' or data['slot'][1] <= change[1] + HOUR_EPSILON]
                else:
                    skipped = [row for row, data in enumerate(rows) if data['slot'][0] >= change[1] - HOUR_EPSILON]
                # A lesson an arrangement already emptied (its teacher gave it elsewhere) is not absent.
                skipped = [row for row in skipped if rows[row]['after'].get('kind') in (None, 'none')]
                for row in skipped:
                    data = rows[row]
                    if data['after'].get('kind') is None:
                        data['before'] = dict(data['before'], absent=True)
                    data['after'] = {'kind': 'skipped', 'subjects': [], 'teachers': [], 'side': side,
                                     'label': label if row == skipped[0] else ''}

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

    def _slot_hours(self, slot):
        """`08:00-09:00`: when a lesson starts and ends, the title of its card."""
        course = self.env['ems.course']
        return f"{course._format_report_time(slot[0])}-{course._format_report_time(slot[1])}"

    def _cell_labels(self, cell, hour, subjects, absent=False):
        """`(title, who)` of one hour of the diagram, the same words in the picture of the email
        and on the guard duty board."""
        kind = cell.get('kind')
        who = format_list(self.env, cell['teachers'])
        if absent:
            return f"{hour} · {format_list(self.env, subjects) or '-'}", self.env._("%s (absent)", who)
        if kind == 'skipped':
            return (('↓ ' if cell['side'] == 'entry' else '↑ ') + cell['label']) if cell['label'] else '', ''
        if kind == 'none':
            return hour, self.env._("No class")
        if kind == 'manual':
            return hour, cell.get('note') or who
        return (f"{hour} · {format_list(self.env, subjects) or '-'}",
                self.env._("Guard: %s", who) if kind == 'guard' else who)

    @api.model
    def _day_memory(self, day, shift=None, area_ids=None):
        """What the guard duty board's "Changes of the day" tab shows for `day`, `shift` and
        `area_ids` (issues #991, #1033): the groups with an effective internal arrangement, an
        assigned guard teacher or a sent permission to come in later or leave earlier, each as its
        timetable before and after with an arrow per lesson that moves, and a summary of the day.
        False when there is none. JSON-safe; only classes of those groups are read."""
        covers, permissions, days = self._build_day(day, shift, area_ids)
        if not days:
            return False
        colours = self._colours(days)
        arrangements = covers.filtered(lambda cover: cover.cover_type == 'arrangement')
        moves = arrangements.filtered(lambda cover: cover.arrangement_type in ('swap', 'move'))
        groups = []
        for group, rows, arrows in days:
            arrival = {end: colours[teacher.id] for _start, end, teacher in arrows}
            cells = []
            for row, data in enumerate(rows):
                hour = self._slot_hours(data['slot'])
                before, after = data['before'], data['after']
                subjects = after['subjects'] or before['subjects']
                cells.append({
                    'time': hour,
                    'before': dict(zip(('title', 'who'), self._cell_labels(before, hour, before['subjects'], before.get('absent'))),
                                   state='absent' if before.get('absent') else ''),
                    'after': dict(zip(('title', 'who'), self._cell_labels(after, hour, subjects)),
                                  state=after.get('kind') or '', colour=arrival.get(row, ''), side=after.get('side', '')),
                })
            groups.append({'id': group.id, 'name': group.name, 'rows': cells,
                           'arrows': [{'from': start, 'to': end, 'colour': colours[teacher.id]} for start, end, teacher in arrows]})
        return {
            'groups': groups,
            'summary': {
                'moves': len(self._decisions(moves)),
                'manual': len(arrangements.filtered(lambda cover: cover.arrangement_type == 'manual')),
                'hours': self._moved_hours(moves),
                'guards': len(covers - arrangements),
                'permissions': sum(len(sides) for sides in permissions.values()),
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
    def _day_images(self, day, shift=None, area_ids=None):
        """The same picture as the email's, one PNG data URI per group of what the board's "Changes
        of the day" tab shows, for its PDF: a group is never cut by a page break."""
        _covers, _permissions, days = self._build_day(day, shift, area_ids)
        colours = self._colours(days)
        return [f"data:image/png;base64,{base64.b64encode(self._draw([group_day], colours)).decode()}"
                for group_day in days]

    @api.model
    def _render_png(self, days):
        """The diagram as PNG bytes in the language of the environment, or None when there is no
        move to draw."""
        if not self._has_moves(days):
            return None
        return self._draw(days, self._colours(days))

    def _draw(self, days, colours):
        fonts = self._fonts()
        layouts = [self._layout(fonts, rows) for _group, rows, _arrows in days]
        heights = [BAND + TOP + sum(height + ROW_GAP for _left, _right, height in layout) + 6 for layout in layouts]
        image = Image.new('RGB', (IMAGE_WIDTH * SCALE, sum(heights) * SCALE), BACKGROUND)
        draw = ImageDraw.Draw(image)
        offset = 0
        for (group, rows, arrows), layout, height in zip(days, layouts, heights):
            top = offset + BAND
            draw.rectangle(self._box(0, offset, IMAGE_WIDTH, BAND - 4), fill=BURGUNDY)
            draw.rectangle(self._box(0, offset + BAND - 4, IMAGE_WIDTH, 4), fill=ORANGE)
            draw.text(self._point(LEFT_X, offset + 12), group.name, font=fonts['bold'], fill='#ffffff')
            for x, label in ((LEFT_X, self.env._("ORIGINAL TIMETABLE")), (RIGHT_X, self.env._("NEW TIMETABLE"))):
                draw.text(self._point(x, top + 20), label, font=fonts['bold'], fill=BURGUNDY)
            arrival = {end: colours[teacher.id] for _start, end, teacher in arrows}
            y, centres = top + TOP, []
            for row, (data, (left, right, card_height)) in enumerate(zip(rows, layout)):
                self._card(draw, fonts, LEFT_X, y, card_height, data['before'], left, absent=data['before'].get('absent'))
                self._card(draw, fonts, RIGHT_X, y, card_height, data['after'], right, colour=arrival.get(row))
                centres.append(y + card_height / 2)
                y += card_height + ROW_GAP
            for start, end, teacher in arrows:
                self._arrow(draw, centres[start], centres[end], colours[teacher.id])
            offset += height
        image = image.resize((IMAGE_WIDTH, offset), Image.LANCZOS)
        output = io.BytesIO()
        # Flat colours: a 256-colour palette is the same picture at about 2% of the size.
        image.quantize(colors=256).save(output, format='PNG', optimize=True)
        return output.getvalue()

    def _layout(self, fonts, rows):
        """Per row, the wrapped `(title lines, who lines)` of both cards and the height they need."""
        room = (CARD_WIDTH - 24) * SCALE
        layout = []
        for data in rows:
            hour = self._slot_hours(data['slot'])
            before, after = data['before'], data['after']
            sides = []
            for cell, subjects, absent in ((before, before['subjects'], before.get('absent')),
                                           (after, after['subjects'] or before['subjects'], False)):
                title, who = self._cell_labels(cell, hour, subjects, absent)
                sides.append((self._wrap(title, fonts['bold'], room), self._wrap(who, fonts['regular'], room)))
            height = 2 * CARD_PADDING + LINE_HEIGHT * max(len(title) + len(who) for title, who in sides)
            layout.append((*sides, height))
        return layout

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

    @classmethod
    def _wrap(cls, text, font, width):
        """`text` in at most MAX_LINES lines of `width` (already scaled) pixels, broken between
        words; only what still does not fit is cut, with an ellipsis."""
        lines, words = [], text.split()
        while words and len(lines) < MAX_LINES - 1:
            count = 1
            while count < len(words) and font.getlength(' '.join(words[:count + 1])) <= width:
                count += 1
            lines.append(cls._fit(' '.join(words[:count]), font, width))
            words = words[count:]
        if words:
            lines.append(cls._fit(' '.join(words), font, width))
        return lines

    @staticmethod
    def _fit(text, font, width):
        """`text` cut with an ellipsis so that it fits in `width` (already scaled) pixels."""
        if font.getlength(text) <= width:
            return text
        while text and font.getlength(text + '…') > width:
            text = text[:-1]
        return text + '…'

    def _card(self, draw, fonts, x, y, height, cell, labels, absent=False, colour=None):
        kind = cell.get('kind')
        if kind == 'skipped' and not cell['label']:
            return  # a lesson nobody gives: nothing is drawn, the mark of its first one says why
        outline, fill, width, dashes = '#e3ddde', '#ffffff', 1, None
        if absent:
            outline, fill, width = '#e11d48', '#fbd5dc', 2
        elif kind == 'skipped':
            outline, fill, width = ORANGE, '#fdeedc', 2
        elif kind == 'none':
            outline, fill, dashes = '#9a9a9a', '#eeeeee', (5, 4)
        elif kind == 'guard':
            outline, width, dashes = BURGUNDY, 2, (6, 4)
        elif kind == 'manual':
            outline, fill, width, dashes = '#d4a017', '#fff8d6', 2, (2, 3)
        elif colour:
            outline, width = colour, 3
        box = self._box(x, y, CARD_WIDTH, height)
        draw.rounded_rectangle(box, radius=8 * SCALE, fill=fill, outline=None if dashes else outline, width=width * SCALE)
        if dashes:
            self._dashed_outline(draw, box, 8 * SCALE, outline, width * SCALE, [dash * SCALE for dash in dashes])
        line = y + CARD_PADDING
        for texts, font, fill in zip(labels, (fonts['bold'], fonts['regular']), ('#2f2f2f', '#4a4a48')):
            for text in texts:
                draw.text(self._point(x + 12, line), text, font=font, fill=fill)
                line += LINE_HEIGHT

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

    def _arrow(self, draw, y1, y2, colour):
        x1, x2 = LEFT_X + CARD_WIDTH, RIGHT_X
        controls = ((x1, y1), (x1 + 60, y1), (x2 - 60, y2), (x2 - 4, y2))
        points = []
        for step in range(61):
            t = step / 60
            weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t ** 2 * (1 - t), t ** 3)
            points.append(self._point(sum(weight * control[0] for weight, control in zip(weights, controls)),
                                      sum(weight * control[1] for weight, control in zip(weights, controls))))
        draw.line(points, fill=colour, width=3 * SCALE, joint='curve')
        draw.polygon([self._point(x2, y2), self._point(x2 - 10, y2 - 6), self._point(x2 - 10, y2 + 6)], fill=colour)
