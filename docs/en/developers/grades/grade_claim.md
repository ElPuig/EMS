# Grade claims (`ems.grade_claim`)

Issue #879, circuit reworked in issue #1041. A circuit **before** the official claim: a student (or their family) claims a published
grade from the portal and it goes through up to three instances. The subject's teachers in the group answer first; if they deny it, the
student can take it to their tutor, who **never changes a grade**: they review it and either ask the teacher to review it again (with a
message) or deny it; the teacher then accepts or denies for good. After a final denial, the student can take it to the Head of
Studies, who **can set any grade** after talking to the teacher. A claim is about a grade that **does not match the calculation the
teacher shared** (a mark left out, something not taken into account), not a request for a higher grade: the portal says so above the
form, and the denial reasons answer in that sense.

```mermaid
stateDiagram-v2
    [*] --> teacher: filed from the portal
    teacher --> accepted: teacher accepts (corrected grade)
    teacher --> teacher_denied: teacher denies (reason)
    teacher --> deferred: Head of Studies defers (teacher on sick leave)
    teacher_denied --> tutor: student takes it to the tutor
    tutor --> teacher_return: tutor asks the teacher to review it again (message)
    tutor --> tutor_denied: tutor denies (reason)
    teacher_return --> accepted: teacher accepts
    teacher_return --> teacher_denied_final: teacher denies (reason)
    teacher_return --> deferred: Head of Studies defers
    teacher_denied_final --> head: student takes it to the Head of Studies
    tutor_denied --> head: student takes it to the Head of Studies
    head --> accepted: Head of Studies sets the grade (after talking to the teacher)
    head --> denied: Head of Studies denies (reason)
    deferred --> teacher: the next evaluation of the group and subject is created
```

Every "student takes it further" step has a deadline (`escalation_deadline`): the end of the claims period, or the last second of the
second school day after the denial being taken further, when that is later.

Two things are the studies management's, not the department chiefs' (developer, 2026-12-18): the third instance, and answering or
deferring for a teacher who is on sick leave. Both are the Head of Studies above the tutor (`ems.group_head_of_studies` +
`user_acts_as_tutor`, so the Deputy Head of Studies too) and an administrator.

## Model

| Field | Meaning |
|---|---|
| `session_id`, `student_id` | The published session and the student. `group_id`, `subject_id`, `round` are stored related fields for the list and its filters. |
| `kind` | `outcome` (a learning outcome's grade, `outcome_line_id`) or `final` (the subject's final grade, `subject_line_id`). |
| `claim_key` | `<session>-<student>-<outcome id or "final">`, unique: one claim per grade and round. |
| `claimed_score` | The grade when it was filed. |
| `reason` | What does not match (the student's text). |
| `state` | `teacher`, `teacher_denied`, `tutor`, `teacher_return`, `teacher_denied_final`, `tutor_denied`, `head`, `accepted`, `denied`, `deferred`. Pending (a task, they hold up finalising the session): `teacher`, `tutor`, `teacher_return`, `head` (`PENDING_STATES`). |
| `teacher_*`, `tutor_*`, `review_*`, `head_*` | Each instance's answer: who, when, the denial reason (`ems.grade_claim.denial_reason`) and details (`review_*` is the teacher's answer after the tutor's request; the tutor's message is `review_message`). `head_*` adds `head_talked_teacher` and `head_talk_note`. |
| `escalation_*`, `head_escalation_*` | The student's text when taking it to the tutor / the Head of Studies. |
| `escalation_deadline` | Datetime, computed from the state: the answer date of the denial that can be taken further (`ESCALATION_BASE`), through `resource.calendar.leaves._ems_nth_school_days` (one holiday search for every claim read). |
| `new_score` | The corrected grade of an accepted claim. |
| `target_session_id`, `deferred_*` | A deferred claim, reactivated into the next evaluation's session, which is where it is answered. |
| `can_answer`, `can_defer`, `can_mark_provisional`, `provisional_marked` | Non-stored, per user: they drive the form's Actions entries. |
| `grade_is_provisional`, `teacher_unavailable` | Non-stored: whether the claimed grade is orientative, and whether nobody can answer for the session's teachers today. |
| `answerer_unavailable` | Non-stored and searchable (the list's "Waiting for someone on sick leave" filter): the pending instance waits for the session's teachers (`teacher`, `teacher_return`) or for the student's tutor (`tutor`) and nobody can answer for them today (issue #1038). Never true in `head`. |

`ems.grade_claim.denial_reason` inherits `ems.reason.catalog` (sequence, active) and adds
`requires_details` ("Others" asks for a text), as the student walkout's rejection reasons. Seeded in
`data/main/ems.grade_claim.denial_reason.xml` with `noupdate`: the Head of Studies edits and reorders
them in **Evaluations > Evaluation management > Claim denial reasons**.

## Filing (portal)

`ems.grade_claim._ems_claimable_items(student, partner)` lists what can be claimed now: published
sessions of the student's current evaluation (`res.partner._ems_portal_current_round()`: the latest
round with a published or final session; the earlier ones are history, developer 2026-11-30) inside
their claims period (a moment: now, `fields.Datetime.now()`, between `claim_date_from` and `claim_date_to`, both included), every outcome with a new grade in that round
(`ems.grade_outcome_line._ems_unchanged_from_earlier_round()` leaves out one carried over with the
grade of the latest earlier round, passed or not: it was claimable there; graded again with another
score it is new; developer, 2026-11-30), the final grade once every outcome is evaluated
(`has_final`) unless it is the earlier round's same one, convalidated subjects (or with the convalidation requested) aside and nothing already claimed. Three searches in
all (subject lines, existing claims, outcome lines indexed by session). Who may file is `res.partner._ems_can_file_grade_claims_for`: the student himself, minor or not (unlike
convalidations and certificates, `_ems_can_file_requests_for`, where a minor never files himself;
developer, 2026-12-18), plus that rule for his family: the family of a minor, and the family of an adult who authorized sharing.

`ems_file_from_portal()` and `ems_escalate_from_portal()` re-check everything server-side (the destination is decided by the state:
`ESCALATION_TARGET`; escalating too only in the current evaluation);
`controllers/portal_grades.py` only forwards the form (`/tutor` or `/jefatura`) and redirects with a code (`?claimed=1`,
`?error=claim`), never a message. The grade is shown with an asterisk when it is orientative (`grade_is_provisional`).

The page (`views/portal/portal_grades.xml`) shows the **current evaluation** apart, in a card with its
grades table, the claim form and its claims (the only ones that can still go to the tutor), and below
it **Previous evaluations**, each with its table and the claims of that round, read-only
(`ems.portal_grade_claims_table`, `current` flag). The round's table is `ems.student_grades_round`,
shared with the non-official PDF (`ems.report_student_grades`), which prints every round on its own page with its claims (the same read-only table). Both read the claims with `res.partner._ems_portal_grade_claims()`.

## Answering (backend)

**Evaluations > Grade claims** (pending by default, plus a **Deferred** filter). The form's Actions dropdown offers **Accept**,
**Ask the teacher to review it again** (the tutor's), **Deny**, **Defer to the next evaluation**, **Mark the grade as orientative**
and **Remove the orientative mark**. The first three open `ems.grade_claim.answer_wizard` (the decision is fixed by the entry); the
methods `ems_accept()`/`ems_deny()`/`ems_request_review()` check `_ems_check_can_answer()` (the claim pending, and the user answers it).

| State | Who answers | What |
|---|---|---|
| `teacher`, `teacher_return` | The teachers of the subject in the group (`teaching_user_ids`: the session's teacher, co-teachers and their substitutes). The Head of Studies above the tutor too, **only while the teacher is unavailable**. | Accept with a corrected grade, or deny (the `teacher` one leaves `teacher_denied`, the `teacher_return` one `teacher_denied_final`). |
| `tutor` | The student's tutor (`user_acts_as_tutor(student.tutor_id)`, so their chiefs too). The Heads of Studies get the task too **while the tutor is unavailable** (see `answerer_unavailable`). | Deny (`tutor_denied`) or ask the teacher to review it again (`teacher_return`, with `review_message`). `ems_accept()` refuses: the tutor does not change grades. |
| `head` | The Head of Studies in the tutor's chain, administrator. | Accept with **any** grade: needs `head_talk_note` and either `head_talked_teacher` or an unavailable teacher; the session's teachers get a notice in their daily summary (`ems.info_notice`). Or deny. |

An administrator answers every state.

Accepting writes the grade in sudo with the context flag `ems_grade_claim_apply`, which the outcome and
subject lines' `write()` only honour **in sudo** (a flag any RPC can send is not enough): an outcome's
grade (no longer provisional), or for a final-grade claim the internal grade overridden (the centre's
part). Nothing else of the session opens.

What it shares with the [grade change requests](grade_change_request.md) (who the Head of Studies is, writing the closed grade, emailing
the student) is in `ems.grade_decision_mixin`.

A session cannot be finalised while it has unanswered claims (`ems.grade_subject._ems_check_state_change`): those of its own and the
ones reactivated into it. A deferred claim does not hold it up.

## One student's grade orientative, and deferring (issue #1041)

When an evaluation closes the grades go to the official records and the minutes are signed: nothing changes afterwards. A grade left
**orientative** ("in progress" there) can be corrected in the next evaluation, so a claim that cannot be answered now is deferred, not
left to block the evaluation.

- `ems.grade_outcome_line.is_provisional_student` (+ `provisional_student_note`): the grade is orientative for this student whatever its
  column says. `is_provisional` stays the result of `_ems_apply_column_mark()`: the column is ticked **or** this flag, in a session that allows
  orientative grades, scored, not locked, no PDAC. The client can never send it: `create()`/`write()` drop it unless the context carries
  `STUDENT_MARK_FLAG` with `SERVER_FLAG` (`models/shared/server_flag.py`), which only server code puts there (a claim's actions,
  `fill_students()` carrying it over). `_ems_carried_grades()` returns `(score, column provisional, PDAC, student mark)`.
- **Mark / Remove the orientative mark** (`action_mark_provisional`): whoever can answer the claim, while it is pending and the session
  allows orientative grades; marks the claim's outcome line, or every scored line of the student for a final-grade claim.
- `teacher_unavailable`: every teacher of the session is on a **validated** sick leave (`ems.leave_type_sick_leave`) covering today in the
  company's timezone and has no active substitute (`hr.employee._ems_substitutes`), or the session has no teacher. One `hr.leave` search for
  every claim read (`_ems_unavailable_session_ids()`).
- **Defer to the next evaluation** (`action_defer`, `can_defer`): only the Head of Studies above the tutor or an administrator, only for a
  `teacher`/`teacher_return` claim with `teacher_unavailable` in a session with `allow_provisional`. It marks the grade for the student, sets
  `deferred`, closes the task and emails the student (`ems.email_template_grade_claim_answered`, instance `deferred`). It is never done on its
  own: the form shows a warning and the entry. Without `allow_provisional` (the second sitting) the Head of Studies answers instead.
- **Reactivation**: `fill_students()` calls `ems.grade_claim._ems_reactivate_deferred(session)`: the deferred claims of the same group and
  subject from an earlier round go back to `teacher` with `target_session_id` set. They are answered in that session while it is not
  final, and the correction is written in **its** line (the one the earlier grade was carried to); answering clears the student's mark.
- While the teacher (or, in the `tutor` instance, the tutor) is unavailable, the Heads of Studies above the tutor also get the answering task
  (the daily summary lists it). Unavailable means a **validated** sick leave covering today and no active substitute
  (`_ems_unavailable_employees()`); `_ems_waiting_on_leave_ids()` applies it to a set of claims with one `hr.leave` search.
- **The task follows the leaves (issue #1038).** The task is created when the claim is filed or changes instance, so a leave validated, started
  or ended later changes who answers without touching the claim. The scheduled action `EMS: Grade claims answering tasks`
  (`ems.grade_claim._cron_ems_sync_answer_tasks()`, hourly) compares, for every pending claim, the owners of its open task with
  `_ems_answer_users()` and syncs only the ones that differ, so a task keeps its due date. Cost: one search of the pending claims (tens
  at a time, only during a claims period), one `hr.leave` search, one substitution map and one activity read per hour; nothing is written when
  no leave changed. No hook on `hr.leave` on purpose: the absence model is touched by many features and an hour is soon enough for a summary.

## Notifications

- The teacher, then the tutor (or the teacher again, or the Head of Studies), get a quiet task (`ems.mail_activity_grade_claim_answer`, via
  `_ems_sync_user_tasks`), due the day the claim reaches them, so Odoo's activity counter in the top bar shows it at once; their daily
  summary tells them too. It is marked done when the instance is answered.
- The student, and whoever is kept informed about them (`_ems_informed_recipients`: the family while a minor), get an email when each
  instance denies or accepts it, and when it is deferred: `ems.email_template_grade_claim_answered`, card layout
  `ems.mail_layout_grades`, with the reason and, after a denial, until when it can be taken further.
- Asking the teacher to review it again emails nobody: it is between the tutor and the teacher.

## Access

| Role | Model access | Records |
|---|---|---|
| Teacher (and every role implying it) | read | Claims of their sessions (or the next evaluation's session a deferred claim waits for), and of the students of their tutorship chain (`tutor_scope_user_ids`). |
| Academic administrator | read | All. A claim is only filed, answered and resolved through its own actions. |
| Portal | none | Through the controller, in sudo, scoped to `get_portal_student()`. |

Denial reasons: teachers read them, the Head of Studies creates and edits them (archiving, not
deleting), the administrator has full access to them.

The answer wizard shows the claim with the user's own rights, not in `sudo`.

## Cost

Measured on the dev database (odoo shell): the claimable list of a student with 5 published subjects
takes 14 ms cold (3 ms warm); reading 10 claims with their deadlines, 2 ms.

Issue #1041: the list of 300 claims over 188 sessions (synthetic fixture on the dev database, rolled back, which has no claims of its own)
reads `teacher_unavailable`, `grade_is_provisional`, `state` and `can_defer` cold in 85 ms and 46 queries; `_ems_unavailable_session_ids()` alone
takes 38 ms and 18 queries (one `hr.leave` search, one substitution map). Deferral and reactivation are one search by group and subject when a
session is filled.
