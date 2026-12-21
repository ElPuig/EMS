# Technical Reference: `ems.student_walkout`

## Overview

A **student walkout** is a collective decision of a group not to attend class on a given day (LODE,
article 8), often after a students' union calls a strike. A group's delegate or sub-delegate **proposes**
it from the portal, with no review first, giving the **reason** (shown in every banner and email of the
group) and attaching a **supporting document**: a union's call, the minute of the group's assembly or any
document that explains the decision (issue #844: before it, only a union's call). Both are required. The
record this model holds, which the group votes on, is the **proposal**:

1. every student of the group with portal access when the proposal is made votes whether the group
   supports the walkout (anonymous: only the counts are kept); the delegate chooses how long the vote
   lasts, between a least and a most (issue #839);
2. if it does, each student says whether they join it (by name, changeable until the phase ends),
   also one who got portal access after the proposal, or through their tutor; the phase gets all the
   time left, never less than its own minimum, and nobody can join after it; a student who does not
   answer does not join;
3. the minute (a PDF in the centre language, linking each supporting document to its download, which
   needs a staff session) goes to the group's Head of Studies / Deputy Head of
   Studies at least the notice before the walkout, and they **validate** it or **do not validate** it.

**Every student who joins is off the roll-calls of the walkout day** (issue #844): from the moment joining
closes with the group's support, their session lines of that day are archived with the reason
`walkout` ("not required to attend: student walkout"), the #644 mechanism the expected withdrawal and
the convalidation already use. Neither an absence nor a presence, and **nothing is justified**: the
walkout creates no `ems.attendance_justification`. Not validating it, or undoing the validation, turns
those classes into regular absences.

The **group's tutor watches over the proposal**: they get a copy of every email the group gets and may
**abort** it, with a reason, while it is voted or joined, only for a formal defect (the abort
wizard explains which reasons are lawful). The Head of Studies hears nothing until the minute,
except a notice in their daily summary when a proposal is aborted. **The family of a minor who joins
is asked to acknowledge receipt and to say whether it agrees** (it is no authorisation: the exercise
of the right needs none, LODE art. 8 and STS 5389/2014): it is asked at once and answers "I agree" or
"I do not agree" on the portal while joining lasts, or the tutor (or whoever is above them) marks it
by hand for a family that cannot use the portal. The answer **only says the family knows and
agrees**: it is a collective decision of the students that nobody can revoke, the family included,
and it changes nothing in the roll-calls. What it does change: the family of a minor who joins
**without having said it agrees** (does not agree, did not answer, or has no portal access) is told of each class of the day, for information only, through the
usual attendance notice (see "The roll-calls of the walkout day"). Other families hear nothing until
the proposal is validated.

**Banners and emails carry the reason.** The portal home banners (vote pending, joining open, a family
asked for its answer) and the students' vote email quote `notes` in full ("because of: «...»"); it is at
most 2,000 characters.

**Wording in Catalan and Spanish** (everywhere: portal, emails, the minute, staff screens, settings and
manuals): the students' decision is never a "vaga"/"huelga" but a "decisió col·lectiva d'inassistència a
classe" / "decisión colectiva de inasistencia a clase" (short form for titles, menus, buttons and labels:
"inassistència col·lectiva" / "inasistencia colectiva"); only what a union calls stays a "convocatòria de
vaga" / "convocatoria de huelga". The texts for students and families never speak of "the right to strike"
(the abort wizard's legal text, for staff, does). Two things keep "vaga"/"huelga" because they are real
strikes: the staff strike report (`ems.staff_walkout_report`) and the justification reason
`attendance_justification_reason_walkout` (a strike day justified by hand); where a `.po` block was
shared with them it is split by reference. English keeps *walkout*.

**Naming.** In English the feature is always *walkout*, never *strike*: `ems.strike` is the
disciplinary record (Coexistence → Strikes). Catalan and Spanish say "vaga"/"huelga".

**Module files:** `models/attendance/student_walkout.py` (`ems.student_walkout`, its lines, the
rejection reasons and the reject wizard), `models/attendance/student_walkout_partner.py` (the
`res.partner` portal helpers), `models/contacts/student_walkout_attendance.py` (the `walkout` reason of
the roll-call and its notice; in `contacts/` because it extends `_ems_not_expected_reasons`, which
`withdrawal_expected.py` defines), `models/contacts/group.py` (`_ems_walkout_allowed`,
`_ems_class_windows`, `_ems_school_send_time`), `models/shared/datetime_utils.py` (counting hours over school days),
`models/curriculum/level.py` (which levels may propose one), `models/settings/company.py` (the calendar settings),
`controllers/portal_student_walkout.py`, `views/portal/portal_student_walkout.xml`,
`static/src/js/frontend/walkout_split.js` and `static/src/scss/frontend/walkout_split.scss` (the
new proposal's calendar and split bar),
`views/attendance/student_walkout/`, `views/settings/walkout_levels.xml`,
`reports/attendance/report_student_walkout.xml`, `mails/attendance/student_walkout.xml`.

---

## The calendar

A proposal has two phases, the group vote and the individual joining, and one end that does not
depend on how the time is split between them: the minute must reach the Head of Studies at least
`notice_hours` before the walkout's 00:00 (issue #839, which replaced the former fixed-length phases
and their extension of #838).

| Setting (`res.company`) | Proposal field | Default | Meaning |
|---------|---------|---------|---------|
| `walkout_vote_min_hours` | — | 1 | The least the group vote lasts |
| `walkout_vote_max_hours` | — | 24 | The most the group vote lasts |
| `walkout_join_min_hours` | — | 24 | The least the joining lasts; it gets all the time the vote leaves, with no most |
| `walkout_notice_hours` | `notice_hours` | 48 | How long before the walkout (its 00:00) the Head of Studies gets the minute |
| `walkout_max_advance_days` | — | 10 | The most school days ahead a proposal can be for |
| `walkout_hours_kind` | `hours_kind` | `real` | How every hour above is counted. `real`: 60 real minutes, any time of the day. `school`: only the group's class hours |
| `walkout_count_from` | `count_from` | `email` (upgrade), `proposal` (new installation) | Real hours only. `proposal`: the vote starts at the proposal, emails sent at once. `email`: each phase starts when the group receives the email within its schedule |
| `walkout_count_days_off` | `count_days_off` | off | Real hours only. On: the days the group has no class count like any other |

A proposal keeps the notice and the way of counting it was made with, and its dates; the limits of
the phases are only used when it is made. The `walkout_count_from` field default (`email`) is the
behaviour from before issue #828; `post_init_hook` sets `proposal` on a new installation. The
migration `18.0.0.54.0` turns the former phase length in hours into the most the vote lasts and the
least the joining lasts.

**The count.** The phases and the notice are all counted by `_ems_hours_between()` /
`_ems_add_hours()` (issue #828: one rule for everything), both reading a **plan** built once per
calendar by `_ems_plan(groups, rule)` (the rule, each group's class windows, their union and the
school days, read from the calendar once and cached in the plan). A school day is a weekday that is
no public holiday nor school break (`resource.calendar.leaves._ems_school_days`), always on the
centre's wall clock:

| Kind | Days without class | Count | Function |
|------|------|------|------|
| Real | not counted (default) | every hour of a school day, the night included, none of a weekend, public holiday or school break | `ems_add_school_hours()` / `ems_school_hours_between()` with no windows |
| Real | counted | plain clock time | `moment + timedelta(hours=...)` |
| School | (never) | only the group's class hours on school days | the same functions with `windows` = the groups' class windows |

A group's class windows (`ems.group._ems_class_windows()`) are, per weekday, from its first class to
its last one in its schedule (`resource.calendar.attendance.group_ids`), the union for the halves of
a split group; a group with no schedule counts every hour of its school days even with school hours.
Not Odoo's `resource.calendar.plan_hours()`: it counts the working hours of one `resource.calendar`
with its own leaves, while this needs the union of several groups' slots, the centre's school days
and, for the default, every hour of a school day (the night included).

| Moment | How it is worked out |
|--------|------|
| `vote_start` | `_ems_send_moment(plan, now)`: now when counting real hours from the proposal (`_ems_sends_at_once()`, every email to students and tutor then leaves at once) or during the group's classes; otherwise the start of its next classes (the latest of a split group's halves) |
| Earliest end of the vote (`vote_min`) | `vote_start` + `walkout_vote_min_hours` |
| End of the window | `_ems_notice_end(plan, start, day, notice)`: `start` plus (counted hours from `start` to the walkout's 00:00, minus the notice), to the whole minute. `_ems_window_end()` returns it only if `vote_min` still leaves the joining its least (`_ems_join_fits()`: counted from when the joining email would reach the group) |
| Latest end of the vote (`vote_max`) | `_ems_bound_calendar()`: `vote_start` + `walkout_vote_max_hours`, or earlier, the latest moment that leaves the joining its least (`_ems_latest_moment()`, a bisection to the minute) |
| Default end of the vote (`vote_default`) | Half of the counted hours of the window (whole hours), kept between `vote_min` and `vote_max` |
| `vote_until` | What the delegate chose, kept between `vote_min` and `vote_max`; `vote_default` otherwise |
| `join_start` / `join_until` | When the vote ends (`_ems_end_group_vote`): from when the email reaches the group to the end of the window. Only if the cron ran so late that nothing is left, `MIN_JOINING_MINUTES` (5) |
| `joining_deadline` (computed) | `join_until`, or the end of the window while the vote is still open: told to the group in the vote email and the portal |

For instance, on a Monday at 18:00, for a walkout on Thursday: with 48 hours of notice the window
ends on Tuesday 00:00 (6 hours), too little for a joining of 24; with a least joining of 1 hour the
vote lasts 3 hours by default (1 to 5). With 24 hours of notice the window ends on Wednesday 00:00
(30 hours): with a least joining of 24 hours the vote lasts 1 to 6 hours.

**Maximum advance.** A proposal can be for a day at most `walkout_max_advance_days` **school days**
ahead (`_ems_last_walkout_day()`: that school day after today). School days, not natural ones, on
purpose: with 14 natural days, the first three or four school days after the Christmas break could
never be proposed (by the time they were within reach, no school day was left to vote and join).
Farther days are refused by `_ems_request_calendar()` saying from when they can be proposed
(`_ems_first_proposal_date()`), and the form's calendar offers no later day. If the settings
leave no possible day within it (e.g. many class hours of joining with school hours), the form says
so, no refusal promises another day and the example in the settings warns about it.

**Too late.** `_ems_request_calendar()` refuses a day that is not a school day or whose window can no
longer hold both minimums; the message gives how the notice is counted, **until when the proposal
could have been made** for that day (`_ems_last_proposal_moment()`, the same bisection, only on this
path) and the first day still possible (`_ems_first_walkout_day()`, also the form's minimum date).

**The day (portal).** The form uses Odoo's own date picker (the `datetime_picker` service) instead of
the browser's native one, which cannot be styled nor grey days out: only the days of
`_ems_walkout_days()` (school days from the first possible one to the maximum advance) are enabled and
clickable; the chosen one travels in a hidden `walkout_date` field.

**Why a widget of its own.** Odoo offers no slider that splits a time between two stretches, on the
portal or elsewhere: the bar is Bootstrap's progress bar, the control the browser's range input, and
the widget only draws what the server computes.

**The slider (portal).** Once the delegate picks the day, `/my/vagues/nova/calendari` (JSON, only
for who may propose) returns `_ems_portal_slider()`: the positions the vote may end at, from
`vote_min` to `vote_max` (one per counted hour, spaced out beyond `SLIDER_POSITIONS` = 200), each
with its date and the hours of both phases, the position it starts at (`vote_default`), the hours of the
whole window, the notice, when the joining ends and what sets the most the vote may last
(`max_reason`: its own limit, or the least of the joining). The widget
`static/src/js/frontend/walkout_split.js` shows a bar **to scale** with the whole window, with a
native `<input type="range">` lying over it (`scss/frontend/walkout_split.scss`, widened by a thumb
so that its center runs from one end of the bar to the other): dragging it moves the border between
the group vote and the joining, snapping to those positions; a − and a + button move one position,
for a finger. Light yellow stripes show how far the vote can still reach, up to a mark at its limit,
with a line below saying why it is there. Below, the hours and end of each phase, and when the minute goes to the Head of Studies
and with what notice, so that it is clear the time cannot be stretched. It sends the chosen moment as
`vote_until`; the server keeps it within the limits again, so the minutes spent filling in the form
never make a proposal fail.

**The example in the settings** (`res.config.settings.walkout_calendar_example` →
`_ems_sample_html()`). A read-only text that changes with every control, before saving: a sample
group with class from 8:00 to 15:00, Monday to Friday, proposing on the next Friday at 17:00 for the
day a week after the first possible one (or the latest the maximum advance allows): the possible
days, the default, earliest and latest end of the vote and when the joining ends, plus
`_ems_count_description()`; only a warning when no day is possible. `_ems_sample_calendar()`
runs the very same functions as a real proposal; only the class windows and the school days are the
sample's.

**The vote ends early** (`_ems_vote_decided()`, after each vote) once the votes still to come cannot
change the result: everybody voted, more yes than no plus the votes to come, or yes plus the votes
to come no more than no (a tie does not support it). The joining starts then and keeps the same end,
so it gains that time.

**Deadlines.** Each phase change wakes the cron `_cron_ems_walkout_deadlines()` exactly at its end
(`ir.cron._trigger(at=...)`); its hourly run is only the safety net. It ends a vote past
`vote_until` and closes a joining past `join_until`. **Nobody joins after the window**, and a closed
proposal never reopens.

---

## Data model

```mermaid
erDiagram
    ems_student_walkout ||--o{ ems_student_walkout_line : "line_ids (one per student)"
    ems_student_walkout }o--|| ems_group : "group_id (the delegate's main group)"
    ems_student_walkout }o--o{ ems_group : "group_ids (with the halves sharing the delegate)"
    ems_student_walkout }o--|| res_partner : "opener_id (delegate / sub-delegate)"
    ems_student_walkout }o--o| ems_student_walkout_rejection_reason : "rejection_reason_id"
    ems_student_walkout_line }o--|| res_partner : "student_id"
    ems_attendance_session_line }o--|| res_partner : "student_id (not_expected_reason = walkout on the walkout day)"
```

### `ems.student_walkout`

| Field | Type | Notes |
|-------|------|-------|
| `name` | `Char` (computed, stored) | "Group - date", the date in the centre's language (`res.company._ems_centre_env()`) whoever opens it: it also names the minute |
| `group_id` / `group_ids` | `Many2one` / `Many2many → ems.group` | The opener's main group, and every half of a split group sharing that delegate or sub-delegate |
| `opener_id` | `Many2one → res.partner` | The delegate or sub-delegate who proposed it |
| `course_id` | `Many2one → ems.course` | The current course when proposed |
| `walkout_date` / `walkout_start` | `Date` / `Datetime` (computed) | The walkout day (the only date the delegate gives), and its 00:00 in the centre |
| `notice_hours` | `Integer` | The setting when it was opened |
| `hours_kind` / `count_from` / `count_days_off` | `Selection` / `Selection` / `Boolean` | How its hours are counted, from the settings when it was opened (issue #828) |
| `vote_start` / `vote_until` / `join_start` / `join_until` | `Datetime` | The calendar above; the joining ones once it starts |
| `joining_deadline` | `Datetime` (computed) | When the joining ends, known since the proposal |
| `notes` | `Text` | The reason the delegate gives (why the walkout is called), labelled "Reason"; required to propose it |
| `attachment_ids` | `Many2many → ir.attachment` | The supporting document (a union's call, the group's assembly minute...): at least one file |
| `state` | `Selection` | `voting` → `joining` → `closed` → `validated`; or `rejected`, `cancelled` (by the delegate or the sub-delegate). A group vote that does not support it goes from `voting` to `closed` |
| `head_of_studies_id` | `Many2one → hr.employee` | Who gets the minute |
| `rejected_by_id` / `rejected_datetime` | `Many2one → res.users` / `Datetime` | Who aborted it or did not validate it, and when |
| `rejection_reason_id` / `rejection_details` | `Many2one → ems.student_walkout.rejection_reason` / `Text` | Why; details are required for a reason with `requires_details` ("Other reasons") |
| `rejected_from_state` | `Selection` | `voting`/`joining`: aborted; `closed`: not validated; `validated`: validation undone |
| `can_abort` / `can_reject` / `can_validate` | `Boolean` (computed per user) | Whether the user may abort it / not validate it / validate it (`_ems_user_may_abort` / `_ems_user_may_reject` / `_ems_user_may_validate`) |
| `group_yes_count` / `group_no_count` / `group_abstain_count` | `Integer` | The anonymous group vote: only these counters, never who voted what |
| `group_supports` | `Boolean` (computed) | More yes than no among the votes cast (a tie does not support it) |
| `group_vote_result` | `Selection` (computed) | What the screens show of the vote: `pending` while it is open (`group_supports` alone is true with the first yes), then `supports` / `does_not_support`; empty when aborted or cancelled before it ended |
| `vote_phase_state` / `join_phase_state` | `Selection` (computed) | Where each phase is (the form's "Phase 1" and "Phase 2" blocks): in progress, closed, aborted; the joining also `waiting` (the vote is open) or `not_opened` (the group does not support it) |
| `vote_progress` / `join_progress` / `join_answered_progress` | `Char` (computed) | "x / y": voted of may vote; join of students; answered of students |
| `family_agrees_count` / `family_disagrees_count` / `family_pending_count` | `Integer` (computed) | Of the minors who join, the families that agree, do not agree or have not answered |
| `joining_student_ids` | `Many2many` (computed) | The students whose line says they join |
| `pdf_attachment_id` | `Many2one → ir.attachment` | The minute, rendered on closing |

### `ems.student_walkout.line`

| Field | Type | Notes |
|-------|------|-------|
| `walkout_id`, `student_id` | `Many2one` | One line per student of `group_ids` when the vote is proposed |
| `has_portal` | `Boolean` | Whether the student had portal access when the proposal was made: the group vote's electorate (`voter_count`). Joining is open to every line (issue #830) |
| `voted` / `vote_date` | `Boolean` / `Datetime` | The group vote was cast (it never says which way) |
| `join_answered` / `joins` / `join_date` | `Boolean` / `Boolean` / `Datetime` | Whether they said if they join, and what |
| `join_manually` / `can_mark_join` / `can_unmark_join` | `Boolean` / `Boolean` / `Boolean` (computed, per user) | The joining was marked by the centre (issue #839); whether the current user may mark or remove it now |
| `needs_ratification` / `ratification` | `Boolean` / `Selection` (`pending`, `ratified`, `refused`) | The family of a minor on the walkout day (no birth date counts as a minor) who joins is asked to acknowledge receipt and say whether it agrees: informative only (`ratified` = "Agrees", `refused` = "Does not agree"; the keys keep the old names) |
| `ratified_by_id` / `ratification_date` | `Many2one → res.partner` / `Datetime` | Who answered (the family contact, or the staff member who marked it by hand), and when |
| `ratified_manually` / `can_ratify_manually` | `Boolean` / `Boolean` (computed, per user) | Marked by hand by the centre (issue #840); whether the current user may do it now |

**Anonymity and concurrency.** The group vote only adds one to a counter of the proposal
(`_ems_portal_vote`) and marks the line as `voted`, so nothing links a student to their answer. Two
answers at the same time update the same rows: PostgreSQL refuses the second one (Odoo runs in
REPEATABLE READ) and Odoo retries the request, so no vote is lost or counted twice.

### `ems.student_walkout.rejection_reason`

One catalog for aborting and for not validating (Student's Attendances → Configuration → Student
walkouts → Rejection reasons; academic administrators and Heads of Studies), like the justification
reasons: `name` (translatable), `sequence`, `active`, `requires_details`. Seeded with
`noupdate="1"` (the centre edits it) with the formal defects only: the attached document does not
support the proposal, and "Other reasons" (`requires_details`). Only the procedure is judged (a
protest shown by a document, a group from 3rd of ESO, notice in time), never who calls it, which
sector or which territory: "the call does not include the group's level or studies", "the call is
for another sector" and "the call is for another autonomous community" were archived by issue #844
(migration 18.0.0.50.0; the proposals already rejected with one keep it). "No official call of a students' union" was archived by issue #844 (any
document may support a walkout now), and "the attached document is not a valid call" renamed; the
migration leaves a reason the centre had renamed as it is. A duplicate proposal or one made by someone who is not the delegate cannot
happen (the portal refuses both), so they are not reasons. Both are done from
`ems.student_walkout.reject.wizard`; while aborting, it shows what the law allows (LODE art. 8: the
centre cannot stop a walkout because of its cause, only for a formal defect) and what it does not
(disagreeing with the cause, an exam or an outing that day, low attendance, putting pressure on the
group).

---

## Who may propose one: levels and courses

An allowlist on `ems.level` (empty = nobody), edited in Settings → *Student Walkout Settings* →
*Levels and courses*: a dialog (`ems.walkout.levels.wizard`, `models/settings/walkout_levels_wizard.py`)
listing every level, which writes only these three fields, with sudo, so that whoever enters
Settings can save it without being given write access to the levels (like the convalidation
levels):

| Field | Meaning |
|-------|---------|
| `walkout_allowed` | The level's groups may propose supporting a walkout |
| `walkout_course_from` / `walkout_course_to` | Optional limits on the group's `course` (empty = no limit) |

`ems.group._ems_walkout_allowed()` applies them. Seeded once, by level acronym, from the law
(LODE art. 8: the collective decision not to attend is recognised from the 3rd year of ESO): ESO
from the 3rd year, and BTX, CFGB, CFGM, CFGS and EFPS in full (`ems.level._ems_seed_walkout_levels()`,
from `post_init_hook` and `migrations/18.0.0.49.0/post-migrate.py`). It is not catalog data
(`data/cat/`), so an upgrade never undoes the centre's choice.

---

## Flow

```mermaid
flowchart TD
    A[Delegate / sub-delegate: portal /my/vagues/nova] --> B{"Level/course allowed, notice kept, school day, reason and supporting document attached, no other proposal that day?"}
    B -- no --> A
    B -- yes --> V["voting: vote email to each student with portal access, copy to the tutor"]
    V --> E{"result decided, or vote_until reached"}
    E -- "does not support it" --> N["closed: minute to the HoS/DHoS, 'not supported' email to the group"]
    E -- supports it --> J["joining: result + 'do you join?' email to each student, copy to the tutor"]
    J -. "a minor joins" .-> R["family asked at once; acknowledges receipt and says whether it agrees on the portal while joining lasts"]
    J --> K{"join_until reached"}
    K --> F["closed: those who join are off the roll-calls of the day (walkout); minute to the HoS/DHoS, task 'Validate', copy to the tutor"]
    F --> I["validated: students, families of those who join and tutor told"]
    F -. "do not validate, with a reason" .-> Y["rejected: classes of the day back as absences; students, tutor and the families of the minors who joined told"]
    I -. "undo the validation, with a reason" .-> Z["rejected: classes of the day back as absences; students, families and tutor told"]
    J -. "tutor chain marks a joining by hand" .-> J
    V -. "tutor aborts, with a reason" .-> X["rejected: students and tutor told; notice in the HoS/DHoS daily summary"]
    J -. "tutor aborts, with a reason" .-> X
```

- **Propose** (`_ems_portal_open(partner, vals, files)`): the partner must be a student with portal
  access who is the delegate or sub-delegate of their main group, and that group must be allowed.
  Lines for every active student of `group_ids`. The vote starts at once (`_ems_start_voting`):
  each student with portal access gets `email_template_student_walkout_call` (it gives both deadlines
  and says that nobody joins after the second), and the tutor a copy.
  **One live proposal per group and day** (not cancelled nor rejected): checked with a search first
  and kept by the database with the partial unique index `ems_student_walkout_one_per_group_day` on
  `(group_id, walkout_date)` (built in `init()`, issue #827), since the delegate and the sub-delegate
  proposing the same day at the same moment both pass the search (each transaction's snapshot misses
  the other's proposal). The violation is turned into the same message as the search. The main group
  is enough: a split group's halves always share the proposal's main group. While an installation
  holds duplicates the index is not built: the 18.0.0.51.0 pre-migration lists them in the log and
  `init()` builds it on the first upgrade after they are cancelled.
- **Tutor's copy** (`_ems_mail_tutors(event)`): `email_template_student_walkout_tutor`, one template
  whose text depends on `ctx['walkout_event']` (`call`, `join`, `closed`, `validated`, `rejected`),
  scheduled for when the group's email reaches it (at once when counting from the proposal). To the users of `group_ids.tutor_id` (co-tutors
  of a split group too; `_ems_tutor_users`); with no tutor, to the Head of Studies. An email, not a
  daily-summary notice: a phase can be as short as an hour and the tutor must be able to act within it.
- **Group vote** (`_ems_portal_vote(partner, group_vote)`): once per student, yes/no/abstain. When
  it ends (`_ems_end_group_vote`): if the group supports it, `joining` (from when the email reaches
  the group to the end of the window), and each student gets
  `email_template_student_walkout_join`. Issue #852: some students took the group's support for their
  own joining, so this email names both phases ("only the first step"), says what to do before
  `join_until` and what each answer means: joining, the day's classes are off the roll-calls and the
  name is in the minute; not joining **or not answering** (`joins` is only true after an explicit yes,
  `join_answered` stays false), the student is expected in class and absences count as usual. The vote
  email, the portal's vote and join cards, home banner and result, and the minute say "voted in favour" for
  the group vote, never "decided";
  otherwise the proposal closes and each student gets `email_template_student_walkout_result`.
  The joining email goes to every student of the call with portal access at that moment
  (`_ems_joining_lines`), not only to the vote's electorate.
- **Join** (`_ems_portal_join(partner, joins)`): while `joining`, changeable. Any student of the
  call answers, also one without portal access when the proposal was made (`has_portal` only limits
  the group vote, whose majority is counted over a fixed electorate; joining is each student's own
  decision, issue #830). A student given portal access while joining is open
  (`portal.wizard.user.action_grant_access` → `_ems_portal_access_granted`) gets the joining email
  at once if they have not answered yet. A minor on the walkout
  day (`_ems_is_minor`; no birth date counts as a minor) who joins gets `needs_ratification` and
  `ratification = 'pending'`, and their family is asked at once
  (`email_template_student_walkout_ratify`, not tied to school hours). Withdrawing clears it;
  joining again asks again. The emails and the portal say that it is a collective decision nobody can
  revoke, that the classes of that day do not count as absences and, to the family, that once
  answered there is nothing else to do.
- **Join through the tutor** (`ems.student_walkout.line.action_mark_join()` /
  `action_unmark_join()`, issue #839): for a student without portal access, or absent while joining
  lasts. Whoever may abort the proposal (`_ems_user_may_abort`), only while `joining` is open: marks
  a student who **has not answered** (`join_manually`), and removes only what the centre marked (back
  to unanswered). The student's own answer on the portal always takes over and is never overridden.
  Both paths write through `_ems_set_join()`, so a minor's family is asked the same way. Logged in
  the proposal's chatter; the buttons are on the form's Students tab.
- **Answer** (`_ems_portal_ratify(family, line, ratifies)`; `ratifies` is "I agree", portal `/my/vagues`, POST
  `/my/vagues/ratifica/<line>`): a family contact of the student (`_ems_family_contacts`) with portal
  access, only while `joining` (until `join_until`), changeable meanwhile. A "does not agree" is told to the
  student, for information (`email_template_student_walkout_ratification_refused`: their family will be
  told of each class they miss that day); a family that then agrees is told to the student too
  (`email_template_student_walkout_ratification_agreed`: no absence will be notified). A family with no portal access cannot answer, unless the
  centre marks it by hand (next item). The family sees the lines it was asked about
  (`res.partner._ems_walkout_family_lines`) and a banner on the portal home while one is pending.
- **Family agrees (by hand)** (`ems.student_walkout.line.action_ratify_manually()`, issue #840): for a family that
  cannot use the portal and asks the centre. Whoever may abort the proposal (`_ems_user_may_abort`:
  tutor, the chain above them, administrator) marks a `pending` answer of a minor who joins, from
  joining until the Head of Studies validates (`joining` or `closed`). A family's "does not agree" is never
  overridden. It sets `ratification = 'ratified'`, `ratified_by_id` = the staff member's contact,
  `ratified_manually` and logs it in the walkout's chatter; the family answering on the portal later,
  or the student withdrawing, clears `ratified_manually`. The button sits on the form's Students tab.
  Marked once the roll-calls of the day exist, their pending notice to the family is withdrawn
  (`_ems_refresh_walkout_notices`).
- **Saved, on the portal** (issue #844): after voting, saying whether one joins or answering as a family,
  the controller redirects with `?saved=<vote|join|ratified|refused>` and the page pops up what
  was saved and what comes next (`ems.portal_student_walkout_saved_modal`, opened on load by the
  public widget `static/src/js/frontend/walkout_saved_modal.js`, which also drops `saved` from the
  address). Once answered, the joining form and the family's buttons are folded under the answer, with
  a "Change my answer" button (Bootstrap collapse) while joining lasts.
- **Close** (`_ems_close`): renders the minute (`ems.report_student_walkout`, centre language), emails
  it to the Head of Studies right away (`email_template_student_walkout_head`: the walkout is a few
  days off, so not in the daily summary) and, when the group supports it (somebody joining or not),
  schedules the quiet task "Validate the student walkout"; the tutor gets a copy. The families are
  not told yet. Every student who joins is taken off the roll-calls of the day
  (`_ems_apply_walkout_lines`, see below). When it closes after joining, each student with portal
  access, and each one the centre marked, gets `email_template_student_walkout_join_closed`: whether
  they are on the list, that joining is no longer possible and that otherwise the absence is an
  ordinary one, justified the usual way (by the family of a minor, by an adult themselves). The join
  email, the join card, the result card and the family's page and email say the same. The Head of Studies (`_ems_head_users`) is `group.tutor_id.find_head_of_studies()`;
  with no tutor, every Head and Deputy Head of Studies; failing that, the academic administrators.
- **Abort** (`action_open_reject_wizard()` → `_ems_reject(reason, details)`) while `voting` or
  `joining` (`ABORTABLE_STATES`): `_ems_user_may_abort`, i.e. an administrator, or the tutor of any
  of `group_ids` or the chain above them (`user_acts_as_tutor`: Department or Seminar Chief, Head or
  Deputy Head of Studies, Director); with no tutor, any Head of Studies. Every student with portal
  access gets `email_template_student_walkout_rejected` and still sees the proposal and the reason on
  the portal; the tutor gets a copy; the Head of Studies a notice in their daily summary
  (`_ems_notify_aborted`, `ems.info_notice`).
- **Do not validate / undo the validation** (same wizard and method) while `closed` or `validated`
  (`VALIDATION_STATES`): `_ems_user_may_reject`, whoever may validate it. The students and the tutor
  are told, and so are the families that heard of it (`_ems_family_lines`: the ones asked for
  their answer and, when undoing a validation, the adults' families told of it), with
  `email_template_student_walkout_family_rejected`, whose text depends on `rejected_from_state`
  (aborted, not validated, validation withdrawn). The same goes for an abort. The classes of the
  walkout day of those who join become regular absences (`_ems_restore_walkout_lines` →
  `res.partner._ems_restore_not_expected_lines`, without telling the families of past days), and the
  validate task is removed.
- **Cancel** (`_ems_portal_cancel(partner)`): the opener or the group's delegates, while voting or
  joining. Only its managers keep seeing it (`res.partner._ems_walkout_calls`: the opener and the
  group's current delegate and sub-delegate, the same people as `_ems_is_manager`); the rest of the
  group no longer does. Nobody closes a phase by hand.
- **Validate** (`action_validate()`, issue #1039): a closed proposal the group supports
  (`_ems_has_something_to_validate`; nobody needs to have joined). Head of Studies / Deputy / Director in
  the tutor scope of every joining student (of every student of the proposal when nobody joined;
  `_ems_user_may_validate`, the same rule as justifying them), or an administrator. Justifies nothing: it
  marks the task as done and moves the proposal to `validated`. When nobody joined, nobody is told (no
  students, families or tutors). Otherwise every student with portal access gets
  `email_template_student_walkout_validated`, the family of each minor who joins (agreeing or not) and
  of each adult who joins and shares with it `email_template_student_walkout_family` (for information,
  nothing to do), and the tutor a copy. The justification reason `attendance_justification_reason_walkout`
  stays in the catalog for justifications made by hand (e.g. a whole group's strike day, issue #795).
  `_ems_validation_error()` returns why the current user cannot validate a proposal (or `False`) and is
  shared by `action_validate` (raises it) and `action_validate_selected()`, bound to the list only
  (server action `action_student_walkout_validate_selected`, Head of Studies and administrators): it checks
  each proposal on its own, validates those that apply and returns a notification naming the ones that do
  not and why. Abort, do not validate and undo the validation are not bulk actions: their wizard asks a
  reason for one proposal.
- **Student emails during school hours.** Every email to students goes through
  `_ems_mail_students`, which sets `mail.mail.scheduled_date` (Odoo's own mail queue sends it then)
  to `ems.group._ems_school_send_time()` of the student's main group (unless the proposal counts
  real hours from the proposal, see "When a phase starts"): now during its classes,
  otherwise the start of its next classes, skipping weekends, public holidays and school breaks
  (`resource.calendar.leaves._ems_holiday_dates`). The group's day is from its first to its last
  class of that weekday in its schedule (`resource.calendar.attendance.group_ids`): one search per
  group, not one per student. A group with no schedule gets it at once. The tutor's copy waits for
  the same moment; the minute and the family emails are sent at once.

---

## The roll-calls of the walkout day (issue #844)

| Moment | What happens to the session lines of the walkout day | Method |
|--------|------|------|
| Joining closes, the group supports it | Lines already taken of every student who joins: archived with `not_expected_reason = 'walkout'` (not those with strikes) | `ems.student_walkout._ems_apply_walkout_lines()` |
| A roll-call of that day is taken afterwards | The student starts off it with the reason | `res.partner._ems_not_expected_reasons()` (override in `student_walkout_attendance.py`, one search per roster) |
| The teacher puts a student back (they came) | Active, reason cleared | `ems.attendance_session_line.write()` (#644) |
| The teacher removes them again (put back by mistake) | Any reason that still applies comes back with it (also an expected withdrawal or a convalidation), and so does its notice | `write()` → `_ems_current_not_expected_vals()` |
| Not validated, or validation undone | Back on the roll-call as absences, families of past days not emailed | `_ems_restore_walkout_lines()` |

**Who is told.** Archived lines are left out of reports and notifications (#537), with one exception:
a line off the roll-call for a walkout its student joins as a **minor whose family has not said it
agrees** is notifiable (`ems.attendance_session_line.status_is_notificable()` →
`_ems_unratified_walkout_lines()`, one search per day). The session's creation collects its archived
lines too, so the notice is created with the usual delay and cancelled or rectified like any absence's
when the teacher puts the student back. `ems.attendance_issue_status.not_expected_reason` keeps a copy
of the reason, and `mail_attendance_issue_status_family` / `_student` then say, for information only,
that the student did not attend that class because they joined the collective decision not to attend
class of their group, that the school must tell the families of minors, and that it is neither an
absence nor a sanction. The tutor's daily summary shows it as such. The roll-call label adds "the
family has not said it agrees: it will be told", so the teacher knows.

**Cost.** Creating a session adds one indexed search on `ems_student_walkout_line` (by student, joined
to its walkout's date and state) for the whole roster, plus one more per day when there are archived
walkout lines to check; closing a walkout, two searches on the session lines of its day for the whole
call, then one write per line found (a group of 30 with 6 classes: at most 180 writes, once).

The calendar of a proposal reads the school days once per request. Measured on a development copy of
real data (issue #839, `odoo shell`, cold): the slider 4-21 ms and 4-9 queries for a walkout up to
30 weeks ahead, the new proposal form 7-8 ms, the settings example 7-12 ms, a "too late" refusal
17-22 ms.

---

## Access control

The **Student walkouts** menu (Student's Attendances) is shown only to who can read a call: `ems.group_tutor` (which Department or Seminar Chief, Head or Deputy Head of Studies and Director imply) and the administrators. A teacher who tutors no group would only see an empty list (issue #840).

Portal users have no ACL on these models: the controller works with `sudo()` and always takes the
student from the logged-in user (`request.env.user.partner_id`, `contact_type == 'student'`). A
family only answers, for the lines of its own children it was asked about.

| Role | Read | Abort (voting, joining) | Validate, do not validate, undo | Rejection reasons |
|------|:----:|:--:|:--:|:--:|
| Tutor, Department / Seminar Chief (the chain above, `tutor_scope_user_ids`) | ✓ (their groups) | ✓ (and mark a joining by hand) | — | read |
| Head of Studies / Deputy Head of Studies / Director | ✓ (their branch, tutor scope; every group with no tutor) | ✓ | ✓ | read, write, create |
| Administrator (`ems.group_academic_admin`, `base.group_system`) | ✓ (all) | ✓ | ✓ | all |

Reading comes from the record rules `rule_student_walkout_tutor_scope` and, for a group with no
tutor, `rule_student_walkout_no_tutor` (Heads of Studies). The wizard is open to every teacher; who
may act is checked in `_ems_check_reject`, and the proposal is written with `sudo()` afterwards.

**The administrator is at the top** (`ems.base.get_user_is_top_admin()`: `base.group_system` or
`ems.group_academic_admin`): both abort, validate and undo, outside the hierarchy.

Nobody edits a proposal or its lines by hand in the backend: they come from the portal and the
proposal's own methods.
