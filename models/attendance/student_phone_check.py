# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [('stored', 'Stored'), ('not_stored', 'Not stored')]


class EmsStudentPhoneCheck(models.Model):
    """The day's mark of a student's phone: stored in the phone closet or not (issue #463).

    One row per student and day, set from the roll-call screen by whoever teaches the student first
    and seen by every following class of the day. Never written directly: set_state() applies the
    checks and, for a phone not stored, files the issue that tells the tutor, the student and the
    family. A plain model, with no chatter: it is one small row per student and day."""
    _name = 'ems.student_phone_check'
    _description = "Student phone check: whether a student's phone is stored in the closet today."
    _order = 'date desc, id desc'

    student_id = fields.Many2one(
        string="Student", comodel_name='res.partner', domain="[('contact_type', '=', 'student')]",
        required=True, ondelete='cascade', index=True)
    date = fields.Date(string="Date", required=True, index=True)
    state = fields.Selection(string="State", selection=STATES, required=True)
    teacher_id = fields.Many2one(string="Marked by", comodel_name='hr.employee')
    marked_at = fields.Datetime(string="Marked at", default=fields.Datetime.now)
    # Where the issue of a phone not stored is anchored; kept through corrections so they find it.
    attendance_session_line_id = fields.Many2one(
        string="Roll-call line", comodel_name='ems.attendance_session_line', ondelete='set null', index='btree_not_null')

    _sql_constraints = [
        ('student_date_unique', 'unique(student_id, date)', 'A student has one phone mark per day.'),
    ]

    @api.depends('student_id', 'date', 'state')
    def _compute_display_name(self):
        labels = dict(STATES)
        for check in self:
            check.display_name = f"{check.student_id.display_name} | {check.date} | {labels.get(check.state, '')}"

    # --- the one entry point ---------------------------------------------------------------

    @api.model
    def set_state(self, line_id, state):
        """Marks the phone of the student of roll-call line `line_id` as `state` ('stored' or
        'not_stored') for the line's day, and returns the mark. Every check of the interface is made
        here too (what a user can't do through the screen, they can't do by RPC either): the user
        takes that class, the student is present on the roll-call, today's day, their level stores
        phones and they have not declared that they bring none."""
        if state not in dict(STATES):
            raise UserError(_("A phone is either stored or not stored."))
        # The same right the roll-call screen needs to change a line (a secretary only reads it).
        self.env['ems.attendance_session_line'].check_access('write')
        line = self.env['ems.attendance_session_line'].sudo().with_context(active_test=False).browse(line_id).exists()
        if not line:
            raise UserError(_("This roll-call line no longer exists."))
        session = self.env['ems.attendance_session_header'].browse(line.attendance_session_id.id)
        if not session._ems_user_may_take_class():
            raise AccessError(session._roll_call_not_offered_message())
        self._check_can_be_marked(line)

        day = line.date
        check = self.sudo().search([('student_id', '=', line.student_id.id), ('date', '=', day)])
        teacher = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.uid)], limit=1)
        values = {'state': state, 'teacher_id': teacher.id, 'marked_at': fields.Datetime.now()}
        if not check:
            check = self.sudo().create({
                **values, 'student_id': line.student_id.id, 'date': day, 'attendance_session_line_id': line.id})
        elif check.state != state:
            check.write({**values, 'attendance_session_line_id': check.attendance_session_line_id.id or line.id})
        else:
            return check
        check._sync_issue()
        # The line's phone_state is read from the marks, which it does not depend on in the cache.
        self.env['ems.attendance_session_line'].invalidate_model(['phone_state', 'phone_note'])
        return check

    @api.model
    def _absent_statuses(self):
        """The statuses of a student who is not in class: nothing to handle for them."""
        return self.env.ref('ems.attendance_status_miss') | self.env.ref('ems.attendance_status_justified')

    @api.model
    def absent_status_ids(self):
        """For the roll-call screen, which disables the phone button of these students."""
        return self._absent_statuses().ids

    @api.model
    def _check_can_be_marked(self, line):
        student = line.student_id
        if not line.active or not student:
            raise UserError(_("This student is not on the roll-call."))
        if line.status_id in self._absent_statuses():
            raise UserError(_("Only a student who is present can have the phone handled."))
        if line.date != self.env['ems.datetime_utils'].get_local_today():
            raise UserError(_("The phone can only be handled on the day of the class."))
        if line.student_group_id.level_id not in self.env.company.phone_storage_level_ids:
            raise UserError(_("The students of this level do not store their phones."))
        if student.auth_phone:
            raise UserError(_("A signed declaration states that this student does not bring a phone."))

    # --- the issue the tutor, the student and the family are told through ----------------------

    def _sync_issue(self):
        """Keeps the phone issue in step with the mark, as the attendance statuses do (see
        ems.attendance_session_line._update_notification()): not stored files it; stored again
        before the emails went out takes it back (cancelling them); stored again after, sends the
        correction."""
        self.ensure_one()
        line = self.attendance_session_line_id.sudo()
        session = line.attendance_session_id
        issue = session.get_issue_status(line.id, 'phone')['values']
        if self.state == 'not_stored':
            if not issue or issue.rectification:
                self._file_issue(session, line, rectification=False)
        elif issue and not issue.rectification:
            if issue.pending:
                tutor_issue = issue.attendance_issue_student_id.attendance_issue_tutor_id
                issue.unlink()
                tutor_issue.remove_if_empty()
            else:
                self._file_issue(session, line, rectification=True)

    @api.model
    def _file_issue(self, session, line, rectification):
        status_by_tutor = {}
        session._append_issue_status_data(line, status_by_tutor)
        session.create_notification_entries(status_by_tutor, rectification=rectification, issue_kind='phone')
