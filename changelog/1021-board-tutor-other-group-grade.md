# Fixes

## Evaluation board (the student's tutor saves a grade of a module taken with another group):
- At the board, a tutor could not save the grade of one of their students in a module the student takes with another group (e.g. a 2nd-year student's 1st-year module): saving failed with a read access error on the evaluation session. The check for changes made by somebody else meanwhile (issue #917) read that session with the tutor's own rights to name the column; it now reads only the subject's name with elevated rights, while who may write the grade is still checked as before (issue #878).
- The #878 test now saves the way the screen does (through the batch save with the loaded values and an empty cache), including the conflict case.
