# Changes

## The server only allows what the roll-call screens offer:

- Teachers can no longer, by calling the server directly, add or delete attendance lines, edit a session, change anything but status, notes and removal on a line, or edit the roll-call of a colleague's session (tutors included: they justify instead).
- A roll-call can only be taken in the teacher's own name: their own classes up to today, today's on guard duty and the classes they cover. Administrators have no limits.
- The History form no longer offers Delete to teachers (it failed on colleagues' sessions): they delete their own from the roll-call.

# Internal changes

## Leftovers of the manual add of students removed:

- Removed from `ems.attendance_session_line` the onchange, the `inuse_student_ids` computed field and the `is_auto_generated` field, which only served the old editable list (gone in 18.0.0.18.5).
