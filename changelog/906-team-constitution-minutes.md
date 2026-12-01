# Fixes

## Improvement team minutes can be filled in and approved:

- The constitution minute of an improvement team could not be approved: its required "Constitució de l'equip" section was checked as a text nobody could write, and the Team block (members, objectives, team dates) only showed once it already had a row, so nothing could be added. The block now shows whenever the minute's type has those sections (also the objectives of the closing minute), the constitution counts as filled with at least one member, and the members and objectives are read-only once approved.
- The planned meeting calendar is written in its own text box and printed in the PDF, as are the team's start and end dates.
- The objectives' target column read "Objectiu"/"Objetivo", like the objective itself: it now reads "Meta". The teachers' manual explains the Team block, with a screenshot.

# Internal changes

## Minute blocks shown by the type's section kinds:

- `ems.minute.section_kinds` (all the kinds of the type's sections) replaces the evaluation board's own `board_kinds`; the form shows each block (team, evaluation board) by it.
- The minutes' documentation screenshots could no longer be generated (three test minutes reserved the same room at the same time); the two that show no room no longer reserve one.
