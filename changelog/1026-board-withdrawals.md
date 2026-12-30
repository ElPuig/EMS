# Fixes:

## Withdrawals missing from the evaluation board minute:
- The minute's withdrawals always came out empty: registering a withdrawal deletes the student's enrollments, which is where they were looked up. They now come from the academic history. On the development copy, 44 withdrawals were missing from 22 of the 33 minutes of the 1st evaluation.
- Each minute lists who left since the previous board, including those registered late with an earlier date, with the reason or, without one, the kind of withdrawal.
- Students whose withdrawal is still being processed are listed too, marked as such and with the tutor's note.
- The tutor can still correct the text by hand. Minutes already filled are not changed.
