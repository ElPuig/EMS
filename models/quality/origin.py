# -*- coding: utf-8 -*-

from odoo import fields, models


class EmsQualityOrigin(models.Model):
    _name = "ems.quality.origin"
    _description = "Quality record origin: where a risk, nonconformity or improvement was detected."
    _order = "sequence, id"

    # The centre's own list, seeded in Catalan from data/custom/quality/ (issue #889).
    name = fields.Char(string="Name", required=True)
    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(string="Active", default=True)
