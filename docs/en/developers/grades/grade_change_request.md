# Grade change requests (`ems.grade_change_request`)

Issue #1051. Once an evaluation is **ready to publish** or **published**, neither the teacher nor the tutor can change a grade. If they
find a mistake, they ask the Head of Studies (or the Deputy Head of Studies) from the evaluation screen; accepting the request writes
the grades asked, without opening the evaluation again. A [grade claim](grade_claim.md) is something else: the student files it, it has
three instances and it shows in the portal.

```mermaid
stateDiagram-v2
    [*] --> pending: teacher or tutor asks
    pending --> accepted: Head of Studies accepts (grades written)
    pending --> denied: Head of Studies denies (reason)
    pending --> withdrawn: whoever asked withdraws it
```

```mermaid
erDiagram
    GRADE_SUBJECT ||--o{ GRADE_CHANGE_REQUEST : "grade_subject_id"
    STUDENT ||--o{ GRADE_CHANGE_REQUEST : "student_id"
    GRADE_CHANGE_REQUEST ||--|{ GRADE_CHANGE_REQUEST_LINE : "line_ids"
    GRADE_OUTCOME_LINE ||--o{ GRADE_CHANGE_REQUEST_LINE : "outcome_line_id"
```

A request is about one student in one subject and holds one line per learning outcome: the grade when it was requested (`old_grade`,
text, empty when not graded; `old_grade_text` shows it), the grade now (`current_grade`, computed) and the one asked (`new_score`). `has_changed` warns the Head of
Studies when the grade is no longer the one the requester saw.

## Who asks, and for what

`_ems_user_subject_lines_domain()` is the single rule; the evaluation screen, the box and the server check use it:

- The teachers of the subject, and whoever acts as the student's tutor (`tutor_scope_user_ids`), for any subject of that student.
- Only in the states where they cannot change the grade themselves (`_ems_user_request_states()`): the Head of Studies only once
  published, an administrator never. Never in a final evaluation.
- Not for a convalidated subject, nor one whose convalidation is requested. `_ems_requestable_lines()` also leaves out an outcome passed in an earlier evaluation (`is_locked`), a
  loss of continuous assessment carried over, one with another pending request, and one with an unanswered claim (every outcome when the
  final grade is the one claimed). The company stay's grade has its own circuit.

`_ems_file()` creates the request and checks all of it again, whatever the box sent. The box is `ems.grade_change_request.wizard`,
opened from the evaluation screen's Actions (`can_request_change` in `get_evaluation_view()`), with the student on screen filled in. It
picks a subject and not a session: a tutor cannot read the session of a subject taken with another group. For the same reason its rows read
the grade in sudo, so they only show the grades the user may ask about (anyone could put another one in a row of their own), and each box is
only readable by whoever opened it.

Odoo's own Approvals app is Enterprise only, and OCA's `base_tier_validation` validates a record its author can already write: here whoever
asks cannot write the grade and the approval is what writes it, so the circuit is a small model of its own.

## Who decides

`_ems_user_mediates()`: the Head of Studies or Deputy in the tutor's chain, the Director when they hold that role, and an administrator.
Not the department chiefs. Same rule as the last instance of a claim, shared in `ems.grade_decision_mixin`, together with the
environment that writes a closed grade (`_ems_correcting()`: sudo **and** the flag) and the email to the student.

The evaluation cannot be finalised with pending requests (`ems.grade_subject._ems_check_state_change`), so none is left unanswered.

## Who is told

| Event | Who | How |
|---|---|---|
| Requested | Heads of Studies above the tutor | Quiet task (`mail_activity_grade_change_request_answer`), in their daily summary |
| Requested by the tutor | The subject's teachers | Daily summary |
| Accepted or denied | Requester, the subject's teachers, the tutor | Daily summary |
| Accepted, evaluation published | The student, and the family while a minor | Email without the grade (`ems.email_template_grade_changed`) |

The evaluation's conversation keeps who asked, who accepted, the reason and each grade before and after. An approved minute is not
modified.

## Access

| Role | Read | Create / write / delete |
|---|---|---|
| Teacher | Their subjects' and their tutoring chain's | Only through the methods |
| Head of Studies, Deputy | Their chain's | Only through the methods |
| Administrator | All | Only through the methods |

## Cost

Measured on the dev database (cold, 4,149 subject lines): knowing whether the action is offered takes 8 ms of the 45-55 ms the
evaluation screen needs, with one search whatever the size of the group. The list of 80 requests takes 100-190 ms (67 queries, 200
synthetic requests), and filling in the box for a student and subject, about 55 ms (30 queries).
