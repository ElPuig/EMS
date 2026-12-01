# -*- coding: utf-8 -*-

from odoo import api, fields, models


class EmsQualityCanEdit(models.AbstractModel):
    """Whether the current user may write the record, for a form to show it as plain reading to
    whoever may not: without it, the form offers fields that the save then refuses. Born for the
    quality forms (hence its name, kept so the database doesn't change), used by any form whose
    record rules refuse some records to people who may write others (e.g. working schedules)."""

    _name = "ems.quality.can.edit"
    _description = "Quality write access: whether the current user may write the record."

    can_edit = fields.Boolean(string="Can edit", compute="_compute_can_edit", help="Whether the current user may write this record.")

    @api.depends_context('uid')
    def _compute_can_edit(self):
        for record in self:
            record.can_edit = record.has_access('write') if record.id else self.has_access('create')
