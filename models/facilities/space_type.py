# -*- coding: utf-8 -*-

from odoo import api, fields, models

class EmsSpaceType(models.Model):
	_name = "ems.space_type"
	_inherit = ["ems.in_use_guard.mixin"]
	_description = "Space type: classroom, laboratory, etc."
	_order = "name"

	active = fields.Boolean(default=True)
	name = fields.Char(string="Name", translate=True, required=True)
	reservable = fields.Boolean(
		string="Reservable", default=True,
		help="Whether the spaces of this type can be reserved. Untick it for the types that are never reserved (WC...): they are not offered when searching for a space either.")

	@api.model
	def _ems_seed_not_reservable(self):
		"""Issue #475: the WC type starts out not reservable. Seeded once (clean install and the
		18.0.0.54.0 upgrade), not a column of the catalogue file: whether a type is reservable is
		the centre's choice, which a file reloaded on every upgrade would revert."""
		wc = self.env.ref('ems.space_type_wc', raise_if_not_found=False)
		if wc:
			wc.reservable = False

