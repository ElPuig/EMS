# Breaking changes

## Course transition (it runs in the background):

- "Apply the transition" no longer waits for the result: it launches the transition, opens its screen and notifies whoever launched it, and nobody else, when it ends. Anything that called `ems.course_transition_wizard.action_apply()` and expected it done gets the action of an `ems.course_transition` instead.

# What's new

## Course transition (progress, and no time limit to fear):

- A transition is now a chain of queue jobs, each one far below the 60 s of processor and 120 s in all a request may take in production: preparing, applying and deleting last year's records. Its screen shows the current step and the progress, reads itself again and can be left at any moment. "Course transitions launched", in the settings, lists them all.
- Applying is still a single transaction: either the new course starts whole or nothing has changed. The preview is checked again when its turn comes, and no other transition can be launched meanwhile.
- A restart or a deploy in the middle loses only the batch under way: the run goes on by itself, and a scheduled job gives up the ones that cannot. Checked end to end with the real queue: 5 s after Odoo is up again, and within a minute if only its worker dies.
- If the queue is busy or stopped for more than a minute, the screen says the transition is waiting for its turn, and since when.
- Measured with the whole centre (1,145 students): from 220 s in one request to about 2 minutes in 13 jobs, the longest 36 s (21 s of processor). With seven courses of roll-calls never cleaned (2.7 million lines): from 622 s to 6 minutes, the longest job 53 s (27 s).

# Changes

## Records deleted by the course transition (hidden at once, deleted afterwards):

- Enrollments, evaluations, grades, grade claims and change requests, roll-call lines and attendance issues stop existing for everybody, administrators included, in the same transaction that starts the new course; the rows are deleted afterwards in batches. One shared mixin (`ems.course_data_mixin`) for the records the transition deletes, and only for those: any other deletion is as before.
- Those records now carry the course they belong to, and it is part of their unique constraints, so a student can be enrolled again in the same subject and group next course while last year's records are still being deleted. While the studies move by groups, the ones already in the new course get records of that course.
- Graduates who leave lose the portal and are archived just after the new course starts, in batches; whoever launched the transition is told of any that could not be archived.

# Fixes

## Department analysis (its figures were lost in the transition):

- The pass rates of an evaluation already closed went blank after the transition, because the grades were deleted before they were kept.

## Course transition (loose ends):

- The evaluations and enrollments of a reinforcement group stayed for ever, as it belongs to no study. They go with its parent groups, once all of them have moved.
- Undoing a withdrawal half way through a transition by groups of studies put the student back in last year's group. It now takes the enrollment of the course their study is in.
- The note left in the company's conversation showed its HTML tags.
- The lists of the preview said "12 students" and named ten: they now say how many are left out, and the pending studies are all named.
- The transition failed if whoever launched it had no email address.
- The reason of a run given up by the scheduled job came in English: it is written in the language of whoever launched it.

## Progress bars (corporate colour):

- They were shown in Odoo's default colour.

# Internal changes

## Course transition (faster in the places that grow):

- The academic history reads and writes each batch of students together, the teachers' calendars are synchronised once per teacher instead of after each change, and the placement asks once which classes and evaluations there are.
- Starting a roll-call no longer reads the whole history of its students to look for the previous period of the class, so it is no slower with the new condition (690 ms against 722 ms with 2.7 million lines).
- This branch contains #1099, #1101, #1106 and #1088 (whose version and migration folder, 18.0.0.61.1, it shares). It needs no migration script: the course of the existing records is filled in when the column is created.
- `tests/test_course_transition_run.py` goes through every model of the mixin: nothing hidden can be reached by any route or role, and a unique constraint that forgets the course fails.
- Three tests that failed on a database with real data take the fix already made in #936 (`group_tour.js`) and #1077 (`attendance_reports_tour.js`, `test_employee_display_fields.py`), with the same text.

## To merge with #1102 (former students' grades):

- `_retire_batch()` takes `problems` from `_ems_former_access_problems()`, read once for the batch; `_apply_graduates()` stays as here.
- The evaluations are frozen in `_ems_save_years()`, once the records exist, instead of in the old loop.
- The sessions are deleted in SQL, which skips #1102's `unlink()`: what it does there goes to a method of its own, called from `unlink()` and, just before hiding the records, from `_apply_deletion()`. Without it former students lose the grades already published.
