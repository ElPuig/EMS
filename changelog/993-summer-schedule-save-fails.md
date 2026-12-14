# Internal changes

## Test for saving summer hours on a staff member's own calendar not flagged as a staff schedule:

- The cause of the validation error when saving summer hours (an own calendar predating the staff flag) is fixed by the staff-schedule fix of issue #992. This branch only adds the regression test.
