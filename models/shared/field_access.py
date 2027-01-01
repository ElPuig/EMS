# -*- coding: utf-8 -*-

from odoo import models
from odoo.osv import expression


class Base(models.AbstractModel):
    """What a field's `groups` leaves open in Odoo: unsaved forms, and searches by a field that is not
    a plain column."""
    _inherit = 'base'

    def onchange(self, values, field_names, fields_spec):
        """Odoo checks `groups` when a field is read, not when an unsaved form asks for it: answer with
        the fields the user may read only."""
        return super().onchange(values, field_names, self._ems_readable_fields_spec(fields_spec))

    def _ems_readable_fields_spec(self, fields_spec):
        self_readable = getattr(self, 'SELF_READABLE_FIELDS', ())
        readable = {}
        for name, spec in fields_spec.items():
            field = self._fields.get(name)
            if field and not field.is_accessible(self.env) and name not in self_readable:
                continue
            if field and field.comodel_name and spec and spec.get('fields'):
                spec = {**spec, 'fields': self.env[field.comodel_name]._ems_readable_fields_spec(spec['fields'])}
            readable[name] = spec
        return readable

    def _ems_check_domain_access(self, domain):
        """Refuse a domain on a field the user may not read, wherever it is in the path. Odoo does it
        for plain columns only: a many2many, or a field with its own search method, would answer. For
        the _search() of the models holding such fields."""
        if self.env.su:
            return
        for leaf in domain:
            if not expression.is_leaf(leaf) or leaf in (expression.TRUE_LEAF, expression.FALSE_LEAF):
                continue
            path, operator, value = leaf
            model = self
            for name in path.split('.'):
                field = model._fields.get(name)
                if field is None:
                    break
                model.check_field_access_rights('read', [name])
                if not field.comodel_name:
                    break
                model = self.env[field.comodel_name]
            if operator in ('any', 'not any') and isinstance(value, list):
                model._ems_check_domain_access(value)
