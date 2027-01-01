# Fixes:

## Upgrades no longer run out of memory with years of roll-calls (#1101):
- Every upgrade writes the official subjects again, which recomputed the label of every roll-call line of
  every course kept, all at once in memory. With some 2 million lines the upgrade, and so a deploy, failed.
  A subject written with the name it already has leaves the roll-calls alone.

# Internal changes:

## Screens as fast with many courses of history as with one (#1101):
- New indexes on the 54 columns EMS reads or deletes by in the tables that grow with every course: academic
  history, roll-calls, attendance issues, notices, check-ins, minutes, grades, surveys and Erasmus+. With seven
  courses of data, the academic history of every student goes from 49 s to 0.15 s, and opening a
  roll-call from 82 ms to 1 ms. Saving a roll-call takes the same.
- Deleting old rows (a roll-call, a finished job, a message) no longer reads whole tables.
- Created by themselves on the upgrade, in some 3 s on that volume. No migration.

## Staff attendance and roll-call analysis without waiting (#1101):
- The time was Odoo writing the label of each group one by one, not the query. Each distinct label is now
  written once (`ems.group_format_mixin`): staff attendance by employee and week with no filters goes from
  6.2 s to 0.75 s, roll-call analysis by student and week from 17 s to 3.5 s. Same results and same filters.

## A test asks for the index of every new list (#1101):
- `TestHistoryIndexes` fails when a new One2many, or a new column pointing at a queue job or a message, has
  no index. What is indexed, what is not and why: `docs/en/developers/shared/data_growth.md`.

## Tour of the staff attendance report (#1101):
- The pivot and the graph, as Head of Studies, with the default period and without it.
