# -*- coding: utf-8 -*-
from odoo.tests.common import HttpCase, tagged

from .common import create_role_user


@tagged('post_install', '-at_install')
class TestDbBackupTour(HttpCase):
    """Settings > Backups, as an administrator (the only role that sees it)."""

    def test_backups_screen_tour(self):
        # The tour expects the "no key" refusal whatever this database's own settings are.
        self.env.company.write({
            'backup_encrypt': True,
            'backup_gpg_public_key': False,
            'backup_mode': 'local',
            'backup_mode_target': False,
        })
        create_role_user(type(self), 'teacher', 'backup_tour_admin', groups_id=[(4, self.env.ref('base.group_system').id)])
        self.start_tour("/odoo", "ems_db_backup", login="backup_tour_admin")
