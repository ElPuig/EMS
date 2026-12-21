# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.ems.models.attendance.guard_board_log import RETENTION_DAYS


@tagged('post_install', '-at_install')
class TestGuardBoardLog(TransactionCase):

    def test_the_log_keeps_plain_data_and_forgets_what_is_older_than_its_retention(self):
        """Issue #1027: arguments with dates and records are stored as plain JSON, and the daily
        vacuum removes only the rows older than the retention period."""
        Log = self.env['ems.guard_board_log']
        Log.search([]).unlink()
        today = fields.Date.today()
        Log._record('board_assign', {'day': today, 'guard': self.env.user.partner_id}, {'cover_ids': [1]})
        Log._record('board_release', {'day': str(today)}, None)
        Log._record('board_assign', {'day': str(today)}, None)
        old = Log.search([], order='id desc', limit=1)
        self.env.cr.execute(
            "UPDATE ems_guard_board_log SET create_date = %s WHERE id = %s",
            (fields.Datetime.now() - timedelta(days=RETENTION_DAYS + 1), old.id))
        Log.invalidate_model()

        first = Log.search([('action', '=', 'board_assign')], order='id')[:1]
        self.assertEqual(len(first), 1)
        self.assertEqual((first.day, first.arguments['guard'], first.result), (today, [self.env.user.partner_id.id], {'cover_ids': [1]}))

        Log._gc_old_records()

        self.assertEqual(Log.search_count([]), 2, "only the row older than the retention is vacuumed")
