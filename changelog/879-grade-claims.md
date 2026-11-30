# What's new

## Grade claims from the portal (teacher, then tutor):

- During an evaluation's claims period, a student (or the family of a minor, following the convalidations' rule) can claim from the portal the grade of a learning outcome evaluated in that round, and the module's final grade once every outcome is evaluated: one claim per grade and evaluation.
- The portal makes clear that a claim is not asking for a higher grade but pointing out that the grade does not match the calculation the teacher shared, and asks to explain what does not match.
- The session's teacher answers first, from Grades > Grade claims: accept with the corrected grade (written in the published session; for the final grade, as the overridden centre grade) or deny with a reason. After a denial, the student can take the claim to the tutor until the end of the claims period, or two school days after the denial if that is later. The Head of Studies of the tutor's area can answer either instance.
- Denial reasons are a catalog the Head of Studies edits and reorders (Evaluation management > Claim denial reasons); "Others" asks for details.
- Teachers and tutors get the claim as a quiet task, due the day it reaches them (so it shows in the top bar's activity counter at once) and listed in their daily summary; the student (and the family of a minor) gets an email with each answer.
- An evaluation cannot be finalised while any claim is unanswered.
- The publication announcement email now tells how to claim a grade.

## Portal grades: current evaluation apart, claims per evaluation:

- The portal's grades page shows the current evaluation (the latest published) in its own block, with its grades, the claim form and its claims; the earlier evaluations go below, each with the claims resolved in it, read-only.
- Each answer in the portal says who gave it, e.g. "Teacher (name): reason", since the Head of Studies can answer for the teacher.
- Each evaluation can claim, once, every outcome with a new grade in it (graded for the first time, or a failed one graded again with another score) and the module's final grade if it changed; a grade carried over unchanged from an earlier evaluation cannot be claimed again, and the portal and PDF mark it with ↺ (passed ones keep their ✓).
- The non-official grades PDF prints every evaluation on its own page, with the claims of that evaluation.
- Only the current evaluation can be claimed or taken to the tutor, checked on the server too: once a later evaluation is published, the earlier one is history even inside its claims period.

# Internal changes

## Grades: one helper for "the latest grade of each outcome per round":

- The carry-over into a new round and the claims' "carried over unchanged" check read the same helper (`ems.grade_outcome_line._ems_scores_by_round()`), instead of two loops of their own.
