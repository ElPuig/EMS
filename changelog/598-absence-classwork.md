# What's new:

## Classwork for the students of an absent teacher:
- The absence request has an optional classwork text for all the groups and, below it, a table with the groups and modules the absence affects (how many classes and when), where each can have its own text instead. The rows come from the timetable and the dates; nothing is compulsory.
- In a long absence (more than 5 school days) the table starts folded and only the text for all the groups shows.
- When the dates change, the new groups appear and nothing written is lost: the text of a group no longer affected is kept, marked as not in use and hidden from the guards, and comes back if the dates do.
- If some group is left without any text when sending, a warning names those groups and asks whether to go on anyway. It takes the place of the ordinary confirmation, so there is one question and an urgent absence is never blocked. Nothing is asked when no class is affected (non-teaching staff, hours without lessons, public holidays, past absences).
- The same texts and question on the detected absences entered by a Department Chief, a Seminar Chief or a Head of Studies. They go on to the teacher's own request.
- The teacher, and whoever approves their absences, can add or correct them until the absence ends, whatever its state and without reopening the approval.
- The guard teachers read the text of the group and module they cover (or the one for all the groups) on the guard duty board's absences table, in the roll-call of the class they cover, and in the message they get when they are sent to a class. They never see the type of absence nor its reason.

# Internal changes:

## Classwork by group (model and access):
- New model `ems.absence_classwork`: only written texts are stored, one per absence, group and module; nobody but the technical administrator has direct rights on it, and the server refuses a group the absent teacher does not teach.

## Classwork on the guard duty board (cost and access):
- One access rule for the board, the roll-call and the row's tag; the board carries a flag per row and the text is asked for on the click.
- The number of queries does not depend on how many teachers are absent (test included): 29-35 ms of a 0.5-1.5 s load measured with every teacher absent the same day, 120,000 absences and 360,000 texts by group.
- The board drops a reply that is no longer the last one asked for (the same change as #1030, needed here too).
