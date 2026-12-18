# Fixes:

## Student walkout nobody joined can now be validated:
- A closed walkout supported by the group, with nobody joined, is validated like any other (same Actions entry, same roles, same final state), so the Head of Studies can state that it was checked instead of leaving it in "closed" forever. The validation task is created and completed as usual. Nobody is notified when nobody joined (no students, families or tutors); with joiners nothing changes.

# Changes:

## Validate several student walkouts at once from the list:
- The list's Actions menu has "Validate" for the selected walkouts. Each one is checked on its own (state and permission); those that do not apply are named in a warning with the reason and the rest are validated. Abort, do not validate and undo the validation stay in the form, since each asks for a reason.
