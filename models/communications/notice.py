# -*- coding: utf-8 -*-

import logging

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import email_normalize

_logger = logging.getLogger(__name__)

class EmsNotice(models.Model):
    _name = "ems.notice"
    _description = "Notice: a bulk email sent to groups of students and/or their families."
    _inherit = ['ems.base']
    _order = "create_date desc"

    subject = fields.Char(string="Subject", required=True)
    group_ids = fields.Many2many(string="Groups", comodel_name="ems.group")
    recipient_type = fields.Selection(
        string="Send to",
        selection=[('students', 'Students'), ('families', 'Families'), ('both', 'Both')],
        required=True,
        default='both',
    )
    recipient_email_type = fields.Selection(
        string="Recipient email",
        selection=[('corporate', 'Corporate'), ('personal', 'Personal'), ('both', 'Both')],
        required=True,
        default='both',
    )
    use_schedule = fields.Boolean(string="Schedule sending", default=False)
    scheduled_date = fields.Datetime(string="Scheduled on")
    message = fields.Html(string="Message", required=True, sanitize=True)
    signature = fields.Html(
        string="Signature",
        default=lambda self: self.env.company.notice_email_signature,
    )
    state = fields.Selection(
        string="State",
        selection=[('draft', 'Draft'), ('scheduled', 'Scheduled'), ('sent', 'Sent'), ('failed', 'Failed')],
        default='draft',
        readonly=True,
        copy=False,
    )
    sent_date = fields.Datetime(string="Sent on", readonly=True, copy=False)
    sent_by = fields.Many2one(string="Sent by", comodel_name="res.users", readonly=True, copy=False)
    notice_line_ids = fields.One2many(
        string="Recipient list",
        comodel_name="ems.notice.line",
        inverse_name="notice_id",
        copy=True
    )
    recipient_count = fields.Integer(
        string="# Recipients",
        compute="_compute_recipient_count",
        store=False,
    )
    has_families = fields.Boolean(
        string="Includes families",
        compute="_compute_has_families",
        store=False,
    )
    can_cancel = fields.Boolean(
        string="Can cancel",
        compute="_compute_can_cancel",
        store=False,
    )
    # Whether the current user may edit, send or cancel this notice: its creator, or someone above
    # them in the chain of command (security/rules/communications.xml). Hides the form's actions
    # from everyone else, who may still read it (e.g. another Head of Studies, for supervision).
    can_manage = fields.Boolean(
        string="Can manage",
        compute="_compute_can_manage",
        store=False,
    )

    @api.depends('notice_line_ids')
    def _compute_recipient_count(self):
        for notice in self:
            notice.recipient_count = len(notice.notice_line_ids)

    @api.depends('recipient_type')
    def _compute_has_families(self):
        for notice in self:
            notice.has_families = notice.recipient_type in ('families', 'both')

    @api.depends('state', 'use_schedule', 'notice_line_ids.notification_id.state')
    def _compute_can_cancel(self):
        RUNNING = {'started', 'done', 'failed'}
        for notice in self:
            if notice.state != 'scheduled' or not notice.use_schedule:
                notice.can_cancel = False
                continue
            notice.can_cancel = not any(
                line.notification_id and line.notification_id.state in RUNNING
                for line in notice.notice_line_ids
            )

    @api.depends_context('uid')
    def _compute_can_manage(self):
        # A record still being created carries a NewId, which the rule check skips: a new notice
        # is always the user's own.
        writable = self._filtered_access('write')
        for notice in self:
            notice.can_manage = notice in writable

    def _compute_display_name(self):
        for notice in self:
            notice.display_name = notice.subject or _("(New notice)")

    def _student_emails(self, student, recipient_email_type):
        """Return the list of candidate email addresses for a student, per recipient_email_type."""
        emails = []
        if recipient_email_type in ('corporate', 'both') and student.student_email:
            emails.append(student.student_email)
        if recipient_email_type in ('personal', 'both') and student.email:
            emails.append(student.email)
        return emails

    def _build_auto_lines(self, groups, recipient_type, recipient_email_type, seen_emails):
        """Return (new_lines, skipped_student_names) for the given groups.

        skipped_student_names lists students who ended up with no candidate address at
        all for the current recipient_email_type (e.g. 'corporate' selected but the
        student has no student_email yet) - not students who simply got fewer lines
        than 'both' would have produced.
        """
        new_lines = self.env['ems.notice.line']
        skipped_student_names = []
        for group in groups:
            for student in group.main_student_ids.filtered(lambda s: s.contact_type == 'student'):
                if recipient_type in ('students', 'both'):
                    student_emails = self._student_emails(student, recipient_email_type)
                    if not student_emails:
                        skipped_student_names.append(student.name)
                    for email in student_emails:
                        if email not in seen_emails:
                            seen_emails.add(email)
                            new_lines |= self.env['ems.notice.line'].new({
                                'partner_id': student.id,
                                'email': email,
                                'student_id': student.id,
                                'recipient_type': 'student',
                                'source_group_id': group.id,
                            })

                if recipient_type in ('families', 'both'):
                    if not student.is_adult or student.auth_share:
                        for relation in student.relation_all_ids:
                            family = relation.other_partner_id
                            if family.contact_type == 'family' and family.email:
                                if family.email not in seen_emails:
                                    seen_emails.add(family.email)
                                    new_lines |= self.env['ems.notice.line'].new({
                                        'partner_id': family.id,
                                        'email': family.email,
                                        'student_id': student.id,
                                        'recipient_type': 'family',
                                        'source_group_id': group.id,
                                    })
        return new_lines, skipped_student_names

    @api.onchange('group_ids', 'recipient_type', 'recipient_email_type')
    def _onchange_groups(self):
        # Manual lines: those not linked to any auto-populated group
        manual_lines = self.notice_line_ids.filtered(lambda l: not l.source_group_id)
        seen_emails = set(manual_lines.mapped('email'))
        new_auto_lines, skipped_student_names = self._build_auto_lines(
            self.group_ids, self.recipient_type, self.recipient_email_type, seen_emails
        )
        self.notice_line_ids = manual_lines | new_auto_lines
        if skipped_student_names:
            return {'warning': {
                'title': _("Students excluded"),
                'message': _(
                    "The following students have no email address matching your "
                    "'Recipient email' choice, so they were not added to the recipient "
                    "list:\n%s"
                ) % "\n".join(skipped_student_names),
            }}

    def unlink(self):
        sent = self.filtered(lambda notice: notice.state != 'draft')
        if sent:
            raise UserError(_(
                "Cannot delete a notice that has already been scheduled, sent or failed to "
                "send. Please archive it instead."
            ))
        return super().unlink()

    def action_send(self):
        self.ensure_one()
        if self.state not in ('draft',):
            raise UserError(_("Only draft notices can be sent."))

        lines_to_send = self.notice_line_ids.filtered(lambda l: not l.notification_id)
        if not lines_to_send:
            raise UserError(_("No recipients to send to. Add recipients in the 'Sending status' section."))

        eta = self.scheduled_date if self.use_schedule else False
        for line in lines_to_send:
            job_rec = line.with_delay(
                eta=eta,
                description=f"Notice '{self.subject}': line ID={line.id}",
            ).send_notification()
            job = self.sudo().env['queue.job'].search([('uuid', '=', job_rec.uuid)]) or False
            if job:
                line.sudo().write({'notification_id': job.id})

        self.write({'state': 'scheduled', 'sent_by': self.env.uid})
        self.chatter(_("Notice scheduled. %d email(s) enqueued.") % len(lines_to_send))
        return True

    def _send_or_keep_draft(self):
        """Sends each of these draft notices as action_send does, for the guard duty board, where
        accepting an arrangement is the confirmation (issue #652): nobody reviews the notice first.
        One that cannot be sent (no recipients, a sender without an email address...) stays a
        draft, untouched, for the planner to review and send from its own form. Returns
        `(drafts, error)`: the notices still in draft, and the reason the first of them failed."""
        drafts, error = self.browse(), False
        for notice in self:
            try:
                with self.env.cr.savepoint():
                    notice.action_send()
            except UserError as exception:
                _logger.info("Notice %s left in draft: %s", notice.id, exception)
                drafts |= notice
                error = error or str(exception)
        return drafts, error

    def _check_and_finalize(self, just_succeeded_line=None):
        """Update state once all jobs reach a terminal state.

        Called after each successful send (just_succeeded_line = the line whose job
        just finished but whose queue.job record is still 'started') and by the cron
        to handle failed jobs.
        """
        PENDING = {'draft', 'pending', 'enqueued', 'started'}
        for notice in self:
            if notice.state != 'scheduled':
                continue
            has_pending = False
            has_failed = False
            for line in notice.notice_line_ids:
                if just_succeeded_line and line.id == just_succeeded_line.id:
                    continue  # treat as done — the job is about to transition
                status = line.display_status
                if status in PENDING:
                    has_pending = True
                elif status == 'failed':
                    has_failed = True
            if has_pending:
                continue
            if has_failed:
                notice.write({'state': 'failed'})
            else:
                notice.write({'state': 'sent', 'sent_date': fields.Datetime.now()})

    def action_cancel(self):
        self.ensure_one()
        if not self.can_cancel:
            raise UserError(_("This notice cannot be cancelled: it has already been sent or is being processed."))
        for line in self.notice_line_ids:
            if line.notification_id and line.notification_id.state in ('pending', 'enqueued'):
                line.notification_id.button_cancelled()
            line.write({'notification_id': False})
        self.write({'state': 'draft'})
        self.chatter(_("Notice cancelled and returned to draft."))
        return True


class EmsNoticeLine(models.Model):
    _name = "ems.notice.line"
    _description = "Notice line: one email recipient per row."
    _inherit = ['ems.base']

    notice_id = fields.Many2one(
        string="Notice",
        comodel_name="ems.notice",
        ondelete='cascade',
        required=True,
        index=True,
    )
    partner_id = fields.Many2one(string="Contact", comodel_name="res.partner", index=True)
    email = fields.Char(string="Email", required=True)
    student_id = fields.Many2one(
        string="Student",
        comodel_name="res.partner",
        domain="[('contact_type', '=', 'student')]",
        index='btree_not_null',
    )
    recipient_type = fields.Selection(
        string="Type",
        selection=[('student', 'Student'), ('family', 'Family')],
    )
    source_group_id = fields.Many2one(
        string="Source group",
        comodel_name="ems.group",
        ondelete='set null',
    )
    notification_id = fields.Many2one(string="Notification", comodel_name="queue.job", copy=False, index='btree_not_null')
    schedule_date = fields.Datetime(string="Scheduled on", related="notification_id.eta")
    exception = fields.Text(string="Exception", related="notification_id.exc_info")
    display_status = fields.Selection(
        string="Status",
        selection=[
            ('draft', 'Not queued'),
            ('pending', 'Pending'),
            ('enqueued', 'Enqueued'),
            ('started', 'In progress'),
            ('done', 'Sent'),
            ('failed', 'Failed'),
        ],
        compute="_compute_display_status",
        store=False,
    )

    @api.depends('notification_id', 'notification_id.state')
    def _compute_display_status(self):
        for line in self:
            job_state = line.notification_id.state if line.notification_id else 'draft'
            line.display_status = 'draft' if job_state == 'cancelled' else job_state

    @api.constrains('email')
    def _check_email_format(self):
        for line in self:
            if not email_normalize(line.email):
                raise ValidationError(_("%(email)s is not a valid email address.", email=line.email))

    def send_notification(self):
        self.ensure_one()

        # Register a postrollback hook so that if this job fails (transaction
        # rolls back), the notice state is still updated. Queue.job marks
        # the job as 'failed' in a separate committed cursor BEFORE the rollback,
        # so by the time this hook runs the job state is already 'failed' in the DB.
        notice_id = self.notice_id.id
        db_name = self.env.cr.dbname

        def _on_failure():
            import odoo
            with odoo.registry(db_name).cursor() as cr:
                odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})['ems.notice']\
                    .browse(notice_id)._check_and_finalize()

        self.env.cr.postrollback.add(_on_failure)

        template = self.env.ref('ems.mail_notice', raise_if_not_found=True)
        lang = self.partner_id.lang if self.partner_id else False
        tmpl = template.with_context(lang=lang).sudo() if lang else template.sudo()

        rendered = tmpl._generate_template([self.id], ['body_html'])
        body_html = rendered.get(self.id, {}).get('body_html', '')
        body_html = self._prepare_body_for_email(body_html)

        tmpl.send_mail(
            self.id,
            force_send=True,
            email_values={'email_to': self.email, 'body_html': body_html},
        )
        self.notice_id.sudo()._check_and_finalize(just_succeeded_line=self)
        return True

    def _prepare_body_for_email(self, body_html):
        """Replace image URLs/data-URIs with publicly accessible access-token URLs."""
        import re
        from markupsafe import Markup
        from lxml import html as lxml_html

        if not body_html:
            return body_html

        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')

        try:
            doc = lxml_html.fromstring(f'<div>{body_html}</div>')
        except Exception:
            return body_html

        for img in doc.iter('img'):
            src = img.get('src') or ''

            if src.startswith('data:image/'):
                m = re.match(r'data:(image/[^;]+);base64,(.+)', src, re.DOTALL)
                if not m:
                    continue
                mime_type, b64_data = m.group(1), m.group(2).strip()
                ext = mime_type.split('/')[-1]
                try:
                    attachment = self.env['ir.attachment'].sudo().create({
                        'name': f'image.{ext}',
                        'datas': b64_data,
                        'mimetype': mime_type,
                        'res_model': self._name,
                        'res_id': self.id,
                    })
                    attachment.generate_access_token()
                    img.set('src', f'{base_url}/web/image/{attachment.id}?access_token={attachment.access_token}')
                except Exception:
                    pass

            else:
                m = re.search(r'/web/image/(\d+)', src)
                if not m:
                    continue
                attachment_id = int(m.group(1))
                attachment = self.env['ir.attachment'].sudo().browse(attachment_id)
                if not attachment.exists():
                    continue
                if not attachment.access_token:
                    attachment.generate_access_token()
                img.set('src', f'{base_url}/web/image/{attachment_id}?access_token={attachment.access_token}')

        result = lxml_html.tostring(doc, encoding='unicode', method='html')
        if result.startswith('<div>') and result.endswith('</div>'):
            result = result[5:-6]
        return Markup(result)

    def open_notification_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'queue.job',
            'res_id': self.notification_id.id,
            'view_id': self.env.ref('queue_job.view_queue_job_form').id,
            'view_mode': 'form',
            'target': 'new',
        }

    def open_exception_popup(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Error details'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('ems.view_notice_line_exception_popup').id,
            'target': 'new',
            'flags': {'mode': 'readonly'},
        }
