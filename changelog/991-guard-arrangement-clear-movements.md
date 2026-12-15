# What's new

## Timetable arrangements explain themselves (email and board):

- The email a teacher receives about a timetable arrangement now opens with their own move (before and now, and their entry and exit times), shows a picture of all the moves of the group's day with an arrow for each lesson that moves, and says what it gains (hours kept as a normal class instead of a guard teacher) and what it costs (entry and exit times, the hour a moved lesson leaves without class).
- The guard duty board shows a read-only "Changes of the day" block under the timetable, with the same picture for every group an arrangement touched and a summary of the day.
- The picture travels inside the email, never as a link to the server, because it shows the centre's timetables.

# Internal changes

## Arrangement picture drawn with Pillow:

- A new abstract model builds the before/after day of a group and draws it as a small PNG with Pillow (no external renderer, `fonts-dejavu-core` added to `apt-requirements.txt`); the email and the board share its data and words.
- `ir.mail.server.build_email` turns the access-token link of EMS's private images into an inline part of the email.

# Related with

- Closes #991
