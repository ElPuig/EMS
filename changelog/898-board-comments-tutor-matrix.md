# What's new

## Board comments in the tutors' evaluation view:

- Under each student's grid, "Evaluation for tutors" now shows the student's two comments of the evaluation board minute: the teaching team's (internal, stays in the minute) and the tutor's comment for the family (shown in the portal and the grades' PDF once the grades are published).
- They are the minute's own fields (`ems.minute.board.student.comments`/`family_comment`), not a copy: the view and the minute's form always show the same text.
- Same rights as in the minute: whoever writes it until it is approved; the comment for the family is read-only while the evaluation is ready to publish; whoever only reads the minute sees both read-only. Before the evaluation reaches the board the view says where the comments will appear.
- Typed comments are buffered with the grades and saved in the same "Apply changes" request (`apply_grade_changes(board_vals=...)`); a comment changed meanwhile in the minute is reported as a conflict, like the grades (issue #917).

# Changes

## Tutors' evaluation view: one vertical scroll and readable teachers' comments:

- The whole view (pager, grid and board comments) scrolls vertically as one; only the toolbar with "Apply changes" stays pinned. The grid keeps its own horizontal scroll for many RAs.
- The teachers' comment column takes the rest of the row's width; the text wraps inside the row's height, shrinking its font when long, shows whole in a tooltip on hover, and is typed on click (Enter/arrows move to the next row's comment).
- The subject column starts as wide as the group's longest subject name (up to half the window; a width set by hand is kept), so module titles are no longer cut.
- Fixed an always-present "Override" column slot that squeezed the comments into 50 px and left an empty column at the right for tutors who cannot override.
