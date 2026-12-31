# Technical Reference: Erasmus+ quality (`ems.erasmus.satisfaction`, `ems.erasmus.quality.panel`)

The Erasmus+ part of the centre's quality system (ISO 9001) and of the Mobilitat FP network's
annual report: two indicators, a satisfaction survey every participant answers when the stay is
over, and one screen with the figures (issue #1044). Code:

| File | What |
|------|------|
| `models/erasmus/satisfaction.py` | The survey, each call's own interest |
| `models/erasmus/student_interest.py` | The students' interest of a course, by person |
| `models/erasmus/quality_panel.py` | The screen and the PDF's values |
| `models/erasmus/quality.py` | Earlier courses, diffusion, Mobilitat FP evidence |
| `models/erasmus/public_page.py` | The title and date of a public web page |
| `views/erasmus/quality/views.xml`, `static/src/js/backend/target_line_field.js` | The screen and its charts |
| `reports/erasmus/report_erasmus_quality.xml` | The PDF |

The survey's portal routes are in `controllers/portal_erasmus.py` (`/my/erasmus/satisfaction/<id>`) and
its emails in `mails/erasmus/satisfaction.xml`.

## Indicators

| Indicator | Calculation | Target |
|-----------|-------------|--------|
| Student interest of a course | Students who asked for a grant, individual or of a group / students of CFGM, CFGS and EFPS x 100 | > 5 % |
| Satisfaction | Average of the scores (1-10) answered | > 8.5 |
| Staff interest | Applicant teachers / target teachers x 100, staff calls | none set |
| Response rate | Answered surveys / surveys opened (stays over) | none |

### Student interest

**Definition in force from the course 2026-2027 (for the ISO audit).** `ems.course._ems_erasmus_student_interest()`:

- **Applicants:** the students with a submitted application (any state but `draft`/`not_submitted`) to a
  students' call of the course, plus those with an enrolment (`ems.erasmus.group.registration`) in a group
  mobility of the course. A set of people: each one once, whatever the number of calls and groups. Renouncing
  or withdrawing later changes nothing. A participant the team adds by hand has no enrolment and does not count.
- **Target:** every student of CFGM, CFGS or EFPS (`TARGET_LEVELS`), once. Students of other levels are in
  neither count: `applied_level_id` (mixin `ems.erasmus.applied.level`, on both models) stores the level on the
  day of the application, so that moving on to another group never changes a past course.
- **Frozen:** `ems.course.erasmus_target_count`/`erasmus_target_date` are written once, when the course's first
  definitive resolution is published (`ems.erasmus.resolution._ems_after_publish`; a students' call or a group
  mobility). Until then the target is counted live. The applicants are never frozen: nobody applies to a closed call.

Up to 2025-2026 the coordination counted the students *admitted*. Those courses are a manual load (below), and
the evolution's line is not joined between courses counted differently.

```mermaid
flowchart LR
    A[Applications to the course's<br/>students' calls] --> P((Each student<br/>once))
    G[Enrolments in the course's<br/>group mobilities] --> P
    P --> R[Student interest %]
    T[Students of CFGM, CFGS, EFPS] -- frozen with the first<br/>definitive resolution --> R
```

### A call's own interest

`ems.erasmus.call._ems_interest_by_call()`: the applicants of each call out of who could apply to it, the rule of
`_ems_eligible_partners()`. Students' call: the students of its levels. Staff call: the teachers of its FP levels
(CFGB, CFGM, CFGS, EFPS, PFI by default) plus the Direction that validates (Director and Head of Studies of FP).
Frozen on the call (`interest_applicant_count`, `interest_target_count`, `interest_date`) with its definitive
resolution. It feeds the breakdown and the evolution's staff column, never the students' indicator.

### Satisfaction

It counts every participant: individual students and staff, and every active participant of a group mobility
(students, leader, companions). The **course** of a survey is the call's (or the group mobility's), never the year
the stay ends. Satisfaction and the response rate are always counted when the screen opens.

## Survey lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: stay over (cron hourly, or end of a group stay, or on closing)
    pending --> answered: participant answers on the portal
    pending --> not_answered: coordinator, with a reason
    answered --> [*]
    not_answered --> [*]
```

- **Opening**: `_cron_satisfaction` (hourly, nothing before 9:00 in the centre) calls
  `_ems_open_ended()`: an individual mobility `preparing` whose `date_end` has passed, and every
  active participant of a group mobility in `return` (or in `stay` past its `date_end`).
  `action_end_stay` of a group mobility opens them at once, and closing a mobility opens a missing
  one before checking it.
- **Telling the participant**: students get `email_template_erasmus_satisfaction` (on opening, and
  as a reminder 3 and 7 days later, `reminder_count`). Staff (an internal user) get one to-do on
  their contact instead, like their mobility documents, due the day the survey opens (it shows as
  today or late, and their daily summary repeats it while it is pending); it is removed when the
  survey is answered or closed. On the portal, a pending survey shows as a banner on `/my` and on
  the Erasmus+ page, saying it is the centre's satisfaction survey, not the EU Survey; the link of
  a survey already answered shows the thanks message.
- **Answer** (`_ems_portal_answer`): a score from 1 to 10 (SQL check too); 6 or lower needs
  `what_failed`. The portal first shows a confirmation step for a low score ("You have given a X out
  of 10. Is that right?") with the mandatory "What did not work?". The comment is optional.
- **Closing a mobility** (`ems.erasmus.mobility.action_close`, after every other check, and
  `ems.erasmus.group.mobility.action_close`) needs every survey answered or `not_answered`
  (`_ems_check_satisfaction`). `action_mark_not_answered` is for the coordinator (and the
  administrator) only: the reason (`not_answered_reason`, in the *Without an answer* section) is
  written first, then the button is pressed, with no confirmation dialog; without a reason EMS asks
  for it.

## Improvement actions

`action_create_improvement` turns a low score into an `ems.quality.action` of type `improvement`
in the Quality app (no scope, the survey's course), with the participant type, host entity, score,
what did not work and the comment, and **never the participant's name**. It is created as the team
member who presses the button (they then manage it like any action they create) or, for one who
may not create actions, with sudo, left to the quality committee; one who may not even read it (not a
teacher) gets a notification instead of the form, which would end in an access error. One action per
survey. On the survey, `can_open_improvement` (`has_access('read')` on the action) decides whether
the action's field is a link; otherwise its name and state show without one.

## The screen

`ems.erasmus.quality.panel`, a transient model whose form is the *Quality* menu's only screen. `action_open_panel()`
(a server action that creates it, so its title is "Quality" and not "New") opens it on the company's
`current_course_id`. From top to bottom:

| Part | Field | Follows |
|------|-------|---------|
| A card per indicator (issue #1065): target, figure, met or not (icon and text) and where it comes from | `interest_card_html`, `satisfaction_card_html` | The course |
| Inside the same card, its evolution: a chart with its target line and, for the interest, why the line is cut | `interest_chart`, `satisfaction_chart`, `criterion_note` | Every course |
| "2 low scores without improvement · Review", only with some | `low_note`, `action_open_low_scores` | The course |
| Folded: the surveys and the diffusion actions that count | `survey_ids`, `diffusion_ids` | The course |
| Folded: the same figures of every course in a table, with the staff's interest | `evolution_html` | Every course |
| Folded: breakdown and filters | `breakdown_html` | The course and the filters (`FILTERS`) |
| Folded: how it is calculated | static text | - |

- **Look:** the calm Erasmus+ forms' one (`erasmus_path.scss`, the `.o_ems_call_form` list of selectors); what only this
  screen has is in `erasmus_quality.scss`.
- **One calculation:** `_ems_course_figures()` returns every course's figures at once; the cards, the evolution
  and the PDF all read it, so they cannot disagree. No query per course, call or group mobility
  (`test_no_query_per_call_nor_per_group_mobility`).
- **No data** is `None`, never 0: "No data yet", no badge, no point on the chart.
- **Nothing to do here:** the screen is for reading figures; what is pending is in [Inici](erasmus.md#inici-issues-1001-1056-and-1065).
- **The breakdown** lists each staff call's interest, and the students' only for the call or the project chosen
  (the course's is the card). Calls are never added up there: whoever applied to two would count twice. A
  project's interest is that of the calls of its mobilities, shared with any other project of the same calls.
  There is no minimum group size: every row shows whatever there is.
- Figures are rounded half up to one decimal (81.25 % shows 81.3 %).

### The charts

`widget="ems_target_line"` on a `Json` field, drawn with the Chart.js Odoo bundles. Odoo's own graph view was ruled
out: it draws the rows of a stored model (these figures come from three models and a manual load), and it has no
target line, no cut in the line and no value over each point. The canvas carries the figures in its `aria-label`,
and the folded "Evolution by course" shows them as text.

### Cost

Measured on the development database (3 calls with applicants, 26 surveys): the whole screen 0.39 s cold (61 queries)
and 28 ms warm (17), 1.6 MB of memory at its peak. With 5 more calls, 2,500 more applications and 500 more surveys,
the same 61 and 17 queries, 35 ms warm. The surveys and the diffusion actions of the course are the only records read
whole, 10 per page in the browser.

## Earlier course indicators (manual load)

`ems.erasmus.quality.history`: one row per course before EMS kept the figures (`course_name` as EMS
names courses, `2022-2023`, since those courses may not exist as `ems.course`), with applicants and
target (students, staff), the average satisfaction (0-10, other scales converted), n and the
`source`. The coordinator edits them (Erasmus+ › Configuration › Earlier course indicators); the team reads them.
The evolution marks each one "(manual load)", and uses it only for what EMS has no figure of its own.

`interest_criterion` says who was counted: `admitted` (the default, the coordination's criterion up to
2025-2026) or `applicants`. The interest line is cut between two courses with a different one, and
`criterion_note` explains it; once the applicants of those courses are loaded, the line joins again.
The centre's four courses 2022-2023 to 2025-2026 are seeded from
`data/custom/erasmus/ems.erasmus.quality.history.csv` (frozen once created, like every `data/custom/` record).

## Diffusion actions

`ems.erasmus.diffusion` (objective 4 of the Mobilitat FP network, `DIFFUSION_TARGET` = 10 a year): date, action,
link, channel, generic audience (never names), people reached, course, call, evidence files. Erasmus team: full access.

- **What counts** (`is_counted`, stored): the channels of `COUNTED_CHANNELS` (session, event, website, social media,
  press) and the notice of a call's opening (`is_opening`). Any other email does not. The screen, its target and the
  ZIP only take those; the whole list shows every one.
- **A call's opening** is recorded by `ems.erasmus.call._ems_announce`, once per call however many times the notice is
  sent, in the centre's language. The reminder before it closes is not recorded. `is_opening` and `is_automatic` are
  read-only on the server too (`check_workflow_create`/`check_workflow_write`).
- **The same link once per course:** SQL constraint on `(course_id, url_key)`; `url_key` drops the scheme, `www.`, the
  final slash, the fragment and the tracking parameters.

### Reading the link

```mermaid
sequenceDiagram
    actor Team as Erasmus+ team
    participant Panel as quality.panel
    participant Page as public_page
    participant Web
    Team->>Panel: pastes the link, Add
    Panel->>Panel: _ems_check_access, repeated link
    Panel->>Page: read_public_page(url)
    loop up to 4 redirects
        Page->>Page: check_public_url, resolve, every address public
        Page->>Web: GET, to the address checked
    end
    Page-->>Panel: title and date, or empty
    Panel-->>Team: dialog, editable
```

The server opens an address a user typed, so `public_page.py` allows only `http`/`https` on their own ports, with no
user in the address, and to addresses that are all public. It resolves the name once and connects to that very
address (a name that answers something else the second time gains nothing), and checks again after each redirect.
Limits: 4 s per connection and read, 8 s per page, 512 KB. A page that cannot be read is not an error: the title and
the date are typed in. Odoo's own link preview (`mail.tools.link_preview`) was ruled out: it follows a redirect to any
address and reads no date. The tests never use the network.

## Quality report (PDF)

`ems.action_report_erasmus_quality`, from the screen's Actions menu (file name "Erasmus+ quality report - <course or
call>"; each heading stays with its table). `_ems_report_values()`: the course's two indicators, the evolution and its
note, the breakdown with the filters chosen, the improvement actions of the surveys selected (code, content, state,
deadline), the generation date and how each figure is calculated. It is also added by itself to the project ZIP
(`05_Informe_final_i_auditoria/`, the panel filtered by the project, with no course: no indicators, only the
evolution and the project's breakdown).

## Mobilitat FP evidence

From the panel with a course chosen, Actions › Mobilitat FP evidence (ZIP): an `ems.erasmus.export`
of scope `network` (logged and downloaded like the other exports, `controllers/erasmus_export.py`),
laid out like the network's Drive:

| Folder | Content |
|--------|---------|
| `1-gestio` | The Erasmus+ team's meetings of the course: minutes of the workgroup set in Settings (`res.company.erasmus_workgroup_id`) - date, code, title. Without that setting the folder holds a "Read me" text saying so |
| `2-documentacio` | The calls published with their calendar (CSV) and their rules PDF; every published list with its totals by result (no names); the % of participants with every required document |
| `3-mobilitats` | The quality report of the course (PDF) |
| `4-difusio` | The diffusion actions of the course that count (CSV with the link, dates as dd/mm/yyyy) and their evidence files |

No personal data: only totals, generic audiences and documents that are public anyway (the rules).

## Access control

| Who | Screen | Surveys | Participant's name | Close without answer | Improvement action |
|-----|-------|---------|--------------------|----------------------|--------------------|
| Erasmus team (`group_erasmus`: coordinator and mobility technician) | yes | read | yes | no | yes |
| Erasmus coordinator | yes | read, write the reason | yes | yes | yes |
| Administrator (`group_academic_admin`) | yes | read, write | yes | yes | yes |
| Participant | no | own pending survey, on the portal | - | - | - |

Earlier course indicators: the team reads, the coordinator and the administrator edit. Diffusion actions: the
whole team. The Mobilitat FP evidence: the Erasmus team and the administrator.

The name is shown only to the Erasmus team and the administrator, with field `groups`
(`NAMES_GROUPS`) on `partner_id`, `mobility_id` and `group_participant_id` (and on the mobility's
`satisfaction_ids`); `display_name` never contains it, and neither the PDF report nor the
Mobilitat FP ZIP carry any name. The mobility form
shows `satisfaction_state` (computed with sudo) to the whole team; the group mobility form, the
answered/total count.
