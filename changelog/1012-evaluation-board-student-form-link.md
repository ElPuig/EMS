# Changes

## Evaluation: the student's photo and name open their form (new tab):

- In the tutors' view of an evaluation (the evaluation board's view by student), the student's photo and name at the top link to the student's form in EMS, opened in a new browser tab, so their details can be looked up during the board without leaving the evaluation.
- The teachers' grading grid does the same with each row's photo, first name and surname (it is also shown inside the evaluation screen).
- The photo URL and the form URL come from one shared helper (`static/src/js/backend/student_link.js`), which also replaces the photo URL method written twice in both grids.
- New tours, as a tutor and as a teacher of the group (least-privileged roles), check the link opens a new tab and that its address opens the student's form.
