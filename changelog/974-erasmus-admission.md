# What's new

## Erasmus+: admit many applications at once from the list:
- The applications list has a new "Admit" action: select the applications and EMS admits every one that is ready (applicant still eligible, required documents valid), leaving the rest as they were.
- One notification says how many were admitted and, for each application not admitted, why (no longer eligible, documents not valid). Applications not pending review are only counted.
- Same checks as the form's "Admit" button, now shared by both (`_ems_admit_blocker()`).

# Changes

## Erasmus+: no manual requirements check to admit an application:
- The application's "Requirements" field (Pending/Met/Not met, ticked by hand one by one, with its note, author and date) is gone: EMS already enforces the requirements when the application is created (only the portal creates one, and only for whoever can see the call: a student of one of its levels, or a teacher under art. 6 in a staff call).
- Admitting re-checks it automatically (`_ems_still_eligible()`): an applicant who has left the centre or changed to a group of another level since applying is not admitted, and the message says why.
- A previous Erasmus+ mobility never excluded anyone (it only scores, criterion E): the manuals said otherwise and are corrected.
- The old columns stay in the database untouched (Odoo does not drop them); nothing to migrate.
