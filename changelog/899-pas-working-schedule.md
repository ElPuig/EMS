# What's new:
## Winter and summer working schedules for the administration and services staff:
- Each administration and services employee (ASP) can now have their own weekly schedule, with winter hours and summer hours, from the "Schedule" tab of their form. Blocks are plain working hours, with a "Copy winter to summer" button and staff schedule templates to start from.
- Staff schedule templates have their own list (Educational Community > Configuration > Schedules > Staff templates), apart from the teachers' schedule frameworks.
- New "Summer periods" screen (Educational Community > Configuration > Schedules): the summer dates are set once for everybody; a new range is added each year and past ones are kept. Every other day is winter, and somebody without summer hours keeps the winter ones all year.
- Expected hours, absences, the automatic check-out, correction requests, presence and the daily summary follow the season of each date. The schedule PDF prints both weeks.
- The Secretary, the Director and the administrator manage these schedules and periods; every staff member can read their own on "My Profile". Nothing changes for anybody until they are given a schedule.

# Changes:
## Who can change staff schedules:
- Department chiefs, Heads of Studies and the TAC team keep editing teachers' schedules and level frameworks, but can no longer change a staff (ASP) schedule or template.

# Internal changes:
## Documentation:
- New Secretariat manual for the staff's winter and summer schedules (ca/es/en), linked from the Secretariat, Head of Studies and administrator indexes; the administrator's working schedules manual explains the staff schedules and their "Working day" type.

## Seasonal working schedules:
- New model `ems.summer_period`, field `schedule_season` on `resource.calendar.attendance` and `is_asp_schedule` / `has_summer_blocks` on `resource.calendar`; core's interval, overlap, average-hours and leave-hours methods only change for calendars with summer blocks.
- The working schedule form is plain reading for whoever the record rules won't let save it (non-stored `can_edit`, from the generic write-access mixin, moved to `models/shared/can_edit_mixin.py` with its model name unchanged), and its "Staff schedule" checkbox can only be switched by whoever may save both kinds (Director, administrator).
- New group `ems.group_asp_schedule_manager`, granted with the Secretary role (migration `18.0.0.55.0`), and two global record rules on working schedules.
- New non-teaching type `ems.non_teaching_work` ("Working day"), flagged with the new technical field `is_staff_work` so a teacher's schedule card never offers it; the Schedule tab widget was split so the staff one extends it.

## Guard duty board tests independent of the box's holidays:
- The absence coverage tests and tours take next Monday through a shared helper that removes, inside the test, any public holiday the database has on it, and the support-cover tour only looks at its own group: they failed on a database with a real "festa de lliure disposició" next Monday or real covers.

# Fixes:
## Schedules configuration menu translated, manual paths corrected:
- The "Schedules" submenu of Educational Community > Configuration (now holding the summer periods too) had no Catalan or Spanish name, and the manuals still placed the schedule frameworks and non-teaching types under Configuration > Teachers.
