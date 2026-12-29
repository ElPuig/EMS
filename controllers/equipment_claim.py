# -*- coding: utf-8 -*-

from werkzeug.wsgi import wrap_file

from odoo import _, http
from odoo.exceptions import AccessError
from odoo.http import content_disposition, request


class EmsEquipmentClaimController(http.Controller):

    @http.route('/ems/equipment/claim/<int:wizard_id>', type='http', auth='user', methods=['GET'])
    def download_claim(self, wizard_id):
        """The documents of the equipment chosen for a claim, as a ZIP built in a temporary file and
        streamed; only for whoever chose it."""
        wizard = request.env['ems.equipment.claim_wizard'].browse(wizard_id).exists()
        try:
            archive = wizard and wizard.create_uid == request.env.user and wizard._ems_zip()
        except AccessError:
            archive = None
        if not archive:
            raise request.not_found()
        size = archive.seek(0, 2)
        archive.seek(0)
        response = request.make_response(wrap_file(request.httprequest.environ, archive), headers=[
            ('Content-Type', 'application/zip'), ('Content-Length', str(size)),
            ('Content-Disposition', content_disposition(f"{_('Equipment documents')}.zip"))])
        response.direct_passthrough = True
        return response
