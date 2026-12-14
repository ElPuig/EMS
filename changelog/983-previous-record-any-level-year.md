# What's new

## Previous records of any level and year, without modules (document only):

- "Add a previous record" gains a second record type, "Without modules (document only)", to keep in a student's academic history studies of any level and any year (e.g. foreign studies homologated to ESO by the Ministry) together with the document that gives them legal validity. Requested by the secretariat: until now the wizard only took courses already created in EMS and VET studies with a teaching plan by learning outcome.
- The course is typed as the year of the accredited qualification (2022 is the 2021-2022 course, as documents state it) and created when EMS does not have it yet (sudo: the roles that keep the history cannot create courses). Since `ems.course` names itself from its two years, the same year can never be written in two formats. Any study of any level can be picked; studies EMS lacks are created by the academic administrator in the curriculum, so levels and studies stay closed lists.
- The record keeps the document type (academic certificate, homologation, convalidation, other), the document itself (required), the origin centre and/or country, the studies as the document names them, the title obtained with its date and an optional average grade (0 to 10).
- For consultation only: its title has no effect on the student (no graduation or exit), never counts as a title of this centre for convalidations, and the title wizards leave it out. Its form hides the grade review, the subjects and the group/tutor/attendance data; the academic history list shows the document type.

# Changes

## Fewer history entries in the student's Actions dropdown:

- "Add a previous record" is now the only entry for adding to a student's academic history, for students, alumni and withdrawals: its third record type, "Previous curriculum", goes on to the previous curriculum import, whose own entry is gone.
- "Register title" moves from the student form to the Actions dropdown of the record of the course, next to the grade review: it shows what the title does to the student (leaving the centre as a graduate, a withdrawal becoming alumni) before applying it. The record's "Title obtained" box can no longer be ticked by hand on a record with modules, since doing so applied those effects without any warning; unticking it still works and undoes nothing, as before. The Esfera title import is unchanged.
