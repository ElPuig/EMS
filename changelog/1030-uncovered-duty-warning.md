# What's new:

## Warning when nobody covers a class or a guard duty (issue #1030):
- When a teacher is away and nobody covers one of their classes, or a guard duty that needs somebody (WC, break...), EMS tells the people their area chose. "Covered" is the guard duty board's own answer: a co-teacher in the class, a guard for the whole period, the families told or an arrangement in effect all count, and a partly covered class is reported with the part still missing.
- Today's are told at once, all of a person's in one message (email or EMS inbox, as they prefer), never before 7:00. Those of the next school day (weekends and holidays skipped) go in the daily summary, and are taken back if somebody covers them first.
- Each person hears of each duty once. If the guard is released afterwards, they are told again.
- Who is told is chosen for each area in **Settings > EMS > Guard Duty Board Settings > Uncovered classes and guard duties**: the area's manager, the Department and Seminar Chiefs of the absent teacher, both or nobody. An area managed by a Deputy Head of Studies starts with both; one managed by a Head of Studies, with only the manager. Always the absent teacher's own chain of command, never the absent teacher, and the Director when nobody else is left.
- A teacher who has just not checked in is not reported: on five ordinary days of the development data 20 to 31 lessons a day started that way, nearly all with the teacher in class.

# Internal changes:

## One rule for "nobody else is needed" on the guard duty board (issue #1030):
- The server decides it (`_is_board_row_resolved()`, `resolved` in each row) and the screen, the PDF and the new warning read it, instead of the screen and the PDF each having their own condition.
- The board can be computed without its proposals nor the teachers who have not checked in (`known_only`), for the scheduled check.
- The check runs every 15 minutes and 5 minutes after a change on the board, through `ems.guard_board_notifier`.
- `DocsScreenshotMixin._capture_email()` shares how a manual's screenshot of an email is taken.
