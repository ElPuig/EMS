# Technical Reference: `ems.student.document`

## Overview

`ems.student.document` is the reviewable-submission model behind the "Document management" workflow: a student or family uploads (or the secretary/admin registers, already approved) a document — an ID card, a medical card, an IBAN, proof of a benefit/exemption — which then goes through a pending → approved/rejected/cancelled review cycle. Approving certain document types has real side effects elsewhere in the app: an approved IBAN updates the student's bank account (`res.partner.bank`), an approved benefit document creates/refreshes an [`ems.student.benefit`](contact.md#emsstudentbenefit) line, and an approved identity document copies its number to the student's profile.

**Module file:** `models/contacts/student_document.py` (`EmsStudentDocument`)

---

## Status lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: create() (family / EMS, sudo)
    [*] --> approved: create() by the secretary's office (no sudo)
    pending --> approved: action_approve()
    pending --> rejected: action_reject()
    pending --> cancelled: action_cancel()
    approved --> pending: action_reset_to_pending()
    rejected --> pending: action_reset_to_pending()
```

### Documents the secretary's office registers itself (issue #717)

A family that can't upload a document from the portal sometimes emails it instead. The secretary's office (or the academic administration) adds it from the **Documentation** section of the student form (or with **New** on the Student Documents list). Every other creation path runs under `sudo()`: the portal routes in `controllers/portal_enrollment.py` and `_gw_deliver_credentials()`. So `create()` treats a pending document created **without** `env.su` as a staff upload; only those two roles have create rights (`ir.model.access.csv`). It is approved on the spot through `_approve(notify=False)`, which is `action_approve()`'s body: the same side effects (dedup of the previous approved document of that type, `_apply_bank_account()`, `_apply_benefit()`), but the approval is logged as an internal note (`mail.mt_note`), not a comment. No "submitted for review" note is posted, no review task is scheduled and the family gets no email: they already know, since they sent the document. `review_uid` is whoever registered it.

In the form, the student, type, file, IBAN and benefit fields are editable only before the first save (`readonly="id"`); the student is fixed too when the form is opened from the student's own Documentation list (`default_partner_id` in the context). The file is required for every type but IBAN, the IBAN for an IBAN document and the benefit type for a benefit document. The document number (`doc_number`, identity documents only, see below) is required and editable while the document is pending, so the reviewer can correct it against the scan, and read only afterwards.

Every transition drops any pending review `activity_ids` first (approve/reject/cancel all clear them; reset schedules a fresh one) and posts a chatter message. Creation and reset post an **internal note** (`mail.mt_note` — does not email followers, since the reviewer is already notified via their activity, see below); approve/reject post a **comment** (`mail.mt_comment` — does email the student, the only follower, see `create()` below).

### Who is notified, and how

```mermaid
flowchart LR
    A[create pending document] --> B["message_subscribe(student only)"]
    A --> C["_schedule_review_activities()"]
    C --> D["mail.activity.type._ems_get_task_users(...)\n(Task Assignment config, not a security group)"]
    D --> E["one 'to-do' activity per reviewer"]
    C --> F["_unsubscribe_reviewers()\n(keeps them off message_partner_ids)"]
```

Two deliberately separate notification channels, to avoid double-emailing anyone:
- **The student** is the only chatter follower — they get emailed on `action_approve`/`action_reject` (a `mail.mt_comment` post), which is the outcome they actually need to hear about.
- **Reviewers** (secretary/admin configured in *Academic Management > Configuration > Enrollment > Task Assignment*, keyed off the `ems.mail_activity_student_document_review` activity type — see `docs/en/developers/shared/task_assignment.md`) get a **to-do activity** instead of a chatter subscription; `mail_activity_quick_update` suppresses Odoo's own "X assigned you an activity" email (would otherwise read as if the submitting family were assigning work to the office), and `_unsubscribe_reviewers` keeps them off `message_partner_ids` so the later approve/reject comment doesn't double-notify them either.

---

## Approval side effects

### `_apply_bank_account()` — `doc_type == 'iban'`

```mermaid
flowchart TD
    A["action_approve() on an iban document"] --> B{"res.partner.bank with the\nsame acc_number already exists\nfor this student?"}
    B -- yes --> C["reactivate it, refresh holder name,\nallow_out_payment=True"]
    B -- no --> D["deactivate every other bank account\nof this student"]
    D --> E["create a new res.partner.bank,\nallow_out_payment=True"]
    C --> F["deactivate every OTHER bank account\nof this student"]
```

Only one bank account stays `active` per student at a time — approving a new IBAN always deactivates any other. `allow_out_payment=True` is set explicitly: the secretary has just validated the IBAN by approving it, and without this flag a direct-debit invoice referencing the account would be blocked (or silently drop the bank reference). `_check_single_pending_iban` (`@api.constrains`) additionally blocks a **second pending** IBAN submission for the same student — one at a time in the queue, though any number can be `approved`/`rejected`/`cancelled` historically.

### `_apply_benefit()` — `doc_type == 'benefit'`

Removes any existing `ems.student.benefit` of the **same** `benefit_type` for this student (not all benefits — a student can hold several different benefit types at once, see [`contact.md`](contact.md#emsstudentbenefit)), computes `renewal_date` by replaying `ems.student.benefit`'s own `_onchange_benefit_type` on a virtual (`.new()`) record rather than duplicating that date logic here, then creates the new benefit line carrying over the uploaded file as its supporting document.

### `_apply_identity_number()` — `doc_type` in `dni`, `passport`, `medical` (issue #338)

Copies `doc_number` to the student's profile field for that type (`IDENTITY_PROFILE_FIELDS` in `models/contacts/student_document.py`: `document_id`, `passport_id`, `medical_id`), overwriting the number on file: the reviewer has just checked it against the scan. A DNI/NIE is stored without spaces or hyphens and in upper case (`res.partner._ems_document_key()`, the same normalization the contact data request uses). A document with no number (submitted before the number was asked for) leaves the profile alone.

`_check_doc_number` (`@api.constrains('doc_type', 'doc_number')`) refuses a DNI/NIE whose check letter doesn't match, through `_ems_doc_number_error()`, which reuses the contact data request's `_ems_valid_dni_nie()`. Passports and health cards (TIS) have no fixed format and are not checked. The portal route calls the same `_ems_doc_number_error()` before creating the document, so the family gets a message on the page instead of an error.

The number is not required at model level: the portal route and the form's `required` attribute ask for it, and documents created before #338 have none.

### `action_approve()`'s own document-level dedup

Independently of the two side effects above, approving a document also deletes any **other already-approved** `ems.student.document` of the same `doc_type` (+ `benefit_type` too, for benefit documents) for this student — e.g. approving a new DNI scan removes the previously-approved one, so the review queue/history doesn't accumulate stale approved duplicates.

---

## `_compute_doc_file_info`: download link and preview

One non-stored compute for two fields, both built from the `doc_file` attachment, found with a single `ir.attachment` search for the whole recordset (by `res_model`, `res_field`, `res_id`, since the field itself only exposes the base64 content, not the attachment record). It never reads `doc_file` itself: whether there is a file comes from the attachment and `doc_file_name`, since reading the field loads the file's content (measured on 1,877 documents, cold: 3.5 s before, 59 ms after):

- `doc_file_link` (`Html`): a download link (`/web/content/<attachment_id>?download=false`), used in the read-only embed on the student's own form (list columns can't render a `Binary` field as a clickable link directly).
- `doc_preview_type` (`Selection`: `pdf`, `image` or empty), from the attachment's `mimetype` (Odoo guesses it from the content, not the file name). The review form uses it to show the file in place, so the reviewer checks the scan, and its number, without downloading it (issue #338): `doc_file` appears twice more in the form, read only, once with Odoo's `pdf_viewer` widget (pdf.js) and once with `image`, each shown only for its type. Any other file has no preview and keeps the download link. The PDF viewer is made taller than Odoo's default 450 px (`static/src/scss/backend/student_document.scss`), so a whole page reads at once.

**Odoo way:** both widgets are standard Odoo field widgets. Mail's attachment preview (`o_attachment_preview`, the side panel of vendor bills) was ruled out: it shows the record's main chatter attachment, while `doc_file` is a field attachment (`res_field` set), invisible to the chatter, and it only appears on very wide screens.

---

## `_doc_label()`

Small shared helper — the human-readable label for a document's type, in the current language (`self._fields['doc_type']._description_selection(self.env)`, the same translated labels `fields_get()` returns; reading `_fields[...].selection` directly would give the English source). A chatter message or review task built from it is stored as text, so it stays in the language of the user who triggered it (usually the secretary approving/rejecting), as is standard in Odoo.

`name` (the display name: breadcrumb, form title, notification e-mail subject) is computed on the fly, not stored, with `@api.depends_context('lang')`, so every reader sees it in their own language. `_rec_names_search = ['partner_id']` keeps name search working (by student). Used by `_compute_name`, every chatter message, and `_schedule_review_activities`'s task summary, so the six near-identical message bodies across `create()`/`action_approve()`/`action_reject()`/`action_cancel()`/`action_reset_to_pending()` don't each re-derive it.

---

## Access Control

### `ir.model.access.csv`

| Role | Create | Read | Write | Delete |
|------|:------:|:----:|:-----:|:------:|
| Academic admin | ✓ | ✓ | ✓ | ✓ |
| Secretary | ✓ | ✓ | ✓ | ✓ |
| Tutor (`ems.group_tutor`) | — | ✓ | — | — |
| TAC (`ems.group_tac`) | — | ✓ | — | — |
| Chiefs above a tutor (through the tutor rule) | — | ✓ | — | — |
| Head of Studies / Deputy / Director (through the tutor ACL, own rule) | — | ✓ | — | — |
| Portal (`base.group_portal`) | — | ✓ | — | — |

### `security/rules/contacts.xml` — tutor, TAC and Head of Studies access

The tutor and TAC rows exist only to read the **Google Workspace credentials PDF** (`doc_type='google_credentials'`, created by `_gw_deliver_credentials()` in `google_workspace_integration.py`) from the **Documentation** section of the student form's **Secretary** tab (shown only to whoever can read some document of that student, `res.partner.can_see_documents`): tutors for their own students, the TAC team for every student, since they reset those passwords (see [google_workspace_student.md](google_workspace_student.md#password-reset)). The Head of Studies/Deputy Head of Studies and the Director read every document type of the students below them in the chain of command, from **Academic Management > Student Documents** (`menu_student_documents` and `action_student_document` include `ems.group_head_of_studies`, issue #654) and from the same Documentation section, read only: creating and reviewing stays with the secretary's office. Five rules:

| Rule | Group | Domain |
|------|-------|--------|
| `rule_ems_student_document_tutor` | `ems.group_tutor` | `doc_type = 'google_credentials'` and `partner_id.tutor_id.tutor_scope_user_ids = user` (read only) |
| `rule_ems_student_document_head_of_studies` | `ems.group_head_of_studies` | `partner_id.tutor_id.tutor_scope_user_ids = user` (read only, every type) |
| `rule_ems_student_document_tac` | `ems.group_tac` | `doc_type = 'google_credentials'` (read only) |
| `rule_ems_student_document_secretary` | `ems.group_secretary` | none (full access) |
| `rule_ems_student_document_admin` | `ems.group_academic_admin` | none (full access) |

Rules of the groups a user belongs to are ORed, so the two unrestricted rules are what keep the tutor rule from narrowing staff who are also in `group_tutor`: the academic admin always is (admin → director → head of studies → department chief → tutor), and a secretary may also tutor a group. Through `tutor_scope_user_ids`, the tutor rule also gives every chief above a tutor (Seminar/Department Chief, Head of Studies, Director) the credentials of that tutor's students (see [Tutor scope](../employees/role_hierarchy.md#tutor-scope-permissions-escalate-along-the-chain-of-command-issue-483)). Every other document type (ID card, IBAN, medical card, benefit proof) stays invisible to tutors, Department/Seminar Chiefs and TAC; the Head of Studies rule adds them for the Head of Studies/Deputy and the Director, for the same students only (another Head of Studies' chain stays out). The PDF download works through the normal `ir.attachment` check, which defers to read access on the owning `ems.student.document` record.

In the views, the Documentation page adds `ems.group_tutor` (which every chief implies) and `ems.group_tac` to its `groups`, and the Approve / Reject / Reset to pending buttons of the document list and form are restricted to `ems.group_academic_admin,ems.group_secretary`, so a tutor (or a Head of Studies) opening a row gets a plain read-only form.

### Bulk download: "Download Google credentials"

A server action (`action_google_credentials_download_bulk`, `views/community/contact/google_credentials_download.xml`) bound to the `res.partner` list's cog menu, for academic admin, secretary, tutor (and so every chief) and TAC. A student's own form offers the same method as an entry of its Actions dropdown, shown only when `can_download_google_credentials` (the student has a credentials PDF the user may read, through the same record rules):

```mermaid
sequenceDiagram
    participant U as User (students list)
    participant P as res.partner
    participant C as /ems/google_credentials/download
    U->>P: action_download_google_credentials() on the selection
    P->>P: _get_google_credentials_documents()
    alt no readable credentials
        P-->>U: UserError
    else
        P-->>U: act_url (target download, partner_ids of the documents found)
        U->>C: GET ?partner_ids=...
        C->>P: _get_google_credentials_documents() again, as the user
        C-->>U: ZIP, one "<student name> - <file name>" PDF per student (404 if none)
    end
```

`_get_google_credentials_documents()` (`models/contacts/google_workspace_integration.py`) searches with the user's own rights, so the record rules above decide what a tutor gets, and keeps only the most recent credentials document per student (by `upload_date`). The route repeats that search instead of trusting the ids in the URL, so a hand-edited `partner_ids` never yields more than the user can already read.

### `security/rules/portal.xml` — `rule_ems_student_document_portal`

Domain: `partner_id in [self, parent, children]` — a portal user can only ever *read* their own, or their family's, document submissions.

**Fixed during this DTON pass (2026-07-28):** the portal `ir.model.access.csv` row previously granted `perm_write=1` with **no** matching `ir.rule` restriction on write (the rule explicitly had `perm_write=False`, meaning its domain never applied to write at all) — so, in principle, any authenticated portal user could have written to **any** student's document record via a direct RPC call, not just their own. Not exploitable through the normal app (every real mutation for the portal flow goes through `sudo()` in `controllers/portal_enrollment.py`, which never relies on the portal user's own ORM permissions), but a live, unused permission gap regardless — closed by setting `perm_write=0` on the access row (create was already `0`, matching the fact that the portal flow only ever creates via `sudo()`). The `ir.model.access.csv` fix propagates on a normal upgrade (not a `noupdate` file); the companion `ir.rule` cleanup (aligning its `perm_create` flag, itself already inert since ACL blocked create either way) lives in a `noupdate="1"` data file and therefore only takes effect on fresh installs — harmless, since the ACL row alone is what enforces the restriction on any already-upgraded environment.

---

## Fixed (2026-07-30): portal IBAN renewal now always trusts the bank account

**Root cause, confirmed against a real production backup** (see `plans/student_document_iban_renewal_allow_out_payment.md` for the full investigation — plan file kept until the migration has run in production): `controllers/portal_enrollment.py`'s `/my/documentacion/renew-iban` route could create/renew an **already-`approved`** `ems.student.document` without ever calling `_apply_bank_account()` — unlike `action_approve()` (the review-queue path), which always sets `allow_out_payment=True` on the resulting `res.partner.bank`. The confirm-matrícula portal gate only checks the *document's* `status == 'approved'`, not the bank's trust flag, so a family could satisfy "IBAN vàlid registrat" and confirm their enrollment while the bank stayed untrusted underneath. 100% of the 332 already-posted direct-debit invoices found affected in production went through this exact renewal path, never through `action_approve()`.

A second, independent attempt (`enrollment.py`'s invoicing-time fallback, force-setting `allow_out_payment=True` right before posting) does not reliably work — Odoo's own `account_move` validation (an anti-fraud check, `res.partner.bank._user_can_trust()`) strips an untrusted bank reference from the invoice under certain sudo/portal contexts regardless. Relying on it was fighting against a deliberate Odoo security check rather than a real fix.

**Three-part fix:**
1. `portal_documentation_renew_iban` now calls `_apply_bank_account()` in both branches (new document, and bumping the expiry of an existing one) — an approved IBAN document via the portal now always trusts its bank, exactly like the review-queue path. Tested in `tests/test_portal_enrollment.py` (a genuine `HttpCase` hitting the real route).
2. `migrations/18.0.0.22.0/post-migrate.py::_backfill_iban_trust` re-applies `_apply_bank_account()` for every already-approved IBAN document, fixing the historical gap (408 students in production were in this inconsistent state). Tested in `tests/test_student_document.py`.
3. `enrollment.py`'s invoicing-time fallback no longer attempts to silently self-grant trust — it now raises a clear `ValidationError` if the bank isn't approved yet, since points 1-2 mean this should no longer be reachable through normal use; if it is, the actual approval step was skipped and that should be surfaced, not papered over. See the "Billing" section of `enrollment.md`.

---

## `benefit_type`

A `Selection` whose choices come from `ems.student.benefit.benefit_type` (`_selection_benefit_type()`, translated labels) - the same keys, since an approved benefit document becomes an `ems.student.benefit` (`_apply_benefit`). Stored as varchar like any selection, so the keys already in the database stay valid. It used to be a plain `Char`, which made the review list and form show the internal key (`large_family_gen`).

The review list's Approve/Reject buttons are icon-only (label as tooltip): with the text as well, the two buttons don't fit their column.

## Portal page (`/my/documentacion`)

`portal_documentation()` passes the type, status and benefit-category labels to the template as dicts built from `fields_get()` (`doc_type_labels`, `doc_status_labels`, `benefit_category_labels`, next to the existing `benefit_types`). `fields_get()` returns selection labels translated into the visitor's language; reading `record._fields[...].selection` directly in QWeb returns the English source instead, which is how the page used to show "Pending review"/"Passport" to a Catalan family. The upload modals take their titles from `doc_type_labels` too. Covered by `TestPortalActions.test_documentation_page_translates_selection_labels`.

The upload modal of an identity document (DNI/NIE, passport, TIS) asks for its number, required and prefilled with the one on the student's profile (`identity_numbers`, built from `IDENTITY_PROFILE_FIELDS`). `portal_documentation_submit()` redirects with `error=missing_number` when it is empty and `error=invalid_dni` when a DNI/NIE fails `_ems_doc_number_error()`, without creating anything. The submission history shows the number in its Notes column.

## Views

| View | File | Notes |
|------|------|-------|
| List/Form/Search | `views/community/contact/student_document.xml` | `view_student_document_list/_form/_search` (the list has an optional *Document number* column; the form shows a PDF or image file in a *Document preview* section) — the **only** place Approve/Reject/Cancel/Reset are reachable: the list's ✓/✗ icons and the form's **Actions** dropdown (see [actions_dropdown.md](../shared/actions_dropdown.md)), all hidden on an unsaved document |
| Action | same file | `action_student_document`, `context: {'search_default_pending': 1}` |
| Menu | `views/academic_management/enrollment_configuration/menu.xml` | `menu_student_documents`, under *Academic Management* (not under the Educational Community / Students menu tree — easy to miss when looking for it there) |
| Embed | `views/community/contact/form.xml`, "Documentation" section of the Secretary tab | `document_ids` one2many, `delete="0"`, no review buttons. "Add a line" opens the document form in a dialog for the secretary's office and the academic administration; for everyone else the field is read only (`readonly="not can_add_documents"`, `res.partner.can_add_documents` = create access on `ems.student.document`), since Odoo doesn't drop an embedded list's "Add a line" by access rights |
