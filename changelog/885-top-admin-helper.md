# Fixes:

## Student Google accounts (server-side permission checks):
- Every action on a student's Google account checks on the server that the user is allowed to run it, not just the button's visibility.

## Google password of a student (system administrator):
- A system administrator without the academic administrator group can now create a student's Google account and reset its password, like every other administrator.

# Internal changes:

## One definition of "administrator":
- The checks that accept both the system and the academic administrator were written by hand in several places, with small differences; they now share `res.users._ems_is_top_admin()` / `ems.base.get_user_is_top_admin()`.

## Absence tours on a database with many absences:
- Their fixtures are dated late in the course, so they show on the first page of the list.
