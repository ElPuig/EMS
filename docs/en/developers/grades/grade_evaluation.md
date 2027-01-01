# Evaluations (`ems.grade_evaluation`)

A group's evaluation of one round. Its subjects and its board minute hang from it.

```mermaid
flowchart TD
    E["ems.grade_evaluation<br/>(group, round)"] --> S["ems.grade_subject<br/>one per subject"]
    E --> M["ems.minute<br/>the board's minute"]
    S --> SL["ems.grade_subject_line<br/>a student's grade in the subject"]
    S --> OL["ems.grade_outcome_line<br/>a student's grade in an outcome"]
```

## What it holds

What is common to every subject of the group (`MANAGED_FIELDS`, issue #964): `state`, `claim_date_from`, `claim_date_to` and `allow_provisional`. `ems.grade_subject` only reads them (related fields; `state` is stored, because the record rules and the grouped queries filter by it, and so is `evaluation_state` on the subject lines). Writing one of them on a subject is refused for everybody, the superuser included.

- **Who changes them:** the Head of Studies and the administrator, with ["Modify evaluation"](grade_subject.md). `write()` checks it, and that the state moves one step at a time (`_ems_check_state_change`); the superuser is not checked. Its group, round and `active` are EMS's own.
- **What follows a change of state:** `_ems_state_changed(before, new_state)`, extended by the analysis (its tasks and the check before the board and the finalisation), the [department's analysis](grade_department_analysis.md) and the [board minute](../quality/evaluation_board_minute.md).
- **A subject created late** starts in the state its group's evaluation is in.

## Who creates it

Nobody by hand. `ems.grade_subject.create()` gets or creates the evaluation of its group and round (`_ems_get_or_create`), and links it in `evaluation_id` (required). `_ems_sync(rounds)` creates and removes the rest:

- one per group with subjects in the round;
- one per group without subjects of its own whose tutored students are graded elsewhere (their board is still theirs). It starts in the state of what is furthest behind of theirs, and from then on moves on its own;
- `active` is off while every subject of it is archived;
- the current board minutes' `evaluation_id` is linked.

It runs when a subject is created, deleted, archived or changes group or round, when grade lines are created or deleted, when a student's tutorship group changes and when a board minute is created (the "Create grade sessions" wizard also schedules each board, issue #976). The course change removes the subjects and therefore the evaluations; the minutes stay and only lose the link.

A bulk creation of sessions (the "Create grade sessions" wizard) defers it with the `ems_defer_evaluation_sync` context, honoured only in sudo, and runs it once at the end.

### A group with no subjects of its own

It is moved like any other (issue #964): "Modify evaluation" dates its board and takes it there, it gets its minute, and its tutor starts and finishes the session. Its state says nothing about its students' grades, which are published by the evaluation of the group where each subject is taken. It cannot be deleted: it goes with those grades.

While its group is enrolled in subjects that "Create grade sessions" has not opened yet it is not in progress, so "Modify evaluation" leaves it out (`_ems_without_waiting`, except in the second sitting, where there may be nothing to open).

## Closing the 3rd evaluation

The 3rd evaluation (`CLOSING_ROUND`) is the last one of the first sitting. It is finalised with a definitive grade in every learning outcome of every student (0 if needed), so that each module's grade can be computed; only the work placement may stay pending (issue #936, `models/grades/grade_closing.py`).

```mermaid
flowchart TD
    A["Outcome line of a session of the 3rd evaluation"] --> E{"Student enrolled in the module<br/>with the session's group?"}
    E -- no --> OK["No gap"]
    E -- yes --> B{"Student convalidated,<br/>or convalidation requested?"}
    B -- yes --> OK
    B -- no --> C{"Graded?"}
    C -- no --> U["closing_gap = ungraded"]
    C -- yes --> D{"Orientative?"}
    D -- yes --> O["closing_gap = orientative"]
    D -- no --> OK
    U --> X["The evaluation cannot be finalised"]
    O --> X
```

- **The rule** is `ems.grade_outcome_line.closing_gap` (`ungraded`, `orientative` or empty), not stored: its search is one SQL query, since a student's subject line, which holds the convalidation, and their enrollment have no relation with their outcome lines. The readiness for the board reads it too. A centre grade set by hand (`is_overridden`) does not replace the outcomes.
- **The check** is in `_ems_check_state_change("final")`, for everybody but EMS's own code, so an RPC call meets it too and no context lifts it. Each evaluation checks its own sessions: a module a student takes with another group is closed with that group's evaluation.
- **Who left the module** keeps their rows when it happens from ready to publish on (before that [they are deleted](../contacts/enrollment.md#createunlink--keeping-two-side-systems-in-sync)), and those rows have no gap. What counts is an active enrollment for the session's own group: one through another group is graded in that group's session, and a repeater's with another group counts like any other.
- **A convalidation requested** does not stop it: its grades cannot be typed until it is resolved (issue #1091). If it is refused after the evaluation is finalised, an administrator types the grades; the [course transition](../settings/course_transition_wizard.md) lists what is left.
- **"Modify evaluation"** warns about it from the move to the board on (`closing_warning`), with the count per group (`_ems_closing_gap_lines()`, ten groups at most) and "Show the missing grades" (`action_show_closing_gaps()`): the native list of the lines (`action_grade_closing_gap`), grouped by group, whose rows open the session. Forbidding the orientative grades in the same step makes them definitive first, so only the missing ones are left to deal with.
- **The tutor is told when finishing the board** ([finishing](../quality/evaluation_board_minute.md)): a warning only, over the group's sessions and its own students' modules with other groups.
- **Once finalised** it stays so: `allow_provisional` is turned off and cannot be turned on, and a grade can be corrected by an administrator but not left empty. The official import reports an empty grade instead of writing it. Going back to published lifts both.
- **Deferring a claim** to the next evaluation is not possible in the 3rd ([grade_claim.md](grade_claim.md)), since it would leave the grade orientative: the Head of Studies answers it.

Measured in `odoo shell` on a synthetic 3rd evaluation of a whole centre (34 groups, 270 sessions, 23,698
outcome lines, 20,152 of them ungraded or orientative), rolled back, cold / warm:

| What | Time | Queries |
|---|---|---|
| Wizard warning, every group | 72 / 62 ms | 11 / 2 |
| Refused closing, every group | 81 / 72 ms | 14 / 5 |
| Missing grades list, by group | 95 / 93 ms | 2 / 1 |
| Missing grades list, a page of 80 | 114 / 89 ms | 21 / 1 |
| The tutor's warning when finishing, biggest group (1,614 gaps) | 48 / 24 ms | 47 / 19 |
| Closing the biggest group (1,818 lines) | 0.19 s | 149 |
| Closing the other 33 groups at once | 1.11 s | 1,429 |

The gaps are searched with one SQL query over the evaluation's lines and grouped by the database, so
the time grows in line with the grades (who is evaluated is worked out once per search, `MATERIALIZED`), and
the memory with the sessions that have a gap, not with the grades.

## Screens

- **List** (`views/planning_grading/grading/evaluation.xml`, menu "Planning and Grading > Evaluations > Evaluation list"): the one entry to the grades, grouped by round, with filters by state, own tutored groups and readiness for the board. The "Ready for the board" column (`board_readiness`, only while open) says whether every subject has its analysis and its grades (`_ems_with_board_grades`): one grade entered or changed in the 1st and 2nd rounds, every outcome of every non-convalidated student in the 3rd, none in the second sitting. The badge (`ems_readiness_badge`, green or red) shows on hover the subjects to check and why (`board_missing`).
- A row opens the evaluation screen (`action_open`, client action `ems.grade_evaluation`, address `/odoo/evaluations/<evaluation>/evaluation`; the view and student are kept in the tab's session storage across a reload), described in [grade_subject.md](grade_subject.md). `get_evaluation_view(group, round)` says what it shows to the user.

Whoever can no longer change a grade asks for it from the Actions dropdown: see [grade change requests](grade_change_request.md).

## Access

Read only for everybody but the academic administrator and the Head of Studies, who only change what it holds. The record rules mirror the subjects' ones:

| Role | Evaluations seen |
|------|------------------|
| Administrator, Head of Studies, student data reader, secretariat | All |
| Teacher | Those with a subject of theirs |
| Tutor and the chain above | Those of the groups they tutor |
| The group's teachers | Those of the group from the board on |

### Modify evaluation from the list

The list's "Actions" offers "Modify evaluation" to the Head of Studies and the administrator (`action_grade_evaluation_modify_selected` -> `action_modify_selected()`, which checks it again). It opens the [wizard](grade_subject.md) "By group" with the groups of the selected rows; a reinforcement group's row stands for its main groups. The wizard only changes each group's evaluation in progress (`_target_evaluations()`), so selecting a row of any other one is refused.

## Conversation

The evaluation is a `mail.thread` (`_mail_post_access = "read"`): its chatter is always on the evaluation screen, whatever the view: beside it on a wide screen (from 1534 px), below it otherwise. Nobody follows it, so a message emails only whoever is mentioned. Its state changes are tracked, and what changed after the board's draft is noted when the approved minute is sent. It lasts as long as the evaluation: the course change removes both.

