# What's new:

## Warning when nobody covers a class or a guard duty (issue #1030):
- When a teacher is away and nobody covers one of their classes, or a guard duty that needs somebody (WC, break...), EMS tells the people their area chose. "Covered" is the guard duty board's own answer: a co-teacher in the class, a guard for the whole period, the families told or an arrangement in effect all count, and a partly covered class is reported with the part still missing.
- Today's are told at once, all of a person's in one message (email or EMS inbox, as they prefer), never before 7:00. With more than 30 it lists the soonest 30 and counts the rest. Those of the next school day (weekends and holidays skipped) go in the daily summary, together under each absent teacher, and are taken back if somebody covers them first.
- Each person hears of each duty once. If the guard is released afterwards, they are told again.
- Who is told is chosen for each area in **Settings > EMS > Guard Duty Board Settings > Uncovered classes and guard duties**: the area's manager, the Department and Seminar Chiefs of the absent teacher, both or nobody. An area managed by a Deputy Head of Studies starts with both; one managed by a Head of Studies, with only the manager. Always the absent teacher's own chain of command, never the absent teacher, and the Director when nobody else is left.
- A teacher who has just not checked in is not reported: on five ordinary days of the development data 20 to 31 lessons a day started that way, nearly all with the teacher in class.

# Fixes:

## The guard duty board could show another shift's classes (issue #1030):
- Going quickly from one day, shift or area to another, the slower answer could arrive last and stay on screen under the wrong tab (the afternoon's classes under "Morning"). Only the answer to the last choice is shown now.

# Internal changes:

## One rule for "nobody else is needed" on the guard duty board (issue #1030):
- The server decides it (`_is_board_row_resolved()`, `resolved` in each row) and the screen, the PDF and the new warning read it, instead of the screen and the PDF each having their own condition.
- The board can be computed without its proposals nor the teachers who have not checked in (`known_only`), for the scheduled check.
- The check runs every 15 minutes and 5 minutes after a change on the board, through `ems.guard_board_notifier`.
- `DocsScreenshotMixin._capture_email()` shares how a manual's screenshot of an email is taken.

## The guard duty board and its check hold on the worst day (issue #1030):
- The guard duty board asked the database about each cover (about 13 queries each) and compared every cell with every cover of the day. It now reads them once: with the whole staff away and every class covered, the screen went from 4.0 s and 3,864 queries to 0.4 s and 229, and the scheduled check from 10 s and 10,479 queries to 0.5 s and 204. The 552 board loads compared on 46 real days are identical.
- The check's queries no longer grow with the absences (first run on the worst day: 2,739 to 351), and a test fails if they do.
- Detected absences nobody resolved are read by day instead of all of them, and check-ins have an index by time.
