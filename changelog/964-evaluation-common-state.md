# What's new:

## Evaluation board for a group with no subjects of its own:
- A group whose students take every subject in other groups can now hold its board: the Head of Studies moves its evaluation with "Modify evaluation", with date and room, it gets its minute, and its tutor starts and finishes the session. Its students' grades are still published by the group where each subject is taken.

# Internal changes:

## What is common to a group's evaluation lives on the evaluation:
- The state, the claims period and "orientative grades allowed" move from each `ems.grade_subject` to its `ems.grade_evaluation`; the subjects read them, and writing them on a subject is refused. The checks that kept a group's subjects in step are gone.
- A subject created late starts in the state of its group's evaluation. An archived subject keeps its evaluation, archived with it.
- The 18.0.0.61.0 migration moves the claims periods and the orientative setting, creates the evaluation missing for archived sessions, and puts any session out of step in the state of its evaluation (logged as a warning).
