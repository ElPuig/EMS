# Google Workspace student integration

Automates the corporate Google Workspace account every student needs, created through
the Admin SDK Directory API; the resulting address is stored in `student_email`. Unlike
the staff sibling (below), creating the account never creates a `res.users`: a student's
only EMS user is his portal user, granted separately
([portal access wizard](portal_access_wizard.md)) and logged in with his personal email.
The corporate account can open that same portal user through "Sign in with Google", linked
lazily on the first sign-in (see [Portal sign-in with Google](#portal-sign-in-with-google)). Leaving the
centre unlinks it: a former student only signs in with the personal email.

Lives in `models/contacts/google_workspace_integration.py` (`ResPartnerGoogleWorkspace`,
`_inherit = 'res.partner'`), with shared helpers in
[`google.workspace.mixin`](../shared/google_workspace_mixin.md).
See [Google Workspace staff integration](../employees/google_workspace_staff.md) for the
teacher/ASP sibling — same shared mixin, same overall shape, different account population
and no EMS-user creation step.

## Flow

```mermaid
sequenceDiagram
    autonumber
    participant U as Secretary/Admin (or automatic)
    participant P as res.partner (student)
    participant Q as queue_job
    participant G as Google Directory API

    U->>P: create() / write() (contact_type='student')
    P->>P: _gw_enqueue_if_ready()
    alt missing IDALU / names / personal email
        Note over P: no chatter note posted (unlike staff) — GEDAC\nimport usually supplies this already
    else google_ws_manual_email (account created outside EMS)
        Note over P: never queued — the existing address is\nfilled in as student_email by hand or by the\nstudent data update wizard
    else ready
        P->>Q: _gw_enqueue_create(): with_delay(_gw_create_account, identity_key)
        Note over U,Q: the "Create Google account" button queues this same job (#582)
        Q->>P: SELECT ... FOR UPDATE NOWAIT (_gw_lock_for_creation)
        Q->>G: users().insert(primaryEmail=candidate, orgUnitPath=minor/adult OU,<br/>externalIds=IDALU, recoveryEmail, recoveryPhone)
        G-->>Q: 200 (409 → next candidate)
        Q->>P: student_email = chosen address
        Q->>P: _gw_deliver_credentials() (PDF into ems.student.document + welcome mail)
    end
```

### Email candidate strategy — `_gw_email_candidates`

Ordered, IDALU/birth-year-based (no separate "suggested login" field like staff's
`google_ws_login` — students have no equivalent field to seed one):

```
Juan Morote Puente, born 2006, IDALU 123456789
1. jmorote         initial(firstname) + surname1
2. jmorotep        + initial(surname2)
3. jmorotep06      base + last 2 digits of birth year
4. jmorotep89      base + last 2 digits of IDALU
5. jmorotep6789    base + last 4 digits of IDALU
```

Existence in Google is resolved by trying `users().insert()` and reacting to a `409`
conflict (try the next candidate) rather than a pre-check `users().get()` — a role scoped
to the students OU gets `403`, not `404`, for a non-existent user, so `get()` cannot
reliably tell "free" from "not authorized." `_gw_email_used_in_ems` additionally excludes
any candidate already claimed by another student record in EMS itself.

### Manual creation from the form

The **Create Google account** entry of the form's Actions dropdown calls `action_create_google_account()`, the public
entry point: it checks `can_create_google_account` (raising `AccessError` otherwise). A student
ready for an account then gets the same queued job as the automatic creation
(`_gw_enqueue_create()`, identity key `gw_create_account_<id>`), and the button answers with a
notification; otherwise it runs `_gw_create_account()` directly, which raises for missing data or
does nothing for an existing address. `_gw_create_account()` holds the whole creation flow above and
starts with a row lock. Why the button no longer creates directly, and why it is hidden while
`google_ws_creation_pending`, is explained on the staff side:
[One creation at a time (#582)](../employees/google_workspace_staff.md#one-creation-at-a-time-582).
The queued job runs as whoever pressed the button, so a tutor's or TAC member's creation keeps the
author they had. Every automatic path (the
queue job enqueued by `_gw_enqueue_if_ready()`, and the re-creation of a deleted account inside
`action_reactivate_google_account()`) calls `_gw_create_account()` directly, with no permission
check: those jobs run as whoever triggered them, which includes portal users (families
submitting an enrolment), so a check there would break them. Being private, `_gw_create_account()`
cannot be called over RPC; only the checked entry point can.

Who passes the check is the reset's audience (academic admin, TAC, the student's own tutor scope;
see [Password reset](#password-reset)) plus the secretary, who creates accounts while enrolling.
A tutor creates the account of one of their own students when the automatic creation did not
happen (typically, data was missing at enrolment and got completed later by someone whose write
does not re-trigger it, or the job failed), instead of having to ask the secretary's office
(issue #513).

## Minor / adult OU placement

The one piece of logic with **no staff equivalent** (staff branches on `employee_type`
instead): every account-touching action re-derives the target OU from `is_adult`
(`res.partner`'s own compute, from `birth_date`) at the moment it runs:

```python
ou = company.google_ws_ou_adult if self.is_adult else company.google_ws_ou_minor
```

`birth_date` is **deliberately not** in `_gw_missing_fields()` — the account must be
created as soon as the student is admitted (matriculation), even from GEDAC data that has
no birth date yet. Without it, `is_adult` is `False` and the student starts in the minors
OU. **`_gw_relocate_account`** is the catch-up step: triggered by
`contact.py`'s `write()` whenever `birth_date` changes (`_gw_enqueue_relocate`), it
re-derives the OU and `users().patch()`es it — a no-op on Google's side if the OU turns
out unchanged. Skips suspended accounts (they live in the suspended OU; reactivation
re-derives the correct one instead). There is no manual button for this — it is
queue-job-only, same as the staff doc notes for its own internal-only steps.

The same relocation runs when a student **turns 18** (issue #690): `is_adult` changes with
no write on the record, so this integration extends the coming-of-age hook
(`_ems_on_coming_of_age`, see [Students coming of age](coming_of_age.md)) to enqueue it; the
relocation's own guard skips students without an account or with a suspended one.

**Bug found and fixed in this pass (2026-07-28):** `_gw_relocate_account` called
`self._gw_get_service()` directly — a method that does not exist on this model (it lives
on the `google.workspace.mixin`, reached everywhere else via `self._gw()._gw_get_service()`).
This raised `AttributeError` on every real (non-dry-run) relocation, i.e. whenever a
student's birth date arrived after account creation and actually needed to move them out
of the minors OU. Masked in practice because dry-run mode returns before reaching that
line, and no test previously exercised the non-dry-run path. Fixed, with a regression test
(`test_relocate_uses_shared_gw_helper`) that forces `google_ws_dry_run = False` and mocks
`GoogleWorkspaceMixin._gw_get_service` directly — the dry-run-only testing habit inherited
from the staff suite cannot catch this class of bug, worth remembering for any future
method added to either integration.

## Who may act on an account

A button's `groups` only hides it, so the public methods re-check the caller and then run as
`sudo()` (`_gw_as_account_manager()`); EMS's own code and its queue jobs call the private ones,
since a job runs as whoever triggered it.

| Action | Who (besides the administrators) |
|---|---|
| `action_suspend_google_account` | secretary, TAC |
| `action_reactivate_google_account`, `action_delete_google_account` | secretary |
| Relocating to another OU, renaming, saving the IDALU | no button: EMS only |

## Renaming (`_gw_rename_account`)

Writing `name`, `firstname` or `lastname` on a student with a `student_email` enqueues
`_gw_rename_account()` (`_gw_enqueue_rename`, deduplicated by `identity_key`),
which copies `firstname`/`lastname` onto the Google user's `givenName`/`familyName` through
the mixin's `_gw_sync_account_name()` - the same helper the staff side uses, see
[its own section](../employees/google_workspace_staff.md#renaming-_gw_rename_account)
for the error handling. Suspended accounts are renamed too. The portal user needs nothing:
it shares the student's partner, so its name is already the student's.

## IDALU as the Employee ID (`_gw_sync_idalu`)

The IDALU is the Google account's **Employee ID**: an `externalIds` entry of type
`organization` (`_gw_idalu_external_ids()`), the field Google Admin shows and exports as
"Employee ID" and the one the centre's accounts created outside EMS already use. It is sent
on `users().insert()` and kept in sync afterwards: writing `student_id` on a student with a
`student_email` enqueues `_gw_sync_idalu()` (`_gw_enqueue_sync_idalu`,
deduplicated by `identity_key`), which patches it through the mixin's `_gw_patch_account()`
(the same helper as the rename: dry-run only logs, a 403/404 leaves a chatter note instead
of failing the job). Suspended accounts are synced too; deleted ones are skipped.

Accounts created by EMS before issue #609 carried the IDALU only in a custom attribute
(`customSchemas.IDALU.IDALU`), which nobody reads; their Employee ID was filled in once, by
hand, from a production dump on 2026-10-09 (there is no migration for it). The old
custom attribute is left as it is.

## Lifecycle

Archiving a student does **not** touch the Google account straight away. It opens a
two-stage grace period (issue #388) driven by two date fields on the partner and a daily
cron, so a student who leaves and comes back within the month never loses anything, and
nobody is deactivated without having been told first:

```mermaid
flowchart LR
    A[Archived / withdrawal / graduation] -->|warning email + chatter| B[google_ws_deactivation_date = today + 30]
    B -->|daily cron, date reached| C[Account suspended, moved to the suspended OU]
    C --> D[google_ws_deletion_date = today + 30]
    D -->|daily cron, date reached| E[Account deleted in Google]
    B -->|Postpone deactivation| B
    B -->|back as a student or applicant| F[Schedule cancelled, nothing ever changed in Google]
    C -->|unarchived| G[Reactivated]
    E -->|unarchived| H[Recreated from scratch]
```

| Student event | Google account |
|---|---|
| Admitted / data completed (ready) | created (queued), OU by current `is_adult` |
| `birth_date` arrives/changes | relocated to the OU matching the new `is_adult` (queued) |
| Turns 18 (coming-of-age cron) | relocated to the adults OU (queued) |
| Archived (applicants included) / withdrawal / graduation conversion | **nothing yet**: `google_ws_deactivation_date` set to today + `GW_DEACTIVATION_DELAY_DAYS`, warning email sent, chatter note posted |
| **Postpone deactivation** (secretary, administrator) | `google_ws_deactivation_date` moved to the date chosen in `ems.google_deactivation_postpone_wizard` (default: the scheduled date + `GW_DEACTIVATION_DELAY_DAYS`, always later), postponement email with the new dates, chatter note |
| Deactivation date reached (daily cron) | suspended, moved to the suspended OU (queued); `google_ws_deletion_date` set to today + `GW_DELETION_DELAY_DAYS` |
| Deletion date reached (daily cron) | **deleted** in Google (queued); `google_ws_deleted = True`, `student_email` kept for traceability |
| Back as a student or applicant before the deactivation date | schedule cancelled, cancellation email, chatter note; the account was never touched |
| Unarchived but still an ex-student | **nothing**: the schedule stays, and the cron suspends the account on that date even though the contact is active |
| Unarchived while suspended | reactivated (queued), deletion schedule cancelled, reactivation email |
| Unarchived after deletion | recreated from scratch (new credentials; the same address again if it is still free, the next candidate if Google still holds it) |
| Deleted (`unlink`) | suspended **synchronously**, before the record disappears (students, returning applicants and ex-students) |

An account of someone who has left is never kept for good: the only way to keep it is to
postpone the deactivation, as often as needed (issue #1013). That is what lets the cron treat
any account of someone who has left with nothing scheduled as forgotten (below).

`google_ws_deactivation_date` and `google_ws_deletion_date` are read only on the form, and
`create()`/`write()` refuse to change them for anything but EMS's own code (`sudo`) and the
contact merge, which carries them over with the user's rights (`server_flag`, key
`ems_gw_dates`): by RPC they cannot be moved or cleared either.

The delays are fixed constants in `models/shared/google_workspace_mixin.py`
(`GW_DEACTIVATION_DELAY_DAYS`, `GW_DELETION_DELAY_DAYS`, both 30) rather than company
settings: the centre's policy is the one written in the issue, and a per-centre knob would
only add a way to get it wrong.

### The daily cron

`ems.ir_cron_gw_student_lifecycle` (`data/main/ir_cron_google_workspace.csv`) runs
`res.partner._gw_cron_process_lifecycle()` once a day. It does no Google API call itself:
it only finds the partners whose scheduled date has arrived and enqueues the existing
`_gw_suspend_account` / `_gw_delete_account` jobs, so a slow or failing
Directory API call never blocks the cron.

Every search is restricted to `_gw_gone_domain()`, the contacts no longer at the centre: the
archived ones, plus the ex-students (`alumni`, `withdrawal`, `expelled`) still active, except
a graduate the course transition keeps active for an open Erasmus+ mobility (issue #687,
`_ems_erasmus_open_mobility_partners()`). Searches use `active_test=False`.

```python
gone = ['|', ('active', '=', False),
        '&', ('contact_type', 'in', EX_STUDENT_TYPES), ('id', 'not in', erasmus_kept)]
# safety net (issue #1013): an account of someone who has left with nothing scheduled
gone + [('student_email', '!=', False), ('google_ws_suspended', '=', False),
        ('google_ws_deleted', '=', False), ('google_ws_deactivation_date', '=', False)]
# suspension due: deactivation date arrived
gone + [('google_ws_deactivation_date', '<=', today), ('google_ws_suspended', '=', False),
        ('student_email', '!=', False)]
# deletion due: already suspended, deletion date arrived, not deleted yet
gone + [('google_ws_deletion_date', '<=', today), ('google_ws_suspended', '=', True),
        ('google_ws_deleted', '=', False)]
```

The safety net calls `_gw_schedule_deactivation()` on what it finds: the usual grace period
and warning email, as if the contact had just left. It catches whatever path left an account
alive without a date (before #1013, a contact reactivated without coming back, such as the
ex-students the `18.0.0.49.3` portal migration brought back; an applicant archived by hand,
which `_gw_schedule_deactivation()` used to skip). Its cost is one indexed search a day over
the contacts with a corporate email; it normally finds nothing.

### Deletion is irreversible, and only for new departures

`action_delete_google_account()` calls `users().delete()` on the Directory API: the mailbox
and Drive content are gone. Three guards keep it narrow:

- It only ever runs from a `google_ws_deletion_date` that `action_suspend_google_account()`
  itself set — i.e. an account that went through the full warned-and-suspended path.
- Students already suspended before this feature existed have no
  `google_ws_deletion_date`, and the migration deliberately does **not** backfill one: they
  stay suspended forever, exactly as they are today. Only departures from now on get a
  deletion date.
- `google_ws_deleted` makes it idempotent, and `student_email` is deliberately **kept** on
  the record after deletion, so the address is still seen as taken by
  `_gw_email_used_in_ems()` and never handed to a different student.

### `unlink()` keeps suspending synchronously

The `unlink()` override still suspends immediately instead of scheduling, and deliberately
so: a hard delete leaves no record to hold `google_ws_deactivation_date`, so there would be
nothing for the cron to find. A hard delete is also not the archive/withdrawal path the
grace period is about — it is an administrative removal of the record itself. Runs
`action_suspend_google_account()` synchronously (not queued) since the partner — and its
`student_email` — will not exist once `unlink()` returns; a failure is logged, not raised,
so it never blocks the actual deletion.

### The emails

Every Google account email (welcome, password reset, deactivation warning, deactivation
cancelled, reactivated) is a `mail.template` with `email_layout_xmlid =
ems.mail_layout_google` (`views/shared/mail_layout/card.xml`, issue #728; every other EMS email uses
the same card since issue #775, see [EMS email layout](../shared/mail_layout.md)): Odoo renders the
template's own body and wraps it in the shared card layout, which takes the area label, the
"Open my email" button and the footer, and reads its colours from the company's email colours
(`email_primary_color`, `email_secondary_color`; Settings > General > Emails). Each template's
body only holds its badge, title, greeting and the card with the account's data. The
lifecycle ones go through `_gw_send_lifecycle_warning()` to the addresses
`_gw_lifecycle_recipients()` returns (personal and corporate):

| Template | Sent when |
|---|---|
| `mail_template_google_welcome` | the account is created (`_gw_deliver_credentials()`, personal address only) |
| `mail_template_google_password_reset_student` | the password is reset (`_gw_deliver_credentials(reset=True)`, personal address only) |
| `mail_template_google_deactivation_student` | the deactivation is scheduled (below) |
| `mail_template_google_deactivation_cancelled_student` | a pending deactivation is called off because the student comes back as a student or applicant (`_gw_cancel_scheduled_deactivation()`); sent before the date is cleared, since it shows it struck through |
| `mail_template_google_deactivation_postponed_student` | the deactivation is postponed (`_gw_postpone_deactivation()`): the previous date struck through, the new one and the new deletion date (`gw_previous_date`, `gw_deletion_date` in the context) |
| `mail_template_google_reactivated_student` | a **suspended** account is reactivated (`_gw_notify_reactivated()`); an unarchive within the grace period also runs the reactivation, but the account was never touched and already got the cancellation, so nothing is sent |

Suspension and deletion send nothing: the warning already gave both dates, and once
suspended the corporate mailbox can't be read.

#### The warning

`ems.mail_template_google_deactivation_student`
(`data/main/mail.template-google_lifecycle.csv`) is sent once, when the schedule is
created, to **both** the personal address (`email`) and the corporate one
(`student_email`): the corporate mailbox is still alive during the grace period, and it is
the one the student actually reads day to day. It states both dates — deactivation and
deletion — as the issue requires. A student with neither address gets the chatter note
only.

## `google_ws_state`

Same single-source-of-truth pattern as the staff side, with 4 states (no `pending_user`,
which exists only because staff has a separate EMS-user step):

```mermaid
stateDiagram-v2
    [*] --> none: not a student, or no student_email
    [*] --> manual_pending: google_ws_manual_email, no student_email
    none --> active: account created
    manual_pending --> active: existing address filled in as student_email
    active --> suspended: action_suspend_google_account()
    suspended --> active: action_reactivate_google_account()
```

| `google_ws_state` | Actions dropdown entry shown (`views/community/contact/form.xml`) | Meaning |
|---|---|---|
| `none` | Create Google account (also needs `can_create_google_account`; hidden while `google_ws_creation_pending`) | Not a student, or no corporate email yet |
| `manual_pending` | none | The account was created outside EMS (`google_ws_manual_email`): EMS never creates one (`_gw_ready()` and `_gw_create_account()` both stop on the flag), its address is waiting to be filled in |
| `active` | Suspend Google account, Reset Google password (the latter also needs `can_reset_google_password`) | Fully set up |
| `suspended` | Reactivate Google account | `google_ws_suspended = True` |

The same one-off migration as the staff side (`migrations/18.0.0.22.0/post-migrate.py`,
`_backfill_google_ws_suspended`) backfills `google_ws_suspended = True` for students
already archived/withdrawn before the field existed.

## Password reset

`action_reset_google_password()` (Actions dropdown entry **Reset Google password**, only while
`google_ws_state == 'active'`, behind a `confirm`) gives an existing account a new password:

```mermaid
sequenceDiagram
    participant U as Academic admin / TAC / the student's tutor scope
    participant P as res.partner
    participant G as Directory API
    U->>P: action_reset_google_password()
    P->>P: permission check, active account, integration enabled
    P->>G: users().patch(password, changePasswordAtNextLogin=True)
    Note over P,G: skipped in dry-run; an HttpError becomes a UserError<br/>naming the "Reset password" admin-role privilege
    P->>P: sudo: previous google_credentials documents -> cancelled
    P->>P: _gw_deliver_credentials(reset=True) (new PDF + password reset email)
    P->>P: sudo: chatter note, authored by the user
```

The Google call happens first, so a refusal leaves the previous PDF untouched. The service
account's custom admin role needs Google's **Reset password** privilege on the student OUs,
which is separate from **Update**. The chatter note shares its PDF/email wording with the
creation note through `_gw_delivery_note()`.

A tutor resets the password of their own students (issue #490): they already hand those
students their credentials, so making them go through TAC for a forgotten password added a
detour and no protection. The right is per record, not per role: `action_reset_google_password()`
accepts the acting user when `ems.base.user_acts_as_tutor(partner.tutor_id)` is true, which is
where the hierarchy escalation comes from for free — `hr.employee.tutor_scope_user_ids` (issue
#483) already resolves a tutor to themselves, every chief above them along `parent_id` holding
`ems.group_department_chief` (Department/Seminar Chief, and Head of Studies/Deputy, which imply
it) and the Director of their company. A chief of a *different* branch gets nothing, which is the
whole point: the button must not follow flat group membership. A student whose group has no tutor
(`tutor_id` empty) stays with academic admin and TAC only.

Since `rule_contact_teacher` lets any teacher read every student, the button's `groups=` alone
would show it on students the user cannot actually reset. `res.partner.can_reset_google_password`
(computed, `compute_sudo=True`, not stored) answers the same question the method enforces, and the
button's `invisible` reads it; the method still repeats the check, since a view attribute only
hides. `can_create_google_account` is computed by the same method and does the same for the
**Create Google account** button (issue #513). It is never true on a contact who is not a
`student` (a provider, a family member, a collaborating company, issue #988): the corporate account
is for students only, so neither the button nor a direct call is accepted there.

The secretary is deliberately left out of the reset: it takes part in account *creation* only
as a step of enrolling a student. The TAC team reads students only (`rule_contact_teacher`), which is
why every write in the flow goes through `sudo()`. The same applies to the create and suspend
buttons, which the TAC team also has: their chatter notes are posted with `sudo()` (posting on a
partner needs write access), still authored by the real user.

## Access control

`rule_contact_teacher` (`security/rules/contacts.xml`) gives `ems.group_teacher` **read
access to every `res.partner`, unrestricted** (`domain_force = []`). Anything about the
Google account that appears on the student form is therefore visible to any teacher unless
it carries its own `groups`, which is why the grace-period banners, the optional list
columns and the search filters all repeat the same groups as the buttons they belong to:
whoever cannot act on the account has no business reading its schedule either. Regression
tests: `test_schedule_is_hidden_from_teachers` / `test_schedule_is_visible_to_the_secretary`
/ `test_search_filters_are_hidden_from_teachers`, which assert on the arch actually
returned by `get_view()` per user.

This is a view-level restriction, not a field-level one: the fields themselves carry no
`groups=`, so they stay readable over RPC by anyone who can read the partner. That was a
deliberate call (the data is an administrative date, not personal data about the student);
tightening it would mean putting `groups=` on the field definitions and re-checking every
write path.

| Action | Who |
|---|---|
| Create Google account (button, plus the same check inside `action_create_google_account()`) | `ems.group_secretary`, `ems.group_academic_admin`, `ems.group_tac`, and the student's own tutor scope (`can_create_google_account`, issue #513), on students only (issue #988) |
| Suspend (Actions dropdown entry) | `ems.group_secretary`, `ems.group_academic_admin`, `ems.group_tac` |
| Reactivate/delete/cancel (Actions dropdown entries) | `ems.group_secretary`, `ems.group_academic_admin` |
| Reset Google password (button, plus the same check inside the method) | `ems.group_academic_admin`, `ems.group_tac`, and the student's own tutor scope (`can_reset_google_password` / `user_acts_as_tutor`, issue #490) |
| Reading the credentials PDFs (Secretary tab's Documentation section, bulk download) | see [student_document.md](student_document.md#access-control): tutors their own students' (every chief above a tutor, that tutor's students), TAC everyone's |
| Grace-period banners, optional list columns, search filters | same as above |
| `_gw_deliver_credentials`'s document/email creation | `sudo()` inside the flow (queue jobs run as the job's own user, not necessarily one with `ems.student.document`/mail rights) |

## Portal sign-in with Google

A student's portal user has his **personal** email as login: it exists before the corporate
account does (applicants, first-year students). When that email is also a family member's,
the login with it is the family's, and the student's portal user has the **corporate** email as
login instead, created once the Google account exists (issue #833, see "A student sharing the
main email with the family" in the [portal access wizard](portal_access_wizard.md)): the
account creation grants that waiting access (`_ems_grant_portal_with_corporate_email`). Either
way he can also open that same user with his
corporate account through the login page's "Log in with Google" button (the
`auth_oauth.provider_google` provider staff already use). One user, two ways in: `auth_oauth`
keeps password login working on a user that also has `oauth_uid` set.

The link is made **lazily**, on the student's first Google sign-in, so there is no backfill,
no Directory API call and nothing to do when a portal user is granted
(`models/contacts/portal_google_signin.py`):

```mermaid
flowchart TD
    A["Google sign-in\n(res.users._auth_oauth_signin)"] --> B{"oauth_uid already\nlinked to a user?"}
    B -- yes --> OK["log in as that user\n(native auth_oauth)"]
    B -- no --> C{"Google provider, email_verified,\nemail in company.google_ws_domain?"}
    C -- no --> D["AccessDenied\n(no signup)"]
    C -- yes --> E{"exactly one active portal user\n(share) whose partner.student_email\n= that email?"}
    E -- no --> D
    E -- yes --> F{"Google id free?\n(res.users._ems_link_google_signin)"}
    F -- no --> D
    F -- yes --> G["write oauth_provider_id, oauth_uid,\noauth_access_token"] --> OK2["log in; the login\nis not changed"]
```

- The email Google returns is trusted **only** when verified and inside the centre's own
  Workspace domain (which the centre controls). Internal users are never matched: staff are
  linked when their account is created (`hr.employee._ems_create_user`).
- `res.users._ems_link_google_signin(google_id)` (`models/shared/google_signin.py`) is the
  single linking helper shared with the staff flow.
- **A changed `student_email` unlinks Google sign-in** from the student's portal users
  (`res.partner.write()` in the same file): the stored `oauth_uid` points at the old Google
  account. The next sign-in with the new address links again. A student whose login is the
  corporate email (shared main email) gets the new one as login too. A deleted account needs
  nothing: Google never reuses an account id, and a suspended or deleted account cannot sign
  in anyway, while the personal-email login keeps working.
- A minor's own portal user signs in the same way. What he can do once inside is decided by
  the portal itself (view-only, see [portal access wizard](portal_access_wizard.md)).
- Prerequisite outside the code: the Google Cloud OAuth client must accept accounts from the
  students' organizational units (an "Internal" consent screen on the same Workspace does).

## Required fields

| Step | Required data |
|---|---|
| Google account creation | `firstname`, `lastname`, `student_id` (IDALU), `email` (personal, used for recovery + credential delivery) — `birth_date` deliberately **not** required, see above |

## Personal email can never be a corporate one (#514)

The personal email is where credentials are delivered and the account's recovery address, so
a corporate address there is useless (the student can't read it before the account exists, and
loses it when the account is suspended). Enforced by the ORM, not the view, so every write path
is covered (form, portal wizard, merge, imports):

```mermaid
flowchart TD
    W["write/create with email<br/>(res.partner) or private_email<br/>(hr.employee)"] --> T{"partner: contact_type in<br/>PERSONAL_EMAIL_CONTACT_TYPES?<br/>(employee: always)"}
    T -- no --> OK[saved]
    T -- yes --> C{"company._ems_is_corporate_email()"}
    C -- "no domain configured /<br/>ems.environment_type = 'dev' /<br/>other domain" --> OK
    C -- "domain or subdomain of<br/>google_ws_domain" --> E[ValidationError]
```

| Piece | Where | Notes |
|---|---|---|
| `_ems_is_corporate_email(email)` | `res.company` (`models/settings/company.py`) | Normalizes the address; matches `google_ws_domain` itself or any subdomain, case-insensitively. Always `False` without a domain, and on a **development** database (`ems.environment_type = 'dev'`): `devel.sh` rewrites every stored address onto that same domain. A database with no value declared (e.g. CI) **is** checked. |
| `_ems_check_personal_email(email)` | `res.company` | Raises the `ValidationError`; shared by both constraints below. |
| `_check_email_not_corporate` | `res.partner` (`models/contacts/contact.py`) | `@api.constrains('email')` only, for `PERSONAL_EMAIL_CONTACT_TYPES` (`student`, `family`, `applicant`, `alumni`, `withdrawal`, `expelled`). Staff work contacts (no `contact_type`) are excluded: their email *is* the corporate account. Deliberately not triggered by `contact_type`, so a legacy corporate value never blocks a type change (enrollment, graduation...). |
| `_check_private_email_not_corporate` | `hr.employee` (`models/employees/employee.py`) | `@api.constrains('private_email')`, also reached from "My Profile" (`private_email` is self-writeable on `res.users`). `work_email` is untouched. |
| `_ems_drop_corporate_email(email, name, warnings)` | `res.company` | Import helper: returns `False` and appends a warning instead of letting the constraint fail the whole row. Used by the Esfera import (student and tutor/family emails), the CSV update wizard (the `email` key is dropped, the current value kept) and the GEDAC applicant import, each rendering a "Warnings" block in its result. |

Existing records aren't migrated: the check only runs when the field is written again.

## Tests

`tests/test_portal_google_signin.py` (`TestPortalGoogleSignin`) covers the portal sign-in:
the first sign-in links, later ones go through the link, password login still works, and
every refusal (foreign domain, unverified email, other provider, no matching student,
internal user, Google id taken), plus the unlink on a changed `student_email`.

`tests/test_personal_email_not_corporate.py` covers the rule above (helper, both constraints,
dev/undeclared environment, legacy value vs. type change, "My Profile"); the three import
wizards' own test files cover the drop-with-warning path, and
`TestContactTour.test_student_personal_email_not_corporate_tour` the validation dialog on the
student form (secretary). Tests call `enforce_corporate_email_policy()` (`tests/common.py`),
since this dev box is declared `'dev'`.

`tests/test_student_google_workspace.py` also covers #582: the button queues the same job instead
of creating, `google_ws_creation_pending` per job state, and `_gw_create_account()` stopping before
any Google call when the row lock fails. The role tests press the button with
`queue_job__no_delay`, so the queued job runs at once as that user.

`tests/test_student_google_workspace.py` (`TestStudentGoogleWorkspace`) — readiness,
email-candidate strategy, creation (dry-run, both OUs, idempotence, missing-data
`UserError`), suspend/reactivate (dry-run, idempotence), relocate (dry-run, the
suspended-account skip, and the non-dry-run regression test for the bug above), the rename
sync (#542: which writes enqueue it, the Directory API payload), and
`unlink()`. `google_ws_state` for all 3 states and the `google_ws_suspended` migration
backfill are already covered by `tests/test_exit_management.py` (not duplicated here — see
that file's `test_gw_*`/`test_migration_backfills_suspended_for_alumni_and_withdrawal`).
`tests/test_student_google_workspace.py` also carries
`TestStudentGoogleWorkspaceLifecycle` for the grace period (#388): scheduling on archive,
the warning email, cancelling only when the student comes back, postponing (the wizard's
default and later-date check, the email, who may do it), the deletion schedule set by the suspension and cancelled
by the reactivation, `action_delete_google_account` (dry-run, the real `users().delete()`
call, idempotence, the not-suspended guard, the address staying reserved), recreation
after deletion, both cron stages and the safety net (archived and active ex-students, never an
Erasmus+ graduate or someone still at the centre) - including the check that a student suspended before
this feature existed, with no `google_ws_deletion_date`, is never deleted - and the
coming-of-age hook enqueueing the relocation. The cron tests patch the enqueueing helpers,
not the jobs, since the development data the test shards clone may have real students
falling due that day.

`tests/test_student_google_workspace_tour.py` (`TestStudentGoogleWorkspaceTour`) renders
the two banners and their buttons in a real browser: they are driven by the date fields
rather than by `google_ws_state`, so no state test covers them. It relies on
`ems.action_student_kanban` running with `active_test` disabled, which is what keeps
archived students reachable from their own menu.
