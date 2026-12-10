# What's new

## One evaluation entry for everyone:
- "Planning and Grading > Grades > Evaluation" replaces the two former entries: a list with one line per group and evaluation, with search, filters (state, own groups, ready for the board) and grouping.
- While an evaluation is open, teachers move through their own subjects one by one; tutors, and everybody from the board on, see the students one by one.
- From the board on, the group's teachers read the whole board of the group, read only.

# Changes

## A group's board shows its own students:
- Students tutored by another group are marked in the grading grid, with a note saying that their own group's board discusses them.
- A tutorship group without evaluation sessions of its own still has its line in the list.

## Pending grades are applied on leaving the evaluation:
- Leaving the students' view (the list, another tab or another menu) saves what is pending instead of asking.

## The approved board minute says what changed after its draft:
- Grades, decisions and comments changed once the draft was sent are listed in the approved minute's email.

## The board is a single screen:
- From the board stage on there is no "By subject" tab: back, the board's steps and the students share one bar.
- Orientative outcomes are ticked from a menu on each subject's row.

## Grades save on their own:
- No "Apply changes" button: the grids save a moment after each change and when leaving. The evaluation analysis is offered on leaving a subject.

## One header for the students and the whole group:
- The board's whole group step opens inside the same screen, under the same bar.

## A conversation per evaluation:
- The evaluation screen has a chatter where the group's teaching team can write; only mentioned people are emailed.

## Repeaters are discussed at their own group's board:
- Their tutor keeps seeing, read only, the modules already closed in the group they take them with.
- The board's "students seen" count includes students who only take another group's modules.

# Fixes

## The board minute is no longer approved before the grades are published:
- Whoever could approve it (the group's tutor and their chain) could do it while grades were still being corrected, sending an early minute. Now only the administrator can, with a warning.

## The board minute follows the evaluation:
- Moving groups to the board asks each board's date and room, and the call is sent on its own.
- The call, the meeting and the approval can no longer be done by hand (the administrator aside).

## Grading screen layout:
- The session form uses the whole width and the comments column takes the free space.
- The evaluation list columns line up and show the state colours again.

# Internal changes

## Evaluation data model:
- New model `ems.grade_evaluation` (a group's evaluation of one round), with its subjects and board minute hanging from it, created for the existing data by a migration.
- `ems.grade_session` is renamed to `ems.grade_subject` (a subject's part of a group's evaluation) and its wizards to `ems.grade_evaluation_*`, with a migration that keeps every grade, message and task.

