from odoo import api, models
from odoo.tools import SQL

from ..shared.server_flag import SERVER_FLAG

# The contact identifiers the database keeps unique: the Student ID (IDALU, issue #460) and the
# record number (número d'expedient, issue #1004).
UNIQUE_IDENTIFIERS = ('student_id', 'record_number')


class BasePartnerMergeAutomaticWizard(models.TransientModel):
    _inherit = 'base.partner.merge.automatic.wizard'

    @api.model
    def _update_values(self, src_partners, dst_partner):
        """Hand the unique identifiers (IDALU, record number) over to the destination contact.

        Merging is how a duplicated student gets fixed: a returning former student registered
        again as a brand-new contact. Both identifiers are unique, but the base wizard copies the
        source's value onto the destination while the source still holds it, which the database
        refuses. The sources are deleted right after this step, so their values are released
        first (plain SQL: removing an IDALU through the ORM is refused on purpose) and then
        written onto the destination where it has none of its own.
        """
        values = {
            field: dst_partner[field] or next((partner[field] for partner in src_partners if partner[field]), False)
            for field in UNIQUE_IDENTIFIERS
        }
        for field in UNIQUE_IDENTIFIERS:
            holders = src_partners.filtered(field)
            if holders:
                self.env.cr.execute(SQL(
                    "UPDATE res_partner SET %s = NULL WHERE id IN %s", SQL.identifier(field), tuple(holders.ids)))
                holders.invalidate_recordset([field])
        # The merge carries the Google accounts' scheduled dates over (issue #1013).
        super()._update_values(src_partners, dst_partner.with_context(ems_gw_dates=SERVER_FLAG))
        missing = {field: value for field, value in values.items() if value and not dst_partner[field]}
        if missing:
            dst_partner.write(missing)
