# Fixes:

## Withdrawals missing from the evaluation board minute:
- The minute's withdrawals always came out empty: registering a withdrawal deletes the student's enrollments, which is where they were looked up. They now come from the academic history. On the development copy, 44 withdrawals were missing from 22 of the 33 minutes of the 1st evaluation.
- Each minute lists the withdrawals of the course that are in no minute yet, so those missing from the 1st evaluation come out in the 2nd, as do those registered late, with the reason or, without one, the kind of withdrawal.
- Students whose withdrawal is still being processed are listed too, marked as such and with the tutor's note.
- The tutor can still correct the text by hand. Minutes already filled are not changed.
- Anonymising a backup for development also clears this text.
