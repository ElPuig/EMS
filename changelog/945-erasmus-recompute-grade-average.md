# What's new

## Erasmus+: recompute the record average after closing (issue #945):

- A closed students' call gets Actions > Recompute the record average (Erasmus+ team): the record average (criterion A) and its module list are computed again from the grades EMS has now, e.g. after the 1st assessment, as many times as needed until the provisional resolution is published. Conduct warnings (F) stay the ones frozen at closing. Each run is logged in the call's chatter with the averages that changed, from what to what.
- New "Certificate average" on the application's Scoring tab, only when EMS has no average for the applicant (art. 12: a student new this course with nothing evaluated): the team enters the average of the previous studies' certificate (0-10), stamped with who and when. It counts as criterion A; an average found in EMS prevails. Before, such an application stayed "average pending" and blocked its modality's provisional resolution. While not entered the field shows empty, with "Not entered", instead of a 0,00 that read like an average of 0 (new `ems_blank_zero_float` widget, the float twin of `ems_blank_zero`).
- The call's history writes the averages in the reader's number format (8,00 in Catalan) and says "1 application" in the singular.

## Erasmus+: study and shift in a students' call's applications:

- The applications list of a students' call gets the Study and Shift columns, taken from each student's main group (stored, so the team can sort, group and filter by them); the search groups by both. A staff call leaves both columns out. Tours cover both cases.

## Erasmus+ manual on the phases and deadlines of a call:

- New trilingual manual for the Erasmus+ team (docs/{ca,es,en}/erasmus/process-and-deadlines.md), linked first in the team's index: what EMS does on its own and what the team does in each phase (no phase changes by itself), what each deadline opens and closes (corrections, interviews/panel rating, claims, acceptance), how to schedule interviews with exactly two evaluators per slot (one wizard run per block, since EMS has no evaluators' timetable), the staff call's order (review before closing but don't admit; close, admit, panel, send the plans) and checking the declared staff language level against the optional certificate.
