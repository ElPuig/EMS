# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class EmsAbsenceClasswork(models.Model):
    """The classwork a teacher leaves for their students on an absence request (issue #598). One
    text for the whole absence: a request has no record per class, so the form lists the classes it
    leaves without a teacher next to the text. Optional: left empty, the form asks before sending.

    Imported after 'absence' and 'absence_pending' so that this write() is the first to run: the
    classwork is not part of what is approved, so it stays open until the absence ends, whatever its
    state, and never touches the decisions already taken."""
    _inherit = 'hr.leave'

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
    ems_classwork_classes = fields.Text(
        string="Classes without a teacher", compute='_compute_ems_classwork_classes',
        help="The classes of this absence that are still to come.")
    ems_classwork_editable = fields.Boolean(
        string="Can edit the classwork", compute='_compute_ems_classwork_editable')

    def _ems_handles_classwork(self):
        """Whether the current user reads and writes this request's classwork: the employee, whoever
        approves their absences and the Time Off officers, as with the reason of the absence."""
        self.ensure_one()
        user = self.env.user
        employee = self.employee_id.sudo()
        return self.env.su or employee.user_id == user or employee.leave_manager_id == user \
            or user.has_group('hr_holidays.group_hr_holidays_user')

    @api.depends('ems_private_classwork')
    @api.depends_context('uid')
    def _compute_ems_classwork(self):
        for leave in self:
            leave.ems_classwork = leave._ems_handles_classwork() and leave.sudo().ems_private_classwork

    def _inverse_ems_classwork(self):
        """Only reached when a request is created: write() below takes the text out."""
        for leave in self:
            if leave._ems_handles_classwork():
                leave._ems_store_classwork(leave.ems_classwork)

    def _ems_store_classwork(self, text):
        self.sudo().write({'ems_private_classwork': (text or '').strip() or False})

    @api.depends('employee_id', 'request_date_from', 'request_date_to', 'request_hour_from',
                 'request_hour_to', 'request_unit_hours', 'ems_full_day')
    def _compute_ems_classwork_classes(self):
        course = self.env['ems.course'].sudo()
        for leave in self:
            dated = leave.employee_id and leave.request_date_from and leave.request_date_to
            leave.ems_classwork_classes = dated and course._get_classes_left(leave.employee_id, *leave._ems_utc_range())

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
        texts = [vals[field] for field in ('ems_classwork', 'ems_private_classwork') if field in vals]
        if not texts or self.env.su:
            return super().write(vals)
        for leave in self:
            if not leave._ems_handles_classwork():
                raise AccessError(_("Only the teacher and whoever approves their absences can change the classwork."))
            if leave._ems_is_released():
                leave._ems_raise_released()
            if leave._ems_is_over():
                raise UserError(_("The absence is over: its classwork can no longer be changed."))
        vals = {field: value for field, value in vals.items() if field not in ('ems_classwork', 'ems_private_classwork')}
        result = super().write(vals) if vals else True
        self._ems_store_classwork(texts[0])
        return result
