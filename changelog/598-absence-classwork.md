# What's new:

## Classwork for the students of an absent teacher:
- The absence request has an optional classwork field, shown next to the list of the classes the absence leaves without a teacher (day, time, group and subject). It is one text for the whole absence.
- If it is empty when sending, a warning asks whether to go on anyway. It takes the place of the ordinary confirmation, so there is one question and an urgent absence is never blocked. Nothing is asked when no class is affected (non-teaching staff, hours without lessons, public holidays, past absences).
- The same field and question on the detected absences entered by a Department Chief, a Seminar Chief or a Head of Studies. The text goes on to the teacher's own request.
- The teacher, and whoever approves their absences, can add or correct it until the absence ends, whatever its state and without reopening the approval.
- The guard teachers read it on the guard duty board's absences table, in the roll-call of the class they cover, and in the message they get when they are sent to a class. They never see the type of absence nor its reason.

# Internal changes:

## Classwork on the guard duty board (cost and access):
- One access rule for the board, the roll-call and the row's tag; the board carries a flag per row and the text is asked for on the click.
- The number of queries does not depend on how many teachers are absent (test included): 5-12 ms measured with 108 absent teachers.
- The board drops a reply that is no longer the last one asked for (the same change as #1030, needed here too).
