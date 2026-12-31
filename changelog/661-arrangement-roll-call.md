# Fixes:

## The roll-call follows the internal arrangements of the guard duty board (#661):
- A class swapped or moved to another hour is offered for its roll-call at the new time that day, in the current-session, manual and guard modes, instead of at its usual one. Its label says the usual time ("moved from 12:00 - 13:00").
- The session records the time the class was held at, so justifications, the automatic check-in, the continuation of a double period and the absences told to tutors and families use the right hour. The History form shows it in "Held at".
- The absent teacher's class that the moved one took the place of is neither offered nor startable that day. If a guard teacher is sent to the hour left free, they get that class.
- A co-teacher left on guard is no longer offered the class they could not follow.
- A roll-call started ahead of time follows an arrangement made, sent or withdrawn later; a class already held keeps the time it was held at.
- The weekly timetable, the templates and the schedule lines are never touched. Sessions recorded before this version keep the hour they were saved with.

## A guard teacher who takes both hours of a double period continues it (#661):
- The second roll-call starts with the statuses of the first one, as it does for the class's own teacher.

# Internal changes:

## One source for what the arrangements change in a day's classes (#661):
- `ems.absence_cover._get_day_lessons(day)` returns the new hours by schedule line; `ems.attendance_session_header` resolves its hours in a single compute, replacing five.
- Cost, checked with up to 776 classes moved in one day and 10 more courses of history: the queries do not grow with either. A teacher's load takes 17 ms with 8 classes moved (95 before this review) and 151 ms with 776 (962 before); with 10 courses behind, 20 ms (855 before).
- An arrangement only recomputes the roll-calls started ahead of its own groups, not those of the whole centre.

## Loading and starting a roll-call no longer depend on the courses kept in the history (#661):
- The planned classes and the previous period are read without the record rule that goes through every past session: it cost more on every course, and over half a second per query with 10 of them. What each user is offered is the same (compared on every real day with covers).
- Starting a roll-call makes one query less per student.
