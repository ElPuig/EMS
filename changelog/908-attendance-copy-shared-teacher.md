# Fixes

## Roll-call continuation across a change of teachers (issue #908):
- A second period of the same subject didn't copy the first one's statuses when the teachers changed between them (e.g. first period co-taught by A and B, second by A alone): the previous period was only looked up inside the same attendance template, and a template's teachers are part of its identity, so those were two templates.
- The previous period is now found by class (`ems.attendance_session_header._previous_period()`): same date, ending by this one's start, same subject and topic, sharing at least one template teacher and at least one student (removed lines included), whatever the template. A later period taken first is no longer picked as the "previous" one. The roll-call creation and the `is_continuation` banner RPC share the method (they had duplicated the search). One query per session created, ~5 ms on this box's 5,893 sessions.
- Teachers' manual (ca/es/en) explains the copy also happens when the teachers change, as long as it's the same subject and you teach both periods.
