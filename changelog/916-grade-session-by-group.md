# What's new

## Evaluation sessions by group:
- "Create grade sessions" and "Change grade session state" can now target one or several groups, mixing levels and studies, besides whole levels or studies, so evaluations can be opened in batches on different days.

# Changes

## Proposal before creating evaluation sessions:
- The creation wizard shows one line per group before creating anything, with what each group already has and the evaluation proposed for it. The Head of Studies can change the evaluation of any group or mark it as "Don't create".
- A group has an evaluation or it does not: those that already have it are left out, nothing is added to them, and the groups created and left out are reported afterwards.
- Subjects taught to a group get their session even when nobody is enrolled in them.

## Claims period asked when publishing:
- Creating evaluation sessions no longer asks for the claims period. "Change grade session state" asks for it when publishing the grades, which is when the claims open.
- Grades can no longer be published with a claims period that has already ended.

## Evaluation state always changes for the whole group:
- "Change state" is no longer offered inside a subject's session nor on a list selection: the state is changed from "Change grade session state", by level, study or group, for every subject at once.

## One evaluation in progress per group:
- A group's next evaluation cannot be created until the previous one is finalised.
- "Change grade session state" no longer asks for the evaluation: it takes the one in progress of each group and lists what will change before applying.

# Fixes

## Session list after the grade wizards:
- After creating sessions or changing their state, the screen the wizard was opened from is reloaded as it was (filters and grouping kept), with a notice of what was done, instead of opening another list.

## Creating sessions with an archived one in the selection:
- An archived grade session no longer makes the whole creation fail; it is skipped like any other existing one.

## Publication warning lists only what is about to be published:
- The warning about subjects with no outcome graded no longer includes sessions already published that the change leaves as they are.
