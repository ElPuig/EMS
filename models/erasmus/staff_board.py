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

    staff_rail_html = fields.Html(string="My application's path", compute='_compute_staff_now', sanitize=False)
    staff_now_title = fields.Char(string="What comes now for me", compute='_compute_staff_now')
    staff_now_text = fields.Char(string="What comes now for me, explained", compute='_compute_staff_now')
    staff_result_text = fields.Char(string="My result", compute='_compute_staff_now')
    staff_documents_todo = fields.Integer(string="Documents to hand in", compute='_compute_staff_now')
    staff_documents_text = fields.Char(string="My documents, in words", compute='_compute_staff_now')

    @api.depends_context('uid', 'lang')
    @api.depends('state', 'offer_ids.state', 'mobility_ids.state', 'resolution_line_ids', 'document_ids.review_state',
                 'document_ids.attachment_ids')
    def _compute_staff_now(self):
        for application in self:
            if not application.staff_own:
                application.update({'staff_rail_html': False, 'staff_now_title': False, 'staff_now_text': False,
                                    'staff_result_text': False, 'staff_documents_todo': 0,
                                    'staff_documents_text': False})
                continue
            own = application.sudo()
            title, text = own._ems_staff_now()
            todo = own._ems_documents_to_correct().filtered(
                lambda line, partner=own.partner_id: line._ems_staff_uploadable(partner))
            application.update({
                'staff_rail_html': own._ems_staff_rail(), 'staff_now_title': title, 'staff_now_text': text,
                'staff_result_text': own._ems_staff_result(), 'staff_documents_todo': len(todo),
                'staff_documents_text': _("%s to hand in", len(todo)) if todo else _("Nothing left to hand in"),
            })

    def _ems_staff_now(self):
        """(title, sentence) of what comes now: the portal's sentence (`_ems_staff_next()`), with a title
        for whoever reads only that."""
        self.ensure_one()
        call, state = self.call_id, self.state
        following = self._ems_staff_next()
        text, before = following['staff_next_step'], following['staff_next_deadline']
        if before:
            text = _("%(step)s Before %(date)s.", step=text, date=before)
        if state == 'draft' and self._ems_portal_editable():
            return (_("Finish your application"),
                    _("You have not submitted it yet. You have until %s.", call._ems_local_format(call.date_close)))
        if state == 'submitted' and self._ems_portal_editable():
            text = _("%(step)s You can change it until %(date)s.", step=text,
                     date=call._ems_local_format(call.date_close))
        if self.offer_ids.filtered(lambda offer: offer.state == 'pending'):
            return (_("You have a place! Do you accept it?"),
                    _("Answer before %s. With no answer, the place goes to the next person on the reserve list.",
                      before))
        if state == 'renounced' or self.mobility_ids[:1].state == 'cancelled':
            return ((_("You did not answer in time"), text) if self._ems_offer_expired()
                    else (_("You have renounced the place"), False))
        titles = {
            'draft': _("It was not submitted"), 'not_submitted': _("It was not submitted"),
            'submitted': _("Your application is submitted"), 'subsanation': _("Correct your documents"),
            'excluded': _("Your application is excluded"),
            'admitted': _("You have a provisional result") if self._ems_staff_provisional()
            else _("Your application is admitted"),
            'selected': _("You are selected"), 'reserve': _("You are on the reserve list"),
            'not_selected': _("You have not been selected"), 'accepted': _("The place is yours")}
        return titles.get(state) or _("Your application"), False if state == 'not_selected' else text

    def _ems_staff_provisional(self):
        return 'provisional' in self.call_id._ems_published_resolutions().mapped('kind')

    def _ems_staff_rail(self):
        """The portal's eight steps, with the three of the mobility in one (it has its own form). Once
        the application goes no further, the steps left do not apply."""
        self.ensure_one()
        steps = self._ems_portal_progress()['steps']
        statuses = [status for _label, status in steps[5:]]
        mobility = next((status for status in ('failed', 'current') if status in statuses),
                        'done' if set(statuses) == {'done'} else 'current' if 'done' in statuses else 'todo')
        steps = [*zip(('application', 'review', 'rating', 'resolution', 'place'), steps[:5]),
                 ('mobility', (_("Mobility"), mobility))]
        over = any(status == 'failed' for _key, (_label, status) in steps) and not self._ems_portal_claimable()
        states = {'done': 'past', 'current': 'now', 'failed': 'now', 'todo': 'skip' if over else 'next'}
        return self.env['ems.erasmus.steps.mixin']._ems_rail_html(
            [(key, label, states[status]) for key, (label, status) in steps])

    def _ems_staff_result(self):
        """Their line of the last list published with positions, or of the admission one."""
        self.ensure_one()
        lines = self.resolution_line_ids.filtered(lambda line: line.resolution_id.state == 'published').sorted(
            lambda line: line.resolution_id.publish_date, reverse=True)
        line = lines.filtered(lambda line: line.kind != 'admission')[:1] or lines[:1]
        if not line:
            return False
        if line.kind == 'admission' or not line.rank:
            return dict(line._fields['result']._description_selection(self.env))[line.result]
        points = self.env['ems.erasmus.plan_rating']._ems_short_points(line.score_total)
        return _("Position %(rank)s, with %(points)s points", rank=line.rank, points=points)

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


class EmsErasmusMobility(models.Model):
    _inherit = 'ems.erasmus.mobility'

    staff_rail_html = fields.Html(string="My mobility's path", compute='_compute_staff_rail_html', sanitize=False)

    @api.depends_context('lang')
    @api.depends('phase')
    def _compute_staff_rail_html(self):
        """The phases of the mobility as the application's bar; a cancelled one has none."""
        phases = [phase for phase in self._fields['phase']._description_selection(self.env) if phase[0] != 'cancelled']
        keys = [key for key, _label in phases]
        for mobility in self:
            if mobility.phase not in keys:
                mobility.staff_rail_html = False
                continue
            here = len(keys) if mobility.phase == 'done' else keys.index(mobility.phase)
            mobility.staff_rail_html = self._ems_rail_html([
                (key, label, 'past' if position < here else 'now' if position == here else 'next')
                for position, (key, label) in enumerate(phases)])
