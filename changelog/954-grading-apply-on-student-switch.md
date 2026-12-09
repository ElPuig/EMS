# Fixes

## Tutors' view applies pending changes when switching students:
- In the evaluation board, moving to another student (arrows or the student list) left the previous student's grades and board data as unapplied changes, so the board went on without the recalculated grades. Switching student now applies what is pending first, exactly like pressing "Apply changes"; if somebody else changed the same grades meanwhile, the usual conflict dialog appears and cancelling it keeps the current student on screen (issue #954).
