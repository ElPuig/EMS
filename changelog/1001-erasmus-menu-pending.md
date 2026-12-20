# What's new

## Erasmus+ "Pending" screen (what each person has to do now):

- New first entry of the Erasmus+ app, with the V13 prototype's look: one highlighted task ("Ara toca") with a single button, then "Per fer" (one's own tasks, overdue dates in red) and "En espera" (who must act: Secretariat, Direction, Head of Studies, Erasmus+ team, participant), five rows each and "Mostra'n més".
- Built from the native tasks (mail.activity) of the Erasmus+ records and the call's path (#1000) when the screen opens: an abstract model, no table of copied tasks. The Erasmus+ team reads everyone's tasks; other roles see their own queue.
- Postpone a task with a later date and a reason (kept in the record's history): it waits in "En espera" and comes back on that date; "Recupera" brings it back before. Two new fields on mail.activity (ems_postponed_until, ems_postponed_reason), left empty by every other app.
- An evaluator whose interview has not started yet sees it under "Properament" with its date, shown only when there is nothing else to do.
- For the team, folded at the bottom: "Revisió conjunta" (the individual mobilities' documents not valid yet, by type, with one reminder to the whole batch) and "Activitat recent" (one readable line each: what was done, on which record, who and when).
- One row per record and task, even when the call's path gives each team member a copy: for a team member, a team's task is in "Per fer" (never "En espera"), and "En espera" only lists what another person or role must do. Postponing a team's task postpones it for the whole team.
- Task names without their "Erasmus+:" prefix inside "Pending" (rows, and in "Activitat recent" both the tasks done and the postpone/bring-back notes), since everything there is Erasmus+; the stored names, which the daily summary and "My activities" show, are unchanged.
- "Activitat recent" leaves out the tasks the call's path closes on its own when it syncs its steps; only what a person finished shows.
- Only tasks on records the user can open, and "Continua" opens the form of the user's own menu (one's own staff application or mobility, and a staff call read as a teacher, open in the "My participation" forms; the team's form ended in an access error for a teacher).
- Imperative button labels as in the V13 prototype ("Continua", "Mostra'n més"/"Mostra'n menys"), with source strings of the screen's own so Odoo's native translations of "Continue"/"Show more" no longer take over.

# Changes

## Erasmus+ menu cut from 26 entries to about 13:

- Pending, Calls, Mobilities, Projects, Quality and Configuration for the coordination; the call's applications, ranking, resolutions, claims and offers are opened from the call's buttons; "Pending validation" became part of "Pending".
- "Financial management" is gone: its three lists stay only for the Secretary under "Payments" (every project's payments and expenses); the team and the Director read them in each project's tabs.
- "My participation" only for teachers; "Configuration" only for the coordination.

# Internal changes

## Call path's current step reused:

- ems.erasmus.steps.mixin._ems_current_steps() returns each record's resolved steps and current one, read by the path's form and by "Pending" (no duplicated logic).
- User manuals (ca/es/en): "Pendent" for the Erasmus+ team, and for teachers, the Secretary and the management; the Erasmus+ index's menu table brought up to date with the shorter menu.
