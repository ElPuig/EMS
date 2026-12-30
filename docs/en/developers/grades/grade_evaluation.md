# Evaluations (`ems.grade_evaluation`)

A group's evaluation of one round. Its subjects and its board minute hang from it.

```mermaid
flowchart TD
    E["ems.grade_evaluation<br/>(group, round)"] --> S["ems.grade_subject<br/>one per subject"]
    E --> M["ems.minute<br/>the board's minute"]
    S --> SL["ems.grade_subject_line<br/>a student's grade in the subject"]
    S --> OL["ems.grade_outcome_line<br/>a student's grade in an outcome"]
```

## Who writes it

Nobody by hand. `_ems_sync(rounds)` creates, updates and removes the evaluations of those rounds:

- one per group with subjects in the round;
- one per group without subjects of its own whose tutored students are graded elsewhere (their board is still theirs);
- `state` is that of what is furthest behind;
- `ems.grade_subject.evaluation_id` and the current board minutes' `evaluation_id` are linked.

It runs when a subject is created, deleted or changes state, group or round, when grade lines are created or deleted, when a student's tutorship group changes and when a board minute is created (the "Create grade sessions" wizard also schedules each board, issue #976). The course change removes the subjects and therefore the evaluations; the minutes stay and only lose the link.

A bulk creation of sessions (the "Create grade sessions" wizard) defers it with the `ems_defer_evaluation_sync` context, honoured only in sudo, and runs it once at the end.

## Screens

- **List** (`views/planning_grading/grading/evaluation.xml`, menu "Planning and Grading > Evaluations > Evaluation list"): the one entry to the grades, grouped by round, with filters by state, own tutored groups and readiness for the board. The "Ready for the board" column (`board_readiness`, only while open) says whether every subject has its analysis and its grades (`_ems_with_board_grades`): one grade entered or changed in the 1st and 2nd rounds, every outcome of every non-convalidated student in the 3rd, none in the second sitting. The badge (`ems_readiness_badge`, green or red) shows on hover the subjects to check and why (`board_missing`).
- A row opens the evaluation screen (`action_open`, client action `ems.grade_evaluation`, address `/odoo/evaluations/<evaluation>/evaluation`; the view and student are kept in the tab's session storage across a reload), described in [grade_subject.md](grade_subject.md). `get_evaluation_view(group, round)` says what it shows to the user.

Whoever can no longer change a grade asks for it from the Actions dropdown: see [grade change requests](grade_change_request.md).

## Access

Read only for everybody but the academic administrator. The record rules mirror the subjects' ones:

| Role | Evaluations seen |
|------|------------------|
| Administrator, Head of Studies, student data reader, secretariat | All |
| Teacher | Those with a subject of theirs |
| Tutor and the chain above | Those of the groups they tutor |
| The group's teachers | Those of the group from the board on |

### Modify evaluation from the list

The list's "Actions" offers "Modify evaluation" to the Head of Studies and the administrator (`action_grade_evaluation_modify_selected` -> `action_modify_selected()`, which checks it again). It opens the [wizard](grade_subject.md) "By group" with the groups of the selected rows; a reinforcement group's row stands for its main groups. The wizard only changes each group's evaluation in progress (`_target_sessions()`), so selecting a row of any other one is refused. A group with no subjects of its own has nothing to change and is left out.

## Conversation

The evaluation is a `mail.thread` (`_mail_post_access = "read"`): its chatter is always on the evaluation screen, whatever the view: beside it on a wide screen (from 1534 px), below it otherwise. Nobody follows it, so a message emails only whoever is mentioned. Its state changes are tracked, and what changed after the board's draft is noted when the approved minute is sent. It lasts as long as the evaluation: the course change removes both.

