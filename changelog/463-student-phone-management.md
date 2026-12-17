# What's new:

## Phone closet management in the roll-call (students of ESO and CFGM by default):

- Every student's row in the roll-call has a phone button next to the strike button. Touching it opens two buttons, "stored" and "not stored". A summary above the list shows how many phones of the present students are already handled.
- The mark belongs to the student and the day, not to the class: the next teacher sees what is done and what is pending, and can correct it.
- A phone that is not stored is not a strike. It is an issue that travels the attendance issue pipeline: the tutor gets it in the daily summary, and the student and the family (a minor, or an adult who authorized sharing) get an email after the usual delay. Correcting the mark before the emails go out cancels them; afterwards a rectification email is sent.
- A student caught using a phone is still handled with the strike button and the existing reason for improper use of a mobile device.
- The server refuses everything the screen hides: an authorized student, an absent or removed student, another level, a past day, a user without roll-call rights.

## Declaration of not bringing a phone:

- New authorization type "Does not bring a phone", added to the enrollment of the students of the levels that store their phones and sendable during the course. A student with it accepted has the phone button disabled, with the reason as a tooltip. A badge shows it in the student form.
- Absorbs the old idea of asking who may bring a phone (#359): the family certifies that the student does not bring one.

## Levels that store their phones:

- New setting "Levels that store their phones" (Settings, EMS Management, Student's Attendance Settings), seeded with ESO and CFGM. Other levels get neither the button nor the declaration; an empty list turns the feature off.

# Changes:

## Strike reasons can notify the family at once:

- New option "Notify the family at once" on a strike reason: its strikes reach the family immediately whatever the general family notification setting says (the minor / shared information rule still applies). The reason for improper use of a mobile device ships with it on.

# Internal changes:

## Phone check model and issue kind:

- New `ems.student_phone_check` model (one row per student and day, read-only for teachers, written only through `set_state()` with every check of the interface repeated on the server). Attendance issue statuses get an `issue_kind` ("attendance" or "phone"); every lookup by roll-call line filters by it, so a phone issue and an absence issue on the same line never swallow each other, and the tutor's summary lists phone issues apart.
- `_check_may_take_class` is split into `_ems_user_may_take_class()` so the constraint and the phone check share one rule. Migration `18.0.0.58.0` seeds the levels, the strike reason flag and applies the declaration to the open enrollments (the same seeds run in `post_init_hook` for clean installs).
- Tests: backend, access matrix row, browser tour as a teacher, and a screenshot test for the manuals. A first-test fixture fragility in the strike tests (`relation_all_ids` cached empty) is fixed.

# Related with:

- Closes #463
- Related with #359 (absorbed by this issue; closing it is left to the developer)
