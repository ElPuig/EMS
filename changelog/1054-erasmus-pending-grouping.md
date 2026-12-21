# Changes:

## Erasmus+ "Pending": one row per person for the scores (issue #1054):

- The interviews to score and the mobility plans to rate are their evaluator's only: for the rest of the Erasmus+ team they wait, also when the evaluator is in the team. The path's steps are still every member's.
- One's own are one row per call with how many are left ("Score interviews: 5"); somebody else's, one row per person and call with their name ("Waiting for Anna: 7 plans"). The row opens the list with exactly those (the form when one is left) and postponing it postpones them all.
- An interview that has not started is still not to do, and the call's "Panel ratings" step is not repeated when everyone it waits for has a row.

# Fixes:

## Erasmus+ "Pending" scrolls on a computer (issue #1054):

- With a long queue ("See more"), the page grew past the window and there was no way down on a computer: Odoo hides the overflow of every screen but its `.o_content`. The content is now inside one, so it scrolls with its bar as every other Odoo screen; a phone scrolled already.
- `ems_erasmus_pending_scroll` tour: 30 tasks, and the last row is reached by scrolling the page.

# Internal changes:

## Screenshots of Erasmus+ "Pending" (issue #1054):

- Their fixture failed since a copied call moves its dates to the next year, and showed the database's own mobilities waiting: it sets its dates and leaves those out.

# Related with

- Closes #1054
