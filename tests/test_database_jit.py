# -*- coding: utf-8 -*-
import psycopg2

from odoo.sql_db import connection_info_for
from odoo.tests.common import TransactionCase, tagged

LOGGER = 'odoo.addons.ems.models.settings.company'


@tagged('post_install', '-at_install')
class TestDatabaseJit(TransactionCase):
    """PostgreSQL's JIT is off for the EMS database (issue #1097). ALTER DATABASE ... SET is
    transactional, so what a test changes is rolled back with it. After the install: the server
    start that sets it comes at the end of it."""

    def _database_jit(self):
        """The `jit` set on this database: 'on', 'off', or None when it has none of its own."""
        self.env.cr.execute("""
            SELECT split_part(setting, '=', 2)
              FROM pg_db_role_setting
              JOIN pg_database ON pg_database.oid = setdatabase, unnest(setconfig) AS setting
             WHERE datname = current_database() AND setrole = 0 AND setting LIKE 'jit=%'
        """)
        row = self.env.cr.fetchone()
        return row and row[0]

    def _alter_database(self, clause):
        self.env.cr.execute(f'ALTER DATABASE "{self.env.cr.dbname}" {clause}')

    def test_new_connections_have_jit_off(self):
        # The server start of this very run has set it: a connection of its own, as PostgreSQL
        # only reads the database's settings when connecting.
        connection = psycopg2.connect(**connection_info_for(self.env.cr.dbname)[1])
        self.addCleanup(connection.close)
        with connection.cursor() as cr:
            cr.execute("SHOW jit")
            self.assertEqual(cr.fetchone()[0], 'off')

    def test_server_start_sets_it_when_missing(self):
        # What a restored or copied database looks like, or one after RESET.
        self._alter_database("RESET jit")
        self.assertIsNone(self._database_jit())
        with self.assertLogs(LOGGER, level='INFO') as captured:
            self.env.company._register_hook()
        self.assertEqual(self._database_jit(), 'off')
        self.assertIn(self.env.cr.dbname, captured.output[0])

    def test_nothing_to_do_once_set(self):
        self._alter_database("SET jit = off")
        with self.assertNoLogs(LOGGER, level='INFO'), self.assertQueryCount(1):
            self.env['res.company']._ems_turn_jit_off()
        self.assertEqual(self._database_jit(), 'off')

    def test_other_database_settings_do_not_count_and_stay(self):
        self._alter_database("RESET jit")
        self._alter_database("SET jit_above_cost = 200000")
        self.env['res.company']._ems_turn_jit_off()
        self.assertEqual(self._database_jit(), 'off')
        self.env.cr.execute("""
            SELECT setconfig FROM pg_db_role_setting JOIN pg_database ON pg_database.oid = setdatabase
             WHERE datname = current_database() AND setrole = 0""")
        self.assertIn('jit_above_cost=200000', self.env.cr.fetchone()[0])

    def test_the_administrator_choice_is_respected(self):
        self._alter_database("SET jit = on")
        self.env['res.company']._ems_turn_jit_off()
        self.assertEqual(self._database_jit(), 'on')

    def test_a_refusal_is_logged_and_does_not_stop_the_start(self):
        # Any refusal by PostgreSQL takes the same path. One that even a superuser gets (CI connects
        # as one): a database that doesn't exist, whose name also needs quoting.
        self.patch(self.env.cr, 'dbname', 'ems "missing" database')
        with self.assertLogs(LOGGER, level='WARNING') as captured:
            self.env['res.company']._ems_turn_jit_off()
        self.assertIn('ALTER DATABASE "ems ""missing"" database" SET jit = off;', captured.output[0])
        # The transaction is still usable: an install or upgrade goes on.
        self.env.cr.execute("SELECT 1")
        self.assertEqual(self.env.cr.fetchone()[0], 1)
