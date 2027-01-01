# -*- coding: utf-8 -*-

from odoo import api, models
from odoo.osv import expression


class EmsGroupFormatMixin(models.AbstractModel):
    _name = 'ems.group_format_mixin'
    _description = "Pivots and graphs over data that grows with every course."

    @api.model
    def _read_group_format_result(self, rows_dict, lazy_groupby):
        """Odoo writes the label, the range and the domain of every group one by one, in Python: by
        employee and week, the same week is formatted once per employee. With several courses of
        check-ins that, not the query, was the time of the whole screen (issue #1101: 38,000 groups,
        5 s, 0.3 s of it in the database). Here Odoo formats each distinct value once and the groups
        sharing it reuse the result, which is the same."""
        for group in dict.fromkeys(lazy_groupby):
            if self._fields[group.split(':')[0].split('.')[0]].type == 'properties':
                super()._read_group_format_result(rows_dict, [group])
                continue
            formatted = {}
            for row in rows_dict:
                formatted.setdefault(row[group], {group: row[group], '__domain': []})
            super()._read_group_format_result(list(formatted.values()), [group])
            for row in rows_dict:
                value = formatted[row[group]]
                row[group] = value[group]
                if '__range' in value:
                    row.setdefault('__range', {}).update(value['__range'])
                row['__domain'] = expression.AND([row['__domain'], value['__domain']])
