# Fixes

## Guard mode limited to what its screen does (security):

- A teacher covering a class can only change the status, the notes and whether a student is on the roll-call, and only on the current day's classes. Before, any teacher could change any attendance record through a direct server call.
- Whoever could already change a record by their own permissions (the class's teacher, the student's tutor and the chiefs above them, an administrator) is not affected.
