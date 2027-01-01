# -*- coding: utf-8 -*-

from werkzeug.exceptions import abort

from odoo import _, models
from odoo.exceptions import AccessError
from odoo.http import request

from .former_student import FORMER_STUDENT_GROUP

# The pages of a former student's account (issue #1102), the only ones behind a login it may open.
FORMER_STUDENT_URL = '/my/calificaciones/historial'
FORMER_STUDENT_ROUTES = (FORMER_STUDENT_URL, f'{FORMER_STUDENT_URL}/pdf')


class IrHttp(models.AbstractModel):
    """Issue #1036: a link to the portal carrying ?ems_student=<id> (res.partner._ems_portal_url,
    in the emails about one student) selects that child for a family with several, so it lands on
    the right one: every page shows only the selected child (res.partner.get_portal_students)."""
    _inherit = 'ir.http'

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """Issue #1102: a former student's account only opens its grades. Everything else that asks
        for a login, and every portal page whatever it asks for, is refused here, so a route added
        later is refused too."""
        super()._pre_dispatch(rule, args)
        if not request.env.uid or not request.env.user.has_group(FORMER_STUDENT_GROUP):
            return
        routing = rule.endpoint.routing
        if rule.rule in FORMER_STUDENT_ROUTES or (
                routing['auth'] in ('public', 'none') and not f'{rule.rule}/'.startswith('/my/')):
            return
        if routing['type'] != 'http':
            raise AccessError(_("This account only lets you consult your grades."))
        abort(request.redirect(FORMER_STUDENT_URL))

    @classmethod
    def _frontend_pre_dispatch(cls):
        super()._frontend_pre_dispatch()
        student_id = request.httprequest.args.get('ems_student', '')
        if student_id.isdigit():
            request.env['res.partner']._ems_portal_viewer_selects(int(student_id))
