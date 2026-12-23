# -*- coding: utf-8 -*-

from odoo import _, models
from odoo.tools import format_datetime

from .group_mobility import FEWER_OPPORTUNITIES_POINTS, FILE_STATES
from .mobility_portal import portal_period, portal_task

# The states of a group mobility once the selection is approved: each student sees their result.
PUBLISHED_STATES = ('preparation', 'stay', 'return', 'done')


class EmsErasmusGroupMobility(models.Model):
    """Issue #1066 - where a student stands in a group mobility, for the portal: the card on
    /my/erasmus, the student's page and the order of the list read the same answer."""
    _inherit = 'ems.erasmus.group.mobility'

    def _ems_portal_view(self, partner):
        """{'status', 'rank', 'registration', 'participant', 'claimable', 'provisional', 'lists',
        'city', 'sentence', 'phase_sentence', 'fewer', 'tasks', 'step', 'strip'}. `rank` orders /my/erasmus: 0 something
        to do with a deadline or documents, 1 it can be enrolled in, 2 nothing asked."""
        self.ensure_one()
        registration = self.registration_ids.filtered(lambda registration: registration.partner_id == partner)
        participant = self.participant_ids.filtered(
            lambda participant: participant.partner_id == partner and participant.role == 'student'
            and participant.state == 'active')
        published = self.state in PUBLISHED_STATES
        lists = self.resolution_ids.filtered(
            lambda resolution: resolution.state == 'published') if registration.state == 'enrolled' \
            else self.env['ems.erasmus.resolution']
        provisional = lists.line_ids.filtered(
            lambda line: line.kind == 'provisional' and line.group_registration_id == registration)[:1]
        claimable = bool(provisional and not published and registration._ems_portal_claimable())
        if not registration or registration.state == 'withdrawn':
            status = 'withdrawn' if registration else 'open' if self.is_enrolling else 'closed'
        elif published and registration.result:
            status = registration.result
        else:
            status = 'provisional' if provisional and not published else 'enrolled'
        tasks = participant._ems_portal_tasks() if participant else []
        rank = 0 if tasks or claimable else 1 if status in ('open', 'withdrawn') and self.is_enrolling else 2
        return {
            'status': status, 'rank': rank, 'registration': registration, 'participant': participant,
            'lists': lists, 'provisional': provisional, 'claimable': claimable, 'tasks': tasks,
            'city': self.city or self.country_id.name or False,
            'sentence': self._ems_portal_sentence(status, registration, provisional),
            'phase_sentence': participant and self._ems_portal_phase_sentence(participant, tasks),
            'fewer': self._ems_portal_fewer(registration),
            'step': {'open': 0, 'closed': 0, 'withdrawn': 0, 'enrolled': 1, 'provisional': 2}.get(status, 4),
            'strip': self._ems_portal_strip(status, published),
        }

    def _ems_portal_strip(self, status, published):
        """The white strip under the drawing: (icon, label, value)."""
        dates = (_("Dates") if self.date_start else _("Planned dates"))
        strip = [('calendar', dates, portal_period(self.env, self.stay_start, self.stay_end))]
        if published:
            return strip
        strip.append(('users', _("Places"), _("%s students", self.student_places)))
        if status == 'open' or status == 'enrolled' and self.is_enrolling:
            strip.append(('clock', _("Enrolment until"), format_datetime(
                self.env, self.enrolment_close, tz=self.env['ems.datetime_utils'].company_tz_name(),
                dt_format='d MMMM, HH:mm')))
        return strip

    def _ems_portal_sentence(self, status, registration, provisional):
        results = dict(self.env['ems.erasmus.group.registration']._fields['result']._description_selection(self.env))
        if status == 'closed':
            return _("The enrolment is not open now.")
        if status == 'withdrawn':
            return _("You have withdrawn your enrolment.")
        if status == 'enrolled':
            return _("You are enrolled.") if self.is_enrolling \
                else _("The selection is in progress: you will receive your result by email.")
        if status == 'provisional':
            text = _("Provisional result: %s", results.get(provisional.result))
            if provisional.result == 'reserve':
                text += " - " + _("number %s on the reserve list", registration.reserve_position)
            elif provisional.result == 'excluded' and provisional.exclusion_reason:
                text += f" - {provisional.exclusion_reason}"
            return text
        if status == 'selected':
            return _("You have been selected: you have a place.")
        if status == 'reserve':
            return _("Reserve: number %s on the reserve list.", registration.reserve_position)
        if status == 'excluded':
            reason = registration._ems_exclusion_reason()
            return f"{results.get('excluded')} - {reason}" if reason else results.get('excluded')
        if status == 'renounced':
            return _("You have renounced the place.")
        return False

    def _ems_portal_phase_sentence(self, participant, tasks):
        """The sentence of the student's own page: nothing while the cards below say what to do."""
        if tasks:
            return False
        today = self.env['ems.datetime_utils'].get_local_today()
        if self.state == 'done':
            return _("Your mobility is closed. Thank you for taking part!")
        if self.state == 'return':
            return _("The Erasmus team will close your mobility once your record is complete.")
        if self.state == 'stay' or self.stay_start and self.stay_start <= today:
            return _("Enjoy your stay!")
        if participant.commitment_guardian_pending:
            return _("Your family has to sign your commitment letter too.")
        return _("Your record is up to date. Get ready for your stay!")

    def _ems_portal_fewer(self, registration):
        """What the student reads about the fewer opportunities they declared, from EMS's own check."""
        if registration.state != 'enrolled':
            return False
        registration = registration.sudo()
        check = registration.fewer_opportunities_check
        if check == 'yes':
            return _("Fewer opportunities: accredited by the Erasmus team.")
        if not registration.fewer_opportunities:
            return False
        return _("Fewer opportunities: the Erasmus team could not accredit it.") if check == 'no' \
            else _("Fewer opportunities: the Erasmus team will contact you to accredit it.")

    def _ems_portal_fewer_points(self):
        return f"{FEWER_OPPORTUNITIES_POINTS:g}"


class EmsErasmusGroupParticipant(models.Model):
    _inherit = 'ems.erasmus.group.participant'

    def _ems_portal_tasks(self):
        """What the student has to do now, as for an internship mobility: the commitment letter, the
        documents, the account for the pocket money, and the centre's satisfaction survey."""
        self.ensure_one()
        today = self.env['ems.datetime_utils'].get_local_today()
        mobility = self.group_mobility_id
        tasks = []
        if self.state == 'active' and mobility.state in FILE_STATES:
            if self.commitment_pending and self._ems_commitment_open():
                tasks.append(portal_task(today, 'commitment'))
            tasks += self.document_ids._ems_portal_tasks(self.partner_id)
            if self.sudo().grant_amount and not self._ems_payee_bank()[0]:
                tasks.append(portal_task(today, 'bank'))
        survey = self.partner_id._ems_erasmus_satisfaction_pending().filtered(
            lambda survey: survey.sudo().group_participant_id == self)[:1]
        if survey:
            tasks.append(portal_task(today, 'satisfaction', survey=survey))
        return tasks
