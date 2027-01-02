# Changes

## Subject assignation is read only, except for the administrator:
- The "Subject assignation" list (teacher x group x subject) is worked out from the teachers' timetables, so a row changed by hand was lost the next time the timetable was saved. The Head of Studies, Deputy Head of Studies and Director now consult it without New, Edit or Archive; the change is made in the timetable, as before.
- The administrator keeps full editing, for emergencies.
- Saving and importing timetables works the same for every role that could do it.

# Internal changes

## Timetable import covered per role:
- A test imports a timetable as Department Chief, Head of Studies and Director, and checks the subject assignation is rebuilt although none of them may edit it by hand.
