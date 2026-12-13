# Changes

## Tutor's daily summary: attendance issues summarized per student (consecutive classes joined, whole day in one line):

- Consecutive classes of the same subject with the same status are now one line, with the time span and the hours: "MP 0484: Bases de dades (DAM1A) | de 15:00 a 17:00 | 2 h | Falta". Two issues are consecutive when no other roll-call of the student that day lies between them (an attended class keeps them apart, a break does not); they must share the class, the status, the off-the-roll-call reason and whether they were rectified. Notes are joined.
- A student with the same status in every class of their day gets a single line: "Tot el dia | Falta | MP 0484, MP 0485" (subject acronyms in class order). Only when every class of the student's own schedule that day has had its roll-call (a summary sent at noon never calls half a day the whole day), and not for rectified issues, issues with notes or off-the-roll-call ones.
- The student's teaching periods of a given day are a shared helper (`res.partner._ems_teaching_attendances_on`), used both by this and by the "when my students' classes end" moment of the summary.
- Cost measured on the dev database (the 5 tutors with most issues, a week of them each: 107-225 issues): 130-310 ms cold, 65-250 ms warm per tutor and summary.
- Tutor manual (ca/es/en) updated with an example and a new screenshot; developer doc updated.
