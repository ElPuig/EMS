# Fixes

## Evaluations left blank when outcomes or the teaching planning are created after them:

- An evaluation built before its subject had learning outcomes or a planning showed the subject blank, and creating them afterwards changed nothing: the missing outcome lines are now added, for every student, to the evaluations not yet published whenever an outcome is created or a planning is created, moved or gets an outcome added. Grades already given are never touched or removed.
- A migration gives every evaluation not yet published the outcome lines it lacks.

# Related with

- Closes #997
