# What's new:

## Grade change requests to the Head of Studies:
- Once an evaluation is ready to publish or published, a teacher (their subjects) or a tutor (any subject of their students) can ask for a grade to be changed from the evaluation screen's Actions, with the new grade of each learning outcome and the reason.
- The Head of Studies or Deputy above the tutor accepts or denies it in Evaluations > Grade change requests. Accepting writes the grades without opening the evaluation again.
- If the grades were already published, the student (and the family while a minor) gets an email saying that a grade has changed. Everybody else finds the outcome in their daily summary.

# Changes:

## An evaluation cannot be finalised with pending grade change requests:
- They have to be accepted, denied or withdrawn first, like the unanswered claims.

# Internal changes:

## Shared code between grade claims and grade change requests:
- Who decides, how a grade of a closed evaluation is written and the email to the student moved from `ems.grade_claim` to `ems.grade_decision_mixin`.
