# Changes:
## What the grades screens do not offer is refused by the server too (issue #980):
- Convalidation requests, academic history, previous curriculum records, evaluations, grade claims,
  grade change requests and the department analysis accept from a user exactly what their screens let
  edit. The buttons, the wizards, the imports and the portal work as before.
- The state of an evaluation, its claims period and its orientative grades change only with "Modify
  evaluation".
- A duplicated convalidation request starts the circuit from its beginning, with its own date.
- The access rights of the administrator and the secretariat on these models match what their screens
  offer.

# Internal changes:
## Own-records rules for the grades wizards:
- Each wizard of `models/grades/` has its own-records rule (`grading_wizards.xml`), and a test fails
  when a new one has none.
- `as_modify_evaluation()` (`tests/common.py`) writes an evaluation the way its wizard does, for the
  test fixtures.
- Removed an unused method of the grade sessions.
