# Changes

## Attendance lines are only created with their session:

- Teachers can no longer add a student line to an existing attendance session (only possible by RPC, no screen offered it): such a line was never notified to the family or the tutor. The roll-call creates its lines as before; administrators keep the right.

# Internal changes

## Leftovers of the manual add of students removed:

- Removed from `ems.attendance_session_line` the onchange, the `inuse_student_ids` computed field and the `is_auto_generated` field, which only served the old editable list (gone in 18.0.0.18.5).
