# -*- coding: utf-8 -*-
from odoo import _, models


class EmsDialogFormMixin(models.AbstractModel):
    _name = "ems.dialog_form.mixin"
    _description = "Edit button opening a record's form in a dialog"

    def open_form(self):
        """The edit button of the rows listed inside another record's form. The model's form view
        is 'ems.view_<name>_form'."""
        self.ensure_one()
        return {
            'name': _("%s Edit") % self._description.split(':')[0],
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_id': self.env.ref(f"ems.view_{self._name.split('.')[1]}_form").id,
            'view_mode': 'form',
            'target': 'new',
        }
