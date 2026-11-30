# -*- coding: utf-8 -*-

import json

from odoo import fields, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.exceptions import UserError
from odoo.http import request

WALKOUTS = '/my/vagues'


class EmsPortalStudentWalkoutController(CustomerPortal):
    """Issue #800: student walkout proposals on the portal. The student is always the logged-in user's
    own partner (never a family acting for its child), and no partner id travels in a form; a family
    only ratifies, for the children it was asked about. sudo
    because portal users have no ACL on these models; every check is in ems.student_walkout's
    _ems_portal_* methods. See docs/en/developers/attendance/student_walkout.md."""

    @staticmethod
    def _ems_partner():
        partner = request.env.user.partner_id
        return partner if partner._ems_walkout_portal_student() else None

    def _ems_walkout(self, walkout_id):
        """A call the logged-in student is in, or opened."""
        partner = self._ems_partner()
        if not partner:
            return None
        walkout = partner._ems_walkout_calls().filtered(lambda walkout: walkout.id == walkout_id)
        return walkout or None

    @staticmethod
    def _ems_error_redirect(page, error):
        request.session['ems_walkout_error'] = error.args[0] if error.args else ''
        return request.redirect(f'{page}?error=1')

    def _ems_render(self, template, values, **kwargs):
        page = self._prepare_portal_layout_values()
        page.update({
            'page_name': 'walkouts',
            'error_message': request.session.pop('ems_walkout_error', None) if kwargs.get('error') else None,
            **values,
        })
        return request.render(template, page)

    @http.route(WALKOUTS, type='http', auth='user', website=True)
    def portal_walkouts(self, **kwargs):
        family = request.env.user.partner_id
        if family._ems_walkout_portal_family():
            # A family acknowledges receipt, and says whether it agrees, that its minor children join a walkout.
            lines = family._ems_walkout_family_lines()
            if not lines:
                return request.redirect('/my/home')
            return self._ems_render('ems.portal_student_walkout_family', {
                'lines': lines,
                'ratification_labels': dict(lines._fields['ratification']._description_selection(request.env)),
                'saved': kwargs.get('saved'),
            }, **kwargs)
        partner = self._ems_partner()
        if not partner or not partner._ems_walkout_portal_visible():
            return request.redirect('/my/home')
        return self._ems_render('ems.portal_student_walkouts', {
            'partner': partner,
            'walkouts': partner._ems_walkout_calls(),
            'can_open': bool(partner._ems_walkout_opener_group()),
        }, **kwargs)

    @http.route(f'{WALKOUTS}/ratifica/<int:line_id>', type='http', auth='user', methods=['POST'], website=True)
    def portal_walkout_ratify(self, line_id, decision=None, **post):
        """The logged-in family ratifies (or refuses) that one of its children joins: only a line it
        was asked about (res.partner._ems_walkout_family_lines)."""
        family = request.env.user.partner_id
        line = family._ems_walkout_portal_family() and family._ems_walkout_family_lines().filtered(
            lambda line: line.id == line_id)
        if not line:
            return request.redirect('/my/home')
        ratifies = decision == 'yes'
        try:
            line.walkout_id._ems_portal_ratify(family, line, ratifies)
        except UserError as error:
            return self._ems_error_redirect(WALKOUTS, error)
        # Issue #844: the page pops up what was saved (portal_student_walkout_saved_modal).
        return request.redirect(f"{WALKOUTS}?saved={'ratified' if ratifies else 'refused'}")

    @http.route(f'{WALKOUTS}/nova', type='http', auth='user', methods=['GET'], website=True)
    def portal_walkout_new(self, **kwargs):
        partner = self._ems_partner()
        group = partner and partner._ems_walkout_opener_group()
        if not group:
            return request.redirect(WALKOUTS)
        Walkout = request.env['ems.student_walkout'].sudo()
        # What does not depend on the walkout day; the length of the vote is asked for once it is chosen.
        calendar = Walkout._ems_projected_calendar(partner._ems_walkout_opener_groups())
        days = Walkout._ems_walkout_days(calendar)
        return self._ems_render('ems.portal_student_walkout_new', {
            'group': group,
            'calendar': calendar,
            'vote_start': Walkout.format_local_datetime(calendar['vote_start']),
            # The only days the calendar lets the delegate pick.
            'days': days,
            'days_json': json.dumps([fields.Date.to_string(day) for day in days]),
            'count_description': Walkout._ems_count_description(calendar['plan']['rule']),
        }, **kwargs)

    @http.route(f'{WALKOUTS}/nova/calendari', type='json', auth='user', website=True)
    def portal_walkout_calendar(self, walkout_date=None):
        """Issue #839: the slider that chooses how long the group votes in a proposal for `walkout_date`,
        or why that day cannot be proposed. Only for who may propose one."""
        partner = self._ems_partner()
        groups = partner and partner._ems_walkout_opener_groups()
        if not groups:
            return {}
        try:
            day = fields.Date.to_date(walkout_date)
        except ValueError:
            day = None  # not a date: refused as a missing day
        try:
            return request.env['ems.student_walkout'].sudo()._ems_portal_slider(groups, day)
        except UserError as error:
            return {'error': error.args[0]}

    @http.route(f'{WALKOUTS}/nova', type='http', auth='user', methods=['POST'], website=True)
    def portal_walkout_open(self, walkout_date=None, notes=None, vote_until=None, **post):
        partner = self._ems_partner()
        if not partner:
            return request.redirect('/my/home')
        files = [(upload.filename, upload.read()) for upload in request.httprequest.files.getlist('union_call')
                 if upload.filename]
        Walkout = request.env['ems.student_walkout'].sudo()
        try:
            walkout = Walkout._ems_portal_open(partner, {
                'walkout_date': fields.Date.to_date(walkout_date) if walkout_date else None, 'notes': notes,
                'vote_until': fields.Datetime.to_datetime(vote_until or None)}, files)
        except (UserError, ValueError) as error:
            return self._ems_error_redirect(f'{WALKOUTS}/nova', error)
        return request.redirect(f'{WALKOUTS}/{walkout.id}?opened=1')

    @http.route(f'{WALKOUTS}/<int:walkout_id>', type='http', auth='user', website=True)
    def portal_walkout(self, walkout_id, **kwargs):
        walkout = self._ems_walkout(walkout_id)
        if not walkout:
            return request.redirect(WALKOUTS)
        partner = self._ems_partner()
        line = walkout.line_ids.filtered(lambda line: line.student_id == partner)
        return self._ems_render('ems.portal_student_walkout', {
            'walkout': walkout,
            'line': line,
            'can_vote': bool(line.has_portal) and walkout._ems_phase_open('voting'),
            # Joining is for every student of the call, also one who got portal access after the
            # proposal (issue #830); the vote only for who had it then.
            'can_join': bool(line) and walkout._ems_phase_open('joining'),
            'can_manage': walkout.state in ('voting', 'joining') and walkout._ems_is_manager(partner),
            'state_labels': dict(walkout._fields['state']._description_selection(request.env)),
            'opened': kwargs.get('opened'),
            'saved': kwargs.get('saved'),
        }, **kwargs)

    @http.route(f'{WALKOUTS}/<int:walkout_id>/<string:step>', type='http', auth='user', methods=['POST'],
                website=True)
    def portal_walkout_step(self, walkout_id, step, **post):
        """Vote, say whether one joins, or cancel the proposal. Issue #844: the page then pops up what was
        saved (`saved`: vote, join)."""
        walkout = self._ems_walkout(walkout_id)
        if not walkout:
            return request.redirect(WALKOUTS)
        partner = self._ems_partner()
        page = f'{WALKOUTS}/{walkout.id}'
        try:
            if step == 'vota':
                walkout._ems_portal_vote(partner, post.get('group_vote'))
                saved = 'vote'
            elif step == 'suma':
                walkout._ems_portal_join(partner, post.get('joins') == 'yes')
                saved = 'join'
            elif step == 'anulla':
                walkout._ems_portal_cancel(partner)
                return request.redirect(WALKOUTS)
            else:
                return request.redirect(page)
        except UserError as error:
            return self._ems_error_redirect(page, error)
        return request.redirect(f'{page}?saved={saved}')

    @http.route(f'{WALKOUTS}/<int:walkout_id>/fitxer/<int:attachment_id>', type='http', auth='user', website=True)
    def portal_walkout_file(self, walkout_id, attachment_id, **kwargs):
        """The supporting document, or the minute once the vote is closed."""
        walkout = self._ems_walkout(walkout_id)
        attachment = walkout and (walkout.attachment_ids | walkout.pdf_attachment_id).filtered(
            lambda attachment: attachment.id == attachment_id)
        if not attachment:
            return request.redirect(WALKOUTS)
        return request.env['ir.binary']._get_stream_from(attachment).get_response(as_attachment=True)
