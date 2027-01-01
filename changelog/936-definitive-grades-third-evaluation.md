# What's new:

## The 3rd evaluation is finalised with definitive grades:
- The 3rd evaluation cannot be finalised while a learning outcome of any student has no grade, or has an orientative one: it needs a definitive grade, 0 if necessary. Only the work placement may stay pending. The server enforces it for everybody, whatever way the change is asked.
- Students whose convalidation is granted or requested are not evaluated and never block it. A centre grade set by hand does not replace the outcomes' grades.
- Students who left the module once the board was over do not block it either: they keep the rows they had, and the empty or orientative ones are not asked for.
- "Modify evaluation" says which groups and subjects have grades missing as soon as the 3rd evaluation moves to the board or beyond, and "Show the missing grades" lists them one by one (group, subject, student, outcome, teacher). Each row opens the subject's grades.
- Once finalised, its grades can be corrected but not left empty, neither in the grid nor by the grade import, and orientative grades cannot be allowed in it again. Reopening the evaluation lifts this.

## Finishing the board of the 3rd evaluation says what is missing:
- The confirmation tells the tutor how many grades are missing or orientative and in which modules, including the ones their students take with another group. It is only a warning.

# Changes:

## Leaving a module at the board:
- When a student's enrollment in a module is removed while the evaluation is in the board, their rows leave the grid, as they already did while it was open, and the minute's counts follow. From ready to publish on, the rows stay. A convalidated module keeps its row at the board, shown as CV. An enrollment with grades already entered still cannot be removed.

## Claims of the 3rd evaluation cannot be deferred:
- A claim whose teacher is on sick leave could be left for the next evaluation with an orientative grade. In the 3rd one the Head of Studies answers it, as in evaluations without orientative grades.

## Second sitting, who did not sit is counted apart:
- The grid's foot has a "Students who did not sit" row, instead of counting them as not evaluated.
- The evaluation board minute counts only the outcomes sat in the second sitting, not the ones passed before.

# Fixes:

## The course transition took "did not sit" for an unfinished evaluation:
- A last-course subject not sat in the second sitting (NP) was listed among the incomplete evaluations. It is a final result.

# Internal changes:

## One definition of a missing grade:
- `ems.grade_outcome_line.closing_gap` (computed, searched in SQL) is used by the closing check, the warning, the list and the "ready for the board" mark of the 3rd evaluation, which no longer loads every grade in memory.

## Browser tests that could end before their save:
- Thirteen test classes had tours whose next or last step was already true while a save or a search was still running, so they failed now and then under load. They now wait for the saved form, the closed dialog, the final list or the overlay itself. The groups tour also searches for its group, which a centre with many groups shows on another page. No application code was involved.
