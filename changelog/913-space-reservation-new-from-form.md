# Fixes

## Space reservations (New from an open reservation opens the wizard):
- Pressing New on an open reservation's form loaded an empty reservation form instead of the reservation wizard that the list's New opens, so the free spaces were never offered. The form now has its own controller (`ems_space_reservation_form`) whose New saves pending changes, as Odoo's New does, and opens the same wizard.
- The reservation tour now presses New from the reservation it has just created and checks the wizard opens.
- The teachers' space-reservation manual (ca/es/en) gains its first screenshot, the reservation wizard searching by date, captured with fictitious spaces (`TestDocsScreenshotsTeachers.test_capture_space_reservation_wizard`).
