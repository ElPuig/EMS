# Fixes

## Staff schedule: the week shown empty on a staff member's Schedule tab (invisible schedule):

The Schedule tab of an administration and services staff member showed the hours summary (for example "Winter (37.5 h)") but an empty grid when their own calendar predated the staff-schedule flag: the blocks saved on it had no type and the grid hid them as empty slots. Saving a staff week now flags such a calendar, the blocks of any calendar owned by a staff member are typed as a working day, the grid shows every block of a staff schedule, and a migration repairs the existing calendars and blocks.
