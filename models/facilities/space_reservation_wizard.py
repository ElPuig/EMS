# -*- coding: utf-8 -*-

from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date


class EmsSpaceReservationWizard(models.TransientModel):
    """Reserving a space (issue #475). Two ways in, both reading the same answer
    ('ems.space._get_space_busy()'):
    - by date: a day, a start and an end -> the spaces that are free (recomputed at every change), to
      choose one;
    - by space: a space -> its week as a grid (what holds it, when it is free), where the slot is
      chosen by dragging over a free time (or typing it)."""
    _name = "ems.space_reservation_wizard"
    _description = "Reserve a space: by date (the free spaces) or by space (when it is free)."
    _inherit = ['ems.datetime_utils']

    mode = fields.Selection(
        string="Search by", selection=[('date', "Date: which spaces are free"), ('space', "Space: when it is free")],
        required=True, default='date')

    # By date.
    # By default the next full hour, for an hour (tomorrow at 10:00 once the day is over), so the
    # wizard never opens on a time gone by.
    date = fields.Date(string="Day", default=lambda self: self._default_slot()[0])
    start_time = fields.Float(string="Start", required=True, default=lambda self: self._default_slot()[1])
    end_time = fields.Float(string="End", required=True, default=lambda self: self._default_slot()[1] + 1.0)
    duration = fields.Float(string="Duration", compute="_compute_duration", help="In hours.")
    space_type_id = fields.Many2one(
        string="Type", comodel_name="ems.space_type", domain="[('reservable', '=', True)]",
        help="Narrows the spaces looked at to those of this type.")
    reason = fields.Char(string="Reason")
    # Recomputed by the form at every change of the day, the hours or the type: no search button.
    free_space_ids = fields.Many2many(
        string="Free spaces", comodel_name="ems.space", compute="_compute_free_space_ids",
        help="The reservable spaces (of the type chosen) that nothing holds at that time.")
    # Kept while the space is still free for what is typed, dropped when it is not.
    chosen_space_id = fields.Many2one(
        string="Chosen space", comodel_name="ems.space", compute="_compute_chosen_space_id", store=True,
        readonly=False)

    # By space. Its own slot fields, so each mode lays out its form on its own.
    space_id = fields.Many2one(string="Space", comodel_name="ems.space", domain="[('reservable', '=', True)]")
    # Only hosts the week grid (widget ems_space_week_grid), which loads itself once there is a space.
    show_grid = fields.Boolean(string="Show the occupation", compute="_compute_show_grid")
    space_day = fields.Date(string="Day to reserve")
    space_start = fields.Float(string="Start of the slot", default=10.0)
    space_end = fields.Float(string="End of the slot", default=11.0)
    space_reason = fields.Char(string="Reason of the reservation")

    @api.depends('start_time', 'end_time')
    def _compute_duration(self):
        for wizard in self:
            wizard.duration = wizard.end_time - wizard.start_time

    @api.depends('mode', 'date', 'start_time', 'end_time', 'space_type_id')
    def _compute_free_space_ids(self):
        for wizard in self:
            wizard.free_space_ids = wizard._free_spaces()

    @api.depends('mode', 'date', 'start_time', 'end_time', 'space_type_id')
    def _compute_chosen_space_id(self):
        for wizard in self:
            # By id: in the form's onchange the chosen space comes as a new record (its _origin is the real one).
            if wizard.chosen_space_id._origin.id not in wizard.free_space_ids._origin.ids:
                wizard.chosen_space_id = False

    @api.depends('space_id')
    def _compute_show_grid(self):
        for wizard in self:
            wizard.show_grid = bool(wizard.space_id)

    @api.model
    def _default_slot(self):
        """(day, start hour) the wizard opens on: the next full hour of today, or tomorrow at 10:00."""
        now = self.get_local_datetime()
        if now.hour + 1 <= 22:
            return now.date(), float(now.hour + 1)
        return now.date() + timedelta(days=1), 10.0

    @api.onchange('mode', 'date', 'start_time', 'space_day', 'space_start')
    def _onchange_slot_not_past(self):
        """A day and a start typed by hand that have already begun are refused on the spot, in either
        mode (the grid already refuses them when dragging): the day is cleared, so nothing is offered
        or drawn and Reserve stays disabled."""
        day_field, start_time = ('date', self.start_time) if self.mode == 'date' else ('space_day', self.space_start)
        day = self[day_field]
        if not day or self._utc_at(day, start_time) >= fields.Datetime.now():
            return None
        self[day_field] = False
        return {'warning': {'title': _("Reserve a space"), 'message': self._past_message()}}

    @api.onchange('mode', 'space_id', 'space_day', 'space_start', 'space_end')
    def _onchange_slot_free(self):
        """By space: a slot typed by hand over a time the space is already held (a class, a duty, a
        reservation) is refused on the spot, like the grid does when dragging: the day is cleared, so
        nothing stays chosen and Reserve is disabled. The server refuses it too when reserving."""
        if self.mode != 'space' or not self.space_id or not self.space_day or not 0 <= self.space_start < self.space_end <= 24:
            return None
        message = self.space_id._not_free_message(*self._slot(self.space_day, self.space_start, self.space_end))
        if not message:
            return None
        self.space_day = False
        return {'warning': {'title': _("Reserve a space"), 'message': message}}

    @api.model
    def _past_message(self):
        return _("A reservation cannot start in the past.")

    def _slot(self, day, start_time, end_time):
        """(start, end) of the slot on `day`, as naive UTC datetimes."""
        if not day or end_time <= start_time or end_time > 24:
            raise UserError(_("Choose a day and a start and an end, the end after the start."))
        return self._utc_at(day, start_time), self._utc_at(day, end_time)

    @api.model
    def _utc_at(self, day, hour):
        """The company's local `hour` (a float) of `day`, as a naive UTC datetime (how Odoo stores them)."""
        midnight = datetime.combine(day, time.min, tzinfo=self.current_tz())
        return self.local_datetime_to_utc(midnight + timedelta(hours=hour)).replace(tzinfo=None)

    def _free_spaces(self):
        """By date: the reservable spaces (of the type chosen) free for the slot typed; none while the
        slot is incomplete or the end is not after the start (the form says so)."""
        self.ensure_one()
        spaces = self.env['ems.space']
        if self.mode != 'date' or not self.date or not 0 <= self.start_time < self.end_time <= 24:
            return spaces
        start, end = self._slot(self.date, self.start_time, self.end_time)
        return spaces.search([('reservable', '=', True)] + (
            [('space_type_id', '=', self.space_type_id.id)] if self.space_type_id else []))._filter_free(start, end)

    def action_reserve(self):
        """Reserves what the wizard has: the result chosen in the list (by date) or the slot of the
        chosen space (by space)."""
        self.ensure_one()
        if self.mode == 'date':
            if not self.chosen_space_id:
                raise UserError(_("Choose one of the free spaces."))
            space, day, start_time, end_time, reason = (
                self.chosen_space_id, self.date, self.start_time, self.end_time, self.reason)
        else:
            if not self.space_id or not self.space_day:
                raise UserError(_("Choose a space and a free time of its week."))
            space, day, start_time, end_time, reason = (
                self.space_id, self.space_day, self.space_start, self.space_end, self.space_reason)
        start, end = self._slot(day, start_time, end_time)
        if start < fields.Datetime.now():
            raise UserError(self._past_message())
        reservation = self.env['ems.space_reservation'].create({
            'space_id': space.id, 'start_datetime': start, 'duration': (end - start).total_seconds() / 3600.0,
            'reason': reason})
        return {
            'type': 'ir.actions.act_window', 'res_model': reservation._name, 'res_id': reservation.id,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
        }

    @api.model
    def get_occupation_week(self, space_id, monday=None):
        """The week of a space for the grid of the by-space mode: the seven days from `monday` (an
        ISO date; the week of today when none), what holds the space in each (hours as floats, in
        the company's timezone) and the hours the grid covers (the school day of the default
        schedule framework, widened to take in anything held outside it).

        Only for whoever may reserve (the wizard's own access rights): a public method can be
        called by any logged-in user, and this one names who occupies the space, read under
        sudo()."""
        self.check_access('read')
        today = self.get_local_today()
        first = fields.Date.to_date(monday) if monday else today
        first -= timedelta(days=first.weekday())
        tz = self.current_tz()
        space = self.env['ems.space'].browse(space_id).exists()
        holders = space._get_space_busy(self._utc_at(first, 0.0), self._utc_at(first + timedelta(days=7), 0.0)) if space else []
        blocks = []
        for holder in holders:
            label = (_("Reserved by %(who)s") if holder['is_reservation'] else _("Weekly schedule: %(who)s")) \
                % {'who': holder['who']}
            # One block per day of this week it takes: a reservation may span several days, or
            # start in the week before.
            for day_index in range(max((holder['start'].date() - first).days, 0), 7):
                midnight = datetime.combine(first + timedelta(days=day_index), time.min, tzinfo=tz)
                start = max((holder['start'] - midnight).total_seconds() / 3600.0, 0.0)
                end = min((holder['end'] - midnight).total_seconds() / 3600.0, 24.0)
                if end <= start:
                    break
                blocks.append({
                    'day': day_index, 'start': start, 'end': end, 'label': label,
                    'kind': 'reservation' if holder['is_reservation'] else 'schedule',
                })
        # One aggregate query: reading the hours of every slot of the framework went one query per slot.
        [(earliest, latest)] = self.env['resource.calendar.attendance']._read_group(
            [('calendar_id', '=', self.env.company.default_schedule_framework_id.id)],
            aggregates=['hour_from:min', 'hour_to:max'])
        hour_from = int(earliest if earliest is not None else 8.0)
        hour_to = -int(-(latest if latest is not None else 21.0) // 1)
        for block in blocks:
            hour_from = min(hour_from, int(block['start']))
            hour_to = max(hour_to, -int(-block['end'] // 1))
        return {
            'monday': fields.Date.to_string(first),
            'days': [{'date': fields.Date.to_string(first + timedelta(days=offset)),
                      'label': format_date(self.env, first + timedelta(days=offset), date_format='EEE d/M')}
                     for offset in range(7)],
            'hour_from': hour_from, 'hour_to': min(hour_to, 24), 'blocks': blocks,
        }

