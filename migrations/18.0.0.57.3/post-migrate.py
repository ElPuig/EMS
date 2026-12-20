# -*- coding: utf-8 -*-
# Issue #1003. Plain SQL: nothing is recomputed, so no score already published changes.


def migrate(cr, version):
    _keep_the_bands_of_published_calls(cr)
    _title_the_merits(cr)


def _keep_the_bands_of_published_calls(cr):
    """Criterion 2 is yes or no from now on; a staff call people already applied to keeps scoring
    when the last mobility was, as its published rules say."""
    cr.execute("UPDATE ems_erasmus_call SET mobility_bands = TRUE WHERE audience = 'staff' AND state != 'draft'")


def _title_the_merits(cr):
    """A merit's justification said which project it was: that is its title now."""
    cr.execute("""
        UPDATE ems_erasmus_application_merit SET name = description, description = NULL
         WHERE name IS NULL AND description IS NOT NULL
    """)
