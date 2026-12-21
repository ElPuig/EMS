# -*- coding: utf-8 -*-

from odoo import models

# The card layout's family for the notices EMS sends to its staff (issue #775): every
# message_notify()/_ems_notify() of EMS passes it, so they look like the rest of EMS's emails.
STAFF_MAIL_LAYOUT = 'ems.mail_layout_staff'
# ...and for a conversation with a student or a family on their chatter or their enrolment's.
CONTACTS_MAIL_LAYOUT = 'ems.mail_layout_contacts'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _ems_reply_to(self):
        """The address an answer to an email this partner caused should go to: their own, as
        long as they are a person working at the centre (an internal user other than OdooBot,
        which is who scheduled actions run as). Empty otherwise, which leaves the email with
        the reply address it would have had anyway. Used by message_notify() below and by the
        email templates sent on someone's request (`{{ user.partner_id._ems_reply_to() }}`)."""
        self.ensure_one()
        if self == self.env.ref('base.partner_root') or not self.sudo().user_ids.filtered(lambda user: not user.share):
            return ''
        return self.email_formatted or ''

    def _ems_contact_mail_layout(self, kwargs):
        """Gives a message written on the chatter of a student or a family (this partner), a
        comment to them or a note to colleagues, EMS's card layout, unless the caller chose one
        (e.g. Odoo's own quotation email, a template sent through the composer). Automatic
        notifications keep theirs. Issue #775."""
        if kwargs.get('message_type') == 'comment' and not kwargs.get('email_layout_xmlid') \
                and self[:1].contact_type in ('student', 'family'):
            kwargs['email_layout_xmlid'] = CONTACTS_MAIL_LAYOUT
        return kwargs

    def message_post(self, **kwargs):
        return super().message_post(**self._ems_contact_mail_layout(kwargs))


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    def _ems_sync_user_tasks(self, activity_type, users, date_deadline, done=False, summary=None):
        """Keeps one `activity_type` task per user of `users` on this record, due on
        `date_deadline`: the ones of anybody else are removed, the due date is kept in step, and
        with `done` they are all marked as done instead. Scheduled quietly
        (mail_activity_quick_update): the daily summary is how their owners hear of them. Returns
        the users who got a new task. Call it with sudo: a task for somebody else is not what the
        record rules decide. Used by the Quality agreements and minutes (issue #753), and by the
        Erasmus+ paths with the step as the tasks' `summary` (issue #1000): with one, only the tasks
        of that name are kept in step, so a record may have several."""
        self.ensure_one()
        tasks = self.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type
                                           and (not summary or activity.summary == summary))
        if done:
            tasks.action_feedback()
            return users.browse()
        stale = tasks.filtered(lambda task: task.user_id not in users)
        stale.unlink()
        tasks -= stale
        tasks.filtered(lambda task: task.date_deadline != date_deadline).date_deadline = date_deadline
        new_users = users - tasks.user_id
        for user in new_users:
            self.with_context(mail_activity_quick_update=True).activity_schedule(
                activity_type_id=activity_type.id, user_id=user.id, date_deadline=date_deadline, summary=summary)
        return new_users

    def _ems_notify(self, partners, message):
        """A note addressed to these partners only: unlike a comment, it is not sent to every
        follower of the record - whoever else follows it does not need each reminder. Used by
        the absence requests (hr.leave) and the detected absences (ems.absence_pending)."""
        self.ensure_one()
        if partners:
            self.message_post(body=message, partner_ids=partners.ids, subtype_xmlid='mail.mt_note',
                              email_layout_xmlid=STAFF_MAIL_LAYOUT)

    def _ems_remind_at_workday_start(self, user, compose, today, now, started, reminder_field, interval):
        """Sends `user` a reminder note when `interval` days have passed since the last one
        (`reminder_field`, stamped with the day) and their working day `today` has started.
        `compose(user)` writes the message, in the reader's own language. `started` is the
        scheduled action's per-run cache (res.users._ems_workday_started). Shared by the absence
        reminders (hr.leave and ems.absence_pending, issue #696)."""
        self.ensure_one()
        last = self[reminder_field]
        if last and (today - last).days < interval:
            return False
        if not user or not user._ems_workday_started(today, now, started):
            return False
        self._ems_notify(user.partner_id, compose(user))
        self[reminder_field] = today
        return True

    def _ems_report_at_workday_start(self, users, compose, activity_xmlid, today, now, started, reported_field):
        """Reports the record once to `users` (a note and an activity each) as soon as the working
        day of one of them has started, and sets `reported_field`. The note is their email: the
        activity is scheduled quietly (mail_activity_quick_update), so it sends no second one."""
        self.ensure_one()
        if not any(user._ems_workday_started(today, now, started) for user in users):
            return False
        self._ems_notify(users.partner_id, compose(users[:1]))
        for user in users:
            self.with_context(mail_activity_quick_update=True).activity_schedule(
                activity_xmlid, date_deadline=today, user_id=user.id)
        self[reported_field] = True
        return True

    def _notify_get_recipients_groups(self, message, model_description, msg_vals=None):
        """`ems_notify_button_home` in the context: the button of the email to internal users opens
        EMS's home page instead of the record. For a notice sent on a record that is not what it is about:
        the daily summary is sent on its reader's own partner, whose card is no place to send them
        (issue #1023). The address is worked out here: the context, which a caller chooses, can
        never point the button anywhere else."""
        groups = super()._notify_get_recipients_groups(message, model_description, msg_vals=msg_vals)
        if self.env.context.get('ems_notify_button_home'):
            url = f"{self.get_base_url()}/odoo"
            for name, _match, data in groups:
                if name == 'user':
                    data.update(has_button_access=True, button_access={'url': url})
        return groups

    def message_notify(self, **kwargs):
        """A direct notice ("you have been sent to cover this class") is answered to the person
        who caused it (issue #607). Odoo's own reply address is the company's catchall mailbox,
        meant for answers that are filed on the record's thread: a notice is not part of any
        thread, so there the answer reached nobody. A notice nobody caused (a scheduled action,
        running as OdooBot) keeps that mailbox."""
        if 'reply_to' not in kwargs:
            author_id = self._message_compute_author(
                kwargs.get('author_id'), kwargs.get('email_from'), raise_on_email=False)[0]
            reply_to = self.env['res.partner'].browse(author_id)._ems_reply_to() if author_id else ''
            if reply_to:
                kwargs['reply_to'] = reply_to
        return super().message_notify(**kwargs)
