# Fixes:

## The roll-call follows the internal arrangements of the guard duty board (#661):
- A class swapped or moved to another hour is offered for its roll-call at the new time that day, in the current-session, manual and guard modes, instead of at its usual one. Its label says the usual time ("moved from 12:00 - 13:00").
- The session records the time the class was held at, so justifications, the automatic check-in, the continuation of a double period and the absences told to tutors and families use the right hour. The History form shows it in "Held at".
- The absent teacher's class that the moved one took the place of is neither offered nor startable that day. If a guard teacher is sent to the hour left free, they get that class.
- A co-teacher left on guard is no longer offered the class they could not follow.
- A roll-call started ahead of time follows an arrangement made, sent or withdrawn later; a class already held keeps the time it was held at.
- The weekly timetable, the templates and the schedule lines are never touched. Sessions recorded before this version keep the hour they were saved with.

# Internal changes:

## One source for what the arrangements change in a day's classes (#661):
- `ems.absence_cover._get_day_lessons(day)` returns the new hours by schedule line; `ems.attendance_session_header` resolves its hours in a single compute, replacing five.
- Measured on the busiest day of the development database (8 classes moved): the roll-call loads in 90 ms cold (81 before) and 72 ms warm (71 before); a day without arrangements costs one more query.
