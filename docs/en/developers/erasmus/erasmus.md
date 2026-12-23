# Erasmus+ calls and applications

Issues #682 (umbrella), #683 (phase 1: calls and applications), #684 (phase 2: scoring and
interviews), #685 (phase 3: resolutions, claims and place offers), #686 (phase 4: the staff
call) and #687 (phase 5: mobility preparation). Design of the whole project: in the body of issue #887.
This page describes what is implemented. Group mobilities (KA121-VET, issues #701-#704) are in
[group_mobility.md](group_mobility.md).

The centre publishes a yearly Erasmus+ call for its vocational training students (CFGM/CFGS, any
year). Students apply from the portal (`/my/erasmus`), upload the documents the call asks for and
follow their application; the Erasmus team checks the requirements and the documents, asks for
corrections (subsanation) and admits or excludes each application, then scores the admitted ones (record average, interview,
languages, fewer opportunities, first mobility, conduct warnings) and ranks them per modality.
The resolutions, approved by the Erasmus coordinator, are published on the portal, claims are recorded, and the places are
offered to the selected and, when one is renounced, to the next reserve. The centre's vocational
training staff apply to their own call from the backend (see "Staff in the backend"); a panel rates
their mobility plans (see "Staff call"). Once a place is accepted, the mobility is prepared in EMS: destination,
host entity, documents and checklist (see "Mobility preparation" at the end).

## Models

```mermaid
erDiagram
    ems_erasmus_call ||--o{ ems_erasmus_call_modality : "modality_ids"
    ems_erasmus_call ||--o{ ems_erasmus_call_project : "project_place_ids (staff)"
    ems_erasmus_call_project }o--|| ems_erasmus_project : "project_id"
    ems_erasmus_call ||--o{ ems_erasmus_call_document : "document_ids"
    ems_erasmus_call ||--o{ ems_erasmus_application : "application_ids"
    ems_erasmus_call_modality }o--o{ ems_level : "level_ids"
    ems_erasmus_application }o--|| res_partner : "partner_id (student)"
    ems_erasmus_application }o--|| ems_erasmus_call_modality : "modality_id"
    ems_erasmus_application ||--o{ ems_erasmus_application_document : "document_ids"
    ems_erasmus_application_document }o--|| ems_erasmus_call_document : "call_document_id"
    ems_erasmus_application_document }o--o{ ir_attachment : "attachment_ids (every version)"
```

| Model | Purpose |
|---|---|
| `ems.erasmus.call` | One call: who applies (`audience`: students or staff), course, dates (`date_open`, `date_close`, `subsanation_deadline` set when the corrections are asked for, `subsanation_days`), the published call PDF, the text shown on the portal, state. |
| `ems.erasmus.call.modality` | A selection list with its own places (GM, GS): places, the **levels** whose students compete in it, and the project kind (KA121-VET / KA131-HED), computed from the levels (issue #767: CFGS and EFPS on KA131-HED, any other level on KA121-VET; stored). Students' calls only (issue #772). The real destinations are `ems.erasmus.destination` lines. |
| `ems.erasmus.call.project` | Issue #772: a staff call's places paid by one project (`project_id`, `places`, unique per call; `assigned_count`: the call's non-cancelled mobilities on it, one `_read_group`). Field `project_place_ids` of the call, `groups` Erasmus team and admin, ACL for those two only: the rest read the total through `_ems_places()` (sudo). Not copied with the call (each year has its projects). |
| `ems.erasmus.call.document` | A document the call asks for: required, optional or required for minors; confidential (only the Erasmus team sees it). |
| `ems.erasmus.application` | One student's application to one call (unique per call and student). |
| `ems.erasmus.application.document` | The files uploaded for one document of the call, with the team's review. |

The modalities and documents are copied when a call is duplicated, so next year's call starts
from this year's.

**Who can apply is decided by the modalities, not by code:** a student can apply when the level of
their main group is in one of the call's modalities, and that modality is the application's. Any
year of the cycle.

## Call states

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> published: Publish (needs a modality and a required document)
    published --> draft: Back to draft (no application submitted yet)
    published --> closed: Close applications
    closed --> [*]
```

A published call is shown on the portal to every student who can apply to it. Applications are
accepted only while it is published **and** the company's local time is between `date_open` and
`date_close` (`is_accepting`, computed with `ems.datetime_utils`, never the browser's clock).
Closing turns every application still in draft into *Not submitted*.

**Phase (issue #785).** `state` only says whether applications are taken; the call list and the cards
show `phase`, a stored compute on `state`, the published resolutions and the
offers' state: *Draft* and *Published* as the state; once closed, *Scoring* until the provisional
resolution is published (the admission list is still part of it), *Resolution* until the
definitive, then *Offers* while an offer waits for an answer and *Places assigned* (key `finished`)
when none does: the students may still be choosing their destination, so it doesn't say "Finished"
(C23, 2026-11-13). A place offered to a reserve later moves it back to *Offers*. Business rules keep reading `state`.

**Closing is automatic (issue #1000).** The scheduled action *EMS: Erasmus+, close the calls and
update their next step* (`_cron_call_path`, hourly) runs `action_close` as superuser on every
published call whose `date_close` has passed, and logs it in the call's chatter. Until then, a
deadline that passed without anybody clicking *Close applications* left the drafts unmarked and the
average and warnings unsaved (the 2026 student call: deadline 29/11, closed by hand on 06/12). It is
the one exception to "EMS never changes phase by itself": closing has no decision in it. *Close
applications* stays in Actions, to close earlier by hand.

### The call's path (issue #1000)

Whoever coordinates opens the call and sees where it is and what comes next, as the applicants
already do on the portal (`_ems_portal_progress`). The form shows, above everything else:

- **The six phases in one bar** (`steps_rail_html`, as the mobility's; no status bar: whoever doesn't
  read the path sees the phase as text under the title).

- **Ara toca / Next step:** the current step, why, its deadline and **one button** (the native
  button of that step's action, visible only while that step is the current one and only to the
  Erasmus team; the Head of Studies reads the path without buttons).
  The path's fields (and the view block) are limited to the Erasmus team, the academic administration the
  Head of Studies (the Director too) and the Secretary's office (`PATH_READERS`), so another reader of the call can't read its counts by RPC either.
  The hourly job that closes the calls writes their history and the team's tasks in the centre language.
- **The steps** (folded under "Every step" in the blue block), grouped in blocks (`<details>`: done blocks folded with ✓, the current one open,
  the next ones greyed): each with its count ("3 of 28"), its deadline (red when overdue or waiting
  for somebody else, saying whom) and a "?" link to its section of the user manual
  (an anchor `step-<key>` in the three languages, in the manual of `_ems_steps_manual_page`: the call's,
  the individual mobility's or the group mobility's; `TestErasmusStepManuals` checks they exist).
- The call list has a **Next step** column.

### The call's form (issue #1065)

Head (icon, `card_name`, `card_context`: kind of call and course, or the call's name when two calls of
one audience share a course; "Actions" on the same line), the bar, the blue block (`step_title`, `step_text`,
deadline, the step's button) and three folded lines:

| Line | Summary | Holds |
|------|---------|-------|
| Applications (not on a new call) | `applications_summary` (path readers only) | the links to the applications, mobilities, offers, claims, resolutions, ranking and interviews or plan ratings, each with its count |
| Configuration | `config_summary`: "Open until ...", "Closed on ..." | name, settings, calendar and every tab |
| Call history | fixed text | the chatter |

The warnings (date order, ties, identity documents, offers, projects) stay outside the folds.

**The chatter's fold.** Odoo moves a `<chatter/>` out of the sheet unless it is its direct child, so it cannot
be inside a `<details>`: the line is a `<details>` with a summary only, and SCSS hides the chatter after it
while it is closed.

**`erasmus_folds.js` (why not native).** A view cannot set `open` on a `<details>` from the record's values, and
Odoo has no folding block. The small `FormRenderer` patch, only on `.o_ems_erasmus_path` forms, opens (1) the
folds around a field the save refuses (`.o_field_invalid`), and (2) once per record, the fold holding
`.o_ems_fold_open` (a draft or new call's configuration).

**Primary button.** While the top bar is Erasmus+'s, `.btn-primary` is the programme's blue
(`erasmus_navbar.scss`), dialogs included.

```mermaid
flowchart LR
    subgraph prepare[Prepare]
        publish
    end
    subgraph open[Open]
        committee[committee, reminder] -.-> applications[wait for the closing]
        announce[announce, optional] -.-> applications
    end
    subgraph admission[Admission]
        corrections --> admit --> admission_list
    end
    subgraph scoring[Scoring / Rating]
        average --> interviews --> score
        panel --> ratings --> merits
        draw
    end
    subgraph resolutions[Resolutions]
        provisional --> claims --> definitive
    end
    subgraph places[Places]
        free_place --> offers --> destinations
        offers --> projects
    end
    prepare --> open --> admission --> scoring --> resolutions --> places
```

Students: `average`, `interviews`, `score`, `destinations`. Staff: `panel`, `ratings`, `merits`,
`projects`. The rest, both.

**Why not native.** Odoo 18 has no per-record steps with counts and deadlines: the status bar only
shows the phases (one value of a selection), and the onboarding panels (`onboarding` module) are
per company, not per record. `board_stepper` (EMS's own evaluation boards widget) is for the boards'
fixed steps, edited by the user. So the path is an abstract model, `ems.erasmus.steps.mixin`
(`models/erasmus/steps.py`), and the call implements its steps, with no JavaScript: a computed
HTML field and native buttons.

**How it works.**

- `ems.erasmus.call._ems_steps_by_record()` returns, for every call of the recordset, its list of
  steps: `key`, `block`, `label`, a raw state (`done`, `pending` or `skip`), the `text` of what to do,
  `count`/`total` and the `count_text` shown, the `deadline`, `by` (who else has to act, if not the
  team) and `action` (the method of its button). Its counts come from a fixed number of grouped
  queries (`_ems_step_data()`: applications by state and scoring flags, plan ratings, resolutions,
  claims, offers, documents to correct, identity documents missing), the same for one call's form or
  the whole list (`test_the_list_does_not_query_per_call`).
- The mixin resolves the states (`_ems_resolve_steps()`): the first pending step is the current one
  (`now`; `blocked` when it waits for somebody else, `late` when its deadline has passed); the later
  pending ones are `todo`, or `late` when their deadline has passed, but they never take the button:
  the order of the process decides. A step marked `optional` (the notice of the open call, sent from
  Actions) is `optional` while pending and never the current one, so an open call's next step is
  *Wait for the closing (date)*, blocked by the closing date. `skip` steps are not shown (no
  corrections step when nothing is to correct, no draw without ties, no free place step without a
  free place).
- A step marked `reminder` (the committee's minute, issue #1045) never stops the process either: it is `todo`, `late`
  or `blocked` by itself, whatever the order says. It takes the *Next step* card only while the current step waits
  for somebody else, keeps its own task (`_ems_sync_step_tasks`) and, when the call's row is about another step, its
  own row in "Inici". `link` ((url, text)) shows what a step is about, here the minute.
- Colours: red (`late`) is overdue and the team's to take; blue (`blocked`) waits for somebody
  else. A legend under the blocks and the badges' tooltips say so.
- The steps are built as superuser (`call.sudo()._ems_call_steps`): they read draws, destinations
  and the panel, which a reader such as the Secretary cannot, and are only counts and flags of a call
  they already read. The buttons still check the user (`_ems_check_manager`).
- Fields: `step_key`, `step_label`, `step_state`, `step_text`, `step_deadline`, `step_action`
  (empty for whoever is not in the Erasmus team) and `steps_html`, all non-stored.
- **A task for the current step.** `_cron_call_path` keeps one activity (*Erasmus+ call step*,
  `ems.mail_activity_erasmus_call_step`) per member of the Erasmus team on each call whose current
  step is the team's (`now` or `late`, with a button), due on its deadline (today if it has none),
  with the step in its summary (`mail.thread._ems_sync_user_tasks`, which closes the old ones when
  the step changes). A step waiting for others (the panel, the applicants) gives no task.

**The buttons.** Each step's action is the one Actions already has, with its `confirm=`, `groups=`
and `help=`, plus these:

| Step | Button | What it does |
|---|---|---|
| `admit` | `action_admit_ready` | `action_admit_bulk` on every *Submitted* application: admits the ready ones, says why the others were not. |
| `admission_list`, `provisional`, `definitive` | `action_ems_open_admission_list`, `action_ems_open_provisional`, `action_ems_open_definitive` | Opens that list's draft, already prepared: creates it if missing and runs `action_prepare`. Publishing stays on the list, with its confirmation, and only the coordinator does it. The path never publishes. |
| `applications` | none | Closed by the scheduled action (*Actions > Close applications* closes earlier, with a confirmation). |
| `announce` | none (optional step) | Sent from Actions while the call is open. |

The call's **Resolutions** tab does not add lines by hand: each list is created from its step
(a rectification, from the Resolutions list). On the admission list the columns *Rank* and *Score*
are hidden (`column_invisible="parent.kind == 'admission'"`).

**Missing identity documents** are shown on the `admission_list` step (blocked, *by the Secretary*,
with how many): without them the list cannot be prepared (`_ems_check_can_prepare`).

### A call's applications in tabs (issue #1065)

`action_view_applications` (the path's step button and the call's "Applications" button) opens
`view_erasmus_application_kanban`, one line per application (name, group and what is missing or its
state), with the full list (columns, grouping by modality for students, search, selection, batch
actions) one click away in the view switcher, and the native breadcrumb and form pager. The menu
action `action_erasmus_application` is unchanged.

The tabs are one server definition, `review_group` (non-stored, searchable,
`models/erasmus/application_board.py`), only for `submitted`/`subsanation` applications, so drafts
and decided ones only show under "All":

```mermaid
flowchart TD
    A[submitted / subsanation] --> B{documents waiting for review, or<br/>corrections still to request after closing?}
    B -- yes --> R[To review]
    B -- no --> C{subsanation?}
    C -- yes --> W[Waiting]
    C -- no --> D{_ems_admit_blocker empty?}
    D -- yes --> OK[Ready]
    D -- no --> E{documents returned or missing?}
    E -- yes --> W
    E -- no --> R
```

The call opens on the first non-empty of To review, Ready, Waiting (`search_default_tab_*`), or All.

| Who | Sees the tabs | "Admit the N ready ones" |
|---|---|---|
| Erasmus+ team, academic administrator | yes | yes (`ems_admit_ready`, checked server-side) |
| Other readers of the call's applications | yes | no (`AccessError` by RPC) |

`ems_admit_ready(call_id)` finds the ready set again on the server and runs the list's
`action_admit_bulk` on it: same checks, task handling and messages. The button asks for confirmation first; the list's action does not.

The `ems_erasmus_applications` js_class (`static/src/js/backend/erasmus_applications.js`) exists
because Odoo has no tabs with counts over a view: it adds the title, the pills and the button above
its own kanban, and the pills only toggle the search view's `tab_*` filters.

### A call's ranking (issue #1065)

The call's "Ranking" button (`action_view_ranking`) opens a kanban (`view_erasmus_ranking_kanban`), with that kind of call's list of criteria in the view switcher (grouped by modality for students through `default_group_by`). The menu's ranking of all calls is unchanged.

- The lines follow `rank`, then the total. The position is `rank`, empty while the ranking is incomplete.
- `ranking_line_result` shows the state once decided. For an admitted application it reads `ranking_result` (the rules that prepare the resolution) only when the score is complete, there is no tie and the places are set; otherwise "Score incomplete", "Tie" or the state.
- `ranking_places_line` is filled on the application ranked at the number of places; none when the places are not set or a tie crosses the last place.
- `ems_ranking_board(call_id)`: the modality tabs (none for a staff call or one modality) and `can_prepare`, true when the user manages applications and the call's `step_action` is `action_ems_open_provisional`. The button calls that same method.
- Staff points stay hidden as elsewhere (`scores_hidden`).

The js_class `ems_erasmus_ranking` is custom because Odoo has neither tabs with counts over a view nor filters built from a call's own modalities: its model adds the chosen modality to the search's domain. The header (`erasmus_board_header.js`, template `ems.ErasmusBoardHeader`) is shared with the applications' tabs.

Cost: the board is one grouped count plus the call's steps; the lines take the same number of queries for 2 or 12 applications (tested).

### Deadlines from the closing date (issue #767)

Three deadlines after closing are filled in by EMS from `date_close` (`_ems_deadlines()`, the
same for students' and staff calls): that many days after the closing day (`DEADLINE_DAYS`:
interview/evaluation 14, claims 19, acceptance 25), at 14:00 in the centre (`DEADLINE_HOUR`,
`_ems_at_deadline_hour()`), moved to the next school day when that day is a weekend, a public
holiday or a school break (`resource.calendar.leaves._ems_nth_school_days()`, shared with the ex
officio withdrawal circuit, which reads the holidays once for the three deadlines). `create()` fills
the ones not given.

**Moving a date moves the ones after it (issue #1003).** `CALENDAR_DATES` is the chain: closing,
corrections, interview/evaluation, claims, acceptance (opening moves nothing). `_ems_moved_dates()`
gives the new value of the ones after the one moved: the same number of days later or earlier, each
at its own hour (`_ems_shift_dates()`, to the next school day if needed). When the closing date moves,
a deadline still empty or as EMS had filled it in is filled in again from the new date instead. A
date set for the first time moves nothing.

- In the form, `_onchange_calendar` does it for any of them. `calendar_before` (non-stored, invisible)
  holds the dates the form showed before the change, so that moving several before saving works; the
  form is saved as shown (`web_save` sets `ems_calendar_as_shown`, so `write()` moves nothing again).
- Any other `write()` only follows the closing date.
- **One default hour:** a date typed without an hour (00:00), or picked for the first time with the hour
  the calendar proposes (the current one, `_ems_default_hour()`), is set at `DEADLINE_HOUR`, the closing
  date included. Any other hour is kept.

The corrections deadline is not one of them (issue #979): it is set when the corrections are asked
for (see *Corrections* below), so it stays empty until then (the form says "Set when asking for the
corrections") and closing never touches it. Setting it for the first time, or when asking for the
corrections, moves none of the later deadlines; once set, it moves with the closing date.

`date_order_warning` (non-stored) lists the dates out of the process order (`PROCESS_DATES`:
open, close, corrections, then the three deadlines), each against the first earlier step that comes
after it: it is also what tells the team when a corrections deadline ends after the interview one.
Each date is named as the form names it (`_ems_date_label()`): in a staff call, the interviews'
deadline is the commission's.
The form shows it as a warning above the settings; saving is not refused, since a deadline is
sometimes moved on purpose (e.g. the claims one brought forward once every claim is answered).

`reminder_days` is 3 by default; it is not in the call's form, only in the notice wizard.

### Settings fixed once published, and reusing a call (issue #1003)

What people applied with cannot change once the call is published: `CONFIG_FIELDS` of the call, its
modalities (but `places`) and its application documents. `_ems_check_config_open()` refuses it in
`write()` and, for the lines, in the abstract model `ems.erasmus.call.line` (`create`, `write`,
`unlink` and `_update_field_translations`, which skips `write`); only `env.su` lifts it, never a
context key. `_ems_config_calls()` says which lines count (a document of another `stage` is the
mobility's) and `_ems_config_free` which fields stay open. `validator_ids`, the panel, the places, the
calendar and everything of the mobility stay editable. To correct a mistake: *Back to draft*, while
nobody has submitted.

`copy_data()` reuses a call for another course: every date moves by the same number of whole weeks
(`REUSE_SHIFT`, 52, as many times as it takes to close after today, so each keeps its weekday), the
course is the one the new opening date is in, and the rules' PDF, modalities, documents, panel and the
other lists are copied. Applications, interviews, resolutions, the corrections deadline and the
notices are not.

**Replacing the rules** (issue #1045, `models/erasmus/call_rules.py`): *Actions > Replace the rules*
(`action_replace_rules`, `ems.erasmus.call.rules_wizard`; Erasmus team and administration, any state but draft) is the
only way to change `rules_document` or `description` of a published call. `_ems_replace_rules()` requires a reason and a
real change, checks that the file is a PDF, writes as superuser (what `_ems_check_config_open()` lets through) and posts
a note with the reason and the previous PDF and text attached. It checks the role and the state again, so an RPC call
gets no further than the window. Nobody is notified, and the window says so.

**Copying the applicants' emails** (issue #1045, `models/erasmus/call_emails.py`): *Actions > Copy the applicants'
emails* (`ems.erasmus.call.emails_wizard`) shows `_ems_erasmus_email()` of everybody past draft (`NOT_APPLIED` out,
the excluded in), once each, and names whoever has none. EMS sends nothing: the copy button is Odoo's
`CopyClipboardButton`.

### The evaluation committee and its minute (issue #1045)

`panel_ids` (`ems.erasmus.call.panel`) is the evaluation committee of **both** audiences: the default evaluators of the
interviews' wizard for students, who rates every plan for staff. The tab shows once the call is published, and a new
call starts with the latest one's of its audience, without whoever has left the centre (`_ems_proposed_committee`).

`models/erasmus/committee.py` adds the minute that names it: `committee_minute_id`, an `ems.minute` of the kind
*meeting*, held by email (issue #822).

```mermaid
stateDiagram-v2
    [*] --> to_prepare: call published (committee_asked)
    to_prepare --> draft: Prepare the minute, or link one
    draft --> meeting: the team opens its thread (the only thing that emails)
    meeting --> to_approve: finished and sent for approval
    to_approve --> approved: step done
```

- `action_prepare_committee_minute()` creates it as the user, in the centre's language, with the members convened, the
  four items of the agenda and a deadline of `ANSWER_DAYS` school days. It locks the call's row, so two clicks give one
  minute. **It never opens the thread.** No applicant is named in it.
- The type is the first generic one the user can start with a section of the kind `requests` (what a meeting by email
  needs); with none, the error says whom to ask.
- Members without an employee record or a work email are named in a warning and in the call's history.
- When the committee changes, a draft minute held by email follows it (`_ems_sync_committee_minute`: the convened and the
  item with their names, unless rewritten by hand); an open one is not touched and `committee_difference` says who differs.
- `committee_asked` is set on publishing: a call published before this field existed shows the step as optional, with no
  task. The step's deadline is the closing date.
- **Access.** Preparing, linking and seeing the minute's field: the Erasmus team and the administration (`PATH_READERS`
  read it). Writing a minute needs what `ems.minute` asks for (a teacher): `can_write_minutes` hides the button from any other
  member of the team, and the step says whom to ask. Being a member gives no access to the call.

### Notice of the open call and reminder before closing

Publishing tells nobody. `action_announce` opens the `ems.erasmus.call.announce` wizard (Erasmus
team only), which counts the recipients and calls `_ems_send_announce()`; the hourly cron
`ir_cron_erasmus_remind_closing` (`_cron_remind_closing()`) sends the reminder. Both go through
`_ems_announce()`, which tells each recipient the way their audience is reached (issue #802).
Every Erasmus+ cron runs in the centre language (`models/erasmus/ir_actions_server.py`, see "Automatic notes"
below):

| | Notice | Reminder |
|---|---|---|
| Triggered by | the Erasmus team, from the call (any number of times) | the cron, once per call (`reminder_date`) |
| When | while published and not closed (before `date_open` too) | from `reminder_days` days before the closing day (local), from 9:00 (`REMINDER_HOUR`), while `is_accepting`, and only if `announce_date` is set |
| To | `_ems_eligible_partners()` | the same, minus the partners with an application not in draft |
| Students' call | `email_template_erasmus_call_open`, to the school address | `email_template_erasmus_call_reminder`, to the school address |
| Staff call | an `ems.info_notice` on the call, for the daily summary | the same |
| Recorded in | `announce_date`, `announce_count`, chatter | `reminder_date`, `reminder_count`, chatter |

`_ems_eligible_partners()` mirrors the portal's rule (`res.partner._ems_erasmus_calls()`) in the
other direction, for the whole centre in a few queries: students whose main group is of a modality's
level (conduct warnings rule nobody out); staff, the internal users of the teachers of
`staff_level_ids` plus `validator_ids`.

- **Students' call:** the email goes to the student's school address (`res.partner._ems_erasmus_email()`),
  the one they read every day and sign in to the portal with.
  `_ems_announce()` renders the template once per language (`send_mail` for the first recipient)
  and creates one `mail.mail` per recipient with the same values, so nobody sees another address.
  Students without a school address get nothing and are counted in the wizard ("Without a school
  email address"). Families never receive these emails.
- **Staff call:** never an email on the spot. The notice asks for no action and isn't urgent, so,
  following the daily summary rule (see [Daily summary](../shared/daily_summary.md)),
  `_ems_announce_to_staff()` queues an `ems.info_notice` on the call for each recipient's next
  daily summary, written in their language with the closing date and where to apply (Erasmus+ >
  My participation > Staff calls). The summary links the call; `get_formview_id()`
  (`staff_backend.py`) opens it in the staff's own form for whoever can apply and doesn't manage
  the calls.

The first notice of each call is also recorded as a diffusion action (`quality.py`, channel
"Email from EMS", which covers the daily summary too); the reminder is not.

## Application states

```mermaid
stateDiagram-v2
    [*] --> draft: first save on the portal
    draft --> submitted: Submit (every required document uploaded)
    submitted --> submitted: edit and submit again (until date_close)
    draft --> not_submitted: call closed
    submitted --> subsanation: Request corrections (team)
    subsanation --> submitted: applicant uploads and submits again
    submitted --> admitted: Admit (team)
    submitted --> excluded: Exclude (team, with a reason)
    subsanation --> excluded: Exclude
    admitted --> submitted: Undo the admission
    excluded --> submitted: Undo the exclusion
```

- The state only changes through these actions (`write()` refuses a direct change).
- **Submit** checks that every required document has a file (documents required for minors only
  when the applicant is a minor) and emails a receipt listing the files
  (`email_template_erasmus_application_submitted`), with a copy to the family when EMS keeps it
  informed (a minor's, `_ems_mail(family_copy=True)`). Each new submission sends a new receipt. A
  new students' call asks for no family authorisation to apply: the family is informed by that copy
  and signs the commitment letter once the place is accepted.
  The receipt never names a confidential document, in anybody's copy
  (`_ems_mail_received_documents`): it says how many were received, so it is still a proof.
  It (and every document list in an email, `_ems_mail_document_list`) shows only the files
  that count (`ems.erasmus.application.document._ems_current_files()`): every file, or only the
  newest of a call document with `single_file` (the default; unticked for the language
  certificates), and a link by its address (`ir.attachment._ems_erasmus_labels()`).
- **Request corrections** (see *Corrections* below) needs a closed call without the admission list
  and at least one document marked *Needs changes* or a required document missing; it emails the
  list and the call's `subsanation_deadline` (`email_template_erasmus_application_subsanation`).
  Those lines get `correction_requested`;
  until the deadline the applicant can upload to them only (not change the answers, nor other
  documents) and submit again, which clears the flags. Submitting a correction schedules a to-do
  for every member of the Erasmus team (`_ems_ask_review`, `call._ems_erasmus_team()`: the
  `ems.group_erasmus` internal users), so it shows in their daily pending-tasks digest; admitting,
  excluding or asking for corrections again marks it done.
- **Admit** needs an applicant who still meets the call's requirements (`_ems_still_eligible()`,
  below), every required document *Valid* (except the evidence of fewer opportunities once the team
  has decided `fewer_opportunities_check`, Yes or No, issue #978: a grant still being processed;
  the field is in `STAMPED_FIELDS`, so who and when is kept) and, in a students' call, no conduct block (below). A line is never *Valid* without a file (`_ems_has_files()`: one of the
  participant's, or of the team for a document the team provides), from the button or from the
  list's own field (`write()` in `document_review.py`). A staff applicant can't submit
  (`action_submit`) without a DNI/NIE or passport in their employee file (`_ems_identity_document()`,
  issue #999): their form and its dialog warn first (`staff_identity_missing`) with a button to My
  Profile (`action_staff_open_profile`, `res.users.action_get()`), where they write it themselves
  (EMS's own "Private Information" carve-out, `models/employees/user.py`). If it is removed after
  submitting, admitting still admits but warns the team (sticky notification and a chatter note),
  and the call shows `identity_missing_count`, the admitted applications without one (any audience),
  since the resolution lists cannot be prepared without it. The list's **Admit** (`action_admit_bulk`, a server action bound
  to the list only, since the form has the button) runs the same checks (`_ems_admit_blocker()`, whose reason names each pending
  document with its `file_state` label, plus how to let the fewer opportunities evidence through) on
  every selected application in *submitted*: it admits the ready ones and returns one notification
  with how many were admitted and each blocker of the rest, instead of failing on the first one;
  applications in any other state are only counted. Preparing a resolution with an incomplete score names, per person,
  what is missing (`_ems_score_missing()`: `_ems_score_missing_keys()` named by
  `_ems_score_missing_labels()`, one or two words each, the same text as the lists' **Missing**
  column, `score_missing`, issue #999). **Exclude** needs the exclusion reason. It also deletes the
  application's evaluations still to score (interviews, plan ratings) with their to-dos, and, once
  the admission list is published (e.g. not attending the interview), emails the reason
  (`email_template_erasmus_application_excluded`) instead of leaving it for the next list; the
  portal's "what to do now" box shows the reason too.
- Emails go to the applicant's Erasmus+ address, `res.partner._ems_erasmus_email()`: a student's
  school address (`student_email`, never the personal one, adriamt 2026-11-09, issue #802), anybody
  else's `email`. Every Erasmus+ email to a student goes through it (`_ems_mail()`, the call's
  notice and reminder, the satisfaction survey), except the electronic signature request, which
  `sign_oca` sends with `message_notify` to the signer's main `email` (the participant can also sign
  from the portal). The family gets its copies at its own address (a copy only of the place offered and of
  the answer to it, see *Place offers*, whenever EMS keeps it informed about the student: a minor, or
  an adult who authorized sharing with the family, `res.partner._ems_informed_recipients()`, the same
  rule as convalidations); a recipient without one is noted in the chatter.
- Issue #999: an email of the application's steps (`MAIL_COPY_MODELS`: the application, a resolution
  line, an offer, a claim) is filed on the application (`model`/`res_id` of the outgoing mail) and
  not auto-deleted, so Odoo's own `email_outgoing` message stays in its chatter with subject and
  body: the proof of what was sent and when. Native first: no note of our own; about 240 a year. A
  mobility's emails (weekly reminders) keep their template's own `auto_delete`.
  Their reply-to is whoever on the team caused the email (`_ems_reply_to()`), else the centre's
  Erasmus+ mailbox, `res.company.erasmus_contact_email` (Settings > Center Data > Erasmus+, the same
  for every call; it defaults to the centre's address, like `google_ws_domain`, so an upgrading
  installation gets it too), for the receipts and reminders sent with nobody of the team behind them.

## Corrections (issue #979)

Two phases, as art. 9 of the rules says:

- **While the call is open** there are no formal corrections: a submitted application stays
  editable (`_ems_portal_editable()`), the portal shows each line marked *Needs changes* in red with
  its comment, and a new upload puts it back to *Pending review*. Marking a line sends nothing.
  **Tell the student/teacher what to correct** (`action_notify_changes`, in the form's Actions; `action_notify_changes_bulk`,
  a server action bound to the list) sends one email per application
  (`email_template_erasmus_document_needs_change`) with every line marked *Needs changes*
  (`_ems_documents_to_change()`), its comment and the closing date. It needs an open call, a
  submitted application and a comment on every one of those lines; otherwise the form refuses and
  the list skips that application and says why (`_ems_notify_changes_blocker()`).
- **After closing**, one request for everybody with one deadline. **Request corrections** is on the
  call (`ems.erasmus.call.action_request_subsanation`, closed and no admission list published,
  `has_admission_list`), on the list (`action_request_subsanation_bulk`) and on the form; the three
  ask the applications in *submitted* with documents to correct (`_ems_subsanation_blocker()`, the
  list skips the rest and says why). The deadline is the call's `_ems_subsanation_deadline()`: the
  `subsanation_deadline` set, if still to come; otherwise `subsanation_days` school days from today
  (3 by default, a field so that the rules can change it without a release; at least 1), at
  `DEADLINE_HOUR`, written on the call (tracked). Nobody gets a deadline of their own, whatever the
  button or the moment. While the call is open, the form hides the button (`can_request_subsanation`)
  and the list explains it.

The list actions share `_ems_split_ready()` (the applications with no blocker, and the reasons of
the rest; the list's **Admit** too) and `_ems_bulk_notification()`.

What keeps it from being overlooked:

- `documents_to_correct` (stored, recomputed only when the application's own lines change):
  how many lines `_ems_documents_to_correct()` gives in *submitted* or *corrections requested*;
  the list's *To correct* column and the *With documents to correct* filter (in SQL).
- `corrections_not_requested` (non-stored): after closing, a submitted application with lines
  marked *Needs changes* without `correction_requested`; the form shows a warning on top.
- `subsanation_expired` (non-stored): corrections requested and the deadline passed
  (`not _ems_subsanation_open()`); the form shows a warning with **Fill in the reason**
  (`action_fill_exclusion_reason`), which writes "Has not corrected [documents] within the
  deadline." in the exclusion reason, still editable. Excluding stays by hand.

## Documents

Every upload adds an attachment to the document line; earlier files are never removed, so every
version stays. A new upload puts the line back to *Pending review*. The team marks each line
*Valid* or *Needs changes* (with a comment the applicant sees on the portal).

### Viewing files, confidential ones view only (issue #845)

Every file field of the Erasmus+ views uses the `ems_attachments` widget (eye: Odoo's file viewer;
download; remove while editable). Odoo's stock `many2many_binary` is not used in
`views/erasmus/`. The call's Bases PDF is a single `Binary` field with its own pencil, download and
bin, not a many2many, and is left as it is.

A document whose own `confidential` field is set (`ems.erasmus.application.document` and
`ems.erasmus.project.document`; the view must carry that field, as `column_invisible`) is view only:
- The widget hides the download link and marks its files `emsViewOnly`; `file_viewer_view_only.js`
  then hides the viewer's Download and Print buttons and, in a PDF, the reader's own download,
  print and open buttons.
- `ir.binary._get_stream_from` (`models/erasmus/binary.py`) refuses the download of such a file when
  `/web/content` or `/web/image` pass `download_attachments=True` (`?download=true`): the controllers
  turn the `UserError` into a 404. Without `download` the file is served to whoever the record rules
  let read it (the Erasmus team and the administration; the Head of Studies and the panel never
  reach it) and an opening is added to the owner's chatter (the application, or the project):
  author, file and time, once per person and file within ten minutes. `/web/content` runs on a
  read-only cursor, so the note is written in a cursor of its own (a write on it would only fail and
  make Odoo retry the request, with an ERROR in the log). The portal controllers don't set the context key, so an
  applicant still downloads their own files, and the audit export (`include_confidential`, only the
  coordinator) reads the files through the ORM, unchanged.
- Not encrypted: the file is stored as any other, and a screenshot of the screen is still possible.

## Admission checks

**Requirements** are never ticked by hand (issue #974). EMS already enforces them when the
application is created: only the portal creates one (`_ems_portal_get_or_create`), and only for a
call in `res.partner._ems_erasmus_calls()` (a student of one of its modalities' levels; in a staff
call, art. 6: `_ems_staff_can_apply`). Admitting re-checks it (`_ems_still_eligible()`: an active
partner, a modality for their current level, or the staff rule on the application's employee), so
whoever left the centre or changed level since is not admitted, and the blocker says why. A
previous Erasmus+ mobility rules nobody out: it only scores (criterion E, `first_mobility`). A minor
needs no family authorization to apply.

**Conduct** (students' call, art. 6), never recorded by hand: EMS has no register of
disciplinary sanctions, only the conduct warnings (`ems.strike`), and the coexistence team reviews
a case each time a student reaches `res.company.strike_escalation_threshold` warnings (3 by
default). That number rules nobody out (adriamt, 2026-11-03): art. 6 says the Erasmus team *may*
exclude, with a reason and having heard the teaching team and the coexistence team, a student with
disciplinary records or serious coexistence incidents this course. EMS only points them out:
`call._ems_course_strike_counts(partners)` counts everyone's warnings, in one query, since 1 September of the call's
course (`ems.course.date_range()`, centre's timezone), shown on the application as
`course_strike_count` and `conduct_review` (non-stored, true at the threshold or above, via
`_ems_conduct_blocked_count()`; a threshold of 0 disables it; staff calls never). The form warns
the team at the top while the application is under review, and **Exclude** (with its reason) does
the rest. Criterion F, the scoring's penalty per warning, still applies to whoever goes on. Group
mobilities follow the same rule (the coordinator's exclusion is a result exception there).

**Application documents** (the 2026-11-03 review). Each call document says how it is handed in
(`upload_kind`): *files*, *PDF only* (`_ems_add_files` refuses a file not named `.pdf` or not
starting with `%PDF`: the CV sent to companies) or *a link* (the presentation video on Google
Drive: `_ems_add_link` keeps it as an `ir.attachment` of type `url`, so the line's file state, the
review and the submit check treat it like a file; the dossier ZIP writes it as an Internet shortcut,
`.url`). `help_url` is shown with the instructions (the Europass editor). The requirement
`fewer_opportunities` makes a line required only when the applicant declares fewer opportunities
(`is_required`); the portal renders those documents under the fewer opportunities box and hides
them with CSS until it is ticked (`:has()`, no script). `language_declared` works the same way with
the declared language level (issue #982): its documents go under the level's drop-down, hidden while
*None* is chosen. The portal form puts the documents first, then the language level, then fewer
opportunities, then the notes; there is no availability question (the dates are in the
rules).

The Head of Studies and the Director read the applications; they write nothing on them.

## Tasks and notices to the staff

Staff (the Erasmus team, evaluators, the panel, validators, the Secretary, tutors) never get an
Erasmus+ email on the spot: nothing in the process is urgent (agreed 2026-11-05). Every to-do is an
activity scheduled with `mail_activity_quick_update` (no "assigned to you" email) and reaches its owner
in the daily summary; a notice that asks for nothing (the tutor's "your student accepted a place", the
evaluators' list of interviews) is an `ems.info_notice` for that same summary (see
[`daily_summary.md`](../shared/daily_summary.md)). Students and families keep their emails.

### Automatic notes

The Erasmus+ scheduled actions run as OdooBot, whose language is English. `models/erasmus/ir_actions_server.py`
runs all of them, those of any `ems.erasmus.*` model, in the centre language
(`res.company._ems_centre_env()`), so a `_cron_*` method has nothing to do about it. The other thing
done as OdooBot, the paths' tasks synced when a transaction ends, does the same in one place too
(`_ems_run_path_sync()`, `steps.py`). What goes to one person (an email, a notice, their own to-do) is
still written in that person's language. A text for the user never names an issue number.

## The top bar (issue #1002)

Inside the Erasmus+ app the top bar is the programme's blue, with the section the user is in underlined
in white; every other app keeps Odoo's bar. Odoo offers no colour
per app and doesn't mark the current section (its bar variables apply to the whole backend), so it is a
small patch of its `NavBar` (`static/src/js/backend/erasmus_navbar.js`): it adds two classes to Odoo's own
menus, `o_ems_erasmus_bar` while the current app is `ems.menu_erasmus` and `o_ems_section_active` on the
section, and `static/src/scss/backend/erasmus_navbar.scss` does the rest. Menus, icons and their order are
untouched.

The section is the one with a menu for the current screen. A screen without a menu of its own (a record
opened from another one) keeps the section it was opened from; after reloading the page, the one of the
first screen in the address. A section whose menu runs a server action (*Quality*) opens a window action
with another id, so that one names its section in its context (`ems_erasmus_section`, the menu's xmlid).

## Colours and shared pieces (issue #1065)

`static/src/scss/shared/erasmus_palette.scss` holds the palette (blue `#003399`, links `#0D5BD7`, text `#14213D`,
soft surface `#EDF5FF`, background `#F8FBFF`, lines `#DBE6F4`; no yellow) and the pieces every Erasmus+ screen
includes under its own classes, as SCSS mixins: `ems-ep-card`, `ems-ep-icon-box`, `ems-ep-segment` and its states
(the path's bar), `ems-ep-now` (the blue "what comes now" block, or its soft variant), `ems-ep-fold` (a folded
line: title, `.o_ems_fold_summary` and "+"), `ems-ep-button` and `ems-ep-button-outlined`. A filled button is the
reader's turn; an outlined one, somebody else's. The student portal keeps its own styles (#1066).

## Inici (issues #1001, #1056 and #1065)

The first entry of the app (menu *Home*, "Inici" in Catalan): what each person has to do now. For the Erasmus+
team it is a large card per call under way (students first, then staff) and, folded in one line each, the group
mobilities and the other tasks; everybody else reads their own tasks. It keeps no data of
its own: `ems.erasmus.pending` is an abstract model (no table) whose `get_pending()` builds the screen when it
opens, read as the user so the record rules decide what they see; the client action `ems.erasmus_pending`
(`static/src/js/backend/erasmus_pending.js`) only paints it. The only thing the browser remembers is whether the
groups were unfolded (`localStorage`, `ems.erasmus_inici.groups_open`).

```mermaid
flowchart LR
    A[mail.activity on ems.erasmus.* records] --> P[ems.erasmus.pending.get_pending]
    S[The paths, ems.erasmus.steps.mixin] --> P
    D[ems.erasmus.application.document] --> P
    M[mail.message] --> P
    P --> C[cards: team only, one per call under way, with its own button]
    P --> G[groups: team only, one row per group mobility]
    P --> N[now: whoever is not in the team, the most urgent task]
    P --> T[todo: the rest of one's own tasks]
    P --> W[waiting: what somebody else must do and has no row, postponed]
    P --> U[upcoming: own tasks not available yet, only when nothing else is one's own]
    P --> J[joint_review: team only]
```

| Block | Source | Who |
|---|---|---|
| Summary | `total`: everything that is the reader's (cards, groups and tasks). The team reads it only when it is zero ("Nothing is your turn now") | Everyone |
| First row (`now`) | The most urgent own task (by date, **undated after dated**), with the only main button, *Carry on*. Not for the team: each card has its own | Not the team |
| Call cards (`cards`) | A call until its places are given and, after that, while its individual mobilities are under way (`_ems_processes`, `_ems_mobilities_row`): students first, then staff, two per row on a computer. Each shows the call ("Students"/"Staff", the kind and course as second line, the call's own name when two of one audience are under way), how many applied over how many places (`application_count`, `call._ems_places()`), the path's six blocks as a bar, the current one's name and "Step n of 6", and the current step with whose turn it is (when it waits for scores, how many evaluators or panel members are left). *Carry on*, filled, on the reader's turn; *Open it*, outlined, otherwise. A date shows under the step, red once late. The "..." menu postpones the step's task | Team |
| *Group mobilities* (`groups`) | Folded (`<details>`, the browser remembers it: `localStorage`, `ems.erasmus_inici.groups_open`); its line says how many are under way, how many need the reader and how many are late. A row per group, the reader's turns first, each with its path's blocks and an outlined *Open it* | Team |
| *Other tasks* | Folded, with how many are pending (tasks and documents to review): the team's `todo`, `joint_review`, `upcoming` and `waiting`, under small headings | Team |
| *To do* (`todo`) | One's own open tasks no card or group shows and, for the team, the ones other members hold | Everyone |
| *Waiting* (`waiting`) | What another person or role must do and no card says (projects' blocked steps, somebody's scores, issue #1054), and the postponed tasks | Team; own postponed for everyone |
| *Coming up* (`upcoming`) | One's own tasks a model says cannot be done yet: `_ems_pending_available_from()` returns `{id: datetime or False}` (an interview, scored once it starts, #969). Only with nothing else to do | Everyone |
| *Joint review* | The individual mobilities' documents in preparation, not confidential and not valid, by type (one grouped query); *Review* opens those mobilities, *Remind the batch* (`action_remind_documents`) sends each participant who must still hand it in the mobility's own email (`action_notify_documents`). This is its only entry, so it stays on this screen. Group mobilities: #1016 | Team |

"Inici" has no recent activity list (issue #1065): every record keeps its history in its chatter.

**Why a client action and not a kanban.** A card here needs what no single record has (the current step, the
tasks behind it, whose turn it is), the folded lines mix several models, and the screen already was one.

**A row's task.** The paths write on their tasks which step they are for (`mail.activity.ems_step_key`) and whether
the step has no deadline (`ems_undated`: Odoo requires a due date, so without it "no date" would read "today"). A
row takes the tasks of its record's current step, so the same thing is never shown twice. `_ems_sync_step_tasks`
writes both and keeps a postponed task's date until its day.

**Only real dates.** Any other task scheduled on an `ems.erasmus.*` record without a deadline is marked `ems_undated`
too (`activity_schedule` in `pending.py`): validating a proposal, answering a claim, a transfer, a free place... The
ones with a deadline carry it: a score its evaluation's, a file's documents the first one's, the EU Survey the
mobility's `eu_survey_deadline` (its open tasks follow it when it changes, unless postponed). A task due later is
not in the daily summary until that day, like any activity.

**The bar** (`_ems_block_states`, shared with the path's rail; `_ems_bar` puts it in words, with the current block's name and number, for the call cards and "Inici"): light blue done, blue the reader's
turn, outlined waiting for somebody else, red late, pale not reached, always with the words too (`_ems_step_turn`).

**Only what the user can open.** Odoo shows one's own tasks whatever the record's rules, but
*Continua* opens the record: tasks on records the user cannot read are left out (`_ems_readable`, one
`_filtered_access('read')` per model). *Continua* opens the form of the user's own menu (`_ems_set_form_views`):
one's own staff application or mobility, whoever the user, and a staff call for a teacher (not team or
Head of Studies), in the "My participation" forms; the default forms are the team's and read team-only
fields such as the call's panel.

**One row per record and task.** The call's path gives every team member a copy of its step's task
(`_ems_sync_step_tasks`): rows group the tasks by record, activity type and summary (`_ems_task_key`),
and a task the user holds is never shown again for the other copies. A row carries every copy
(`activity_ids`), so postponing or bringing back a team's task does it for the whole team, with one
note in the history.

**One row per evaluator and call for the scores** (issue #1054). The tasks EMS gives to score an
interview or rate a plan (`automated`, on a model that inherits `ems.erasmus.evaluation`, held by its
evaluator: `_ems_scores`) are personal. One's own are to do; anybody else's wait for the team, the ones
of another member included. `_ems_group_scores` makes one row of those with the same model, call and
evaluator (and the same postponement), at the place of the earliest: the title counts what is left
(`_ems_pending_title` of each model: "Score interviews: 5" / "Waiting for Anna: 5 interviews"), `res_ids`
are its records and `activity_ids` all its tasks, so postponing it postpones them all. The client opens
the list with exactly those records, or the form when only one is left; the last one of one's own keeps
its task's name, with the applicant. The grouping is done after sorting out what can be done now, so an
interview that has not started stays in *Coming up* (its row says from when the first one can be
scored). The call's *Panel ratings* step has no row while every rating left has its task
(`ems.erasmus.call._ems_step_activities`); one without a task (e.g. reopened) keeps it.

**Scroll.** The content is inside `.o_content`, the only part of an action Odoo lets scroll on a computer.

**Task names.** EMS names its Erasmus+ tasks "Erasmus+: <what>" (a path's step, "Erasmus+: <record>:
<step>") so they stand out in the daily summary and "My activities". "Inici" shows them without that
prefix (`_ems_task_title`, capitalised), in the rows and in the notes "Ajorna" and "Recupera" leave
(`mail.activity._ems_task_name`), since
everything there is Erasmus+ and the row names the record; the stored name is not changed.

**Postpone ("Ajorna")** is the native due-date change plus a note in the record's history with the
reason (`mail.activity.action_ems_postpone(until, reason)`, a later day and a reason required). Two
fields on `mail.activity`, `ems_postponed_until` and `ems_postponed_reason`, say it was postponed and why,
which the due date alone cannot: a postponed task is in *Waiting* until its due date and then back among
the things to do on its own; *Bring back* (`action_ems_recover`) returns it to today. Only an Erasmus+ task, by
its owner or the team (else `UserError`/`AccessError`); every other app's tasks keep both fields empty.

**Cost.** Measured on the dev database (7 calls, 12 mobilities, 15 groups, 5 projects): 0.34 s cold (218 queries), 0.09 s warm. One
search of one's own tasks and, for the team, one of everyone's, both on the indexed
`res_model`/`user_id` of `mail.activity`; one grouped query per model with `_ems_pending_available_from`,
and one read of the evaluations, their applications and calls (`_ems_scores`), however many tasks or evaluators;
the steps of the published and closed calls (`_ems_step_data`, grouped queries per call set); one grouped
query for the joint review; one bounded search (30) of messages. No loop searches.

Since issue #1065, with a test fixture of two calls (34 and 7 applications) and three groups, the team's `get_pending()` takes 78 queries and 0.07 s cold (92 queries and 0.09 s before, mostly the removed recent activity).

**A task that asks for a step is that step (issue #1065).** A task can ask for a step before the path's order reaches it (e.g. validating an answered EU Survey while something of the record is still missing). For the team, "Inici" matches each task to an open step of its record's path (`_ems_set_steps`: the task's `ems_step_key`, else `_ems_step_activities`; open = nobody else's and pending, `_ems_step_is_open`), titles the row with the step's name and gives it a `step_key`. "Continua" passes it as the context key `ems_step_key`, and the path's card (`steps._compute_steps`) shows that step as "Your turn" while it can be taken; the rail and the list of every step stay as they are, and once it is done the card goes back to the first pending step. The context only chooses which step is shown: every button keeps its own server-side check.

## Cards and lists (issue #1056)

Calls, projects, individual and group mobilities and the screens of *My participation* open as cards; the list is
the second view, with its totals and batch actions. One shape (`.o_ems_erasmus_cards`,
`static/src/scss/backend/erasmus_record_cards.scss`), two per row on a computer and one on a phone: icon, name, one
line of context, what comes next with its date, the bar. The whole card opens the form (Odoo's own click and
keyboard); there is no button on it. Cards of one row share their height, with the bar and the state at the bottom,
and a date range never breaks in two lines (`_ems_date_range`).

- **Native kanban, no widget.** The inside of the card is one computed field of the mixin, `steps_card_html`
  (`_ems_render_card_steps`), with the same reader groups as the path (`PATH_READERS`, `GROUP_PATH_READERS`):
  nobody reads a path they could not. Whoever cannot (a teacher's own application or mobility) gets what to do now
  and its date (`staff_next_step`, `staff_next_deadline`) and no bar.
- **Calls, one group per course (issue #1065).** The kanban is grouped by `course_id`, headed "Course 2026-2027"
  (the call's `web_read_group`), newest course first and students before staff (`default_order`). The current
  course's calls (and later ones') are large cards as "Inici"'s: icon, "Students"/"Staff", "Internships"/"Mobilities"
  (the call's own name when the course has two of one audience), the applications over the places, the bar, the
  phase and "Step 4 of 6". An earlier course's call (`card_past`) is one line: "Students 2025-2026", its type and
  "Call finished" or its phase. The fields are non-stored (`_compute_card`, `_compute_card_path`): they depend on the
  current course and the reader's language; the path is read for the large cards only. The head, count and bar
  share their SCSS with "Inici" (`ems-ep-call-parts`, `erasmus_palette.scss`; the icon is a CSS mask) and their texts
  with `ems.erasmus.pending`. The call's own name is also on the card for screen readers. Cost, with 34 student and 7 staff applications and two earlier courses: 57 queries and 40 ms (38 and 38 ms
  before): a fixed number per course group, none per card (the earlier courses' calls were not loaded while folded).
- **Finished ones folded.** `card_group` (stored, `active`/`finished`) groups the cards. Odoo only folds a kanban
  group by a field of a related record (`_fold_name`), never a selection's value, so the mixin's `web_read_group`
  sets it for this field. Calls are grouped by course instead (above). Each model says when it is finished: a call, once its path has no step left (its phase
  alone is not enough: a free place, a project to assign or the destination choice may be left); a mobility, done
  or cancelled; a project, closed or archived.
- **Projects** have a screen of their own, with their money: see
  [The projects' screen](economy.md#the-projects-screen-issue-1065).
- **Cost.** No query per card (`test_no_query_per_card`). Measured: 7 calls 50 ms, 12 mobilities 110 ms, 15 groups
  180 ms, 5 projects 45 ms, cold.

The long lists (applications, ranking, interviews, plan ratings, claims, offers, resolutions, payments, services,
expenses, host entities) stay lists, with one style (`.o_ems_erasmus_list`: taller rows, the module's colours, the
state as a label) and their secondary columns in Odoo's own column picker.

## An application's form (issue #1065)

`view_erasmus_application_form` is a native form with the pieces of the call's one (`o_ems_erasmus_path`,
`o_ems_application_form`, `erasmus_path.scss`):

- Head: icon, the applicant and `header_line` (group, modality and "Under 18"; the call's name for staff).
- "What comes now" (`now_title`, `now_text`, `now_action`, computed in `application_board.py` from
  `review_group`): at most one button, `action_admit` or `action_request_subsanation`, the same methods
  as the "Actions" entries. Only whoever manages the applications is told what to do; anybody else reads
  the state. The header has no status bar: the block says the state.
- The documents, one line each in a card: the same editable list as before, with "Valid" and "Return it"
  (`action_mark_needs_change`, then the comment column). Where there is no file to review, "Return it" is
  a quiet link.
- Folded: application details (with the exclusion reason; open for staff, so the plan is read, and while
  an exclusion reason waits for the exclusion), conduct, interview, scoring (its line shows the total and
  the rank under the same conditions as before), results and history (the chatter).

The next or previous application of the tab is the form's native pager. No new stored field, permission
or action. Opening the form takes 2 more queries than without the new fields (25 to 27, one application).

## The interview's screen (issue #1065)

One screen for a computer and a tablet: the header with the student, level and room and the one
filled button *Submit the score*; the seven criteria with large buttons on the left, in their two
parts; the question(s) and level descriptors of the criterion in use on the right; notes, details
and history folded below. Rows are compact so that all seven fit at 1024x768.

```mermaid
flowchart LR
    tap[Tap a score] --> queue[Queue: latest value per criterion]
    queue --> write[write, one at a time]
    write -->|ok| saved[Saved]
    write -->|no connection| retry[Kept on screen, retried every 3 s]
    write -->|refused| back[Back to the server's value, with the reason]
    saved --> review[Review dialog] --> submit[action_submit_next]
```

- **Why a widget** (`static/src/js/backend/erasmus_interview.js`, view widget
  `ems_erasmus_interview_scoring`): a native radio field is only saved with the whole form, says
  nothing about it, and Odoo has no side panel that follows the field in use. It writes through the
  ordinary `write` with the user's own rights; the level descriptors are the fields' help. The
  fixed questions (issue #970) live only there.
- Scores not yet on the server are held in memory per interview (never in the browser's storage),
  go on retrying after leaving the screen, warn before leaving (breadcrumb and window) and block
  submitting. Notes are saved by the form's own save.
- The 15-minute timer only informs: nothing is stored.
- **History:** an evaluator's own interview never submitted posts no tracking message per score;
  submitting it posts one, the state's tracking with the seven scores as text. A change by anyone
  else, or after a reopening, is tracked field by field as before (`EmsErasmusInterview.write`).
- `action_submit` also refuses an evaluation already submitted (plan ratings too).

## A resolution's form (issue #1065)

`view_erasmus_resolution_form` is a native form with the same pieces (`o_ems_resolution_form`,
`erasmus_path.scss`). Its fields are in `resolution_board.py`, all computed and none stored:

- Head: `title` (the kind) and `header_line` (the call or the group mobility).
- `rail_html`: the lists as steps with their state in words, drawn by the path's own `_ems_rail_html()`.
  Admission, provisional and definitive; a group mobility has no admission list; a rectification is a fourth
  step on its own form only, since there can be several. The list on screen carries `aria-current`, even
  when it is already published. Whether the other lists are published is read as superuser.
- "What comes now" (`now_title`, `now_text`, `now_action`):

| Situation | Says | Button |
|---|---|---|
| Draft without lines | Prepare the list | `action_prepare` (Erasmus team) |
| Draft, the coordinator or the academic administrator reads it | Publish it, and its warning | `action_publish`, with its confirmation |
| Draft, anybody else | Waiting for the Erasmus coordinator | none |
| Rectification without notes | Explain what it corrects | none until the notes are written |
| More people than places (`places_warning`) | It cannot be published yet; the warning stays below | none |
| Published | When and by whom | none |

- Folded, one line each with its count: selected (admitted, on an admission list), reserves, not selected
  (only when there is somebody), excluded with the reason, notes for applicants, details and history. The
  four lists are computed from `line_ids`: the frozen lines themselves, with their field groups. The first
  three share `view_erasmus_resolution_line_list` (`list_view_ref`).
- "Actions" keeps "Update the list" and "Print the published list". The server's checks did not change.

## A plan rating's form (issue #1065)

`view_erasmus_plan_rating_form` is a native form with the same pieces (`o_ems_plan_rating_form`):

- Head: the applicant and `header_line`: the call plus, on one's own rating, how many of one's own plans of
  that call are done; the panel member's name for anybody else (the Erasmus team).
- Two columns: the proposals (and the files the call shows to the panel) on the left, annex 2's three
  questions on the right. They are Odoo's own `radio` fields, each option drawn as a large row by CSS.
- A bar that stays at the bottom of the screen: `score_summary` (points so far and answers left; with nothing
  answered it gives no points, since a 0 is an answer) and one button. One's own rating has "Submit and
  next"; the Erasmus team submits somebody else's with "Submit"; an abstention or a submitted rating has none.
- Folded: notes, details (with the abstention's reason, team only) and history. "Actions" keeps "Reopen".
- The mean is not on this form: the panel never gets it, before or after rating.

"Submit and next" (`erasmus_plan_rating.js`, `js_class="ems_erasmus_plan_rating_form"`) calls
`action_submit_next` and loads the plan it returns in the same form, as the pager does, so the breadcrumb
stays "Plans to rate / <applicant>"; Odoo's `stackPosition` would drop the list from it. After the last plan
the server returns the list with `target: main`, which says "All done". `header_line` and `score_summary`
are computed and not stored.

## Portal (`controllers/portal_erasmus.py`)

The call's *Information for applicants* (`description`, shown above the form) and the group
mobility's *Information for students* use the `ems_html_codeview` widget
(`static/src/js/backend/html_codeview_field.js`, issue #774): Odoo's own html field with its code
view (`</>`) in a fixed toolbar, so the Erasmus team can paste a card prepared elsewhere with the
Bootstrap classes the portal already ships. Pasting rendered HTML into the editor drops the
classes; the code view keeps them, and the field's default sanitizing keeps `class` (not
`style`). Odoo's own `codeview` option only shows the button in developer mode, which is why
the widget turns it on itself; the fixed toolbar is `EmsHtmlBlockField`'s, the minutes' one.

| Route | What |
|---|---|
| `GET /my/erasmus` | The person's own applications, the calls open to them now, and the others folded. |
| `GET /my/erasmus/call/<id>` | The application form for that call. |
| `POST /my/erasmus/call/<id>/save` | Save answers and uploads; with `submit`, submit too. |
| `GET /my/erasmus/call/<id>/rules` | Download the call PDF. |

The applicant is always `request.env.user.partner_id`: no partner or application id travels in a
form. The controller works with `sudo()` (portal users have no ACL on these models) and checks
eligibility and state itself. A refused action (a `UserError`) goes back to the page with
`?error=1` and its own message, kept in the session for that one redirect
(`_ems_error_redirect`/`_ems_error_message`): "Upload the required documents first: <the video>",
not a generic "it could not be saved". When one form sends several documents, the valid ones are
kept and the refused ones are listed together (`_ems_portal_save`), so a CV that is not a PDF never
loses the video link pasted with it. Each file shows its date; the earlier versions of a
`single_file` document are marked *Earlier version*. While the application is a draft
(`state == 'draft'`), `/my/erasmus/call/<id>/file/<attachment>/remove` deletes a file uploaded by
mistake (`_ems_portal_remove_file`, nobody has reviewed it yet); once submitted, only the team
removes one, with a reason (*Remove a file*). A call document's `template_file` (*Model to
download*) is served by `/my/erasmus/call/<id>/template/<document>`, to the applicant and to the
family of a minor applicant. The portal home card appears only to students who have an
application or can apply to a published call (`res.partner._ems_erasmus_portal_visible`), and to the
family of a minor applicant, which follows the application read only from the start
(`_ems_erasmus_guardian_applications()`: state, the non-confidential documents that apply and their
models). The portal's top menu has an *Erasmus+* entry under the same rule
(`views/portal/portal_header.xml`, like *Convalidations*), so a student who cannot apply (PFI, CFGB)
sees neither.

The page lists the person's own applications first (*My applications*), then the calls they can
apply to now (*Open calls*), and folds the rest (not open yet, or closed) under *Other calls*. Each
application, on that page and on its own, shows a "what comes now" hero with the step path (see
"The portal's look" below), both from `ems.erasmus.application._ems_portal_progress()`: eight
steps (application, document check, interview or plan rating, resolution, place, preparation,
stay, return), each `done`, `current`, `todo` or `failed` (where an excluded, not submitted, not
selected or renounced application ended), and the next action with its deadline and level
(`warning` when the person has something to do).
The state badge is coloured by `PORTAL_STATE_BADGES`. The corrections asked for stay open and first
(class `o_ems_erasmus_subsanation`). A defined mobility (preparing or closed) is split into tabs
(Summary, My record, Steps, During the stay, On return), opened on the one with something to do.

### The application page after sending

One hero with what comes now, then only what needs an answer as cards; the rest are folded lines that
say their state in words.

| Situation | Hero | Below |
|---|---|---|
| Interview scheduled (`progress['interview']`) | the day large, time and room as chips (no room: time only), "arrive 15 minutes early" | the four topics to prepare (topics only: no question or criterion of the interview's rubric reaches the portal, and a test checks it) |
| Interview held | "your interview is done" | |
| Place offered | the deadline and the accept button | the offer card: destinations, position, the folded renouncement |
| Result to claim or with a score | | the *Results* card, newest open |
| Only the admission list, or a mobility exists | | *Results* as a folded line |

Then, in this order: *Your application* (open when it can be edited as a draft or has corrections),
the fewer opportunities line (only the student's own page, only after a Yes: accredited, not
accredited or pending) and *What comes next* (`progress['upcoming']`, from
`_ems_portal_upcoming()`; absent for a draft or a closed path).

On `/my/erasmus`, each of the person's applications is its title, state badge and hero; open calls
are cards, the others fold. The heading of that page must stay an `h3` with no wrapper around it:
`portal_erasmus_group.xml` inserts the group mobilities right after it.

### The portal's look (issue #1066)

All the Erasmus+ pages of the portal, and no other page, share one look, styled by
`static/src/scss/frontend/erasmus_portal.scss` under `.o_ems_portal_erasmus`. Colours, radius and
mixins are `static/src/scss/shared/erasmus_palette.scss`, loaded before both the backend and the
frontend styles, so there is one set of values. The pieces are QWeb templates in
`views/portal/portal_erasmus_ui.xml`, called with `t-call` after setting their variables (an icon
or id name goes in `t-value="'name'"`: text inside a `t-set` body is translated):

| Template | Variables | What |
|---|---|---|
| `portal_erasmus_hero` | `hero_title` (empty when the body brings its own heading), `hero_kicker`, `hero_step` (0-7), `hero_steps` (`[(label, status)]` or `False`), `hero_waiting`, `hero_strip` (`[(icon, label, value)]`, facts under the drawing); its body are the details | The city drawing (`static/src/img/erasmus_city.svg`, decorative), the text, and the eight-step path with the plane on the current step. On a phone: drawing, text, "Step X of Y" and a short bar. |
| `portal_erasmus_card_head` | `icon`, `head_title`, `head_sub`, `head_id`; body on the right | The heading of a `.o_ems_ep_card`. |
| `portal_erasmus_guide_item` | `icon`, `item_title`, `item_text` | One advice of `.o_ems_ep_advices`. |
| `portal_erasmus_yesno` | `yn_name` (the *Yes* input's id; *No* is `<name>_no`), `yn_value`, `yn_label_id`, `yn_disabled`, `yn_id`, `yn_blank` (required, nothing checked beforehand) | A Yes/No question. |
| `portal_erasmus_icon` | `icon` | A line icon. |

Classes: `.o_ems_ep_box` (tinted box), `details.o_ems_ep_fold` (a folded line, with an icon and an
optional `.o_ems_fold_summary`), `details.o_ems_ep_more` (a small "more" line), `.o_ems_ep_chips`,
`.o_ems_ep_section`, `.o_ems_ep_muted`, `.o_ems_ep_actions`. `.btn-primary` is filled blue (the
person's turn) and `.btn-secondary`/outline otherwise.

### The application form

A document handed in as a link always shows how to give the centre permission to see it in Drive
(the organisation's name is `DRIVE_ORGANISATION`, as Drive lists it, not the company's). EMS does
not check the permission.

Built from the call's documents, so it follows whatever each call asks for:
`_ems_portal_document_guide()` attaches the CV guidance to a PDF document whose help link is
Europass's, and the video guidance to a required link document; any other shows its own
instructions. `_ems_portal_checklist()` counts the required ones and names what is missing.
`static/src/js/frontend/erasmus_application_form.js` recounts as files are chosen, so the person
sends without saving a draft first; without it the button stays enabled and the server refuses as
before. The student's own cycle's English name (`ems.study.name_en`) is offered for the CV; a
cycle without one shows only the advice. A disabled fieldset never holds the uploads, so
documents asked for in a correction can be sent.

The form never asks whether the student took part in Erasmus+ before: *First
mobility* (criterion E) is the Erasmus team's, checked against the person's history below.

## Access control

New group `ems.group_erasmus` ("Erasmus+ / Manager"), assigned through the roles *Erasmus
coordinator* (`ems.role_erasmus`) and *Erasmus mobility technician* (`ems.role_erasmus_technician`).
The coordinator's role gives `ems.group_erasmus_coordinator` ("Erasmus+ / Coordinator", implies
Manager), the only one besides `ems.group_academic_admin` that can publish a resolution (#686: the
coordinator alone approves them). The administrator is a member of both.

| Model | Erasmus team | Head of Studies / Director | Portal |
|---|---|---|---|
| `ems.erasmus.call`, `.modality`, `.document` | rwcu | r | via controller (sudo) |
| `ems.erasmus.application` | rwcu | r | via controller |
| `ems.erasmus.application.document` | rwcu | r, **not confidential ones** (`ir.rule`) | via controller |

Menu *Erasmus+*, in sections like the rest of EMS, each shown only to whoever sees one of its entries:

Issue #1001 cut it from 26 entries to about 13 (V13 prototype: "do not overwhelm"):

| Section | Entries | Who |
|---|---|---|
| *Home* | An entry of its own, the first (`action_erasmus_pending`, see [Inici](#inici-issues-1001-and-1056)) | Everyone with the app |
| *Calls* | An entry of its own (`action_erasmus_call`): each call's applications, ranking, resolutions, claims and offers are the links of its *Applications* fold | Team, Head of Studies / Director |
| *Mobilities* | one screen: students by month, staff, groups (issue #1065) | Team, Head of Studies / Director |
| *Projects* | An entry of its own (`action_erasmus_project`: the economic list, its pivot and the form; issue #789); its tabs hold the economy | Team, Secretary, Director |
| *Payments* | Grant payments, Services paid by the centre, Project expenses: every project's, the ones the Secretary pays | Secretary |
| *Quality* | An entry of its own (`action_erasmus_quality_panel_open`, see [Quality](quality.md)): the surveys, the low scores and the diffusion actions open from its screen | Team |
| *My participation* | Interviews to score, Plans to rate, My group mobilities, Staff calls, My applications, My mobilities | Teachers |
| *Configuration* | An entry of its own (`action_erasmus_configuration`, see [Configuration, one screen](#configuration-one-screen)): host entities, organisational support rates and earlier course indicators | Team |

The administrator (`ems.group_academic_admin`) sees every section. Removed entries (Applications,
Ranking, Resolutions, Claims, Place offers, Pending validation, the *Calls* submenu) are module data
without `noupdate`, so the upgrade deletes them; their actions stay, opened from the call's buttons.

Every teacher has the app (right below *Meetings*), at least for *My participation*: that is where
staff apply to the staff call and follow their mobility, the Erasmus+ team included. Opening the app
runs its first entry, *Home*, for everyone. The personal entries of *My participation* other than
the staff calls only show to whoever has something there. Each one has its own hidden group, managed by EMS (`res.users._ems_sync_erasmus_evaluator_group`,
`_ems_sync_erasmus_group_teacher_group`), so nobody sees an entry with nothing in it: an interviewer
is in `ems.group_erasmus_evaluator`, a panel member with plans to rate in `ems.group_erasmus_panel`.

The call's form opens each step of its own process with a link in its *Applications* fold (`ems.erasmus.call.
_ems_call_action`, an action narrowed to the call): Applications, Ranking, Interviews (students)
or Plan ratings (staff), Resolutions, Claims, Place offers and Mobilities. Interviews and Plan
ratings have no menu entry: they are only reached from their call.

`session_info` (`models/shared/ir_http.py`, `_ems_home_action`) gives a member of the Erasmus team who
is not a teacher the calls (`action_erasmus_call`) as home when theirs is still the roll call every
new account copies from `base.default_user`, which they cannot open; anybody else who is not a
teacher gets Discuss (issue #899); a home chosen on purpose is kept.

A new call shows its defaults before it is saved: `default_get()` and the `audience` onchange (on an
unsaved call) fill them from `_ems_audience_defaults()`, the same dict `create()` uses for whatever
is still empty. The onchange assigns each list as new records, not as commands: `document_ids` and
`preparation_document_ids` are lines of the same model, and replacing one with commands brought back
lines of the other.

**Default texts in every language (issue #780).** The texts a new call starts with are translatable
fields (`translate=True`): the modality's `name`, the call document's and checklist step's `name` and
`description`, the self-assessment question's `name` and the call's `commitment_text`; a group
mobility's `tie_break` and its documents (`requirement_ids`) too. Odoo stores a new text only in the
creator's language, so after `create()` (and after a `write()` that adds lines from the form, e.g.
on changing `audience`) `models/erasmus/default_data.py` rebuilds the defaults once per installed
language and gives every line still holding a default (matched by name, then instructions) that
default's translations (`update_field_translations`). A line renamed in the form before saving is
not matched and keeps what was written, with Odoo's usual fallback. A copy keeps the translations
(Odoo's `copy_translations`). Calls created before keep their texts: the upgrade only turns the
columns into translatable ones, with the old value as the source. The trade-off: changing a
default text later in one language leaves the others as they were (the form's language button edits
them). A staff call has no modalities (issue #772).
A staff call has no preparation step (teachers have no preparation sessions, and the activities
left for their groups go on Moodle, outside EMS), and *Share it at a department or cycles meeting*
is `requirement='optional'` (art. 15): an optional step
(`TASK_REQUIREMENTS`) is listed (on the portal with "(optional)") but never counts towards
`preparation_complete`/`return_complete` (`is_required` False).

Subjects of the to-dos built with a name go through
`ems.base.ems_elide()`, which elides "de" in Catalan ("d'Anna").
### Staff in the backend

Since the 2026-11-04 review the portal is for students and families only: a staff member applies to
a staff call, follows their application and prepares their mobility in the Erasmus+ app, under *My
participation* (`views/erasmus/staff/views.xml`, `models/erasmus/staff_backend.py`,
`models/erasmus/staff_wizards.py`):

| Menu | Action | Model and domain |
|---|---|---|
| Staff calls | `action_erasmus_staff_calls` | `ems.erasmus.call`, `staff_mine` (non-stored, searchable: the staff calls the user can apply to or has applied to) |
| My applications | `action_erasmus_my_applications` | `ems.erasmus.application`, the user's own staff applications |
| My mobilities | `action_erasmus_my_mobilities` | `ems.erasmus.mobility`, the user's own staff mobilities |

- **Read-only screens, changes through actions.** The three forms are `create/edit/delete="false"`;
  teachers (`ems.group_teacher`) get read access on the call, application, document, resolution and
  its lines, offer, claim, mobility and self-assessment models, narrowed by `*_staff_own` record
  rules to their own records (`security/rules/erasmus.xml`). Every change is a button of the form (of the
  *Actions* dropdown in the mobility's) or a line button (*Hand in*, *Sign it here*, *PDF*) that checks the record is
  the user's own (`_ems_staff_check()`) and then calls, as superuser, the same `_ems_portal_*`
  methods the portal uses, mostly through a wizard (`ems.erasmus.staff.*.wizard`). So the rules of
  the process (deadlines, required fields, who may act) live in one place for both channels.
- **A form is only its author's.** Every wizard teachers can open (these and the group mobility's: bank
  account, renouncing, removing a file) has an `ir.rule` on `create_uid` (`rule_erasmus_*_wizard_own`):
  the answers half written are never read or changed by somebody else, not even by RPC. A new wizard
  with access for teachers needs its own (`test_every_form_a_teacher_opens_is_only_its_authors`).
- **Computed flags** (`staff_own`, `staff_editable`, `staff_can_submit`, `staff_claimable`,
  `staff_can_propose`, `staff_self_assessment_open`, ...; non-stored, `@api.depends_context('uid')`)
  drive the `invisible=` of each action; `staff_next_step`/`staff_next_deadline` show the portal's
  "what to do now" (`_ems_portal_progress()`).
- **Somewhere to write (issue #802).** `action_staff_apply()` opens the application's form while it is
  a draft that can be changed, and the application itself afterwards.
- **Forms by owner.** `get_formview_id()` opens the staff form for the user's own application or
  mobility (a task, a link, a mention), and for a staff call the user can apply to (the notice in
  their daily summary); the team's management form for everyone else.
- **Portal redirect.** `/my/erasmus` and `/my/erasmus/call/<id>` redirect an internal user to *Staff
  calls* (`controllers/portal_erasmus.py`, `_staff_redirect`); the user menu's *Erasmus+* entry
  (`static/src/js/backend/user_menu_erasmus.js`) opens the same action, shown when `session_info`'s
  `ems_erasmus_portal` (`models/erasmus/ir_http.py`) is true.
- **Email links.** `ems.erasmus.mail.link` (abstract, inherited by the call, application, claim,
  offer, resolution line and mobility) gives the mail templates `_ems_mail_place()` ("on the school
  portal" / "in EMS") and `_ems_mail_url()` (the portal page for a student, the record in the staff
  action for a staff member), so one template serves both audiences.
- **The commitment letter** of an individual mobility is still signed only by the applicant
  (`check_applicant_action()` in `ems.erasmus.mobility.action_sign_commitment`, from the portal or
  the staff wizard); a group mobility's participants sign theirs from the portal.

### The teacher's screens (issue #1065)

A teacher applies once a year, so each screen shows one thing to do, in view, and folds the rest
(`erasmus_path.scss`' shared pieces plus `erasmus_staff.scss`). What each one says is computed in
`models/erasmus/staff_board.py`: non-stored, and deciding nothing (the actions and their checks stay in
`staff_backend.py`).

- **The call** (`view_erasmus_call_staff_form`). `staff_now_title` and `staff_now_text` say what comes
  now and until when; `staff_now_action` (`start`, `continue`, `open`, or nothing) names the only
  button, always `action_staff_apply()`. Three cards explain the activities, *What you need* is
  unfolded until the application is submitted, and *How it is scored*, *Information for applicants*
  and *Dates* are folded. The points in *How it is scored* are plain text;
  `test_the_points_said_are_the_real_ones` compares them with the application's score fields.
- **The application's form** (`ems.erasmus.staff.application.wizard`), a page in three steps:

  ```mermaid
  flowchart LR
    call[Call: Start now / Continue] -->|action_staff_apply| plan
    app[Application: change it] -->|action_staff_edit| plan
    plan[Your plan] -->|action_go_about| about[About you] -->|action_go_review| review[Review and submit]
    review -->|action_go_plan / action_go_about| plan
    review -->|action_save_submit| done[Application submitted]
    plan & about & review -->|action_save| app
  ```

  `action_staff_edit()` creates the temporary record and opens it by its id, so reloading the page comes
  back to the same `step` (kept only there, nothing new on the application). The form opens with the
  application's answers, and its `create()`/`write()` pass on to the application, through
  `_ems_portal_save()`, only the answers written in it (`_ems_keep()`): pressing a button, leaving by
  the breadcrumb and closing the tab all save, and an old form never overwrites newer answers with the
  ones it was opened with. The last step lists what is missing (`_ems_staff_missing()`, the same things
  `action_submit()` refuses for; a test compares both) and hands in the documents. The controller
  (`erasmus_staff_application.js`) puts the application in the form's place in the breadcrumb.
  The guide of the first step says what `plan_rating.py`'s rubric scores; the placeholders name an
  invented entity and its dates.
- **The follow-up** (`view_erasmus_application_staff_form`): the path (`staff_rail_html`, the portal's
  steps with the mobility's three in one), `staff_now_title`/`staff_now_text` and, beside them, every
  action the application offers, with the conditions and questions they always had: there is no
  *Actions* dropdown, a deliberate exception to the module's rule, since answering a place is the one
  thing the teacher comes for.

  | State | Main button | Outlined buttons |
  |---|---|---|
  | Draft, call open | Continue my application | |
  | Submitted, call open | | Modify the application |
  | Corrections requested | Submit the corrections | |
  | Provisional result, claims open | | Claim |
  | Place offered | Accept the place (asks) | Renounce the place (opens its dialog) |
  | With a mobility | Open my mobility | |

  *Your documents* unfolds by itself when something has to be handed in. *Your result* says the
  position and the points of the teacher's own published line, never how many applicants there are.
  Every computed field here is empty for anybody but the applicant (`staff_own`).
- **My mobility** (`view_erasmus_mobility_staff_form`): the phases as a path (`staff_rail_html`; none once
  cancelled), what comes now (`staff_next_step`, `staff_next_deadline`) with its button, and folded, each with a
  line that says what it holds: *Your documents* (unfolded while preparing, away and back), *The activity*
  (unfolded while the Direction validates it), *Steps*, *Grant*, *Commitment letter* and *Self-assessment*.
  Renouncing is the last line. Fields, conditions and questions are the ones it had; only the look changed.
  No *Actions* dropdown, as in the follow-up.

### Workflow fields and evidence (audit 2026-10-25)

`models/erasmus/workflow.py` holds what every Erasmus+ model applies on top of the table above:

- **Workflow fields only change through the actions.** A field declared `readonly=True` (stored, not
  computed nor related) plus `state` is written only by EMS's own actions, which check who may act
  and then write it as superuser: `check_workflow_write()` in `write()` and `check_workflow_create()`
  in `create()` (a new record may only carry the default the model declares, which a form sends for its
  status bar; a `default_` in the context or a default the user saved, `ir.default`, counts as one more value sent) refuse any other write with `AccessError`. Applied to the call, application, resolution,
  claim, interview and plan rating, mobility (its state, destination, decision on a proposal and the
  commitment letter's signatures), group mobility and participant; the payment and the invoice keep
  `_check_transfer_fields()`. `readonly=True` alone only hid the field in the views: an RPC `write`
  accepted it from anyone with write access on the model.
- **No context key opens the workflow.** The guards do not trust the context, which a client sends with any
  `call_kw` (`odoo/service/model.py` passes the context through as is). Only `env.su` passes, so
  every internal write that needs it goes through `sudo()` after its own check (e.g.
  `EmsErasmusCall._ems_check_manager()`, `EmsErasmusClaim._ems_check_manager()`).
- **A file is only linked by who can read it** (`ems.erasmus.files.mixin`, `models/erasmus/attachment.py`):
  linking an `ir.attachment` to a record gives it to everyone who reads the record, and Odoo checks the
  record's rights, never the file's. Every Erasmus+ model with a many2many to `ir.attachment` inherits it. A
  staff form (`wizard_files()`) goes further: it deletes what it takes, so it only takes the files its user uploaded in it.
- **A document keeps its owner**: `DOCUMENT_FIXED_FIELDS` (application, mobility, group mobility,
  participant, call document and what comes from it) are never written by hand, and a group mobility's
  teachers only write `DOCUMENT_REVIEW_FIELDS` (files, review and comment).
- **Evidence is never deleted** (`check_kept()`, also as superuser, except while uninstalling): a
  document line with a file or valid; an application, mobility, participant or group mobility that
  holds one, a signature, an earlier version of the letter, a self-assessment, a payment, an
  enrolment, a draw or a follow-up entry; a submitted interview or plan rating. A database cascade
  from a parent would skip the children's guards, so the parent checks them. A record without any
  of it can still be deleted (one created by mistake).
- **The file itself is kept too** (`models/erasmus/attachment.py`): an `ir.attachment` of a valid
  line, of a closed record or a paid transfer's receipt cannot be deleted, nor its content, type or
  owner (`res_model`/`res_id`/`res_field`) changed. Its name and description can.
- **The Head of Studies sees the total, not the criteria** (audit D-14, D-4): on the student
  application and on the resolution lines, criteria A, B, C, E and F are `groups=` the Erasmus team
  and the administrator, as D (fewer opportunities) already was, so D cannot be worked out from the
  total; the total, the rank and the published lists are unchanged. What the applicant declares
  about fewer opportunities (`fewer_opportunities`) is the team's too; the conduct warnings and the
  exclusion reason stay visible. Accepted as it is (decided 2026-10-29): the inputs of the criteria
  shown in the *Scoring* fold (record average, interview marks, language level checked, first
  mobility, conduct warnings) are still visible, so D could still be worked out by hand from them.
  The Director inherits the Head of Studies' rights and sees the same.
- **The Direction sees no staff points while the panel rates** (decided with the coordinator
  2026-10-30): outside the Erasmus team, `_read_format()` (every read: `read`, `search_read`, the web client) returns 0 for `plan_score`, `score_total` and the
  six staff criteria (`PANEL_PENDING_HIDDEN`) of a staff application whose call still has a ranked
  application without `plan_complete`. The Head of Studies and the Director sit in the panel, and
  would otherwise see the other members' running mean before rating. The rank is 0 until then
  anyway. Only reading is covered: server code and a domain or order on those stored fields still
  use the real values.
- **The Head of Studies only reads.** Their record rules are read only (`perm_write`, `perm_create`,
  `perm_unlink` False): rules add up across a user's groups, so a write-all rule plus the group
  teacher's write access let a Head of Studies who teaches in a group mobility change any
  individual record's documents.

## Scoring (phase 2, #684)

Art. 12 of the call: up to 100 points, 50 to be eligible (`ems.erasmus.call.min_score`).

| | Criterion | Field(s) on the application | Who / how |
|---|---|---|---|
| A | Record average x 4 (max 40) | `grade_average`, `grade_line_ids` | **Computed by EMS at closing**, recomputable until the provisional resolution (below). Typed by hand only from the previous studies' certificate when EMS has no average (`grade_average_certificate`). |
| B | Interview: general (max 20) + English (max 15) | `interview_general`, `interview_english` | Mean of the submitted interviews (below). |
| C | Language certificate (B1 2.5, B2 5, C1 7.5, C2 10) | `declared_language_level`, `language_level` | **Worked out by EMS** from the declared level once the certificate is valid; the team corrects it. |
| D | Fewer opportunities (10 or 0) | `fewer_opportunities`, `fewer_opportunities_check` | **Worked out by EMS** from the declaration and its evidence; the team corrects it (confidential). |
| E | First mobility (5 or 0) | `first_mobility_ems`, `first_mobility` | **Worked out by EMS at closing** from the Erasmus+ history; the team corrects it. |
| F | -3 per conduct warning, max -9 | `strike_ids`, `strike_count` | **Frozen at closing** (below). |

`score_total` = A + B + C + D + E + F, with no floor at zero. **A pending criterion is never zero:**
`score_complete` stays false and the application is left out of the ranking.

**C, D and E: EMS proposes, the team corrects the exception (issue #982).** `_ems_team_criteria()`
returns, by the name of the team's field, what counts: the team's value when it is set (it always
prevails, and `write()` stamps who set it and when, `<field>_user_id`, `<field>_date`), else what EMS
works out, else `False` (pending). `_compute_scores`, `score_complete` and `_ems_score_missing` read
it, never the fields directly.

- **C** (`_ems_language_level`): the student declares in the portal the level of their highest
  official certificate (`declared_language_level`, shared with the staff call, which offers B2 and up
  only: `_ems_language_levels(audience)`, `STUDENT_ONLY_LEVELS`). *None* counts 0 at once; any other
  level counts once the call document with the requirement `language_declared` is *valid*. That
  requirement makes the certificate required as soon as a level other than *None* is declared
  (`is_required`), so the application can't be submitted without it; the portal shows the document
  under the level, hidden with CSS while *None* is chosen. A new students' call brings its
  certificates with that requirement. A call whose certificate is still *optional* (those before
  #982) never scores a declared level by itself.
- **D** (`_ems_fewer_opportunities`): nothing declared is 0 and complete; declared, 10 once the
  `fewer_opportunities` document is *valid*, pending until then (e.g. a certificate still being
  processed: the team decides by hand).
- **E** (`_ems_freeze_first_mobility`, called by `_ems_freeze_scoring_data`): art. 12 E. Any earlier
  Erasmus+ mobility as a student (individual or group, planned or done) starting before the call's
  closing date (company-local) means *no*; for a KA131-HED modality (GS) only KA131-HED ones count.
  It reads `ems.erasmus.history` once for every applicant (`search_read` on their partners,
  `flush_all()` first since it is a SQL view) and stores `first_mobility_ems`: a stored compute
  could not depend on a SQL view, and the rule counts mobilities before the closing date anyway.
  Mobilities before EMS are not in the history: the team corrects them by hand (decided not to add a
  way to record old participations, 2026-12-11).

On the form, the student's *Checked by the Erasmus team* block shows each declared or worked-out
value with the team's **Correct** under it, as the staff block does.

### Frozen at closing

*Close applications* (`ems.erasmus.call.action_close`) freezes, for every application that was
submitted (states *submitted*, *corrections requested*, *admitted*, *excluded*), the data the
score is based on (`_ems_freeze_scoring_data`, sets `scoring_frozen_date`): A, E and F. Later
changes in warnings never change F, nor later changes in the Erasmus+ history E.

**Recomputing A (issue #945).** *Recompute the record average*
(`ems.erasmus.call.action_recompute_grade_average`, Erasmus team, a closed students' call without a
published provisional resolution) runs `_ems_freeze_grade_average()` again on the same applications:
the average and its module lines from the grades EMS has now (e.g. after the 1st assessment), as many
times as needed. Each run posts to the call's chatter which averages changed, from what to what. The
provisional resolution is the limit because it makes the scores public; the call's rules leave the
date to the coordinator.

**Certificate average (art. 12, issue #945).** When EMS finds no average (`grade_average_from_ems`
false: e.g. a student new this course with nothing evaluated yet), the team enters the one of the
previous studies' certificate in `grade_average_certificate` (0-10, SQL check; stamped with who and
when like the other manual criteria). `grade_average` takes it and A is no longer pending. An
average found in EMS (at closing or when recomputed) always prevails; 0 means "not entered" and the
form shows it empty (`ems_blank_zero_float`, below), and so does a pending `grade_average` (issue #968:
no real average is 0). In the *Interview* fold's list, an interview still to score shows no
`general_score`/`english_score` (`invisible="state == 'draft'"`, as in the team's Interviews list: a
submitted 0 is real). The call's history writes the averages in the
reader's number format (`formatLang`: *8,00* in Catalan).

**Record average (A)** - `_ems_grade_lines()`, every module of the applicant's current cycle
(the study of their main group), every year of it:

- Past years: the student's year records of that study (`ems.student.year_record`, not
  provisional; previous-centre records included). The final grade when there is one; otherwise
  the internal grade if some outcome was evaluated (or it was overridden).
- Current course: the live grade lines (`ems.grade_subject_line`, last round per module) of the
  study's modules: the computed grade when every weighted part is in, otherwise the provisional
  internal grade from the outcomes evaluated so far (`_internal_from_outcomes`: RA-weighted, whole
  number, 4 at most with a failed RA). A module with nothing evaluated is left out.
- Convalidated and recognised modules are left out; failed ones count with their grade.
- A module taken more than once counts once, with its most recent grade (the current course
  before any year record, then the latest course).
- Mean weighted by module hours (`ems.subject.total_hours`), two decimals. The modules used are
  copied to `grade_line_ids` (`ems.erasmus.application.grade`: module, course, grade, hours).

There is no manual average (decided 2026-10-22: no certificate of previous studies): a student
new to the centre is scored with this course's provisional grades. With no evaluated module at all,
A stays pending (`score_a_pending`) and the application has no complete score.

**Conduct warnings (F)** - the applicant's `ems.strike` records up to `date_close` whose group
belongs to the same study (`group_id.study_id`), copied to `strike_ids`/`strike_count`. EMS only
holds warnings since the course it started recording them.

### Ranking

Per modality, among *admitted* applications (`rank`, stored, recomputed when any application of
the call changes). The ranking of a modality is only computed when **every** admitted
application in it has a complete score; until then every rank in it is 0. Order: total, then the
tie-breaks of art. 12 - fewer opportunities, first mobility, English part of the interview,
record average - and finally the draw (`draw_order`, lower first). Applications still
tied after all of it share the rank and get `needs_draw` (the call's `needs_draw` says some has it).

Issue #999: a half-built score is never passed off as final. The ranking lists and the applications
list mute (`decoration-muted`) a row whose `score_complete` is false and show `score_missing` (non-stored,
Erasmus team only, like the criteria: it can name criterion D), e.g. "Record, interview"; the form
adds "(incomplete)" next to the total.
A tied set keeps needing a draw until each of its applications has its own drawn position: when a
correction (a claim upheld) ties someone with a set already drawn, the newcomer's `draw_order` 0
would otherwise put them first with no draw, so the whole set is flagged again.
`is_eligible`: complete and total at least `min_score`.

**Draw** (audit D-13): `draw_order` is read only; the Erasmus coordinator (or the administrator)
runs *Actions > Draw the ties* on the call (`action_draw_ties`): before the provisional resolution,
which needs every tie drawn, and again whenever a correction ties someone (also after the definitive
resolution, before a rectification; otherwise a tie created by a correction could never be
published). EMS orders each tied set (per modality; a staff call's, of the whole list; every member, those drawn before included) at random with
`secrets.SystemRandom`, writes `draw_order` and keeps the draw as an immutable
`ems.erasmus.group.draw` (the same model as the group mobilities', with `call_id` instead of
`group_mobility_id` and `score_total` as what they were tied on; its lines point at the
`application_id`), listed in the call's Resolutions tab and summed up in its chatter
(`EmsErasmusGroupDraw._ems_run`, shared with the group mobilities). The teachers of a group
mobility only read the group draws (`rule_erasmus_draw_group_teacher`).

## Interviews (phase 2, #684)

```mermaid
erDiagram
    ems_erasmus_application ||--o{ ems_erasmus_interview : "interview_ids"
    ems_erasmus_interview }o--|| res_users : "evaluator_id"
    ems_erasmus_application ||--o{ ems_erasmus_application_grade : "grade_line_ids (frozen)"
    ems_erasmus_application }o--o{ ems_strike : "strike_ids (frozen)"
```

`ems.erasmus.interview` and the staff's `ems.erasmus.plan_rating` (phase 4) share the evaluator's
workflow through the abstract model `ems.erasmus.evaluation` (`models/erasmus/evaluation.py`):
evaluator, state, submit, reopen, lock at the review deadline or the provisional resolution, the
evaluator's activity, the evaluator group membership (`ems.group_erasmus_evaluator` for an
interview, `ems.group_erasmus_panel` for a plan rating) and the write guard (an evaluator
writes only the rubric `_ems_criteria` and their notes). Each model only adds its rubric.

The Erasmus team sets the interview's date and place on the application (`interview_date`,
`interview_place`) and assigns two evaluators (`ems.erasmus.interview`, one per evaluator, any
internal user). *Send the interview notice* emails the applicant the date and place
(`email_template_erasmus_interview_call`), at least 24 hours ahead (art. 11).
`interview_call_date` is written only for the applicants whose email was queued (`_ems_mail()` returns
them): the rest, with no address, are named in a warning, from the application or from *Schedule
interviews*, and the others' notices still go out.

Each evaluator's task is due on the day of the interview and says its time and place, so the daily
summary reminds them that day; the list they get when the interviews are scheduled is a notice, sent
once. Changing `interview_date` or `interview_place` refreshes the open tasks
(`ems.erasmus.evaluation._ems_refresh_activities()`, also used when the call's `interview_deadline`
moves), in each evaluator's language; a task added by hand is left alone (issue #1043).

Each evaluator scores annex 4's rubric, 0 (no answer), 1, 3 or 5 per criterion (`RUBRIC`, issue #970), all
required to submit. Every interview asks the same questions so the scores compare: the form shows one
fixed question above each general criterion and the English conversation's three questions once above
that part (view text, translated for the general ones, English everywhere for the English ones); the
level descriptors are each field's `help`, the native "?" tooltip:

| Part | Criteria | Field |
|---|---|---|
| General (max 20) | motivation, maturity and autonomy, handling difficulties, money management (`money_management`) | `general_score` |
| English (max 15) | comprehension, fluency and interaction, accuracy, vocabulary and pronunciation | `english_score` |

```mermaid
stateDiagram-v2
    [*] --> draft: assigned (activity for the evaluator)
    draft --> submitted: Submit (every criterion scored)
    submitted --> draft: Reopen (evaluator until the call's interview_deadline; team any time)
```

- **Evaluators see only their own interviews** (record rule `evaluator_id = user`), never the
  other evaluator's, nor anything else of the application. Being assigned adds them to
  `ems.group_erasmus_evaluator` (*Erasmus+ > My participation > Interviews to score*); losing every interview removes it.
  The panel's plan ratings use `ems.group_erasmus_panel` the same way (*Plans to rate*).
- After the call's `interview_deadline` (label *Interview deadline*; *Commission's rating deadline* on a staff call) the evaluator can no longer change or reopen; the team
  can still reopen, writing a rectification note (`rectification_note`), posted in the chatter.
- The application's interview score is the mean of the submitted interviews, complete when every
  assigned interview is submitted and there are two of them, or one with a recorded reason
  (`single_interview_reason`, annex 4).
- A no-show (art. 11) is an exclusion: *Exclude* also works on admitted applications.

### Access (phase 2)

| | Erasmus team | Head of Studies / Director | Evaluator |
|---|---|---|---|
| Criteria C, E, draw | W | R | - |
| Criterion D | W | - | - |
| `ems.erasmus.interview` | rwcu | - | rw own (rubric, notes), no create/unlink |
| `ems.erasmus.application.grade` | r | r | - |

### The evaluator's own list (#1065)

"Interviews to score" and "Plans to rate" open a kanban with `js_class="ems_erasmus_scores"`
(`erasmus_scores.js`), whose body is drawn from `ems_score_board(domain)` on
`ems.erasmus.evaluation`, shared by both models: per call, the progress of one's own evaluations,
one line each and the next one that can be sent now (`_ems_check_submit_time`, not locked). A
custom component because Odoo's kanban has neither a progress per group nor one card per group;
opening a line is the view's own `selectRecord`, so breadcrumb and pager stay native. Only the
user's own evaluations are searched, with their rights; sudo reads the call's name and deadline.
The search bar narrows the lines, never the progress. The native list view is unchanged.
`action_submit_next` shares `_ems_own()`. Seven queries warm, whatever the number of evaluations.

## Resolutions, claims and place offers (phase 3, #685)

```mermaid
erDiagram
    ems_erasmus_call ||--o{ ems_erasmus_resolution : "resolution_ids"
    ems_erasmus_resolution ||--o{ ems_erasmus_resolution_line : "line_ids (frozen)"
    ems_erasmus_resolution_line }o--|| ems_erasmus_application : "application_id"
    ems_erasmus_application ||--o{ ems_erasmus_offer : "offer_ids"
    ems_erasmus_application ||--o{ ems_erasmus_claim : "claim_ids"
    ems_erasmus_claim }o--o| ems_erasmus_resolution : "resolution_id (against)"
```

| Model | Purpose |
|---|---|
| `ems.erasmus.resolution` | A list the Erasmus team prepares and the Erasmus coordinator approves by publishing it: `admission`, `provisional`, `definitive` or `rectification`. |
| `ems.erasmus.resolution.line` | One applicant in it, frozen when the resolution was prepared: modality, rank, every criterion, total, result, masked identity document. Described as "Erasmus+ result" and named "<applicant> - <resolution>", which is what the email layout's header shows. |
| `ems.erasmus.offer` | A place offered to an applicant and their answer. |
| `ems.erasmus.offer.wizard` | Offer a free place to the next reserve (transient). |
| `ems.erasmus.claim` | A claim (after the provisional) or an appeal before the Head of Studies (after the definitive). |

New fields on the call: `claims_deadline` (required, still to come, to publish the provisional
resolution, `_ems_check_can_publish`; shown to applicants with the provisional result) and
`acceptance_deadline` (the deadline of the offers made when the definitive resolution is
published). New application states: `selected`, `reserve`, `not_selected`, `accepted`,
`renounced`; the ranking (`_compute_rank`) counts every one of them as admitted
(`RANKED_STATES`), so publishing results never changes a rank.

### Resolutions

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> draft: Update the list (freezes it, repeatable)
    draft --> published: Publish (Commission approval recorded)
    published --> [*]
```

Order, each one needing the previous one published (`PREVIOUS_KIND`): admission, provisional,
definitive, then any number of rectifications. Admission, provisional and definitive are published
once per call (`SINGLE_KINDS`).

**Preparing** (`action_prepare`, checked again on publishing) is the Erasmus team's, on the button
and by RPC alike (`_ems_can_manage()`; the Direction and the Head of Studies only read the lists). It needs the call closed, every
application admitted or excluded, and - except for the admission list - every admitted one with a
complete score and no pending draw (*A missing value blocks*, never zero). It also needs every
applicant's identity document (`document_id`, or `passport_id`). The lines copy, for the admission
list, the admitted and the excluded; for the others, also every result (`RANKED_STATES`), with the
rank, the criteria and the result. The definitive resolution also waits for the claims (art. 14):
it is refused while the call's `claims_deadline` has not passed or any claim of the call is still
open.

| Result | Rule (`_ems_ranking_result`) |
|---|---|
| `excluded` | The application is excluded; the reason goes on the line, only for the applicant. |
| `not_selected` | Not eligible: below the call's minimum score. |
| `selected` | Eligible and rank within the modality's `places`. |
| `reserve` | Eligible, after the places. |

**Publishing** is the coordinator's approval (`ems.group_erasmus_coordinator` or
`ems.group_academic_admin`, checked in `action_publish()`; who and when are `published_by_id` and
`publish_date`, shown on the list as the approval date). It needs the lines, notes for a
rectification, a future `claims_deadline` for the provisional one and, for a definitive resolution or
a rectification, a future `acceptance_deadline`. The frozen lines must still be the ones that would be
prepared now (`_ems_check_up_to_date` compares them with `_ems_line_values()`, everything but the
order between lines): otherwise nothing is published and the message says how many lines changed.
Then:

- The resolution can never be changed or deleted (`write()`/`unlink()` refuse it; the lines have
  no write access at all). A correction is a new rectification.
- Every applicant on it gets their result by email (`email_template_erasmus_resolution_published`,
  rendered per line): the reason if excluded, the rank and total otherwise, that they can claim and
  until when, whatever their result, exactly when `_ems_portal_claimable()` lets them
  (`ems.erasmus.resolution.line._ems_claims_deadline()`), the acceptance deadline if selected, and with a definitive resolution or a
  rectification how to appeal it (`ems.erasmus.resolution._ems_appeal_notice()`, also shown on the
  portal next to that list and in the group mobilities' result email). Replies go to whoever
  published it. A student offered a place by the list gets it with a copy to their family when EMS
  keeps it informed (`_ems_mail(..., family_copy=True)`: `email_cc` with the family of
  `_ems_informed_recipients()`: a minor's, or an adult's who authorized sharing).
- The provisional resolution locks every interview of the call (`ems.erasmus.interview.is_locked`),
  as the review deadline does: after it, only a team rectification reopens one.
- A definitive resolution or a rectification sets each application's state to its result - except
  those that already answered an offer (`accepted`, `renounced`), which a rectification never
  undoes - and creates an offer for every selected one without an offer waiting or accepted, with
  the call's `acceptance_deadline`. No separate offer email: the result email already asks them to
  answer. The selected's result email, a free place's offer email and the portal's offer card list
  the modality's destinations with their places (`ems.erasmus.call.modality._ems_offer_destinations()`,
  `ems.erasmus.destination._ems_offer_label()`), plus the position on the portal: the destination is
  chosen later by turns, so the student knows what they may get before accepting. A rectification withdraws (`cancelled`, noted in the chatter) the offers still waiting of
  whom it no longer selects: the offer they got as selected, or any offer once below the minimum
  score; a reserve keeps an offer made for a free place. Whoever already accepted or renounced gets
  the list with "you keep the place you accepted" / "you renounced earlier" instead of the result
  line, since their state does not change (or "you did not answer the offer in time", from
  `ems.erasmus.application._ems_offer_expired()`).
- Since an accepted place is never withdrawn, a rectification can leave more people with a place
  than places (who accepted, plus whom it now selects). `_ems_places_overflow()` counts them per
  modality (a staff call: the whole pool) on the draft; `places_warning` shows it on the form and
  `_ems_check_can_publish` refuses to publish until the team decides (e.g. adds a place to the
  modality).

**Published lists never show names.** The portal list (`/my/erasmus/call/<id>/resolution/<id>`)
and the PDF for the centre's website (`ems.action_report_erasmus_resolution`, printed from the
resolution form's *Actions > Print the published list* (`action_print`, this record only) and from
the list's Print menu (bound to the list only, issue #786), same template
`ems.erasmus_resolution_list`) show, per modality, the rank, the masked identity document
(`public_id`), the total and the result. `mask_document_id()` follows the Spanish data protection
agency's guidance for additional provision 7 of Organic Law 3/2018: DNI `***4567**`, NIE
`****4567*`, any other document its 4th to 7th characters.

### Place offers

```mermaid
stateDiagram-v2
    [*] --> pending: definitive published (selected) / wizard (reserve)
    pending --> accepted: applicant accepts on the portal
    pending --> renounced: applicant renounces on the portal
    pending --> expired: deadline passed (cron)
    pending --> cancelled: team withdraws it
```

The form's status bar shows *Waiting for an answer*, *Place accepted*, *Renounced* and *No answer*
(issue #785); a withdrawn offer shows its state only when it is the current one.

- The applicant answers on the portal (`POST /my/erasmus/call/<id>/offer`, `answer=accept|renounce`,
  optional `reason`), before the deadline, which `_ems_answer` checks with the centre's clock. The
  application moves to `accepted` or `renounced`.
- No answer = renounced: the hourly cron `ems.ir_cron_erasmus_expire_offers`
  (`_cron_expire_offers`) marks the offer `expired` and the application `renounced`. The portal and
  the rectification email tell it apart from a renunciation in writing (`_ems_offer_expired()`).
- Every answer, and the deadline passing without one, is confirmed by email
  (`email_template_erasmus_offer_answer`, one template branching on the offer's state; `_ems_send_answer`),
  and so is a place offered to a reserve (`email_template_erasmus_offer`), both with a copy to the
  family of a minor or of an adult who authorized sharing. The family gets no copy of the other lists nor of the claims.
- Accepting tells the student's group tutor (`_ems_notify_tutor`): an `ems.info_notice` on the
  student for their next daily summary, a notice and not a to-do, like the convalidations' notice
  to the teaching staff.
- The call counts `places_accepted` out of `places_total` (its modalities' places) and
  `offers_pending` (non-stored, `_compute_offers`): the **Places accepted** button and a notice on
  the call form, so the team knows when to open the destination choice. A reserve's result email
  gives their number (`_ems_reserve_number`); an admitted or excluded applicant's does not point to
  a score they do not have.
- **A free place is never offered on its own.** The modality computes `free_places` (places minus
  the offers waiting or accepted) and `next_reserve_id` (the best-ranked `reserve` application
  without one). The team clicks **Actions > Offer a free place** on the call; the wizard shows that
  proposal and a deadline, by default as long as the definitive offers had (from the definitive
  resolution's publication to `acceptance_deadline`) or three days (`_ems_answer_deadline`); confirming creates the offer (`from_reserve`) and emails it
  (`email_template_erasmus_offer`).
- **The team is told when a place is free.** A renunciation, an offer without an answer (cron) or
  a published definitive/rectification call `ems.erasmus.call._ems_sync_free_place_tasks()`: while
  a modality (a staff call: the pool) has a free place and a reserve to offer it to, each member
  of the Erasmus team has a to-do on the call (`ems.mail_activity_erasmus_free_place`, one each,
  never duplicated). It is marked done once no such place is left, e.g. when the wizard offers it.
  No reserve left means no task.
- The team can withdraw an offer still waiting (*Withdraw offer*, e.g. made by mistake; state `cancelled`): the place becomes free again.

### Claims and appeals

A log (art. 14): application, the published resolution it is against, kind (claim, appeal before
the Head of Studies), received date, text, files, response. The applicant sends a claim from the
portal while the newest published provisional resolution is claimable
(`ems.erasmus.application._ems_portal_claimable`: before the call's claims deadline), whatever their
result there. Everything that tells them so follows that method: the result email, the email of an
exclusion once the provisional is out, and the portal's next step (`_ems_portal_progress()`);
`_ems_portal_claim` creates it with its files and gives every member of the Erasmus team a to-do
(`ems.erasmus.claim._ems_ask_answer`). A claim or an appeal that arrives by email is recorded by the
team. Creating one emails the applicant a receipt with the moment it arrived
(`email_template_erasmus_claim_received`); **Resolve** needs the response and the `outcome`
(*Upheld*, *Partially upheld*, *Dismissed*, issue #792), stamps the date, closes the to-dos and
emails both (`email_template_erasmus_claim_resolved`); the portal shows the outcome under the claim.
Whoever answers an appeal writes only `response` and `outcome` (`ANSWER_FIELDS`). Upholding a claim
means correcting the application's data and publishing the next resolution (the definitive, or a
rectification).

**Appeals follow the hierarchy, not the role.** An appeal is answered by
`_ems_appeal_approvers()`: the Head or Deputy Head of Studies found by
`hr.employee.find_head_of_studies()` from the student's group tutor (`main_group_id.tutor_id`), or
from the teacher themself in a staff call; the Director when the applicant is that Head of Studies
or none is found; the administrators when the applicant is the Director. Creating an appeal (or
changing a claim's kind to appeal) gives them the to-do instead of the team. `can_resolve`
(non-stored, `depends_context('uid')`) shows **Resolve**/**Reopen** and makes the response editable,
and `_ems_check_can_resolve()` re-checks it server-side: the team answers the claims, the resolved
approvers the appeals, the administrator any of them. `ems.group_head_of_studies` has write access
on the model only for that: `write()` lets anyone outside the team change nothing but `response`,
and only where `can_resolve` holds (another Head of Studies cannot). `can_edit` makes the rest of the
form read-only for them.

### Export to spreadsheet

**Actions > Export to spreadsheet** (the applications list, and the Actions dropdown of an
accepted application and of the call once its definitive resolution is published) downloads an
`.xlsx` with one row per applicant who **accepted** a place. An external tool imports it as is, so
the sheet (*Participantes*) and the headers are fixed Spanish strings, in this order, never
translated (`PARTICIPANT_HEADERS`):

| Column | Source |
|---|---|
| Nombre, Apellidos | `firstname`, `lastname` |
| DNI | `document_id`, else `passport_id` |
| Email, Teléfono, Dirección | personal `email`, `phone` (else `mobile`), the postal address on one line |
| Fecha de nacimiento | `birth_date`, as a real date cell (dd/mm/yyyy) |
| Nacionalidad | `citizenship_id` |
| Género | always empty: EMS keeps no gender for students |
| Ciclo formativo, Curso | the main group's study acronym and year (1 or 2) |
| Titular de la cuenta, Banco, BIC, IBAN | the first `res.partner.bank` (holder, else the student's name), IBAN without spaces |
| Tutor legal, Email del tutor legal, Teléfono del tutor legal | only for minors: **every** family contact (`_ems_family_contacts()`), joined with ", " in the same order in the three columns |

It carries personal and bank data: the file is built on the fly by `/ems/erasmus/participants`
(`controllers/erasmus_export.py`) and never stored, and only `ems.group_erasmus` can get it
(`_ems_participants()` refuses anyone else; the server action has that group only). Each download
is logged (audit D-10, `ems.erasmus.export._ems_log_spreadsheet`): an export line with
`scope = participants`, the call (or group mobility), who, when and how many people, and a message
in the call's (or group mobility's) chatter. Who can download it does not change.

### Portal (phase 3)

| Route | What |
|---|---|
| `GET /my/erasmus/call/<id>` | Adds the place offer (accept / renounce) and a *Results* card: one entry per published resolution, with the applicant's own result, rank, total and every criterion. |
| `GET /my/erasmus/call/<id>/resolution/<id>` | The published list, without names. Only for applicants of that call, only published resolutions. |
| `GET /my/erasmus/call/<id>/resolution/<id>/pdf` | The same list as a PDF. |
| `POST /my/erasmus/call/<id>/offer` | Answer the logged-in user's own pending offer of that call. |
| `POST /my/erasmus/call/<id>/claim` | The logged-in applicant's claim against the provisional resolution (text and `claim_files`). |

The list page passes `my_partner`, so the shared list template (`ems.erasmus_resolution_list`)
highlights the applicant's own row; the PDF has no `my_partner` and highlights nothing. A reserve's
result says their place on the reserve list of the modality
(`ems.erasmus.resolution.line._ems_reserve_number`), and while the application is *Admitted* the
top badge shows the newest provisional result. A student's `image_consent` is not a form answer: it
is copied from their image rights authorisation of the course (`res.partner.auth_image`) on every
save.

### Access (phase 3)

| Model | Erasmus team | Head of Studies / Director | Portal |
|---|---|---|---|
| `ems.erasmus.resolution` | rwcu (published: read only); publishing: coordinator only | r | via controller (sudo), published only |
| `ems.erasmus.resolution.line` | r (written by *Update the list* only); criterion D hidden from others | r | own lines and the list |
| `ems.erasmus.offer` | r + *Withdraw offer*; created by publishing and the wizard | r | answers their own |
| `ems.erasmus.claim` | rwcu | r | - |

Menus *Erasmus+ > Calls > Resolutions*, *Place offers* and *Claims*: team, Head of Studies, Director.

## Staff call (phase 4, #686)

A call's `audience` (*Applicants*) is `student` or `staff`; it cannot change once the call has
applications. The engine is the same (call, application, documents, resolutions, offers, claims);
what differs:

| | Students | Staff |
|---|---|---|
| Who sees the call on the portal | A student whose main group's level is in a modality | An internal user with an employee file (`res.partner._ems_erasmus_employee`) |
| Modality | Computed from the level when applying; required to publish | Not needed to publish (the places may change), but publishing without places warns the team (`action_publish()` returns a notification); required before preparing the provisional resolution; the team assigns each selected person's project and period |
| Documents | Configured per call; a new call brings the five of art. 8 (`_ems_student_documents`, on create) | Only the language certificates, required of whoever declares a level (`language_declared`, `_ems_staff_documents`, on create and on the `audience` onchange); the plan is written in the form (`PLAN_FIELDS`) |
| Admission checks | Still a student of one of its levels (automatic); a serious conduct record this course is pointed out, the team may exclude | Still meets art. 6 (automatic) |
| Scoring | Art. 12 (A-F), A and F frozen at closing | Art. 11 of the staff call (1-5): the panel, what the applicant declares (first mobility, seniority, language) and the merits the team records |
| Ranking | Per modality | One list for the whole call |
| Places | Per modality | Issue #772: `project_place_ids` (places per project, the team's planning), offered as one pool (`_ems_places()`, the sum); staff only see the total |
| Modalities | Levels and places; the project from the levels | None. The team sets the mobility's `project_id` (domain `allowed_project_ids`: the projects of the call's table; `_check_project` refuses another), which brings the documents of its kind (`project_kind` = the project's kind; `write` re-syncs the requirements). `project_places` ("2026-VET: 1 of 2 places left") and `project_places_over` (a warning, not a block) on the mobility; `places_without_project` warns on the call (note 7.1) and the application list shows `project_id` from a staff call's button (`ems_staff_call` context) |
| Dissemination | - | Not part of the plan nor of the rubric: the same obligation for everyone, a news item on the website and sharing it at a meeting if needed (two return steps of the checklist) |
| Identity document of the lists | `res.partner.document_id` / `passport_id` | `hr.employee.identification_id` / `passport_id` (`_ems_identity_document`) |
| Minimum score | 50 | 0 (set by `create()` and the onchange of `audience`; hidden in the form) |
| Interview deadline (`interview_deadline`) | From `date_close` (`_ems_deadlines()`), like every deadline | The same rule: it is the panel's deadline |

```mermaid
erDiagram
    ems_erasmus_call ||--o{ ems_erasmus_call_panel : "panel_ids"
    ems_erasmus_call_panel }o--|| res_users : "user_id"
    ems_erasmus_application }o--o| hr_employee : "employee_id"
    ems_erasmus_application ||--o{ ems_erasmus_plan_rating : "plan_rating_ids"
    ems_erasmus_plan_rating }o--|| res_users : "panel_member_id"
    ems_erasmus_plan_rating }o--o| res_users : "evaluator_id (the member, empty if abstaining)"
    ems_erasmus_application ||--o{ ems_erasmus_application_merit : "merit_ids"
```

| Model | Purpose |
|---|---|
| `ems.erasmus.call.panel` | A panel member of a staff call (user, post), copied when the call is duplicated. |
| `ems.erasmus.plan_rating` | One panel member's rating of one application's mobility plan (annex 2, criterion 1 "Mobility plan": `concreteness` and `relevance` (to the job), each 1 / 0.5 / 0 points, and, since 2026-11-18, `activity_kind`, the activity of proposal A, 0.5 for a job shadowing or a teaching assignment and 0 for a course, so that the centre favours them over courses (adriamt); max 2.5. Their selection labels are the annex's descriptions, their keys the points). The panel reads it from proposal A's text: the application stores no activity type, which is only chosen on the mobility after accepting the place, and nothing checks it against that later choice (adriamt, 2026-11-18: only the application counts). The old `transfer` aspect was removed with no migration: the selection keys are the same, and no staff call had reached the panel in production. Unique per (application, panel member). Inherits `ems.erasmus.evaluation`. |
| `ems.erasmus.application.merit` | A merit of criterion 3 (centre project: collaboration 0.5, coordination 1), with its title and the document that proves it. |

### Application form

The staff form (`ems.erasmus.staff.application.wizard`, over `ANSWER_FIELDS['staff']`, the same
in the backend page and the portal) has three short blocks (adriamt, 2026-11-03 and 2026-11-13):
(1) the mobility plan (annex 1), explained in one line and made of two proposals in the teacher's
own words, both required, `proposal_a` (the main one) and `proposal_b` (in case A can't be done),
each saying the activity, host, where, when and what they want to learn, with the annex's examples
as placeholders (in the backend, an invented entity with its dates); how it will be applied is not asked. `PLAN_FIELDS` lists both, required to submit, and the rating shows them through
related fields, so the panel reads them on screen and nothing else of the application, and gives
one score; (2) "I have not done any Erasmus+ mobility at the Institut Puig Castellar"
(`declared_never_staff_mobility`, help `FIRST_MOBILITY_HELP`: as staff, accompanying groups and
other programmes don't count; criterion 2), the
date at the centre (required, criterion 5), the language certificate and the centre projects (help
`CENTRE_PROJECTS_HELP`, criterion 3); (3) optional and folded: support needs, image consent,
notes. Once submitted and still changeable, the application's button says *Modify the application* (P05, P08). The mobility's proposal starts with both
proposals in its notes and the country named in A (`_ems_create_for`, `_ems_country_in`); the
participant writes the exact entity and dates there and the Direction validates them as any
proposal. A staff call asks for no CV and no identity document at application time
(`_ems_staff_documents`: only the language certificates, required once a level is declared, so publishing a staff call needs
no required document); the identity document is a staff preparation document. Support needs
(confidential: `groups` Erasmus team and administrator), the declared language certificate
(`declared_language_level`), image consent, notes. The controller saves only the answers of the call's audience;
`_ems_portal_save` refuses an activity outside the selection. `employee_id` is set when the
application is created. `is_minor` is always false for staff.

**Who sees a staff call** (art. 6, `ems.erasmus.call._ems_staff_can_apply`, used by
`res.partner._ems_erasmus_calls`, so by the portal card and by `_ems_portal_get_or_create`): an
internal user whose employee is a teacher with an active `ems.teaching` in a group of one of the
call's `staff_level_ids` (*Teachers of*; a new staff call gets every FP level of the catalog,
`STAFF_LEVELS`: CFGB, CFGM, CFGS, EFPS, PFI; required to publish), and the call's
`validator_ids` (*Validate the activity (with a place)*, required to publish). Never the administration staff
(`asp`) nor a teacher of ESO/BTX only. A new staff call fills `validator_ids` with
`_ems_staff_validators()`: the Director (`res.company.director_id`) and the Head of Studies that
`find_head_of_studies()` returns for most of the teachers of those levels (decided with the
coordinator 2026-10-23: FP's validates every applicant, also the language teachers who hang below
ESO/BTX's in the chart). The staff screens never show the project nor its places (the team's
planning): not in the application header, the offer nor the offer email.

**Projects' short name (issue #772).** `ems.erasmus.project.code` (*Short name*, e.g. `2026-VET`) is a
stored compute from the agreement number (`AGREEMENT_NUMBER`: its year and VET/HED), editable; it is
the `display_name` (the agreement number with its kind when there is none) and `_rec_names_search`
covers both. The upgrade (`migrations/18.0.0.48.0/post-migrate.py`, to fold into the release
version) turns each staff modality's places into a line of the project its mobilities already use, or
the only active project of its kind, fills that project on its mobilities without one, posts a note on
the call when it can't resolve it, and deletes the staff modalities (references nulled first).

### Panel and plan ratings

The call's **Plan ratings** button shows `plan_rating_done_count / plan_rating_count` (issue #999:
an abstention is done too), both from `_compute_step_counts()`'s read_groups.

The members are the call's [evaluation committee](#the-evaluation-committee-and-its-minute-issue-1045).

**Actions > Send plans to the panel** (`action_send_to_panel`, staff call in its *Scoring* phase:
closed and before the provisional resolution, which freezes the scores; issue #786) creates one
rating per admitted application and panel member still without one, so it can be repeated after
admitting more. It needs the call's `interview_deadline`: each evaluator's to-do is due that day
in the company's timezone (`_ems_activity_date`), and changing the deadline moves the open to-dos
of the interviews and plan ratings (`_ems_move_evaluation_activities`). The daily task digest
reminds the members of them. A panel member who applied to the call (`_ems_candidate_partners`: any application
past draft) gets an abstention instead: no `evaluator_id`, reason *Candidate in this call* (art. 10).
For any other conflict of interest the team writes the `abstention_reason`, which clears the
evaluator (`write`); clearing the reason gives the rating back to the member. There are no
substitutes (decided with the coordinator 2026-10-22): `_check_evaluator` only accepts the panel
member, or nobody, and never a candidate of the call.

`plan_score` is the mean of the submitted ratings that are not abstentions; `plan_complete` needs
every non-abstaining rating submitted and a rating for every panel member (`call.panel_ids`). A
pending rating leaves the score incomplete.

**What a panel member sees:** only their ratings (record rule `evaluator_id = user`), and, so they
can open the plan, the application document lines whose call document is `panel_visible` and not
confidential, of the applications they rate (record rule on `ems.erasmus.application.document`,
read only); the rating shows those files (`plan_attachment_ids`). Nothing else of the application.

### Criteria (art. 11 of the staff call)

| | Criterion | Field(s) | Points |
|---|---|---|---|
| 1 | Mobility plan | `plan_score` → `score_plan` | max 2.5 |
| 2 | First staff mobility | `first_mobility` (team correction) else `first_mobility_ems` → `score_last_mobility` | yes 1, no 0 |
| 3 | Centre projects | `merit_ids` (project kinds) → `score_projects` | sum, max 2 |
| 4 | Languages | `language_level` (checked by the team) else `declared_language_level` (the applicant's) → `score_staff_language` | B2 1.5, C1 2, C2 2.5 (B1 0) |
| 5 | Seniority | `seniority` (team correction) else `declared_seniority` → `score_seniority` | < 1 year 0, 1-2 1, 2-5 1.5, ≥ 5 2 |

**Criterion 2 (issue #1003)** follows the student call's pattern (EMS says, the team corrects, #982) and
shares its fields. `_ems_freeze_first_mobility` runs at closing: *yes* if the applicant declared they
never had an Erasmus+ staff mobility at the Puig (`declared_never_staff_mobility`) and
`ems.erasmus.history` has none of theirs with the role `staff` starting before the closing date (a
leader or companion of a group is another role), *no* otherwise. Correcting the declaration after closing
works it out again (`write()`). EMS knows nothing from before it: there the declaration and the team's
correction decide.

**Calls with the old bands.** A staff call published before issue #1003 has `mobility_bands` (readonly, set
by `migrations/18.0.0.58.0/post-migrate.py`, never copied): its criterion 2 still comes from
`last_staff_mobility` else `declared_last_staff_mobility` (never / older 1, two courses ago 0.5, recent 0),
as its rules say, and its form shows that pair instead. `_ems_staff_mobility()` is the one place that
chooses.

**Merits (criterion 3):** each `ems.erasmus.application.merit` has a kind, a title (`name`), the document
that proves it (`document`, optional) and notes (`description`). `merits_checked` can't be set, nor kept,
with a merit without a title (`_ems_check_titled`, from both models' constraints).

**Declared seniority** (`_compute_declared_staff_bands`): the month they joined the centre (`declared_centre_start_date`) is required to submit; seniority counts whole
months up to the call's closing date (company time). The portal sends it as an `<input type="month">`
value (`YYYY-MM`, stored as the 1st).

`score_complete` needs the plan complete, criteria 2 and 5 (worked out or corrected) and
`merits_checked` (stamped like every manual criterion, so "no merits" is an explicit answer).
Criterion 4 never blocks: no declared certificate counts as none (`_ems_staff_language_level`). A
declared level needs its certificate to submit (requirement `language_declared`). The upgrade gives
that requirement to the staff calls that already existed, except the closed ones with applications
still under review, whose applicants were not asked for it.

**Ranking** (`_compute_rank`, `_ems_rank_key`): one list per call, once every admitted application
is complete. Tie-breaks (art. 11 of the staff call): plan score, then more seniority at the centre by
the month and year declared in the form (`declared_centre_start_date`, earlier first; within the same
criterion-5 band too), then the draw the coordinator runs (`action_draw_ties`). Result
(`_ems_ranking_result`): selected within the sum of every modality's places, reserve after them.

### Resolutions, offers and export

- The resolution lines also freeze the staff criteria (`STAFF_SCORE_FIELDS`). The published list
  (`_ems_list_groups`) is a single table for a staff call, still without names.
- Offers of a staff call have no modality until the team assigns one; `free_places` and
  `next_reserve_id` live on the call (`_ems_free_places`, `_ems_next_reserve`), and the offer
  wizard asks for no modality.
- **Export to spreadsheet** (`_ems_staff_participant_row`) reads the employee file: name from the
  user's contact, identity document, private email (else work), private phone (else mobile),
  private address, birthday, nationality (`country_id`) and `bank_account_id`. Género, Ciclo
  formativo, Curso and the legal guardian columns stay empty.
- One place per person: the unique (call, applicant) constraint gives it.

### Access (phase 4)

| Model | Erasmus team | Head of Studies / Director | Panel member (`ems.group_erasmus_panel`) |
|---|---|---|---|
| `ems.erasmus.call.panel` | rwcu | r | - |
| `ems.erasmus.plan_rating` | rwcu | - (unless in the panel) | rw own (rubric, notes) |
| `ems.erasmus.application.merit` | rwcu | r | - |
| `ems.erasmus.application.document` | rwcu | r, not confidential | r, `panel_visible` lines of the plans they rate |

The team opens the plan ratings from the call's *Plan ratings* button; the panel, from *Erasmus+ > My participation > Plans to rate*.

## Mobility preparation (phase 5, #687)

Accepting a place offer (`ems.erasmus.offer.action_accept`) creates the participant's **mobility**.
The application keeps the selection; the mobility holds everything after it.

```mermaid
erDiagram
    ems_erasmus_call ||--o{ ems_erasmus_destination : "destination_ids (students)"
    ems_erasmus_destination }o--|| ems_erasmus_call_modality : "modality_id"
    ems_erasmus_call ||--o{ ems_erasmus_call_document : "preparation_document_ids (stage preparation / return)"
    ems_erasmus_call ||--o{ ems_erasmus_call_task : "task_ids (checklist)"
    ems_erasmus_application ||--o| ems_erasmus_mobility : "mobility_ids"
    ems_erasmus_mobility }o--o| ems_erasmus_destination : "destination_id"
    ems_erasmus_mobility }o--o| res_partner : "host_partner_id, host_contact_id"
    ems_erasmus_mobility ||--o{ ems_erasmus_application_document : "document_ids"
    ems_erasmus_mobility ||--o{ ems_erasmus_mobility_task : "task_ids"
```

| Model | Purpose |
|---|---|
| `ems.erasmus.destination` | A destination of a students' call, in one modality: country, city, places, the levels it suits (empty: all), dates, host entities, notes. `free_places` = places minus its mobilities not cancelled. Not copied with the call (destinations change every year). |
| `ems.erasmus.mobility` | One per accepted application (`unique(application_id)`): destination, the proposal and its decision, country, city, host entity (a company contact) and its contact person, dates, documents and checklist. |
| `ems.erasmus.call.task` | A checklist step of the call (not a document): when (`stage`: before leaving / on return), only for some modalities. |
| `ems.erasmus.mobility.task` | That step for one mobility, ticked by the team (who and when stamped) or, for a staff mobility, by the teacher (see below). |

**Documents.** `ems.erasmus.call.document` has a `stage`: `application` (phases 1-4), `preparation`
or `return`. The call's `document_ids` shows only the application ones (One2many domain), so the
application's lines and every earlier rule are unchanged; `preparation_document_ids` holds the
other two. Each one (and each checklist step, `ems.erasmus.call.task`) can be limited to some
modalities (`modality_ids`) and to one project (`project`: KA121-VET or KA131-HED, matched against
the mobility's modality, so a default can say "VET only" before the call has modalities), and says
who signs it outside EMS (`sign_participant`, `sign_guardian` for minors, `sign_director`,
`sign_coordinator`, `sign_tutor`: the centre's tutor in sBID, `sign_host`; shown as `signers`). The mobility's lines are `ems.erasmus.application.document` records with `mobility_id`
set: same review, every version kept, a new upload goes back to review. A new call gets default
documents and steps per audience (`_ems_preparation_documents`, `_ems_preparation_tasks`: art. 17
of the students' call, art. 15 of the staff call), editable. `_ems_sync_requirements()` adds what
the mobility's modality needs and is missing, never removing a line: on creation, when the
modality is changed on the application (`application.write`), when a staff member's project is
assigned, and when the call is saved with changes to `preparation_document_ids` or `task_ids`
(issue #788: `_ems_sync_open_requirements()` on the call's mobilities still going on; there is no
button to remember). A group mobility does the same when saved with changes to `requirement_ids`. Removing a call
document (`ems.erasmus.call.document.unlink()`, call or group mobility alike) removes its empty
lines everywhere; if any line is evidence (`_ems_evidence()`: a file, a team file or valid) it raises
a translated `UserError` naming the documents instead of the database's `ondelete='restrict'` error,
so nothing handed in is ever deleted.

**Filled in by EMS (issue #788):** the mobility's `project_id`, on creation and when the modality
changes, when exactly one project is possible (`allowed_project_ids`: a single active project of
the modality's kind, or a single project among a staff call's places; `_ems_fill_project()`); two
or more are left to the team. Choosing the host entity (on the mobility and in the agreed
destination's dialog) copies its country and city when empty (`host_place_vals()`). Validating a
staff proposal copies country, city and dates but never looks up or creates the host entity: the
name the teacher types (`proposal_host`) is only a guide, and the team sets the real entity when
preparing the documents (decided by the Erasmus+ coordinator, 2026-11-13). A project's `kind`
comes from its agreement number (`-KA121-VET-`/`-KA131-HED-`) like its `code`, and a support
rate's `band_scope` from its action (KA131-HED: the whole project; KA121-VET: the same kind of
mobility); both stay editable.

New call fields: `choice_turn_hours` (default 72) and `choice_open`.

**Deadlines, per document:** `due_basis` (`destination`: after the destination is set,
`before_start`: before leaving, `after_end`: after returning) and `due_days`; each line computes its
`deadline` from the mobility's `destination_date` (stamped when it moves to *preparing*,
`_ems_set_state`), `date_start` or `date_end`. **Handled by** (`handled_by`): `participant` (they
upload it), `team_to_sign` (the team attaches the filled-in document to the line's
`prepared_attachment_ids`; the participant downloads it, signs it and uploads it signed, and is not
asked for it until then) or `team` (the team provides it, e.g. the insurance policy: the participant
only downloads it, can't upload to it, is never reminded of it, and the line counts as complete once
`prepared_attachment_ids` has a file). Defaults (art. 17 and annex 1): students, the European Health
Insurance Card and, for minors, the family's and the Mossos d'Esquadra's authorisations (30 days
after the destination), the OLS certificate with the English level (30 days after the destination),
the inclusion documentation (optional, confidential), the grant agreement and the learning agreement
(`team_to_sign`, 30 days before leaving at the latest, ideally 90), the insurance policy (`team`, 30
days before leaving), the sBID agreement (REF5) and activity plan (REF6) (`team`, requirement
`curricular`) and, on return, the certificate of stay (`team_to_sign`, signed by the tutor at the host
company, 30 days after returning), the Europass mobility document (`team`, KA121-VET, issued after the
mobility with the learning outcomes and actual dates) and the recognition of ECTS credits (`team`,
KA131-HED, requirement `curricular`). Staff: health card, grant agreement, insurance policy, learning
agreement (KA121-VET) or mobility agreement (KA131-HED), on return the Europass mobility document
(KA121-VET, plus an optional certificate of stay or attendance for when the dates or the activity need
proving) or the certificate of stay or attendance (KA131-HED), and the report with evidence.

**Conditional requirements.** A call document's `requirement` is `required`, `optional`, `minor`
(the application's `is_minor`), `curricular`: required only when the mobility's `placement_type`
is `curricular` (a work placement managed in sBID, the default for a student, computed once and then
editable by the team; `extracurricular` and `graduate` leave it optional), or `short_blended`:
required only when the mobility `is_short_blended`, and hidden on the portal otherwise (the student's
virtual component, a PDF with their preparation, KA131-HED, in the record's category 02).

**Opening date.** A call document's `open_days` (mobility documents before leaving) keeps it closed
until that many days before leaving: the line's `open_date` is `date_start - open_days`, and
`_ems_is_open()` is false before that day or while the dates are unknown. A closed line shows on the
portal with the day it opens and no upload input; `_ems_portal_upload` ignores it and
`_ems_documents_to_correct` (the weekly reminder) leaves it out. It still counts for
`preparation_complete`. The virtual component opens 30 days before leaving and is due the day before
(`due_basis='before_start'`, `due_days=1`). A checklist step
(`ems.erasmus.call.task`) has its own `requirement`: `required` or `short_blended`, which only counts
when the mobility `is_short_blended` (KA131-HED modality and a stay of `SHORT_BLENDED_MAX_DAYS`, 30,
days or fewer). The mobility line computes `is_required`; `_compute_complete` and the portal's steps
only take the required ones, and a document that is not required can still be attached. Signers by default: the Director signs the
grant agreement and the sBID agreement; the Erasmus coordinator, the learning agreement and the
Europass mobility document; the family of a minor, the grant agreement and the learning agreement
too; the centre's tutor, the sBID activity plan. Not asked for, EMS
already has them: identity document, bank account, personal details, emergency contact.

**Commitment letter** (annex 3): the call's `commitment_text` (HTML, filled in with
`_ems_commitment_text()` on a new students' call, translatable): the commitments, the terms the
centre's former paper "assumpció de responsabilitat" carried (the centre's responsibility is limited to
the agreed programme; a serious breach means being sent back, at the participant's or family's cost),
and a note that a minor's family authorises taking part by accepting it, so applying needs no family
authorisation. The participant accepts and signs it
on the portal (`action_sign_commitment`, portal step `commitment`): EMS keeps a copy of the text
(`commitment_signed_text`), who (`commitment_signed_by_id`), when and the IP address; the forms
say it in one line (`commitment_status`, `commitment_guardian_status`, issue #784).
`commitment_pending` (text on the call, not signed yet) blocks `preparation_complete` and is part of
the weekly reminder. A minor student's family signs it too (`commitment_guardian_*` fields,
`action_sign_commitment(guardian=True)`), in either order and over the same text: the first signature
stamps `commitment_signed_text` and the second signs that copy (`_ems_commitment_text()`).
`commitment_guardian_pending` (students' call, partner not adult, not signed by the family) also
blocks `preparation_complete`. The family signs on `/my/erasmus` (route
`/my/erasmus/commitment/<mobility_id>`), which lists `res.partner._ems_erasmus_guardian_mobilities()`:
the mobilities in preparation of the minors it acts for (`_ems_portal_can_act_for`); that also makes
the portal's Erasmus+ card visible to it. `_ems_remind_guardians()` emails every family contact with
an address (template `email_template_erasmus_commitment_guardian`) when the mobility moves to
*preparing* and in the weekly reminder cron.

**Weekly self-assessment during the stay.** The call's `self_assessment_question_ids`
(`ems.erasmus.call.question`: `name`, `kind` text or rating 1-5; four on a new students' call,
`_ems_self_assessment_questions()`, editable; none on a staff call, so staff get no self-assessment
unless the team adds questions). The stay is split into weeks from `date_start`
(`_ems_self_assessment_weeks()`: (week, first day, last day), the last one cut at `date_end`). While
the mobility is *preparing* (it stays so until the team closes it after the return), the portal
offers a form for every week already begun and not answered (`_ems_self_assessments_open()`, portal
step `self_assessment`, `_ems_portal_self_assessment(week, answers)`: every question answered,
ratings 1-5, each week once, `unique(mobility_id, week)`). Each answer
(`ems.erasmus.self_assessment.answer`) keeps the question's text as asked. The weekly reminder adds
the weeks already over and not answered (`_ems_self_assessments_missing()`). The team reads them on
the mobility (*Self-assessment* tab, `self_assessment_progress` "answered / weeks"), prints them
(report `ems.action_report_erasmus_self_assessment`, bound to the mobility) and the exports add that
PDF to the participant's record, category `03_Durant_la_mobilitat` (see [records.md](records.md)). Access: Erasmus team and administrator
read/write (the team can delete a week for the participant to answer it again), Head of Studies read.

**Projects** (`ems.erasmus.project`, menu *Erasmus+ > Projects*): the centre's active projects
(agreement number, `kind` KA121-VET / KA131-HED, dates, `active`). Each mobility's `project_id` must
be of its modality's `project` kind (`_check_project`; the field's domain offers only those).

### Mobility states

```mermaid
stateDiagram-v2
    [*] --> choosing: offer accepted
    choosing --> preparing: destination chosen / one destination / proposal validated
    choosing --> preparing: Set the agreed destination (team)
    choosing --> cancelled: renounced / cancelled
    preparing --> done: Close (return documents and steps complete)
    preparing --> cancelled: renounced / cancelled by the team (with a reason)
```

**Phase (issue #785).** *Preparing* covered everything from the destination to the closing, so
the status bar, the lists, the kanban (grouped by it) and the portal show `phase` instead: the state,
except that a `preparing` mobility is in its *Mobility stay* from `date_start` (that day included) and on
*Return home* from the day after `date_end` (the same day `stay_over` turns true), in the company's
timezone. It is stored so it can be grouped and filtered; the hourly cron
`ems.ir_cron_erasmus_mobility_phase` (`_cron_update_phase`) recomputes only the mobilities whose
dates have overtaken their phase (one indexed search, usually empty). Business rules keep reading
`state`. `preparation_complete` and `return_complete` are not shown on the mobility (the phase says where it
is); `action_close` checks them.

The state changes only through the actions. Cancelling frees the place (`_ems_cancel`): the
accepted offer and the application become `renounced`; the place is then offered with the existing
wizard, never on its own.

### What each state offers and what is missing (issues #786, #787)

- **Actions per state.** Every Erasmus+ form offers, in each state, only the actions that do something there, so the Actions dropdown shows a lone one as a plain button (`static/src/js/backend/actions_dropdown.js`). On the team's mobility the conditions read `phase`: closing only on `return`, cancelling until the stay ends, the record export from `preparing` on, the final payment on `return`/`done`, the pending-documents notice on `preparing`/`return`. The teacher's application offers only *Fill in the form* while `staff_editable` (its dialog has *Save and submit*, the highlighted button); *Submit* alone only sends requested corrections.
- **Renouncing** (teacher or portal) is allowed until the stay starts: `_ems_can_renounce()` (`state` open and `phase` in `choosing`/`preparing`), checked again in `action_renounce` and `action_staff_renounce`.
- **Application state.** The form has no status bar (the "what comes now" block says the state); the teacher's view of a call shows its `phase`.
- **Current step.** The team's mobility shows its path (see "The mobility's path" below). The teacher's mobility shows `staff_next_step`, the same "what to do now" box as their application (`ems.erasmus.application._ems_staff_next()`, built on `_ems_portal_progress()`).
- **Warnings that block nothing.** On a group mobility `pocket_negative` (names whose share of the collective invoices is above the grant), which the path's expenses step shows; the stay can start before its planned date; *Request the pocket money* asks for confirmation that the collective invoices are in when the centre pays them. On a project, a missing grant replaces the "committed above the grant" warning, and missing support rates for the call year are one line instead of one per participant.
- The application's `exclusion_reason` is shown on top of the form and as a list column.
- The resolution's lines show `exclusion_reason` on excluded lines to the Erasmus team (issue #792, 4.4); the
  published list and its PDF never show it, as the call's rules ask (no names; each applicant reads their own
  reason in the result email and on the portal).

### Mobilities, one screen (issue #1065)

*Mobilities* is one menu entry for the individual and the group ones. `ems.erasmus.mobility.ems_board(domain)` (`models/erasmus/mobility_board.py`) gives its lines, folded on the screen: the students by the month they leave (`date_start`, so a mobility that gets its dates moves to its month by itself), *No dates yet*, *Staff* and *Groups* (`ems.erasmus.group.mobility`, only with no search, which is about people). Each line says how many there are and what is going on (the reader's turn, late, waiting for the Direction, or up to date); each row, who, where and what comes now, with whom it waits for. The closed ones are only counted, with a link to the native list. It is read with the reader's rights and only by `PATH_READERS`; the path of all of them is one `_ems_current_steps()` call, never one per row (tested).

- The view is the kanban with `js_class="ems_erasmus_mobilities"` (`erasmus_mobilities.js`), so the search, the switch to the list and the form's pager stay native; its lines replace the cards. A native kanban cannot group by a month, an audience and a second model at once. What was unfolded is kept when coming back from a record.
- Opened from a call or a host entity, the action brings a domain: the same lines, without the groups.
- Cost, 40 mobilities, cold: 25 queries and 219 ms, against 27 and 358 ms for the cards it replaces.

### The mobility's path (issue #1002)

The team's form of an individual mobility (`view_erasmus_mobility_form`, `models/erasmus/mobility_path.py`) has the V13 prototype's shape, the same for every mobility: a blue banner (`path_eyebrow`: the level's acronym, "Minor", or "Staff"; the participant; `path_subtitle`: place and dates, or "Destination pending"), the path's six blocks in a row (`steps_rail_html`), the "Ara toca" card with the current step, who has it and its one button, the step's work open under it (only the fields that step needs), and folded below it the record (the former tabs), the summary and every step (`steps_html`). The Actions dropdown keeps every action ("More actions").

**What the Direction validates (issue #1065).** While a staff activity waits for the reader's own decision (`decision_due`: staff, proposal pending, still choosing or preparing, and `can_validate`), the banner, the path and its card give way to `.o_ems_decision`: what is proposed, where (`proposal_where`), when and how many days (`proposal_when`), the contact, notes and files; the comment (`decision_note`); and two buttons, *Validate it* (`action_validate_proposal`) and *Send it back* (`action_reject_proposal`, which asks for the comment). `decision_text` says what validating does: the absence for those days or, on a change of an activity already validated, what stays until they decide. *Validate it* asks first (Odoo's `confirm`, with its own title and labels), since it requests an absence and sends an email: Odoo's dialog is fixed text, so there are two buttons with the same action, one for a first validation and one for a change of something already validated, and neither names the person or the dates (they are in the block behind). The fields are not stored and add no permission: whoever does not decide sees the path, and a student's own destination is still decided by the team from the path's card. The record, the summary and the history stay below.

It uses `ems.erasmus.steps.mixin` as the call does (#1000): `_ems_mobility_steps()` lists the steps, the mixin resolves which is current (the first pending one), its state (`now`, `late`, or `blocked` when `by` names somebody else) and renders the blocks. The rail (`_ems_render_rail`) is the mixin's too: the blocks before the current step's ticked, its own highlighted, the later ones numbered, and a block with no step that applies (the stay of a cancelled mobility) with a dash, never a tick.

```mermaid
flowchart LR
    D[Destination<br/>turn or own proposal<br/>staff: proposal, Direction] --> S[Stay<br/>host entity, dates, project<br/>grant]
    S --> R[Record<br/>review, team uploads,<br/>signatures, participant,<br/>commitment, checklist]
    R --> P[Departure<br/>advance, its transfer,<br/>start of the stay]
    P --> F[Follow-up<br/>the stay, weekly<br/>self-assessments]
    F --> T[Return<br/>documents, EU Survey,<br/>satisfaction, refund,<br/>final payment, close]
```

| Step | Done when | Who | Button |
|---|---|---|---|
| `turn` | a destination is set | the participant (their turn, or choosing what is left); the team when the turn was missed | *Recover the turn* (dialog with the reason) |
| `proposal` (students) | the own destination is validated | team | *Validate the proposal* (rejecting, with its reason, in the card) |
| `propose`, `direction` (staff) | the Direction validated the activity | participant, then the Direction (`can_validate`) | *Validate it* or *Send it back*, in the Direction's own block (`decision_due`) |
| `host` | host entity, dates and project set | team | *Confirm the host entity* |
| `grant` | grant amount set | team | *Confirm the amounts* |
| `<stage>_review` | every document of the stage is complete; first of its block while there is something to review, last otherwise | team | *Review the documents* (one after the other) |
| `<stage>_team`, `<stage>_hand_in`, `<stage>_signatures` | the team uploaded theirs, the participant handed in theirs, every signature ticked | team; the signers named by `signatures_missing`; the participant | none |
| `commitment`, `checklist`, `return_checklist` | letter signed (family too, for a minor); required checklist of the stage ticked | participant / family; team | none |
| `prefinancing`, `transfer` | advance requested; transferred | team; the Secretary | *Request the advance* |
| `leave`, `stay` | the stay started; the stay ended | the dates | none |
| `eu_survey`, `satisfaction` | EU Survey validated; satisfaction answered or closed | participant, then team; participant | *Validate the EU Survey* |
| `refund` | `refund_pending` is 0 | team records what arrives | *Record a refund* |
| `final_payment`, `final_transfer`, `close` | final payment requested or nothing left; transferred; closed | team; the Secretary; team | *Request the final payment*, *Close the mobility* |

`<stage>` is `preparation` (block Record) or `return`. A document step only appears when the stage has such documents, and its count says how many are there ("5 of 7"): none is done while one is missing, so the return's are pending before leaving. A cancelled mobility keeps only what it did before leaving and its refund, the name of its last block.

- **Refunds.** `refund_pending` = what was transferred minus what the participant receives (all of it, for a cancelled mobility) minus `recovered_amount`. *Record a refund* adds to `recovered_amount` (never above what is owed) and leaves a note with what is still owed; closing is refused while something is owed.
- **Recovering a turn.** Clears `turn_missed`: the participant goes back to the queue in their rank order (`_ems_advance_choice`) and gets the turn now only if nobody else holds one, so two turns never run at once. The reason stays in the history.
- **Review in series** (`ems.erasmus.mobility.review.wizard`): the documents handed in of the stage on the path, not waiting for a signature, in order; *Valid, next*, *Ask for a correction* (the comment is required, the participant reads it) and *Skip*. A new file from the participant puts the document back to review and only the newest counts (`_ems_add_files`).
- **Tasks.** The Erasmus team has a task of type `mail_activity_erasmus_mobility_step` for each open mobility whose current step is theirs, and for a cancelled one while something is owed (`_ems_sync_step_tasks`). It follows the step at once: the mobility, its documents, signatures, payments, provisions, checklist and surveys inherit `ems.erasmus.step.source` (`step_sources.py`), whose create/write/unlink queue the mobility, and the tasks are synced once when the transaction ends (`cr.precommit`, as Odoo does with its tracking messages). `_cron_mobility_path` (hourly) is for what the dates change. The sync runs as the superuser, so `_ems_steps_by_record` never takes the Direction's step for the team's (`env.su` validates anything).
- **One row per thing pending.** A step somebody already has a task for (`_ems_step_activities(key)`: the Direction's or the team's validation, the EU Survey's, the Secretary's transfer, a staff member's documents) gives no task of its own, and "Inici" shows that task on the mobility's row. A step that waits for somebody is said on that row too.
- **Waiting for a signature.** A document handed in that lacks a signature has `todo_state` `to_sign` ("Pending signature"), not `to_review`: *Valid* is offered only once it can be given. Every list and the portal read it.
- **Cost.** One read of the documents, signatures, payments and surveys of the mobilities shown, whatever their number (`_ems_steps_by_record` prefetches them); then Python per mobility. Tested: two mobilities cost at most a few queries more than one.
- **The Secretary** opens the same form from a payment or an expense: the `groups=` of *Record*, *Checklist* and *Self-assessment* leave out what they do not read, and the banner and the kind of project are computed as superuser.
- **Short host entity form** (`view_partner_erasmus_host_form`): name, OID, address, email, phone, website, contact people and notes, from Host entities and from the mobility's host field. The contact form keeps everything else.
- **Why not native.** Odoo has no per-record path of steps with who has each one (see the mixin's docstring); the status bar shows one selection value. The banner, rail and card are the form's own HTML with the SCSS in `erasmus_path.scss`; the colours are shared with "Inici" in `erasmus_palette.scss`.

### Destination choice (students, art. 15)

`call.action_open_destination_choice()` (after the definitive resolution, with destinations) sets
`choice_open` and runs `_ems_advance_choice()`, which runs again after every choice, proposal,
rejection and cancellation, and when a destination is added or its places, levels or modality change
(`EmsErasmusDestination._ems_places_changed()`). Per modality:

- **One destination:** the mobilities still choosing that it suits are assigned directly, by rank and
  while it has places.
- **Several:** if no turn is open, the best-ranked mobility still choosing (`_ems_choosing`: not
  waiting for an own proposal) that some free destination suits gets `turn_deadline` = now + `choice_turn_hours` and the email
  `email_template_erasmus_choice_turn`. One turn at a time.
- **Fewer places than students:** `_ems_without_destination()` returns who the free places cannot take (by
  rank, each one in the destination that suits the fewest levels). They get no turn; the `destinations`
  step of the call's path says how many before opening the choice, and is only done once it is empty.
- On the portal they choose among `_ems_choices()` (free and suitable for their `level_id`, the
  level when the place was accepted). If none suits them, they talk to the Erasmus team (art. 15),
  which agrees an alternative (their own find, or a destination through an intermediary
  organisation) and sets it with *Set the agreed destination*: a dialog
  (`ems.erasmus.mobility.destination.wizard`, issue #786) asks for the country (required), city, host
  entity and dates, writes them on the mobility and runs `action_agree_destination`. Students only:
  staff propose their activity and the Direction validates it, so the button is hidden for staff and
  the method refuses them.
- No answer: the hourly cron `ems.ir_cron_erasmus_expire_turns` (`_cron_expire_turns`) clears the
  turn and sets `turn_missed`; the place is kept and the next one gets the turn. Once nobody in the
  modality is left to choose in order, every mobility that missed its turn gets `free_choice` (and
  the turn email, without a deadline) and can choose any destination still free.

Assigning copies country, city and dates from the destination - and its host entity, with the
entity's tutor when it has a single contact, when the destination has only one - and emails
`email_template_erasmus_mobility_assigned`.

### Proposals and their decision

The same fields serve a student's **own destination** and a staff member's **activity**:
`proposal_*`, `proposal_state` (`pending` / `validated` / `rejected`), `decision_note`,
`decided_by_id`, `decision_date`.

| | Student | Staff |
|---|---|---|
| Sent | From the portal while choosing, with the host's written commitment (required) | Filled from the application when the mobility is created (`proposal_state` empty); the staff member completes it with the exact dates (`proposal_date_start`/`_end`) and the responsible declaration for the absence (`leave_declaration`), both required, and sends it from the portal, again after a rejection |
| Validated by (`_ems_can_validate`) | Erasmus team | **Direction** (`_ems_validators`): the call's `validator_ids` (the Director and the Head of Studies of FP), never the applicant; without anyone, the administrators. The Erasmus team cannot |
| Validated | Preparing, country, city and dates from the proposal | Same |
| Rejected (needs `decision_note`) | Back to choosing the centre's destinations | Proposes another activity on the portal |

A pending proposal schedules a to-do (`mail.activity`) for every validator, marked done on the
decision; a validation emails `email_template_erasmus_mobility_assigned` (students) or
`email_template_erasmus_proposal_validated` (staff), a rejection `email_template_erasmus_proposal_rejected`.
The administrator can always validate, but gets no to-do. `decision_note` (*Comment on the
decision*) is required to reject and optional to validate; the validated email and the portal show
it.

**A change after validation (staff, issue #697):** while `_ems_can_change_proposal()` (a staff
mobility in `preparing`, not pending, `date_start` still in the future, company's today), the
participant sends a new proposal from the portal (*Change the activity or the dates*), or the team
edits the Proposal tab and clicks `action_request_revalidation`. Either sets `proposal_state =
'pending'` and asks the validators again, keeping the mobility's validated dates and its
`destination_date` (`_ems_set_state` only sets it when empty). Validating copies the new
proposal onto the mobility (the training absence follows, `_ems_sync_training_leave`); rejecting
keeps the validated activity and the email says so.

### Preparation, return and closing

- *Notify pending documents* emails `email_template_erasmus_mobility_documents` with the lines
  missing or needing changes (`_ems_documents_to_correct`: before leaving, and on return once the
  end date has passed; one filled in by the team only once it is uploaded to sign). The weekly cron `ems.ir_cron_erasmus_remind_documents`
  (`_cron_remind_documents`) sends the same email to every student mobility in preparation with any
  (or with the commitment letter or a self-assessment pending). Staff get a to-do instead
  (adriamt, 2026-11-03; `_ems_sync_documents_tasks`): one activity of type
  `ems.mail_activity_erasmus_documents` per participant, on their own contact (staff can't open a
  mobility in the backend), listing what is still to hand in on the portal and due on the earliest
  deadline; the cron refreshes it every week and deletes it once nothing is pending. Students keep
  the email: they only have the portal, where a to-do would never show.
- `preparation_complete` / `return_complete`: every required line of the stage valid and every
  step done. **Close** (`action_close`, audit D-5) needs both, the mobility assigned to a project,
  the EU Survey validated and nothing left to pay (`_ems_left_to_pay()`: every payment and invoice of
  the mobility `paid`, and no part of `grant_net` not requested yet, the final payment included).
  Closing frees a graduate's portal, so it waits for the last payment. A group mobility's closing is
  unchanged.
- **EU Survey** (audit D-8, mixin `ems.erasmus.eu.survey`, shared with the group mobilities):
  `eu_survey_state` pending → answered (`done`) → validated, read only (workflow field), and
  `eu_survey_deadline`, by default 30 days after `date_end` (`EU_SURVEY_DAYS`, editable). Once the
  stay is over (`_ems_eu_survey_open()`), the portal asks the participant to answer it and they say
  so (step `eu_survey`, `_ems_portal_eu_survey`); the team can also record it (*EU Survey
  answered*). Answering posts in the chatter and gives the Erasmus team a to-do to validate it
  (*Validate the EU Survey*). A new call's default steps have no "Final report (EU Survey)" step; a call that has it keeps it until the
  team removes it.
- **Cancel** (team): *Cancel the mobility* opens a dialog (`ems.erasmus.mobility.cancel.wizard`,
  issue #786) that asks for the reason, writes `cancel_reason` and runs `action_cancel` (which still
  refuses an empty reason). The reason shows at the top of the form only once cancelled (no
  Cancellation tab). The participant can renounce from the portal.
- **Staff absence for training** (`_ems_sync_training_leave`, run when the dates or the state
  change): once the Direction has validated the proposal, dates included, EMS files an `hr.leave` of
  `ems.leave_type_training` for those whole days (`leave_id`), submitted with the declaration the
  staff member gave with the proposal, so it follows the usual approval of that employee's absences.
  A request not decided yet follows the mobility's dates and is withdrawn (unlink) if the mobility is
  cancelled; once decided, a change or a cancellation only leaves a note on the mobility for the
  team.

### Graduates

The course transition (`_apply_graduates`) does not retire a graduate with an open mobility
(`res.partner._ems_erasmus_open_mobility`): it is reported and keeps the portal. When the mobility
is closed or cancelled, `_ems_erasmus_release_graduate()` retires an active alumnus with no open
mobility left, as the transition would have (`res.partner._ems_retire_graduate`, shared with it).

### Portal (phase 5)

`POST /my/erasmus/call/<id>/mobility/<step>` acts on the logged-in user's own mobility of that
call: `choose` (`destination_id`), `propose` (the `proposal_*` fields and
`proposal_files`), `upload` (`document_<call document id>`) and `renounce` (`reason`). The call page
shows the mobility (`ems.portal_erasmus_mobility`).
`GET /my/erasmus/call/<id>/mobility/file/<attachment id>` downloads a file to sign of their own
mobility (`prepared_attachment_ids`).

#### What the page asks for (issue #1066)

`models/erasmus/mobility_portal.py` builds one list, so the hero and what is open below it always
speak of the same thing. Whose turn it is comes from EMS's own states (the commitment pending, the
document's `todo_state`, the electronic signature, the open self-assessment weeks, the EU Survey,
the satisfaction survey).

- `_ems_portal_phase()`: `before`, `stay` or `after` while preparing, by the stay's dates.
- `_ems_portal_tasks()`: what the participant has to do, first thing first. Before leaving the
  commitment letter and the documents; during the stay the weekly self-assessment comes first;
  after it the EU Survey.
- `_ems_portal_next(tasks)` (the progress's sentence and `data-ems-task`) and `_ems_portal_hero(tasks)`
  (city, dates and title) read that list.
- The list is worked out once per page: `ems.erasmus.application._ems_portal_progress()` returns it as
  `tasks`, and the page's cards read it from there.

```mermaid
flowchart TD
    T[_ems_portal_tasks] --> H[Hero: city, dates or the first task]
    T --> B[Over to you: cards]
    T --> W[Self-assessment weeks, before the cards when they are first]
    T --> F[Folded lines: team, your documents, return, inclusion, destination and results]
```

Documents are folded by who acts on them, and confidential optional ones (inclusion) show only to a
participant who has them. After the return the whole record is one line, *My record*.

#### Group mobilities and the "Erasmus+" list

`models/erasmus/group_portal.py` is the same idea for a group mobility:

- `ems.erasmus.group.mobility._ems_portal_view(partner)`: status, sentence, strip (dates, places,
  enrolment deadline), published lists, claim and tasks. The student is never given the project's
  name or number; they appear only in the commitment letter's text.
- `ems.erasmus.group.participant._ems_portal_tasks()`: commitment letter, documents to hand in or
  sign (`ems.erasmus.application.document._ems_portal_tasks`, shared with the individual mobility),
  bank account for the pocket money, satisfaction survey.

`/my/erasmus` orders calls and group mobilities by `rank` (0: asks something now, 1: can be enrolled
in, 2: the rest): only the first one gets the large drawing, the others a compact card.

A variable set directly inside `t-call="portal.portal_layout"`, loop variables included, is seen by
the layout's breadcrumbs (the native project ones read `task`), so the group page's body is its own
template, `portal_erasmus_group_page`.

### Access (phase 5)

| Model | Erasmus team | Head of Studies | Director | Portal |
|---|---|---|---|---|
| `ems.erasmus.destination`, `.call.task`, `.mobility.task` | rwcu | r | r | via controller |
| `ems.erasmus.mobility` | rwcu | r + `decision_note` and validating staff proposals (`write()` guard) | same as Head of Studies | via controller |

A teacher reads their own staff mobility and its steps (`ems.erasmus.mobility.task`: read ACL for `group_teacher` plus `rule_erasmus_mobility_task_staff_own`, with `_staff_all` so the team's and the Head of Studies' rules are not narrowed). They tick or untick a step with `action_staff_done`/`action_staff_undo` (sudo after `staff_can_tick`/`staff_can_untick`): a step before leaving only on an open mobility; a step on return only once the stay has started (`phase` in `RETURN_TICK_PHASES`: stay and return, never once closed; P17, adriamt 2026-11-13: the news item is often written on the last day); and untick only what they ticked themselves (issue #787, 8.8). The team ticks any step at any time.

Menu *Erasmus+ > Mobilities* (team, Head of Studies, Director), with a *Proposal to validate*
filter.

## Grants, provision of services and host entities (phase 6, #697)

The coordinator calculates each participant's grant in the Beneficiary Module and enters it on the
mobility. The centre may pay part of it directly (flights, accommodation, course fees): those
**provisions of services** are deducted, and the Secretary transfers the rest to the participant
(art. 5 of both calls).

```mermaid
erDiagram
    ems_erasmus_mobility ||--o{ ems_erasmus_provision : "provision_ids"
    ems_erasmus_invoice ||--o{ ems_erasmus_provision : "provision_ids (one share per participant)"
    ems_erasmus_invoice }o--o{ ems_erasmus_mobility : "mobility_ids"
    ems_erasmus_mobility ||--o{ ems_erasmus_payment : "payment_ids"
    ems_erasmus_mobility }o--o| res_partner : "host_partner_id (is_erasmus_host), host_contact_id (its tutor)"
```

| Model | Purpose |
|---|---|
| `ems.erasmus.provision` | Part of a grant the centre pays directly: concept (travel, accommodation, course fees, other), description, amount, the invoice it comes from (optional). Added by hand on the mobility's *Grant* tab, or created by an invoice. |
| `ems.erasmus.invoice` | A supplier's invoice the centre paid for some participants: number, supplier, date, concept, project, amount, file, `mobility_ids`. Creating it, or changing its amount or participants, splits it again into equal shares (`_ems_split()`: rounded down to the cent, the remainder on the first share); a share can then be edited by hand, and `unassigned_amount` shows what is left. Changing only the concept or description updates the shares in place. `state`: to review → payment requested (`action_review`, the Erasmus team) → paid (the Secretary); see [economy.md](economy.md). |
| `ems.erasmus.payment` | An amount the Secretary transfers: `kind` prefinancing, final or single; amount; `state` to pay / paid, who and when, `receipt_ids` (the transfer receipts); the participant's IBAN and holder (`bank_account`, `bank_holder`: their first `res.partner.bank`, read with sudo). |
| `ems.erasmus.transfer.wizard` | *Register transfer*: the Secretary picks the grant payments or the invoices one bank transfer pays (several at once, e.g. a batch of grants or a travel agency's invoice), its date and its receipt. It opens with what is still to pay only (`_transfer_wizard_action`), so the list, the total and what is registered are the same; with nothing to pay it doesn't open. One `ir.attachment` is created and linked to every one of them, which become paid. |
| `ems.erasmus.project.document` | A file of a project that no other EMS record holds (the grant agreement, budget follow-up, exceptional costs, dissemination, the final report...), in one of the project's five categories (`category`), optionally about some participants, whose records then show it (see [records.md](records.md)). |

**On the mobility:** `grant_amount`, `prefinancing_percent` (default 80, above 0 and up to 100),
`provision_amount` and `grant_net` (= grant - provisions, what the participant receives).
*Request the first payment* (`action_request_prefinancing`) creates the prefinancing, `grant_net` x
percentage, or a **single** payment at 100 %. *Request the final payment*
(`action_request_final_payment`) creates the rest, `grant_net` minus every payment already
requested, so a change of the grant or the provisions after the prefinancing lands in it. Each
can be requested once (`can_request_prefinancing`, `can_request_final`), from the *preparing*
state, and never for nothing (zero or less raises). An unpaid payment can be deleted by the team
and requested again.

**Paying:** only the Secretary (or the administrator) registers a transfer
(`action_register_transfer` on payments and invoices opens the wizard) or undoes one
(`action_mark_unpaid` opens `ems.erasmus.undo.transfer.wizard`, with a required reason, audit
D-18); both write with sudo after checking the group (`_check_payer`). A direct
write of `state`/`paid_date`/`paid_by_id`/`receipt_ids` raises, a paid payment cannot be changed or
deleted and a paid invoice cannot be deleted. Invoices have the same `state`, `paid_date`,
`paid_by_id` and `receipt_ids` as payments.

**The Secretary's tasks:** every payment requested and every invoice created schedules a to-do for
whoever holds the Secretary role (`ems.role_secretary`; without anyone, the administrators),
`_ask_transfer()`; registering the transfer marks it done and undoing it schedules it again. Both
models inherit `ems.base` for it, so the Secretary sees what is left to pay every working day in
the daily pending-tasks digest (`docs/en/developers/shared/task_digest.md`), with no mechanism of
its own.

**Portal:** once the mobility is in preparation and has a grant, the participant sees it
(`_ems_portal_grant()`): the grant, each provision of services, what they receive and each payment
with its state. The call's page also links the published call.

### Configuration, one screen

The client action `ems.erasmus_configuration` (`static/src/js/backend/erasmus_configuration.js`) paints
`ems.erasmus.configuration.get_configuration()` (`models/erasmus/configuration.py`, an abstract model with no
table), because a view shows one model and these are three. It reads as the user, and only the team and the
administrator may call it.

| Section (folded in one line) | Rows | A row opens | Buttons |
|---|---|---|---|
| Host entities (unfolded at first) | Every active entity, with its city and country | The short form | *New entity*, *See the full list* (search, archived, export) |
| Organisational support rates | The last call year's, by kind of project | Nothing: they are changed in their list, line by line | *See and change the rates of every year* |
| Earlier course indicators | Every course, with its two indicators | Its form | *New course* (coordinator and administrator, by `ir.model.access`), *See the full list* |

What was unfolded is kept on coming back from a record (`useSetupAction`).

**Host entities:** `res.partner.is_erasmus_host` marks a company, school or course provider that
hosts participants; its contacts are the tutors at destination, with their email. Menu *Erasmus+ >
Configuration > Host entities > See the full list* (`action_erasmus_host_entity`: its own list and search view, the native kanban and form). The mobility's and the
destination's host fields only offer host entities, the mobility shows the tutor's email
(`host_contact_email`) and picks the tutor automatically when the entity has only one contact. The
Learning Agreement already says it is signed by the host entity (`sign_host`); sending it to the
tutor to sign waits for the integrated e-signature.

**Projects:** the team assigns each mobility to a project (`project_id`, phase 5) before entering it
in the Beneficiary Module. Payments and invoices carry the project for the Secretary. The centre's
active projects are seeded once from `data/custom/erasmus/ems.erasmus.project.csv` (agreement
number, kind, dates; maintained in the app afterwards, like every `data/custom/` record). A project
also has its `budget` (grant awarded), `final_payment_date` and `keep_until`: SEPIE asks to keep the
documents 3 years after the final payment of the grant, 5 when it is above 60,000 €.

**Economy:** what each mobility commits and has been paid, the grant's amendments, SEPIE's
transfers, the project's own expenses, the organisational support, the economic panel and its Excel
export are described in [economy.md](economy.md) (issue #762).

**Documents and exports:** the project's documents in five categories, each participant's record in
four, and the ZIP exports (a record or a whole project, with index, manifest and SHA-256 hashes,
logged) are described in [records.md](records.md). The host entity also has its Erasmus+
`erasmus_oid`.

**The host entity's form** is the general contact form (`base.view_partner_form` plus EMS's
views), whose details block (address, country, website, email, phone, OID) is hidden by
`read_only_user`, meant for the students' data. `res.partner.can_edit_erasmus_host` (non-stored:
`ems.group_erasmus` and the contact is a host entity or a host entity's tutor, issue #777) shows it
to the Erasmus team there and nowhere else. **Known limit, decided with the coordinator
(2026-11-09):** that form also reads student data (`ems.enrollment`, `ems.enrollment.slot`,
`ems.authorization`, `ems.student.benefit`, `ems.student.document`, `ems.study`), which
`ems.group_erasmus` alone cannot, so a team member must also be a teacher (both are today), or the form
ends in an access error. A form of its own for host entities would lift this limit.

**An invoice is either a group's or some participants'** (`_check_group_or_participants`, issue
#777): `mobility_ids` makes shares of the participants' grants and `group_mobility_id` counts in the
group's figures and pocket money, so both at once would count it twice. A group's invoice has no
shares, so its `unassigned_amount` is 0. The constraint only checks what is written from now on.

### Access (phase 6)

| Model | Erasmus team | Secretary | Head of Studies / Director |
|---|---|---|---|
| `ems.erasmus.provision`, `.invoice` | rwcu | r (+ register the invoice's transfer) | r (Director, issue #762) |
| `ems.erasmus.project.document` | rwcu | rwc | r |
| `ems.erasmus.transfer.wizard`, `.undo.transfer.wizard` | - | rwcu | - |
| `ems.erasmus.payment` | rwcu (unpaid only; `write()` guard) | r + register the transfer (wizard) | r (Director, without the bank account) |

Undoing a transfer (`action_mark_unpaid`, Secretary, through its wizard) posts in the payment's or
invoice's chatter who undid it and why, when it had been paid and by whom, with its receipts attached; its state is tracked. A paid
invoice cannot change, as a paid payment cannot. The first payment (prefinancing or single) and the
final one exist once per mobility: a unique index (`ems_erasmus_payment_once_per_mobility`, created in
`init()`, so on install and on upgrade) refuses a second one requested at the same moment, which the
check in `action_request_*` cannot see from its own transaction. A payment is only requested for a
mobility in preparation or closed.
| `ems.erasmus.call`, `.project` | rwcu | r | r |
| `res.partner` | r every contact; wc only host entities and their contacts (`rule_contact_erasmus_*`) | (unchanged) | (unchanged) |

The mobility's *Grant* tab and its grant columns are only for the team (`groups=`), so the Head of
Studies and the Director, who read mobilities, never load the grant models. Menus *Erasmus+ >
Configuration* (team), *Erasmus+ > Projects* (team, Secretary and, read-only, the Director) and *Erasmus+ > Payments > Grant payments*,
*Services paid by the centre* and *Project expenses* (the Secretary only, issue #1001: the team and the Director read them in each project's tabs). The project form's tabs follow the same split (mobilities:
team and Head of Studies; services paid by the centre, project expenses and payments: team, Secretary and Director). The
Secretary also enters services paid by the centre and reads the individual and group mobilities to say whom they are for (issue #791; `rule_erasmus_mobility_staff_all`, `rule_erasmus_group_mobility_head_of_studies`).

## Erasmus+ history (`ems.erasmus.history`)

A person's Erasmus+ participations as EMS has them: a read-only SQL view (`_auto = False`,
`models/erasmus/history.py`), one line per individual mobility and one per group mobility
participant, leaving out cancelled mobilities and withdrawn participants. It keeps text and dates
only (the call's or group mobility's name, project kind, country, city, dates, *Planned* or
*Completed*), so whoever reads it needs no access to the Erasmus+ models.

```mermaid
flowchart LR
    M[ems.erasmus.mobility<br/>not cancelled] --> H[ems.erasmus.history]
    P[ems.erasmus.group.participant<br/>active, mobility not cancelled] --> H
    H --> F[Student form<br/>Studies tab, under the academic history]
    H --> A[Application<br/>Scoring fold, for First mobility]
```

- `res.partner.erasmus_history_ids` shows it on the contact form, under the academic history, to the
  same roles that read that history (teachers, Secretary, Head of Studies, academic admin, student
  data reader) plus the Erasmus team; hidden when empty.
- `ems.erasmus.application.erasmus_history_ids` (related) shows it in the application's *Scoring*
  fold, next to *First mobility*, which the team still sets by hand: the history only starts with
  the mobilities that go through EMS (the first call managed with it is 2026-2027), so earlier
  years are not in it unless they are imported.

| Model | Teacher / Secretary / Head of Studies / admin / student data reader / Erasmus team |
|---|---|
| `ems.erasmus.history` | r |

### Review of 2026-11-02 (end-to-end walk-through by role)

- **Record status (`ems.erasmus.application.document.todo_state`)**: what the record shows, so that
  only what the participant has to do now is red. A missing mobility document is *waiting_team*
  when the team uploads it (or fills it in first), *not_yet* while the destination is not set, before
  its opening day or, for a return document, before the end of the stay; the portal's count, the
  "what to do now" box and the backend list use it. `signature_progress` ("2 / 3") replaces the two
  signature columns in the record's list.
- **Call form**: the links of the *Applications* fold follow the phase (`has_provisional_resolution`,
  `has_final_resolution`), the latest first; the tie warning stays outside the folds. Issue #1003: one
  notebook, whose pages follow the phase: the selection ones until `has_final_resolution`, the mobility
  ones from then on, *Resolutions* once closed (with the places, editable there after the definitive
  resolution). `group[name=settings]` shows the fields in draft and, once published, a folded read-only
  `<details class="o_ems_erasmus_call_settings">` whose summary says who it is for and the course. Issue #767: the *Configuration* fold starts with two blocks,
  *Settings* and *Calendar* (notes 2.3 and 2.6 of the 46.0 review: no `is_accepting` nor
  `reminder_days`), with the four deadlines folded in a `<details>` element (an Odoo 18 form has no foldable group of its own; the form compiler keeps plain HTML elements); the mobility pages only
  show with `has_final_resolution` (lines added later still reach every mobility through
  `_ems_sync_requirements`); on a staff call, *Documents* is hidden. *Evaluation committee* shows
  once published. The modalities list shows the project only on a staff call.
- **Ranking**: `ranking_result` (non-stored) gives the cut of the places; the menu's ranking is
  ordered by call, with its column. The application list counts `documents_to_review` (never on a
  draft nor on one never submitted, `NOT_APPLIED`); the call's **Applications** opens them in
  tabs (issue #1065, above), where drafts only show under "All"; the full list keeps the
  `submitted_only` filter. A line
  marked *Needs changes* that has a file shows a second ✓ with `confirm=` (issue #978; the plain one,
  only on a file pending review, issue #859). The application form's documents card shows each line's `check_state` as a badge coloured by `file_state` (the line greyed out when
  optional or not applicable), the files that count (`current_attachment_ids`), the `link_url` of a
  link and, optional, `attachment_ids` (*Every version*).
- **Interviews**: `ems.erasmus.interview.schedule` (wizard, Actions of the call) gives the admitted
  applicants consecutive slots, in the order of its `line_ids` (`ems.erasmus.interview.schedule.line`,
  a `sequence` handle: a many2many would read back in the applications' own `_order` and lose the
  order the team chose), the same place and evaluators, and sends the calls. The evaluators'
  tasks (one per interview, done on submitting it) are scheduled quietly
  (`mail_activity_quick_update`) and each evaluator gets the whole list as an `ems.info_notice` on the
  call (`_ems_notify_evaluators`), in their next daily summary, not one email per interview. The interview
  form shows the fixed questions and keeps annex 4's descriptors in each criterion's "?"; interviews and plan ratings have
  **Submit and next** (`action_submit_next`). The wizard's `deadline_warning` (non-stored) names the
  applicants whose slot ends after the call's `interview_deadline`: a warning shown above the list,
  never a block. An interview is submitted only from its `interview_date` on, by anyone, and never
  without one (`_ems_check_submit_time`, a hook of `ems.erasmus.evaluation.action_submit` that plan
  ratings leave empty), compared with the centre's clock (`call._ems_now()`); issue #969.
- **Plan ratings**: `rating_status` (stored) shows an abstention as such.
- **Direction**: `scores_hidden` (non-stored, `depends_context('uid')`) replaces the zeros of a staff
  application with an explanation while the panel rates (`_ems_panel_pending`, shared with
  `_read_format`); the *Pending validation* list (`action_erasmus_mobility_to_validate`, with no menu of its own since issue #1001); the
  place offers and claims are not in their menu.
- **Sync of a mobility's documents** (`ems.erasmus.mobility._ems_sync_requirements`) reads as
  superuser: the Director validating a staff proposal does not see the confidential health card, and
  it was created again.
- **Staff proposal**: the country is taken from the application's "city and country" text
  (`_ems_country_in`, in every installed language).
- **Emails**: every Erasmus+ template uses `ems.mail_layout_erasmus`, the Erasmus+ family of EMS's
  card layout (see [EMS email layout](../shared/mail_layout.md)), headed "EMS / Erasmus+" instead of
  Odoo's "Your <model>" ("El vostre Sol·licitud Erasmus+").
- **Team**: the administrator is not in `group_erasmus`/`group_erasmus_coordinator` (they got every
  team to-do); they keep every right through `group_academic_admin`.

### Dates and numbers in the screens (issue #778)

- **Dates:** every datetime in an Erasmus+ view has Odoo's `show_time: False`, so it reads as a day
  in lists and read-only fields. Odoo's own datetime input ignores that option while editing, which
  is what we want: an editable deadline keeps its hour (`show_seconds: False` removes the seconds),
  because a typed date with no time would close it at 00:00, a day early. Hours are kept on purpose
  on `application/interview.interview_date`, `interview.schedule.date_start` (appointments),
  `mobility.turn_deadline` (counted in hours) and the `deadline` of `offer` and `offer.wizard` (any
  time of the day). The portal still shows hours. `TestErasmusDatesNumbers` walks every view and
  fails on a new datetime that doesn't follow this.
- **A 0 that means nothing:** `ems_blank_zero` (`static/src/js/backend/blank_zero_field.js`) is
  Odoo's integer widget printing nothing for 0, with the view's placeholder while editing: no limit
  and any length (`support.rate.band_to`, `min_days`), no data (`quality.history.staff_*`), not
  known (`diffusion.recipient_count`). `ems_blank_zero_float` is the same for a float: not entered
  (`application.grade_average_certificate`, placeholder *Not entered*; `application.grade_average`
  while pending). Odoo has no option for this
  and `invisible` would hide the input of an editable list's row or a form. Only the display
  changes: the column still holds 0.

### Texts of the screens (issue #779)

- **Commission:** the call's rules (art. 10) say *Comissió*, so every Catalan and Spanish text of an
  Erasmus+ record says so too, never *Tribunal*. The English source and the code keep "panel".
- **One English word, two translations:** a label that needs another translation only in Erasmus+
  (e.g. "Submitted" feminine, "Students" as *Alumnat*) has its own block in the `.po`, with the same
  msgid and only the Erasmus+ references. Odoo binds a block to its references, so it works; never
  merge those blocks.
- **Short list headers** are `string=` on the list's field, so a form keeps its full label. The
  earlier courses' list hides the source, which reads in full in its own form.
- **`ems_score_out_of`** (`static/src/js/backend/score_out_of_field.js`): Odoo's float widget with
  `options="{'max': 40}"`, printing "36 / 40". The maximums are the call rules' and
  `TestErasmusLabels` checks them against the code's scales (they add up to 100 and 10).
- **A complete document** offers `action_mark_needs_change` as **Reopen**: the same button twice in
  the view. `can_mark_needs_change` and `can_reopen` (computed on the document line) say which one
  shows, so the lists and forms that carry it share one rule: neither is offered once the file
  is sent back, or for a document the team provides that nobody signs.

### Selection lists (issue #781)

- **Ranking:** `action_erasmus_ranking` opens `view_erasmus_ranking_common_list` from the menu
  (what every call has, grouped by call); `action_view_ranking` opens a call's own list, with the
  student criteria grouped by modality or the staff criteria in one list. The menu doesn't group by
  modality because a staff call ranks everyone together, and a modality would split it. No list
  colours its rows (the resolution does, with its legend); the state badge has the colour.
- **`aggregator=None` on ranks and scores:** Odoo sums an integer or a float in a group's row, which
  means nothing for a position or a score. It must be `None`: `fields_get()` then leaves the key out,
  and the client leaves the field out of the group's order. `False` reaches the server, which fails
  with "Aggregate method is mandatory" when a `default_order` or a click on the column orders by it.
- **Plan ratings** open grouped by applicant (`search_default_group_applicant`), with two stored
  fields for the group's row: `rated_count` (1 for a submitted rating, summed) and `plan_mean`
  (related to the application's `plan_score`, `max`). An average of `score` would be wrong: an
  abstention and a rating still to come are stored as 0, and Odoo's float column has no NULL. Both
  are computed on upgrade; the row's own cell is `invisible`.
- **Mobility documents of a call:** the list has five columns and a line opens a dialog with the rest;
  `parent.audience` hides the legal guardian's and the centre's tutor's signature on a staff call.
- **Documents of an application:** `review_comment` only shows where it says something, and the
  *Results* fold says the resolution's kind, with no zeros on an admission list.

### Mobility, group, project, economy and configuration lists (issue #782)

- **Mobilities:** the list shows `record_progress` (non-stored, computed for the page only) and
  short headers (`Ready`, `Back`); the proposal's state and the rank are optional. The search view
  has *Students* / *Staff* filters on the stored `audience`. `view_erasmus_mobility_kanban` groups
  the cards by `phase`, the columns in the process order (`_group_expand_phase()`; no drag and drop: a phase changes through the form's actions).
  *Pending validation* (`action_erasmus_mobility_to_validate`) has its own list,
  `view_erasmus_mobility_to_validate_list`: what was proposed (`proposal_*`), the same for the
  Direction and the Erasmus team.
- **A mobility's record table:** who handles each line is `responsible` (non-stored, the call
  document's `handled_by` with one-word labels), apart from `todo_state`, whose `waiting_team` reads
  *Waiting for the team* (also on the portal). The table shows `current_attachment_ids`;
  `prepared_attachment_ids` (the team's upload) only on lines the team hands over, `attachment_ids`
  (every version, editable) optional.
- **Group mobility:** the Selection tab starts with `registration_ids` (the columns of the ranking:
  rank, name, group, `ranking_average`, proposed and final result); the history of the selection
  (`selection_history`: dates, notes, published lists, claims) closes the tab. The *Participants* fold
  shows seven columns and never colours a withdrawal's missing documents.
- **Projects:** the list has no `active` toggle (archived from Actions); both mobility tables have
  a separator and hide when empty. The exports log reads `ems.erasmus.export.subject` (non-stored:
  the scope plus the participant's or the group's name, from `_ems_target_name()`, shared with the
  display name) and leaves the counts blank on a participants' spreadsheet (`ems_blank_zero`).
- **Economy:** the comparison pivot opens with three measures (grant, committed, available); the
  expense lists show one amount, `counted_amount`, titled *Amount* (`amount` is optional, *Amount
  entered*). The economic panel and the project list both call `kind` *Kind*.
- **Quality:** `ems.erasmus.satisfaction` has no pivot view: the quality screen's satisfaction
  breakdown gives the same means.
- **Configuration:** *Host entities* has its own list and search view (no student-group search
  panel): name, country, city, OID and `res.partner.erasmus_mobility_count` (non-stored, one
  `_read_group` per mobility model for the whole page, cancelled ones aside; split into
  `erasmus_individual_count`/`erasmus_group_count` for the host entity's buttons, issue #784). The organisational
  support rates open grouped by year, newest first; `call_year` has `aggregator=None` on rates and
  projects so that a group's row never sums years.

### Staff screens in use during the 2026-27 calls (issue #810)

- **Dialogs with text fields:** the staff application and activity-proposal wizards carry Odoo's own
  `o_field_highlight` form class (every field's line visible before it is clicked) and native
  `placeholder`s with an example of what to write. The document upload dialog says which files it
  expects.
- **Lists with text buttons:** `ems.css` narrows `th.o_list_button` to 64px for icon-only buttons
  inside `attachment_ids`; a list whose buttons carry their text (*Hand in*, *Sign it here*, *PDF*)
  opts out with the class `o_ems_list_text_buttons` on its `<list>`.
- **The staff application's *Your documents* fold** shows what the applicant needs (as *My mobility*):
  `current_attachment_ids` (*Handed in*) and `todo_state`, whose `missing` value reads *To hand in*
  everywhere (portal included); `review_comment` only once submitted. The review columns stay in
  the team's form.
- **Staff ranking:** short criterion headers (`string`), the full name in `help`.
- **Staff resolution:** `ems.erasmus.resolution.call_audience` (related) hides the `modality_id`
  column for a staff call; `score_total` reads *Score*.
- **Plan rating:** each plan text under its own label at full width (a `div`, not a `group`, whose
  label column squeezed the long texts).
- **`file_state`'s `missing`** also reads *To hand in*, as `todo_state`: the family's portal and the
  coordinator's *From the application* block use it.
- **The teacher's *My mobility*:** `staff_record_summary` (*You have handed in 1 of 4*) counts the
  mobility's required lines with `handled_by == 'participant'` handed in (`file_state` to review or
  complete): neither what the team uploads or prepares to sign nor the application's lines (the old
  `record_progress` "1 / 6" counted the identity document handed in with the application, which the
  teacher's list never shows). *From the Erasmus team* and *Comment for the applicant* are
  `column_invisible` until `record_has_team_files`/`record_has_comments`. A read-only *Grant* section
  shows `grant_net` (*Your grant*), `grant_paid` (paid payments) and `grant_to_receive`
  (`grant_net - grant_paid`, never below 0); these and `provision_amount`/`grant_net` are
  `compute_sudo`, since a teacher has no access to payments, provisions or invoices.
- **Proposal dialog:** the activity selection has a `placeholder` example too (Odoo's
  `SelectionField` shows it as the empty option), greyed by `static/src/scss/backend/selection_placeholder.scss`
  with Odoo's `$input-placeholder-color` (SCSS: Odoo has no CSS variable for it).
- **Project economy:** the payments warning counts only requested payments (*N requested payments
  still to make*); `pending_amount` reads *Committed, not paid yet*, its help explaining the
  difference.
- **Invoices list:** `project_label` (non-stored) shows the invoice's project, or its participants'
  (`mobility_ids.project_id`); *Various* when there are several. `project_id` itself is unchanged
  (it is the project of an invoice of no mobility, see *Economy*).
- **Quality:** the panel's filters carry `o_field_highlight`; the satisfaction lists and *Earlier
  courses* use short headers with the full name in `help`; the latter's staff columns are
  `optional="hide"`.

### Empty lists and help texts (issue #783)

- The Erasmus+ list actions that open filtered (*Interviews to score*, *Claims*, *Pending validation*,
  *Group mobilities*) carry a `help` that says why the list is empty instead of Odoo's "Create a new
  document".
- Help where a field was blank: placeholders on the call's `description` and the group's
  `programme`; a line over the project's documents, with `record_complete_count` as a native
  `progressbar` (`max_value: record_count`); the quality screen explains its
  figures under each one and in a folded block (the PDF keeps the full text). A group participant shows
  only its name inside its group (`ems_participant_name_only`, a `depends_context` on the display name,
  passed through the follow-up's `log_ids` context).
- The portal's breadcrumb bar (`portal.portal_breadcrumbs`, inherited by `portal_erasmus_breadcrumbs`)
  names the page from `erasmus_breadcrumb`, a value each controller sets (the call, the group mobility
  or the published list): a `call` variable would leak from the overview's loop.
- The commitment letter on the portal is one template, `portal_erasmus_commitment_letter`, folded in a
  `<details>` for the student's and the family's forms alike.
- A staff call gets no preparation steps (`_ems_preparation_tasks('staff')`): no preparation
  sessions, and the activities left for the groups are on Moodle.

### Form headers and smart buttons (issue #784)

- **Call:** every button shows a count (`_compute_step_counts`, one `_read_group` per model for the
  whole set, read as superuser: only numbers, each list still applies the reader's rights). *Ranking*
  stays after the definitive resolution.
- **Application:** total score and rank on top; the documents in a card and the answers in the
  *Application details* fold; the teacher's file as a *Staff record*
  button (`action_open_employee`).
- **Mobility:** the team's actions pass `ems_mobility_short_name`, so the breadcrumb (a
  `depends_context` display name) is only the participant; the application is a button
  (`action_open_application`) and the rank stays on it. While the mobility is *choosing*, its empty
  destination fields are hidden. The record is a `progressbar` (`record_done` / `record_total`), with
  `record_overdue` the only red; the portal shows the same bar. The EU Survey shows once `stay_over`
  (date_end passed, or done). The commitment letter says its state in one line
  (`commitment_status`, `commitment_guardian_status` on the `ems.erasmus.commitment` mixin, so the
  group participants get it too). Staff never see the self-assessment tab.
- **Offers:** the native `remaining_days` widget on `deadline`, only while pending.
- **Group mobility:** one line of dates (planned until the final ones exist; travel only when it
  differs, or for the team once the final dates are set). `travel_paid_by` is the positive form of
  `no_direct_costs` (computed with an inverse, no new column).
- **Project:** the retention fields go to the Documentation tab; the Economy tab does not repeat the
  category 03 documents, and shows the figures from before EMS
  only when set or for calls before 2026.
- **Host entity:** *Mobilities* and *Group mobilities* buttons (`erasmus_individual_count`,
  `erasmus_group_count`), and the native *Meetings* (calendar) and *Relations* (partner_multi_relation)
  buttons hidden on host entities.
