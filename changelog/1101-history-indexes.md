# Fixes:

## Upgrades stay within a fixed memory, whatever the history kept (#1101):
- Every upgrade writes the official catalogue again, and Odoo recomputed what is stored from it: the subject
  label of every roll-call line, the hours of every absence, the lines of every enrolment order. Values that do
  not change are left out now, and a subject that is renamed relabels its roll-calls in one query.
- Realistic case (one course of roll-calls, 350,000 lines, seven of the rest): an ordinary upgrade goes from
  54 s to 29 s, and one renaming every official subject from 68 s and 920 MB to 44 s and 607 MB.
- Pessimistic case (2.7 million lines, seven courses without a transition, which normally deletes them): it ran
  out of memory and uses 601 MB now. It has not happened in any installation.
- An upgrade no longer recalculates the hours of past absences.

# Internal changes:

## Screens as fast with many courses of history as with one (#1101):
- New indexes on the 59 columns EMS reads or deletes by in the tables that grow: academic history, roll-calls,
  attendance issues, notices, check-ins, minutes, grades, surveys and Erasmus+. With seven courses of academic
  records, the history of every student goes from 49 s to 0.12 s and one student's from 309 to 2 ms. Opening a
  roll-call goes from 32 to 1 ms (realistic) or from 82 to 1 ms (pessimistic). Saving one takes the same.
- Deleting old rows (the roll-calls in the course transition, a finished job, a message) no longer reads whole tables.
- Created by themselves on the upgrade, in 1.5 s (realistic) or 3.3 s (pessimistic). No migration.

## Staff attendance and roll-call analysis without waiting (#1101):
- The time was Odoo writing the label of each group one by one, not the query. Each distinct label is now
  written once (`ems.group_format_mixin`): staff attendance by employee and week with no filters goes from
  6.1 s to 0.7 s with seven courses of check-ins, roll-call analysis by student and week from 2.3 s to 0.5 s
  (realistic) or from 17 s to 3.5 s (pessimistic). Same results and same filters.

## A test asks for the index of every new list (#1101):
- `TestHistoryIndexes` fails when a new One2many, or a new column pointing at rows that are deleted in bulk, has
  no index. What is indexed, what is not and why: `docs/en/developers/shared/data_growth.md`.

## Tour of the staff attendance report (#1101):
- The pivot and the graph, as Head of Studies, with the default period and without it.

## Anonymised development databases keep the subject of each roll-call (#1101):
- The anonymiser replaced it with a number, different on every line. It is catalogue data, not personal.
