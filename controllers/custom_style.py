# -*- coding: utf-8 -*-

import hashlib

from odoo import http
from odoo.http import request


class EmsCustomStyle(http.Controller):

    # Public: the login page is styled too. It only ever returns the style sheet itself.
    @http.route('/ems/custom_style.css', type='http', auth='public')
    def custom_style(self, **kwargs):
        company = request.env.company.sudo()
        css = (company.ems_custom_style_css if company.ems_custom_style_enabled else '') or ''
        response = request.make_response(css, headers=[
            ('Content-Type', 'text/css; charset=utf-8'),
            ('Cache-Control', 'no-cache'),
        ])
        # The browser asks every time and only downloads the sheet again when it has changed.
        response.set_etag(hashlib.sha1(css.encode()).hexdigest())
        return response.make_conditional(request.httprequest)
