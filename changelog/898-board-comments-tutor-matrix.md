# What's new

## The student's board line in the tutors' evaluation view:

- Under each student's grid, "Evaluation for tutors" now shows a "Data for the evaluation board minute" block with the student's line of the minute, in three boxes: a summary of the round's outcomes (evaluated, passed and the rate), with "Has a job", the board's decision and "Drops out" on a line below it (the last two only in the rounds that have them, with the round's options), and the two comments: the teaching team's (internal, stays in the minute) and the tutor's comment for the family (shown in the portal and the grades' PDF once the grades are published).
- They are the minute's own fields (`ems.minute.board.student`), not a copy: the view and the minute's form always show the same values.
- Same rights as in the minute: whoever writes it until it is approved; the comment for the family is read-only while the evaluation is ready to publish; whoever only reads the minute sees everything read-only. Before the evaluation reaches the board the view says what will appear there.
- What the tutor types is buffered with the grades and saved in the same "Apply changes" request (`apply_grade_changes(board_vals=...)`); a value changed meanwhile in the minute is reported as a conflict, like the grades (issue #917).

# Changes

## Tutors' evaluation view: one vertical scroll and readable teachers' comments:

- The whole view (pager, grid and board comments) scrolls vertically as one; only the toolbar with "Apply changes" stays pinned. The grid keeps its own horizontal scroll for many RAs.
- The teachers' comment column takes the rest of the row's width; the text wraps inside the row's height, shrinking its font when long, shows whole in a tooltip on hover, and is typed on click (Enter/arrows move to the next row's comment).
- The subject column starts as wide as the group's longest subject name (up to half the window; a width set by hand is kept), so module titles are no longer cut.
- Fixed an always-present "Override" column slot that squeezed the comments into 50 px and left an empty column at the right for tutors who cannot override.

## Evaluation board minute: outcome counts follow the grades, "Has a job" made explicit:

- Grades applied from any grade grid now update the outcomes evaluated/passed of those students in the round's board minutes not yet approved (only the counts: the decision is still proposed again only by "Update the outcomes from the grades", which replaces the tutor's choice). That button now checks write access explicitly.
- "Works" is now "Has a job" (a job outside the studies, not how the student works in class), in the minute, its PDF and its statistics ("Students with a job").

# Fixes

## Minute PDF header overlapping the body from page 2 on:

- The minutes' paper format had a 42 mm top margin, but the letterhead (logo, address and tax id) ends about 48 mm down, so from page 2 on the first table ran over the tax id. The margin is now 52 mm on every page.
