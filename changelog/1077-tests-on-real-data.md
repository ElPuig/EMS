# Fixes

## The attendance Reports screen could freeze with a lot of data:
- Adding groupings to the table (e.g. by month or by day, over the whole centre) could take more than a minute, or never finish. The screen now unfolds only what it can show, says so with a notice, and each row can still be unfolded with a click.
- The graph no longer offers "Load everything anyway" when drawing it all would freeze the browser.

## Long attendance PDFs could fail:
- A report of more than about 450 pages (a subject or a group over a whole course) crashed. It is now printed in parts and put together, with the pages numbered as a whole. Beyond 1,000 pages, a message asks for a shorter period, fewer groups or fewer detail statuses.

## Creating or removing a public holiday got slower every course:
- Each one reads the schedule of every employee, and every read went through the schedules of all courses. The blocks of a schedule are now indexed: with about ten courses of history, creating a one-day holiday goes from 2.1 to 1.2 seconds, the same as today.

# Internal changes

## Project rule: tests assume the worst case for data volume:
- `CLAUDE.md` now asks for pessimistic tests: whatever reads or processes data that grows has to be proved to hold with far more of it, in time and in memory.
- A failing test blocks "Ready to merge" even when it also fails without the change.

## Attendance reports proved with ten times the data:
- The attendance lines are indexed by student and by session, and the PDF wizard no longer loads every line to fill in its dates.
- New tests lower the volume limits, or check that the number of queries doesn't grow with the students, so they fail if the screen or the PDFs stop scaling.
- The reports tour no longer fails on a database with real-sized data: its selector collected every element of the table, which is what overflowed the call stack, not the screen itself.

## Tests that failed, or took minutes, on a database with real data:
- The departure reason colour tests no longer assume that nobody has chosen a colour for "Fired": they check what EMS ships, and that an upgrade keeps the colour the centre chose.
- The absence coverage tests remove a school holiday once per class instead of once per test, which more than halves their time, and a new one checks that the guard duty board of a day doesn't read the covers, notices and absences of other days.
- The manual's screenshot of the attendance Reports screen is now taken from the real menu, so it shows the "Count" column the text describes.
