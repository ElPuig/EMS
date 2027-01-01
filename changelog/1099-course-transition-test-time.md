# Fixes:

## Setting up the next course took minutes and grew with the attendance history:
- Closing the course deleted each student's roll-call lines, and for every deleted line PostgreSQL read the whole table of attendance issues, because the column pointing at the line had no index. With all the studies at once on a development database (1,243 students, 128,000 roll-call lines, 23,000 attendance issues) that was half of the 382 seconds it took. Indexes added on every column pointing at what the transition deletes (attendance issues, roll-call lines, evaluation sessions and grade lines).
- `_ems_clear_operational_records()` clears the students by batches of 100: one at a time, each one synchronised the evaluations of the whole centre again.
- `_apply_attendance_records_archival()` looks at every past justification in one go, instead of one search over all the roll-call lines for each.
- Past sessions already archived are no longer written again at every transition.
- The same run takes 115 seconds now, also with five courses of attendance history, and the resulting data is the same in every table (compared row by row, with all the studies and with two of them).
- The indexes are created by the module upgrade, no migration needed.

# Internal changes:

## `TestCourseTransition` takes 1 minute instead of 11 on a database with real data:
- Its time went in the course transition itself, not in the fixtures: every test applied it over the whole centre's attendance.
- What the database already had to archive is now archived once for the class and not in every test.
- Six new tests: the archival of the justifications and the cleanup of the students cost the same number of queries with ten times the records, every column pointing at a deleted record has an index, and which justifications and sessions are archived.
- `action_archive()` of the EMS models writes all the records at once, as Odoo's own does.
