# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

# The centre's process map: who owns each process (as in data/custom/quality/ems.quality.process.csv).
PROCESS_OWNERS = {
    'quality_process_pe1': 'role_director',
    'quality_process_pe2': 'role_director',
    'quality_process_pe3': 'role_quality',
    'quality_process_pc1': 'role_secretary',
    'quality_process_pc2': 'role_dhos',
    'quality_process_pc3': 'role_secretary',
    'quality_process_ps1': 'role_director',
    'quality_process_ps2': 'role_secretary',
}


def migrate(cr, version):
    _set_process_owners(cr)


def _set_process_owners(cr):
    """Issue #889: ems.quality.process gets its owner. The processes already there are frozen
    (data/custom/), so their CSV's new column reaches only a clean install. An owner already chosen in
    the app stays."""
    updated = 0
    for process, role in PROCESS_OWNERS.items():
        cr.execute("""
            UPDATE ems_quality_process process
               SET owner_role_id = role.res_id
              FROM ir_model_data data, ir_model_data role
             WHERE data.model = 'ems.quality.process' AND data.module = '__import__' AND data.name = %s
               AND role.model = 'ems.role' AND role.module = 'ems' AND role.name = %s
               AND process.id = data.res_id AND process.owner_role_id IS NULL
        """, (process, role))
        updated += cr.rowcount
    _logger.info("Issue #889: owner set on %s quality processes.", updated)
