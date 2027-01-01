# -*- coding: utf-8 -*-
from odoo.tools.sql import column_exists, rename_column


def migrate(cr, version):
    _rename_special_needs_column(cr)


def _rename_special_needs_column(cr):
    """Issue #544: what each user sees of the support needs is computed now, on top of a stored field
    with a name of its own."""
    if column_exists(cr, 'res_partner', 'special_needs') and not column_exists(cr, 'res_partner', 'stored_special_needs'):
        rename_column(cr, 'res_partner', 'special_needs', 'stored_special_needs')
