# Fixes

## Old absence notifications sent again to students and families (issue #1053):

- queue_job deletes a finished job after 30 days, and the attendance issue only knew a notification
  had been sent through that job. Once it was gone, the next edit of any roll-call of the same tutor
  and day queued every old notification of that day again: on a dev copy of production, 252
  notifications of absences one to three months old reached 52 students and families on 26/11 and
  11/12 (one of them a student who then thought her convalidation had not been applied).
- For the same reason, an absence notified more than a month earlier looked unsent: correcting it
  deleted the issue silently instead of sending the family a rectification.
- Each issue now records for good that it was sent to the student and family ("Sent to the student
  and family", also a column on Daily issues), set only by the server. A roll-call edit only queues
  the notifications of the lines it changed, so an absence recorded without telling the family (an
  expected withdrawal reverted) stays that way. Setting an absence on the busiest tutor-day of the
  dev database went from 268 ms (395 queries) to 102 ms (55 queries) cold.
- Migration (18.0.0.58.1): marks as sent every issue with recipients whose job finished, or whose
  job was already deleted (22,232 of 22,237 on the dev database, 0.18 s, idempotent).
