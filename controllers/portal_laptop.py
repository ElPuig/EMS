# -*- coding: utf-8 -*-

from odoo import http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.exceptions import UserError
from odoo.http import request


class EmsPortalLaptopController(CustomerPortal):
    """The laptop the centre has lent to the student who is signed in, and its password. No id travels
    in the URL: it is always their own."""

    def _ems_laptop_page(self, loans, **shown):
        values = self._prepare_portal_layout_values()
        values.update({'page_name': 'laptop', 'loans': loans, **shown})
        response = request.render('ems.portal_laptop', values)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @http.route('/my/portatil', type='http', auth='user', methods=['GET'], website=True)
    def portal_laptop(self, **kwargs):
        loans = request.env.user.partner_id._ems_portal_laptop_loans()
        return self._ems_laptop_page(loans) if loans else request.redirect('/my/home')

    @http.route('/my/portatil/contrasenya', type='http', auth='user', methods=['POST'], website=True)
    def portal_laptop_password(self, **post):
        """Only on request (each time is written down), and never kept by the browser."""
        loan = request.env.user.partner_id._ems_portal_laptop_loans()[:1]  # a student has only one
        if not loan:
            return request.redirect('/my/home')
        try:
            return self._ems_laptop_page(loan, passwords=loan.with_user(request.env.user)._ems_passwords())
        except UserError as error:
            return self._ems_laptop_page(loan, problem=str(error))
