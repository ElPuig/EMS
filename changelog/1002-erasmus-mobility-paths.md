# What's new

## Erasmus+ individual mobility path (issue #1002):

- The team's mobility form has the V13 prototype's shape, the same for every mobility: a banner (level, minor, place and dates), the six blocks of the path in a row (Destination, Stay, Record, Departure, Follow-up, Return), the "Ara toca" card with the current step, who has it and one button, the step's work open under it, and the record and the summary folded below. It replaces the free sentence `step_note` and the phase status bar; every action is still in Actions.
- Built on the call's steps mixin (#1000), which now also renders the blocks in a row (`steps_rail_html`).
- Recover a missed turn with a reason: the participant goes back to the queue in their rank order.
- Documents reviewed one after the other: valid and next, ask for a correction (with what to correct) or skip.
- Refunds: what a participant owes (grant lowered below what was transferred, or a cancelled mobility already paid) is a step on the path, recorded as it arrives with the balance shown until 0; closing waits for it.
- The Erasmus team gets a task for each mobility whose current step is theirs (hourly); "Pendent" lists in "En espera" the mobilities waiting for somebody else (the Direction, a signature, the family, the participant).
- Short host entity form (name, OID, address, contact people, notes), from Host entities and from the mobility.

# Internal changes

## Erasmus+ colours shared by "Pendent" and the mobility forms (issue #1002):

- `erasmus_colors.scss` holds the V13 colours; the banner drawing is one SVG file used by both screens.
- The individual mobility's `grant_missing` warning is gone: the path's "Record the grant" step says it.
