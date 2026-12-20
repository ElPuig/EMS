# What's new

## Erasmus+ individual mobility path (issue #1002):

- The team's mobility form has the V13 prototype's shape, the same for every mobility: a banner (level, minor, place and dates), the six blocks of the path in a row (Destination, Stay, Record, Departure, Follow-up, Return), the "Ara toca" card with the current step, who has it and one button, the step's work open under it, and the record and the summary folded below. It replaces the free sentence `step_note` and the phase status bar; every action is still in Actions.
- Built on the call's steps mixin (#1000), which now also renders the blocks in a row (`steps_rail_html`).
- Recover a missed turn with a reason: the participant goes back to the queue in their rank order.
- Documents reviewed one after the other: valid and next, ask for a correction (with what to correct) or skip.
- Refunds: what a participant owes (grant lowered below what was transferred, or a cancelled mobility already paid) is a step on the path, recorded as it arrives with the balance shown until 0; closing waits for it.
- The Erasmus team gets a task for each mobility whose current step is theirs (hourly); "Pendent" lists in "En espera" the mobilities waiting for somebody else (the Direction, a signature, the family, the participant).
- Short host entity form (name, OID, address, contact people, notes), from Host entities and from the mobility.

## Erasmus+ group mobility path (issue #1002):

- The group mobility's form has the same shape as the individual one, with six blocks: Enrolment, Selection, Record, Payment, Stay and Return. It replaces the status bar and eleven warnings with one current step and one button; the rest is folded or in Actions.
- Each step says who does it (Erasmus+ team, coordinator, leader teacher, accompanying teachers, Secretary, students and families): whoever has it sees the button and gets a task, everybody else reads who is awaited.
- New group dialog: eligible groups, teachers, who pays the journey, and whether the averages come from EMS or are entered by hand with their source.
- A substitution is only made through a resolution: approving the leader's proposal publishes the corrected list.
- A participant who leaves after being paid owes it back: the balance is on the path and in the Secretary's tasks until it is 0, and closing the group waits for it. Payments not yet made to them are removed.
- The lists of group mobilities show the next step of each one.

## Erasmus+ top bar in the programme's colours (issue #1002):

- Inside the Erasmus+ app the top bar is blue with a yellow line, and the section the user is in is
  marked. Same menus, icons and order; the rest of EMS keeps Odoo's bar.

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
- The Secretary can open an individual mobility from a payment or an expense: it used to end in an access error.
- Searching a mobility by its participant's name (e.g. on an invoice) finds it, instead of listing any.

## Erasmus+ group mobility path, after the browser test (issue #1002):

- Entering the averages by hand, the position and the proposal of every student are right as soon as each row is saved, without reloading.
- The pending documents only count the current stage: nothing in red before leaving for a document of the way back.
- The list and the cards of group mobilities show the final dates of the stay once they are set.
- On a small laptop the list of group mobilities shows the name, the next step, the leader teacher, the dates and the state in full; the rest is one click away.
- Opening a group's enrolment needs a leader teacher too, and the message says exactly what is missing, the same as the card.
- The columns of the group mobilities' cards follow the order of the process, from Draft to Closed.
- In a group's Selection tab the names and results are no longer cut: the two columns of an average entered by hand are hidden by default (that is done from the step's own list).
- In Spanish, the path's follow-up block reads "Seguimiento" and a complete document "Completo".

## Erasmus+ automatic notes in the centre's language (issue #1002):

- Everything the Erasmus+ scheduled actions write in a record's history is in the centre's language, from one place for all of them; until now some were still in English.
- No text shown to the user names an issue number any more.

# Internal changes

## Erasmus+ colours shared by "Pendent" and the mobility forms (issue #1002):

- `erasmus_colors.scss` holds the V13 colours; the banner drawing is one SVG file used by both screens.
- The individual mobility's `grant_missing` warning is gone: the path's "Record the grant" step says it.
- The documents' review and the refunds are shared by the individual and the group mobility (`path_shared.py`), as are the two dialogs.
- The group's path tasks replace its separate to-dos. Those already open in production close at the group's next step.
- The Secretary can read the group's participants, to record a refund.
- The group mobility's old warnings left no reader for `grade_incidents`, `commitments_pending`, `start_warning`, `not_ready` and `grant_missing`: the fields are gone.
- The lists of mobilities read the files and signatures of all their rows at once, instead of row by row.

## Erasmus+ manuals for the mobilities' paths (issue #1002):

- "How this step works" opens each step in its own manual (individual or group mobility); a test checks that every step has its place in the three languages.
- The manuals of the Erasmus+ team, the teachers who accompany a group and the Secretary explain the paths, the new group dialog, the documents' review and the refunds, with new screenshots.
