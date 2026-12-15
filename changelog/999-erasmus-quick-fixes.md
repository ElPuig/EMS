# Changes

## Erasmus+ selection: visible progress, incomplete scores and clearer wording (issue #999):

- The call's "Plan ratings" button shows the committee's progress, done out of total ("0 / 28"); an abstention counts as done.
- A score still being built is no longer passed off as final: in the applications list and the rankings its row is muted and a "Missing" column (Erasmus team only) says what is left ("Record, interview", "Plan, merits"); the form shows "15 / 100 (incomplete)". The same short names are used when a resolution can't be prepared.
- Wording the Erasmus team didn't understand, renamed: "Update the list" (was "Prepare lines"), "List closed on", "Average and warnings taken on", "Undo the admission" / "Undo the exclusion" (was "Back to review"), "Tell the student/teacher what to correct" (was "Notify the changes"), "Send the interview notice" and "Interview notice sent on", "Correct" with "EMS says: first mobility", "Interview deadline" / "Commission's rating deadline" (Catalan "Termini de la comissió"), "Validate the activity (with a place)"; Catalan "EU Survey resposta" reworded; Catalan labels for the contact's "Relations" and "Sign Requests" buttons.
- Every Erasmus+ list that can be empty says why (12 lists, e.g. Mobilities: "They appear when someone accepts a place.").
- The applications list's columns keep their headers whole at 1440 px.

## Staff calls: the identity document is required to apply (issue #999):

- A teacher can't submit an application without a DNI/NIE or passport in their employee file. Their application and its form warn first, with an "Open my profile" button (they write it in My Profile, Private Information tab; what they had written in the form is saved).
- The call warns while an admitted application lacks it ("Applications without an identity document: N. The lists cannot be prepared until it is recorded."), instead of only finding out when preparing the list.

# Fixes

## Erasmus+ scheduled messages written in English (issue #999):

- The closing reminder ("Reminder before the closing date sent to 500 people."), expired offers and turns, closed group enrolments and the retention notice were written in English in the history, since the scheduled jobs run as OdooBot. They now write in the centre language.

## No trace of the emails sent about an application (issue #999):

- Every email of an application's steps (receipt, corrections, exclusion, lists, place offer, claims) now stays in the application's history with its subject and text, the proof needed for a claim or the SEPIE. It uses Odoo's own sent email (kept, not auto-deleted), not a note of our own.
