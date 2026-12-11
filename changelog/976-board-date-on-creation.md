# What's new:

## Evaluation boards are dated and called when the evaluation is created:
- "Create grade sessions" asks the date and time (required) and the room of each group's evaluation board, and emails the call to its teaching team right away. The board minute exists from then on, empty until the evaluation reaches the board.
- "Modify evaluation" shows the boards not started yet to move them (an updated call is sent), also for evaluations already open that have no date. Moving to the board only asks the date of the groups without one.
- A board minute's date and room are read only: they are changed from "Modify evaluation" (or by the administrator).
- Deleting an evaluation not used emails those already called that the meeting is cancelled and frees the room.

# Fixes:

## Changing only the room of an evaluation board sends its call again:
- Giving the same date with another room used to leave the minute and the call unchanged.

## The server refuses what the screens do not offer:
- A minute's state could be written by calling the server directly, and some guards of the evaluation boards were lifted by a context key any caller can send. The state now only moves through the form's actions, each from the same point as its button, and creating an evaluation from outside the screen asks for the board dates too.
- Duplicating a minute starts the copy as a draft.

# Related with:
- Closes #976
