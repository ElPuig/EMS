# What's new

## Evaluation board, students' view: who graded each subject:
- Under each subject's name, in very small grey type, the teachers who share its grade session (all of them when several do). It helps 2nd-year tutors, whose students' 1st-year modules were graded by other teachers; it is read through the grade line, so it also shows for a module taken with another group whose session the tutor cannot read.
- A "Teaching staff" checkbox in the Subject header hides them and brings the rows back to their minimum height; the choice is remembered in the browser.
- New non-stored `ems.grade_subject.teacher_names` (related on `ems.grade_subject_line`), also reused by the board minute's analysis copy instead of its own join.

# Internal changes

## Grade sessions: teachers and their users computed apart:
- `teaching_teacher_ids` and `teaching_user_ids` now have separate computes, so reading the teachers (or their names) no longer resolves every teacher's users and substitutes one by one. Opening the students' view of a 278-line group costs ~9 ms and 4 queries more for the names, instead of ~55 ms and 37.
