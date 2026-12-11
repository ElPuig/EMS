# What's new

## Erasmus+ criteria C, D and E scored by EMS (from what is declared and validated):

- Criteria C (language certificate), D (fewer opportunities) and E (first mobility) of a student application are now worked out by EMS: the Erasmus team only corrects the exceptions, and whatever it sets by hand always prevails (with who and when, as before). Until now the three were filled in by hand one by one, and an empty one left the score incomplete (issue #982).
- C: the student declares in the portal the level of their highest official certificate (None, B1, B2, C1, C2). Declaring a level makes the certificate required to submit; the level counts once the team marks the certificate valid. None counts 0 at once. A new requirement, "Required if a language level is declared", is the default for a new students' call's certificates. The staff call keeps offering B2 and up only.
- D: nothing declared counts 0 (complete); declared, 10 once the evidence is valid, pending until then.
- E: worked out when the call closes, with criteria A and F, from the person's Erasmus+ history in EMS up to the closing date (art. 12 E): in GM any earlier Erasmus+ mobility as a student counts; in GS only an earlier higher-education one. Mobilities before EMS are corrected by hand.
- The student's "Checked by the Erasmus team" block shows what was declared or worked out, each with the team's "Correction", like the staff block.

# Internal changes

## Criteria C, D and E (how it is built):

- `_ems_team_criteria()` gives the value that counts for C, D and E (team's value, else EMS's, else pending); `_compute_scores`, `score_complete` and `_ems_score_missing` read it. New stored `first_mobility_ems`, filled by `_ems_freeze_first_mobility()` from `_ems_freeze_scoring_data` with one read of `ems.erasmus.history` for every applicant (a stored compute can't depend on that SQL view).
- Migration 18.0.0.55.11 (post): fills `first_mobility_ems` on applications already frozen and recomputes every student application's score. Whatever was set by hand doesn't change; in a call whose certificate is still optional, C stays pending. Expected changes for the 2026-27 students' call: none (D and E were set by hand on every admitted application and no level was declared).
- Cost: C and D go over the document lines already loaded, no extra queries; E at closing, 12 queries in all for 40 applications (~40 ms), not one per application; recomputing 40 scores, 6 queries (~15 ms).
- New tests (`TestErasmusAutomaticCriteria`, 16), the portal application tour and the scoring tour extended, two new manual screenshots.
