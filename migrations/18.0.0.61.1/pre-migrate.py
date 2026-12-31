# -*- coding: utf-8 -*-
from odoo.tools.sql import column_exists, rename_column


def migrate(cr, version):
    _rename_student_detail_columns(cr)


def _rename_student_detail_columns(cr):
    """Issue #544: what each user sees of these two is computed now, on top of a stored field with a
    name of its own."""
    for column in ('special_needs', 'benefit_status'):
        if column_exists(cr, 'res_partner', column) and not column_exists(cr, 'res_partner', f'stored_{column}'):
            rename_column(cr, 'res_partner', column, f'stored_{column}')
