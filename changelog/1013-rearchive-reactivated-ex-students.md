# Fixes

## Ex-students reactivated by the shared-email portal migration (archived again):

- The 18.0.0.49.3 migration (#833) gave a portal user to archived ex-students whose main email was the family's; creating a user reactivates its contact, so those withdrawals and alumni came back as active contacts without their "Withdrawal"/"Alumni" ribbon and with portal access (8 in the development copy of production).
- New migration 18.0.0.56.1 revokes the portal of every active ex-student that has one (family included, same rule as any exit) and archives them again; archiving also schedules again the Google Workspace suspension the reactivation had cancelled. A graduate kept active for an open Erasmus+ mobility (#687) is left out.

## Google account of a student who has left (never kept for good, safety net in the daily cron):

- The "Cancel scheduled deactivation" button on the student form is replaced by "Postpone deactivation": a small wizard asks for the new date (30 days after the scheduled one by default, always later) and the student gets an email with the new dates. An account can be postponed as often as needed (e.g. until the end of the school year), but no longer kept forever without anyone deciding it again. Employees keep their button unchanged.
- Unarchiving a contact that stays an ex-student no longer cancels the scheduled suspension; only coming back as a student or applicant does (undoing the withdrawal, a new enrollment), with the usual cancellation email.
- Archiving an applicant (an ex-student who applied again) now schedules the suspension too; it used to leave the account alive forever.
- The daily lifecycle cron also covers ex-students still active, except graduates kept for an open Erasmus+ mobility, and gains a safety net: any account of someone who has left with nothing scheduled gets the usual 30-day grace period and warning email. In this morning's copy of production it finds nothing.
