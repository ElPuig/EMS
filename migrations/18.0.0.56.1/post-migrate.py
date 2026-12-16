# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Issue #1015: starting a board failed when its room was taken, so some were marked as online,
    which reserves no room. No board has been held online. SQL on purpose: through the ORM the
    reservation of an hour already gone would be made again."""
    cr.execute("UPDATE ems_minute SET modality = 'in-person' WHERE grade_round IS NOT NULL AND modality = 'online'")
