# Changes

## Erasmus+ provisional resolution needs a claims deadline (issue #1046):

- A call's provisional resolution is only published with a claims deadline still to come, as group mobilities already asked.

# Fixes

## Erasmus+ emails that left something out or said it wrong (issue #1046):

- The receipt of an application no longer names a confidential document in anybody's copy, the family's included: it says how many were received.
- Everybody who can claim against a provisional list is told so, with the deadline, whatever their result: in the result email, in the email of an exclusion made after the list, and in the portal's next step. The excluded were not told.
- The result email of a group mobility says "score" or "average", the same word as the published list.

## Erasmus+ interview notice recorded as sent when it was not (issue #1046):

- The date of the notice is only recorded for the applicants whose email was queued. The team is told who has no email address, and the others' notices still go out.

## Erasmus+ outdated lists published (issue #1046):

- Publishing compares the prepared list with the one that would be prepared now. If an application or the places changed, nothing is published and the message says how many lines changed and asks to update and check the list.

## Erasmus+ transfer total with payments already paid (issue #1046):

- The "Register transfer" dialog opens with only what is still to pay, so its total is what is registered. If everything selected is already paid, it says so.

# Internal changes

## Erasmus+ email translations on an upgrade (issue #1046):

- A migration drops the stored Catalan and Spanish bodies of the three emails that change, so that a deploy loads the new ones: a translation already in the database wins over the `.po`. Emails already sent and lists already published are not touched.
