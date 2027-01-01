# -*- coding: utf-8 -*-

from datetime import timedelta, timezone

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ems_strike(models.Model):
    _name = "ems.strike"
    _description = "Strike: a disciplinary notice issued by a teacher against a student."
    _inherit = ["ems.base"]
    _order = "date desc, id desc"

    student_id = fields.Many2one(string="Student", comodel_name="res.partner", domain="[('contact_type', '=', 'student')]", required=True, ondelete="cascade", default=lambda self: self.env.context.get("strike_student_id"), index=True)
    teacher_id = fields.Many2one(string="Teacher", comodel_name="hr.employee", required=True, default=lambda self: self.env.user.employee_id)
    attendance_session_line_id = fields.Many2one(string="Session line", comodel_name="ems.attendance_session_line", ondelete="set null", index=True)
    # Where the incident happened (issues #546, #570), frozen when the strike is issued: only
    # depends on student_id/attendance_session_line_id, so a later group change or session edit
    # never rewrites an old strike. A strike issued outside a class has no subject nor classroom.
    group_id = fields.Many2one(string="Group", comodel_name="ems.group", compute="_compute_session_data", store=True, index=True)
    subject_id = fields.Many2one(string="Subject", comodel_name="ems.subject", compute="_compute_session_data", store=True)
    space_id = fields.Many2one(string="Classroom", comodel_name="ems.space", compute="_compute_session_data", store=True)
    reason_id = fields.Many2one(string="Reason", comodel_name="ems.strike.reason", required=True, default=lambda self: self.env['ems.strike.reason'].default_reason())
    date = fields.Datetime(string="Date and time", default=fields.Datetime.now, required=True)
    notes = fields.Text(string="Details")
    kicked_out = fields.Boolean(string="Kicked out of class", default=False)
    send_to = fields.Char(string="Sent to", readonly=True, copy=False)
    strike_count = fields.Integer(string="Strike count", compute="_compute_strike_count")
    duplicate_warning = fields.Char(string="Possible duplicate", compute="_compute_duplicate_warning")


    @api.depends("student_id", "date", "reason_id")
    def _compute_display_name(self):
        for strike in self:
            strike.display_name = f"{strike.student_id.display_name} | {strike.date} | {strike.reason_id.name}"

    @api.depends("student_id", "attendance_session_line_id")
    def _compute_session_data(self):
        for strike in self:
            line = strike.attendance_session_line_id
            # The student's group when the roll-call was taken, as the attendance reports use it.
            strike.group_id = line.student_group_id if line else strike.student_id.main_group_id
            strike.subject_id = line.subject_id
            strike.space_id = line.attendance_session_id.space_id

    @api.depends("student_id")
    def _compute_strike_count(self):
        # Issue #1011: every strike of the student, whoever issued it. A teacher only reads their
        # own (rule_strike_teacher_own), so counting with their rights missed the escalations.
        for strike in self:
            strike.strike_count = self.sudo().search_count([
                ("student_id", "=", strike.student_id.id), ("id", "<=", strike.id),
            ]) if strike.id else 0

    @api.depends("student_id", "teacher_id", "attendance_session_line_id")
    def _compute_duplicate_warning(self):
        # Only while issuing a new one (the New strike dialog's onchange): a saved strike would
        # find itself. A new record's NewId is falsy.
        for strike in self:
            strike.duplicate_warning = False if strike.id else self.get_duplicate_warning(
                strike.student_id.id, strike.teacher_id.id, strike.attendance_session_line_id.id)

    @api.constrains("date")
    def _check_date_not_in_future(self):
        # Both sides are naive UTC (how Odoo stores and returns Datetime), so no tz conversion.
        now = fields.Datetime.now()
        for strike in self:
            if strike.date > now:
                raise ValidationError(_("A strike can't be dated in the future."))

    @api.model_create_multi
    def create(self, vals_list):
        strikes = super().create(vals_list)
        for strike in strikes:
            strike.sudo().chatter(_("Strike issued by %(teacher)s: %(reason)s", teacher=strike.teacher_id.display_name, reason=strike.reason_id.name))
            strike._notify()
            strike._check_escalation()
        return strikes

    @api.model
    def get_duplicate_warning(self, student_id, teacher_id=False, line_id=False):
        """Issue #554: the same strike was sometimes sent twice a few seconds apart. Returns a
        warning if the teacher (the current user's employee by default) already issued a strike
        to this student, on the same roll-call line (or on none, for the New strike dialog),
        within the last strike_duplicate_window minutes, False otherwise. Both
        ways of issuing a strike ask for confirmation when there is one: the New strike dialog
        (duplicate_warning) and the roll-call view (attendance_session_view.js)."""
        window = self.env.company.strike_duplicate_window
        teacher_id = teacher_id or self.env.user.employee_id.id
        if window <= 0 or not student_id or not teacher_id:
            return False
        # create_date rather than date, which can be backdated; it is set from cr.now().
        latest = self.search([
            ("student_id", "=", student_id), ("teacher_id", "=", teacher_id),
            ("attendance_session_line_id", "=", line_id or False),
            ("create_date", ">=", self.env.cr.now() - timedelta(minutes=window)),
        ], order="create_date desc, id desc", limit=1)
        if not latest:
            return False
        local = self.env["ems.datetime_utils"].utc_datetime_to_local(latest.create_date.replace(tzinfo=timezone.utc))
        return _(
            "%(teacher)s already issued a strike to %(student)s at %(time)s (%(reason)s). Make sure this one is not a duplicate.",
            teacher=latest.teacher_id.display_name, student=latest.student_id.display_name,
            time=local.strftime("%H:%M:%S"), reason=latest.reason_id.name,
        )

    def _collect_recipients_by_kind(self):
        """Returns {"student": [(email, lang), ...], "family": [...], "tutor": [...]}
        following the same minor/auth_share family authorization rule as
        ems.attendance_issue_status, plus the group tutor. Split by kind (rather than a
        flat list) so _notify() can address each recipient with its own template.

        The family entry is additionally gated by strike_family_notification_mode
        (res.company): 'all' notifies the family on every strike (subject to the
        minor/auth_share rule above), 'kicked_out' only when this strike's kicked_out is
        True; a reason flagged notify_family_now (issue #463) notifies it whatever the mode. The student and tutor notifications are never affected by this setting."""
        self.ensure_one()
        student = self.student_id
        by_kind = {"student": [], "family": [], "tutor": []}
        if student.student_email:
            by_kind["student"].append((student.student_email, student.lang))
        notify_family = (self.kicked_out or self.reason_id.notify_family_now
                         or self.env.company.strike_family_notification_mode == "all")
        if notify_family and (not student.is_adult or student.auth_share):
            for relation in student.relation_all_ids:
                partner = relation.other_partner_id
                if partner.contact_type == "family" and partner.email:
                    by_kind["family"].append((partner.email, partner.lang))
        # The teacher acting as the tutor now (a substitute, issue #748).
        tutor = student.tutor_id._ems_acting_teacher()
        if tutor and tutor.email:
            tutor_lang = tutor.user_id.lang if tutor.user_id else False
            by_kind["tutor"].append((tutor.email, tutor_lang))
        return by_kind

    def _send_per_recipient(self, template, recipients):
        self.ensure_one()
        for email, lang in recipients:
            tmpl = template.with_context(lang=lang).sudo() if lang else template.sudo()
            tmpl.send_mail(self.id, force_send=True, email_values={"email_to": email})

    def _notify(self):
        self.ensure_one()
        by_kind = self._collect_recipients_by_kind()
        all_recipients = [recipient for recipients in by_kind.values() for recipient in recipients]
        self.sudo().write({"send_to": "; ".join(email for email, _lang in all_recipients)})
        templates = {
            "student": self.env.ref("ems.mail_strike_notification_student", raise_if_not_found=True),
            "family": self.env.ref("ems.mail_strike_notification_family", raise_if_not_found=True),
            "tutor": self.env.ref("ems.mail_strike_notification_tutor", raise_if_not_found=True),
        }
        for kind, recipients in by_kind.items():
            if recipients:
                self._send_per_recipient(templates[kind], recipients)

    def _check_escalation(self):
        self.ensure_one()
        threshold = self.env.company.strike_escalation_threshold
        if threshold <= 0 or self.strike_count % threshold != 0:
            return
        coordinators = self._escalation_coordinators()
        template = self.env.ref("ems.mail_strike_escalation", raise_if_not_found=True)
        recipients = [
            (employee.email, employee.user_id.lang if employee.user_id else False)
            for employee in coordinators if employee.email
        ]
        self._send_per_recipient(template, recipients)

    def _escalation_coordinators(self):
        """Issue #1011: the Coexistence coordinators in charge of the student, found from the
        student and never from whoever issued the strike (a teacher of another area found nobody):
        the ones under the Head or Deputy Head of Studies of the departments that manage the
        student's group; failing that, under the student's tutor's; failing that, every
        coordinator, as the ex officio withdrawals do, so that an escalation is never lost."""
        self.ensure_one()
        Employee = self.env["hr.employee"].sudo()
        strike = self.sudo()
        heads = Employee
        for department in strike.group_id.managing_department_ids:
            manager = department._effective_manager()
            heads |= manager.find_head_of_studies() if manager else Employee
        coordinators = Employee._ems_coexistence_coordinators_under(heads)
        tutor = strike.student_id.tutor_id
        if not coordinators and tutor:
            coordinators = tutor._ems_coexistence_coordinators()
        return coordinators or Employee._ems_coexistence_coordinators_under()
