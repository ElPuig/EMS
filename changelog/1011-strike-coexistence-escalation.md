# Fixes

## Strike escalation to the Coexistence coordinator not sent:
- The student's strike count was computed with the issuing teacher's rights, who only reads the strikes they issued, so the 3rd (6th, 9th...) strike was almost never detected when several teachers had issued them: it now counts every strike of the student. In the development database this alone explains the 12 escalations lost this course.
- The coordinator was looked up from the issuing teacher's Head of Studies, so a teacher of another area (e.g. ESO/BTX teaching in FP) found nobody: it is now resolved from the student, through the Head or Deputy Head of Studies of the department that manages the student's group; failing that, the tutor's; failing that, every coordinator, so an escalation is never lost.
- Tests with strikes issued by different teachers, each with their own user, and for each way the coordinator is resolved.
