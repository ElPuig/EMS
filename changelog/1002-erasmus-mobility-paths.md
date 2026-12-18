# What's new

## Erasmus+ individual mobility path (issue #1002):

- The team's mobility form has the V13 prototype's shape, the same for every mobility: a banner (level, minor, place and dates), the six blocks of the path in a row (Destination, Stay, Record, Departure, Follow-up, Return), the "Ara toca" card with the current step, who has it and one button, the step's work open under it, and the record and the summary folded below. It replaces the free sentence `step_note` and the phase status bar; every action is still in Actions.
- Built on the call's steps mixin (#1000), which now also renders the blocks in a row (`steps_rail_html`).
- Recover a missed turn with a reason: the participant goes back to the queue in their rank order.
- Documents reviewed one after the other: valid and next, ask for a correction (with what to correct) or skip.
- Refunds: what a participant owes (grant lowered below what was transferred, or a cancelled mobility already paid) is a step on the path, recorded as it arrives with the balance shown until 0; closing waits for it.
- The Erasmus team gets a task for each mobility whose current step is theirs (hourly); "Pendent" lists in "En espera" the mobilities waiting for somebody else (the Direction, a signature, the family, the participant).
- Short host entity form (name, OID, address, contact people, notes), from Host entities and from the mobility.

# Fixes

## Erasmus+ individual mobility path, after the first browser test (issue #1002):

- A cancelled mobility gives the team a task while money is owed; its path no longer ticks the stay and the follow-up, which never happened, and the grant tab shows what is owed instead of "to receive".
- The Direction's validation, a Secretary's transfer or the EU Survey show once in "Pendent", as that person's task, and the Direction's is never the team's.
- The team's task follows the mobility's step at once, without waiting for the hourly job.
- A document step is done only when nothing is missing: the return's are no longer ticked before leaving. The path has the return's checklist and the final payment's transfer too.
- "Recover the turn" and "Record a refund" show the participant and the amount owed.
- A document that waits for a signature says "Pending signature", in the backend and on the portal.
- The host entity step of an own destination shows the entity, contact and commitment the participant proposed.
- On a phone the banner's drawing no longer covers the dates, nor a long name cuts a document's status.
- Searching a mobility by its participant's name (e.g. on an invoice) finds it, instead of listing any.

# Internal changes

## Erasmus+ colours shared by "Pendent" and the mobility forms (issue #1002):

- `erasmus_colors.scss` holds the V13 colours; the banner drawing is one SVG file used by both screens.
- The individual mobility's `grant_missing` warning is gone: the path's "Record the grant" step says it.
