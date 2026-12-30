# -*- coding: utf-8 -*-
from odoo import _, models


class ResPartnerAuthorization(models.Model):
    """What a student's authorizations need from the partner itself: the email announcing new
    ones (shared by the send wizard and the day a student comes of age) and the 'Share with
    Family' form asked of a student who turns 18 (issue #525)."""
    _inherit = 'res.partner'

    def _ems_send_authorization_notification(self, authorizations, course, layout=False, email_values=None):
        """One email per recipient listing every authorization just sent for this student.

        Not one per authorization: a Departament d'Educació batch is routinely three or four
        forms at once, and that is how a family starts ignoring the channel. The recipient is
        the student himself when adult and his family when he is a minor
        (_ems_notification_recipients(), shared with the portal access wizard). It is signed and
        answered as the template says unless the caller gives another `layout` and `email_values`.

        Returns (emails queued, issue message or None).
        """
        self.ensure_one()
        template = self.env.ref('ems.email_template_authorization_send', raise_if_not_found=False)
        if not template:
            return 0, None
        recipients = self._ems_notification_recipients()
        if not recipients:
            return 0, _("%s: no family contact to notify") % self.name
        addressable = recipients.filtered('email')
        if not addressable:
            return 0, _("%(student)s: %(names)s has no email") % {
                'student': self.name, 'names': ', '.join(recipients.mapped('name'))}
        for recipient in addressable:
            # force_send=False: a whole-level batch must not be sent inline, it goes out
            # through the regular mail queue.
            template.with_context(
                lang=recipient.lang or self.lang,
                authorization_names=authorizations.mapped('template_id.name'),
                course_name=course.name,
                student_name=self.name,
            ).sudo().send_mail(
                self.id, force_send=False,
                email_layout_xmlid=layout, email_values={**(email_values or {}), 'email_to': recipient.email},
            )
        return len(addressable), None

    def _ems_on_coming_of_age(self):
        """The 'Share with Family' forms are only asked of adults (ems.authorization.template.
        _matches_student), so the day a student turns 18 the answer their family gave as a minor
        is cancelled - the family loses access to their data until they say otherwise - and they
        are asked, by email, to answer it themselves from the portal."""
        super()._ems_on_coming_of_age()
        templates = self.env['ems.authorization.template'].search([('auth_type', '=', 'share')])
        Authorization = self.env['ems.authorization']
        for student in self.filtered(lambda partner: partner.contact_type == 'student'):
            course = student._ems_course_in_force()
            level, study = student._ems_level_study_in_force()
            wanted = templates.filtered(lambda template: template._matches_student(student, level, study))
            if not (course and wanted):
                continue
            answered = Authorization.search([
                ('partner_id', '=', student.id), ('course_id', '=', course.id), ('template_id', 'in', wanted.ids)])
            # Clearing the document clears who answered and when (ems.authorization.write()).
            answered.write({'status': 'pending', 'signed_document': False})
            answered.response_field_ids.unlink()
            asked = answered | Authorization.create([{
                'partner_id': student.id, 'course_id': course.id, 'template_id': template.id, 'status': 'pending',
            } for template in wanted - answered.template_id])
            student._ems_send_authorization_notification(asked, course)
