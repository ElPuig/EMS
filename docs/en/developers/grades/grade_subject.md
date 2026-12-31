# Technical Reference: `ems.grade_subject` / `ems.grade_subject_line` / `ems.grade_outcome_line`

## Overview

The core grading triad — one **`ems.grade_subject`** per (group, subject, round), holding
one **`ems.grade_subject_line`** per enrolled student (the subject grade) and one
**`ems.grade_outcome_line`** per (student, learning outcome) (the outcome-level score the
subject grade is computed from).

```mermaid
erDiagram
    ems_grade_subject ||--o{ ems_grade_subject_line : "grade_subject_line_ids"
    ems_grade_subject ||--o{ ems_grade_outcome_line : "grade_outcome_line_ids"
    ems_grade_subject }o--|| ems_group : group_id
    ems_grade_subject }o--|| ems_subject : subject_id
    ems_grade_subject }o--o| ems_planning : "planning_id (computed)"
```

**Module files:** `models/grades/grade_subject.py` (`EmsGradeSubject`),
`models/grades/grade_subject_line.py` (`EmsGradeSubjectLine`),
`models/grades/grade_outcome_line.py` (`EmsGradeOutcomeLine`).

**See also:** [`em_grading_wizard.md`](em_grading_wizard.md) (the work-placement grade entry
point, which writes into `grade_subject_line` after the normal rounds are closed) and
[`year_record.md`](year_record.md) (the archived history these sessions eventually feed) and
[`convalidation.md`](convalidation.md) (`grade_subject_line.is_convalidated` +
`convalidation_grade`: a convalidated subject is complete with the grade its convalidation was
resolved with, whatever its outcomes hold).

---

## `ems.grade_subject`: identity and access-control state machine

`_sql_constraints`: `UNIQUE(group_id, subject_id, round)` — the real guard against duplicate
sessions; `create()` catches the resulting `IntegrityError` and re-raises as a friendly
`ValidationError`.

```mermaid
flowchart TD
    A["state: open"] <-->|"write(): Head of Studies / admin, one step"| B["state: board"]
    B <-->|"write(): Head of Studies / admin, one step"| R["state: ready (to publish)"]
    R <-->|"write(): Head of Studies / admin, one step"| P["state: published"]
    P <-->|"write(): Head of Studies / admin, one step"| C["state: final"]
    A -. can_edit .-> D["the subject's teachers"]
    B -. can_edit .-> E["the group's tutor scope,\nor an admin"]
    R -. can_edit .-> H["the Head of Studies (Deputy, Director)\nor an admin"]
    A -. can_edit .-> H
    B -. can_edit .-> H
    P -. can_edit .-> F["only an admin"]
    C -. can_edit .-> F
```

`can_edit` (`store=False`, `@api.depends_context('uid')`) is the single source of truth both
`grade_subject_line`'s and `grade_outcome_line`'s own `write()` overrides check — the state
machine is enforced once here, not duplicated on each line model.
`planning_id`/`has_planning` are derived from `(group_id.study_id, subject_id, course_id)` —
the `course_id` term (issue #503) is always `self.env.company.current_course_id`, since a live
grade session only ever exists for the course currently in progress; without it, once the same
study+subject has a planning for more than one course, the search could pick up a different
year's ponderations instead of the current one. A session with no matching
[`ems.planning`](../planning/planning.md) still works (falls back to the subject's own
`outcome_ids` and a 100%-internal/0%-external split), just without ponderations tailored per
outcome.

### `fill_students` / `_ems_add_students_lines`: cross-round carry-over

```mermaid
flowchart TD
    A["fill_students()\n(onchange in the form,\nor called explicitly)"] --> B["clear all lines,\nrebuild from ems.enrollment\nfor this group+subject"]
    B --> C["_ems_add_students_lines(students)\nevery enrolled student at once"]
    C --> D{"student already has\nlines in THIS session?"}
    D -- yes --> Z["no-op — idempotent,\nnever wipes existing grades"]
    D -- no --> E["outcomes = planning's outcomes,\nor the subject's own if no planning"]
    E --> F["for each outcome: search earlier-round\nlines for this student/group/subject\nthat are is_scored=True"]
    F --> G["keep only the MOST RECENT\nearlier round's score per outcome"]
    G --> H["new outcome line starts pre-filled\nwith that score (is_scored=True)\nif one was found, else blank"]
```

A carried-over score that was **definitively passed** (≥5, not provisional) becomes `is_locked`
(see below) — the student doesn't re-sit an outcome they already cleared. Any other carried-over
score (failed, or provisional) is not locked — editable, but starts from the previous attempt's
score rather than blank. The second sitting
(round `4`) is the exception: a failed outcome starts blank, so one the student does not sit stays
unscored, and a student who already passed the module with definitive grades is not added at all
(`_ems_students_passed_before`, issue #881); one with any provisional grade in it sits it.

`_ems_has_scored_grades(student, group, subject)` is the read-only check
[`ems.enrollment`](../contacts/enrollment.md) uses to block deleting the underlying
placement once evaluation has actually started (scored outcome, or an external grade) — see
that model's own doc for the calling side.

`apply_grade_changes(outcome_vals, subject_vals, provisional_outcomes)` batches the grade views'
buffered edits into one RPC (outcome lines first, so subject lines recompute from the fresh scores),
writing in one go the lines that receive the same values. The lines' `write()` overrides still
enforce locking and state; this is purely an efficiency wrapper. Measured on a synthetic fixture on
the dev database (a session of 297 outcome grades, saved by its teacher, `odoo shell`, 2026-11-30):
0.33 s / 47 queries when they share one value, 0.58 s / 107 queries with all eleven grades, against
3.9 s / 1,853 queries writing line by line.

---

## `ems.grade_subject_line`: internal / external / computed / final

```mermaid
flowchart TD
    A["internal_score\n(computed, but writable —\nis_overridden=True keeps a manual value)"] --> B{"is_overridden?"}
    B -- yes --> C["kept as manually set;\ninternal_is_scored/is_complete = True"]
    B -- no --> D["weighted average of this student's\nscored outcome lines, renormalized\nto their own ponderations, round half up"]
    D --> E["capped at 4 if any\nscored outcome failed (<5)"]
    F["external_score / external_is_scored"] -->|"set manually, or by\nthe EM grading wizard / import"| G["computed_score = _final_from_parts(\ninternal, external, planning ponderations)"]
    C --> G
    E --> G
    G --> H["capped at 4 if either weighted\npart (weight>0) is failed"]
    H --> I["final_score = computed_score\n(same value, kept as a separate\nstored field — see note below)"]
    I --> J["has_final = computed_is_scored\nAND internal_is_complete"]
```

`_final_from_parts()` is an `@api.model` **pure function** (no `self` state read) —
deliberately shared verbatim with `ems.student.year_record`'s archived-history equivalent
(`year_record.py`'s `subject.apply_external_grade`, see [`year_record.md`](year_record.md)),
so a live session and an already-archived record compute a final grade with the *exact* same
formula. Any future change to the weighting/capping rules must be made in both places, or
they will silently diverge.

`final_score` duplicates `computed_score`'s value rather than being a plain `related` alias —
the code's own comment explains why: a stored compute that only reads *another* stored
compute of the same model can flush stale when both are pending recomputation in the same
transaction (the dependency-triggered re-mark is suppressed while the field is protected), so
`final_score` is assigned directly inside `_compute_computed_score` instead.

`write()` enforces the session's `can_edit` state machine, with one documented exception: a
context flag (`ems_em_grading`) set only by [`ems.em_grading_wizard`](em_grading_wizard.md),
scoped to *only* `external_score`/`external_is_scored` — a work-placement grade legitimately
arrives after the rounds are closed, but every other field on the line stays protected
regardless of context.
The same kind of exception covers `is_convalidated`/`convalidation_grade`, through the
`ems_convalidation_sync` context set by [`ems.convalidation.line`](convalidation.md): a
convalidation is completed whenever its resolution arrives, which can be after the session is
finalised.

### What no client can write

`readonly` fields and stored computes are presentation only, so the server refuses the rest (only
sudo code passes):

| Model | Writable by a user | Refused |
|---|---|---|
| `ems.grade_outcome_line` | `score`, `is_scored`, `is_pdac` | everything else (student, outcome, session, ponderation, lock release) |
| `ems.grade_subject_line` | `external_score`, `external_is_scored`, `internal_score`, `is_overridden`, `notes` | everything else (final and computed grade, convalidation, student, session) |
| `ems.grade_subject` | see the state rules above | `planning_id`, `has_planning`, `evaluation_id`; `group_id`, `subject_id`, `round` and `teacher_id` to anybody but the academic administrator |

Nobody creates or deletes sessions, students' lines or outcome lines by hand, the administrator included
(ACL): the wizards, the enrolment and the course change do it in `sudo`.

A wizard of the grades is its user's own (`security/rules/grading_wizards.xml`, one own-records rule each). A new wizard of `models/grades/`
needs its rule there; `tests/test_grades_server_guards.py` fails without it.

Every context flag that lifts one of these rules (`ems_em_grading`, `ems_convalidation_sync`,
`ems_grade_import_bypass_lock`) is read with `server_flag()` (`models/shared/server_flag.py`):
only sudo code or the server's own flag value raises it.

---

## `ems.grade_outcome_line`: the cross-round lock

`is_locked` (`store=False`, recomputed on read — it depends on *other* grade sessions, not
just this record) is `True` when this exact (student, outcome) already scored ≥5 in an
**earlier round** of the same group+subject. A locked outcome's `write()` unconditionally
rejects any `score`/`is_scored` change — not even an admin can override it through the normal
UI — **except** when `ems_grade_import_bypass_lock` is set in context, which only
[`ems.grade_import_wizard`](grade_import_wizard.md) sets (the official exported grade is the
source of truth and may need to overwrite a locked line; see `is_lock_released`, which marks
that specific line so the padlock stops showing without touching the earlier round that
originally locked it).

---

## The evaluation: settings, reverting and provisional grades (issue #917)

An **evaluation** ([`ems.grade_evaluation`](grade_evaluation.md)) is the sessions of one group and
round. It holds the state, the claims period and `allow_provisional`; the sessions only read them
(issue #964). They are set from two wizards:

- **Create grade sessions**: `allow_provisional`, ticked by default.
- **Modify evaluation** (`ems.grade_evaluation_state_wizard`), on the evaluation in progress of each
  chosen group. Every setting defaults to "Don't change": the state (one step forwards or backwards,
  with a notice when going back), provisional grades, the claims period (when publishing, or to
  extend it while published) and **Delete this evaluation**.

**Forbidding provisional grades** turns those given into definitive ones
(`_ems_make_grades_definitive`), after a confirmation saying how many. They stay editable in that
evaluation.

**A passed outcome locks the next evaluations only when definitive.** A provisional one is carried over,
its column ticked in the new evaluation (if it allows provisional grades), and stays editable.

**Deleting an evaluation** is how one created by mistake is reverted: the previous one is then the one
in progress and can be taken back. Only while unused (`_ems_is_unused`): every session open; no
analysis, comment, work placement grade, overridden grade, provisional column, claim or filled board minute
(one only scheduled is cancelled with the evaluation, see [the board minute](../quality/evaluation_board_minute.md#creation-scheduled-then-filled-issue-976));
and every outcome grade the one carried over (`_ems_carried_grades`, what `fill_students` uses; one search for all the sessions).
Otherwise the wizard says why, group by group (`_ems_uses`).

## Co-teaching: who the session belongs to (issue #917)

A session still carries one `teacher_id` (a reference), but it belongs to **every teacher of its
subject in its group**: `teaching_teacher_ids` (`teacher_id` plus the active `ems.teaching` rows of
that group and subject) and `teaching_user_ids` (their `acting_user_ids`, substitutes included). Both
are non-stored, computed and searchable (`_ems_domain_of_teachers`), so there is nothing to keep in
sync. The "own data" record rules of the session, its lines and its grade claims, `can_edit` and who
answers a claim all use them. All of them have the same rights and share one analysis.
`teacher_names` (non-stored, `compute_sudo`) joins their names, sorted, for screens shown to people
who cannot read employees: the tutors' view writes it under each subject (issue #1014).

## Editing at the same time (issue #917)

Nothing somebody else wrote is overwritten without asking.

- **Grades** (session matrix and tutors' view; in the tutors' view also the student's line of the board
  minute, issue #898): the client sends, with the changes, what each changed
  cell held when the screen was loaded (`loaded`). If a cell now holds something else,
  `apply_grade_changes()` saves nothing and returns `{"conflicts": [...]}`;
  `static/src/js/backend/grade_apply.js` shows them and either overwrites or keeps what was typed on
  screen.
- **Analysis texts**: the form calls `ems_analysis_conflict(loaded, values)` before saving and refuses
  to save over a text changed meanwhile, showing the other one.

Odoo has no optimistic locking of its own for records or one2many cells, hence these two checks.

## Evaluation analysis (issue #917)

`models/grades/grade_analysis.py`. Four free texts on the session: `analysis_results`,
`analysis_improvements`, `analysis_planning` and `analysis_harmonization`.

**Required** only on a session with some student neither convalidated nor waiting for it. Harmonization is required
only when another group of the study has the subject with a **different team** of teachers.

```mermaid
flowchart TD
    G["first grade saved"] --> T["quiet task for each teacher of the session"]
    G --> D["banner on the session + dialog after saving grades"]
    D --> W["texts complete: task done, banner gone"]
    O["state: open"] -->|"something missing"| X{"Force next step?"}
    X -->|"yes (state wizard)"| B["state: board"]
    X -->|no| O
    B --> S["task: send it to the tutor"]
    B --> P["state: published"] -->|"something missing: refused"| F["state: final"]
```

| What | Rule |
|---|---|
| Written by (`can_edit_analysis`) | The subject's teachers until the session is final, except while it is ready to publish (issue #921), and the group's tutor scope once it has left `open` (issue #973). In the board only the tutor scope (issue #951): the teachers send it their texts. The administrator always. |
| Task (`_ems_sync_analysis_task`, on every grade save, analysis write and state change) | "Write the evaluation analysis" for the teachers who can write it; in the board, "Send the evaluation analysis to the tutor" for those who cannot; none while ready to publish. Two activity types, so the daily summary names what is asked in each reader's language; no email of its own. |
| Blocks | Open to board (skippable with the `ems_skip_analysis_check` context, set by the state wizard's **Force next step** button, `action_force_state`, which takes the place of Apply while something is missing); finalising, always. Old and imported evaluations too. |
| Board minute | A copy of every subject's texts, see [evaluation_board_minute.md](../quality/evaluation_board_minute.md). |
| Archive | `ems.grade_analysis_record`, created by the course transition before it deletes the sessions. Read by the Heads of Studies, the Director, the quality committee and the administrator (all), and by teachers (their own); nobody writes it, the administrator may delete. The quality committee reads groups, studies and subjects for this. |

Measured on the dev database (`odoo shell`, 269 simulated sessions, 23,391 outcome lines, rolled back,
2026-12-03): a teacher's session list 73 ms, the "Analysis pending" filter 13-16 ms, the state wizard
over every study 0.27 s (170 queries), moving the 33 groups to the board 3.3 s (board minutes, copies
and tasks included).

The task sync (issue #951), measured the same way on 70 sessions: first tasks 0.5 s, nothing to
change 0.12 s, to the board (every task changes type) 0.8 s. The sessions' teachers and the tutors'
chains of command are read once before any task changes: read inside the loop, each change emptied
the cache and the same step took 6 s.

## Passed and failed counts (issue #919)

The grid's foot (`statRows` in `grade_matrix_field.js`) counts, per column, the students passed, failed, evaluated, not evaluated, provisional, convalidated, with the convalidation requested and the total. It is computed in the browser from what the grid already loads (no field, no RPC; students x columns per render): outcome and External columns read the edit buffer, so they follow what is typed; Centre and Final read the records and are greyed while there are pending edits. Percentages are over passed + failed. A convalidated student is counted apart and left out of the percentages, in Centre and Final too (issue #924), although the final cell keeps the colour of a pass; an outcome they do have a grade in counts as any other. External is only counted when it has a weight in the planning.

Native list aggregates and `_read_group` were ruled out: the grid is a bespoke pivot over the outcome lines, not a list renderer, and the counts must follow the unapplied edit buffer, which the server does not have.

### Provisional grades are marked per column only (issue #931)

`ems.grade_subject.provisional_outcome_ids` is the only thing a user sets. `ems.grade_outcome_line.is_provisional` follows it (`_ems_apply_column_mark()`, run on create, on grading, and when the ticks or `allow_provisional` change): scored, column ticked, session allowing it and not locked. Whatever a client sends for `is_provisional` is dropped, and the official import, an accepted claim and students added later take the column's mark. A new session starts with the columns whose carried grades were provisional already ticked.

### Order of the learning outcomes (issue #934)

Learning outcomes are always listed RA1, RA2 … RA10: both grids compare their acronyms with `compareAcronyms()` (`grade_input.js`), the portal splits them into numbers (`grade_portal.py`), and the server side orders by the outcome's zero-padded `code` (the academic record's outcomes through `outcome_id`).

### Blank grades in the academic history (issue #934)

The history never shows a 0 nobody gave: the views hide the cell of an outcome's round or resolved grade that is not scored (`round*_is_scored`, `final_is_scored`), the grade review's previous grade likewise, and the centre grade of a module with nothing graded (`has_internal_grade`).

### Loss of the right to continuous assessment, PDAC (issue #934)

`ems.grade_outcome_line.is_pdac`, typed as `P`/`PDAC` in either grid (`parseGradeInput()`); over a selection in the session's grid it fills it. It forces a scored 1 that is never orientative. Any other write on such a line takes it back: free in the evaluation it was set in (an accepted grade claim included), but once carried over (`is_pdac_carried`: the latest earlier grade is a PDAC too) it needs `ems.grade_subject.can_override` (the issue #928 rule: administrator, or the Head of Studies/Deputy of the branch or the Director while ready to publish); the official grade import may overwrite it. The lock of passed outcomes and `is_pdac_carried` are one compute (`_compute_earlier_grade_flags()`), over `_ems_earlier_grades()`: one search of the earlier passes for the whole batch, plus one only for the lines holding a PDAC. A PDAC and a real 1 are different grades (claims, `_ems_has_new_grades()`). `_ems_carried_grades()` carries it to the 2nd and 3rd evaluations; the second sitting starts blank, as for any failed outcome, and takes no PDAC (`_ems_check_pdac_allowed()`; the grids ignore a `P` there). The cell reads **PDAC**; the portal and PDF add `_ems_pdac_note()`, the full sentence naming the outcomes (or "whole module"), above the teacher's comment. The academic record keeps the 1.

### An outcome not sat in the second sitting (issue #934)

In a second sitting session (`round == SECOND_SITTING`) failed outcomes start blank (issue #881), and a blank one is **not sat**, never pending: `internal_is_complete` is true, and with any blank the centre grade is capped at 4, so the module gets a failing, definitive final grade. `ems.grade_subject_line.is_not_sat` marks a student with no grade in any outcome that did not come locked: no final grade whatever the work placement, the grids' Final column reads **NP** (so Esfera does not use up the sitting) and the portal **Did not sit**; the academic record copies it and reads NP until a grade review. Sitting any outcome (a typed 0 included) gives the failing final grade. Grids, portal and PDF read **Did not sit** (`missingGradeLabel()`, `grade_input.js`); a work placement still to be graded stays **Pending**. Reporting NP to Esfera and not using up the sitting are issue #936.

### A grade still to be entered (issue #934)

While a learning outcome has no grade, both grids, the portal and the grades' PDF read **Pending**, as the portal already did for a module without a grade. The grids share the label (`missingGradeLabel()`, `grade_input.js`) and mark the cell `o_grade_cell_pending`; the grids do the same in the External cell of a module with a work-placement weight (the portal has no such column) and in the Internal and Final cells while there is no grade to compute; a convalidated subject, a placement without weight and a cell the subject does not have stay empty, and the cell's edit box opens empty. The academic record is not an evaluation in progress and keeps its own display.

### The asterisk of the centre grade (issue #929)

`ems.grade_subject_line.internal_is_provisional` (stored) is set while some outcome behind the centre grade is not evaluated or has a provisional grade; an overridden or convalidated line never is, nor a second sitting's blank outcome, which was not sat. Both grids (italics, `*`, the "of which provisional" counts of the centre and final columns), the portal and its PDF read it. `has_final` is unaffected: a final grade with every outcome evaluated exists, with the asterisk.

### Teachers reading the board (issue #958)

`ems.group.teaching_user_ids` (non-stored, searchable, built from `ems.teaching` through `acting_user_ids`) lists whoever teaches any subject to the group. The line rules also cover what the group's own students take in other groups. Read-only rules (`rule_grade_subject_group_teacher_board`, `rule_grade_{outcome,subject}_line_group_teacher_board`, `rule_minute_board_group_teacher`) let them read the group's sessions, lines and board minute once the session is no longer `open`, so the matrix shows the whole group read only. Writing stays governed by `can_edit`. Guidance and coexistence (`group_orientation`, `group_coexistence`) read every grade through `ems.group_student_data_reader` and every evaluation board's minute through `rule_minute_board_student_support` (issue #956): not through the technical group itself, which would also open every board minute to every Head of Studies, who reaches minutes by the chain of command. Whoever only reads a minute gets it read only, on its own form and on the board's "whole group" step (`EmsCanEditFormController`).

### Weights and the planning (issue #926)

The weights are copied into the lines (`ems.grade_outcome_line.ponderation`, `ems.grade_subject_line.internal_ponderation`/`external_ponderation`, stored computes). Changing a planning (`ems.planning` main split, or its `ems.planning_outcome` rows) calls `ems.grade_subject._ems_refresh_weights()`, which recomputes them, and so the centre and final grades, for every session that is not published or finalised. Those keep the weights they were published with, and get the current ones if they go back to an earlier state.

### A subject needs its learning outcomes to list the students (issue #995)

The session form lists its students through `grade_outcome_line_ids` (one row per student, one column per outcome), so a subject with no `ems.outcome` gets subject lines (the tutor's evaluation screen and the board read those) but no outcome lines, and its session opens with no students. The PFI profile had this: `E001`, `MP`, `MPRL` and `MFG1` to `MFG4` carried no outcomes in `data/cat/ems.outcome.csv`, although the official curriculum defines them for every module, general ones included (the AG01 profile and general-module documents, versions 2024). They are now in the catalog, so `_ems_add_students_lines` builds their lines; the weights still come only from the planning (`ems.planning`), which each centre creates, so until then the columns read 0 %.

`migrations/18.0.0.55.11/post-migrate.py` (`fill_sessions_without_outcome_lines`) rebuilds with `fill_students()` the sessions of those subjects that hold subject lines but no outcome line, unless a teacher already left something in them (`is_overridden`, `internal_is_scored`, `has_final` or `notes`). A clean install needs nothing: the sessions are created after the catalog. Subjects of other studies with no outcomes at all (ESO, BTX, some optional modules) are still empty by design of the catalog: loading them is a separate curriculum task.

A planning created after the sessions, or moved to another study, subject or course, reaches them too (issue #995): the session's `planning_id` is computed from its group's study and its subject only, which nothing recomputes when a planning appears, so `ems.planning.create()`/`write()` call `_ems_link_grade_sessions()`, which marks `planning_id` of the matching sessions that are not published or finalised for recompute (and the dependent weights with it). Published and finalised sessions keep what they were published with.

The outcome lines (the grid's columns) are only built when a session is created or a student is enrolled, so a session built before its subject had outcomes held none, and neither the weights nor the planning could fill the grid (issue #997). `ems.grade_subject._ems_sync_outcome_lines()` adds the lines a session lacks (every student with a subject line x every outcome to grade, `_ems_outcomes_to_grade()`: the planning's, or the subject's without one), carrying earlier rounds' grades like a new line does; it only adds, never touches or removes a line, and skips published and finalised sessions. It is called when an `ems.outcome` is created, when a planning is created or moved (`_ems_link_grade_sessions()`) and when its outcomes or weights change (`_ems_refresh_grade_weights()`). `migrations/18.0.0.56.0/post-migrate.py` runs it over every session once, for the ones already left blank.

### Ready to publish (issue #921)

`ready` sits between the board and the publication: teachers and tutors change nothing, and the Head of Studies corrects what is left. The Head of Studies and the Deputy (any of them) also change grades while the evaluation is `open` or in the board, started or not: every state in `UNPUBLISHED_STATES` (issue #977), so a module a student takes with another group is corrected from their own group's evaluation whatever its state.

| What | Where |
|------|-------|
| Grades, comments, provisional outcome ticks | `can_edit` (`_ems_user_manages_sessions()` on `UNPUBLISHED_STATES`), plus the line record rules `rule_grade_{outcome,subject}_line_head_of_studies` (write, on sessions not published, centre-wide like the session's own rule; reading comes from the student data reader rules). |
| Work placement (EM) grade | The `ems_em_grading` exception of `ems.grade_subject_line.write()` is refused too, for everyone but who manages the evaluation. |
| Overriding the centre grade (issue #928) | `can_override`: the administrator always; otherwise a Head of Studies, Deputy or the Director above one of the session's teachers (`_ems_heads_of_studies()`, the group's tutor when it has none), until the evaluation is published. `ems.grade_subject_line.write()` refuses `is_overridden`/`internal_score` without it (accepted claims write in sudo), and both grids hide the column. |
| Evaluation analysis | `can_edit_analysis` is false for everyone but the administrator. |
| Tutor's comment for the family (board minute) | `ems.minute.board.student.write()` refuses it while `ems.minute.board_family_comment_frozen`; the rest of the minute stays editable. |
| Students and families | Nothing is shown yet: `PORTAL_GRADE_STATES` is `published` and `final`. |

The portal table and the non-official PDF (`res.partner._ems_portal_grade_rounds()`) mark with a padlock, only in a **finalised** evaluation, the outcomes passed definitively (5 or more, not provisional) and the modules that are convalidated, or passed with no provisional outcome.

## Views

| View | File | Notes |
|------|------|-------|
| Session form | `views/planning_grading/grading/form.xml` | Each session's grade matrix (`grade_matrix` widget), shown inside the evaluation screen; sessions have no list view of their own. The claims period is shown, read-only, only on published and finalised sessions; `allow_provisional` is not shown (the matrix still reads it). Both are changed through "Modify evaluation". A student tutored by another group has a mark at the start of their row, with their group on hover (`ems.grade_outcome_line.board_group_name`), and a line in the toolbar says what it means. |
| Evaluation screen (issue #958) | `static/src/js/backend/grade_evaluation.js` (`ems.grade_evaluation`) | The only menu entry ("Evaluation", `menu_grade_evaluations`) for every role. The list is a native view of [`ems.grade_evaluation`](grade_evaluation.md). Opening a row calls `get_evaluation_view(group, round)`: while the evaluation is `open` everybody gets the subjects one by one (pager + the session form), and whoever acts as tutor (bar the administrator) only those they can edit, plus a **By student** tab with the student-by-student matrix of every subject, read only there (`students_readonly`; only a Head of Studies' correction of a `ready` module stays editable); from `board` on there is the matrix alone. With no subject to list (a group without subjects of its own, a tutor who teaches none of them) the matrix is shown in any state. Nothing of the board shows while the evaluation is open, even if a reopened one keeps its minute (`ems_board_session_data` returns False). The state is the evaluation's: the embedded session form hides its own status bar (`ems_in_evaluation` context). One bar (`ems.GradeEvaluation`) stays for every view: way back, group and round, the tabs or the board's steps (`BoardStepper`) or the subject pager, the save state, the evaluation's progress (its states, in every state) and, once there is a board minute, a link to it. Nothing in the bar changes between the students' view and the whole group's. The board's "whole group" step is the minute's group form (`ems_board_group_form`) embedded under it, saved on its own (issue #1022, see [evaluation_board_minute.md](../quality/evaluation_board_minute.md)) and on switching or leaving. The session form is reached past the open state by the pending analysis task. In the students' view, a subject's orientative outcomes are ticked from a menu on its row (`provisional_outcome_ids`, for the whole group). The matrix shows the group's own students (`lines_domain`: `tutorship_group_id` and the round), `readonly` unless the user may edit; a subject whose session is not in `editable_states` is shown read only, row by row. Under each subject's name, in small grey type, the teachers who share its session (`teacher_names`, issue #1014: a 2nd-year tutor sees who graded a 1st-year module); the **Teaching staff** checkbox in the subject column's header hides them and brings the rows back to their minimum height, remembered in the browser (`localStorage`, `ems.grade_tutor_matrix.hide_teachers`) for every evaluation. |
| Automatic save (issue #958) | `static/src/js/backend/grade_autosave.js` | Both grids save 1.2 s after the last change (never while a grade is being typed) and at once on leaving; there is no apply button, only the state (`.o_grade_autosave[data-state]`) with a retry when the server refused or a conflict was cancelled. What is typed while a save runs is kept (`keepTypedSince`). In the session grid the evaluation analysis is offered once on leaving, if grades were saved and it is pending. |
| Tutors' view | OWL component of the evaluation screen (`static/src/js/backend/grade_tutor_matrix.js`), saving by itself through `apply_grade_changes` | One student at a time with every subject (the whole view scrolls vertically, the toolbar pinned; the subject column starts as wide as the group's longest subject name, measured with a canvas, up to half the window; the teachers' comment column fills the rest of the row, its text fitted to the row's height by shrinking the font, whole in a tooltip, typed on click) and, once the evaluation is in the board, the student's line of the board minute: outcomes summary, job, decision, drops out and the two comments (issue #898, see [evaluation_board_minute.md](../quality/evaluation_board_minute.md)); moving to another student, tab or screen saves what is pending first, and a conflict left unresolved keeps the user where they are (issue #954); the student's photo and name link to their form in the students' action (`/odoo/action-ems.action_student_kanban/<id>`), opened in a new tab so the evaluation stays as it is (issue #1012; the click opens the tab itself through `browser.open`, since Odoo's router loads in the same tab any click on an `/odoo/` link that lands on an element inside the `<a>`, whatever its `target`; `static/src/js/backend/student_link.js`, shared with the teachers' grid, where the photo, first name and surname link the same way); covered by `static/tests/tours/grade_tutor_matrix_tour.js`. |
| Spreadsheet download/upload (issue #961) | `views/planning_grading/grading/spreadsheet_wizard.xml` | The session form's "Actions": the session's grades and comments as an `.xlsx` and back, see [`grade_spreadsheet_wizard.md`](grade_spreadsheet_wizard.md). |
| Bulk creation/state wizards | `views/planning_grading/grading/wizard.xml` | See below. |

### `ems.grade_evaluation_wizard` / `ems.grade_evaluation_state_wizard`

"Create grade sessions" and "Modify evaluation". Two `TransientModel`s (`models/grades/grade_evaluation_wizard.py`) automating what would otherwise
be many individual session creates/state writes. Both inherit **`ems.grade_scope_mixin`**: `mode`
(by level, by study or by group), each with its own many2many, several values at once.

| Mode | Groups to create for (`_target_groups`) | Evaluations in scope (`_evaluation_scope_domain`) |
|---|---|---|
| level / study | the active groups of those studies | `group_id.study_id`, so an archived group's sessions count too |
| group | the chosen groups (main groups only) | `group_id` |

By group (issue #916) is what lets the evaluations be opened in batches, on different days, mixing
levels and studies. Reinforcement groups are not offered as a choice: they have no study.

**Reinforcement groups (issue #989)** follow the main groups of the scope: `_target_groups()` adds those listing them in `parent_group_ids`, and `_evaluation_scope_domain()` matches their evaluations through `group_id.parent_group_ids` (by study, through its studies), so "Modify evaluation" moves them together with the main group. Each has its own line and evaluation, but no board: the line needs no date (`is_reinforcement`), and `_ems_create_board_minutes()` and `_ems_boards_to_schedule()` skip them. Their sessions are planned with the study of their main groups (`_compute_planning_id`). Their teachers grade while the evaluation is open; from the board on the students' lines show in the main group's students view (`tutorship_group_id`) and its tutor edits them (`_ems_check_can_edit`). The evaluation screen of the reinforcement group stays on its own sessions (`get_evaluation_view`: `lines_domain` through `grade_subject_id.group_id`, mode `subjects` in every state). The main group's `board_readiness` also counts its reinforcement sessions of the same round (one extra search per computed batch, listed as `Subject [group]`). `_ems_create_group_sessions()` creates a group's sessions for the wizard and for the `18.0.0.55.11` migration, which gives the reinforcement groups of evaluations still open (every session open) the sessions they lack.

**Nothing is created before the proposal is seen** (issue #916): choosing the scope fills one
`ems.grade_evaluation_wizard.line` per group with something to grade, in the same window. Each line
shows the group, what is already created per evaluation, and one dropdown:
the evaluation to create, or "Don't create".

```mermaid
flowchart TD
    S["scope: level, study or group"] --> G["_group_data(groups), three queries:\nsubjects enrolled + taught to the group\n(tutorships aside) and existing sessions,\narchived ones included"]
    G --> B{"some group behind the\nhighest existing round?"}
    B -- yes --> B1["batch = highest"]
    B -- no --> B2["batch = highest + 1\n(up to the second sitting)"]
    B1 --> L{"line: group already at the batch,\nor with an evaluation not finalised?"}
    B2 --> L
    L -- yes --> SK["Don't create"]
    L -- no --> R["group's last + 1"]
    SK --> U["the Head of Studies reviews\nand leaves out any line"]
    R --> U
    U --> C["create one session per subject of every\nline not left out; notify groups created and left out"]
```

- **A group has an evaluation or it does not.** It only gets its next one, never jumping over one,
  and **not before every earlier one is finalised** (`action_create_sessions()` checks it again;
  archived sessions count as existing but not as unfinished). So a line offers "Don't create" and,
  at most, that next evaluation (`allowed_actions`, `ems_selection_allowed` widget). Nothing is ever
  added to an evaluation already created. Lines cannot be added or deleted; changing the scope
  rebuilds the proposal. `blocked_warning` lists the groups held back by an unfinished one.
- The batch is one same evaluation for the whole scope: a group that already reached it is left out,
  a group left behind gets its own next one.
- **Subjects of a group:** those with students enrolled, plus those of its study taught to it
  (`ems.teaching`), which get a session with no student. A group with no enrollment at all gets
  nothing. A student enrolled later joins the open session (`_ems_sync_grade_subject_add`), and the
  following evaluations. The second sitting keeps only the modules somebody sits.
- **`action_create_sessions()`** creates the sessions, with the teacher from
  `EmsGradeSubject._derive_teacher()` (the active `ems.teaching` entry, else the group's tutor).
  Head of Studies or admin only. No claims period is asked here: it is set when publishing.
- Both wizards end the same way (`_ems_notify_and_reload`): a notification of what was done, and a
  `soft_reload` of the screen they were opened from, which keeps the user's filters and grouping. The
  notification counts groups, the unit an evaluation is opened and moved in, never sessions.
- Cost on the dev database (57 main groups, 4,755 enrolments; `odoo shell`, rolled back,
  2026-12-03): the proposal for every study takes 36-69 ms / 28 queries cold and 22 ms / 8 queries
  warm; its queries do not grow with the groups. Creating one study's round (8 groups, 60 sessions)
  takes 3.1 s, and every other group (25) 9.5 s: about 38 queries per session, those of the session
  and its grade lines themselves. The state wizard computes in 7-17 ms (10 queries at most);
  applying a state takes 0.7 s for one study and 1.4 s for all of them.
- **`EmsGradeEvaluationStateWizard.action_apply_state()`** ("Modify evaluation"): on the chosen levels,
  studies or groups, the evaluation in progress of each, which is not asked: the earliest one
  not finalised, else the latest one, so its finalisation can be undone (`_target_evaluations()`).
  `summary` lists the affected evaluations. It either deletes them (see "The evaluation" above) or
  applies what is not left as "Don't change", settings first and then the state (one step at a time,
  with the optional publication announcement). Publishing requires the claims period
  (`claim_date_from`/`claim_date_to`), which comes filled in when every target evaluation already shares
  one. It raises `UserError` if the scope has no evaluations or there is nothing to change. Head of
  Studies or admin only.

## Fixed in this pass (2026-07-28)

Classes renamed `ems_grade_subject`/`ems_grade_subject_line`/`ems_grade_outcome_line`/
`ems_grade_evaluation_wizard`/`ems_grade_evaluation_state_wizard` → their PascalCase equivalents.
Whole files were tab-indented — normalized to spaces.

**Self-caught regression, fixed before landing:** normalizing `grade_subject_line.py`'s loop
variable (originally `rec`) to `line` collided with an *existing, unrelated* lambda parameter
also named `line` in three computes (`_compute_internal_score`, `_compute_internal_is_scored`,
`_compute_internal_is_complete`) — the lambda's own `line` shadowed the outer loop variable,
silently turning `lambda line: line.student_id == line.student_id` into a tautology (always
`True`, since both sides refer to the shadowed inner parameter) instead of the intended
"does this candidate outcome-line belong to the current subject-line's student" filter. Caught
immediately by the existing test suite (`test_apply_grade_changes_batches_writes`,
`test_internal_complete_when_all_scored`, `test_no_final_while_incomplete` all failed) before
being committed to memory/roadmap as done — fixed by renaming the *outer* loop variable to
`subject_line` throughout the file instead, leaving the inner lambda's `line` (correctly
referring to outcome-line candidates) alone. No other file in this pass had the same
collision. **Lesson: a blind find-and-replace rename of a loop variable is not safe when the
method also has a nested lambda/comprehension using a plausible-sounding parameter name of its
own — always re-read the method after a mechanical rename, not just run the test suite
after the whole file (which is what actually caught this one) and grep for the old name.**

Test coverage was already extensive before this pass (`tests/test_grade_subject.py`, 39
tests spanning all three models plus both bulk wizards, `tests/test_grade_subject_tour.py`)
— no new tests were needed; this was a normalization-only pass (plus the regression fix
above). No dev doc existed for this triad before now.

---

## Evaluation lifecycle: publication, provisional outcomes and the student portal (issue #878)

```mermaid
stateDiagram-v2
    [*] --> open: created by the Head of Studies
    open --> board: state wizard
    board --> open: state wizard
    board --> ready: state wizard
    ready --> board: state wizard
    ready --> published: state wizard (optional announcement email)
    published --> ready: state wizard
    published --> final: state wizard
    final --> published: state wizard
    note right of published
        Grades visible in the student portal.
        Read-only except for an administrator
        and accepted grade claims.
    end note
```

| Requirement | Design |
|---|---|
| `published` | Between `ready` and `final` (`grade_state_selection`). `can_edit` is `False` except for an administrator; an accepted [grade claim](grade_claim.md) writes its one grade, and an accepted [grade change request](grade_change_request.md) the ones asked. |
| State changes | One step at a time, forwards or backwards (`ems.grade_evaluation._ems_check_state_change`, enforced in its `write()` except for the superuser). Publishing needs the claims period, and one that has not ended yet (its end is later than now) when coming from ready to publish (not when going back from final, which would force the claims open again); finalising needs every [grade claim](grade_claim.md) and every [grade change request](grade_change_request.md) answered. "Modify evaluation" only offers the states every target evaluation can reach (`allowed_states`, read by the `ems_selection_allowed` widget), with "Don't change" by default. |
| Publish warning | `ems.grade_evaluation_state_wizard.publish_warning`: sessions with no outcome graded at all (a whole subject forgotten), convalidated students and those with the convalidation requested aside, from `_ems_empty_grades_summary()` (two queries). Not sessions with only some outcomes empty, the usual state of a term. A warning, not a block. |
| Claims period | `claim_date_from` / `claim_date_to` (Datetime, issue #1031: stored in UTC, typed and shown in the company's timezone, a day typed without a time is 00:00) on the evaluation, empty on creation, asked by "Modify evaluation" when publishing and changed there afterwards; read-only on the session's form and the list; `from <= to` constraint. |
| Who manages sessions | `ems.group_head_of_studies` (and the administrator), `MANAGED_FIELDS` in `ems.grade_evaluation.write()`: create sessions (the wizard writes with `sudo()` after checking it), change states, set the claims period and the provisional switch, and delete an unused evaluation. A rule gives the Head of Studies write access to every session; the grades stay with the line rules. |
| Whole group at once | The state is the evaluation's, so it moves for a group and round as a whole (issue #964). When the groups chosen in "Modify evaluation" are too far apart, it offers the next state of the ones behind, and writes only those not more than one step ahead of it. |
| Rounds (#354, #916) | The creation wizard proposes one per group from what already exists and it can be changed (see the wizards above). Round `4` is the second sitting, the last one: only the students who have not passed the module in the continuous evaluation (rounds 1-3), with the passed outcomes carried over and the failed ones unscored; a module nobody has pending gets no session (issue #881). |
| Orientative (provisional) outcomes (#314, #930, #931) | Called "orientative" in the interface; the fields keep the `provisional` names. `allow_provisional` on the evaluation (default on) and `provisional_outcome_ids`, ticked per outcome column by whoever may grade the session; `ems.grade_outcome_line.is_provisional` follows them (see "Provisional grades are marked per column only"). No single grade is ever typed as such. |
| Who edits a line | `can_edit`: the administrator always; the Head of Studies and the Deputy on any session not published (issue #977); otherwise open, the teachers of the subject in the group (`teaching_user_ids`) and whoever created the session, not the tutor scope (issue #973); board, the group's tutor scope once the board's session is started (see [the board minute](../quality/evaluation_board_minute.md#nothing-is-written-before-the-session-starts)). The record rules stay wider (the tutor scope reads and may write every line); `_ems_check_can_edit()` is what refuses. The tutor who follows the student (`student_id.tutor_id`) may edit that student's lines in an `open` or `board` session of any group once the student's own evaluation of that round is at a board already started (`_ems_check_can_edit(student)`, `_ems_at_board_for()`). |
| Students' view of an evaluation | The group's own students (`tutorship_group_id` and the round of the subject line), with every subject they take, whatever group it is. Rows are filtered and locked on the stored `evaluation_state` of the subject line: a search through `grade_subject_id.state` would apply the session's rules and drop the other groups' sessions. |
| Grade matrix and the pager | The matrix keeps edits in a buffer of its own until they are saved, reloaded when the form shows another session (`onWillUpdateProps`). The session form (`ems_grade_subject_form`, `static/src/js/backend/grade_subject_form.js`) asks the matrix before the pager moves on, so what is typed is saved first, with the same warning as leaving the screen if the save is refused. |
| Leaving an edited cell (#960) | In both grids (teacher's and tutors') a grade typed in a cell's edit box goes to the buffer however the cell is left: a click on another cell (`onCellMouseDown` commits before moving the selection), Enter/Shift+Enter, the up/down arrows, Tab/Shift+Tab, the left/right arrows at the edge of the text, or the box losing focus. Escape discards it, and a click inside the box only places the cursor. The key-to-move mapping is shared (`editKeyMove()`, `static/src/js/backend/grade_matrix_edit.js`). |
| Board minute (#880) | The group's [evaluation board minute](../quality/evaluation_board_minute.md) of the round is scheduled when the evaluation is created and filled, once, when its sessions move to `board`. |
| Performance | Lines are created per session in one write, and the subject line computes index the outcome lines by student once per batch: 52 sessions of a study went from 27.9 s to 5.8 s. `is_locked` is computed with one query per batch: a tutor's view went from 12.3 s to 0.2 s cold. |
| Portal (#271) | `/my/calificaciones` (`controllers/portal_grades.py`): the student's published and final sessions, newest round first, from `res.partner._ems_portal_grade_rounds()` (`models/grades/grade_portal.py`, two searches through `sudo()` scoped to the student `get_portal_student()` resolves, so no student id travels in the URL). Per subject: the final grade, or, while an outcome is still pending, the internal grade marked provisional (as the grids show it), or pending; per outcome: its score, provisional mark, or "passed in an earlier round". One table per round laid out as the tutors' view: one column per outcome (natural order), as many as the subject with the most, greyed where a subject has fewer, and the teacher's comment (`notes`) last. Families see their child's, view-only included. Open and board sessions never show. |
| PDF (#271) | `/my/calificaciones/pdf`: `ems.report_student_grades`, rendered on request and never stored, titled as non-official. Portal page and PDF share the tables (`ems.student_grades_tables`). |
| Announcement | "Announce the publication" (`announce`) in the state wizard when the target is Published: `ems.grade_subject._ems_announce_publication()` runs in the background (`queue_job`: about 20 ms per email, so a whole round of every FP study would keep the click waiting for half a minute) and queues one email per student and round, whatever the number of their sessions, to `_ems_informed_recipients()` (the student, and the family while a minor), in each recipient's language. Template `ems.email_template_grades_published` on the student, card layout `ems.mail_layout_grades` with a button to the portal; it carries the round and the claims period, never the grades. |

## Cost of a whole round

Measured on a synthetic fixture on the dev database (every study's sessions for one round, built from
the real enrollments: 274 sessions, 4,282 subject lines, 23,802 outcome lines; `odoo shell`,
2026-11-30, cold):

| Action | Time | Queries |
|---|---|---|
| Create the round (wizard) | 16.0 s | 10,739 |
| Sessions list, 80 rows (Head of Studies / tutor) | 40 ms | 23 / 27 |
| Open the busiest session (297 outcome lines) | 54 ms | 32 |
| Tutor evaluation view (268 subjects, 1,660 outcomes) | 203 ms | 18 |
| Move the round to the board (creates 33 board minutes) | 2.7 s | 1,675 |
| Open a board minute with 30 students | 118 ms | 74 |
| Publish the round | 379 ms | 48 |
| Announcement job (870 emails queued, in the background) | 11.8 s | 2,827 |
| Student portal grades page data | 31 ms | 19 |

With each board dated at creation (issue #976), measured on the dev database for its 33 groups
(`odoo shell`, 2026-12-11, cold, rolled back):

| Action | Time | Queries |
|---|---|---|
| Create the round, without / with the 33 scheduled boards | 13.2 s / 14.9 s | 9,070 / 10,287 |
| Move to the board, filling the scheduled minutes | 5.3 s | 4,064 |
| Move to the board, creating the minutes (round with none) | 5.5 s | 5,106 |
| Open "Modify evaluation" for every level | 30 ms | 19 |
| Delete the round, cancelling 33 calls | 2.5 s | 440 |
