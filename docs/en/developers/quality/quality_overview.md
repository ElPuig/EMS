# Technical Reference: quality management (`ems.quality.*`)

## Overview

The `ems.quality.*` models bring the centre's ISO 9001 quality management system inside EMS. **This
document is the area overview**; each model gets its own reference as it lands. The design of record for
the whole feature, including the phases still to come, is in the body of issue #495.

**Phase 1 (this one) delivers the foundation:** the embedded process map, the documentary structure
(processes, procedures and documents, each with its Drive link), and the unified action/agreement model. It is visible only to quality coordination and management; the
staff-facing application arrives in phase 2 with the minutes.

**Module files:** `models/quality/` · **Views:** `views/quality/` · **Security:**
`security/groups.xml`, `security/ir.model.access.csv`, `security/rules/quality.xml`

---

## Model map

```mermaid
graph TD
    PROC["ems.quality.process<br/><i>PE1…PS2</i>"] --> PROCED["ems.quality.procedure<br/><i>PE3.01, PE3.04…</i>"]
    PROCED --> DOC["ems.quality.document<br/><i>controlled documents</i>"]
    PROC --> DOC
    ACT["ems.quality.action<br/><i>agreement / action</i>"] --> FUP["ems.quality.followup"]
    ROLE --> PROCED
    ROLE --> DOC
    ROLE --> ACT
    COURSE["ems.course"] --> ACT
    DOC -. "supersedes" .-> DOC
    ACT -. "phase 2+: origin" .-> FUTURE["minutes, records,<br/>objectives, audits"]
```

Three ideas carry the whole area and are worth stating before the field tables:

1. **One owner per piece of information.** A controlled document lives in the centre's Drive, and its
   version, state, dates and owner are written there and only there. EMS keeps where each document sits
   in the structure and its link, nothing else, so nobody updates the same thing twice.
2. **Responsibility is a post, not a person.** Every owner field of an action points at `ems.role`
   (Director, Head of studies, Secretary, Quality coordinator…) and resolves to the employee holding it. The centre's own
   records work this way, and it survives someone changing job in September.
3. **An agreement and an improvement action are the same thing.** One model, `ems.quality.action`, with a
   `type`. That is what makes a single "what do I owe and by when" screen possible instead of one per
   origin. Meetings > Agreements (`action_minute_agreement`) is that screen for the staff:
   it opens on the facets *Mine*, *Where I am involved* (same filter group, so ORed) and *Open*.
4. **State is computed, never typed.** It derives from the latest follow-up entry, so changing state
   requires recording why.

---

## Documentary structure

Three models, under `Quality > Documentation`, that hold **only the structure and the links**:

| Model | Fields |
|-------|--------|
| `ems.quality.process` | `code` (unique, `PE1`…`PS2`), `name`, `kind` (`strategic` / `key` / `support`), `owner_role_id` (the post answering for it, behind *My processes*), `sequence`, `active`, `procedure_ids`, `document_ids`, `url`, `embed_url` |
| `ems.quality.procedure` | `code` (unique, `PE3.01`), `name`, `process_id` (required), `document_ids`, `active`, `url`, `embed_url` |
| `ems.quality.document` | `code` (unique when set, nullable: some documents have no code yet), `name`, `procedure_id`, `process_id` (computed from the procedure, editable when there is none), `url`, `embed_url`, `is_process_map`, `active` |

A process and a procedure each have their own sheet in Drive (the one the process map links to), so
all three carry a link, through the shared abstract model `ems.quality.link` (`models/quality/link.py`).
The process and procedure forms show it in a first **Document** tab.

There is deliberately **no version, state, date, owner or distribution field**: the document itself, in
Drive, is the only place those are kept. A document no longer in force is archived (`active = False`).

### One link per record, previewed inside EMS

`url` (from `ems.quality.link`) is the ordinary address people copy from the browser; **Open document**
(`action_open_document`) opens it in a new tab, where Google Docs edits it. `embed_url` is derived from it
(`_EMBEDDABLE_LINKS` in `models/quality/link.py`, which also accepts the `/u/<n>/` form some links carry): Google's own `/preview` address for Docs, Sheets,
Slides, Drawings and Drive files, which the forms show in an `<iframe>` across the full width of the window (the three forms carry
`class="o_quality_wide_form"`, `static/src/css/backend/quality_document.css`) (field widget
`ems_quality_document_preview`, `static/src/js/backend/quality_document_fields.js`). No second link, no
"Publish to the web" copy and no extra module: the frame is served by Google and follows the file's own
sharing, so the viewer's browser must be signed in to a Google account that can open the file. Any other
address gets no preview, only the button.

### Process map

`Quality > Documentation > Process map` is a server action
(`ems.action_quality_process_map_open` → `ems.quality.document.action_open_process_map()`) that opens the
form of the document with `is_process_map` set, so the map is an ordinary document of the structure: its
link is changed from its own form. A constraint keeps a single one marked. Seeded as
`__import__.quality_doc_process_map` ("Mapa de processos", the Drive title), without its link.

### Read-only until "Edit"

The three models inherit `ems.quality.edit.mode` (`models/quality/edit_mode.py`): a non-stored
`edit_mode` that always loads False (True for a record being created) and, through
`ems.quality.can.edit` (`models/shared/can_edit_mixin.py`, shared with the working schedule form), `can_edit` (`has_access('write')`, non-stored, `@api.depends_context('uid')`). Every field of their forms is `readonly="not edit_mode"`, and the header shows
an **Edit** button (field widget `ems_quality_edit_mode`) only when `can_edit`. Pressing it sets
`edit_mode` on the client; saving or discarding reloads the record, so it comes back read-only. Record
access is unchanged: this is only about not presenting every field as editable by default.

### Minutes: read-only for whoever may only read them

The minutes list (`action_minute`) opens on *Mine* or *Awaiting my approval* (same filter group, so ORed),
*Meeting minutes* and *Current course*. *Mine* covers whoever writes the minute and whoever was convened to it,
attendee or absentee: a meeting somebody missed, or one held by email they have not answered yet, is theirs too.

`ems.minute` inherits `ems.quality.can.edit` too, without the "Edit" step: a minute is written live,
so whoever may write it gets it editable straight away. Whoever may only read it (an attendee or an
absentee, who were both convened and get its draft; a department colleague: see `rule_minute_teacher` vs `rule_minute_teacher_write` in
`security/rules/quality.xml`) gets it read-only. The form's `js_class="ems_minute_form"`
(`static/src/js/backend/minute_form.js`) adds an `onRootLoaded` hook that switches the record to
`readonly` mode when `can_edit` is False, and back to `edit` when it is True, on every load (the pager
moves between minutes the user may and may not write); its autosave skips a read-only record and must never take
the cursor out of the text being written (issue #755): when only existing lines changed it saves with
`reload: false`, so nothing is redrawn; when the changes add one2many lines (which need the reload for their ids) it
remembers which text box had the focus (its position among the form's text boxes) and the caret's offset, and puts
them back after the redraw. Every
header action and the attendance kiosk buttons are also `invisible="not can_edit or ..."`, since each
of them writes the minute. The record rules stay the only real guarantee.

The three forms use `js_class="ems_quality_form"` (`QualityFormRenderer` in
`static/src/js/backend/quality_document_fields.js`), which always opens them on their first tab, the
record's own document: Odoo otherwise restores the last tab opened on the same form, even for another
record. Their embedded procedure and document lists use the field widget `ems_quality_linked_rows`
(`QualityLinkedRowsField`, same file): while the form is read-only, clicking a row opens that record in
its own form, with the parent kept in the breadcrumbs; while editing, a click edits the row in place.

There is no configuration menu: everyone with the *Quality* menu consults the structure under
*Documentation*, and whoever may write changes it with *Edit* on the record itself. The document list is
not editable in place, so every change goes through the form. Its *Load links* button (quality
coordination and management) opens `ems.quality.document.link.import`, which fills `url` from a
`code,url` file in one go, matching each code against documents, procedures and processes, and a line
that is no code against the exact name of a document without one (the strategic documents and the process
map; a name shared by several matches none and is reported).

### Why the links are not in the data files

The links point into the centre's Drive, and several of those documents are shared by link: publishing
them in this public repository would expose them. So `url` is not a `data/custom/` CSV column; it is
filled in from the interface, or loaded with the wizard from a file kept outside the repository.

The three models are **seeded once and then frozen**, like every `data/custom/` record
(`res.company._ems_freeze_living_custom_data()`, see `../shared/data_loading.md`): the quality
coordination keeps the structure from the interface, and no upgrade reverts those edits.

### Why the seeded names are in Catalan

The process map, the procedures, the document registry, the minute types and the minute sections are
seeded from `data/custom/quality/*.csv` with their **Catalan** names, taken verbatim from the centre's
own controlled documents. Those records are owned by `__import__`, and `.po` translation never reaches
them: the exporter (`TranslationModuleReader._export_translatable_records`) only looks at
`ir_model_data` rows whose `module` is a module being exported, and `__import__` is not a module. The
value written by the CSV — stored under the `en_US` key of the jsonb field — is therefore what every
reader sees, whatever their language, so it has to be the wording the centre actually uses.

Module strings (field labels, menus, buttons, report headings, selection values) are unaffected: they
stay English in the source and are translated through `i18n/ca_ES.po` and `i18n/es_ES.po` as usual.

## `ems.minute` — sections and how they are filled in

A minute gets one `ems.minute.section.value` per section of its type (`_ems_build_sections`). How each
one is written depends on its `kind`:

| Kind | Written as | Counts as filled (for a required section) |
|---|---|---|
| `text`, `requests`, `meeting_calendar`; `development` when the minute has no items | its own text box (`is_written`, `ems_text_blocks` widget), printed in the PDF | its `content` |
| `development` with items to discuss | composed from the items on sending for approval | its `content` |
| `team_constitution` | the **Team** block: `team_date_from`/`team_date_to` and the `member_line_ids` table (member, post in the team: facilitator or member, speciality, identification number) | at least one member; sending for approval and approving also need a facilitator (`_ems_check_team`) |
| `objectives` | the `objective_line_ids` table of the **Team** block (objective, indicator, acceptance, target) | at least one objective |
| `board_difficulties`, `board_statistics`, `board_students` | the evaluation board blocks, see [evaluation_board_minute.md](evaluation_board_minute.md) | |
| the rest (`agenda`, `agreements`, `pending_topics`, `annexes`, `signature`, ...) | their own blocks of the form | |

`section_kinds` (non-stored) lists the kinds of the minute's type, comma-separated: the form shows a
block by the type's sections, never by rows already there, since nothing else adds the first one (issue
#906: the Team block was shown only once it had a row, so an improvement team's constitution could be
neither filled in nor approved). `action_approve` refuses a minute with a required section still empty
(`ems.minute.section.value._ems_is_filled()`, per the table above).

**The agenda** (`agenda_html`, sent with the call and the opening email of a thread) is never typed in:
`_ems_agenda_entries()` builds it from the type's sections flagged `in_agenda`, in their order, and the
section of kind `agenda` unfolds into the items to discuss (`agenda_ids`, ordered by `sequence`, dragged
by their handle in the "Items to discuss" tab). Approving the previous minute appears only when there is
one; following up the agreements only when `followed_agreement_ids` has any, and then always, even if
the type leaves that section out (the staff meeting's does): it goes right after approving the previous
minute, since the form's follow-up block shows by the data, not by the type.

`agenda_ids` and `section_value_ids` appear twice in the form (a tab to prepare the meeting, a block to
write it). The web client keeps the last occurrence's list order, so both lists carry
`default_order="sequence, id"`: without it the handle in the tab shows but cannot move anything.

Issue #907: an improvement team is registered in AGAI at the end of the course with its facilitator and
its members (the collaborators) and their identification numbers, so the constitution (EM-CONST) and the
closing (EM-FI) minutes both carry the `team_constitution` section and print the identification
(`print_identification`). `_ems_preload_team()` fills `member_line_ids` when the minute is created and
when its workgroup changes in the form: a copy of the team of the workgroup's latest minute this course
that has one (so the closing minute starts from the constitution, facilitator and specialities
included), or else the workgroup's `employee_ids` as members. One search per minute created, nothing
per line. `_ems_check_team()` refuses to open the sending dialog, to send (`action_submit`) and to
approve a minute with that section and no facilitator. The former "secretary" post was folded into
"member" (`migrations/18.0.0.55.1/pre-migrate.py`).

## `ems.minute` — lifecycle

**Language.** The title (`name`) and the scope (`scope_name`) are stored computes, so they are built in
the centre language (`res.company.ems_lang`, through `res.company._ems_centre_env()`, see
[company.md](../settings/company.md)) rather than in the language of whoever creates the minute; the PDF,
the call and the codes (`common.scope_code`) use the same language.

A meeting minute goes through four states; an evidence record (a minute type of kind `record`) skips the
meeting and goes straight from draft to approval.

```mermaid
stateDiagram-v2
    [*] --> draft: created
    draft --> meeting: Start the meeting
    meeting --> draft: Back to preparing the meeting
    meeting --> to_approve: Send for approval
    draft --> to_approve: Send for approval (evidence record)
    to_approve --> meeting: Back to the meeting
    to_approve --> draft: Back to draft (evidence record)
    to_approve --> approved: Approve
    approved --> to_approve: Undo the approval
    approved --> [*]
```

**The state is only moved by those methods** (`ems.signed.record`): `write()` and `create()` refuse a
state other than the current one (or, creating, other than draft) unless it comes from them
(`_ems_state_flow()`, an unforgeable context value, see `models/shared/server_flag.py`) or from `env.su`.
Each method also checks, for everybody but the server's own flows, that it is called from where the
form has its button: an RPC call does nothing the screen does not offer. The state is not copied, so a
duplicate starts as a draft.

| Change | Method | Who | What else happens |
|---|---|---|---|
| (before sending for approval) Send the call | `action_send_call` | whoever can write it | emails the convened; no change of state |
| (in draft) Delete | `action_delete` (`unlink`) | whoever can write it (`rule_minute_teacher_unlink`, draft only) | its agenda, lines and agreements go with it, and its NFC session while still a draft; `_unlink_only_draft` refuses any other state, for every role |
| Start the meeting | `action_start_meeting` | whoever can write it | the minute opens for writing; with the NFC tag, its kiosk can be opened |
| Back to preparing / to the meeting / to draft | `action_back_to_draft`, `action_back_to_meeting` | whoever can write it | back to preparing is refused once its NFC session has been opened |
| Send for approval | `action_open_submit_dialog` → `ems.minute.submit.wizard.action_confirm` → `action_submit` (an evidence record calls `action_submit` straight away) | whoever can write it | NFC attendance copied into the lists; the development composed from the items; *Approve the minute* task for the approver |
| (meeting or waiting for approval) Send the draft to the participants | `action_send_draft`, also from the submit dialog's *Also send the draft to the participants* | whoever can write it | emails everybody convened, whether they came or not: the attendees and absentees who have a `work_email` (with a link to `/report/pdf/ems.report_minute/<id>`, the draft as it stands) and each guest with an email (with the PDF attached, having no account); a note "Draft sent to N people" |
| Approve | `action_approve` | **whoever gives the approval** (`can_approve`) | approval date set, PDF rendered and attached; approval task done; its agreements announced (tasks and notices); the approved minute emailed to everybody convened (`_ems_send_approved()`: the staff in one message with a link to the stored PDF, `/web/content/<pdf_attachment_id>`; each guest with an email, the PDF attached; a meeting held by email by its thread) and a note "Approved minute sent to N people" |
| (approved) Undo the approval | `action_reopen` | whoever gives the approval, whoever answers for the scope (`_ems_approver_candidates`) and whoever wrote it with their chain of command (`redactor_scope_user_ids`): `can_reopen` / `_ems_user_may_reopen` | back to `to_approve` (written with sudo, since the record rules never let anybody write an approved minute); `approval_date` and `pdf_attachment_id` cleared, the previous PDF stays attached to the record; a note in its history; the approval task comes back. Approving again sets the new date and PDF and announces its agreements again: `_ems_sync_tasks` brings the tasks in line with what the minute now says, and `_ems_queue_notice(once=True)` skips a notice a user already had in the same words (compared as plain text), so only what changed is told |

"Whoever can write it" is the write rule (`rule_minute_teacher_write`): the writer and their chain of
command (`redactor_scope_user_ids`: a Seminar Chief above the teacher who writes it edits it even when a
Department Chief above both approves it), the person named to approve it and their chain of command, and,
only while nobody is named, the holders of its approver post (a post held by many, such as Tutor/a or Cap de
departament, would otherwise open every minute of the type to all of them: issue #883), while it is not
approved, plus quality coordination and the administrator. The rules that depend on "whoever can write the minute" (its agreements, their follow-up, its
NFC attendance session) use the same two chains. Approving is narrower (`_ems_user_may_approve`): the
person named in **Approved by** or anybody above them in the chain of command, who stands in when they are
away (`approver_scope_user_ids`, non-stored and searchable: that employee's `tutor_scope_user_ids`, so
their Department or Seminar Chief, Head or Deputy Head of Studies and the Director, never a chief of
another branch); while nobody is named, a holder of the post in **Approved by (post)**; plus the
administrator (`group_academic_admin`, top of the pyramid) and the superuser. Never the writer just for
having written it. The check runs in `action_approve` before anything is written, since approving then records the
approving employee as **Approved by** (which differs from the person named only when the administrator
approves on their behalf). Every change of state asks for confirmation (`confirm=` on its button).

**The lines of a minute follow it** (issue #907): its section values, agenda items, guests, pending
topics, agreement reviews, team members and objectives, and the evaluation board's difficulties and
students, have no record rules of their own. They inherit `ems.minute.line.mixin`, which overrides
`_check_access` (as `mail.activity` defers to its document): a line is read by whoever reads its minute
and created, written or deleted by whoever may write it, so the approval that freezes a minute freezes its
lines too, and whoever sees every minute (`rule_minute_oversight`) sees their lines. Its `_search` keeps
only the lines of the minutes the user reads. Record rules written through `minute_id` would not do: a
rule's domain is evaluated without the rules of the model it goes through, so they would have to copy the
minute's domains (as the evaluation board lines did until then). Cost, measured on the dev database: opening
a minute's seven line lists cold goes from 49 to 106 queries (50 to 98 ms), since the minute's rules are
evaluated on each list's search and read; warm, nothing.

Sending for approval records who did it and when (`submitted_by_id`, `submission_date`), cleared again
when the minute goes back to the meeting or to draft. In the PDF, each signature cell carries, under the
name, the stamp of its side once it has happened: "Sent for approval in EMS" (who sent it, when, the
minute's code) under the writer, "Approved in EMS" (who approved it, `approval_date`, the code) under the
approver; until then the same room is left blank. The stamp is the shared QWeb template
`ems.report_validation_stamp` (`reports/shared/report_validation_stamp.xml`), the same one the
convalidation resolution prints; like there, it is EMS's record of who did it, not a qualified electronic
signature (issue #530).

Every page of the minute's PDF names, under the company footer, the ISO 9001 controlled document it is
printed on ("PE3.01.22 Model d'acta i de registre d'evidències (EMS) – Revisió: 02/11/2026"). The text is
fixed in `reports/minute_report.xml` (`ems_footer_note`), verbatim and not translatable, so a new revision
of that model means editing it there. Any report can do the same: `ems_footer_note`, set before calling
`web.external_layout`, is printed by `ems.external_layout_footer_note`
(`reports/shared/report_layout_footer_note.xml`), hooked under `company.report_footer` in each of Odoo's
seven layouts, since the company can pick any of them (issue #769).

**Filing in Drive (issue #769).** `ems.signed.record` keeps one copy of each record's PDF in the shared drive
folder of the setting `res.company.minute_drive_folder_url` (a folder link or its bare id, read by
`_ems_drive_folder_id()`; nothing is filed while it is empty or `google_ws_enabled` is off). Its `create()`, and
its `write()` whenever `state` is written, queue `_ems_upload_to_drive` (queue_job, `identity_key`
`ems_drive_upload_<model>_<id>`, so several changes in a row file it once); the job renders the record as it stands,
or takes the approval's `pdf_attachment_id` once approved, and creates `<code>.pdf` in the folder or replaces the
content of the file it already has (`drive_file_id`, `drive_url`, shown on the minute's form), filing it again if
that file was deleted in Drive (404). It locks the record's row first (`_gw_lock_for_creation`), so two jobs of
the same record never both create a file. `unlink()` queues `_ems_drive_trash` for the deleted records' files
(sent to the shared drive's bin). Edits between two changes of state reach Drive at the next one, deliberately:
the minute saves itself while being written, and an upload per autosave would be one render and one Drive call
every few seconds. The client is `google.workspace.mixin._gw_get_drive_service()`, the same service account as the
Directory integration with the `drive` scope; it acts as itself (no domain-wide delegation), so it only needs to
be a member (Content manager) of the shared drive, and a service account has no storage of its own, which is why
the folder must be in a shared drive (`supportsAllDrives`). `google_ws_dry_run` only logs. Built on Drive's own API
rather than a module: Odoo 18's `cloud_storage_google` stores chatter attachments in a Google Cloud Storage
bucket, not in Drive, and storage backends move every attachment, while this is one named file per record in a
folder people browse.

**Attendees and absentees** (`attendee_ids`, `absentee_ids`) exclude each other: `_check_attendee_not_absent`
refuses anybody in both, and the form shows both with `ems_exclusive_tags`
(`static/src/js/backend/exclusive_tags_field.js`, option `exclusive_with` naming the sibling field), a
`many2many_tags` that takes whoever is added to one off the other and lets a tag be dragged between them.

**People on leave** (issue #776). With attendance written by hand, `_ems_sync_leaves()` moves to
`absentee_ids` every attendee with an absence overlapping the meeting (`start_datetime` + `duration`), using
the attendance session's `ems.meeting.presence._ems_on_leave()` (the guard duty board's absences, approved
or requested), and appends "<name>: Has an absence" to `absence_notes` (`_ems_leave_note()`, centre
language), keeping whatever the writer typed. `on_leave_ids` records whom EMS moved: somebody the writer
puts back among the attendees is not moved again, and somebody whose absence is gone goes back to the
attendees (if still among the absentees) and loses the note. It runs in `create()` and on `write()` of
`attendance_mode`, `start_datetime`, `duration`, `attendee_ids` or `state` (so moving to the meeting looks
again), only for `draft`/`meeting` minutes of kind `meeting`, guarded by the `ems_leave_sync` context.
`_ems_preload_attendees()` clears `on_leave_ids` and takes the new attendees off the absentees, so a new scope
is looked at from scratch. With the NFC tag, the session does it (see `meeting_presence.md`); its lines are
created from the attendees plus `on_leave_ids`, so switching from by hand to the tag loses nobody.

**People from outside EMS** (`ems.minute.guest`, the minute's `guest_ids`): a student's family, a teacher
from another school, a speaker. No employee record and no account: first name, surname, an optional email
(validated with `email_normalize`), an optional organisation or relationship, and *Present* (ticked by
default; unticked for somebody invited who did not come). They are written by hand whatever the attendance
mode (they have no tag), count in `attendee_count` when present, and the PDF lists them with the attendees
or the absentees by name and organisation. Their email is never printed. A guest is only sent the call
(`action_send_call`) when *Send them the call* (`send_call`, which needs an email) is ticked, without the
backend link to the previous minute, which they could not open; they count in `call_recipient_count`. Access is the same as the minute's other line models (ACL, no rule of their own). The form keeps the table hidden behind a switch (`show_guests`, non-stored, computed from
`guest_ids` and editable) until somebody is added, so the attendance block stays short.

**Annexes** (issue #803): `annex_attachment_ids`, files uploaded from the writer's computer
(`ir.attachment`, `many2many_binary` widget, the native upload), in the form's *Annexes* block and listed
in the PDF. A file uploaded while the minute is still unsaved has no `res_id`, so
`ir.attachment` only lets its uploader read it; `_ems_link_annex_files()` (from `create()` and from
`write()` of `annex_attachment_ids`) gives it the minute's `res_model`/`res_id`, so it follows the minute's
own access (whoever reads the minute downloads it, whoever writes it removes it). It only takes over files
the person saving uploaded (or any, under superuser). The list is read-only once approved.

### How the meeting emails are sent (issue #1009)

The call, the draft and the approved minute (`_ems_mail_people`) go to each person in a message of their
own, as EMS's other mass emails do (strikes, notices): one message to the whole staff was refused by the
outgoing server (Amazon SES accepts at most 50 recipients per message, `554 Recipient count exceeds 50`)
and nobody got the call of a *claustre*. The body is rendered once for the staff and once for the guests
(`_ems_meeting_mail_vals`), and one `mail.mail` is created per address.

They are queued, not sent within the click: the screen answers at once whatever the number of people,
and Odoo's mail queue (`mail.ir_cron_mail_scheduler_action`) sends them in the background, in batches
over one SMTP connection. That cron runs hourly, so `_ems_mail_people` wakes it up (`_trigger()`) and the
emails leave within seconds. A message the server refuses stays in *Settings → Technical → Emails* with
the reason, where it can be retried.

### Meetings held by email (issue #822)

A meeting held by email is a **modality** of any meeting minute (`modality = 'email'`, "By email"), not a type
of its own: the minute keeps its type, scope and numbering, so it follows on from the earlier minutes of the
same scope (previous minute, carried agreements and pending topics) and shows in the default "Meeting minutes"
filter. The minute's own chatter is the thread. It reuses the meeting's states; what changes is how it is held.
Only a type with a section of kind `requests` (the centre's "Precs i preguntes", `__import__.minute_section_requests`)
can be held by email (`_check_email_modality`): that is where the answers are written.

```mermaid
sequenceDiagram
    participant W as Writer
    participant M as Minute (chatter)
    participant P as Participants
    W->>M: Open the thread (action_start_meeting)
    M->>P: Opening email (agenda, reply_deadline), Reply-To = catchall
    P->>M: Answers by email (incoming mail server)
    Note over M: _ems_file_intervention: under "Precs i preguntes", author to the attendees
    P->>M: Intervention on an item (wizard in EMS)
    Note over M: under the item's notes, posted to the thread
    M->>P: Every message, to every follower
    W->>M: Send for approval + draft (by the thread)
    P->>M: Answers to the draft (stay in the chatter)
```

- **Preparing:** `reply_deadline` ("Answers until") replaces the time, duration, room and attendance mode
  (always `manual`, never a kiosk: the modality onchange and `create()` force it). No call is sent
  (`action_send_call` refuses it); `place_name` says "By email".
- **Opening** (`action_start_meeting` → `_ems_open_thread()`): needs `reply_deadline` and somebody convened with an
  email. Everybody convened (`attendee_ids | absentee_ids`, through `work_contact_id`) follows the minute with
  the *Discussions* subtype only, `start_datetime` becomes now, and all of them move to `absentee_ids`; the opening
  email (`ems.minute_thread_open_email`) is posted with `_ems_thread_post()`, a `message_post` of subtype
  `mt_comment` flagged `ems_thread_own_post`, so its `Reply-To` is the catchall address and it is not an intervention.
  It can no longer go back to being prepared (`action_back_to_draft`).
- **Everybody gets every message by email:** `_notify_get_recipients()` turns `inbox` recipients into `email` for
  the `mt_comment` messages of a minute held by email, so a user who reads notifications inside Odoo is not left
  out of a mailing list. Tracking messages and notes are untouched. Whoever is taken off the lists of an open
  thread is unsubscribed (`write()` → `_ems_thread_unsubscribe()`), unless they write or approve the minute.
- **Answers:** `_message_post_after_hook()` → `_ems_file_intervention()` writes every `comment`/`email` message of
  subtype `mt_comment` (an answer fetched from the mailbox, or a message written in the chatter) while the minute is
  in `meeting`, through `_ems_add_intervention()`: appended to the `requests` section's content as "**author**
  (date and time, in the centre's language and timezone)" followed by the body without the quoted text
  (`_without_quoted_text()`: the nodes `odoo.tools.mail.tag_quote` marked `data-o-mail-quote`; an answer that only
  quotes is skipped). The author is resolved to an employee by `work_contact_id` or user partner and moves from the
  absentees to the attendees; an answer from an address EMS does not know is written under that address and names
  nobody. The text is then plain minute content, which whoever writes the minute edits like the rest.
- **Interventions from EMS:** `ems.minute.intervention.wizard` (Actions → Add interventions, offered while
  `can_intervene`: the minute is held by email, in `meeting`, and the user's employee is convened, whether or not
  they can write the minute). `default_get` lays out one `ems.minute.intervention.wizard.line` per agenda item, in
  its order, plus one for the `requests` section; the lines left empty are skipped. Each written line goes into its
  item's `notes` (or the `requests` section) with `_ems_add_intervention()` under `sudo`, and all of them are posted
  on the thread as a single message from the user ("On item N: name" before each part), flagged
  `ems_thread_own_post`: one email to everybody, and nothing written twice. On sending for approval, the items'
  notes become the development of the session as in any meeting.
- **Draft:** `action_send_draft` posts `ems.minute_thread_draft_email` on the thread (`_ems_send_draft_by_thread()`,
  link to the PDF) instead of the per-recipient `mail.mail`. Whatever is answered to it (state `to_approve`) only
  stays in the chatter for the writer to apply; nothing holds the approval.

Filing runs with `sudo`, since the incoming email is processed by the mail gateway. Cost per message: one indexed
employee lookup and one write of the section (or item), whatever the size of the thread; unsubscribing on a list
change is one query on the minute's followers. The production circuit (catchall, incoming mail server) is the one
described in [chatter_email_answers.md](../shared/chatter_email_answers.md); on a development machine nothing is
fetched, so this is tested with `message_process()` (`tests/test_quality_minute_thread.py`,
`tests/test_quality_minute_thread_tour.py`). The section kind `requests` was set on existing installations by
`migrations/18.0.0.50.0/post-migrate.py`.

### Who can start each kind of minute

`ems.minute.type` declares it with two fields, set per type in **Meetings → Configuration → Minute
types**: `starter_role_ids` (the posts whose holders can start it for any scope) and `starter_scope`
(also the people of its own scope, only for that scope). With neither set, anybody can.

| Scope | Its people (`_ems_scope_records()`) |
|---|---|
| department | the department's Department and Seminar Chiefs and those above them (`manager_id`/`seminar_chief_id.tutor_scope_user_ids`) |
| teaching_team | the group's tutor and those above them (`tutor_id.tutor_scope_user_ids`), and whoever teaches the group (`ems.teaching`) |
| workgroup | its members |

Academic and quality administrators can always start any kind (`_ems_starts_anywhere()`).

- The type dropdown only offers `can_start` types (non-stored, `depends_context('uid')`, searchable).
- When the user can only start the chosen type for their own scope, `start_scope_restricted` and
  `start_department_ids`/`start_group_ids`/`start_workgroup_ids` narrow the scope dropdown.
- `_check_can_start` (constraint on type and scope) refuses the rest, as the user making the change;
  minutes created by the system (`sudo`) are not checked.
- Every minute has the scope its type asks for (`_check_scope_is_set`, also for `sudo`; the form marks
  the same fields required). A generic type's `scope_choice` has no default: it starts empty and must
  be chosen (`none` = no particular scope, attendees added by hand, numbered under the type's code);
  a choice of department, workgroup or group then requires that record. `_ems_missing_scope_field()`
  names what is still missing, and the code preview waits for it.

Seeded values (`data/custom/quality/ems.minute.type.csv`): generic open to all; department and
teaching team by their scope; claustre by Director, Head of Studies, Deputy Head of Studies and
Secretary; improvement team constitution and closing by the quality coordinator, its meetings also
by the team's members.

## `ems.quality.action` — agreements and improvement actions

| Field | Type | Notes |
|-------|------|-------|
| `code` | `Char`, readonly | Issued by sequence — see *Numbering* |
| `name` | `Char`, required | "Action to take" / "Agreement" |
| `description` | `Html` | |
| `type` | `Selection`, required | `agreement`, `immediate`, `repair`, `corrective`, `preventive`, `improvement`, `change` |
| `responsible_role_id` | `Many2one → ems.role` | |
| `responsible_employee_ids` | `Many2many → hr.employee` | The centre's real data holds values like "\<name\> + volunteers", so several people must be expressible alongside the post |
| `responsible_workgroup_ids` | `Many2many → ems.workgroup` | A team answering as a whole (the management team "Equip directiu", the committee, an improvement team; issue #889). Its **current** members are responsible people: `ems.workgroup.write()` re-syncs the tasks and followers of its open agreements when its members change |
| `deadline_date` | `Date` | |
| `deadline_text` | `Char` | Real deadlines are often prose ("by the final meeting of the year"); both are kept |
| `resources` | `Char` | |
| `completion_criteria` / `efficacy_criteria` | `Text` | "When will it be finished" / "How will efficacy be measured" |
| `department_id` / `workgroup_id` / `group_id` / `is_centre` | | The scope: drives the sequence, the filters and the record rules |
| `course_id` | `Many2one → ems.course`, required | |
| `followup_ids` | `One2many` | |
| `state` | `Selection`, computed, stored | See *State* |
| `deadline_state` | `Selection` (`late`), computed, searchable, not stored | Past its deadline and not closed; from the mixin `ems.quality.deadline`, shared with the quality records |

Phase 2 onwards adds the origin (`minute_id`, `issue_id`, `objective_id`, `audit_id`, `review_id`), of
which exactly one is set.

## `ems.quality.followup`

| Field | Type | Notes |
|-------|------|-------|
| `date` | `Date`, required | Checked by `_ems_check_date()`, see below |
| `state` | `Selection`, required | The five stages below |
| `description` | `Text`, required | What happened |
| `author_employee_id` | `Many2one → hr.employee` | Defaults to the current user's employee |
| `action_id` | `Many2one` | Phase 3 adds `issue_id`, with exactly one of the two set |

---

## State

```
no owner and no deadline yet     → New (pending)
planned but no follow-up yet     → Analysed (planning)
otherwise                        → the state of the latest follow-up entry
```

The five stages, matching the centre's own vocabulary: `new` New (pending), `analysed` Analysed
(planning), `in_progress` In progress (implementation), `review` Review (measuring efficacy), `closed`
Closed. **Open means anything not closed** — there is no separate open flag, and no editable state field:
moving forward requires a follow-up entry, which is what keeps the reason on record.

Since the latest entry by date sets the state, `create()`/`write()` of `ems.quality.followup` check its date
(`_ems_check_date()`, agreements and quality records alike): from 2000 on (`EARLIEST_YEAR`), not in the future,
and in order. A new entry is never dated before one already there (same day allowed); a corrected date stays
between its neighbours. Server code (`env.su`) is exempt: the entry a minute writes carries the meeting's date,
whenever the minute is written up. An entry left dated ahead by a meeting to come does not block today's. The
date pickers offer no future day (`max_date`), but the server is what decides.

An agreement can be closed at any moment, including in the minute that takes it (a decision nobody has to
carry out): **Done** on its card in the minute (`is_closed_in_minute`) adds a `closed` follow-up entry dated
and signed as the minute (`_ems_sync_minute_closure`, sudo, the same reasoning as the review of an agreement
in a later minute), kept in `minute_followup_id` so unticking it removes that entry again. The minute's PDF
prints "Done" in its deadline column, and it is not carried into the next minute.
The text EMS writes into a follow-up entry on its own (an agreement done or reviewed in a minute with
nothing written about it), and the internal note every entry posts on the agreement, are stored, so
they are in the centre's language (`res.company._ems_centre_env()`), whatever language the writer works in.

## Numbering

`ir.sequence`, one per (scope, element type, course), resolved or created on demand by
`ems.quality.action._ems_sequence_for_scope()`. A hand-rolled `max + 1` is not used: it loses to
concurrent writes when two people approve records at the same time.

| Element | Code | Counter |
|---|---|---|
| Agreement or action | `ACORD-INF-2026-27-012` | per scope and course |
| Records (phase 3) | `NC-2026-27-007` | per centre and course |
| Action of a record | `NC-2026-27-007/2` | per record (`_ems_code_from_issue()`): the record's actions never take a number from the centre's agreements, so that counter keeps no gaps |

The academic year segment comes from `ems.course.short_code`, a stored computed field (`2026-27`) that is
the single source of that string. Note `ir.sequence.number_next_actual` is live application state and must
never appear in a data file.

---

## Access control

Quality coordination is `ems.group_quality_admin` and the quality committee is `ems.group_quality`
("Committee member", implied by coordination; see below for how it is kept in step with the committee
workgroup).

| Model | Teacher | Dept. head | Head of studies | Secretariat | Quality coord. | Committee | Management |
|---|---|---|---|---|---|---|---|
| `ems.quality.process` | — | R | R | R | R+W | R | R+W |
| `ems.quality.procedure` | — | R | R | R | R+W | R | R+W |
| `ems.quality.document` | R | R+W | R | R | R+W | R | R+W |
| `ems.quality.action` | R own scopes, W content of their actions out of a minute | R own scopes, W content in their line | R+W content in their line | R own scopes | R+W all | R+W all | R+W content in their line |
| `ems.quality.followup` | R as its action, W when responsible | R as its action, W when responsible or in their line | R as its action, W in their line | R as its action | R+W all | R+W all | R as its action, W in their line |
| `ems.minute` | R own scopes, W own | R+W own, R their departments | R their line | R own scopes, W own | R all, W | R all | R their line |

`ems.minute` (`security/rules/quality.xml`): "own scopes" are the minutes of the user's departments,
workgroups and staff meetings, the ones they write, approve or attended, and, along the chain of command,
those of every department whose Department or Seminar Chief they are above (the department's chief's
`tutor_scope_user_ids`: the chief, every chief above them through `parent_id`, which is how the Deputy Head
of Studies for VET reaches the VET departments and the Head of Studies the ESO/BTX ones, and the Director)
and of every group whose tutor they are above. The secretariat goes by the same rule (a user in no rule
group of the model would see every record). Only the committee, quality coordination and the
administrator see every minute. Writing stays with whoever writes or approves the minute, while it is not
approved.

`ems.quality.action` and `ems.quality.followup` (same file; the follow-up uses its action's domains through
`action_id`) go by the same chain of command, with three ways of being in an agreement:

- **Content managers** write the action itself (what was agreed, scope, responsible and involved people,
  deadline): the chain of the department's Department or Seminar Chief and of the group's tutor; while its
  minute is not approved, whoever writes or approves the minute and whoever added the agreement to it; the
  creator of an action from no minute.
- **Responsible people** (`responsible_employee_ids`, plus the current members of `responsible_workgroup_ids`,
  both gathered by `_ems_responsible_employees()`), the holders of `responsible_role_id` and everybody
  above those people (`responsible_scope_user_ids`, non-stored and searchable, built on
  `tutor_scope_user_ids` like the minute's `approver_scope_user_ids`) create follow-up entries, which drive
  the state, and write the `description` (how to carry it out), nothing else: their own write rule
  (`rule_quality_action_progress_write`) lets them write the record and `write()` refuses any field outside
  `PROGRESS_FIELDS` to whoever `_ems_content_managed()` leaves out (it evaluates the content rule
  `rule_quality_action_teacher_write` itself rather than repeating it in Python). The form locks every other
  field with `can_manage_content`, and *Actions → Add follow-up* (`action_add_followup`, a dialog on
  `view_quality_followup_form`) is gated by `can_follow_up`. In the agreement's form the description
  itself is editable only for `is_responsible` (the responsible people, the post's holders, their chain and the
  administrator); the minute's writers edit it from the minute's agreement cards instead, and the minute's PDF
  prints it under each agreement.
- **People involved** (`involved_employee_ids`) only read it and its follow-up. They neither follow it
  nor get any notice: the minute tells them what was agreed (issue #753).

Reading also reaches whoever reads a minute of the same scope (its department, workgroup or group, a staff
meeting; the minute's attendees, writer and approver). The committee, quality coordination and the
administrator see and write them all. The responsible people are subscribed as followers
(`_ems_subscribe_people`, sudo) and hear of the agreement through their daily summary (see "Telling the
people concerned" below). The scope is one at a
time: `is_centre` empties department, group and workgroup in the form, and the other way round. The form uses
`ems_can_edit_form` (`static/src/js/backend/can_edit_form.js`, also the base of the minute's form controller)
to open read-only for whoever may not write it.

Escalation follows the **real hierarchy**, not flat group membership: a department head sees their own
department's scope, and above them their own head of studies and management — not every holder of those
posts. Reuse the `tutor_scope_user_ids` / `find_head_of_studies()` patterns rather than an `ir.rule` with
`domain_force=[]`.

The *Quality* root menu is restricted to the quality committee (`ems.group_quality`, "Committee member"),
quality coordination (`ems.group_quality_admin`, which implies it) and management (`ems.group_director`);
the head of studies and the secretariat reach minutes and agreements from the *Meetings* menu. The same
committee group opens the Surveys section (LimeSurvey), where each member reads every survey but
only edits the ones they created (`security/rules/communications.xml`). Only quality coordination maintains the structure
and loads its links.

A committee member is given the group either by hand (the *Quality* selector of the user form) or by
being a member of the committee workgroup, `ems.quality` ("Comissió de Qualitat",
`data/main/ems.workgroup.xml`; no flag on the workgroup model). Its data file is `noupdate`, so the
centre can rename it from the app and no upgrade puts the original name back. `ems.workgroup._ems_sync_quality_committee()`
adds the group to whoever joins it and takes it from whoever leaves it, on every change of its
`employee_ids` and on its unlink, following the role sync's rule (`hr.employee._sync_security_groups`):
someone given the group by hand without being a member is never touched, and quality coordination keeps
it on leaving. `data/main/sync_quality_committee.xml` runs it (add-only) on every install and upgrade, for
an installation whose committee already had members. Only `group_academic_admin` may write workgroups. A
change to an employee's user is not followed until the workgroup changes again.

---

## `ems.quality.issue` — system records (phase 3, issue #889)

Risks, nonconformities, improvement opportunities, observations and change plans are **one model with a
`type`**: the centre's four registries (`08.01` to `08.03`) are the same form with a different rating.
Complaints (`08.04`) are phase 4 and a model of their own.

```mermaid
graph TD
    ISSUE["ems.quality.issue<br/><i>risk / nc / om / obs / change</i>"] --> ACT["ems.quality.action<br/><i>the plan: repair, corrective, improvement…</i>"]
    ISSUE --> FUP["ems.quality.followup<br/><i>the record's evolution</i>"]
    ISSUE --> PROC["ems.quality.process"]
    ISSUE --> ORIG["ems.quality.origin"]
    ISSUE -. "documents and links" .-> DOC["ems.quality.document"]
    ISSUE -. "documents and links" .-> MIN["ems.minute"]
    ISSUE -. "derives from (optional)" .-> ISSUE
```

| Field | Notes |
|---|---|
| `code` | `NC-2026-27-007`, `OM-…` (improvements, observations and change plans share it), `RISC-…`; one `ir.sequence` per prefix and course |
| `type` | `risk`, `nc`, `om`, `obs`, `change`; chosen on creating the record and fixed from then on, for every role (`_ems_check_identity()` in `write()`, which protects `code` too): the code, the counter and the rating scale come from it |
| `entry_date`, `course_id` | The course follows the entry date on import |
| `process_id` | The registry tab it lived in; optional, since a teacher's proposal does not know it |
| `description` | |
| `impact`, `probability`, `opportunity` | See *Rating* |
| `total`, `rating` | Computed, stored |
| `origin_id` | `ems.quality.origin`, a catalogue seeded in Catalan in `data/custom/quality/` |
| `indicators` | The indicators that triggered it, as text until phase 5 brings the indicator model |
| `links` | *Documents and links*, HTML: imported verbatim, each title a hyperlink to its old URL |
| `document_ids`, `minute_ids` | Direct links to EMS objects, for records created in EMS |
| `proposal_date`, `analysis` | The date of the action proposal; the root cause (nonconformities) |
| `completion_criteria`, `efficacy_criteria` | *Assessment of efficacy*, defined when the record is analysed |
| `action_ids` | Its plan: `ems.quality.action` with `issue_id` |
| `followup_ids` | Its evolution: `ems.quality.followup` with `issue_id` |
| `state` | Computed, see below |
| `parent_id` | Optional: a change plan may derive from an observation, improvement or nonconformity |
| `legacy_ref` | The reference an imported record had in the template (the import skips it if it is already there) |

**State and actions.** The record's evolution drives it, exactly as in the registries: *New* while it has
no action (not analysed yet), *Analysed* once it has actions and no evolution entry, then the state of its
latest entry. Its actions are the plan worked out in the analysis (the repair and the corrective action of a
nonconformity, the action of an improvement or a risk): they have their own responsible people, resources and
deadline, but **no follow-up of their own**. An action with `issue_id` takes the record's state, so its
responsible people keep their task while the record is open and lose it when it closes; *Add follow-up* on
it writes an entry of the record (`ems.quality.followup.create()` moves an entry aimed at such an action to
its record, server-side as well). A follow-up entry belongs to exactly one of an action or a record.

**The form** (`views/quality/issue/form.xml`) is one page of framed blocks, no tabs. At the top, the same band as on
the record's card (code, type and *Overdue*, on the type's pastel), painted by the `ems_quality_issue_head` widget of `type`
(`static/src/js/backend/quality_issue_head.js`), with the cards' own styles; a form's arch cannot set a class from a value, hence the widget.
Then the description, larger, and the header's two strips (`o_ems_issue_facts`): the facts with the rating, and the source
(origin, links, controlled documents, minutes; a nonconformity's indicators). Then analysis (nonconformities), actions, efficacy,
evolution and related records. Its texts use the `list.text` widget, as tall as their content.

The factors are dropdowns (`ems_scale`, `static/src/js/backend/scale_field.js`, from 1 to its option `max`); 0 is stored, and
shown blank, while a factor is not rated.

**What EMS works out is never written by a user.** `refuse_worked_out()` (`models/quality/common.py`) refuses the code and
every stored computed field (state, total, rating...) of a record or an action, on creation and afterwards: a state only
changes through an entry that says why.

**What each phase needs.** `_ems_missing()` says what a record lacks for the phase it is in: its process and origin to be
opened by quality (a proposal has neither yet); with a plan, the rating, the date of the proposal, who answers for each
action and a nonconformity's cause; with an evolution, the whole plan, *When will it be finished* and *How will efficacy
be measured*. `_ems_guard_phase()` wraps every change to a record, its actions or its entries: a new action or entry
needs everything, and nothing needed may be emptied, but what an imported record already lacked does not stop any other
change. Saving the form writes the actions and the entries in one go, so the record checks once at the end and its
lines skip it (`PHASE_FLAG`, unforgeable, which the import uses too); sudo is not checked. A record with no action whose
entries are all *Closed* is a proposal quality turned down, and needs nothing.

```mermaid
flowchart LR
    N["New"] -- "action: rating, proposal date, responsible, cause (NC)" --> A["Analysed"]
    A -- "entry: whole plan, efficacy criteria" --> E["State of the latest entry"]
    N -- "quality only: a Closed entry" --> D["Closed, turned down"]
```

**Entries** read oldest first and new ones go last. Each is signed by whoever writes it: `create()` drops any other author
and `write()` refuses to change it, except for a minute (sudo), signed by its writer, and an import, unsigned. The state
is chosen with `ems_editable_badge` (`static/src/js/backend/editable_badge_field.js`), since Odoo's `badge` cannot be edited.

**The plan has a fixed shape**, the registries' own: one action, of the type that goes with the record, or a nonconformity's
repair and corrective ones (`PLAN_ACTION_TYPES` in `models/quality/issue.py`; `_check_issue_plan()` on the action refuses anything
else, and the import reports it). Another plan is another record that derives from this one. In the form the actions are cards
(`ems_record_cards`) with one slot per type: `slot_field` names the selection and the context's `ems_card_slots` its values, and
only the ones missing have a button to add them. Its `hide_empty` option leaves the blank facts out for whoever only reads them, as
in *My proposals*, which follows the same layout.

**The dashboard** (`Quality > Records > Dashboard`, what clicking *Quality* opens: the root menu carries its action, as Documentation is the first entry) is a
client action, `ems.quality_dashboard` (`static/src/js/backend/quality_dashboard.js`), painting what
`ems.quality.issue.get_dashboard(my_processes, origin_id, rating)` counts: open records by type and state, closed and
high-rated ones per type, open ones by process, and the overdue ones. Grouped queries under the user's own access rules
(8 to 33 queries, 7 to 31 ms cold with 253 records), so it shows nobody more than the list does. Every figure opens
the kanban of `action_quality_issue` (cards, in columns by type unless the figure is of one type; nothing is dragged; each
is three blocks of a fixed height, the top one in a pastel of its type) with the matching `search_default_*` filters, so a state, rating or type needs its filter in
`view_quality_issue_search`. Its filters survive going back through the breadcrumbs (`getLocalState`).

**Sorting the cards.** Odoo's kanban has no control to sort with, so the view's `js_class`, `ems_quality_issue_kanban`
(`static/src/js/backend/quality_issue_kanban.js`), adds a *Sort by* that loads the model with the chosen order, as
sorting a list by a header does, so Odoo keeps it on filtering and on coming back from a record. `type`, `state` and `rating` sort in the order their selection declares them, not by key (`RANKED_FIELDS`,
`_order_field_to_sql()` and `_read_group_orderby()` in `models/quality/issue.py`), in the list and in the groups too.

```mermaid
flowchart LR
    F["My processes / Origin / Rating"] --> G["get_dashboard()"] --> C["Cards by type, table by process"]
    C -- "click on a figure" --> L["Record cards, same filters"]
    L -- "breadcrumb" --> C
```

**The list** (`Quality > Records > All records`) opens on *My processes* and *Open*, grouped by type and process: the types open, their processes folded
(the list's native `expand` reaches the first level only). *My processes* is
`is_my_process`, a non-stored searchable field: the records of the processes whose `owner_role_id` is a post the user
holds and, for quality coordination, those with no process yet, which it has to assign.

**Overdue.** `deadline_state` comes from the mixin `ems.quality.deadline`, shared with `ems.quality.action`: `late` while the
record is open and the `deadline_date` of any of its actions (an action's own) has passed. It is not stored but
searchable: a day going by changes it.

**Rating**, as the registries compute it:

| Type | Factors | Total | Low / Medium / High |
|---|---|---|---|
| Risk | impact 1-5 x probability 1-5 | product | up to 8 / up to 15 / above (scale revised on 30/11/2026) |
| Improvement, observation, change plan | impact 1-10 x opportunity 1-10 | product | below 30 / below 70 / the rest |
| Nonconformity | impact 1-10 | the impact | below 5 / below 8 / the rest |

**Who does what.** Quality coordination, the committee, the Director and the administrator manage every
record (`MANAGER_GROUPS` in `models/quality/common.py`) and are the only ones with the *Quality > Records*
menu; the Director plans their actions through `rule_quality_action_director_issue` (the action oversight
rule leaves the Director out, since agreements reach them through the chain of command). A record's actions
hang off no scope, not even the centre's: the staff read every centre-wide agreement, so a scope would show
the actions of a risk to the whole staff. Any teacher opens an improvement or an observation, nonconformities start at
Department Chief, from *Meetings > My proposals*: a short form (type, description, documents and links),
editable by its author while it is *New*, then read-only for them with its state and actions shown. The
responsible people of a record's actions read the record and write its evolution, like the responsible people
of an agreement. *Meetings > Agreements* shows only meeting agreements (`type = agreement`); the actions of
the records are reached from their record, from *Quality > Actions and agreements* and from their task.

### Importing records from a template (`ems.quality.issue.import`)

A transient wizard, for quality coordination only (ACL `group_quality_admin`), opened from a button in the *Records* list's header
(always shown, `display="always"`: an action bound to the list only appears once rows are selected, and importing has nothing to do with a selection). It follows the grade
spreadsheet (#961): EMS gives out its own template and reads back only that. **EMS knows no centre's format**:
bringing in a centre's existing registries is a migration of that centre, which fills the template by hand or
with a script of its own (the Institut Puig Castellar's lives outside the module).

```mermaid
flowchart LR
    T[Download the template] --> F[Fill it in]
    F --> U[Upload]
    U --> C[action_check: summary + every error, nothing written]
    C -->|errors| U
    C -->|no errors| I[action_import: read again, create]
```

- **The template** (`xlsxwriter`, kept in the transient record and downloaded through `/web/content`):
  *Instructions*, *Records* (one row per record), *Actions* and *Evolution* (one row each, linked by the
  record's reference) and *Lists*. Every sheet's hidden first row holds the column keys (`records.ref`,
  `actions.role`...), and EMS reads the sheets and columns by them, so a translated or renamed header or sheet
  changes nothing. Type, process, origin, action type, responsible post and state are drop-downs fed by *Lists*,
  which also lists the workgroups and the controlled documents; each list keeps its values in a hidden column
  and its key in the hidden first row, for a script that fills the template.
- **Reading.** A drop-down cell matches its label in the user's language or in English (a process also by its
  code, a post by its other spellings: *Director/a*, *Directora*); workgroups and people are several separated by
  semicolons, people by name or work email (no two people share a name: their calendar is named after them);
  controlled documents by code. The *Documents and links* cell becomes HTML with its hyperlink kept and bare
  addresses made clickable. *Derives from* is another reference of the file or the code or reference of a record
  already in EMS.
- **Checking.** Every error, with its sheet and row, before anything is written: a reference missing or repeated,
  no description or type, a value EMS does not know, a rating outside its type's scale (`_check_scale`), an
  action or entry whose reference is not in *Records*, an entry without date or state, a date or number that is
  not one. With any error, nothing can be imported.
- **Warnings** (`warnings_html`), which do not stop the import, for dates that look mistyped, since the evolution
  is ordered by date and its latest entry sets the state: an entry or proposal date before 2000
  (`EARLIEST_YEAR`) or in the future (a deadline may be), and a closed record whose latest entry leaves it open
  (reopened, or a wrong date). In the evolution those dates are errors, as when written by hand. None for records already imported.
- **Importing.** The file is read and checked again, then each record is created with its course from the entry
  date (September to August), its evolution first (sorted by date, then file order: an action of a record
  already closed never gets a task), then its actions; *Derives from* is linked at the end. Context
  `ems_quality_import` (plus `tracking_disable`, `mail_create_nolog`, `mail_notrack`): the open actions give
  their task to their responsible people, but nobody gets a notice and nothing is posted on the agreements. A
  record whose reference is already in EMS (`legacy_ref`) is left as it is, so a file can be uploaded again.
- **Why not Odoo's own import** (*Favorites → Import records*, `base_import`): it maps one model per
  sheet by field labels, so it cannot take a record with its actions and evolution in one go, resolve a post
  by its other spellings or a person by work email, refuse the whole file at the first error with every error
  listed, skip what was already imported by its reference, or create quietly (`create()` would send the
  agreement notices and post every entry on its record). The template is the grade spreadsheet's pattern.
- **Cost.** One pass over the rows with every lookup (lists, posts, people) loaded once; one search for the
  references already imported, one per record for its documents. Measured on this dev box with the centre's
  three registries (253 records, 280 actions, 558 entries): check 0.5 s, import 2.5 s.

## Evaluation board minutes (issue #880)

The minute of an evaluation board is a minute type with sections of its own, created when a group's grade sessions reach the board: see [Evaluation board minutes](evaluation_board_minute.md).

## Telling the people concerned (issue #753)

Quality never emails the staff on its own (the meeting call aside, which has a date and goes to people
outside EMS too): everything reaches them through their [daily summary](../shared/daily_summary.md), as a
task (`mail.activity`, scheduled quietly with `mail_activity_quick_update`) or an informative notice
(`ems.info_notice`). Only the people who answer for an agreement in person are told:
`ems.quality.action._ems_responsible_users()`, its responsible people plus the holders of its responsible
post. Never the people involved, nor the chain of command, who oversee agreements from their screen.
Since a post such as Tutor reaches its holders across the whole centre, not only the scope's own one,
choosing a post held by more than one active internal user (`_ems_task_users`, the same filter the tasks
use) shows a warning dialog with the count (`_onchange_responsible_role_id`, issue #1055), in the
agreement's form and in the minute's agreement cards alike. It only warns: a post held by many is
sometimes exactly what was agreed.

```mermaid
flowchart TD
    A[Agreement created / responsible people or deadline changed] --> B{_ems_is_announced?<br/>no minute, or minute approved}
    B -- no --> W[Wait for the minute's approval]
    B -- yes --> C[_ems_sync_tasks]
    W --> M[ems.minute write state=approved<br/>_ems_announce_agreements]
    M --> C
    M --> N1[Notice 'done_in_meeting'<br/>agreements with minute_followup_id]
    M --> N2[Notice 'followup'<br/>each review's follow-up entry]
    C --> T[Task 'Carry out the agreement' per responsible user,<br/>due on deadline or today; done when closed;<br/>removed for who stops being responsible]
    C --> N3[Notice 'assigned' for new users,<br/>only when the deadline is later than today]
    F[Follow-up entry added by hand] --> NOTE[Internal note on the agreement: mt_note, notifies nobody]
    F --> N4[Notice 'followup' to responsible users<br/>except its writer, if announced]
    F --> C2[_ems_sync_tasks announce=False]
```

| What | When | Who | How |
|---|---|---|---|
| *Carry out the agreement* (`ems.mail_activity_quality_agreement`) | agreement announced and open | each responsible user | task due on `deadline_date`, today without one; moved with the deadline; `action_feedback` once `state` is closed; unlinked for a user who stops being responsible |
| "You are responsible for this agreement" | a user gets the task and the deadline is later than today (the summary only lists a task once due) | the new responsible users, except whoever made the change | notice |
| A follow-up entry | created by hand on an announced agreement | responsible users except its writer | notice; the entry is also posted on the agreement as an internal note (`mail.mt_note`) |
| A follow-up entry written by a minute (review of an agreement, "Done" closing entry) | the minute is approved, with its final wording | responsible users except the approver | notice (`ems_quality_minute_entry` context keeps it from being queued when the minute writes it) |
| "Agreed and done in the meeting" | the minute that took and closed it is approved | responsible users except the approver | notice, no task |
| *Approve the minute* (`ems.mail_activity_minute_approval`) | the minute is `to_approve` | `approver_employee_id`'s user, or the holders of `approver_role_id` when nobody is named | task due the day it is sent; done when approved; removed when it goes back to the meeting or to draft or another approver is named (`ems.minute._ems_sync_approval_task`, from `write`) |

The notice (`ems.quality_agreement_notice`, `mails/quality/agreement_notice.xml`) is rendered in the
recipient's language and says what happened plus the agreement's meeting, scope, responsible people,
deadline and state; the summary heads it with the agreement's code and content. An agreement taken in a
minute is only announced once the minute is approved, since what was agreed and who answers for it may
still change until then.

Upgrade (`migrations/18.0.0.46.0/post-migrate.py`): the people involved who are not also responsible (nor
the agreement's creator) are unsubscribed from the agreements they followed. No task is created for
agreements that already existed: they are created as their responsible people or deadline next change.

## Carrying pending topics over (issue #755)

`_ems_preload_previous` (from the scope onchange and from `create` when no previous minute is set) copies the
previous minute's pending topics not dealt with, each once: none this minute already has, and no repetition the
previous minute may hold. A minute with no particular scope follows on from none (issue #912). The form force-saves the readonly fields it fills (`previous_minute_id`,
`followed_agreement_ids`, `carried_from_minute_id`): without it the web client never sent them, `create` found no
previous minute and carried the topics a second time, and every following minute doubled them again. The upgrade
(`migrations/18.0.0.46.0/post-migrate.py`) removes the repetitions from the minutes not approved yet; an approved
minute is a closed record and keeps them, but carries each topic only once.

Whoever writes a minute may be unable to read the previous one (a teaching team's, written by somebody who was not
in that meeting). Its code and title are shown all the same, with `sudo`: in the form, the PDF and the call
(`previous_name`). Opening it is only offered to whoever can read it (`can_open_previous`): the form's button, and
the call's link, which depends on its sender.

