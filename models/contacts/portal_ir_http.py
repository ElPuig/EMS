# -*- coding: utf-8 -*-

from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    """Issue #1036: a link to the portal carrying ?ems_student=<id> (res.partner._ems_portal_url,
    in the emails about one student) selects that child for a family with several, so it lands on
    the right one: every page shows only the selected child (res.partner.get_portal_students)."""
    _inherit = 'ir.http'

    @classmethod
    def _frontend_pre_dispatch(cls):
        super()._frontend_pre_dispatch()
        student_id = request.httprequest.args.get('ems_student', '')
        if student_id.isdigit():
            viewer = request.env['res.partner']._ems_portal_viewer()
            if viewer:
                viewer._ems_portal_select_student(int(student_id))
