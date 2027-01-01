# Fixes:

## Guard duty board, colours that pair each guard with their classes:
- With the centre's style on, a covered class, the tag of the guard who covers it and that guard's badge share their colour again, a different one for each guard. The corporate red is left for the classes nobody covers, and a partly covered class keeps its dotted border.
- The centre's style also hid other marks, seen again: the red dashed tag with the part of a class still missing; the dashed or dotted borders of what is only proposed, waiting for its notice, moved or not checked in; and, on the timetable, which guard is away. A class another teacher is already giving no longer has the red bar.
- Text on the eight colours reads well (4.5:1 contrast at least), struck-out lines and the PDF included.

# Internal changes:

## Guard duty board colours out of the style sheet's reach:
- The cover colours are custom properties defined once in the board's own stylesheet, with rules that win over a centre's sheet without `!important`, its own edited copy included.
- A browser test reads the colours really shown, with the centre's style on and off, and another compares the PDF's palette with the screen's.
