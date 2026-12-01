# What's new:
## Winter and summer working schedules for the administration and services staff:
- Each administration and services employee (ASP) can now have their own weekly schedule, with winter hours and summer hours, from the "Schedule" tab of their form. Blocks are plain working hours, with a "Copy winter to summer" button and staff schedule templates to start from.
- New "Summer periods" screen (Educational Community > Configuration > Schedules): the summer dates are set once for everybody; a new range is added each year and past ones are kept. Every other day is winter, and somebody without summer hours keeps the winter ones all year.
- Expected hours, absences, the automatic check-out, correction requests, presence and the daily summary follow the season of each date. The schedule PDF prints both weeks.
- The Secretary, the Director and the administrator manage these schedules and periods; every staff member can read their own on "My Profile". Nothing changes for anybody until they are given a schedule.

# Changes:
## Who can change staff schedules:
- Department chiefs, Heads of Studies and the TAC team keep editing teachers' schedules and level frameworks, but can no longer change a staff (ASP) schedule or template.

# Internal changes:
## Seasonal working schedules:
- New model `ems.summer_period`, field `schedule_season` on `resource.calendar.attendance` and `is_asp_schedule` / `has_summer_blocks` on `resource.calendar`; core's interval, overlap, average-hours and leave-hours methods only change for calendars with summer blocks.
- New group `ems.group_asp_schedule_manager`, granted with the Secretary role (migration `18.0.0.55.0`), and two global record rules on working schedules.
- New non-teaching type `ems.non_teaching_work` ("Working day"); the Schedule tab widget was split so the staff one extends it.
