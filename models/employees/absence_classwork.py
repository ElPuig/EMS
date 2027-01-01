# -*- coding: utf-8 -*-

import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.sql import create_unique_index


# What a write may carry of it, the text for all the groups under its two names.
CLASSWORK_FIELDS = ('ems_classwork', 'ems_private_classwork', 'ems_classwork_texts')


class EmsAbsenceClasswork(models.Model):
    """What one group has to do in one module while its teacher is away (issue #598), instead of the
    text for all the groups that the absence itself carries. Of an absence request or of a detected
    absence, never both. Only what somebody wrote has a record: which groups an absence affects comes
    from the timetable every time it is asked (ems.course._get_classwork_rows), so a timetable changed
    afterwards needs nothing here.

    That is also why the forms do not show these records as a one2many: its rows would have to be
    stored empty for every group of every absence and brought up to date at each change of the
    timetable. They edit a {key: text} field (ems_absence_classwork widget) that _store() checks.

    Nobody reads or writes these records themselves: always through their absence, whose own rules
    say who may."""
    _name = 'ems.absence_classwork'
    _description = "Classwork of a group during an absence"
    _order = 'id'
    _rec_name = 'group_id'
    _sql_constraints = [
        ('one_absence', 'CHECK((leave_id IS NULL) != (absence_pending_id IS NULL))',
         "The classwork belongs either to an absence request or to a detected absence."),
    ]

    leave_id = fields.Many2one(string="Absence request", comodel_name='hr.leave', ondelete='cascade')
    absence_pending_id = fields.Many2one(string="Detected absence", comodel_name='ems.absence_pending', ondelete='cascade')
    group_id = fields.Many2one(string="Group", comodel_name='ems.group', required=True, ondelete='cascade', index=True)
    # None for a class without a module.
    subject_id = fields.Many2one(string="Subject", comodel_name='ems.subject', ondelete='cascade', index='btree_not_null')
    # prefetch=False: long texts, and most readers only ask whether there is one.
    classwork = fields.Text(string="Classwork", required=True, prefetch=False)

    def init(self):
        # One per group and module of each absence, no module included (NULLs are all different to a
        # plain constraint). They are also the indexes each absence's classwork is found by.
        for owner in ('leave_id', 'absence_pending_id'):
            create_unique_index(self.env.cr, f'ems_absence_classwork_{owner}_uniq', self._table,
                                [owner, 'group_id', 'COALESCE(subject_id, 0)'])

    @api.model
    def _key(self, group, subject):
        """What names a group and module in the forms' {key: text} field."""
        return f"{group.id}-{subject.id or 0}"

    @api.model
    def _get_lines(self, absences):
        """The classwork by group of `absences` (requests and detected ones together), in one query."""
        ids = {name: [absence.id for absence in absences if absence._name == name]
               for name in ('hr.leave', 'ems.absence_pending')}
        if not any(ids.values()):
            return self.sudo().browse()
        return self.sudo().search_fetch(
            ['|', ('leave_id', 'in', ids['hr.leave']), ('absence_pending_id', 'in', ids['ems.absence_pending'])],
            ['leave_id', 'absence_pending_id', 'group_id', 'subject_id'])

    @api.model
    def _get_texts(self, absences):
        """`{absence: {key: text}}` of `absences`."""
        texts = {absence: {} for absence in absences}
        lines = self._get_lines(absences)
        lines.fetch(['classwork'])
        for line in lines:
            texts[line._absence()][self._key(line.group_id, line.subject_id)] = line.classwork
        return texts

    @api.model
    def _get_written(self, absences):
        """`{absence: (whether it has a text for all the groups, {(group id, module id)} with their
        own)}` of `absences`, without reading any text."""
        general = set()
        for name in {absence._name for absence in absences}:
            records = self.env[name].sudo()
            general |= set(records.search([
                ('id', 'in', [absence.id for absence in absences if absence._name == name]),
                (records._ems_classwork_field, '!=', False)]))
        written = {absence: (absence in general, set()) for absence in absences}
        for line in self._get_lines(absences):
            written[line._absence()][1].add((line.group_id.id, line.subject_id.id))
        return written

    def _absence(self):
        self.ensure_one()
        return self.leave_id or self.absence_pending_id

    @api.model
    def _get_taught_keys(self, employee):
        return {self._key(group, lesson.subject_id)
                for lesson in self.env['ems.course'].sudo()._get_taught_lessons(employee.sudo())
                for group in lesson.group_ids}

    @api.model
    def _only_taught(self, absence, texts):
        """`texts` without those for groups `absence`'s teacher does not have, except what is stored."""
        if not texts:
            return texts
        allowed = self._get_taught_keys(absence.employee_id) | set(self._get_texts(list(absence._origin.sudo()))
                                                                   .get(absence._origin.sudo(), {}))
        return {key: text for key, text in texts.items() if key in allowed}

    @api.model
    def _store(self, absence, texts):
        """Leaves `texts` ({key: text}) as the classwork by group of `absence`. What it does not name
        stays as it is, so nothing written is ever lost by omission; an empty text removes it. Only for
        a group and module the teacher has, or had when it was written: the keys come from the client.
        The caller has checked who writes."""
        absence = absence.sudo()
        owner = 'leave_id' if absence._name == 'hr.leave' else 'absence_pending_id'
        if not isinstance(texts or {}, dict) or not all(
                re.fullmatch(r'\d{1,9}-\d{1,9}', str(key)) and (not text or isinstance(text, str))
                for key, text in (texts or {}).items()):
            raise ValidationError(_("The classwork of the groups is not valid. Reload the page and try again."))
        texts = {key: (text or '').strip() for key, text in (texts or {}).items()}
        lines = {self._key(line.group_id, line.subject_id): line for line in self._get_lines([absence])}
        new = {key: text for key, text in texts.items() if text and key not in lines}
        if new and not self.env.su and new.keys() - self._get_taught_keys(absence.employee_id):
            raise AccessError(_("The classwork can only be for the groups and modules of the absent teacher."))
        changed = bool(new)
        for key, line in lines.items():
            if key not in texts or texts[key] == line.classwork:
                continue
            changed = True
            if texts[key]:
                line.classwork = texts[key]
            else:
                line.unlink()
        self.sudo().create([{
            owner: absence.id, 'group_id': int(key.split('-')[0]), 'subject_id': int(key.split('-')[1]) or False, 'classwork': text,
        } for key, text in new.items()])
        if changed:
            absence.invalidate_recordset([absence._ems_classwork_lines_field])
            absence._notify_guard_board()


class EmsAbsenceClassworkLeave(models.Model):
    """The classwork a teacher leaves for their students on an absence request (issue #598): a text
    for all the groups and, if they want, others for some of them. Optional: when a group is left with
    neither, the form asks before sending.

    Imported after 'absence' and 'absence_pending' so that this write() is the first to run: the
    classwork is not part of what is approved, so it stays open until the absence ends, whatever its
    state, and never touches the decisions already taken."""
    _inherit = 'hr.leave'
    _ems_classwork_field = 'ems_private_classwork'
    _ems_classwork_lines_field = 'ems_classwork_line_ids'

    # The same split as Odoo's own reason (name/private_name): the stored text is out of reach, and
    # what everybody reads goes through the compute, empty for whoever may not read it. The guard
    # teachers have no access to the request itself: they read the text from the guard duty board and
    # the roll-call (ems.course._can_read_classwork). prefetch=False: long texts, read one by one.
    ems_private_classwork = fields.Text(
        string="Stored classwork", groups='hr_holidays.group_hr_holidays_user', prefetch=False, copy=False)
    ems_classwork = fields.Text(
        string="Classwork", compute='_compute_ems_classwork', inverse='_inverse_ems_classwork',
        help="What the students have to do meanwhile. The guard teachers who cover the classes read it; "
             "they never see the reason for the absence.")
    ems_classwork_line_ids = fields.One2many(
        string="Stored classwork by group", comodel_name='ems.absence_classwork', inverse_name='leave_id',
        groups='base.group_system', copy=False)
    # {key: text}, and the groups and modules those keys are: see ems.absence_classwork.
    ems_classwork_texts = fields.Json(
        string="Classwork by group", compute='_compute_ems_classwork_texts', inverse='_inverse_ems_classwork_texts')
    ems_classwork_rows = fields.Json(string="Groups without a teacher", compute='_compute_ems_classwork_rows')
    ems_classwork_expected = fields.Boolean(
        string="Classwork expected", compute='_compute_ems_classwork_rows',
        help="Some class of this absence is still to come.")
    ems_classwork_editable = fields.Boolean(
        string="Can edit the classwork", compute='_compute_ems_classwork_editable')

    def _ems_handles_classwork(self):
        """Whether the current user reads and writes this request's classwork: the employee, whoever
        approves their absences and the Time Off officers, as with the reason of the absence. By the
        teacher it is stored with: another one chosen in the form opens nothing already written."""
        self.ensure_one()
        user = self.env.user
        employee = (self._origin or self).sudo().employee_id
        return self.env.su or employee.user_id == user or employee.leave_manager_id == user \
            or user.has_group('hr_holidays.group_hr_holidays_user')

    @api.depends('ems_private_classwork')
    @api.depends_context('uid')
    def _compute_ems_classwork(self):
        for leave in self:
            leave.ems_classwork = leave._ems_handles_classwork() and leave.sudo().ems_private_classwork

    @api.depends('ems_classwork_line_ids.classwork')
    @api.depends_context('uid')
    def _compute_ems_classwork_texts(self):
        handled = self.filtered(lambda leave: leave._origin and leave._ems_handles_classwork())._origin
        texts = self.env['ems.absence_classwork']._get_texts(list(handled.sudo()))
        for leave in self:
            leave.ems_classwork_texts = texts.get(leave._origin.sudo())

    def _inverse_ems_classwork(self):
        """Like the next one, only reached when a request is created: write() below takes them out."""
        for leave in self:
            if leave._ems_handles_classwork():
                leave._ems_store_classwork(leave.ems_classwork)

    def _inverse_ems_classwork_texts(self):
        for leave in self:
            if leave._ems_handles_classwork():
                self.env['ems.absence_classwork']._store(leave, leave.ems_classwork_texts)

    def _ems_store_classwork(self, text):
        self.sudo().write({'ems_private_classwork': (text or '').strip() or False})

    @api.depends('employee_id', 'request_date_from', 'request_date_to', 'request_hour_from',
                 'request_hour_to', 'request_unit_hours', 'ems_full_day', 'ems_classwork_line_ids')
    @api.depends_context('uid', 'lang')
    def _compute_ems_classwork_rows(self):
        course = self.env['ems.course'].sudo()
        for leave in self:
            dated = leave.employee_id and leave.request_date_from and leave.request_date_to
            kept = leave._origin and leave._ems_handles_classwork() and leave._origin.sudo().ems_classwork_line_ids
            rows = course._get_classwork_rows(leave.employee_id, *(leave._ems_utc_range() if dated else (None, None)), kept)
            leave.ems_classwork_rows = rows
            leave.ems_classwork_expected = any(row['to_come'] for row in rows['rows'])

    @api.onchange('employee_id')
    def _onchange_employee_classwork(self):
        """Another teacher: what was being written for the groups of the one before is not for them."""
        self.ems_classwork_texts = self.env['ems.absence_classwork']._only_taught(self, self.ems_classwork_texts)

    @api.depends('employee_id', 'request_date_from', 'request_date_to', 'request_hour_from',
                 'request_hour_to', 'request_unit_hours', 'ems_full_day')
    @api.depends_context('uid')
    def _compute_ems_classwork_editable(self):
        for leave in self:
            leave.ems_classwork_editable = leave._ems_handles_classwork() and not leave._ems_is_released() \
                and not leave._ems_is_over()

    def _ems_is_over(self):
        self.ensure_one()
        return bool(self.request_date_from and self.request_date_to) \
            and self._ems_utc_range()[1] <= fields.Datetime.now()

    def write(self, vals):
        written = {field: vals[field] for field in CLASSWORK_FIELDS if field in vals}
        if not written or self.env.su:
            return super().write(vals)
        for leave in self:
            if not leave._ems_handles_classwork():
                raise AccessError(_("Only the teacher and whoever approves their absences can change the classwork."))
            if leave._ems_is_released():
                leave._ems_raise_released()
            if leave._ems_is_over():
                raise UserError(_("The absence is over: its classwork can no longer be changed."))
        vals = {field: value for field, value in vals.items() if field not in CLASSWORK_FIELDS}
        result = super().write(vals) if vals else True
        by_group = written.pop('ems_classwork_texts', None)
        if written:
            self._ems_store_classwork(next(iter(written.values())))
        if by_group:
            for leave in self:
                self.env['ems.absence_classwork']._store(leave, by_group)
        return result


class EmsAbsenceClassworkPending(models.Model):
    """The same on an absence somebody announces on the teacher's behalf: whoever may edit the entry
    writes it, and it goes on to the teacher's own request (_link_to_leaves)."""
    _inherit = 'ems.absence_pending'
    _ems_classwork_field = 'classwork'
    _ems_classwork_lines_field = 'classwork_line_ids'

    classwork_line_ids = fields.One2many(
        string="Stored classwork by group", comodel_name='ems.absence_classwork', inverse_name='absence_pending_id',
        groups='base.group_system', copy=False)
    classwork_texts = fields.Json(
        string="Classwork by group", compute='_compute_classwork_texts', inverse='_inverse_classwork_texts')
    classwork_rows = fields.Json(string="Groups without a teacher", compute='_compute_classwork_rows')
    classwork_expected = fields.Boolean(
        string="Classwork expected", compute='_compute_classwork_rows',
        help="Some class of this absence is still to come.")

    @api.depends('classwork_line_ids.classwork')
    def _compute_classwork_texts(self):
        texts = self.env['ems.absence_classwork']._get_texts(list(self._origin._filtered_access('read').sudo()))
        for absence in self:
            absence.classwork_texts = texts.get(absence._origin.sudo())

    def _inverse_classwork_texts(self):
        """write() of the entry (its states) and its record rules have said who and when."""
        for absence in self:
            self.env['ems.absence_classwork']._store(absence, absence.classwork_texts)

    @api.depends('employee_id', 'date_from', 'date_to', 'classwork_line_ids')
    @api.depends_context('lang')
    def _compute_classwork_rows(self):
        course = self.env['ems.course'].sudo()
        for absence in self:
            rows = course._get_classwork_rows(
                absence.employee_id, absence.date_from, absence.date_to, absence._origin.sudo().classwork_line_ids)
            absence.classwork_rows = rows
            absence.classwork_expected = any(row['to_come'] for row in rows['rows'])

    @api.onchange('employee_id')
    def _onchange_employee_classwork(self):
        self.classwork_texts = self.env['ems.absence_classwork']._only_taught(self, self.classwork_texts)
