# Changes

## Roll call: order number and link to the student's record:

- Each student in the teachers' roll-call has a number with their position in the list, following the chosen order. Students removed from the roll-call have no number, so the last one tells how many are expected in class, and it can be used to pick someone at random.
- The student's name opens their record in a new browser tab, also for a guard teacher on a class that is not theirs. The photo still enlarges on hover or tap.
- It reuses the link helper of the grade matrices (`static/src/js/backend/student_link.js`, #1012), and the roll-call's photo address now comes from it too. The number is computed in the template, with no extra request.
- The existing roll-call tours now check the numbering when sorting, removing and restoring a student, and the link as a guard teacher.
