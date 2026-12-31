# Technical Reference: `ems.convalidation`

## Overview

A **convalidation request** is a student asking for some subjects (vocational training modules) of their study to be recognised because they already passed them elsewhere. It is filed from the portal during the yearly **request period** set in the EMS settings (or the secretariat registers one received on paper, at any time): an adult student files it himself, and so does his family when he authorized sharing with it; a minor's family files it for him (see [Portal](#portal)).

Resolving it follows the centre's official circuit. The **Deputy Head of Studies** reviews every request and keeps it until it is resolved, deciding subject by subject (the grade the previous studies hold, or the reason for refusing). Each request is then resolved one of two ways:

- **by the centre:** the review becomes a proposal the **Director** turns into the official resolution, a PDF kept on the request (or sends back for review, saying why);
- **by the Ministry:** the Head of Studies files it there and marks it *In process at the Ministry*; when the answer arrives they record it (optionally attaching the Ministry's PDF) and it skips the Director.

Every resolution, a full refusal included, then goes to the **secretariat**, who registers it in Esfera (the Departament d'Educació's own system, outside EMS) and closes the request. Only a completed request reaches the student's grades.

> **Not yet legally signed:** the resolution PDF carries no qualified electronic signature. Signing it with the Director's certificate is future work, tracked in issue #530.

Only studies whose **level** has `allows_convalidation` set can receive requests. The centre sets which levels in Settings > Convalidations (`res.config.settings.convalidation_level_ids`, which reads and writes each level's flag); a new installation starts with `CFGM` and `CFGS`, the cycles the centre's secretariat publishes convalidation forms for (`ems.level._ems_seed_convalidation_levels()`, `post_init_hook`). It is not part of the catalog (`data/cat/ems.level.csv`), so an upgrade never reverts the centre's choice.

**Module files:** `models/grades/convalidation.py`, `models/grades/convalidation_info_wizard.py`, `models/grades/convalidation_info_reason.py`, `models/grades/convalidation_document.py`, `models/grades/convalidation_verification_wizard.py`, `models/grades/convalidation_return_wizard.py`, `models/grades/convalidation_cancel_wizard.py`, `models/grades/convalidation_grant_wizard.py`, `models/grades/convalidation_reject_wizard.py`, `models/grades/convalidation_rejection_reason.py`, `reports/grades/report_convalidation_resolution.xml`, `models/curriculum/level.py` (`allows_convalidation`), `models/curriculum/study.py` (`_ems_convalidable_subjects`), `models/grades/grade_subject_line.py`, `models/grades/grade_subject.py`, `models/grades/year_record.py`, `models/grades/grade_review_wizard.py`, `models/grades/em_grading_wizard.py`, `models/contacts/contact.py` (stat button), `models/settings/company.py` (request period), `models/settings/settings.py`, `views/settings/form.xml`, `models/contacts/portal.py` (`_ems_portal_can_act_for`), `controllers/portal_convalidation.py`, `views/academic_management/convalidations/{views,menu}.xml`, `views/academic_management/convalidation_info_reason/{list,form,menu}.xml`, `data/main/ems.convalidation.info_reason.csv`, `views/academic_management/convalidation_rejection_reason/{list,form,menu}.xml`, `data/main/ems.convalidation.rejection_reason.csv`, `views/portal/portal_convalidations.xml`, `mails/grades/convalidation_resolved.xml`, `mails/grades/convalidation_info_request.xml`, `data/main/mail.activity.type.csv`, `static/src/js/backend/grade_matrix_field.js`, `static/src/js/backend/grade_tutor_matrix.js`, `tests/test_convalidation.py`, `tests/test_convalidation_period.py`, `tests/test_portal_convalidation.py`, `tests/test_convalidation_tour.py`, `static/tests/tours/convalidation_tour.js`

**See also:** [`grade_subject.md`](grade_subject.md), [`year_record.md`](year_record.md), [`em_grading_wizard.md`](em_grading_wizard.md).

## Hierarchy and relations

```mermaid
erDiagram
    RES_PARTNER ||--o{ EMS_CONVALIDATION : "student_id (restrict)"
    RES_PARTNER |o--o{ EMS_CONVALIDATION : "requester_id (set null)"
    EMS_COURSE ||--o{ EMS_CONVALIDATION : "course_id (restrict)"
    EMS_STUDY ||--o{ EMS_CONVALIDATION : "study_id (restrict)"
    EMS_LEVEL ||--o{ EMS_STUDY : "allows_convalidation"
    EMS_CONVALIDATION ||--|{ EMS_CONVALIDATION_LINE : "line_ids (cascade)"
    EMS_SUBJECT ||--o{ EMS_CONVALIDATION_LINE : "subject_id (restrict)"
    EMS_CONVALIDATION }o--o{ IR_ATTACHMENT : "attachment_ids"
    EMS_CONVALIDATION ||--o{ EMS_CONVALIDATION_INFO_WIZARD : "convalidation_id (cascade)"
    EMS_CONVALIDATION_INFO_WIZARD ||--|{ EMS_CONVALIDATION_INFO_WIZARD_LINE : "line_ids (cascade)"
    EMS_CONVALIDATION_INFO_REASON ||--o{ EMS_CONVALIDATION_INFO_WIZARD_LINE : "reason_id (cascade)"
    EMS_CONVALIDATION ||--o{ EMS_CONVALIDATION_DOCUMENT : "document_ids (cascade)"
    EMS_CONVALIDATION_INFO_REASON ||--o{ EMS_CONVALIDATION_DOCUMENT : "reason_id (restrict)"
    EMS_CONVALIDATION_DOCUMENT }o--o{ IR_ATTACHMENT : "attachment_ids"
    EMS_CONVALIDATION_DOCUMENT ||--o{ EMS_CONVALIDATION_VERIFICATION_WIZARD : "document_id (cascade)"
    EMS_CONVALIDATION ||--o{ EMS_CONVALIDATION_RETURN_WIZARD : "convalidation_id (cascade)"
    EMS_CONVALIDATION |o--o| IR_ATTACHMENT : "resolution_pdf_id (set null)"
    EMS_CONVALIDATION_LINE ..> EMS_GRADE_SUBJECT_LINE : "is_convalidated + grade (sync)"
    EMS_CONVALIDATION_LINE ..> EMS_STUDENT_YEAR_RECORD_SUBJECT : "is_convalidated + grade (sync)"
```

### `ems.convalidation` (request)

| Field | Type | Notes |
|-------|------|-------|
| `name` | Char | Registration number, `CONV-<start>-<end, two digits>-<4-digit counter>` (e.g. `CONV-2026-27-0001`), assigned on creation by `_ems_next_registration_number(course)`. The counter starts again every course: one `ir.sequence` per course (code `ems.convalidation.course.<id>`, the prefix baked in), created the first time that course gets a request, so nothing has to be prepared before a year opens. Leads `display_name`. The backend list sorts by it ascending (`default_order="name asc, id asc"`, issue #657): first come, first served, the oldest request on top; the model's own `_order` (`submission_date desc`) stays for the student's own requests on the portal, newest first. |
| `student_id` | M2o `res.partner` | Required. Student or applicant (an applicant enrolling into a cycle is the typical requester). |
| `student_idalu` | Char, related | The student's IDALU (`student_id.student_id`), shown under *Requested by* with a copy button (`CopyClipboardChar`) to paste it into Esfera, as an optional list column, and searchable from the *Student* search field (issue #576). |
| `student_document_id` | Char, related | The student's identity document (`student_id.document_id`), right under the IDALU with the same compact copy button, as an optional list column, and searchable from the *Student* search field too (issue #657): to look the student up in other applications. |
| `student_year_record_ids` | O2m, related | The student's academic history (`student_id.year_record_ids`), on the form's **Academic history** tab (issue #657), for whoever decides the subjects and for the secretariat, who keeps the history. Field-level `groups` (`group_head_of_studies`, which the Director's group implies, `group_secretary` and `group_academic_admin`) on top of the page's. Rendered with `view_year_record_history_list`, the same list the student form uses. The form's **Resolution** tab gathers the circuit's outcome (proposal, Ministry, resolution and registration dates and users, the resolution PDF, the Ministry's own resolution) next to `resolution_notes`; the sheet's top keeps only what was filed. |
| `student_history_line_ids` | O2m, related | What the *Academic history* tab shows: `student_id.history_line_ids`, the courses of the history together with the previous curriculum records (issue #672, see [`previous_curriculum_record.md`](previous_curriculum_record.md)). Same groups. |
| `requester_id` | M2o `res.partner` | The portal user who submitted it: the student or a family contact. |
| `course_id` | M2o `ems.course` | Required. Defaults to the enrollment course (`is_enrollment_default`), else the current one: requests are made while enrolling. |
| `study_id` | M2o `ems.study` | Required. Its level must allow convalidations (`_check_study_allows_convalidation`). |
| `basis` | Selection | `prior_studies`, `certificate`, `other`. |
| `prior_studies_origin` | Selection | *Studies passed*: `centre` (at this centre) or `elsewhere` (at another centre or university). Only for `prior_studies` (the portal asks it then and leaves it empty otherwise; the form shows it only then). Decides whether documents are mandatory on the portal, see `_ems_documents_required()`. |
| `student_notes`, `resolution_notes` | Text | Applicant's comments, and comments for the student: printed on the resolution PDF when the Director resolves (`action_resolve` → `_ems_generate_resolution_pdf`), included in the resolution email the secretariat's `action_complete` sends, and shown on the portal. `resolution_notes` can only change while the request is in `RESOLUTION_NOTES_STATES` (the review states plus `direction`): `write()` refuses it afterwards outside `sudo`, and the form makes it read-only, so the PDF, the email and the portal never disagree (issue #657). On the Ministry route there is no centre PDF; the comments freeze all the same once the request reaches the secretariat. |
| `attachment_ids` | M2m `ir.attachment` | Supporting documents. Mandatory on the portal unless the request is for prior studies passed at this centre (`_ems_documents_required(basis, prior_studies_origin)`, issue #579); never required in the backend, so the secretariat can register a paper request and ask for them afterwards. Linked to the request (`res_model`/`res_id`) on create/write, so they follow its access rights. The *Submitted with the request* block of the form's *Documentation* tab. A file sent in answer to a document asked for goes on that document instead (`ems.convalidation.document.attachment_ids`), like the secretariat's scans, so each file is in one place only; a portal answer that matches none lands here. Read-only while the state is `verification`, on the form and in `write()`, so that no scan is added among the applicant's files. |
| (what was filed) | | `student_id`, `course_id`, `study_id`, `basis`, `prior_studies_origin` and `student_notes` (`FILED_FIELDS`) are set on creation — from the portal, or by the secretariat registering a paper request — and cannot be written afterwards, except through `sudo`; the form shows them read-only once saved. |
| `line_ids` | O2m | At least one (`_check_has_lines`, also triggered by `study_id` since a request created without lines carries no `line_ids` in `vals`). |
| `state` | Selection, stored | `pending`, `documentation` (*Pending documentation*: waiting for the applicant), `verification` (*Pending verification*: the secretariat has originals to check), `ministry` (*In process at the Ministry*), `direction` (*Pending the Director*), `in_progress` (*Pending the secretariat*), `completed`, `rejected`, `cancelled`. Written by the actions only (with `sudo`; any other write is refused in `write()`), never computed: the circuit is driven by people, not by the lines' own states. |
| `resolved_by_ministry`, `ministry_date` | Boolean, Date | Set by `action_send_to_ministry`. |
| `ministry_resolution` (+ `_filename`) | Binary (attachment) | The Ministry's own resolution, optional; editable only while `ministry`. |
| `document_ids`, `info_request_date` | O2m `ems.convalidation.document`, Date | Every document the applicant was asked for, and the date of the last request. The *Requested by the centre* table of the *Documentation* tab, where the secretariat verifies and the Head of Studies drops what is no longer needed; its *Provided by* column (`provided_by`, non-stored) tells the applicant's files from the secretariat's scans. See [below](#emsconvalidationdocument-document-asked-for). |
| `unverified_html` | Html compute | The documents that could not be verified, each with its reason, for the form's yellow notice. It informs whoever decides; it does not block the proposal. Leaves out those asked for again (`is_superseded`). |
| `cancel_reason` | Text | Why the staff cancelled the request (issue #720); shown on the form and on the portal card while `cancelled`, posted in the Communications comment, cleared by `action_reopen`. Empty when the applicant cancelled it from the portal. |
| `return_reason` | Text | The Director's reason for sending the last proposal back; shown on the form while `pending`, cleared by the next proposal. |
| `validation_date`, `validated_by_id` | Date, M2o | *Proposal date / Proposed by*: stamped by `action_propose` and `action_ministry_resolved`. |
| `signature_date`, `signed_by_id` | Date, M2o | *Resolution date / Resolved by*: stamped by `action_resolve` (whoever pressed it). |
| `resolution_pdf_id` | M2o `ir.attachment` | The official resolution the student gets: the centre's PDF (`action_resolve`), or a copy of `ministry_resolution` under its own file name (`action_ministry_resolved`). |
| `resolution_pdf_link` | Html compute | The file name as a link to `/web/content/<id>` opening in a new tab, which the form shows instead of the many2one (that one would open the attachment's own form). |
| `resolution_date`, `resolved_by_id` | Date, M2o | *Registration date / Registered by*: stamped by the secretariat's `action_complete`. |
| `granted_count`, `pending_count` | Integer compute | List columns. `pending_count` is what a proposal requires to be zero. |
| `has_centre_title` | Boolean compute | True when the student's academic history holds a `title_obtained` record of this centre (a previous record, `is_external`, counts only when its origin centre is this one): a hint that their previous grades can be looked up here. Its absence proves nothing (only recent years are in EMS), so nothing is shown in that case. |

### `ems.convalidation.document` (document asked for)

One record per document of a request for documentation (issue #1080). Its own model because nothing built in covers it: a `mail.activity` of the *Upload document* kind only attaches a file to the record, with no result, no reason and no separation between who provided what, and Odoo's document requests belong to the Enterprise *Documents* app.

| Field | Type | Notes |
|-------|------|-------|
| `convalidation_id` | M2o | Cascade, indexed. `ems.convalidation.unlink()` deletes the documents through the ORM, so their files go too. |
| `reason_id`, `details` | M2o `ems.convalidation.info_reason`, Text | What is asked for. `display_name` joins both, in the reader's language. |
| `requires_verification` | Boolean | True: the applicant takes the original to the secretariat, which checks and scans it. False: the applicant attaches the document on the portal. |
| `state` | Selection | `pending`; `received` / `missing` (*Not provided*) for a portal document; `verified` / `not_verified` for an original. |
| `attachment_ids` | M2m `ir.attachment` | The applicant's file for a portal document, or the secretariat's scan. Never repeated in the request's own `attachment_ids`. |
| `verification_notes`, `verification_date`, `verified_by_id` | Text, Date, M2o | The secretariat's remarks (the reason, when it could not be verified), when and who. |
| `is_superseded` | Boolean | A `not_verified` or `missing` document of a kind that was asked for again: it stays as a record, but no longer counts for the notice nor the portal. |

Every role has read access only: the actions below check who acts and write with `sudo`, so no result, file or author can be written by RPC.

- **`action_open_verification`** (secretariat, `REVIEW_STATES`, only with `requires_verification`; the row's *Manage* button, before and after it has a result) opens `ems.convalidation.verification_wizard`, where the scan is uploaded and the result chosen, and which calls `_ems_set_verification(result, attachments, notes)`. *Verified* requires a scan, *Could not be verified* requires a reason; the other field is optional in each. A result can be corrected while the request is under review, unless the document has been asked for again (`is_superseded`). The files must be the user's own uploads or already on this document: `ir.attachment.check()` is used and not `check_access()`, which does not look at who uploaded a file that is still unlinked.
- **`action_discard`** (Head of Studies, `REVIEW_STATES`): removes a `pending` document that is no longer needed.

### `ems.convalidation.info_reason` (document that can be asked for)

A catalog like `ems.strike.reason`: `name` (translatable, the name of a document), `sequence`, `active`; ordered by `sequence, name`; plus `requires_verification`, the default of the dialog's lines. The dialog starts with a line for the first active one, so the most usual document goes first. Seeded in `data/main/ems.convalidation.info_reason.csv` (`noupdate=False`, EMS's own data): official grade certificate from the previous centre (first), title of the previous studies, official language certificate, syllabus, other. The flag is not in that file, which every upgrade applies again: `_ems_seed_requires_verification()` ticks it once for the first three (`post_init_hook` and the migration), and the centre changes it freely afterwards. Maintained by the academic administrator, the Head of Studies/Deputy Head of Studies and the Director (issue #654) from Academic management → Configuration → Convalidations → Documents that can be requested.

### `ems.convalidation.rejection_reason` (refusal reason per subject)

The same kind of catalog as `ems.convalidation.info_reason` (`name` translatable, `sequence`, `active`; ordered by `sequence, name`), for refusing a subject (issue #580). The reject dialog preselects the first active one. Seeded in `data/main/ems.convalidation.rejection_reason.csv` (`noupdate=False`): contents not equivalent (first), shorter duration of the previous studies, previous studies not passed or accredited, subject not convalidable, other. Maintained by the academic administrator and the Head of Studies/Deputy Head of Studies and the Director from Academic management → Configuration → Convalidations → Refusal reasons per subject. The Convalidations section (`menu_ems_configuration_convalidations`) groups both catalogs.

### `ems.convalidation.line` (subject)

| Field | Type | Notes |
|-------|------|-------|
| `convalidation_id` | M2o | Cascade. |
| `student_id`, `course_id` | related, stored | Used by the grades sync and searches. |
| `request_state` | related | The request's state, so the embedded list can gate its own cells and buttons. |
| `subject_id` | M2o `ems.subject` | Must be one of `study_id._ems_convalidable_subjects()` (the study's subjects minus the tutorship), and one the student is enrolled in when it is set (issue #1035, `_ems_check_enrolled()`, run on create and when the subject changes, not on every write: completing the request withdraws the enrollment). Unique per request. |
| `state` | Selection | `pending`, `granted`, `rejected`. |
| `grade` | Integer | The grade a granted subject is recorded with. Defaults to `CONVALIDATED_GRADE` (5) and is constrained to 5..10 when `grade_type` is `grade`: a convalidated subject is passed by definition. |
| `grade_type` | Selection (`GRADE_TYPES`) | How the subject is convalidated. `grade` (default): with `grade`. `without_grade` (issue #580): the resolution and the portal read *Convalidat (CV)*, the grades a plain **CV**, and it does not count towards any average; `grade` is ignored. `fixed_five` (issue #738): it counts as a 5 whatever the previous studies hold (`_ems_resolved_grade()` returns `CONVALIDATED_GRADE`), and the resolution and the portal read *Convalidat (5)* (the email, "convalidat (5)"): the DOIGC record both kinds as *Convalidat*, the 5 only counting towards the average (convalidations from accredited competence standards), and the secretariat needs to tell them apart in Esfera. Shown as the **Grade type** column on the form's subjects, for the secretariat. |
| `outcome_ids` | O2m `ems.convalidation.line.outcome` | Only for `grade_type = 'em_pending'`: the grade of each learning outcome. Read-only; see [Work placement pending](#work-placement-pending). |
| `centre_grade`, `outcomes_summary` | computed | The centre part's grade those outcomes yield, and their text (*RA1: 6, RA2: 8*), both for the request, the resolution, the portal and the email. |
| `rejection_reason_id` | M2o `ems.convalidation.rejection_reason` | Why the subject is refused (`ondelete='restrict'`). Set by the reject dialog, editable on the line while under review. |
| `rejection_reason` | Text | *Refusal details*: optional text after the reason. Lines refused before #580 hold their whole reason here, with no `rejection_reason_id`. |

`_ems_rejection_text()` joins both, in the current language (reason, then details); the resolution, the portal and the resolution email print it, and `_ems_check_decided` requires it to be non-empty on every refused line before a proposal or a Ministry resolution.
| `resolution_notes` | Char | Optional remarks shown to the student (hidden column in the form). |
| `attendance_choice` | Selection, required | `attend` (default) / `not_attend` (issue #644): what the applicant chose when filing it. Not changeable afterwards except with `sudo()`. See [Attendance while the request is open](#attendance-while-the-request-is-open). |

The request itself records `attendance_notice_accepted` / `attendance_notice_date` when filed from the portal.

## Workflow

```mermaid
stateDiagram-v2
    [*] --> pending: portal / secretariat
    pending --> direction: action_propose (Head of Studies)
    direction --> pending: action_return (Director, with reason)
    direction --> in_progress: action_resolve (Director, PDF)
    pending --> ministry: action_send_to_ministry (Head of Studies)
    ministry --> in_progress: action_ministry_resolved (Head of Studies)
    in_progress --> completed: action_complete (secretariat, something granted)
    in_progress --> rejected: action_complete (secretariat, nothing granted)
    pending --> documentation: info wizard (Head of Studies / secretariat)
    ministry --> documentation: info wizard
    pending --> verification: info wizard, with some original to verify
    ministry --> verification: same
    verification --> documentation: originals done, portal documents pending
    verification --> pending: nothing pending
    verification --> ministry: same, when resolved_by_ministry
    documentation --> pending: portal answer / action_documentation_received
    documentation --> ministry: same, when resolved_by_ministry
    pending --> cancelled: _ems_cancel (applicant from the portal, or staff with a reason)
    documentation --> cancelled: _ems_cancel (same, not resolved_by_ministry)
    verification --> cancelled: _ems_cancel (same, not resolved_by_ministry)
    cancelled --> pending: action_reopen
    completed --> [*]
    rejected --> [*]
```

- **`action_propose`** (Head of Studies, `pending`): requires every line decided and every refusal explained (`_ems_check_decided`). Stamps the proposal, clears `return_reason`, closes the review task and schedules the Director's.
- **`action_send_to_ministry`** (Head of Studies, `pending`): sets `resolved_by_ministry` and `ministry_date`. The review task stays open (the request is still theirs), the applicant can no longer cancel, and can still be asked for documents.
- **`action_ministry_resolved`** (Head of Studies, `ministry`): same checks as a proposal; copies `ministry_resolution`, if any, into `resolution_pdf_id` and goes straight to `in_progress`.
- **`action_resolve`** (Director, `direction`): stamps `signature_date`/`signed_by_id`, renders the resolution (`_ems_generate_resolution_pdf`) and moves on to the secretariat.
- **`action_return`** (Director, `direction`): opens `ems.convalidation.return_wizard`; `_ems_return(reason)` goes back to `pending`, stores the reason, posts it as an internal note (the student is not told) and re-schedules the review task.
- **`action_complete`** (secretariat, `in_progress`): the only way out of the circuit, for every resolution. `completed` when at least one line is granted, `rejected` otherwise; stamps the registration, emails the resolution and, for granted subjects, withdraws the student from them (`_ems_withdraw_convalidated_subjects`, see below).
- **`action_request_info`** opens `ems.convalidation.info_wizard` while in `REVIEW_STATES`. It takes a list of documents (`line_ids`, at least one), each with optional details and whether the secretariat verifies it (from the catalog, editable). `action_send` creates the `ems.convalidation.document` records, supersedes the ones of the same kind that were not verified or not provided, and queues **one** email per recipient, in their language, with two lists: what to attach on the portal and the originals to take to the secretariat.
- **`_ems_sync_documentation_state()`** is the only place that decides where a request under review stands, from its pending documents: any original → `verification`; only portal documents → `documentation`; none → `ministry` when `resolved_by_ministry`, else `pending`. When the state changes it closes the previous task and schedules the next one (the secretariat's, none, or the review), and logs a note on the way back. It runs after a request for documents, a portal answer, a verification, a discarded document and a reopening. While waiting, the subjects can still be decided, but nothing can be proposed or sent to the Ministry.
- **Portal answer** (`_ems_portal_add_documents`): one answer closes the portal's part. Each portal document becomes `received` with its files, or `missing` when the answer leaves it out, so an applicant who does not have it can say so. **`action_documentation_received`** (Head of Studies, `documentation`) marks them received when they arrive some other way. Neither touches the originals, which need the secretariat's result.
- **Deciding a subject:** the line's ✓ button calls **`action_open_grant`** (Head of Studies, `REVIEW_STATES`), which opens `ems.convalidation.grant_wizard` with the line's current `grade` (5 by default) and a `mode` selection with the line's own `GRADE_TYPES`, starting from its current `grade_type`. Its `action_grant` writes `state = 'granted'` and `grade_type`, plus the grade (the one typed for `grade`, 5 for `fixed_five`); a grade out of 5..10 is refused by the line's own constraint, leaving the dialog open. The grade stays editable in the line afterwards, while under review; the mode is changed through the same dialog, which the pencil at the end of a granted row opens again, because each mode needs its own data. The ✖ button calls **`action_open_reject`**, which opens `ems.convalidation.reject_wizard` (reason preselected, or the line's own; optional details) and writes `state = 'rejected'`, `rejection_reason_id` and `rejection_reason`. `action_grant` / `action_reject` (direct, no dialog) and `action_reset` remain on the line. There is no "convalidate every pending subject" action: each subject is checked, and graded, one by one.
- **Cancelling**, while `_ems_is_cancellable()`: `pending`, or `documentation` / `verification` when the request was not filed with the Ministry. `_ems_cancel(reason=False)` does it: stores `cancel_reason`, closes the tasks and posts the Communications comment, with the reason when there is one. The portal calls it without a reason (the applicant withdraws their own request). In the backend, **`action_cancel`** (Head of Studies, secretariat, administrator) checks the state and opens `ems.convalidation.cancel_wizard`, whose required, non-blank `reason` is passed on (issue #720); `_ems_cancel` is private, so the backend cannot cancel without one.
- **`action_reopen`**: back to `pending`, or to waiting for the documents that were still pending when it was cancelled, clearing `cancel_reason`. Head of Studies, secretariat or administrator.

There is no whole-request "reject" action: a refusal is a resolution like any other, decided line by line, issued by the Director (or the Ministry) and registered by the secretariat.

**Who may do what.** `_ems_is_head_of_studies()` / `_ems_is_director()` / `_ems_is_secretary()` (with `group_academic_admin` counting as all three) gate the request's actions. On the lines, `_ems_check_can_decide()` guards `state`, `subject_id`, `grade`, `without_grade`, `rejection_reason_id` and `rejection_reason`: the Head of Studies, only while the request is in `REVIEW_STATES`. Adding or removing a subject, even an undecided one, is refused outside `REVIEW_STATES` too (`create()`/`unlink()`), and the form's list is read-only then. Once proposed, nobody changes the decision — the Director resolves or returns it, and the secretariat only registers it. `sudo` bypasses the check: the request's own actions write their lines that way, after checking who is acting on the request as a whole.

**What the server accepts from a user**, whatever their role (the actions, the wizards and the portal controller write the rest in `sudo`):

| Record | Writable by a user | Refused |
|---|---|---|
| Request, on creation | what the applicant files (`FILED_FIELDS`, the documents) | `CIRCUIT_FIELDS`: dropped, so a duplicated request starts the circuit from its beginning |
| Request, afterwards | `ministry_resolution`, only in `ministry` | `FILED_FIELDS` and `CIRCUIT_FIELDS` (state, number, and the date, author, reason and document of each step) |
| Requested subject | `LINE_FIELDS`, under the rules above; `resolution_notes` only in `REVIEW_STATES` | everything else, moving it to another request, and replacing the subject of a decided line |

**Tasks.** Each step puts the request in the to-do list of whoever owns the next one: `ems.mail_activity_convalidation_review` for the **Deputy Head of Studies** (holder of `ems.role_dhos`), on creation, on reopening and when the Director returns a proposal; `ems.mail_activity_convalidation_resolution` for the **Director** (holder of `ems.role_director`) on a proposal; and, for **every member of the secretariat** (`ems.group_secretary` minus `ems.group_academic_admin`), `ems.mail_activity_convalidation_verification` while there are originals to verify and `ems.mail_activity_convalidation_registration` once resolved. `_ems_task_recipients()` resolves them from the organisation (`_EMS_TASK_ROLES`), so there is nothing to configure: the four types carry `ems_task_assignment = False` and stay out of Academic Management → Configuration → Enrollment → Task Assignment on purpose, the same choice [`task_assignment.md`](../shared/task_assignment.md) makes for attendance corrections, whose recipient also comes from the org chart. The administrator is subtracted because it implies every group — exactly why that screen stopped deriving recipients from groups. Each step closes the previous task (`_ems_close_tasks`, via `_ems_move_on`), assignees are unsubscribed from the thread so the task is their only notice, and when nobody holds the position a warning is logged and no task is created.

**Resolution notice.** `action_complete` calls `_ems_send_resolution()`, which queues `ems.email_template_convalidation_resolved` (`force_send=False`) with `resolution_pdf_id` attached to `student_id._ems_informed_recipients()` filtered by email — the student always, plus the family while the student is a minor or when an adult authorized sharing (`auth_share`) — and logs the recipients, or the lack of any, as a chatter note. The intermediate steps send no email: the student sees the new state on the portal.

**Communications page.** The portal's Communications page (`controllers/portal_comms.py`) lists the comments posted on the student's requests, never their internal notes. `_ems_post_communication()` posts one comment each time the request is created, proposed, sent to the Ministry, resolved (by the Director or the Ministry), cancelled, reopened, answered from the portal, or registered. Requests are created with `mail_create_nosubscribe`, and every post (`_ems_poster()`: comments and internal notes alike) carries it too — `message_post()` otherwise subscribes whoever posts a comment, which made the staff who acted on a request followers, emailed every later message. So a request has no followers, these comments email nobody, and the only emails are the resolution and the request for documents, through the mail queue.

## Resolution document

`ems.report_convalidation_resolution` (`reports/grades/report_convalidation_resolution.xml`, not bound to the Print menu) is rendered by `_ems_generate_resolution_pdf()` when the Director resolves, always in the centre language (`res.company.ems_lang`: the report is one of the centre's documents in `models/shared/ir_actions_report.py`), and kept as `resolution_pdf_id` (named *Resolució &lt;number&gt;.pdf*). It replaces any earlier one. Contents:

- Company header (`web.external_layout`) and the title *Resolució de convalidació de mòduls professionals*.
- Registration number, request date, applicant (with `document_id`), the representative of a minor (`_ems_resolution_representative()`: the family contact that filed it, else the first one on file), study and course.
- Grounds of law: RD 1085/2020, art. 8 (fixed), plus `_ems_resolution_legal_grounds()`: the text configured for the request's `basis`, or the standard one.
- One row per module: code, name, favourable/unfavourable, grade — *Convalidat (CV)* when the line's `grade_type` is `without_grade`, *Convalidat (5)* when it is `fixed_five`, the number otherwise — and the refusal reason.
- Place (company city) and `signature_date`, *El director / La directora*, *Per delegació* when configured, a green *Validat a l'EMS* stamp (who resolved it, the date and the registration number) where a signature would go, and the name from `_ems_resolution_signatory()`: the holder of `ems.role_director`, or `signed_by_id` when signing by delegation. The stamp is only EMS's own record of the step, not a qualified electronic signature (issue #530).
- The appeal footer, `_ems_resolution_appeal_text()`: configured, or a standard one naming the competent body only in general terms (the exact body is pending confirmation with the Inspecció).

The configurable texts live on `res.company` (see [Request period](#request-period) for the settings block): `convalidation_legal_prior_studies`, `convalidation_legal_certificate`, `convalidation_legal_other`, `convalidation_appeal_text` (Text, empty = standard text, written in Catalan) and `convalidation_sign_by_delegation` (Boolean).

## Work placement pending

`grade_type = 'em_pending'` (issue #1079): the previous studies cover the centre part of the subject, its learning outcomes (RA), but not the work placement (EM). The Head of Studies enters the grade of every outcome and the placement is graded later by the student's tutor.

```mermaid
flowchart LR
    G["grant dialog<br/>one grade per outcome"] -->|_ems_grant_em_pending| O["ems.convalidation.line.outcome<br/>grade + frozen weight"]
    O -->|request completed| R["year record subject<br/>RAs + centre grade, final PQ"]
    R -->|EM grading wizard| F["final grade = centre x weight + EM x weight"]
```

- **Only with a placement:** the subject's teaching plan for the request's study and course (`line._ems_planning()`, through `ems.planning._ems_of_course()`) must give the placement a weight. `_check_em_pending` enforces it, and the dialog does not offer the mode otherwise (`available_modes`).
- **The outcomes** come blank from the teaching plan and are all required, from 5 to 10 (a SQL check). `ems.convalidation.line.outcome` is read-only for everybody: `_ems_grant_em_pending({outcome: grade})` checks who decides and writes them with `sudo()`, together with each outcome's weight at that moment, so a later change of the plan does not alter what was resolved. Any other mode, or another subject, deletes them.
- **The request's subject list** shows the centre grade (`centre_grade`) next to the grade, which reads **PQ**: the secretariat registers the centre grade in Esfera as the subject's provisional grade.
- **Once completed**, the student stops taking the subject, as with any convalidation. The academic record holds the outcomes and the centre grade, with no final grade: it is pending qualification (**PQ**). The placement is graded from the [EM grading wizard](em_grading_wizard.md); below 5 the module is failed and only the placement is done again.
- **Closed evaluations** keep the student's line, which reads **PQ CV** until the placement is graded and then its final grade; the placement grade is the same on both sides, wherever it is entered. The grids, the portal and the grades PDF show the outcomes and centre grade of the resolution (`convalidated_outcomes`, read from the convalidation), not the ones the evaluation held, and nobody can edit them there.
- The evaluation board counts the subject as passed while the placement is pending, as it does with any other one. Erasmus+ averages leave it out, like every convalidated subject.

## Withdrawal from the subject

Completing a request means the student no longer takes the subjects it convalidated. `_ems_withdraw_convalidated_subjects()` deletes their `ems.enrollment` for each granted subject, with `ems_bypass_grade_guard` — grades already written included, the convalidation replaces them. That runs the enrollment's own cascade: the student leaves the subject's attendance schedules and loses their lines in its **open** grade sessions. Rounds already at the board or finalised keep their line, which the sync below turns into the convalidation's grade.

- **Who is told:** before deleting, `res.partner._ems_teaching_staff(subjects)` gives each subject's teachers in the group the student takes it with (active `ems.teaching`; the main group when there is no enrollment yet) and the tutor. Each gets one informative notice per request, listing the request's subjects that concern them with each grade (or that it has none) and the registration number. Nothing for them to do and not urgent, so it is queued (`ems.info_notice`) and reaches them in their [daily summary](../shared/daily_summary.md), not sent on the spot (issue #644). It is about **the student** (`res.partner`), not the request: teachers cannot read convalidations, but they can open the student.
- **Placements afterwards:** `sale.order._ems_apply_destination_placement()` skips any subject `_ems_is_convalidated()` for the student, so a request completed before the student is placed (the usual case during summer enrollment) never gets the subject enrolled back.
- **The resolution alone withdraws nothing:** the request is not closed until the secretariat registers it.

## Grades integration

`ems.grade_subject_line` and `ems.student.year_record.subject` carry `is_convalidated` + `convalidation_grade` as **mirrors** kept in sync by `ems.convalidation.line._ems_sync_grades()`. The source of truth is `_ems_convalidation_line(student, subject)`: a granted line **of a completed request** (`_ems_grade_mirror()` gives the values its mirrors hold: `is_convalidated`, `convalidation_grade`, 0 when `without_grade`, and `convalidated_without_em`). The history subject also stores the request's registration number as `convalidation_number` — frozen text, like the rest of the history, since most of its readers (teachers) cannot open a request.

```mermaid
flowchart LR
    L["convalidation line<br/>create / write state, grade or subject / unlink"] --> S["_ems_sync_grades()"]
    C["request write state<br/>(validate, complete, reject, cancel)"] --> S
    S --> G["every ems.grade_subject_line<br/>of (student, subject)"]
    S --> Y["ems.student.year_record.subject<br/>of (student, request course, subject)"]
    N["grade_subject._ems_add_students_lines()"] -- "initial value" --> G
```

- **Live grade line:** a convalidated line has `internal_is_complete = True`, `computed_score = final_score = convalidation_grade` (0 for a subject convalidated without a grade), `computed_is_scored = True` and therefore `has_final = True`, whatever its outcomes hold. The mirror is written with the `ems_convalidation_sync` context, which `grade_subject_line.write()` lets through (only for the mirror's fields and the placement grade) regardless of the session state: a resolution can arrive after the rounds are closed. New lines (`_ems_add_students_lines`) start with the current value.
- **Year record:** `_subject_vals()` copies both fields (plus the registration number) and forces `state = 'passed'`. Since completing deletes the open grade line, `_generate_one()` also adds, through `_convalidated_subject_vals(student, course, study, taken)`, every subject convalidated for that course that no grade line accounts for: passed, with the convalidation's grade and number, the teaching plan's weights and, only with the placement pending, its learning outcomes (`ems.student.year_record.subject._convalidated_vals`). A record already frozen is updated by `_ems_set_convalidated(line)` (an empty recordset revokes it), but only for the request's own course, and gains the subject if it never had it. When the course has **no record yet** (the usual case: a request completed mid-course), `_ems_sync_grades` opens a provisional one (`is_provisional`, *Current course*) with just the convalidated subjects, so teachers see the grade in the history from the day it is completed; closing the course rewrites it with everything else — see [`year_record.md`](year_record.md). Granting sets `passed` / that grade. Revoking rebuilds `state`, `final_grade` and `has_final` from the record's own RAs and grades, using `_final_from_parts()`.
- **Grade review (issue #493):** a convalidated subject is out of its reach. `_apply_correct()` refuses it with a `UserError` and `_recompute_from_outcomes()` skips it: its grade is a resolution, not an evaluation of learning outcomes the student never took here. Correcting it means resolving the convalidation again.
- **Consumers:** the transition wizard's incomplete-evaluation check passes (via `has_final` / `internal_is_complete`). The EM grading wizard skips convalidated lines (`_live_subject_lines`), and `final_pending` is never set for them. Both grade widgets show the grade followed by **CV** in the Final column, or **CV** alone when it has no grade, always styled as passed. The history views hide the 0 final grade of such a subject.
- **Not done:** a textual `CV` in an Esfera import is not turned into the flag. The request is the only source, so a later sync can never silently undo an imported value.

### While the request is still to be resolved

`ems.grade_subject_line.convalidation_requested` (stored, readonly; issue #1091) is set from the moment a request is filed until its state is one of `CLOSED_STATES`, whatever is decided for the subject meanwhile and also while it is returned for documentation. `_ems_sync_grades()` keeps it, through `_ems_requested_pairs()`, and `ems.grade_subject._ems_add_students_lines()` sets it on the lines created later. A request for a later course than the current one blocks nothing. It covers every evaluation of the course, the published and finalised ones included.

- **Shown as "VR"** (*CS* in Catalan and Spanish) in both grids, the grade spreadsheet, the portal and the grades' PDF, instead of every grade of the subject. The grades typed before stay stored and come back if the request is refused.
- **Blocked on the server:** the outcome and subject lines' `write()` refuse any typed grade (`_ems_check_not_requested()`), for every role; the comment stays editable. `env.su` (an accepted claim) and the official import (`SERVER_FLAG`) still write the hidden grade. The spreadsheet upload ignores the student's grades, says so, and reads the comment.
- **Not evaluated:** `EVALUATED_DOMAIN`/`NOT_EVALUATED_DOMAIN` (`grade_subject.py`) leave the student out, as a convalidated one, of the board's required grades, the publish warning, the required analysis, claims, grade change requests and the department analysis' percentages. The placement dialog and the Erasmus+ average leave the subject out too.
- **Counted apart**, in the grid's foot and the department analysis, on a row or column shown only when there is any.
- **Evaluation board:** the subject's outcomes are not counted, and a student with any requested subject gets no proposed decision.
- **Course transition:** the subject counts as an incomplete evaluation.

## Attendance while the request is open

Issue #644. Attendance stays compulsory until the resolution, but for each subject the applicant
chooses whether they will attend it meanwhile (`attendance_choice`), after accepting the centre's
attendance notice (`res.company.convalidation_attendance_notice`, Settings > Convalidations; empty
means the standard text of `_ems_convalidation_attendance_notice()`, which warns that absences count
and continuous assessment may be lost if the subject is refused).

- **Off the roll-call:** `res.partner._ems_not_expected_reasons()` (extended in this file) makes every
  session of a `not_attend` subject of a request still open (`state not in CLOSED_STATES`), for a class
  starting after the request was created, create the student's line archived ("Not required to
  attend: convalidation in process"), with `not_expected_reason = 'convalidation'` and
  `convalidation_line_id` (see [Removing a student from the roll-call](../attendance/attendance_session.md#removing-a-student-from-the-roll-call-active-issue-537)).
  An [expected withdrawal](../contacts/withdrawal_expected.md) takes precedence. The teacher can put
  the student back if they come.
- **Told on filing:** the subject's teachers and the tutor get an informative notice in their daily
  summary (`_ems_notify_not_attending()`); only for a student, an applicant has no roll-call yet.
- **Granted:** the enrollment is deleted as usual and the sessions stay off: the student was never
  required to attend them.
- **Refused (when the secretariat completes the request), request cancelled, or the subject removed
  from it (or changed):** `_ems_restore_attendance()` puts those sessions back as absences, through
  `res.partner._ems_restore_not_expected_lines()` (justified ones stay justified, the family is not
  emailed, the tutor sees them in their summary), and the teachers and tutor are told. A subject the
  Head of Studies refuses during the review is still off the roll-call until the request is completed:
  the decision only becomes final then.
- **Reopened:** the subject leaves the roll-calls again from then on.
- **Schedule tab:** the `not_attend` subjects of open requests are drawn dashed with the legend
  "Convalidation in process" (`not_expected_subject_ids`/`not_expected_legend`).

## Portal

`controllers/portal_convalidation.py` (`/my/convalidaciones`) always acts on `get_portal_student()`: the student, or the child a family has selected. It uses `sudo()` because portal users have no ACL on these models.

**Who files requests** has its own rule, `res.partner._ems_can_file_requests_for(student)` (`models/contacts/portal.py`), independent from the rest of the portal's `_ems_portal_can_act_for()`:

| Student | Who files and follows up (answers, cancels) | Who only reads |
|---------|---------------------------------------------|----------------|
| Adult, no `auth_share` | The student | - |
| Adult, `auth_share` | The student and the family | - |
| Minor with a family contact | The family | The student |
| Minor without a family contact (a GEDAC applicant included) | Nobody: the page tells the student to fill in the family's contact details from the profile page | The student |

A student with no birth date counts as a minor. `_ems_convalidation_portal_visible()` decides whether the page (and its home card and header entry, which live outside the view-only block) is shown: to whoever can file, and to the student himself; anyone else is sent back to `/my/home`. The Communications page shows the convalidation threads to a view-only account (the family of an adult who shares) when it can file them.

| Route | Behaviour |
|-------|-----------|
| `GET /my/convalidaciones` | Requests of the student, plus the new-request form when the viewer can file, `_ems_portal_study()` finds a study **and the request period is open**. The form is a Bootstrap collapse, folded by default; it opens with `?new=1` or when the page comes back with a validation `?error=`. It says when the period closes. While closed, a notice with the next opening replaces the form. Otherwise, a notice explains why the viewer cannot file. |
| `POST /my/convalidaciones/submit` | Only whoever can file. Refused with `?error=closed` outside the request period. Then checks that at least one subject in `_ems_portal_requestable_subjects()` and a valid `basis` are sent, and, for `prior_studies`, a valid `prior_studies_origin` (`?error=no_origin`). Supporting documents are mandatory unless the studies were passed at this centre (`?error=no_documents`, issue #579): the centre looks its own records up, and can ask for more afterwards. The attendance notice must be accepted (`attendance_notice_accepted`, `?error=no_notice`, issue #644), and each subject's `attendance_<subject id>` select gives its `attendance_choice` (`attend` unless `not_attend` is sent). Then it creates the request and its attachments. The same rule is applied in the browser by `EmsConvalidationRequestForm` (`static/src/js/frontend/convalidation_request_form.js`): the origin question only shows for prior studies, and the file input is marked required (and its label switches between "*" and "optional for studies passed at this centre") accordingly - the server decides whatever the browser sends. |
| `POST /my/convalidaciones/reply/<id>` | The applicant's answer: files and/or text, while the request is in `REVIEW_STATES`, whatever the date. The form has one file input per pending portal document (`document_<id>`, looked up from the request's own pending documents, never from an id the browser sends), or a general one (`documents`) when there is none. The files join `attachment_ids` and the text is posted as a comment (`_ems_portal_add_documents`). |
| `POST /my/convalidaciones/cancel/<id>` | Only while `_ems_is_cancellable()`, whatever the date. |
| `GET /my/convalidaciones/resolution/<id>` | Downloads `resolution_pdf_id` of a request whose resolution is official (`_ems_resolution_is_official()`), for whoever sees the page. |

### Request period

A yearly window, with no year, stored on `res.company` and edited in Settings → EMS Management → Convalidations Settings (the settings form, so only `base.group_system`):

| Field | Default | Notes |
|-------|---------|-------|
| `convalidation_start_day`, `convalidation_start_month`, `convalidation_start_time` | 1, October, 08:00 | Opening. `month` is a Selection `'1'`..`'12'`; `time` a float hour (`float_time`). |
| `convalidation_end_day`, `convalidation_end_month`, `convalidation_end_time` | 31, March, 23:59 | Closing. The closing minute is still inside the period. |

The arithmetic is shared with the [pre-enrollment period](../enrollment/enrollment_proposal_wizard.md#availability-the-pre-enrollment-period): generic `res.company` helpers take the fields' prefix (`'convalidation'`, `'preenrollment'`), and the convalidation ones below are thin wrappers.

- **Local time:** compared in the company partner's time zone (`_ems_company_datetime_utils()`), whoever is asking.
- **Across the new year:** `_ems_yearly_period_keys(prefix)` turns both ends into `(month, day, minute)` tuples. When the opening comes before the closing in the calendar the period is that stretch; otherwise it runs from the opening to the end of the year and from 1 January to the closing, as the default does.
- **`_ems_convalidation_period_open(now=None)`** decides; **`_ems_convalidation_period_next_change(now=None)`** returns the next opening (while closed) or the coming closing (while open) as naive UTC, which the portal renders in the reader's time zone. Both take `now` as naive UTC, so tests can fix it.
- **`_check_convalidation_period`** (through `_ems_check_yearly_period(prefix, period)`): each day must exist in its month in a non-leap year (no 29 February, so the period is the same every year), times must be within 00:00-23:59, and the two ends must differ.
- **Staff are not limited:** nothing in `ems.convalidation` itself checks the period. The secretariat can register, and every role can process, requests at any time.

- `_ems_portal_study(student)`: the study of the student's non-cancelled `sale.order` for the enrollment course, else `main_group_id.study_id`. The result is kept only if its level allows convalidations.
- `_ems_enrollment_order(student)`: the student's non-cancelled `sale.order` of the course being enrolled into (shared with `_ems_portal_study`).
- `_ems_enrolled_subjects(student, study)` (issue #1035): the convalidable subjects of `study` the student is enrolled in. While enrolling, the order's module lines with a quantity decide (an applicant has no `ems.enrollment` until placed, and the order also carries a repeater's modules of earlier courses); with no order, their `ems.enrollment` rows do. It feeds the portal, `allowed_subject_ids` (the backend form's domain, so the secretariat's paper requests follow the same rule) and the line's server check.
- `_ems_portal_requestable_subjects(student, study)`: the enrolled subjects minus those already in a line of a non-cancelled request, unless that line's refusal is official (a `rejected` line on a request in `OFFICIAL_STATES`). Such a subject can be asked for again with new documents; while its request is still under way it stays taken, or the form would give away a refusal that can still change (issue #719).
- **Only official decisions are shown (issue #719).** Until the secretariat registers the resolution, any decision can still change (the Director can send the proposal back, the Head of Studies can change a line under review), and showing them made students believe the process had ended, or ask why a subject they had seen granted ended up refused. So `_ems_resolution_is_official()` (the request is in `OFFICIAL_STATES`: `completed` or `rejected`) gates everything the portal shows about the outcome: the *Resolution* and *Remarks* columns, the request's `resolution_notes` and the *Official resolution* download (both the template and the `/resolution/<id>` route). Before that, the table lists only the subjects, with a note saying the resolution will appear once registered (except on a cancelled request); the state badge and the notices for `ministry`, `direction` and `in_progress` tell how far it has got. The *Grade* column also needs `completed`, which is what "the secretariat makes it official" means for the student.

**What the applicant reads of each document:** `ems.convalidation_request_summary` lists the documents asked for (not the superseded ones) while the request is in `REVIEW_STATES`, with where each one goes and its state. `_ems_portal_state()` turns `not_verified` into *Under review by the centre*: the reason is only for the staff, and the Head of Studies explains it if they ask again.

## Access control

| Role | Request | Lines | Review / propose / Ministry | Resolve / return | Register (complete) |
|------|---------|-------|-----------------------------|------------------|---------------------|
| Academic admin | CRUD | CRUD | Yes | Yes | Yes |
| Director | CRU | CRUD | Yes (implies Head of Studies) | Yes | No |
| Head of Studies / Deputy | CRU | CRUD | Yes | No | No |
| Secretary | CRU | CRUD (no decision, no grade) | No | No | Yes |
| Tutor (and the Department / Seminar Chief and Head of Studies above them, as `group_tutor` is implied) | Read, only the requests of their tutees (see below) | none | No | No | No |
| Teacher | none | none | No | No | No |
| Portal | through the controller only, per the table in [Portal](#portal); new requests only during the request period | through the controller only | No | No | No |
| Settings administrator | Configures the request period and the resolution texts | - | - | - | - |

`ems.convalidation.info_reason` and `ems.convalidation.rejection_reason`: academic admin CRUD; Head of Studies read, write and create, no unlink (they maintain the reasons they pick and archive a used one, issue #654); secretary read; nobody else.

`ems.convalidation.document`: read only for the academic admin, the Head of Studies and the secretary, nobody else. The result is the secretariat's (`_ems_check_secretary`), and discarding a pending document the Head of Studies' (`_ems_check_head_of_studies`).

- **Student form (issue #864):** the **Convalidations** stat button is shown for every student or applicant, with a zero when there is no request, to the groups above and to `group_tutor`. `convalidation_count` is computed with the user's own rights (one grouped query per batch, `0` when the user has no read access), so the button never shows a number the list behind it would not open.
- **A tutor reads the requests of their tutees, but not what was decided (issue #864).** `rule_convalidation_tutor` (`security/rules/convalidation.xml`) limits `group_tutor` to `student_id.tutor_id.tutor_scope_user_ids` (the tutor scope of the whole of EMS, as `rule_strike_tutor`), read only. `group_head_of_studies` implies `group_department_chief`, which implies `group_tutor`, so the Heads of Studies, the Director, the secretariat and the administrator each have their own rule with no restriction (`rule_convalidation_head_of_studies`, `_secretary`, `_admin`): without them the tutor rule would cut them down too. Like the student on the portal, the tutor must not read a decision before it is official (see [Portal](#portal)), and this is enforced on the server, not only in the views:
  - Every field that reveals a decision has `groups=DECISION_GROUPS` (Heads of Studies, secretariat, administrator): the subjects (`line_ids`), `resolution_notes`, the Ministry's and the centre's resolution documents, the proposal and resolution stamps and the counts. A tutor has no ACL on `ems.convalidation.line` at all.
  - What the tutor sees is `student_view_html` (non-stored, shown in the first tab of the form for whoever has `can_see_decisions` false): the **same QWeb template as the portal's card** (`ems.convalidation_request_summary`, called by `portal_convalidations` with `t-call` and rendered here with `ir.qweb._render`), so the two never drift apart. It is rendered with `sudo` over the request, and the template only draws the decisions when `_ems_resolution_is_official()`.
  - The chatter has notes and tracking that show decisions: `_get_mail_message_access` asks for `write` on the request to read its messages, which a tutor lacks; the form only shows the chatter to `DECISION_GROUPS`.
  - The resolution PDF is attached to the request before it is official: `ir.attachment._search` (`EmsConvalidationAttachment`) leaves it out for whoever cannot see decisions until the request is completed or rejected, by adding a `not in` subquery to the search's domain (one SQL statement, and a page asked with a limit never comes back short). Odoo reads an attachment by searching for it, so this covers `read`, the listing and `/web/content`. The supporting documents (`attachment_ids`) are part of the original request and stay readable.
  - The documents asked for, the secretariat's result and its scans are out of reach too: the tutor has no ACL on `ems.convalidation.document` and `document_ids`, `verification_document_ids` and `unverified_html` carry `DECISION_GROUPS`. They read the list as the applicant does, in `student_view_html`.
- **Menu:** Academic management → Convalidations (`menu_ems_convalidations`) is also open to `group_tutor`; Configuration → Convalidations is not. The default **Pending for me** filter gives a tutor, who has no step of their own, every open state (see below).
- **Menu:** Academic management → Convalidations (`menu_ems_convalidations`). It opens on the **Pending for me** filter (`search_default_pending_for_me`, issue #610): `is_pending_for_me`, a non-stored Boolean with `@api.depends_context('uid')` and a `search` method, is true while the request is in one of `_ems_states_pending_for_user()` - `pending` and `ministry` for the Head of Studies (`HEAD_OF_STUDIES_STATES`), `direction` for the Director (`DIRECTOR_STATES`; the group implies the Head of Studies' one, but the review is not the Director's step, so they only get their own), `verification` and `in_progress` for the secretariat (`SECRETARY_STATES`), the sum for somebody holding several of them and all of them for the administrator (and for anybody who reads the list without owning a step). `documentation` is nobody's: it waits for the applicant, and has its own filter, like every other state. One role-aware filter rather than a context computed per role, so it is the same whichever way the list is reached (the menu, a URL); the student form's stat button replaces the action's context and so lists all of that student's requests. The form's actions are in its **Actions** dropdown ([`actions_dropdown.md`](../shared/actions_dropdown.md)).
