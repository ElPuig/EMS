# Fixes

## The lines of a minute follow the minute's access rules:

- Any teacher could, by RPC, add or change the lines of a minute they could not even read (its sections, agenda items, guests, pending topics, team members and objectives). Every line of a minute is now read by whoever reads the minute and written by whoever may write it, and an approved minute's lines are frozen with it.

# Changes

## Improvement team minutes name the facilitator and carry the team to the closing minute:

- The team's members are filled in from the workgroup when the constitution minute is created (or its workgroup is changed), so the writer only marks the facilitator; the post "Secretary" is gone (an improvement team is registered in AGAI with a facilitator and its members, the collaborators), and existing secretaries become members on upgrade.
- The closing minute (EM-FI) gets the same Team members table, with the identification numbers (DNI) printed in its PDF for the AGAI registration at the end of the course, pre-filled with the team as the constitution minute left it.
- A minute with a team cannot be sent for approval nor approved until the team has a facilitator.

# Internal changes

## Minute lines check access on their minute:

- New `ems.minute.line.mixin` (`_check_access` and `_search` deferring to the minute, like `mail.activity` with its document) on every line model of a minute, the evaluation board's included; the six duplicated record rules of the evaluation board lines are gone.
