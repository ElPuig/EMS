# What's new:

## Erasmus+ "Home", the team's panel (issue #1056):

- "Pending" is now "Home" ("Inici"). For the Erasmus+ team, one row per process under way (staff, students, groups) with its six blocks, what comes next, its date and whose turn it is. Only the most urgent one has the main button, "Carry on".
- After a call its row shows its individual mobilities, with how many are at each block, until they end. The group mobilities are one row that unfolds and stays as it was left; the most urgent group comes out of it, and a late one is named without unfolding.
- The rest of the tasks, what waits for others, the joint review and the recent activity are folded at the end, only when there is something in them. Whoever is not in the team keeps their task list.
- Only real dates are shown: a step or a task without a deadline has none, and goes after the ones with one. The EU Survey task has its own deadline.
- Inside "Groups", the ones that are the reader's turn go first.

## Erasmus+ calls, projects and mobilities as cards (issue #1056):

- Calls, projects, individual and group mobilities and the screens of "My participation" open as cards, all alike: name, context, what comes next and its date, and the path as a thin bar. The finished ones are folded at the end. The list is still there, with its totals and batch actions.
- Projects also show the support left and the money in the account.

# Changes:

## Erasmus+ long lists (issue #1056):

- One style for all of them (taller rows, the module's colours, the state as a label) and fewer columns at first sight: the hidden ones are in the column picker.

# Fixes:

## A postponed Erasmus+ step came back within the hour (issue #1056):

- The hourly update of the paths put the step's own date back on a postponed task, for whoever postponed it and the rest of the team. It now waits until the day chosen.

# Internal changes:

## Erasmus+ cards and "Home" (issue #1056):

- `steps_card_html` and `card_group` on the steps mixin; `ems_step_key` and `ems_undated` on `mail.activity`.
- Migration `18.0.0.58.4`: writes the step on the existing tasks, takes the invented date off the ones without a deadline and drops the old translations of the renamed texts.
- `mail.activity.mixin.activity_schedule` marks an Erasmus+ task scheduled without a deadline (`ems_undated`).
- The file viewer's tour waits for the file to be on screen: it closed the viewer before the browser asked for it.

# Related with

- Closes #1056
