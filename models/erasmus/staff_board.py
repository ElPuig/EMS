# -*- coding: utf-8 -*-
"""Issue #1065 - what a teacher who applies to a staff call reads: what comes now, on the call and on
their own application. Nothing here is stored nor decides anything: the actions and their checks are
in staff_backend.py. See docs/en/developers/erasmus/erasmus.md, "The teacher's screens"."""

from odoo import _, api, fields, models

from .application import PLAN_FIELDS


class EmsErasmusCall(models.Model):
    _inherit = 'ems.erasmus.call'

    staff_now_title = fields.Char(string="What to do in the call", compute='_compute_staff_now')
    staff_now_text = fields.Char(string="What to do in the call, explained", compute='_compute_staff_now')
    staff_now_action = fields.Selection(string="What the applicant can do in the call", compute='_compute_staff_now',
                                        selection=[('start', "Start the application"),
                                                   ('continue', "Continue the application"),
                                                   ('open', "Open the application")])

    @api.depends_context('uid', 'lang')
    @api.depends('state', 'date_open', 'date_close')
    def _compute_staff_now(self):
        """One sentence and, at most, one action: every one of them is `action_staff_apply`."""
        now = self._ems_now()
        for call in self:
            action = False
            opens, closes = call._ems_local_format(call.date_open), call._ems_local_format(call.date_close)
            own = call.staff_application_id.sudo()  # the reader's own one
            if own and own.state == 'draft' and own._ems_portal_editable():
                action, title = 'continue', _("Finish your application")
                text = _("You have not submitted it yet. You have until %s.", closes)
            elif own:
                action, title = 'open', _("Your application")
                following = own._ems_staff_next()
                text = following['staff_next_step']
                if following['staff_next_deadline']:
                    text = _("%(step)s Before %(date)s.", step=text, date=following['staff_next_deadline'])
            elif call.is_accepting:
                action, title = 'start', _("Submit your application")
                text = _("Until %s. You can change it until then.", closes)
            elif call.state == 'published' and call.date_open > now:
                title = _("It is not open yet")
                text = _("You can apply from %(start)s to %(end)s.", start=opens, end=closes)
            else:
                title, text = _("It no longer takes applications"), _("It closed on %s.", closes)
            call.update({'staff_now_title': title, 'staff_now_text': text, 'staff_now_action': action})


class EmsErasmusApplication(models.Model):
    _inherit = 'ems.erasmus.application'

    def _ems_staff_missing(self):
        """What is still missing to submit, in words: the same things action_submit() asks for."""
        self.ensure_one()
        missing = [self._fields[name]._description_string(self.env) for name in PLAN_FIELDS if not self[name]]
        if not self.declared_centre_start_date:
            missing.append(_("Since when you work at the centre"))
        missing += self.document_ids.filtered(lambda line: line.is_required and not line.attachment_ids).mapped('name')
        if not self._ems_identity_document():
            missing.append(_("Your DNI or NIE (or passport), in My Profile"))
        return missing
