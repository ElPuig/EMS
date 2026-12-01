# Fixes

## The lines of a minute follow the minute's access rules:

- Any teacher could, by RPC, add or change the lines of a minute they could not even read (its sections, agenda items, guests, pending topics, team members and objectives). Every line of a minute is now read by whoever reads the minute and written by whoever may write it, and an approved minute's lines are frozen with it.

# Internal changes

## Minute lines check access on their minute:

- New `ems.minute.line.mixin` (`_check_access` and `_search` deferring to the minute, like `mail.activity` with its document) on every line model of a minute, the evaluation board's included; the six duplicated record rules of the evaluation board lines are gone.
