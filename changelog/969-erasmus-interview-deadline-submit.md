# Changes

## Erasmus+ interviews (scheduling warns of the evaluation deadline, no submitting before the interview):

- Schedule interviews warns, above the list, when a slot ends after the call's interview/evaluation deadline, naming the applicants concerned: their evaluators could not submit the score. A warning, not a block (the team may extend the deadline).
- Submit and Submit and next refuse an interview that has not started yet, for the evaluators and the Erasmus team alike, and one with no interview date. The block ends right at the interview's start time (the centre's clock), so the rubric filled in during the interview is sent when it ends and Submit and next works the same morning.
- Team and evaluators' manuals (ca/es/en) explain both cases; developer doc updated (`_ems_check_submit_time`, a hook of the shared evaluation submit that plan ratings leave empty; the wizard's `deadline_warning`).
