# -*- coding: utf-8 -*-

import base64

from odoo import fields, models


class EmsEquipmentFileMixin(models.AbstractModel):
    """An assistant that ends in a file to take to one of the centre's servers, which EMS does not reach."""
    _name = 'ems.equipment.file_mixin'
    _description = "Assistant that downloads a file"

    file = fields.Binary(string="File", readonly=True, attachment=False)

    def _ems_download(self, content, prefix, extension):
        self.ensure_one()
        self.file = base64.b64encode(content.encode())
        name = f"{prefix}-{self.env['ems.datetime_utils'].get_local_datetime():%Y%m%d-%H%M}.{extension}"
        return {'type': 'ir.actions.act_url', 'target': 'download',
                'url': f'/web/content/{self._name}/{self.id}/file/{name}?download=true'}
