# -*- coding: utf-8 -*-

from odoo import models


class EmsReloadedDataMixin(models.AbstractModel):
    _name = 'ems.reloaded_data_mixin'
    _description = "Official records that every upgrade writes again."

    def write(self, vals):
        """Every upgrade writes data/cat and data/main again, nearly always with the same values. Odoo
        recomputes whatever is stored from a written field even so: the hours of every absence of every
        course, from its type's unit (issue #1101). Values that do not change are left out, only while a
        data file is loaded (install_mode, set by Odoo's loader)."""
        if self.env.context.get('install_mode'):
            vals = {name: value for name, value in vals.items() if not self._ems_is_unchanged(name, value)}
        return super().write(vals)

    def _ems_is_unchanged(self, name, value):
        """Lists and translated texts are always written: a data file carries one language only."""
        field = self._fields[name]
        if field.type in ('one2many', 'many2many') or field.translate:
            return False
        return all(field.convert_to_cache(value, record) == field.convert_to_cache(record[name], record)
                   for record in self)
