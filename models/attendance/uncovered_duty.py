# -*- coding: utf-8 -*-

import logging
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.tools import format_date

from ..shared.mail_thread import STAFF_MAIL_LAYOUT
from .absence_coverage import overlaps

_logger = logging.getLogger(__name__)

CRON_XMLID = 'ems.ir_cron_uncovered_duties'
# How long after a change the board is checked: whoever records an absence, or replaces one guard
# with another, has time to send the guards before anybody is told that nobody is coming.
CHECK_DELAY = timedelta(minutes=5)
# Nobody is told about today's duties before this hour (company time), an hour before the first class:
# an absence registered the evening before is told then, not at midnight.
FIRST_WARNING_HOUR = 7.0
# How far ahead the next school day is looked for: longer than any school break but the summer.
MAX_DAYS_AHEAD = 31
# How many of today's duties one message lists, the soonest first; the rest are counted, and all of
# them are a click away on the board. A day with dozens of teachers away has hundreds.
MAX_LISTED = 30


class EmsDepartmentUncoveredDuty(models.Model):
    """Who is warned in each area (top-level department) when nobody covers a class or a guard duty
    (issue #1030). Edited from Settings (ems.uncovered_duty_settings), not on the department: each
    area works its own way. Computed so that an area starts with a sensible answer as soon as its
    manager's position is known: a Deputy Head of Studies shares it with the chiefs of the area's
    departments, a Head of Studies handles it alone. Changing that position sets both again."""
    _inherit = 'hr.department'

    ems_uncovered_warn_manager = fields.Boolean(
        string="Uncovered guards: warn the area's manager", compute='_compute_ems_uncovered_warn', store=True,
        readonly=False, groups='base.group_system')
    ems_uncovered_warn_chiefs = fields.Boolean(
        string="Uncovered guards: warn the Department and Seminar Chiefs", compute='_compute_ems_uncovered_warn',
        store=True, readonly=False, groups='base.group_system')

    @api.depends('is_top_level', 'top_level_role')
    def _compute_ems_uncovered_warn(self):
        for department in self:
            role = department.is_top_level and department.top_level_role
            department.ems_uncovered_warn_manager = role in ('hos', 'dhos')
            department.ems_uncovered_warn_chiefs = role == 'dhos'


class EmsEmployeeUncoveredDuty(models.Model):
    _inherit = 'hr.employee'

    def _ems_uncovered_duty_users(self):
        """The users to warn when nobody covers this teacher's class or guard duty: those of their
        own chain of command that their area chose (_ems_area, so the area their management is
        transferred to), never the absent teacher. With nobody left there to tell (the teacher away
        is the one who would be warned), the Director, who is above them. Only who can open the guard
        duty board."""
        self.ensure_one()
        employee = self.sudo()
        area, department = employee._ems_area(), employee.department_id
        if not (area.ems_uncovered_warn_manager or area.ems_uncovered_warn_chiefs):
            return self.env['res.users']
        people = area.manager_id if area.ems_uncovered_warn_manager else employee.browse()
        if area.ems_uncovered_warn_chiefs and department != area:
            people |= department._effective_manager() | department.seminar_chief_id
        users = (people - employee).user_id or employee.company_id.director_id.user_id - employee.user_id
        return users.filtered(lambda user: user.active and not user.share and user.id != SUPERUSER_ID
                              and user.has_group('ems.group_teacher'))


class EmsUncoveredDutyWarning(models.Model):
    """One person told, or about to be told, that nobody covers a class or a guard duty (issue
    #1030). It is what keeps EMS from telling them twice, and it only lasts while the duty is still to
    be covered: once it is, or its time has passed, the row goes, together with its notice if the
    daily summary had not taken it yet. If the guard is released later, they are told again. Which
    duties those are is the guard duty board's answer (ems.course._get_uncovered_duties). Only the
    system reads or writes it (sudo). See docs/en/developers/attendance/uncovered_duty.md."""
    _name = 'ems.uncovered_duty_warning'
    _description = "Warning about a class or guard duty nobody covers"
    _order = 'date, hour_from, id'

    user_id = fields.Many2one(string="Recipient", comodel_name='res.users', required=True, ondelete='cascade')
    date = fields.Date(string="Date", required=True)
    hour_from = fields.Float(string="From", required=True)
    hour_to = fields.Float(string="To", required=True)
    absent_employee_id = fields.Many2one(string="Absent teacher", comodel_name='hr.employee', required=True, ondelete='cascade')
    group_id = fields.Many2one(string="Group", comodel_name='ems.group', ondelete='cascade')
    duty_id = fields.Many2one(string="Guard duty", comodel_name='ems.non_teaching_type', ondelete='cascade')
    # Its notice in the daily summary, for another day's duty, shared by all of that teacher's that
    # day; none when they were told at once.
    notice_id = fields.Many2one(string="Notice", comodel_name='ems.info_notice', ondelete='set null', index='btree_not_null')

    def unlink(self):
        self._ems_drop_waiting_notice()
        return super().unlink()

    def _ems_drop_waiting_notice(self):
        """Takes back what the daily summary has not told yet, unless the notice is also about
        another duty still uncovered."""
        waiting = self.notice_id.filtered(lambda notice: not notice.sent_date)
        shared = self.search([('notice_id', 'in', waiting.ids), ('id', 'not in', self.ids)]).notice_id if waiting else waiting
        (waiting - shared).unlink()

    # --- when -------------------------------------------------------------------------------

    @api.model
    def _ems_schedule_check(self, spans):
        """Something the board shows changed on `spans` ((date_from, date_to) pairs): checks it soon
        (CHECK_DELAY), once for any number of changes made meanwhile. The scheduled action also runs
        on its own, for whatever changes without passing through here (a timetable, a holiday)."""
        today = self.env['ems.datetime_utils'].get_local_today()
        limit = today + timedelta(days=MAX_DAYS_AHEAD)
        if not any(date_from <= limit and date_to >= today for date_from, date_to in spans):
            return
        cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
        now = fields.Datetime.now()
        if cron and not self.env['ir.cron.trigger'].sudo().search_count(
                [('cron_id', '=', cron.id), ('call_at', '>', now)], limit=1):
            cron.sudo()._trigger(at=now + CHECK_DELAY)

    @api.model
    def _ems_next_school_day(self, today):
        days = [today + timedelta(days=offset) for offset in range(1, MAX_DAYS_AHEAD + 1)]
        holidays = self.env['resource.calendar.leaves']._ems_holiday_dates(days[0], days[-1])
        return next((day for day in days if day.weekday() < 5 and day not in holidays), None)

    @api.model
    def _cron_ems_uncovered_duties(self):
        """Tells whoever each area chose about today's and the next school day's classes and guard
        duties nobody covers. Today's at once: a daily summary would arrive too late to send
        somebody. The next day's in the daily summary (ems.info_notice), unless the day comes before
        the summary took it: it is one of today's then. Each person hears of each duty once."""
        course = self.env.company.current_course_id
        if not course:
            return
        today = self.env['ems.datetime_utils'].get_local_today()
        now = course._board_day_hour(today)
        existing = self.search([])
        known = defaultdict(self.browse)
        for warning in existing:
            known[warning._ems_key()] |= warning
        waiting = set(existing.filtered(lambda warning: warning.notice_id and not warning.notice_id.sent_date).ids)
        days = filter(None, (today, self._ems_next_school_day(today)))
        uncovered = [(day, duty) for day in days for duty in course._get_uncovered_duties(day)
                     if day != today or duty['periods'][-1][1] > now]
        # All the teachers together, so that their departments are read once and not one by one.
        absents = self.env['hr.employee'].union(*(duty['original_absent'] for _day, duty in uncovered))
        recipients = {absent: absent._ems_uncovered_duty_users() for absent in absents}
        still_open = set()
        urgent, later = defaultdict(list), defaultdict(list)
        for day, duty in uncovered:
            for user in recipients[duty['original_absent']]:
                vals = self._ems_warning_vals(user, day, duty)
                warning = known[self._ems_key_of(vals)].filtered(
                    lambda warning, duty=duty: overlaps(warning.hour_from, warning.hour_to, duty['hour_from'], duty['hour_to']))[:1]
                still_open.update(warning.ids)
                if warning and warning.id not in waiting:
                    continue  # already told
                if day == today and now >= FIRST_WARNING_HOUR:
                    urgent[user].append((vals, duty, warning))
                elif day != today or warning:
                    later[user, duty['teacher'], day].append((vals, duty, warning))
        over = existing.filtered(lambda warning: warning.id not in still_open)
        self._ems_queue_warnings(later, over)
        over.unlink()
        for user, duties in urgent.items():
            try:
                with self.env.cr.savepoint():
                    self._ems_warn_now(user, today, duties)
            except Exception:
                # Nothing was recorded for them, so the next run tries again.
                _logger.exception("Uncovered duties: could not warn user %s", user.id)

    # --- what -------------------------------------------------------------------------------

    @api.model
    def _ems_warning_vals(self, user, day, duty):
        return {
            'user_id': user.id, 'date': day, 'hour_from': duty['hour_from'], 'hour_to': duty['hour_to'],
            'absent_employee_id': duty['teacher'].id, 'group_id': duty['group'].id, 'duty_id': duty['duty'].id,
        }

    @staticmethod
    def _ems_key_of(vals):
        return tuple(vals[name] or False for name in ('user_id', 'date', 'absent_employee_id', 'group_id', 'duty_id'))

    def _ems_key(self):
        self.ensure_one()
        return (self.user_id.id, self.date, self.absent_employee_id.id, self.group_id.id, self.duty_id.id)

    @api.model
    def _ems_queue_warnings(self, later, over):
        """Another day's duties, for each person's next daily summary: one notice per absent teacher,
        listing everything of theirs nobody covers yet. `later`: {(user, teacher, day): [(vals, duty,
        the warning already waiting, if any)]}. A notice whose duties have not changed is left alone;
        `over` are the warnings about to go, which their notice must stop listing. All created
        together: a day with dozens of teachers away needs hundreds."""
        changed = set(over.notice_id.ids)
        by_language = defaultdict(list)
        for (user, teacher, day), duties in later.items():
            if any(not warning or warning.notice_id.id in changed for _vals, _duty, warning in duties):
                by_language[user.lang].append((user, teacher, day, duties))
        new_notices, new_warnings = [], []
        for lang, items in by_language.items():
            env = self.with_context(lang=lang).env
            self._ems_read_labels(env, [duty for *_key, duties in items for _vals, duty, _warning in duties])
            for user, teacher, day, duties in items:
                body = Markup("<p>{} <a href=\"{}\">{}</a></p>{}").format(
                    env._("%(date)s, not covered yet:", date=format_date(env, day, date_format='EEEE d/M')),
                    self._ems_board_url(day, duties[0][1]), env._("Open the guard schedule"),
                    env['ems.base'].build_html_list([self._ems_duty_label(env, duty) for _vals, duty, _warning in duties]))
                notice = self.browse().union(*(warning for _vals, _duty, warning in duties)).notice_id[:1]
                new = [vals for vals, _duty, warning in duties if not warning]
                if notice:
                    notice.body = body
                    new_warnings += [{**vals, 'notice_id': notice.id} for vals in new]
                else:
                    # The public employee, since the summary links the record: a chief is no HR user, and
                    # the web client fails to open hr.employee itself for them.
                    new_notices.append(({'user_id': user.id, 'res_model': 'hr.employee.public', 'res_id': teacher.id, 'body': body}, new))
        # Not _ems_queue(), which queues about one record at a time; the recipients it would leave
        # out already are (_ems_uncovered_duty_users).
        notices = self.env['ems.info_notice'].sudo().create([vals for vals, _new in new_notices])
        for notice, (_vals, new) in zip(notices, new_notices):
            new_warnings += [{**vals, 'notice_id': notice.id} for vals in new]
        self.create(new_warnings)

    @api.model
    def _ems_read_labels(self, env, duties):
        """Reads together the names that _ems_duty_label() needs, instead of one by one."""
        self.env['ems.subject'].union(*(duty['subject'] for duty in duties)).mapped('acronym')
        for key, model in (('group', 'ems.group'), ('duty', 'ems.non_teaching_type'), ('room', 'ems.space')):
            env[model].union(*(duty[key].with_env(env) for duty in duties)).mapped('display_name')

    @api.model
    def _ems_warn_now(self, user, today, duties):
        """Today's duties, all in one message (their inbox or an email, as they prefer), on the spot
        on purpose: somebody has to be sent there today. `duties`: (vals, duty, the warning already
        waiting for the summary, if any) for each."""
        env = self.with_context(lang=user.lang).env
        listed = [duty for _vals, duty, _warning in duties[:MAX_LISTED]]
        self._ems_read_labels(env, listed)
        labels = [
            env._("%(duty)s. Absent teacher: %(teacher)s", duty=self._ems_duty_label(env, duty), teacher=duty['teacher'].name)
            for duty in listed]
        if len(duties) > MAX_LISTED:
            labels.append(env._("... and %(count)s more, on the guard schedule", count=len(duties) - MAX_LISTED))
        first = duties[0][1]
        if len(duties) == 1:
            subject = env._("Nobody covers this today: %(duty)s", duty=self._ems_duty_label(env, first))
        else:
            subject = env._("%(count)s classes or guard duties have nobody to cover them today", count=len(duties))
        body = Markup("<p>{}</p>{}<p><a href=\"{}\">{}</a></p>").format(
            env._("The teacher is away and nobody has been sent to cover for them:"),
            env['ems.base'].build_html_list(labels), self._ems_board_url(today, first), env._("Open the guard schedule"))
        self.env['mail.thread'].sudo().message_notify(
            partner_ids=user.partner_id.ids, author_id=self.env.ref('base.partner_root').id,
            subject=subject, body=body, email_layout_xmlid=STAFF_MAIL_LAYOUT)
        self.browse().union(*(warning for _vals, _duty, warning in duties))._ems_drop_waiting_notice()
        self.create([vals for vals, _duty, warning in duties if not warning])

    @api.model
    def _ems_duty_label(self, env, duty):
        """"10:00-11:00: SMX1A, MP 0221, Aula 12", with only the parts still to be covered."""
        course = env['ems.course']
        times = ", ".join(course._period_label(*period) for period in duty['periods'])
        what = (duty['group'] or duty['duty']).with_env(env).display_name
        details = [what, duty['subject'].acronym, duty['room'].with_env(env).display_name]
        return "%s: %s" % (times, ", ".join(detail for detail in details if detail))

    @api.model
    def _ems_board_url(self, day, duty):
        """The guard duty board's absences table on that day and shift (its own URL parameters, see
        navigationState in guard_duty_board.js)."""
        shift = self.env['ems.course']._board_shift_of(duty['hour_from'])
        return f"{self.get_base_url()}/odoo/action-ems.action_guard_duty_board?date={day}&shift={shift}&view=table"
