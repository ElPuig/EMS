# What's new

## Erasmus+ call path (what to do now, step by step):
- The call form shows an "Ara toca" box with the current step, why, its deadline and a single button for it, plus the whole process grouped in blocks (prepare, open, admission, scoring/rating, resolutions, places): finished steps fold with a tick, the current one stays open, later ones are greyed and steps that don't apply are hidden. Each step has counts ("3 de 12"), its deadline in red when late, who it is waiting for when someone else must act, and a "?" link to its section of the manual.
- While the call is open, the next step is "Wait for the closing (date)", in orange; the notice to whoever can apply is an optional step of the path, sent from Actions, never the next step.
- Red means late and up to the team; orange means waiting for somebody else: a legend under the steps and tooltips on the badges say so.
- The call list gets a "Next step" column.
- The Erasmus+ team gets one task per call for the step they must take now, in their daily summary, updated every hour.
- Only the Erasmus+ team and the administrator see the buttons; the Head of Studies, Director and Secretary see the path read-only.

# Changes

## Erasmus+ calls close on their own and resolution lists open ready:
- Applications close automatically at the call's closing date (hourly job), with a note in the chatter; closing early from Actions is still possible, with a confirmation that nobody can apply afterwards.
- The admission, provisional and definitive list buttons open the list already created and filled in; publishing still happens on the list itself. The call's Resolutions tab no longer offers "Add a line".
- New "admit the ready applications" button for every submitted application at once.
- The admission list hides the rank and score columns.
- A staff admission list step shows as waiting for the Secretary while an applicant has no identity document recorded.

# Internal changes

## Reusable steps mixin:
- New abstract model `ems.erasmus.steps.mixin` renders a record's steps as native fields and buttons (no JS); the call computes its counts with grouped queries (constant number of queries per list, about 19 per call measured on the dev DB) and reads them as sudo so readers without access to draws or destinations don't crash.
- `_ems_sync_user_tasks` accepts a task summary. New activity type and cron, tests (path for both call types, query count, read-only roles) and a tour.
