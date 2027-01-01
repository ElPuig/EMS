# Fixes:

## Course transition (an old preview destroyed the history already saved):

- Applying a preview left open in another tab, or a second click, ran the whole transition again once its grades were already deleted, so the year records were rewritten empty and the students moved on a second time. The apply now checks on the server, before writing anything, that the outgoing course is still the current one, that none of the studies has already been transitioned, that the students are the ones the preview showed and that no blocker has appeared. Otherwise it refuses and says what to do.
- Only one course transition can run at a time: a second one is refused at once, with a row lock on the studies (`FOR NO KEY UPDATE NOWAIT`).
- Changing the courses or the studies after the preview asks for a new one.
- A preview of other studies that are still pending keeps working after a partial transition.

## Year records (a closed year is never regenerated):

- Withdrawing a student already placed in next course's group, while other studies were still pending, rewrote their closed year from the new group; undoing that withdrawal deleted it. Both now leave it as it was.
- While the year is running, generating a record again keeps the saved subjects holding more grades than the evaluations have now (a student who left the group and came back).
