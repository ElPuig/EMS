# Breaking changes

## Evaluation data model:
- `ems.grade_session` is renamed to `ems.grade_subject` (a subject's part of a group's evaluation) and its wizards to `ems.grade_evaluation_*`; the migration keeps every grade, message and task. Any branch or script using the old names must be updated.

# What's new

## One evaluation entry for everyone:
- "Planning and Grading > Grades > Evaluation" replaces the two former entries: a list with one line per group and evaluation, with search, filters (state, own groups, ready for the board) and grouping.
- A "Ready for the board" column says whether every subject has its grades and analysis, and on hover which ones to check.
- While an evaluation is open, teachers move through their own subjects; tutors, and everybody from the board on, see the group's students one by one.
- Each evaluation has its own address and survives a page reload.

## One screen for the whole evaluation:
- The same header in every view: the way back, the board's steps, the evaluation's progress and the minute.
- The board's whole group step opens inside the same screen.
- A conversation per evaluation, where the teaching team can write; only mentioned people are emailed.

## The board minute follows the evaluation:
- Moving groups to the board asks each board's date and room, and the call is sent on its own.
- The approved minute's email lists what changed after its draft.

# Changes

## Grades save on their own:
- No "Apply changes" button: the grids save a moment after each change and when leaving. The evaluation analysis is offered on leaving a subject.

## A group's board shows its own students:
- Students tutored by another group are marked in the grading grid; their own group's board discusses them, also when that group has no subjects of its own.
- Their tutor keeps seeing, read only, the modules already closed in the other group, and the board counts them as students to see.
- Orientative outcomes are ticked from a menu on each subject's row.

# Fixes

## The board minute is no longer moved by hand:
- It could be approved while grades were still being corrected, sending an early minute. The call, the meeting, the approval and the deletion now follow the evaluation (the administrator aside, with a warning).

## Grading screen layout:
- The session form uses the whole width and the comments column takes the free space.

# Internal changes

## Evaluation model:
- New `ems.grade_evaluation` (a group's evaluation of one round), with its subjects and board minute hanging from it, kept in step by the system and created for existing data by a migration.
