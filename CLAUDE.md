# EMS — Educational Management System

An open-source Odoo v18 module for managing an educational centre. Developed by teachers at Institut Puig Castellar (Santa Coloma de Gramenet, Barcelona) as part of the Quality and Continuous Improvement Project (Q&CIP).

## Tech stack

- **Backend:** Odoo v18, Python 3
- **Frontend:** OWL (Odoo Web Library), XML views, JavaScript
- **Database:** PostgreSQL — database name is `ems`
- **Official reference:** https://www.odoo.com/documentation/18.0/ (always consult before making technical decisions)

## This environment is development, not production

The `ems` PostgreSQL database on this box — the one `psql -d ems`, `./upgrade.sh` and
`./test.sh` all operate on — is a **development/sandbox database. It is not production**,
regardless of how plausible its data looks (real-looking student names, hundreds of rows,
counts that seem too specific to be fake). There is no direct access to the real production
database from this environment.

**How to apply:** never phrase a finding from a local `psql -d ems` query as a fact about
"production" — phrase it as a fact about this dev database (e.g. "0 rows in this dev DB",
not "0 rows in production"). If a finding needs confirming against real production data
before it can inform a decision (an incident report, a data-quality question, an urgency
call), **ask the developer** — either for the specific query results run directly against
prod, or for an unimported backup dump left somewhere readable, which can be restored into a
**new, separate** database (the `odoo` OS/Postgres role has `CREATEDB`; use
`sudo -u odoo createdb <name>` + `pg_restore`/`psql -d <name>`, mirroring the
`sudo -u odoo psql ...` pattern `upgrade.sh` already uses for privileged writes) — never
restore over the existing `ems` dev database, which the running Odoo instance and the test
suite both depend on staying intact. See `feedback_dont_conflate_sandbox_with_prod` in
memory for the incident this rule comes from, and a second, broader one from 2026-07-30
where dev-DB findings were repeatedly mislabeled "production" across an entire session
before being caught.

**Check a dump's integrity before attempting any restore (2026-09-24).** A dump handed over
by the developer can be truncated (e.g. an interrupted copy), and `pg_restore -l` is not
proof otherwise: it only reads the table of contents at the start of the file, so a truncated
custom-format dump still lists every table. Before `createdb`/`pg_restore`, read the whole
archive once: `sudo -u odoo pg_restore -f /dev/null <file>` for custom format (must exit 0
with no "could not read from input file" error), `gzip -t`/`unzip -t` for compressed ones, and
confirm the file size is stable and in line with previous dumps. If the check fails, stop and
tell the developer: don't restore a partial copy. A truncated restore can look usable (some
tables present) while missing others entirely, as happened that day: a dump ~35% smaller than
its predecessors restored `ems_planning` but left `ir_module_module` empty.

**Lock a restored production copy away from the Odoo service, right after `pg_restore` and
before anything else (2026-10-06).** Without `db_name`/`dbfilter` in `odoo.conf`, the running
Odoo service serves **every** database on the box: on its next restart (any `./test.sh` or
`./upgrade.sh`), the queue_job runner (`get_db_names()` → `list_dbs()`) attaches to the copy and
runs every job still pending in production when the dump was taken, and the cron threads then
process its registry too. A production copy still has production's active `ir.mail_server`s
(`devel.sh` only ever neutralizes the `ems` database it runs on), so those jobs send real email:
on 2026-10-06 a copy restored to investigate issue #588 sent **412 real attendance
notifications** to students and families (duplicates of production's own) within six minutes of
the next test run restarting the service. **How to apply:** immediately after restoring, run
`sudo -u postgres psql -c "REVOKE CONNECT ON DATABASE <db> FROM PUBLIC, odoo;"`, and query the
copy only as `sudo -u postgres psql -d <db>` (a superuser still connects; the service can't).
Never open it with `odoo shell`/`-d <db>`, and drop it as soon as the investigation ends.

## Development vs. production environment declaration (2026-08-10)

Any EMS installation — this box included — declares whether it's a development/testing
environment or a real production one via a single `ir.config_parameter`:
**`ems.environment_type`**, value `'dev'` or `'production'`. Three scripts set it, so every
install ends up with it declared regardless of which path it took:

- **`install.sh`** (the one step every installation goes through, with no alternative) asks
  interactively — or accepts it as a first CLI argument (`prod`/`dev`) for non-interactive
  runs — right after the initial `-i ems` install succeeds.
- **`devel.sh`** always forces it to `'dev'` as its last step (in case `install.sh`'s original
  answer was wrong, or a box's role changed).
- **`deploy.sh`** (this repo's own production deploy pipeline, run by the self-hosted GitHub
  Actions runner) always forces it to `'production'` on every deploy, for the same reason.

`res.company._register_hook()` (`models/settings/company.py`) logs a `WARNING` once per server
start if the parameter is missing entirely — skipped automatically during any automated test run
(`config['test_enable']`), so a throwaway CI/`test.sh` database never triggers it; this can never
fire in this repo's own production either, since `deploy.sh` always sets it. The only way to see
it is a database that genuinely never went through any of the three scripts above (e.g. an
existing installation that predates this mechanism, or a hand-rolled restore that skipped
`install.sh` entirely).

**Why this exists, and how to apply it (the incident this is a direct response to):** a
colleague (Juan) asked a different Claude session to prepare a real production backup for
restoring on his own dev box. That session had no way to know `devel.sh` (below) already
neutralizes the real-recipient email risk, so — lacking that context — it recommended disabling
the configured outgoing mail servers (`ir.mail_server`) as a safety measure instead. That's
unnecessary once `devel.sh` has actually run (see below), and actively counter-productive: it
removes the ability to verify a real email delivery reaches the developer's own inbox during
interactive testing, without adding any protection `devel.sh`'s own address-rewriting doesn't
already provide.

**How a future Claude session (yours, or a colleague's) should actually apply this — don't rely
on spotting the log warning:** a log line only helps whoever is watching that specific log at
that specific moment; if a colleague restores a database in their own session, you have no
visibility into their terminal or their Odoo log. This is a **one-off check, not a standing
habit** — there is no need to re-check on every message or every tool call within the same
session once it's been done. The whole point of this entire mechanism is to stop a real email
ever reaching a real production address, so the actual trigger to check is narrower and more
concrete than "any real data": **does whatever is about to be tested or touched have anything to
do with outgoing email** — sending a notification, a reminder, a Google account credential email,
a schedule-import confirmation, anything that could plausibly call `mail.mail.send()`/
`message_post()`/similar. If it doesn't touch outgoing email at all, this never needs checking,
regardless of how real or sensitive the underlying data otherwise looks. It's also worth checking
before considering a mail-server-disabling "safety" step for the same reason. Outside those
moments, most work on this repo (writing/reviewing code, running the automated test suite) never
needs this check at all. When one of those moments comes up, check directly instead of guessing
or relying on having seen a warning:
```
sudo -u odoo psql -d ems -c "SELECT value FROM ir_config_parameter WHERE key='ems.environment_type';"
```
If it's `'dev'`, `devel.sh` has already run and neutralized the real-email risk (see below) — no
further action needed, and disabling mail servers would only get in the way. If it's empty on a
database that clearly has real-looking data (the same smell described in the section above), stop
and ask the developer whether `devel.sh` needs to run before continuing.

### `devel.sh`: what it actually does, and why disabling mail servers on top is unnecessary

`devel.sh` (interactive, or with `./devel.sh <google_account> [domain]`) is the script that turns a
freshly-restored real backup into a safe local dev environment. It is the only way to a development
database, in two steps:

```
scripts/restore_backup.sh <backup> --db ems --replace   # only restores
./devel.sh <google_account> [domain]                    # development machine, data anonymised
```

`restore_backup.sh` changes no data; on a development machine (`ems_server_role = dev`) it keeps the
database locked away from the Odoo service until `devel.sh` has run, and leaves out a `.zip`'s
attachments. `devel.sh` first **anonymises the personal data** (`scripts/dev/anonymize.sh`: it
collects the original values, runs `anonymize.sql` and searches the whole database for them,
stopping with the service down if one is left):
- It asks to write `ANONIMIZAR`, and never runs where `odoo.conf` says `ems_server_role =
  production` (written by `install.sh` when the answer is `prod`, and by `deploy.sh`).
- Once per restored backup (`ems.anonymised` system parameter); a second run skips it.
- `--keep-real-data` skips it, only to investigate an incident that needs the real data;
  `--allow-leaks` goes on when the check finds a value left.
- Logins are kept only for administrators and every password becomes `ems-dev`
  (`EMS_DEV_PASSWORD`). Attachments, messages and the credentials of the integrations and of the
  incoming mail server are removed. The outgoing mail servers are kept, so a real delivery to the
  developer's inbox can be tried out.
- A new model with free text about people, or a column holding their data, goes into
  `anonymize.sql`: the check only finds names, documents, IBANs, emails and phones, and only those
  present in the backup used.

It then upgrades the database (`upgrade.sh`). Among other things (enabling the debugger, cancelling stuck queue jobs, pointing `report.url` - the address wkhtmltopdf loads a PDF's stylesheets and logo from - at this box's own Odoo port, since the restored production value, `http://127.0.0.1`, is the reverse proxy that only exists in production and left every PDF unstyled; forcing the Google Workspace integration into dry-run, `res.company.google_ws_dry_run`, so a restored production service account can never create, rename or suspend a real account in the centre's Google Workspace), it rewrites **every** stored email
address (`res_partner.email`/`email_normalized`/`student_email`, plus the dependent
`hr_employee.work_email`) to `<google_account>+<original_email, '@' encoded as '_at_'>@<domain>`
— e.g. `kandilhamza@gmail.com` becomes `porrino.fernando+kandilhamza_at_gmail.com@elpuig.xeill.net`.
`<domain>` always gets overwritten (never kept from the original address, regardless of what it
was) — defaults to `res.company.google_ws_domain` (the same setting the Google Workspace
integration itself uses), offered as the default for the interactive prompt and also acceptable
as a second CLI argument. Overwriting the domain, rather than keeping the original one, is what
actually guarantees delivery to a domain the developer provably controls — keeping a family's
own `gmail.com`/`hotmail.com`/etc. domain would only "accidentally" reach the developer if their
own account happens to exist on that exact same external domain too, which isn't something to
rely on.

Given this, once `devel.sh` has run (check the `ems.environment_type` parameter above, don't
guess), **no real person can ever receive an email from this environment** — every stored address
already points at the developer's own inbox. Disabling `ir.mail_server` on top would not close
any remaining gap; it would only prevent verifying that a real email genuinely gets delivered and
correctly formatted during manual/interactive testing, which is precisely the scenario `devel.sh`
is designed to make safe to do. The **only** place a mail-server-level (transport) safety net is
actually needed is **automated tests**, a different mechanism for a different scenario — see
"Email safety in tests" below, which mocks `IrMailServer.send_email` directly, since a test run
never goes through `devel.sh`'s database rewrite at all.

**The machine itself is guarded too, since 2026-10-06 (issue #590).** The address rewrite only
protects the `ems` database `devel.sh` ran on; a production dump restored into any other database
on the box kept production's mail servers and pending jobs, and sent 412 real notifications (see
"Lock a restored production copy" above). `devel.sh` now also pins the Odoo service to `ems`
(`db_name`/`dbfilter` in `odoo.conf`) and declares the machine with `ems_server_role = dev`; on
such a machine EMS refuses every email unless the database went through `devel.sh` and every
recipient is the developer's redirect account (or one of its `+` aliases) or in the
`ems.dev_mail_allowlist` parameter (`ems@elpuig.xeill.net` by default, for the staff
newsletter). A refused email ends in "Delivery failed" with the reason. Details:
`docs/en/developers/shared/dev_mail_guard.md`. If a send you expected fails on a dev machine with
"Email blocked", that's the guard: add the address to the allowlist only if the developer says so.
OdooBot's emails (daily summaries, automatic notices) are cancelled on such a machine unless the
system parameter `ems.dev_mail_odoobot` is `True` (issue #752): set it to test one of them.

## Naming roles: never "chiefs"/"heads"/"jefes" on its own (developer, 2026-10-14)

Always name the exact role, in chat, plans, docs, code comments and changelog alike. A bare
"chiefs", "heads" or "jefes" mixes up two different levels of the hierarchy and has already caused
misunderstandings (*"Es importante que distingas SIEMPRE entre jefes de departamento y jefes de
estudio"*):
- **Department level:** Department Chief (jefe de departamento) and Seminar Chief (jefe de
  seminario), both `ems.group_department_chief`; the employee's `parent_id`.
- **Studies/management level:** Head of Studies (jefe de estudios, **JE**) and Deputy Head of
  Studies (jefe de estudios adjunto, **JEA**), both `ems.group_head_of_studies`; the Director
  (directora/director) above them; the Secretary where it acts as an Area Manager.

When the code itself uses a generic word (e.g. `hr.leave`'s "Head" = whoever approves the absence,
the employee's Area Manager: JE, JEA or Secretary; its "chiefs" = Department/Seminar Chief), say
which concrete roles it means instead of repeating the generic word.

## Module structure

```
models/
├── attendance/       # Attendance tracking and sessions
├── communications/   # Internal communications
├── contacts/         # Students, groups, enrolments, portal access
├── curriculum/       # Level → Study → Subject → Content hierarchy
├── documentation/    # Minutes and records
├── employees/        # Teachers, roles, working schedules
├── enrollment/       # Enrolment process, templates, payments
├── erasmus/          # Erasmus+ calls and applications
├── facilities/       # Spaces and space types
├── grades/           # Grade outcomes
├── limesurvey/       # LimeSurvey integration
├── planning/         # Planning and outcomes
├── settings/         # Company, course, and general settings
└── shared/           # Base mixins and utilities

views/                # XML views — organised by menu location, NOT by model/domain area (see below)
static/
├── src/              # Production assets (backend, frontend, scss)
└── tests/            # Test-only assets
    └── tours/        # Browser tour JS files (web.assets_tests)
tests/                # Python test cases
docs/                 # Trilingual user and developer documentation
```

**`views/`'s top-level folders mirror the app's own menu structure, not `models/`'s domain
folders — the two use genuinely different organizing principles, and a model's own `models/`
folder name is not a reliable guide to where its views belong.** Each top-level `views/` folder
corresponds to one root app menu as it actually appears in the running backend: `community/` ↔
"Educational Community" (`menu_community`), `academic_management/` ↔ "Academic management"
(`menu_ems_academic_management`), `planning_grading/` ↔ "Planning and Grading" (`menu_planning`),
`attendance/` ↔ "Student's Attendances" (`menu_attendance`), `communications/` ↔ "Communications"
(`menu_communications`), `coexistence/` ↔ "Coexistence" (`menu_coexistence`), `minutes_agreements/` ↔ "Meetings" (`menu_minutes`), `quality/` ↔ "Quality" (`menu_quality`). A handful of
folders don't map to one of EMS's own root app menus, for a different, legitimate reason each:
`settings/` (inherits of the native Settings screens — `res.config.settings`, `base.view_users_form`
— reached from Odoo's own Settings app, not any EMS menu), `portal/` (QWeb website/portal
templates, no backend menu at all), `sales/`, `accounting/` (inherits of native Odoo app screens —
Sales' product form, Accounting's `account.menu_finance` — for the same reason as `settings/`),
`shared/` (cross-model widgets with no menu of their own).

**Before creating or moving a view file, trace its `<menuitem>`'s `parent=` chain up to its root**
(or, for a file with no menuitem of its own — e.g. an inherited form reached only via another
action, like "My Profile" — find which existing view for the same target model *does* define the
menu, and follow that one's chain instead) rather than assuming the matching `models/<area>/`
folder name is also the right `views/` folder. This is exactly how `views/employees/` (a folder
that existed only because `models/employees/` does — no root app menu named "Employees" exists at
all) was found and fixed 2026-09-01: every menu item defined inside it actually resolved up to
`menu_community`, so both its contents (`non_teaching_type/`, `user_profile_form.xml`) moved to
`views/community/`, and the folder was deleted.

## Development scripts

Both scripts must be run from the project root (`/root/myModules/ems/`).

```bash
./upgrade.sh              # Apply module changes to the running instance
./test.sh                 # Run all EMS tests
./test.sh TestClassName   # Run a specific test class
```

`upgrade.sh` and `test.sh` both stop the Odoo service, run their operation as the `odoo` system user, and restart the service. Output is filtered to show only relevant lines (errors, warnings, test results).

`./test.sh` runs in parallel, on throwaway clones of `ems`, both the full suite and any long list of classes (`'/ems:A,/ems:B,...'`); one class, a short list or `--sequential` run in one process against `ems`. How many processes this machine takes is measured once by a benchmark (`./test.sh --calibrate` to repeat it) and kept in `~/.config/ems/test_machine.json`. So when several classes are needed, pass them in one call instead of one call per class. Details: `docs/en/developers/shared/testing.md`.

`upgrade.sh` (and `/deploy-check`) upgrade **every installed module** (`-u all`, issue #902) through `ems_modules_to_upgrade` in `scripts/odoo_modules.sh`: native and OCA modules too, or their refreshed code runs against a stale database (access rights, views, schema; on 2026-09-26 `queue_job`'s runner paused itself in production and no notice email left for days). `deploy.sh`'s rollback follows the restored release's own list. A native reload puts back native data: whatever EMS sets differently on a native record must be set again on every upgrade (an XML override, a `.po` entry, or `res.company._ems_reassert_native_data()`), never once from a migration or a settings save. Don't hardcode `-u ems` in any new upgrade path; reuse that helper.

A new OCA dependency only needs its repository added to `OCA_REPOS` in `scripts/oca_repos.sh` (issue #759): `install.sh` and `update.sh` (so every deploy) clone it next to `ems` and add it to `odoo.conf`'s `addons_path`, and `/deploy-check` and the CI read the same list. Never hardcode an OCA folder in a script, a workflow or a conf again.

After any change, run `upgrade.sh` and check for WARNING / ERROR / CRITICAL output.

**The full test suite is slow — don't run it more than necessary.** `./test.sh` (no argument) runs every test class and takes several minutes; running it after every small change wastes time without adding useful signal. Prefer `./test.sh TestClassName`, scoped to whatever model(s) you're actually touching, as the normal gate during iterative work (Red/Green/Refactor cycles, DTON phases, bug fixes). On a development branch, don't run the full, unscoped `./test.sh` at all (see "Never run the full, unscoped `./test.sh` on a development branch" below). If a change plausibly affects other models (e.g. a shared mixin, a migration, a widget used in several views), scope down to the smallest set of `TestClassName` runs that actually covers the blast radius instead of reaching for the full suite by default.

**Optimize for quota, not just wall-clock time (2026-08-06) — the project is only getting bigger, so this compounds.** Before running anything (an upgrade, a test, a screenshot-capture loop), think about whether batching verification to the end of a chunk of work costs less than verifying after every small step, or the other way around — it genuinely depends on the situation (e.g. a single risky change with an uncertain outcome is worth checking immediately, so a mistake doesn't get compounded by several more edits on top of it; several small, independent, low-risk edits are usually cheaper to verify once at the end). Don't default to "run the gate after every edit" out of habit — decide deliberately per task. This is a general planning habit across every kind of tool use (edits, greps, screenshots, test runs), not just about `./test.sh`.

**Ask before any task that will cost a lot of session quota, and never regenerate images for the developer to review (developer, 2026-11-18).** Regenerating screenshots for a review (39 images on issue #844) used up the session quota. **How to apply:** (1) when asked to regenerate images, or when you notice that a task will be expensive in tokens (screenshot loops, reading or rewriting many files, long test or video runs, spawning agents), say so first, with a rough idea of the cost and a cheaper alternative, and wait for the developer's authorization before starting; (2) to let the developer validate a text, give him the text itself, one by one, saying what it is (title, button, paragraph, email subject...), where it appears (screen, or who receives it and when), never an image.

**Screenshots inside the close are part of the work, never a question (developer, 2026-12-01).** *"No tiene sentido que no lo hagas donde lo consideramos obligatorio."* The rule above is about images asked for **outside** the close circuit. When closing an issue ("completa/cierra la issue", the Close step), take every screenshot that is needed, for the manuals and for checks inside the testing (e.g. "Look at layout with a screenshot"), without asking. Ask first only when screenshots are requested outside that circuit, and only if they are many and/or will clearly cost a lot of quota. The closing table's row 13 is ✅ only when the manuals have the screenshots they need; "the developer didn't want them" is not an answer you get by asking.

**Never run the full, unscoped `./test.sh` on a development branch, and don't offer it either (2026-10-03).** CI already runs the full suite unconditionally before anything merges, so a local full run is never the actual safety net, and it is too slow to be worth it: the developers don't run it themselves (developer, 2026-10-03: *"no vamos a lanzar batería completa en ramas de desarrollo. Quizás (y solo quizás) en las ramas de integración y preparación de una PR"*). On an issue branch (`<issue_number>-<slug>`), close the work with scoped `./test.sh TestClassName` runs covering what was touched and leave the rest to CI, without asking whether to run the full suite. The only place a local full run may make sense is a release/integration branch (named after the version that goes into production, e.g. `v18.0.0.33.0`), and even there only after asking whoever's driving.

**If a test run seems to hang with no output, refresh any browser tab you have open on the Odoo backend.** `--test-enable` spins up a real HTTP server for the duration of any `HttpCase`/tour test (e.g. `test_grade_subject_tour`, `test_level_tour`, `test_strike_tour` — pulled in by the full, unscoped `./test.sh`, or by name if you target one directly). Odoo's teardown (`_wait_remaining_requests` in `odoo/tests/common.py`) waits for every open HTTP request against that server to finish before the process can exit — including a stray long-polling (bus) connection from an already-open browser tab pointed at the same host/port, which is designed to never close on its own. Refreshing (no need to close) that tab severs the stale connection and lets the run finish. Scoped runs of test classes with no tour/`HttpCase` tests don't hit this specific hang, but closing/refreshing before *any* `./test.sh` run is the standing habit regardless (see the notification trigger below, which fires for every run, not just tour ones).

**Notification channel policy, updated 2026-09-06 — the older "never call PushNotification, that's settled" ban below is superseded, not deleted, so the history stays legible.** The developer has since installed and configured Remote Control, and set the actual decision rule directly: *"si remote control está operativo, usalo. De lo contrario, usamos las notificaciones. Y si no puedes saber si está activo o no, pues que te diga el usuario como lo quiere hacer (y lo recuerdas para que no te lo tenga que estar recordando)."* Concretely:
- **Known active → use it.** Call `PushNotification` (status `"proactive"`) instead of writing to the file-drop bridge. "Known active" means either a memory record confirming a prior successful delivery this developer has verified, or this same session having already seen one succeed.
- **Known inactive → use the file-drop bridge** (the mechanism described just below), the same way this project always has.
- **Genuinely unknown (no memory record, nothing confirmed yet this session, or a call's outcome is ambiguous) → ask the developer directly which channel to use**, rather than guessing or silently defaulting to one. Once they answer, record it in memory (see `project_remote_control_notification_retest`) so a future session doesn't have to ask again.
- **A confirmed-working channel that then visibly fails** (a `PushNotification` call returning the old "silently self-suppressed" symptom, or the developer saying a notification didn't arrive) is a state change, not noise — fall back to the other channel for that occurrence, update the memory record, and don't keep assuming the old status quietly.

Confirmed 2026-09-06: a live `PushNotification` call for a completed task reached the developer's phone, confirmed by them directly ("me ha llegado la notificación") — Remote Control is the current known-active channel per the rule above. The file-drop bridge is **not being removed** either way — it stays available permanently as the fallback (Remote Control becoming unavailable again, or a colleague who prefers the desktop bridge instead).

**Trigger 1 and the policy above, resolved 2026-09-06, refined 2026-09-07 — superseded, kept for
history.** 2026-09-06: the developer asked for trigger 1 (test-hang) to follow the exact same
active/inactive/unknown rule as 2 and 3 — *"usa RemoteControl también si parece que se ha quedado
colgado un test. Es lo mismo que los otros."* At that point the fix was: the agent supplements the
hook by also calling `PushNotification` when Remote Control is known active, **in addition to**
the hook's own unconditional file-drop write — deliberately both, since the hook "has no path to
the phone-push mechanism" and touching it seemed out of reach.

**2026-09-07: that "both, always" design turned out to itself be the bug** — with Remote Control
active, the developer was getting the hook's file-drop desktop notification AND the agent's
`PushNotification` phone push for the very same test-launch event ("que antes me has estado
mandando de las dos"). Asked how to resolve it (`AskUserQuestion`), the developer chose to have
the hook itself deduplicate rather than dropping the phone push. The hook *can* be told about
Remote Control's status without ever calling `PushNotification` itself: it now checks a marker
file, `/root/.claude/hooks/.remote-control-active`, and skips its own file-drop write whenever
that file's mtime is fresh (within `RC_MARKER_MAX_AGE_MINUTES`, default 240) — see the hook's own
comments for the exact mechanism. **The agent's job is to keep that marker fresh**: touch it
(`date +%s > /root/.claude/hooks/.remote-control-active`) every time Remote Control is confirmed
active this session (a successful `PushNotification` call, or a session-start check against
memory) — not just once. A stale or missing marker makes the hook fall back to notifying via
file-drop, same safe default as before this change, so forgetting to touch it costs a harmless
duplicate at worst, never silence. With the marker fresh, the agent's own trigger-1
`PushNotification` call (still made exactly as the 2026-09-06 text describes, right before running
a command trigger 1's own classification would flag) is now the *only* notification for that
event — the hook's parallel write is suppressed for as long as the marker stays fresh.

**Original 2026-08 finding, kept for context (no longer the operative instruction above):** *"Notifications for this developer are handled entirely by an already-built host-side file-drop bridge — never call the `PushNotification` tool on this project. It proved unreliable in this container/VSCode-extension setup (silently self-suppresses as 'terminal active,' no mobile push available here) and only adds noise; do not use it for test or completion notifications here, and do not re-attempt Remote Control/DBus approaches — they don't work in this setup and that's settled."* The working bridge (`~/claude-notify` on the host ↔ `/mnt/claude-notify` in the container, watched by a `systemd --user` service running `notify-send`) is still fully built and verified; full rebuild/troubleshooting steps live in `docs/en/developers/tooling/ai_agent_test_notifications.md` — only needed if the bridge itself ever breaks.

Exactly three triggers should ever produce a notification for this developer:
1. **Launching a test run that actually needs the browser-tab close/refresh** — i.e. one that will exercise a tour/`HttpCase` test (see "If a test run seems to hang" above): the full, unscoped `./test.sh`, a scoped run of a `*Tour`/`HttpCase` class, or a `--test-tags` expression the hook can't cheaply classify (treated as "yes, notify" to stay safe). A scoped run of a plain `TransactionCase`-only class never hits that hang, so it deliberately stays silent — notifying for those too would just be noise (changed 2026-08-01, after being unconditional for a while). This is fully automatic via a `PreToolUse`/`Bash` hook already in the developer's user-level `~/.claude/settings.json`, which pipes the command through `/root/.claude/hooks/ems-test-notify.sh` (checks the class name against `tests/*_tour.py` before deciding) and writes a trigger file to `/mnt/claude-notify/` only when it decides to. This specific trigger is also debounced (added 2026-08-05): several qualifying test launches within 60s of each other only notify once, since iterating on a failing tour otherwise fired one notification per attempt — triggers 2/3 below are deliberately NOT debounced. The hook's own file-drop write needs no agent action and fires unconditionally UNLESS the `.remote-control-active` marker is fresh (see "Trigger 1..." below) — in which case it stays silent because the agent's own `PushNotification` call (made for this same trigger whenever Remote Control is known active) already covers it, avoiding the double notification the two used to produce together.
2. **Finishing all requested work in a task**, so the developer knows to come back and review. There is no Bash command to hook this on ("all done" isn't a tool call), so the agent must write the trigger file itself, right after concluding a task — code changed, tests run, docs/i18n updated, whatever the task actually required.
3. **Blocking on the developer's input before the agent can continue** — an `AskUserQuestion` call, or any chat message that explicitly asks something and then has nothing left to do but wait for the reply. Without a notification here the developer has no way to know the agent stopped *waiting for them* specifically, as opposed to still working — confirmed in practice (2026-07-24): the agent sat idle mid-task waiting on an answer with no notification, and the developer had no way to know that's what was happening. Fire this right when the question is asked (or immediately after, if the question tool itself doesn't allow a preceding action), every time, not just for big/blocking decisions.

For triggers 2 and 3 (no hook can see either coming — "all done" and "asking a question" aren't Bash commands), the agent fires the notification itself, through whichever channel the policy above resolves to for this developer right now:
- **Remote Control known active:** call `PushNotification` (status `"proactive"`, a short one-line message under 200 characters).
- **Remote Control known inactive:** write the file-drop trigger file:
```bash
echo "$(date +%H:%M:%S) EMS: task done — <short summary>" > /mnt/claude-notify/done-$(date +%s%N).txt
echo "$(date +%H:%M:%S) EMS: waiting on you — <short summary of what's being asked>" > /mnt/claude-notify/waiting-$(date +%s%N).txt
```
- **Genuinely unknown:** ask the developer which one to use (see policy above) before firing anything, then persist their answer.

**Redirect `./test.sh`/`./upgrade.sh` output to a file before inspecting it — never pipe a live run straight into `tail`/`grep` as the only way you look at it.** E.g. `./test.sh TestClassName 2>&1 | tee /path/to/scratchpad/test_output.log`, then `tail`/`grep` against that file for an efficient first pass. Piping directly into `tail`/`grep` on the live command risks silently missing something further up the output, and if that happens the only way to look again is re-running the (slow) run — exactly the redundant-run problem the "don't run the full suite more than necessary" rule above is trying to avoid. With the output already saved to a file, re-reading it (in full, or with a different `tail`/`grep`) costs nothing — only re-run the actual command if the file genuinely doesn't have what's needed (aborted run, or a subsequent code change invalidates it).

## "Piloto automático" mode — explicit, scoped, developer-invoked autonomy

Any developer working with an AI agent on this repo can put the session in "piloto automático"
(autopilot) mode for a specific stretch of work — typically because they're about to be
unavailable to answer questions (going to sleep, stepping into a meeting, leaving for the day) but
want the agent to keep making real progress rather than stall on the first decision that would
otherwise need a question asked. First used 2026-09-08/09 (bottom-up sync redesign session,
overnight while the developer slept) and confirmed to work well.

**Must be started and ended explicitly — never assumed, never left open-ended.** The same goes for
any advance authorization of an action that normally needs the developer's confirmation (e.g.
merging a PR): if it wasn't asked for explicitly, or the wording could be read more than one way,
don't act on it (developer, 2026-09-27: *"No quiero sustos."*). This is not a
standing default; it only applies for the exact stretch the developer scoped it to.
- **Starting it:** the developer says so directly ("te dejo en piloto automático", "activo el
  piloto automático", or similar unambiguous wording) and should say what it's scoped to — e.g.
  "hasta que termines el gate de tests y seguido de la funcionalidad de grupos".
- **Every question goes before the mode starts, never during it** (developer, 2026-09-27: *"la
  gracia del piloto automático es que el usuario no tenga que intervenir, así que las preguntas
  sobre temas ambiguos hay que hacerlas ANTES de arrancar el piloto"*). Once it's on, the
  developer is away and a question just stalls the work. So, right when they announce it and
  before starting any work, resolve every doubt in one go: an unclear scope, and any
  authorization the work may need (e.g. "¿puedo fusionar la PR si sale verde?"). Anything
  still unauthorized once the mode is running is simply not done: leave it for the closing
  summary instead of asking.
- **Ending it:** either the developer says so, or the agent finishes everything the mode was
  scoped to and then explicitly declares the mode over as part of its own summary (see below) —
  never trail off and quietly keep making autonomous calls past the point the work was actually
  finished. **No "piloto automático ad-eternum"** — it always has a defined end, one way or the
  other, not an indefinite standing grant.

**While active:**
- For any decision that would otherwise warrant `AskUserQuestion`, pick the option that would
  normally be marked "(Recomendado)" and keep going — never block waiting for an answer.
- When genuinely unsure and there's no clearly-recommended option, infer the most sensible
  approach and verify it empirically (run the actual tests, check the actual behavior) rather than
  guessing blind or stalling on it. If it doesn't hold up, try a different approach and re-verify —
  iterate until it's actually right, not just until something compiles.
- Git commits (never destructive operations) are allowed as checkpoints during the session —
  useful for marking a clean, verified state before continuing into the next piece of work. **The
  mode grants no push of its own**: pushing follows "Pushing outside the release routine" below,
  exactly as with the mode off (so the release branch during "Prepara la release", yes; anything
  those rules don't cover, no).
- Every other standing rule in this file (testing conventions, migration rules, i18n, notification
  policy, etc.) still applies unchanged — this mode only changes who resolves an
  otherwise-blocking judgment call, not what's safe to do.

**Always ends with a decision summary, not just a "done" message.** Every autonomous choice made
and every question the agent answered on the developer's behalf during the mode must be reported
back clearly when the mode ends, so the developer can review and correct anything that went the
wrong way on waking up/returning — this is the substitute for the questions that would otherwise
have been asked live, not optional. State plainly which mode-scoped tasks got finished and which
(if any) are still open.

## Testing conventions

**Backend tests** — `tests/test_<model>.py`, using `odoo.tests.common.TransactionCase`:
- Cover what EMS itself adds: `create`/`write`/`unlink` overrides, its own `display_name`
  computations, constraints (`_sql_constraints`, `@api.constrains`), computed fields, role
  access restrictions, relation integrity. Don't test what is plain Odoo behaviour: a field that
  is just `required=True` raising when omitted, a `display_name` that is simply `name`, a
  "create a valid record" test on a model with no `create` override (issue #567 removed 43 of
  those).
- **Role access, model level (`ir.model.access`):** add the model's row to `ACCESS_MATRIX` in
  `tests/test_access_matrix.py` (role → allowed operations, e.g. `'r'` or `'rwcu'`), not one
  `test_<role>_can/cannot_<op>` method per role and operation in the model's own file (issue #567
  replaced 141 of those). Record-level rules (`ir.rule`, e.g. "a tutor only edits their own
  students") still need a real record, so they stay as tests in the model's own file. Don't write
  "admin can create/write/unlink" tests with `self.env`: tests run as the superuser, which skips
  every access check, so they only repeat the valid-create test.
- Use `assertRaises(Exception)` for DB-level violations (Odoo's `assertRaises` does not accept exception tuples).
- Use unique codes/acronyms in test data that do not conflict with production data (ESO, BTX, CFGM, CFGS, EFPS, CFGB, PFI already exist).

**Tests are pessimistic: they assume the worst case and prove the code will not fail because of the
volume of data (developer, 2026-12-31).** Before writing a test, and again before closing the work, ask:
*would this hold with (hypothetically) infinite data?* If it works today but will fail when the data
grows, it is fixed now, so that it never happens in production. It applies to any part of the app. CI
starts from an empty database and this box holds about one course, so neither shows this kind of
failure. **How to apply:**
- Work out the cost of the algorithm first, in time and in memory (see "Efficiency first" in Coding
  standards): what grows (students, sessions, courses kept in the history, recipients), and how the
  number of queries, the records loaded and the size of what is sent to the browser grow with it.
  Whatever grows without limit gets one: a search domain, pagination, batches, streaming.
- For what reads or processes a set that grows (a list, a pivot, a report, an export, an RPC, a
  scheduled job, a migration), add a test that would fail if it stopped scaling: `assertQueryCount`, or
  the same number of queries with N and with 10N records, rather than a time limit, which depends on the
  machine. Test the edges as well: no records, one, many, repeated values, very long texts.
- Before closing, try it once with several courses' worth of data (synthetic and rolled back, or in a
  throwaway clone) and give the numbers in rows 4 and 5 of the closing table. The permanent test keeps the
  smallest fixture that proves the point, so that the suite stays fast.
- A test that fails only on a database with real data is a possible production defect, not noise: check
  the real screen first, then the test. A failing test blocks "Ready to merge" even when it also fails
  without the change: it is fixed in that branch or in another one.

**Email safety in tests:** this environment's `ir.mail_server` table can point to real, credentialed outgoing servers (e.g. AWS SES, Gmail). Odoo's test runner does **not** suppress real SMTP delivery on its own — `mail.mail.send()` attempts a genuine connection/send even during `TransactionCase`/`HttpCase` tests, regardless of `--test-enable`. Any test whose code path can trigger an email (`send_mail(..., force_send=True)`, `message_post()` with followers, a cron/queue_job send invoked synchronously, etc.) must neutralize real delivery — never let a test send to an address read from seed/production data, since it could be a real person's mailbox. Two options, in order of preference:
- **Default — mock the transport:** patch `odoo.addons.base.models.ir_mail_server.IrMailServer.send_email` (e.g. `unittest.mock.patch(...).start()` + `cls.addClassCleanup(...)` in `setUpClass`) so the full recipient-resolution/template logic still runs and stays assertable, but no network call happens. See `tests/test_strike.py`/`tests/test_strike_tour.py` for the pattern. Use only fictitious addresses (`@example.com` or similar) in test fixtures.
- **Only if explicitly requested by the developer:** if a real send is genuinely needed (e.g. to visually verify formatting), do not use an address read from the database — require an explicit, authorized address from the developer (their own inbox, a designated test mailbox) passed in for that run, and confirm with them before sending.

**Browser (tour) tests** — `static/tests/tours/<model>_tour.js` + `tests/test_<model>_tour.py`:
- Tours use `registry.category("web_tour.tours").add(...)`.
- Navigate to the target via `url: "/odoo/action-ems.<action_id>"` — do not chain menu-click steps.
- Verify data in the list view after save, not via `input[value=...]` (OWL does not sync the HTML attribute).
- Register in `__manifest__.py` under `web.assets_tests`.
- A tour that saves a form must end by waiting for `.o_form_view .o_form_saved`, never
  `.o_form_view:not(.o_form_dirty)`: Odoo puts `o_form_dirty`/`o_form_saved` on the inner
  `.o_form_renderer`, so the second selector always matches and the tour can end while the save is
  still running ("Tour finished with an open form view in edition mode", a red that only shows
  under load; it stopped the 36.2 release on CI, 2026-10-13).
- Python side: `@tagged('post_install', '-at_install')`, `self.start_tour("/odoo", "tour_name", login="admin")`.
- To watch a tour run in a real browser during development: add `watch=True` to `start_tour`.

**Tour tests and language:** a tour that asserts on literal English text (a `:contains('Send
now')`-style trigger, an `[title='...']` selector matching a translatable label, a status/
selection name typed nowhere by the tour itself) only works if the account driving it actually
renders in English — never assume that's true. `login="admin"` logs in as this box's real,
pre-existing `admin` account, whose language is whatever this dev box happens to have (it has
changed over time on this box: `es_ES`, then `ca_ES` as of 2026-09-24) — **not** guaranteed
`en_US`, regardless of environment. A freshly created
`res.users` record is not automatically safe either: without an explicit `'lang'` key, it does
not reliably default to `en_US` on every box (confirmed on this one: it defaults to `ca_ES`).
Found twice already from the exact same root cause (`TestAttendanceStatusTour`,
`TestNoticeTour`) — a tour step timing out after 10s with **no** console error and **no**
Python traceback initially looked like a hang/race condition, but was actually a translated
label silently never matching a hardcoded English selector; the tour's own auto-saved failure
screenshot (`/tmp/odoo_tests/ems/screenshots/`) is what actually revealed it, not the logs.
**How to apply:**
- Logging in as a real pre-existing account (`login="admin"` or similar) and asserting on
  translatable text: call `force_user_language_to_english(self, self.env.ref('base.user_admin'))`
  (`tests/common.py`) at the start of the test method, before `start_tour(...)` — sets the
  account's language to `en_US` for that test only, restored via `addCleanup`.
- Creating a fresh `res.users` fixture for the tour to log in as: just pass `'lang': 'en_US'`
  explicitly in its `create()` vals — no restore needed, the record itself is test-scoped.
- Prefer structural/position-based selectors (CSS classes, `nth-child`, data attributes) over
  text content wherever the tour doesn't specifically need to assert on a label's value — sidesteps
  the whole class of risk, same fix already applied to `attendance_session_tour.js`'s status
  selectors.
- A tour that only asserts on strings the tour itself typed in (a fixture subject, a computed
  code) is unaffected — the risk is specifically standard Odoo or EMS-module vocabulary
  (button labels, status/selection names) that gets translated out from under a hardcoded
  English selector.

**Time-relative fixtures compared against a local-calendar-day cutoff:** this codebase
deliberately builds test fixtures relative to real `datetime.now(timezone.utc)` rather than
using a time-freezing library (no `freezegun` dependency — see `tests/test_attendance_correction.py`'s
own `cls.today`/`cls.weekday` comment), specifically so fixtures "stay correct regardless of when
the suite actually runs." That holds for picking a weekday/hour-of-day, but **not** when the
fixture is also compared against a value scoped to a single **local calendar day** — e.g. a
`resource.calendar.attendance` slot's `hour_to`, read via `hr.attendance._get_last_working_hour()`
(`ems.attendance_correction.is_check_out_requestable`, `_auto_close_attendance()`). A `check_in`
built as `now - 2h` and a slot ending near local midnight (`hour_to=23.9`, "spans almost the whole
day") looks maximally safe, but isn't: if the *later* re-read of "now" (during the actual
compute, or partway through a tour's browser interaction) lands in the roughly two-hour window
after local midnight while `check_in` itself is still "yesterday" locally, the code correctly
judges yesterday's schedule as already over — failing a test that expected it to still be open.
Found 2026-09-16 (three tests around issue #479 all failed together when the suite happened to
run just after local midnight, Europe/Madrid). Widening the margin doesn't fix this — it only
narrows the flaky window, it can't remove it, since any local-day-scoped end time is eventually in
the past relative to *some* later real-time read. **How to apply:** when a fixture's correctness
depends on "now" staying before/after a local-calendar-day-scoped cutoff, freeze the reference
moment instead: `unittest.mock.patch.object(fields.Datetime, 'now', return_value=frozen_now)`
(stdlib `unittest.mock`, not `freezegun` — the "no freezegun" stance is about that specific
package, not about mocking `now()` at all) wrapping the compute/`create()`/`start_tour()` call,
with `check_in` derived from that same `frozen_now` rather than a second independent real-time
read. See `tests/test_attendance_correction.py`/`tests/test_attendance_correction_request_tour.py`
for the pattern.

**Fixtures that pick a weekday, today's date or a slot that must be "current" use
`shift_ems_clock()` (`tests/common.py`), never the real clock (developer, 2026-10-07: *"No es
aceptable detener un deploy porque una prueba exige unas horas concretas"*).** Until then they
relied on the real clock plus a whole-day slot (`start_time 0.0`/`end_time 23.0`) and
`date.today()`. That failed every roll-call/strike tour after 23:00 local and gave the wrong
weekday (UTC) between local midnight and 02:00, so a release could not pass CI at night. The
helper moves every clock a test reads (EMS's own, the browser's `serverNow()`, `odoo.fields`' now/
today) to 10:00 of the company's day and lets it run. Take dates and weekdays from what it
returns. Details and why it only shifts forward: `docs/en/developers/shared/testing.md`.
Verified by running the affected classes under `faketime` (package installed on this box) at
00:30, 09:30 and 23:30 local, which is also how to check a new time-dependent test:
`scripts/testing/as_odoo.sh env TZ=UTC faketime '<UTC time>' bash -c "odoo -d ems --test-enable
--test-tags=/ems:<Class> --stop-after-init -c /etc/odoo/odoo.conf"` with the service stopped.

**Per-role smoke tours (`tests/test_role_smoke_<role>_tour.py`, added 2026-09-11, issue #434
follow-up):** in addition to feature-specific tours, EMS has one generic "crawler" tour per role
that logs in as that role, fetches the exact menu tree the real webclient would (`ir.ui.menu`
via the `menu` service, already filtered server-side by that session's groups), and opens every
reachable `ir.actions.act_window` in every `view_mode` it declares — asserting nothing about the
data shown, only that nothing crashes. This is a broad, cheap safety net for the general failure
class #434 was one instance of (a widget's field *dependency*, a menu's `groups=`, or
server/client self-filtering silently locking a role out of a screen that its ACL/record rules
otherwise allow) — it does not replace feature-specific tours, which still assert on actual
behavior. Detection needs no bespoke error-dialog checking: Odoo's own `HttpCase`/tour harness
already fails the test on any `console.error` (see `odoo/tests/common.py`'s `browser_js`
docstring), and the webclient's error service logs every uncaught client error that way —
including an `AccessError` surfaced while a view fetches its data, which is exactly how #434
itself would have been caught by this mechanism, per that tour's own comment.
- **Role roster (5, not every group):** `teacher`, `orientation`, `coexistence`, `secretary`,
  `tac`. Chosen because the first four do **not** imply `hr.group_hr_user`/`group_system` — the
  actual at-risk predicate for this bug class, not "non-admin" in general — while `tac` is a
  deliberate negative control (it does imply `hr.group_hr_user`, so it should surface
  materially fewer findings, confirming the crawler isn't simply noisy everywhere). `tutor`/
  `department_chief` are skipped as strict subsets of `teacher`'s menu reach; `head_of_studies`/
  `director`/`academic_admin` and the `*_admin` variants are skipped as already
  `hr.group_hr_user`-equivalent in practice.
- **Admin crawler (`tests/test_role_smoke_admin_tour.py`, issue #566):** a sixth crawler,
  logged in as a fixture user with every EMS `*_admin` group plus Director and Head of Studies,
  limited to `ems.*` actions (native Odoo apps are Odoo's to test). It covers every EMS
  catalog/configuration screen in every view mode, so a screen that only needs "create a
  record and save it" gets no tour of its own (the 15 that did were removed in #566); write a
  dedicated tour only when the screen has behaviour of its own (a custom widget, a button, a
  tab's content, a rule the UI must enforce).
- **Maintaining the skip-list:** each crawler tour keeps a small, explicit list of action
  xmlids/ids it deliberately does not open (wizards, actions requiring context like
  `active_id` that only make sense launched from a specific record, print/report actions,
  anything with real side effects on open). Add to it only when a genuine false positive is
  found — an action that legitimately cannot be opened standalone — not to silence a real
  finding.
- **Cost:** these are auto-discovered by `scripts/testing/compute_test_shards.py`'s
  `tests/*_tour.py` glob, so they land in the existing parallel tour-shard split with no
  dedicated bottleneck; they only add meaningful time to the unscoped `./test.sh` final gate,
  never to the everyday `./test.sh TestClassName` loop.
- Retrofitting an existing admin-only tour to also cover one of these 5 roles (Phase 3 of the
  original proposal) is tracked as an ongoing backlog in issue #508,
  not done all at once.

## Coding standards

Follow the official Odoo v18 coding guidelines:
https://www.odoo.com/documentation/18.0/contributing/development/coding_guidelines.html

Key rules applied in this project:
- Class names: PascalCase derived from `_name` (`ems.level` → `EmsLevel`).
- `from odoo import api, fields, models` — alphabetical order.
- Model attribute order: private attrs (`_name`, `_description`, `_order`, `_sql_constraints`) → fields → compute/inverse/search methods → constraints/onchange → CRUD overrides → action methods → business methods.
- Loop variable named after the model, not `rec` (`for level in self:`).
- **No shadowed builtins** (`list`, `type`, `hash`, `bytes`, `id`, `date`, ...) as local variable or parameter names — this bug class was found by hand several times during the DTON rollout (`LimesurveyApi.count_participants`'s `list`, `ems.base.notify`'s `type` parameter, `datetime_utils`' `datetime` parameters). Check for it with `pylint --disable=all --enable=redefined-builtin models/` (installed via `apt install pylint`) — not wired into a blocking hook, run it by hand after any pass touching several files.
- **A form's actions on its record go in its "Actions" dropdown, never loose in the header (developer, 2026-09-30).** Put every header button inside `<header><div name="ems_actions" string="Actions">...</div></header>` (`static/src/js/backend/actions_dropdown.js`, see `docs/en/developers/shared/actions_dropdown.md`), frequent ones included: *"siempre dentro del desplegable, porque sino en algún momento tendremos muchos otra vez."* Each entry keeps its own `invisible=`/`groups=`/`confirm=`, and the dropdown isn't rendered when none applies, which is what the native ⚙ cog menu can't do (it filters by role only, never per record, and users don't find it). A bulk method run on the form's one record is a `type="object"` button calling it, never `type="action"` (a form sends `active_ids` = the pager's `resIds`, possibly the whole list). A per-record permission is a non-stored `@api.depends_context('uid')` compute read by `invisible=` and re-checked server-side (`can_reset_google_password`). Native header buttons go in too (`position="move"` from a view that runs after the one adding them, see the doc). Applied so far to the contact, employee, convalidation request and student document forms (`views/community/{contact,employee}/form.xml`, `views/academic_management/convalidations/views.xml`); other forms still have loose header buttons and move over when next touched.
- **Every EMS-added action bound to a model (`binding_model_id` on an `ir.actions.server`/`ir.actions.act_window`) must be reachable from both the model's list and its form**, so a user never finds it in one view and not the other. On a form that has an "Actions" dropdown (above), the form side is an entry of that dropdown and the binding is `list` only (binding it to `form` too would show it twice); on a form without one, `binding_view_types` stays `list,form` (Odoo's own default - don't restrict it to `list` by hand). Native Odoo actions (or a third-party/OCA module's own actions) are left exactly as that module defines them - this rule is only about actions EMS itself adds. Found 2026-09-17 (issue #482): three `res.partner`-bound server actions (`action_portal_access_bulk`, `action_authorization_send_bulk`, `action_google_credentials_download_bulk`) had `binding_view_types` hand-restricted to `list`, so a student's own form was missing them entirely even though the list view had them; since 2026-09-30 they are list-only again on purpose, with the student form offering them from its Actions dropdown. The only other legitimate reason to restrict a *new* EMS action to one view type is a genuine functional one (e.g. an action that only makes sense on a multi-record selection) - document it in a comment next to the field when that's the case, the same way `views/community/contact/native_action_bindings.xml` documents its own deliberate exclusions.
- XML `<record>`: `id` attribute before `model`.
- f-strings instead of `%s` formatting.
- **No em dash (—) as a decorative separator in user-facing/translatable text** (`_("...")` in Python, `_t("...")` in JS/OWL, view `string=` labels) — e.g. `"%(teacher)s — %(subject)s"`. Developer feedback (2026-08-10, working_schedules_import_wizard's grouped-conflict labels): use a plain hyphen (`-`) instead. An em dash used as genuine English grammar (setting off a parenthetical/interruptive clause, not just joining two short fields) is fine to keep - the rule is specifically about the decorative "A — B" join pattern, not em dashes in general prose.
- **Never interpolate a raw Datetime field into a user-facing message without converting it to the company's timezone first.** Odoo `Datetime` fields are stored/read as naive datetimes **in UTC**. The web client converts them on render, but a plain-text message body built in Python (`message_post()`, `activity_schedule()`'s `note=`, a `mail.template` field populated by code, a `UserError`/`ValidationError` string) is just a string by the time it reaches the reader, so interpolating `self.some_datetime_field` directly silently shows UTC time labeled as if it were local (2h off for Europe/Madrid in CEST). Found 2026-09-17 in `_auto_close_attendance()`'s fallback notification. **How to apply:** convert with `ems.datetime_utils.utc_datetime_to_local()` before interpolating — every EMS message is read in the company's timezone, whoever it is addressed to (see "Dates, times and timezones" below). A `fields.Date` value has no tz ambiguity. A value only ever written to a CSV/log is unaffected.
- **Dates, times and timezones: one timezone, the company's — read `docs/en/developers/shared/timezones.md` before any change or bug involving a date or a time** (issue #518, 2026-09-28). The whole centre works from Catalonia, so everything EMS shows, reads or decides with is in the company's timezone (`res.company.partner_id.tz`, `Europe/Madrid`), never the acting user's `tz`, the browser's, or the server's clock read naively. The server itself stays in UTC (Odoo's standard; the Odoo process forces `TZ=UTC` whatever the OS says, so don't touch the OS timezone). In practice: in Python never `datetime.now()`/`datetime.today()`/`date.today()`/`fields.Date.today()` (all UTC in Odoo) — use `ems.datetime_utils.get_local_datetime()`/`get_local_today()`, and its `current_tz()` (always the company's) for every conversion, including the float hours schedules are stored as; in JS never `new Date()`/`DateTime.now()` for "now"/"today" — use `serverNow()` (`static/src/js/backend/server_clock.js`), since a computer's clock can be wrong (a teacher got the wrong roll-call slot that way); the web client already shows every datetime field in the company's timezone (`static/src/js/shared/company_timezone_service.js`); every partner's, employee's and calendar's own `tz` is forced to the company's (`models/settings/timezone.py`), so don't add code that sets or reads a per-user timezone; the one deliberate exception is LimeSurvey, whose server runs in UTC (`LimesurveyApi._limesurvey_now()`); and never trust a date the client sends as "today" without checking it against `get_local_today()` on the server. A report of "the time shown is wrong", "it used my computer's time" or anything similar starts from that doc, not from scratch.
- **DRY, both server (Python) and client (JS):** never duplicate code. Reuse existing methods, extend them, or extract a new shared method/RPC call instead of copy-pasting logic.
- **"Odoo way" first:** don't build a custom solution unless strictly necessary. Always check the official Odoo v18 documentation and existing Odoo/EMS patterns for a built-in mechanism before writing bespoke code.
- **Full-scenario exploration before implementing — never assume, ask when ambiguous.** Before writing or relaxing any validation/constraint/guard, grep and read *every* real write path for the field(s) it touches (every wizard, compute/onchange method, direct ORM call, view `required`/`readonly` attribute) — not just the one test or scenario currently in front of you. Don't guess whether a state that conflicts with a new check is a "legitimate real case" or merely a test fixture bypassing what the real UI/ORM would otherwise enforce — verify it by tracing the actual code paths, every one of them, before deciding which side (the new check, or the conflicting test/code) is wrong. If, after that exploration, genuine ambiguity remains — however small — ask the developer rather than picking a side. Found the hard way (2026-07-30): a new `sale.order` constraint broke an existing test, and the first fix relaxed the constraint on the unverified assumption that the test reflected a real production scenario; only the developer's follow-up question ("¿tiene sentido que esto ocurra? ¿se me escapa algo?") prompted the full write-path audit that should have happened *before* proposing that fix — which then showed the assumption was wrong (no real path can produce that state) and the test's fixture needed fixing instead, not the constraint. A relaxed-on-assumption constraint can silently end up less protective than intended, which is exactly the class of mistake this rule exists to prevent.
- **What a user cannot do through the interface, they cannot do by RPC either (developer, 2026-12-11).** `readonly`, `invisible=`, `required`, a non-clickable status bar, `create="0"`/`delete="0"` and a hidden button are presentation only: any logged-in user can call `write`/`create`/`unlink` or any public method directly. **How to apply:** give each of those its server counterpart (ACL/`ir.rule`, a `write`/`create` guard, or the same condition checked at the top of the action method). A guard is never lifted by a plain context key, since the caller chooses the context: use `env.su`, or `server_flag()`/`SERVER_FLAG` (`models/shared/server_flag.py`) when the flow must keep the user's own access rules. Test it as the role (`with_user`), including a forged context. First applied to the minutes' state and the evaluation boards (issue #976); older code is not audited yet.
- **Permission/approval escalation must follow the real management hierarchy, not blanket role membership.** When a lower-level role can do something, whoever is above that *specific* person in the org chart should be able to do it too — but scoped to their own branch of the hierarchy, not every holder of the higher role centre-wide. Concretely (2026-09-17, issue #480 follow-up): if a Tutor can act on something of theirs, their own Department Chief/Seminar Chief (peers at the same rung — both map to `ems.group_department_chief`, either one having it is enough), their own Head of Studies/Deputy Head of Studies (found by walking `hr.employee.parent_id` up from that specific Tutor — both roles map to the same `ems.group_head_of_studies`, exactly like Department Chief/Seminar Chief), and Director should be able to act on it too — but a *different* Department Chief (someone else's department) or any other holder of `group_head_of_studies` who isn't actually this Tutor's resolved approver in the chain must **not** automatically get it just by holding that role. **For tutor-scoped rights this is already implemented (issue #483):** `hr.employee.tutor_scope_user_ids` (the tutor plus every chief above them through `parent_id`, plus the Director; non-stored, searchable) and `ems.base.user_acts_as_tutor(tutor)` — every tutor-scoped `ir.rule` and Python check matches on those, so any new one must too, never on `tutor_id.user_id` (see "Tutor scope" in `docs/en/developers/employees/role_hierarchy.md`). `hr.employee.find_head_of_studies()` (`models/employees/employee.py`) is the older, narrower precedent — it walks the same `parent_id` chain for approval routing. The gap: most `ir.rule`s in this codebase instead grant access via flat group membership plus `domain_force=[]` (e.g. `rule_attendance_correction_hos`, `security/rules/attendance.xml` — any Head of Studies/Deputy can act on *any* employee's request, not just their own chain), which is a shortcut, not a hierarchy resolution. **How to apply:** when designing a *new* permission/approval-routing rule, resolve the actual hierarchical relationship (reusing `tutor_scope_user_ids` or its non-stored + searchable pattern, generalizing `find_head_of_studies()`'s pattern, or a stored+computed field on `hr.employee` analogous to the existing `attendance_manager_id`/`leave_manager_id`) rather than reaching for a flat role-based `ir.rule` with `domain_force=[]` out of convenience — even though several existing rules currently do exactly that. Retrofitting those existing flat rules is tracked separately as future work (issue #484 + memory) — auditing and fixing all of them is not something every unrelated change needs to do opportunistically; some may turn out to be intentionally global (e.g. per this file's own "Full-scenario exploration" rule above, verify rather than assume either way, and ask the developer when genuinely ambiguous).
- **The administrator is always at the top of the permission pyramid, above Direction (developer, 2026-10-07).** Whatever a permission check resolves from the hierarchy, the administrator (`base.group_system` / `ems.group_academic_admin`) must be able to do it too: they are not a teacher and appear nowhere in the `hr.employee` `parent_id` chain, so a hierarchy-resolved check (e.g. `tutor_scope_user_ids`) never includes them by itself - add them explicitly, and test it. First applied to managing absences from the guard duty board (`ems.course._is_absence_manager`, issue #571).
- **Efficiency first: runtime speed for the users, then memory and resources for the sysadmin (developer, 2026-10-15).** *"No nos podemos permitir caídas de rendimiento de este tipo. Cuando propongas una solución, debes plantearte cómo hacerla lo más eficiente posible en tiempo de ejecución (así nos ganamos a los usuarios) y después eficiente en memoria o consumo de recursos (así nos ganamos al administrador de sistemas)."* Found on the guard duty board (issue #637): its RPC took 14-17s on the dev service, because each cell filtered every lesson of the centre (rows x groups x lessons, ~200k lambda calls) and read employee names one by one (every small fetch paying `hr.employee`'s per-read field access check); fixed by indexing once, batching the reads and filtering in the search domain, ~10x faster. **How to apply:**
  - Applies to **all new code** from now on, and always within the "Odoo way" (see below): first the ORM's own tools (search domains, `read_group`/`_read_group`, prefetching, stored and indexed computed fields, `ormcache` for data that rarely changes), never a custom mechanism where Odoo already has one. Existing code is reviewed in the pending audit (issue #641), not opportunistically.
  - Design for it from the start and say so in the proposal (time first, then memory), don't wait for a complaint.
  - Filter in the search domain (SQL), not with `filtered()` over a whole-centre search. Never `filtered()`/`search()` inside a loop over the same data: index once (a dict keyed by what the loop looks up) and look it up.
  - Read a field of many records in one batch (`records.mapped('field')` on the whole set, or keep the prefetch with `with_prefetch()` when building recordsets by `browse(ids)`): a read per record is a query per record.
  - Don't recompute the same structure several times in one request: compute it once and pass it down.
  - Measure on this box's real data before handing a screen or RPC over (`odoo shell` + `cProfile`, cold: `env.invalidate_all()` first; or the werkzeug duration column of `/var/log/odoo/odoo-server.log`) and report the numbers. The dev service runs under `debugpy`, which makes Python ~10x slower than production: a number from the service log is not production's, `odoo shell` is closer.
  - **When there is no data to measure (a table empty on this box, a feature nobody has used yet), analyse the algorithm's cost and estimate (developer, 2026-11-13).** Never write "not measured" and move on, and never leave the number out of the closing note. State the complexity in terms of the quantities that grow (students, groups, lessons, enrolments, rows of a list, recipients of an email), the number of queries per request or per run, and what each one scans (indexed lookup or full scan), then put orders of magnitude on it with the centre's real sizes (count them: `SELECT count(*)` on the tables involved, or the production figures the developer gives). Where the code allows it, build a synthetic fixture in `odoo shell` (rolled back) at the realistic size and measure that instead of reasoning alone. The note says which it is: measured, measured on a synthetic fixture, or estimated from the cost analysis.
- **Notifying staff: one daily summary per person, at the moment they chose (developer, 2026-10-31, issue #644).** A notice to staff that asks for no action and isn't urgent is never sent on the spot: queue it (`ems.info_notice`) and it goes out in that employee's unified daily summary, together with their pending tasks and, for tutors, their students' attendance issues, at the moment chosen in their profile (start or end of their working day, end of their students' day, a fixed time; start of the working day by default). The summary is sent with `message_notify`, so it honours the user's native "Notification: by email / in Odoo" preference. Something they must act on is an activity (it shows in that same summary's task section), never a loose email. **Schedule it quietly:** a plain `activity_schedule()` also sends Odoo's own "X has been assigned to you" email, so always pass `mail_activity_quick_update` (`record.with_context(mail_activity_quick_update=True).activity_schedule(...)`) or use `mail.thread._ems_sync_user_tasks()`, which already does. Found on 2026-11-05: ten Erasmus+ tasks sent that email because the rule said "an activity" and an ordinary `activity_schedule()` looked compliant. Only a genuinely urgent case goes out immediately (e.g. a guard duty for today), with a comment in the code saying why. Families and students are a different channel and are not affected by this rule. Details: `docs/en/developers/shared/daily_summary.md`.
- Resulting code must be clean, simple, non-redundant, and well-refactored.
- **All literals must be translatable:** wrap every user-facing string for translation (`_("...")` in Python, `_t("...")` in JS/OWL) so it can be picked up by the i18n files, with English as the default/source language. Wrapping is only step one — it makes a string *translatable*, it does not translate it. Every new feature must also add the actual Catalan/Spanish entries to `i18n/ca_ES.po` and `i18n/es_ES.po` before it's considered done (see the "Close" step of the Development workflow below). To find what's missing: export current terms with `odoo -d ems --i18n-export=<path>.po -l ca_ES --modules=ems --stop-after-init` (repeat for `es_ES`), diff msgids against the checked-in `.po` files, and append translated blocks for the new ones only (don't regenerate/replace the whole file — order doesn't matter to gettext, and the files may already carry unrelated pre-existing gaps that aren't your task's responsibility). Run as the `odoo` user with a path it can write to (not a sandboxed/restricted directory). Do not insert decorative section-header comments between po entries — a comment block with no following `msgid` breaks Odoo's po parser on load.

  **A msgid diff alone is not enough — it misses reused labels.** Odoo's po loader binds a block's `msgstr` to the *exact* `#:` reference lines in that block (`model:ir.model.fields,field_description:ems.field_<model>__<field>`, `model:res.groups,name:ems.<xmlid>`, `model:ir.ui.menu,name:ems.<xmlid>`, `model:mail.template,subject/body_html/name:ems.<xmlid>`, etc.) — never by matching msgid text alone. So when a new field/record's label happens to be a common word already translated for a *different* field (`Teacher`, `Name`, `Active`, `Manager`, `Administrator`, `Configuration`, `Sequence`...), a msgid-only diff reports nothing missing — the text isn't new — yet the new field still renders untranslated, because its own `#:` reference was never added to that existing block. For every new field/model/group/menu/template introduced by the feature: search the checked-in `.po` for its exact label text first; if a block already exists, add your new record's `#:` reference to it (same `msgstr`, no translation work needed) instead of assuming it's already covered; only create a brand-new block if the text itself doesn't exist anywhere yet. **Verify, don't just trust the diff:** after `./upgrade.sh`, spot-check a sample of the new fields/records directly in the DB, e.g. `psql -c "SELECT field_description FROM ir_model_fields WHERE model='<model>' AND name='<field>';"` (or the equivalent column for `ir.model.name`, `ir.ui.menu.name`, `res.groups.name`, `mail.template.name`/`subject`/`body_html`, etc.), and confirm the jsonb value actually has `ca_ES`/`es_ES` keys, not just `en_US`. A `.po` entry existing is necessary but not sufficient — only a DB read proves the reference actually matched.

  **`tests/test_i18n_coverage.py` checks all of this automatically (issue #557):** it fails when a `_("…")` string in EMS's Python code or a `_t("…")` in `static/src` has no `ca_ES`/`es_ES` entry (or its block lacks the `#. odoo-python`/`#. odoo-javascript` marker Odoo needs to load it at runtime), and when a field EMS itself defines has no Catalan/Spanish label in the database. Run it (`./test.sh TestI18nCoverage`, after `./upgrade.sh`) as part of the Close step; its failure message lists exactly what is missing. Selection values, help texts and view strings are not covered by it yet.

  **Catalan and Spanish text must be correct, not just present: check it with LanguageTool (developer, 2026-10-16, issue #650).** Staff and families read it, and errors had already reached them (a deck and its videos said "Vaig a faltar", a castellanisme, for "Faltaré"; a first pass found about 1,180 findings in `docs/ca/` and `ca_ES.po`, being fixed in issue #651). `scripts/i18n/lt_check.py` checks `docs/{ca,es}/**/*.md` (markdown-aware) and `i18n/{ca,es}_ES.po` (`msgstr` only) with the LanguageTool Premium API; `--since <ref>` reports only the lines/entries changed since that ref, `--text "..." --lang ca-ES` checks loose text. Credentials are personal (`~/.claude/languagetool.json`, never in the repo): without them the script says so and exits 0, so a colleague without a key is never blocked, and the pass then happens in the developer's release close review (see "Revisión del cierre" below). **How to apply:** whenever you write or change Catalan or Spanish text (translations, user manuals, the staff newsletter, slides/video text) and a key is available, run the check and fix every real finding before handing the text over; on the developer's machines a Claude Code `PostToolUse` hook does it automatically after each edit and returns the findings. Review each finding, don't apply suggestions blindly: a word that is correct but keeps being flagged (an acronym, a proper noun) goes in `scripts/i18n/lt_ignore.txt`, never a real error. Job titles go in lowercase in running text, as the IEC norm says ("cap d'estudis", "director", "professors"). Details: `docs/en/developers/tooling/languagetool.md`.

## Documentation structure

There are **two distinct categories** of documentation, for two different audiences — every new feature needs both, they are not alternatives:

- **Technical documentation** (`docs/en/developers/`): for developers reading the code. English only. Mermaid diagrams of hierarchy/relations, CRUD flow, access-control tables.
- **User documentation** (`docs/{en,ca,es}/<role>/`): manuals for the people who actually operate the feature in the running app — one folder per role (`admin`, `teachers`, `department_chiefs`, `tutors`, `secretary`, `head_of_studies`, `erasmus`, `families`, `quality`). Trilingual: every user doc needs a Catalan, Spanish and English version. A single feature can need more than one role's manual (e.g. a teacher-facing screen plus the admin config behind it) — see the Development workflow below for how to identify which roles apply.

Trilingual tree: English (`docs/en/`), Catalan (`docs/ca/`), Spanish (`docs/es/`).

```
docs/
├── assets/            # Shared images (all languages reference this)
│   ├── families/
│   └── tutors/
├── en/
│   ├── admin/         # [USER doc] Administrator manuals
│   ├── developers/    # [TECHNICAL doc] Mermaid diagrams, CRUD flow, access-control tables (English only)
│   ├── department_chiefs/  # [USER doc] Department/Seminar Chief manuals (organising absences, notices)
│   ├── erasmus/       # [USER doc] Erasmus+ team manuals (coordination, mobility technician)
│   ├── families/      # [USER doc] Family/student manuals
│   ├── head_of_studies/  # [USER doc] Head of Studies / Deputy / Director manuals
│   ├── quality/       # [USER doc] Quality coordination manuals (ISO 9001 system)
│   ├── secretary/      # [USER doc] Secretariat manuals
│   ├── teachers/       # [USER doc] Teacher manuals
│   └── tutors/         # [USER doc] Group tutor manuals
├── ca/  (same structure, minus developers/ — user docs only, no technical docs in Catalan)
└── es/  (same structure, minus developers/ — user docs only, no technical docs in Spanish)
```

Folder names are always in English regardless of the language tree (`teachers/`, not `professors/`; `secretary/`, not `secretaria/`), so paths stay consistent across `en/`, `ca/` and `es/` — only the file contents and index labels are translated.

Image references in markdown use relative paths: `../../assets/<section>/filename.png`

**Screenshots must never expose real personal data (2026-08-06).** A real-instance screenshot
(list views especially) very easily includes other visible rows/records in the background —
student/teacher names, e-mails, etc. — not just the one thing the screenshot is meant to
illustrate. Before saving any screenshot into `docs/assets/`:
- Crop to the specific dialog/region the manual step actually needs (e.g. just the modal, not the
  full-window screenshot behind it) — this is usually enough on its own to exclude any background
  list content, and improves the screenshot's focus as a side effect.
- If personal data still can't be fully excluded by cropping alone (it's inside the region that
  actually needs to be shown), blur/pixelate it before saving.
- If you cannot verify a screenshot is clean (e.g. you generated it via an automated flow and
  didn't actually look at the result), do not save/reference it — either inspect it yourself first
  (read the image back before treating the task as done), or tell the developer exactly which file
  and region needs redaction and let them decide, rather than publishing it as-is.
This applies regardless of source: a tour-driven capture, a manual `Read` of a screenshot file, or
anything the developer hands you directly. **When in doubt whether a screenshot still shows some
personal data — a crop or blur that might not fully cover it, a background element you're not
sure about — don't guess either way (neither "probably fine" nor discarding it yourself without
saying anything): ask the developer to look and decide.** This is the same rule as the bullet
above, stated again because it is the one most likely to get skipped under time pressure.

**How to actually take a screenshot (2026-09-16) — reuse the project's own mechanism, never a
fresh Playwright install or a hand-minted session.** Both a permanent doc screenshot (this
section) and a throwaway self-verification screenshot during development (see "Self-verify UI
before asking user" pattern) use the exact same mechanism: `tests/test_docs_screenshots.py`'s
`ChromeBrowser` (from `odoo.tests.common`) + its `_capture` helper — a `HttpCase`-based test that
authenticates as a fixture user, navigates to a URL, waits for a CSS selector, and clips a
screenshot of just that element to a PNG. This already exists and is proven safe; do not install
Playwright/chromium-cli, download a browser, or mint an Odoo session cookie by hand via `odoo
shell` — a session spent real effort re-inventing this on 2026-09-16 before the developer pointed
out the existing mechanism. It is also the *only* form a screenshot may take here: never attempt
anything that could capture the developer's own real desktop/screen — this container has no view
onto it, the developer is doing other things concurrently, and a past incident captured real
private conversations that way. `ChromeBrowser` never goes near that risk in the first place: it
only ever drives its own headless Chrome against the local Odoo test server, with fixtures created
inside a rolled-back test transaction (which is also what keeps a *doc* screenshot from showing
real data in the first place — see the personal-data rule above; fabricated names off a
`create_role_user`/`create_role_employee` (`tests/common.py`) fixture, never real production rows).
- **Permanent doc screenshot:** add a new `_capture(...)` call to `test_docs_screenshots.py`
  itself (or a new `TestDocsScreenshots`-style class if the fixtures are unrelated), following its
  own fixture-building conventions. Output lands in `/tmp/ems_doc_screenshots` (override via
  `EMS_SCREENSHOT_DIR`); copy the PNG into `docs/assets/` by hand afterward (the test runs as the
  `odoo` user, which has no write access to the repo).
- **Throwaway self-verification during dev:** write a temporary `tests/test_<topic>_verify_tmp.py`
  copying the same `ChromeBrowser`/`_capture` pattern, run it, `Read` the resulting PNG to actually
  look at it, then delete both the file and its screenshots once you're done — it never becomes a
  doc asset and was never meant to.
- **Either way, add `from . import <file>` to `tests/__init__.py`** or Odoo's test loader never
  discovers the class — it fails silently ("0 tests", no error), which is easy to mistake for a
  passing run.
- **Gotcha:** a class tagged `-standard` (as `test_docs_screenshots.py` is) can't be run via the
  plain `./test.sh ClassName` shorthand — Odoo's tag selector implicitly requires the `standard`
  tag for a bare class-name selector, so a `-standard` class silently matches "0 tests" that way
  (confirmed 2026-09-16; `test_docs_screenshots.py`'s own docstring instruction to run it as
  `./test.sh '/ems:TestDocsScreenshots'` does not actually work in this Odoo build). For a
  throwaway verification file, simplest fix is to just not tag it `-standard` (plain
  `@tagged('post_install', '-at_install')`, like the tour test classes). If `-standard` must stay,
  the raw `--test-tags='*/ems:ClassName'` invocation is needed instead (the `*` bypasses the
  implicit `standard` requirement) — that can't go through `test.sh`'s bare-classname shorthand, so
  call `odoo -d ems -u ems --test-enable --test-tags='*/ems:ClassName' --stop-after-init -c
  /etc/odoo/odoo.conf` directly, mirroring what `test.sh` itself runs.

**Documentation describes current behavior, not history (2026-09-15).** Both technical
(`docs/en/developers/`) and user (`docs/{en,ca,es}/<role>/`) documentation must describe the
system as it behaves *now* — never as an account of how it used to work or how an earlier design
iteration implemented it. Found during a close review the same day: a developer doc table
described `ems.authorization.partner_id`/`course_id` as "stored computes", a leftover from an
earlier draft of the design; the actual shipped implementation (plain fields populated in
`create()`/`write()`/an `@api.onchange`) was already correctly described in that feature's own PR
changelog text, just never back-ported into the doc itself.

*Exception — a short, explicit callout for a behavior change the user needs to know isn't their own
mistake:* when a change tightens previously-allowed behavior (a field becomes required, a value
becomes unique, an action becomes restricted), it's fine — and often helpful — to add a brief note
giving the version the change was introduced in, so a user who remembers the old behavior doesn't
mistake the new restriction for a bug or a mistake on their part. Developer's own example
(2026-09-15): a yellow callout box reading "La obligatorietat d'informar l'IDALU es va introduir a
la versió 18.0.0.25.0." The callout is a footnote, not the documentation's main description — the
surrounding prose must still state the current rule directly and plainly, not read like a
changelog entry.

## Manuals, guides and videos show what EMS really does (developer, 2026-12-05)

Everything a manual, guide, slide deck or video shows must come out of EMS: every grade, text,
state, colour, mark and example result. *"No queremos hacer una guía o manual que no sea fiel a lo
que realmente hace EMS."* **How to apply:**
- Never write an example's results by hand or from what the rules are expected to give: run the
  case in EMS (a throwaway test with fictitious data, or a screenshot of it) and copy what it shows,
  with its exact wording.
- This includes hand-built tables that imitate a screen (an HTML table in a guide): verify every
  cell against EMS.
- If what is asked differs from what EMS does today (a planned feature, a wished-for wording),
  don't write it as current behaviour: say so and ask, either to build it in EMS first or to
  document what EMS does now.
- Re-verify the existing examples whenever the behaviour they show changes.

## Optional tooling: qmd for searching `docs/` (2026-08-10)

[qmd](https://github.com/tobi/qmd) is a local, MIT-licensed hybrid search tool (BM25 + vector
+ LLM reranking, all on-device — no data leaves the machine, no API keys) that can index
`docs/` and expose an MCP server for "where is X documented?" style questions.

**This is opt-in per developer, not a project requirement.** It is not installed, configured,
or assumed to be present by default — nothing in this repo depends on it. It's mentioned here
purely so any Claude session opened on this repo knows the option exists and can offer to set
it up if the developer wants it, without anyone being forced to install anything.

**Where it actually helps, based on a real measurement of this project's own session history
(2026-08-10):** ~10.6% of all tool-result volume across this project's sessions was
documentation reads or doc-focused subagent dispatches; of that, the genuinely replaceable
slice (locating a fact across the doc corpus, as opposed to reading a file's current full
content because you're about to edit it) was estimated at roughly 3-6% of total tool-result
volume — modest, but real, and concentrated in exactly the "which doc covers this?" lookups
that recur throughout the Development workflow's D steps (Spec, Close) and DTON-era doc
audits.

**Where it does *not* help — confirmed, don't reach for it here:** Python/code search (grep/
Explore already give exact, deterministic matches; semantic similarity is a downgrade for
finding a symbol), merge conflict resolution (a git-history problem, not retrieval), test
output logs (ephemeral, want literal grep on a specific run, not a persistent semantic index),
and `changelog/` (the PR-delivery workflow always reads every file there in full and verbatim
— there's no "search a subset" step to accelerate, and the files are small already).

**If a developer wants to try it:** local install via Bun/Node (`bun install -g @tobilu/qmd` or
`npm install -g @tobilu/qmd`, Node ≥22 or Bun ≥1.0), then `qmd collection add ./docs --name
docs` + `qmd embed` (downloads ~2GB of local GGUF
models on first run), then register it as an MCP server in their own **user-level** Claude Code
config — not `.mcp.json` in this repo, so it stays each developer's individual choice and never
prompts a colleague who hasn't opted in. Install note (hit on this box): `bun install -g` can
produce an ABI mismatch between Bun's own `better-sqlite3` build and qmd's native `sqlite-vec`
extension — `npm install -g @tobilu/qmd` avoided it. The `qmd` launcher itself still requires a
real `node` binary on `$PATH` regardless of which package manager installed it (it re-execs into
`node`/`bun` based on which lockfile shipped in the installed package, and its shebang line is
`#!/usr/bin/env node`) — Bun alone, without Node also installed, is not enough to run it.

**GPU acceleration matters here — check before writing this off as too slow to use.** The MCP
server only exposes the hybrid `query` tool (BM25 + vector + LLM reranking) — not the lighter
CLI-only `search`/`vsearch` modes — so every MCP-driven lookup pays the full reranking cost.
Measured on this box (an Incus/LXC container on a Ryzen 5000-series laptop): CPU-only, a single
`query` call took **~2-3 minutes** (reranking 36 chunks on 6 CPU math cores) — impractical for
interactive use. After passing the host's integrated GPU into the container (`AMD Radeon
Graphics (RADV RENOIR)` via Vulkan) and rebuilding embeddings on the GPU pipeline
(`qmd embed --force` — needed once, since vectors computed under CPU vs GPU inference differ
enough at the bit level that `qmd doctor` flags them as stale), the *same* query with *identical*
top result and score dropped to **~6 seconds**. If running inside a container without a GPU
passed through, checking whether one can be added is worth doing before concluding qmd is too
slow to bother with via MCP.

- **Incus/LXD** (what this box uses): `incus config device add <instance-name> gpu gpu` (or
  `lxc config device add ...` on plain LXD) from the host, then restart the instance — this must
  be run by whoever manages the host, not from inside the container. Inside the container,
  once `/dev/dri/renderD1xx` appears, install `mesa-vulkan-drivers` + `vulkan-tools` (verify with
  `vulkaninfo --summary`) and re-run `qmd doctor` to confirm `device probe: GPU vulkan`.
- **Plain LXC:** add `lxc.cgroup2.devices.allow: c 226:* rwm` and
  `lxc.mount.entry: /dev/dri/renderD128 dev/dri/renderD128 none bind,optional,create=file` to the
  container's config file, then restart it.
- Not relevant on bare metal or a VM with GPU passthrough already configured — this step is
  specifically for containerized dev environments (LXC/LXD/Incus/Docker) where the GPU isn't
  visible to the container by default.

## Design plans live in the issue

A design plan for work that **hasn't been implemented yet** is written in the body of its GitHub
issue (a collapsed `<details>` block per plan when the body holds more than the plan), never as a
file in the repository: the issue body is the only source, so there is no second copy to drift
(developer, 2026-11-30; the former `plans/` folder was removed that day).

- State at the top whether it's still current: a plan can go stale as the surrounding code moves
  on between when it was written and when someone picks it up — say so explicitly rather than
  letting a reader assume it's up to date.
- Cross-reference a plan by its issue number (`#NNN`), in code comments and docs too.
- It is not documentation of shipped behaviour: once the work lands, fold anything still relevant
  into `docs/en/developers/` + `docs/{en,ca,es}/<role>/`, which are then authoritative.
- Editing an issue's text follows "Editing an issue's text" below.

## Data folder conventions

The `data/` directory has three subfolders with different ID ownership semantics:

| Folder | ID prefix | Owned by | Survives EMS upgrade? |
|--------|-----------|----------|-----------------------|
| `data/main/` | `ems.` | EMS module | No — Odoo deletes on upgrade if removed from manifest |
| `data/cat/` | `ems.` | EMS module | No |
| `data/custom/` | `__import__.` | The centre (not EMS) | Yes — Odoo never deletes `__import__` records during module upgrades |

**Rule:** every record `id` in `data/custom/` must use the `__import__.` prefix. Records in `data/main/` and `data/cat/` must use `ems.` (or no prefix, which Odoo expands to `ems.` automatically).

**Exception — overriding a native Odoo record:** when a `data/custom/` record's `id` deliberately matches the XML ID of a record already shipped by a native Odoo module (e.g. `hr.dep_administration`, the default "Administration" department from the `hr` module, deactivated in `data/custom/hr.department.csv` instead of replaced), keep that module's own prefix (`hr.`, `base.`, etc.) instead of `__import__.`. Using `__import__.` there would create a *new* record instead of overriding the existing one.

This exception is the only case where a non-`__import__.` prefix in `data/custom/` is correct — everywhere else it's a bug. In particular `data/custom/` never re-declares a `data/cat/` record to extend it (it used to, to add the centre's subjects to a study's `subject_ids`; since issue #573 each subject row carries its own `study_ids` instead, see below).

**Why `__import__`?** When Odoo stores a record with a fully-qualified ID whose module part is `__import__`, it is not associated with any installable module. This means removing the corresponding line from the manifest — or upgrading EMS — will never cause Odoo to delete that record. This is the same behaviour as data imported via the Odoo UI CSV importer, which also assigns `__import__.*` IDs.

**Precise mechanism, verified empirically 2026-07-30 (removed a row from an already-`__import__.`-prefixed CSV, ran `./upgrade.sh`, confirmed the DB record survived untouched; re-added the row, confirmed it re-linked to the same record, no duplicate) and by reading `odoo/addons/base/models/ir_model.py::_process_end`** — the method Odoo calls at the end of every module load to delete records whose xmlid vanished from the reloaded data:
```sql
SELECT ... FROM ir_model_data
WHERE module IN %(modules_being_processed)s AND COALESCE(noupdate, false) != true ...
```
Two independent conditions gate deletion, both need to hold: **(1)** the record's `ir_model_data.module` must be one of the modules actually being installed/updated in this run (e.g. `('ems',)`) — `__import__` is never in that set, so a `__import__`-owned record is never even a *candidate* for this cleanup, full stop, regardless of `noupdate`; **(2)** even for a module-owned record, `noupdate=True` also independently exempts it from deletion. This means deletion-safety and update-safety are two genuinely separate mechanisms that happen to both be governed by columns on the same `ir_model_data` row: `module='__import__'` is what makes a `data/custom/` record here survive being removed from its CSV file entirely; `noupdate` decides whether its *field values* keep tracking the file while the record itself still exists (they don't: `data/custom/` records are frozen, see below). **Removing a row from a `data/custom/` CSV and running `./upgrade.sh` does *not* delete the corresponding record.** If a record genuinely needs to be deleted, that has to be done explicitly (a migration script, or by hand) — the file alone can't do it once a record is `__import__`-owned.

**Rule — author new `data/` records as CSV, not XML, wherever the model allows it.** This is what makes the `__import__.` prefix rule above achievable at all (see the hard limitation below) — an XML `<record>` in `data/custom/` can *never* get a real `__import__.` id, so starting a new centre-specific dataset in XML guarantees this exact gap has to be paid down again later. Applies to teammates too, not just AI-assisted changes. CSV is only unusable for a genuine, confirmed technical reason (see the two confirmed blockers just below) — if in doubt whether a new dataset hits one of them, check first rather than defaulting to XML out of habit.

**Hard limitation #1 — `__import__.` only works in CSV, not XML `<record>` tags:** Odoo's XML data loader (`odoo/tools/convert.py::_test_xml_id`) unconditionally rejects any `<record id="module.name">` whose module isn't an *actually installed* Odoo module, and `__import__` never is — this raises `AssertionError: The ID "__import__.xxx" refers to an uninstalled module` and aborts the entire file's load. `__import__` is only accepted by the CSV/`load()` import path (`odoo/models.py`), which is why the UI CSV importer and CSV data files can use it but a `data/custom/*.xml` file cannot. There is no XML-side workaround for this one — a one2many populated inline via `eval="[(0, 0, {...})]"` (e.g. `ems.planning`'s `planning_outcome_ids`) needs a **separate related CSV file** (one row per child record, referencing its parent by id) instead of a 1:1 XML→CSV transliteration; CSV's `load()` path has no inline-eval equivalent. Don't attempt `id="__import__.xxx"` in a `<record>` tag — verify with `./upgrade.sh` after any id-prefix change in `data/custom/`.

**Confirmed real, remaining CSV-incompatible case — a field resolved via `search=`, not a static `ref=`.** `<field name="..." search="[(...)]"/>` runs an arbitrary domain lookup at load time to resolve a many2one that has no external id of its own (e.g. `data/custom/ccff/ems_enrollment_template_opt.xml`'s `product_id`, resolved via `[('product_tmpl_id.ems_subject_ids', '=', ref('__import__.subject_OPTn'))]` because the `product.product` variant is auto-generated by `ems.subject` and never gets its own xmlid). CSV's `load()` only supports a static `field/id` external-id reference or a plain value — there's no domain-search equivalent, and minting a brand-new xmlid for the resolved record doesn't fully work around it either: that new xmlid would have to exist *before* this CSV loads (it's what the row references), but it can only be created by code that itself needs the earlier-loaded data already in place — a chicken-and-egg ordering problem with no clean fix via `post_init_hook` (which runs after all data, too late for a file that references the id it would create). Files that only use `search=` for this reason stay in XML, without a `__import__.` id, as a deliberate, confirmed exception — not a gap to keep re-litigating; a real fix would need product-level changes (e.g. `ems.subject`'s own create() logic assigning its generated product an xmlid at creation time), out of scope for a `data/` format conversion.

**`data/custom/` is seeded once and then frozen; `data/cat/` always applies (issue #573, agreed with Fer 2026-10-09).** A `data/custom/` CSV creates each record the first time it loads and never updates it again: from then on the centre maintains it through the running app (renaming a group or a classroom, rebalancing a planning's weights, editing or creating a subject of its own), and no upgrade reverts that. `data/cat/` is the opposite: EMS's official catalog (`noupdate=False`) is re-applied on every upgrade. Before this, `data/custom/` was resynced on every upgrade except a hand-kept list of "living" models (`ems.group`, `ems.planning`, `ems.planning_outcome`, `ems.space`, each added after an upgrade had reverted real edits).

**How it works:** CSV can never carry `noupdate=True` via the file itself (see below), so `res.company._ems_freeze_living_custom_data()`, called from `_register_hook()` on every server start, sets `ir_model_data.noupdate=True` on every `__import__` record, whatever its model. A new row added to a CSV later is still created by the next upgrade and frozen at the following start. Records imported through the app are `__import__` too and get frozen as well, harmlessly: an import from the app updates a record whatever its flag. Details: `docs/en/developers/shared/data_loading.md`.

**How to apply:** to change a `data/custom/` record that already exists, edit it in the app or write a migration; editing its CSV row only reaches installations created afterwards (do edit it too, so a clean install gets the right value). A migration must correct the record in place, never delete and recreate it (the CSV would create it again). A new row needs nothing special.

**The subject-study link is declared on the subject's side, never the study's.** A many2many CSV column is loaded as "replace the whole list", so a study row listing `subject_ids` unlinked, on every upgrade, any subject the centre had added to that study from the app. Each `ems.subject.csv` row carries `study_ids:id` instead: `data/cat/ems.subject.csv` restores the official subjects' studies on every upgrade, `data/custom/{eso,btx,ccff}/ems.subject.csv` set them when the centre's subject is created, and nothing touches a subject created by hand. `data/cat/ems.study.csv` has no subject column and `data/custom/` has no study file. Same reasoning for any future many2many between catalog and centre data: put the column on the centre's side.

**CSV cannot actually be marked `noupdate=True` in this Odoo version — that's exclusive to XML.** An earlier version of this note claimed the deprecated `init_xml` manifest key gives a CSV file `noupdate=True`; that was wrong and has been corrected after a live test (2026-07-30, `data/custom/res.partner.category-<probe>.csv` listed under `'init_xml': [...]`, ran `./upgrade.sh`) showed the file never even loaded — no "loading ems/..." log line, record never created. Root cause, confirmed by reading the actual installed `odoo/modules/loading.py::load_data._get_files_of_kind`: `keys = ['init_xml', 'update_xml', 'data']` is set inside an `elif kind == 'data':` branch, but the very next line, `if isinstance(kind, str): keys = [kind]`, is a **separate, unconditional `if`, not an `elif`** — since `kind` is always a plain string, this second `if` always fires and silently overwrites `keys` back down to just `['data']`, discarding the `init_xml`/`update_xml` merge entirely. Files listed under `init_xml`/`update_xml` are therefore never read at all during the normal 'data' load phase in this Odoo build, regardless of noupdate — apparent dead code, not a working (if deprecated) mechanism. The only manifest key that actually produces `noupdate=True` is `demo` — semantically wrong for real config (demo data is optional, skipped entirely with `--without-demo`, and conceptually sample data, not a centre's real configuration). **Practical conclusion: if a `data/custom/` (or any EMS) CSV record genuinely needs `noupdate=True` protection, there is no clean file-based way to get it — the only options are (a) keep it XML, or (b) set `ir_model_data.noupdate=True` directly via a migration script**, bypassing the file-loading mechanism's noupdate handling entirely (not something to reach for casually, since it also means the file's own content stops being an honest description of what the record actually does on upgrade).

**Critical, easy-to-miss detail when converting an existing `noupdate="1"` XML file to CSV: the file's load-time `noupdate` context is not what decides whether an *already-existing* record gets updated — `ir_model_data.noupdate`, a value stored per-record at the time it was first created, is.** Confirmed empirically 2026-07-30 (edited a value in an already-`__import__.`-renamed CSV row and ran a plain `./upgrade.sh`; nothing changed) and by reading `odoo/models.py::_load_records`: `if not (update and d_noupdate): to_update.append(data)` reads `d_noupdate` from the **existing** `ir_model_data` row, not from the noupdate the calling file was loaded with. A record originally created under `<data noupdate="1">` XML has `True` permanently baked into that stored column — converting its file to CSV and even renaming its `module` to `__import__` changes nothing about whether it gets updated, because the stored flag still says "don't touch me." **A rename migration must explicitly clear it**: `UPDATE ir_model_data SET module = '__import__', noupdate = FALSE WHERE ...` — not just the module column (see `migrations/18.0.0.22.0/pre-migrate.py::_rename_data_custom_xmlid_ownership` for the fixed pattern; the earlier `18.0.0.19.1` rename for `ems.group`/`crm.team` didn't need this because those files were always plain CSV, never noupdate=1 XML, so their stored flag was already `False`). Verify with the same empirical test used here — change a value in the converted CSV, run a plain `./upgrade.sh` (no version forcing), confirm the DB actually picked it up — rather than trusting that "it's CSV now" is sufficient on its own.

**Gotcha confirmed while converting `ems.course.xml`: a legacy NULL boolean can't self-heal via CSV resync.** A Boolean field added to a model *after* some rows already existed leaves those rows' column raw SQL NULL forever, unless something explicitly backfills it — Odoo's own `Boolean.convert_to_cache` does `bool(None) == False`, so the ORM (including the CSV loader's own read-current-value-before-deciding-to-write step) can never tell a legacy NULL apart from a real `False`. Converting the file from `noupdate="1"` XML to `noupdate=False` CSV does **not** fix this on its own: the loader sees "current value False (really NULL), desired value False" as no change and skips the `write()`, so the NULL survives every future upgrade untouched — confirmed on `ems_course.is_enrollment_default` (one legacy row, backfilled explicitly via `migrations/18.0.0.22.0/post-migrate.py::_backfill_null_course_enrollment_default`, not something the format conversion itself could resolve). Before converting any `noupdate="1"` file whose model has Boolean fields, spot-check `col IS NULL` (not just the ORM-friendly `SELECT col`, which masks it) on the existing production data and add an explicit one-time SQL backfill in the same migration if any legacy NULLs turn up.

**Fields that are live application state are never a data-file column.** A field a running EMS instance mutates itself as part of normal operation (e.g. `ems.course.is_current`/`is_enrollment_default`, flipped by `res.company._sync_current_course_flag()`, or `ir.sequence.number_next_actual`) must not be seeded from a file that is re-applied (`data/cat/`, `data/main/`), or every upgrade breaks that operation. Seed its initial value, if not the model's plain default, via a one-time `post_init_hook`/migration write (see "Migrations" below).

**Deciding `noupdate=True` vs `False` for `data/main/`/`data/cat/` (EMS's own data, not `data/custom/`'s centre config): default to `False` — EMS owns its data and should keep improving it. `noupdate=True` is the exception, earned per record, not a default courtesy** — and being Odoo-native vs EMS-authored has no bearing on the decision either way (Odoo's own official docs leave this entirely to each module's judgment, and Odoo core itself is inconsistent about it). The actual test, and worked examples (`ems.schedule_framework_default.xml` genuinely earns `noupdate=True`; `ems.mail_activity_type.xml`/`res.partner.category.xml` don't): see `docs/en/developers/shared/data_loading.md`'s "Deciding `noupdate=True` vs `False`" section.

**Language of the data itself: Catalan, verbatim - `.po` translation can never reach a `data/custom/`
record (2026-09-20).** The "English is the source language" rule in "Coding standards" is about *module
strings* (`_()`, `_t()`, view `string=`), not about the content of `data/` records. A record owned by
`__import__` is invisible to the translation pipeline: `TranslationModuleReader._export_translatable_records`
(`odoo/tools/translate.py`) selects `ir_model_data` rows with `module = ANY(<modules being exported>)`, and
`__import__` is never in that set, so such a record is neither exported to nor matched from `i18n/*.po`. The
value a CSV writes lands as the `en_US` key of the jsonb field and is therefore what **every** reader sees,
in every language, with no second place to put a translation. Since the centre's working language is
Catalan, a `data/custom/` CSV carries the centre's own Catalan wording directly, copied verbatim from
whatever document is the real source of truth (a controlled quality document, the curriculum decree, the
authorization text) - typos included, when the registry has to match what an auditor or a family reads in
the original. This is what `data/cat/ems.study.csv`, `ems.subject.csv`, `ems.outcome.csv` and
`data/custom/ems.authorization.template.csv` have always done. **How to apply:** never seed
institutional content in English "to be translated later", and never write a production step that says
"translate these N names from the interface" - that step is unversioned, has to be repeated on every
environment, and is exactly the gap found on 2026-09-20 in the quality module's phase 1 and 2 seeds (120
names in English, with a manual translation step in the deployment guide). `hr.department.csv` is the one
pre-existing exception, translated from the UI ([[project_department_names_ui_translation]]); it is a
leftover, not a pattern to copy.

**Careful when *changing* the text of an already-seeded `data/custom/` record:** every `__import__`
record is frozen (see "`data/custom/` is seeded once and then frozen" above), so editing its CSV row
changes nothing on an upgrade of an existing installation. Correct the record in the app or with a
migration, and edit the CSV row too so a clean install gets the same text; say so in the production
guide, since a deploy that merely loads the new CSV will not pick the change up either.

**Load order:** always list files so that referenced records are declared before the files that reference them (e.g. `data/cat/ems.study.csv` before every `ems.subject.csv`, whose `study_ids` reference the studies).

## Migrations

**A data fix is a migration, never a query run by hand (developer, 2026-09-28).** Fixing something directly in this dev database (psql, `odoo shell`) fixes nothing that matters: production only changes through what ships with the module, i.e. a `migrations/<version>/{pre,post}-migrate.py` (plus the `post_init_hook` equivalent below, for clean installs). Direct queries are fine for investigating; the fix itself always goes in a migration, tested here with `./upgrade.sh` (which runs it) so it is proven before it reaches production.

**Every change must work on both paths: a brand-new clean install and an upgrade of an already-existing installation.** These are two different Odoo code paths and neither implies the other:
- **Clean install** (`-i ems` on a database that has never had EMS): manifest `data`/`demo` files load, then `post_init_hook` (defined in `__init__.py`) runs once. Migration scripts under `migrations/` never run on a clean install — there is no "previous version" to migrate from.
- **Upgrade of an existing install** (`-u ems`, what `./upgrade.sh` runs): `pre-migrate.py`/`post-migrate.py` under `migrations/<version>/` run (only if the module's stored version differs from the manifest's), then `data` files reload. `post_init_hook` does **not** run again on upgrade — it already ran when that installation was first created.
- Any one-time setup action that isn't captured by a versioned data file (e.g. enabling a PostgreSQL extension, backfilling a column, deduplicating rows) needs **both**: the logic in `post_init_hook` for installations created from now on, and the equivalent in a `migrations/<version>/post-migrate.py` (or `pre-migrate.py`, see below) for installations that already exist and will upgrade into this version. Skipping either one means one class of environment silently never gets the fix — see `_backfill_default_schedule_framework`/`_enable_unaccent_extension` in `__init__.py` alongside their `migrations/18.0.0.20.0`, `18.0.0.21.0`, `18.0.0.22.0` `post-migrate.py` counterparts for the established pattern.
- When testing locally, remember `./upgrade.sh` only exercises the upgrade path (this box already has EMS installed) — it never re-runs `post_init_hook`. Verifying the clean-install path requires actually installing on a fresh database (or at minimum, code review confirming the same logic exists in both places).

Any change that alters or renames something Odoo identifies by **XML ID** — records, fields backing a reified view, etc. — on an environment where that XML ID may already exist in production (i.e. it isn't brand new in this branch) must ship with a migration script under `migrations/<version>/{pre,post}-migrate.py`, following the existing examples in that folder (e.g. `migrations/18.0.0.18.0/pre-migrate.py`, which renames `ems.level` view/action/menu XML IDs via `UPDATE ir_model_data`).

**Why:** renaming an XML ID in the source (e.g. `security/groups.xml`'s `<record id="group_admin">` → `<record id="group_academic_admin">`) without a matching migration means Odoo won't find the old ID on upgrade, creates a brand-new record for the new ID, and can leave the original record — along with any data attached to it in production (e.g. a `res.groups` with real users assigned) — orphaned or deleted. Applying the fix by hand in one environment (e.g. via `odoo shell`, as done for `group_admin` → `group_academic_admin`) does **not** carry over to other environments; production still needs the migration script to apply the same fix when it upgrades.

**How to apply:** before renaming/removing an XML ID, check whether it already exists in the target production database (assume yes unless the record was introduced earlier in the same unreleased branch). If so, add a `pre-migrate.py` under `migrations/<manifest version>/` that renames it at the DB level (`UPDATE ir_model_data SET name = '<new>' WHERE module = 'ems' AND name = '<old>'`) before the module's data files reload. Use `pre-migrate` (not `post-migrate`) so the rename happens before Odoo's data loader tries to resolve the new ID. Never bump the manifest version yourself to create the migration folder — per the rule above, propose it and wait for user go-ahead first.

**`pre-migrate.py` vs `post-migrate.py` — know what exists at each point:** `pre-migrate` runs *before* Odoo syncs the module's schema/data for this version (new columns/tables from the model definitions do not exist yet; XML data from `data/`/`views/` has not reloaded yet). `post-migrate` runs *after* — schema and data are already in their new-version state. Concretely:
- A column backing a field **introduced in this same version** does not exist during `pre-migrate` — referencing it there fails with `UndefinedColumn`/`column "..." does not exist`. Any backfill of a new field (e.g. seeding a new required field before Odoo enforces `NOT NULL`) belongs in **`post-migrate`**, never `pre-migrate` — "before the constraint is enforced" refers to Odoo's own internal ALTER TABLE step, which already happens automatically between pre and post; it is not an instruction to run the backfill as early as possible.
- Renaming an **existing** XML ID (the case above) belongs in **`pre-migrate`**, precisely because it must happen before the data loader tries to resolve the new name against old data — the opposite situation from a brand-new field.
- Rule of thumb: if the migration script references a field/column/table that is *new* in this version's models, it goes in `post-migrate`. If it operates on something that already existed before this version (renames, data transforms on pre-existing columns), it goes in `pre-migrate`.
- **Refinement, confirmed empirically 2026-09-06:** the rule of thumb above assumes plain `cr.execute()`. A script that instead builds an `env = api.Environment(cr, SUPERUSER_ID, {})` and reads/writes through the ORM (field access, `action_archive()`, any model method) needs **`post-migrate`** even when every field it touches is old, pre-existing schema — confirmed by `migrations/18.0.0.23.4/post-migrate.py`'s `_archive_departed_teacher_calendars` (a data-consistency backfill on `hr.employee.active`/`resource.calendar.employee_id`/`active`, none of them new that version) failing in `pre-migrate` with `AttributeError: 'resource.calendar' object has no attribute 'employee_id'` — the registry `pre-migrate` scripts run against isn't fully set up yet, even for a field that's been in the model for months. Only a script using raw SQL throughout (like the XML-ID rename above) can safely live in `pre-migrate`; the moment ORM access is needed, use `post-migrate` regardless of column age.
- Test this locally with `./upgrade.sh` from the actual pre-upgrade DB state before shipping — a migration script that only gets exercised for the first time in production is exactly how this class of bug (`migrations/18.0.0.20.0/pre-migrate.py` initially referencing the new `default_schedule_framework_id` column) reached production undetected: the `/deploy-check` dry-run that should have caught it never actually loaded the `ems` module at all due to an unrelated bug in `deploy-check.yml`'s `addons_path` — don't rely on `/deploy-check` alone; a clean upgrade there is not proof the migration scripts ran.

**Merging/rebasing across branches that each add migration scripts:** when two branches developed in parallel each add a `migrations/<version>/{pre,post}-migrate.py`, a naive merge can silently strand one branch's script in an already-released version folder instead of the current unreleased one (exactly what happened when `migrations/18.0.0.20.1/post-migrate.py` was added by a feature branch merged after `18.0.0.20.1` had already been tagged/released — the script would never run on any environment that had already upgraded past that tag). Before finishing any merge that touches `migrations/`: (1) check `git tag` for the most recent released version and confirm every new/changed migration script lives under a version folder *higher* than that tag; (2) if two branches each created their own `migrations/<same-current-version>/{pre,post}-migrate.py`, merge their `migrate()` bodies into one file (e.g. as separate helper functions called from a single `migrate()`) rather than keeping duplicate files or silently dropping one side's script — Odoo only runs one `pre-migrate.py`/`post-migrate.py` per version folder.

**A release ships only migration folders for versions that will exist (developer, 2026-11-02).** When preparing a release, every migration folder an integrated branch created for a version that won't be released (e.g. `18.0.0.43.1`, when the release is `18.0.0.44.0`) is folded into the release version's folder: move its helper functions into that folder's `pre-migrate.py`/`post-migrate.py` (same kind, pre into pre, post into post), call them from its single `migrate()`, and delete the stray folder. Odoo would run it anyway (it runs every folder between the installed and the new version), but the developer considers it an inconsistency: *"no existirá la 43.1 sino la 44"*. Keep the original call order (lower version first), check the changelog doesn't still name the old path, and exercise the merged script before pushing.

## Resolving merge conflicts

When resolving a merge conflict, never pick a side (ours/theirs) blindly. Before resolving each conflicted hunk:

- Inspect the commit tree around the conflict (`git log --graph --oneline` for both branches, `git log <branch>..<other-branch>`, `git diff`/`git show` on the relevant commits) to understand what each side actually changed and why.
- Confirm the resolution keeps every change from both sides that is still relevant — don't silently drop a change just because it's on the losing side of a textual conflict.
- If, after this review, it's still unclear which change should prevail or how to combine them, ask the user instead of guessing.

## DTON cleaning methodology (historical — retroactive backlog completed 2026-07-29)

This was the retroactive code-quality process applied model by model, one phase at a time
(tracked in memory as `project_dton_rollout_roadmap`), followed by a refactor/test-
optimization pass (`project_post_dton_refactor_roadmap`). **Every model in EMS now has DTON
applied — there is no backlog left.** This section is kept so the D/T/O/N terminology below
stays defined and so the history is discoverable; the trigger rule it used to carry ("apply
DTON to any not-yet-covered model you're about to touch") has no live targets anymore. Going
forward, use the **Development workflow** below for both new models and changes to existing
ones — it already folds D/T/O/N into a single cycle and doesn't need a separate retroactive
pass to catch up to.

1. **D — Diagrams:** Technical docs in English (`docs/en/developers/`) with Mermaid diagrams; user docs in all three languages, one file per role that actually interacts with the feature (`docs/{en,ca,es}/<role>/`, where `<role>` is `admin`, `teachers`, `department_chiefs`, `tutors`, `secretary`, `head_of_studies`, `erasmus`, `families` or `quality` — not only `admin/`; a feature can be relevant to more than one role and then needs a doc file under each).
2. **T — Testing:** Backend `TransactionCase` tests + browser tour test. The tour must exercise **every view where the model's data is actually rendered**, not just its own canonical list/kanban/form action — a clean `./upgrade.sh` and passing `TransactionCase` tests only prove the arch loads and the model's logic works; neither renders anything in a browser, so neither catches a client-side (OWL template, widget) crash. Concretely, check for and cover:
   - The model's own primary list/kanban/form views (the ones reachable from its normal menu).
   - Any **secondary view** for the same model reachable only via a different action (e.g. a kanban view inherited/overridden separately from the model's main list+form action) — these are easy to forget precisely because they're not in the model's own menu.
   - Any **other model's view that embeds this model's fields** — a `many2many_tags`/custom widget showing this model's records on a *different* model's form or kanban (e.g. `ems.role` colors rendered as badges on `hr.employee`'s form), a related/computed field surfacing this model's data elsewhere, etc. Grep for the model's name and its fields across `views/` before assuming the model's own screens are the full picture.
3. **O — Optimization:** `_order`, `_sql_constraints`, view fixes, computed field guards, refactoring, cleaner and simple code.
4. **N — Normalization:** Apply Odoo v18 official coding guidelines.

Gate O and N with `./test.sh TestClassName` for the model being cleaned (see "The full test suite is slow" above); leave the full, unscoped `./test.sh` to CI (see "Never run the full, unscoped `./test.sh` on a development branch" above).

## Development workflow (TDD + DTON)

The standard workflow for **any** change — a brand-new model/feature, or a modification to an
already-DTON-compliant one — so it arrives (or stays) DTON-compliant instead of needing a
separate cleanup pass later. It is TDD's Red-Green-Refactor cycle, with D/O/N slotted into it —
no separate process to remember, and no distinction between "new" and "existing" beyond
whether Spec/Red start from a blank file or a diff:

1. **Spec (before Red) — D:** Before any test or code, stub or update `docs/en/developers/<area>/<model>.md` (Mermaid diagram of hierarchy/relations, CRUD flow, access-control table) with the requirements this change needs to cover. From that access-control table, identify **every role that will actually use the feature** (`admin`, `teachers`, `department_chiefs`, `tutors`, `secretary`, `head_of_studies`, `erasmus`, `families`, `quality` — a feature is frequently relevant to more than one, e.g. a teacher-facing grading screen plus an admin config screen) and stub or update one `docs/{en,ca,es}/<role>/<model>.md` per role identified, not just `admin/`. These stubs are the acceptance criteria for the cycle below.
2. **Red — T:** Write or adapt `tests/test_<model>.py` (`TransactionCase`) and the tour (`static/tests/tours/<model>_tour.js` + `tests/test_<model>_tour.py`) for the behavior this change needs — before writing the implementation. The tour is the default, not an optional extra; skip it only for a model with no UI surface at all (pure backend/abstract model, never rendered in any view). The tour must cover every view the model's data ends up in, including secondary views under a different action and any embedding in another model's view — not only the model's own screen. **This applies just as much to a change on an already-DTON'd model as to a brand-new one** — found the hard way (2026-07-30): a checkbox-to-radio widget change on `ems.limesurvey_block` was initially shipped without a tour ("no tour exists for this view" was treated as a reason to move on, not as the gap it was); the developer had to ask "¿no haría falta un tour para comprobar que abrir esta vista no falla?" before one got added — and it caught real, non-trivial bugs in the process (`select` on a plain `<select>` doesn't work the way it looks like it should, since Odoo's `SelectionField` JSON-stringifies the option `value` attribute — use `selectByLabel` instead; a `widget="code"` field is an Ace editor, not a plain `<textarea>`, and needs `ace.edit(anchor).setValue(...)` in a custom `run()`, not the generic `edit` action). `./upgrade.sh` succeeding only proves the view's XML is structurally valid (fields exist, widgets are compatible with the field type) — it proves nothing about whether the page actually renders or a click actually works in a real browser. `./test.sh TestClassName` (scoped to the relevant test class) must fail. **Log in as the least-privileged role that should have access to the screen, not `admin` by default** — from the Spec step's access-control table, using `create_role_user`/`create_role_employee` (`tests/common.py`), not `admin`/an `hr.group_hr_user`-implying role. Admin login is only justified when the feature genuinely is admin/`academic_admin`-only by design. Found the hard way (issue #434, 2026-09-10): 78 of 89 existing tours logged in as admin or a role implying `hr.group_hr_user`, so a widget's field *dependency* bypassing the view's group-based arch stripping reached production unnoticed — every existing employee tour happened to be run by someone the bug couldn't affect. If the action under test exposes more than one `view_mode` (kanban+list+form, etc.), the tour must visit each view type at least once, not only whichever renders first — the #434 bug broke the kanban specifically while the list view of the same action was fine.
3. **Green — T:** Write the minimum code to pass: `models/<area>/<model>.py`, `security/ir.model.access.csv` (+ `security/rules/*.xml` if needed), `views/<area>/<model>/{form,list,menu}.xml`, manifest bump. `./test.sh TestClassName` must pass. If a new validation/constraint conflicts with an existing test, don't relax the new check to fit the test on assumption alone — see "Full-scenario exploration before implementing" in Coding standards above.
4. **Refactor — O:** In the same cycle, not as a later pass: add `_order`, `_sql_constraints`, computed field guards, view fixes for *this* model. Also check for **cross-cutting duplication** while you're here — the same shape of code (or test fixture/mock boilerplate) hand-written in more than one file is worth extracting into a shared helper (`ems.base` for production code, `tests/common.py` for test utilities) rather than left copy-pasted; this is exactly how the same escaping bug got independently found and fixed five times before `EmsBase.build_html_list` existed. Don't go looking for unrelated duplication elsewhere in the codebase on every change — but if this change's own work reveals an existing duplicate, fold the extraction into this same cycle instead of deferring it.
5. **Normalize — N:** Apply the Odoo v18 coding guidelines from the "Coding standards" section above — model attribute order, alphabetical imports, f-strings, loop variable naming, translatable literals, no shadowed builtins. Run `pylint --disable=all --enable=redefined-builtin` on the files you touched (see "Coding standards" above for the full command) — cheap, and this exact bug class (`list`, `type`, `datetime`, `bytes`/`hash` shadowing builtins) has recurred often enough to be worth a mechanical check rather than relying on reading alone.
6. **Gate:** `./upgrade.sh` and `./test.sh TestClassName` after each Red-Green-Refactor-Normalize cycle (see "The full test suite is slow" above — don't reach for the unscoped `./test.sh` here).
7. **Close — D:** For every role identified in the Spec step, fill in (or update) the three language versions of that role's user doc (`docs/{en,ca,es}/<role>/<model>.md`) — this is a mandatory deliverable of every change with a user-facing effect, not an optional extra to be requested separately; skipping it because the change "isn't for admins" is the most common way this step gets missed. Also update the role's `index.md` to link the manual if it's new. Add the new/changed strings' real Catalan/Spanish translations to `i18n/ca_ES.po` and `i18n/es_ES.po` (see "All literals must be translatable" above — wrapping in `_()`/`_t()` during Green/Refactor is not enough on its own), and reconcile the developer doc's diagram if the implementation diverged from the initial spec during the cycle. The full, unscoped `./test.sh` is not part of Close on a development branch: CI runs it before merge (see "Never run the full, unscoped `./test.sh` on a development branch" above). Then deliver the PR changelog summary described below — it's part of Close, not a separate ask. Before handing the issue over (Ready to merge), run the quality audit in "Quality audit when closing" below.

   **Defer the full user-doc pass — and especially screenshots — while the feature is still under active design iteration in the same conversation (developer feedback 2026-08-10):** found while doing exactly this on the working-schedules import wizard — several small, still-evolving design tweaks in a row (a screen's position, its name, its own technical `state` key, then per-screen intro text) each triggered their own full Close step, rewriting the same admin-manual prose repeatedly for what was really one feature the developer hadn't yet confirmed as final. Screenshots are the expensive part to redo (capture, crop, verify no personal data leaked, re-crop); prose is cheaper but still wasted effort when the next message changes the same paragraph again. **How to apply:** keep the Spec-time *stub* current every cycle (already the rule above, and cheap either way), and keep the developer-facing English dev doc (`docs/en/developers/...`) current every cycle too (plain text, no screenshots, and it's the running record of *why*, needed to explain each iteration's own reasoning while it's still fresh) — but hold off writing the *full* three-language user-doc content and any screenshots until the developer actually confirms the feature has reached its final shape (a clear signal like "ya está", or simply moving on to unrelated work without more tweaks), then do one real Close pass covering everything that changed since the stub. If a change is genuinely a one-shot (no back-and-forth expected), there's no "still iterating" state to wait out — do the full Close immediately as before. When unsure whether more iteration is coming, ask rather than guessing which side to default to.

   **Track every deferred Close-step obligation proactively once it's been deferred — don't rely on being reminded (developer feedback 2026-08-11):** deferring the screenshot/full-doc pass above (or, on a release branch, the full unscoped `./test.sh` gate) to "later, once confirmed," is fine — but once deferred, it must stay tracked as a live, explicit item (e.g. via the `TodoWrite` tool) for the rest of the session, not just left as prose inside this file or a memory/plan file to be re-discovered later. Real incident: after finishing a feature (a new wizard screen, tested and working), the developer asked "¿qué nos queda de este trabajo?" — the answer covered an unrelated plan-file audit but omitted that the full test gate had never been run and the screenshot-inclusive doc close was still outstanding, both already known to be deferred. The developer had to point out both themselves: *"te has olvidado de lo que quedaba pendiente... que esto no vuelva a pasar, por favor. Si te pregunto que queda pendiente, deberías saberlo si esto ya se ha hecho o no."* **How to apply:** the moment a Close-step item is deliberately deferred, add it to the todo list right then, not after the fact. When asked "what's left/pending" in any phrasing, check that tracked state first, before answering from memory/plan files alone — the answer should reflect what you already know is outstanding, not require the developer to notice a gap you already knew about.

## Quality audit when closing (developer, 2026-10-21)

Closing work is not only docs, translations and green tests: the code and the tests it leaves behind
must be clean. Every close runs this audit over everything the work changed: closing an issue
("completa/cierra la issue", the Close step above) and the "revisión del cierre" of a release PR
(below), whether or not the developer asks for it. Found the hard way on issue #659: after several
design iterations the code had piled up a convoluted post-processing step (which also hid a real bug),
duplicated logic on server and client, two UIs for the same thing, redundant tests and no tests for the
most complex branch, and only an audit the developer happened to ask for caught it (*"Si no te lo llego
a pedir, estaríamos metiendo código sucio en el proyecto"*).

**What it looks at, in the changed code (and what it touches directly):**
- Refactoring: duplicated logic (server and client), code that grew convoluted through iterations
  and can be restructured, two paths or two UIs doing the same job, leftovers (unused labels, methods,
  translations, stale comments and docstrings).
- "Odoo way" (developer, 2026-11-05): every new custom mechanism (model, helper, widget, script,
  cron) compared with what Odoo or OCA already offer; when the built-in one is ruled out, the reason is
  written in a code comment or the developer doc.
- Runtime efficiency, per "Efficiency first" above: what runs often (screens, RPCs, scheduled jobs,
  summaries) measured on this box's real data (`odoo shell`, cold and warm, read-only and rolled
  back), with the numbers reported; filtering in the search domain, no `search()`/`filtered()` inside
  loops.
- Memory efficiency (developer, 2026-11-05): no whole tables loaded into memory, batch reads instead
  of one per record, large exports and files built in parts (streamed), no caches that grow without
  limit.
- Tests: redundant or overlapping ones (same code path, same assertion), and **missing** ones,
  especially where the code is most complex.

**Order (developer, 2026-10-21): coverage first, then clean, then the tests themselves.** *"Con la
cobertura de pruebas garantizamos que el refactoring, limpieza, optimizaciones, etc. no rompe nada. Y
después haríamos la mejora sobre las propias pruebas."*
1. Add the missing tests for what is about to be touched and run them against the current code
   (a new test failing there is a bug found, report it).
2. Refactor, simplify and optimize, with those tests as the safety net.
3. Then improve the tests: remove or merge the redundant ones.

**Reporting:** say what was found and what was changed, with numbers. A finding that changes what
users see, or a judgment call, is asked before applying (e.g. #659's "two UIs for 'Only tell the
families'"). When the developer asks for the audit alone ("sin hacer cambios"), report and wait.

## "Revisión del cierre" — pre-production close review across merged branches (2026-09-15)

A distinct, developer-invoked audit, triggered by phrases like *"revisa el cierre"* / *"haz una
revisión del cierre"* — typically requested once several feature branches have all been merged
into a release branch (e.g. `v18.0.0.25.0`) and before that branch is merged into `main` /
deployed to production. Distinct from the per-feature Close step above, which each feature
branch's own session already did on its own branch in isolation: a "revisión del cierre" is a
second, holistic pass across *everything that landed together*, since one feature's own Close step
has no visibility into whether it stayed consistent with another feature merged alongside it.

**Covers, across every branch merged since the last release tag** (plus the quality audit in "Quality
audit when closing" above, over everything integrated):
- Technical documentation (`docs/en/developers/`) — actually reflects current behavior (see
  "Documentation describes current behavior, not history" above), not stale from an earlier
  design iteration that shipped differently than first drafted.
- User documentation (`docs/{en,ca,es}/<role>/`) — trilingual parity, linked from each role's
  `index.md`.
- Translations (`i18n/{ca_ES,es_ES}.po`) — verified via a DB read-back (see "All literals must be
  translatable" above), not just `.po` presence.
- Spelling and grammar of every Catalan/Spanish text changed since the last release tag
  (`scripts/i18n/lt_check.py --since <last tag>`, see "Catalan and Spanish text must be correct"
  above): colleagues without a LanguageTool key can't run it on their own branches, so this is
  where their text gets checked. Fix the real findings.
- Test coverage: backend `TransactionCase`, feature-specific tours, **and** the 5 role-smoke
  crawler tours (`tests/test_role_smoke_*_tour.py`, see "Per-role smoke tours" above) actually run
  against the fully-integrated branch. This is the moment the per-branch role-tour obligation
  (deliberately deferred while each feature branch was still being developed independently, since
  the crawler is only meaningful once every branch's menus are merged together) gets discharged —
  running these 5 classes together is a scoped run (`./test.sh '/ems:ClassA,/ems:ClassB,...'`), not
  the full unscoped suite, so it doesn't need the developer's separate go-ahead.

**When asked for the PR changelog text (see "PR changelog" section below) and no close review has
been done yet for the branch being delivered, offer one before delivering the text** — don't just
assume it happened. If every change on the branch was made by the developer directly, they'll
usually decline (they already know whether they closed their own work properly) — but always
offer when the branch integrates a colleague's changes, since that's precisely the situation where
the developer can't already know by memory alone.

## Permission audit and closing checklist table (developer, 2026-10-21)

**Permission audit, part of every close.** Alongside the quality audit above, closing an issue and the
"revisión del cierre" of a release audit the permissions of the area the work touched (everything
integrated, for a release). Found on issue #654: a whole-menu audit of Academic management turned up
five inconsistencies nobody had noticed, two of them ending in an access error on save (a view forcing
`create="1"`/`edit="1"` over a read-only ACL; a button offered to a role whose record rules refused the
write). How: one throwaway user per role of `tests/common.py`'s `ROLE_GROUP_XMLIDS`, inside an
`odoo shell` transaction rolled back at the end; for every menu of the area, cross menu visibility
(`ir.ui.menu._visible_menu_ids()`), ACL (`has_access`), readable records (the action's domain) and what
the views really offer (`get_views(action.views)`: the root's create/edit/delete and the header/Actions
buttons), and try by RPC what they don't offer (hidden actions, read-only fields, forged context flags; see
"What a user cannot do through the interface" above). Flag a screen offering New/Edit/Delete or a writing button the role can't complete, a menu
with nothing readable, a role with rights but no way in, and anything contradicting what the developer
decided for that role (e.g. "read only"). Report, fix with tests, then re-run the audit to show 0
mismatches.

**Closing checklist table, every time (developer, 2026-10-21).** A countermeasure so that what reaches
`main` always has the best possible quality: *"Si Juan o yo vemos que esa tabla no nos aparece, te
avisaremos."* Whenever an issue is completed (its card moved to "📦 Ready to merge") and whenever a
release PR is closed (when asking for the go-ahead to merge, updated once the deploy is confirmed), the
final message shows a table with every item below and its state: ✅ done, ❌ not done, ⚠️ tried with
problems (say which), ➖ doesn't apply (say why). One row per item, a short note each, never omitted or
merged into prose. An ❌ or ⚠️ is stated, never hidden: the table is how the developer decides whether
to go ahead.

**Every row green before moving on (developer, 2026-11-04).** *"Todas deberían estar en verde. Si alguna
no lo está, hay que verificarlo. Que podría ser correcto, pero hay que asegurarse bien."* Before an issue
goes to "Ready to merge" and before a release PR is merged, every row must be ✅. Any ⚠️, ❌ or ➖ means
stopping to verify it thoroughly: do the missing item, or prove with evidence that it really doesn't
apply. Never report it and carry on, never lean on each issue's own close for a release, and never under
"piloto automático" either. On v18.0.0.45.0 (PR #747) the release's quality audit was marked ⚠️
("relied on each issue's close") and merged anyway, the third time this happened: the audit done
afterwards found duplication between the integrated branches already in production (issue #749).

**The table is a gate, not a report (developer, 2026-11-14, the fourth time).** *"No pueden quedar items
de la tabla en ⚠️. Si detectas eso, debes actuar, y si tienes dudas, debes preguntar. Pero no puedes dar
por bueno (✅) algo que no lo es."* On v18.0.0.49.0 (PR #823) the release was merged and deployed with
three rows in ⚠️ ("partial review", "did not measure the combined cost") and with ✅ on rows whose own
note said "I did not read all of them" or "4 mismatches". What that means, without exception:
- **The table is built before the merge, and a row that is not ✅ is work, not information.** A ⚠️ or ❌
  means: do the check in full now, or, if something is unclear (what to measure, whether a finding is
  acceptable, a judgment call), ask the developer and wait. A ⚠️ or ❌ never goes in the final message of
  a merge or a deploy: the only states that reach it are ✅ and a ➖ proved with evidence.
- **A ✅ is only for a check done in full on everything the row covers, with its evidence in the note**
  (the command or script and its numbers, the files read). If the note needs a "but" (*partial*, *not all
  of them*, *did not measure*, *except*, *4 mismatches*), the row is not ✅: do the missing part, or ask.
  Never mark ✅ what was done on a subset, by sampling, from an earlier pass or by assumption.
- **A conditional go-ahead does not waive the table.** *"Si el CI sale verde, procede con el deploy"*
  covers the CI condition only: the table must still be all ✅ (every row, the audits included) before
  the merge. With any row not ✅, stop, finish it or ask, and only then merge.
- **A finding is a finding.** A permission, quality or test finding in the audit is fixed (own branch if
  it is outside the release), or the developer decides explicitly that it stays; it is never turned into a
  ✅ by explaining it away in the note.

Issue items:

| # | Item |
|---|------|
| 1 | Test coverage first: the missing tests for what is about to be touched, written and run on the current code before refactoring |
| 2 | Refactoring: duplicated logic (server/client and across files), convoluted code, two paths/UIs for the same job, leftovers (methods, labels, translations, comments) |
| 3 | "Odoo way": every new custom mechanism compared with Odoo/OCA; a built-in ruled out has its reason written in the code or the developer doc |
| 4 | Efficiency, time: what runs often (screens, RPCs, scheduled jobs, summaries) measured on real data, cold and warm, numbers in the note (no data: cost of the algorithm analysed and estimated, never left unmeasured); filtering in the domain, no search/filtered inside loops; tried with several courses' worth of data |
| 5 | Efficiency, memory: no whole tables in memory, batch reads, large exports and files streamed, no unbounded caches; how it grows with the data stated |
| 6 | Redundant tests (same path, same assertion) removed or merged |
| 7 | Permission audit of the touched area, re-run with 0 mismatches |
| 8 | Backend tests + tour (least-privileged role, every view mode); scoped `./test.sh` green |
| 9 | `./upgrade.sh` clean (no WARNING/ERROR) |
| 10 | Migrations (upgrade and clean-install paths) when xmlids or data change |
| 11 | Developer docs describe current behavior |
| 12 | User manuals ca/es/en per role, linked from `index.md` |
| 13 | Screenshots taken as part of the close, no confirmation asked (audience's role, no personal data) |
| 14 | ca/es translations, verified in the DB; `TestI18nCoverage` green |
| 15 | LanguageTool on Catalan/Spanish text |
| 16 | `pylint` redefined-builtin on touched files |
| 17 | `changelog/<branch>.md` up to date |
| 18 | Nothing deferred left untracked |
| 19 | `git status` clean, branch pushed, card in "Ready to merge" (GitHub issue left open) |

Release PR items:

| # | Item |
|---|------|
| 1 | Every "Ready to merge" branch integrated in ascending order, cards moved |
| 2 | Conflicts resolved keeping both sides (`.po` blocks checked, migrations above the last tag) |
| 3 | Refactoring across branches: what no single branch could see (helpers or methods written twice, renamed differently, name clashes, overlapping tests) |
| 4 | "Odoo way" over everything integrated, as in the issue table |
| 5 | Efficiency, time: combined cost of what was integrated (scheduled jobs, daily summary, most used screens), measured, with numbers (no data: algorithm cost analysed and estimated) |
| 6 | Efficiency, memory over everything integrated, as in the issue table |
| 7 | Redundant tests across branches (two branches testing the same thing) |
| 8 | Permission audit over everything integrated, 0 mismatches |
| 9 | Developer docs current; user manuals in three-language parity |
| 10 | Translations verified in the DB |
| 11 | LanguageTool `--since <last tag>` |
| 12 | Backend, feature tours and the role-smoke crawler tours green (scoped run) |
| 13 | Version continuity: the release version is the right successor of the last published tag and no published version is skipped; every intermediate version that will never exist as a tag is named, with the migration folder it was folded into (e.g. 52.0 to 54.0 to 55.1: no tags 53.0, 54.1, 55.0) |
| 14 | PR text: every changelog reassembled in template order, condensed, `Related with` checked, put on the PR |
| 15 | CI green on the newest head |
| 16 | `/changelog-clean` and then `/deploy-check` green |
| 17 | Developer's go-ahead to merge |
| 18 | Squash merge, release and deploy confirmed |

## "Prepara la release" — integrate every ready branch into the release branch (2026-09-25)

A developer-invoked, end-to-end release-integration routine, triggered by *"prepara la
release"*, *"integra la release"* or *"integra todos los cambios"* (synonyms, all equally valid).
The name deliberately avoids "PR": **this is not the same thing as asking for the PR text**
("dame el texto para la PR", see "PR changelog" below), which only delivers the changelog
document, while this routine runs the whole sequence below, of which the PR text is just one
step. "Integra todos los cambios" is the most generic of the three: only treat it as this routine
when nothing narrower fits the context (e.g. not when a specific branch or a subagent's work was
just being discussed); if a request's wording could mean something else, ask instead of guessing.

Run it on the current release branch (e.g. `v18.0.0.29.0`), in this order:

1. **Collect the issues** in the "📦 Ready to merge" column of the GitHub project board
   (<https://github.com/orgs/ElPuig/projects/4>):
   `gh project item-list 4 --owner ElPuig --format json --limit 1000`, keeping items whose
   `status` contains "Ready to merge". The `gh` token needs the organization permission
   **Projects** (fine-grained PAT; Read and write, for the card moves in step 2) or this fails
   with `Resource not accessible by personal access token`.
2. **Merge each issue's branch** (`origin/<issue_number>-<slug>`, after `git fetch origin`) into
   the release branch, **one at a time, in ascending issue-number order**, resolving conflicts per
   "Resolving merge conflicts" above and the multi-branch rule in "Migrations" (merge
   same-version `pre/post-migrate.py` bodies into one file, and fold a folder for a version that
   won't be released, e.g. `43.1` in release `44.0`, into the release version's one; see "A release
   ships only migration folders for versions that will exist" in "Migrations"). Commit each merge before starting the
   next one — this routine is an explicit exception to the developer managing commits themselves.
   If a conflict is still ambiguous after reviewing both sides, stop and ask.

   **`i18n/*.po` conflicts are expected here and keep both sides (2026-10-13).** Every branch
   appends its new entries at the end of both `.po` files, so two branches adding translations
   always conflict there. Keep both sides' blocks, never pick one. Check the result block by
   block: git treats the lines the two sides share (`#. module: ems`, `#. odoo-python`, a
   `#: code:addons/ems/...` reference to the same file) as common context, so a block can come out
   of the merge without its own `#:` reference, which Odoo then never loads. Afterwards parse both
   files with `polib` and confirm every entry of every merged branch is still there with its
   references.

   **Move each issue's card on the board as you go** (added 2026-09-26): right after committing
   an issue's merge, move it from "📦 Ready to merge" to **"⚙️ Merge in progress"**; if its branch
   genuinely can't be integrated (a conflict still ambiguous after asking, or the developer decides
   to leave it out), move it to **"Merge rejected (needs attention)"** instead. Use
   `gh project item-edit --id <item_id> --project-id <project_id> --field-id <status_field_id>
   --single-select-option-id <option_id>` (ids from `gh project item-list`/`field-list 4 --owner
   ElPuig --format json` and `gh project view 4 --owner ElPuig --format json`). This needs the org
   permission **Projects: Read and write** on the `gh` token, which the developer granted **only for
   these two moves**: never change any other field, any other column, any other project, or
   anything else on GitHub — every other GitHub write still needs the developer's explicit go-ahead
   first.
3. **Run the "revisión del cierre"** (section above) over everything integrated, and **fix**
   whatever it finds (docs, translations, tests), not just report it. Commit the fixes. **This step
   blocks the first push of the release branch**, and it includes the full quality audit over
   `git diff <last tag>..HEAD`: read every changed code file, looking above all for what no single
   branch could see (duplication between branches touching the same area, overlapping tests, combined
   runtime cost), and report the findings with numbers. The release closing table must then be all ✅
   (see "Every row green before moving on" above) before going on to step 4.
4. **Prepare the PR text** exactly as "PR changelog" below describes (every `changelog/` file,
   reassembled by section, condensed, `Related with` from merge history, delivered as a
   scratchpad file) and **put it on the release PR itself** (see "Putting the text on the open
   PR" below).
5. **Push and get CI green** (added 2026-09-27): push the release branch so CI runs, watch it,
   and fix and push again until it passes (see "Pushing during this routine" below).
6. **`/changelog-clean`, then `/deploy-check`** (added 2026-09-27), once CI is green on the
   newest head. Comment `/changelog-clean` on the PR first: it pushes its own commit removing
   `changelog/`, which starts a new CI run (changelog-only, so it waits for and inherits the
   previous one; watch it anyway). Then comment `/deploy-check` on that final head: it is required
   to merge into `main`, and every new head resets it to pending, so it has to be the last thing
   to run. A red deploy-check means fixing, pushing and starting over from step 5. Both actions
   report through a commit status, not a comment: `changelog-clean-run` (on the new head it
   pushed, or the original one if there was nothing to remove) and `deploy-check` (on the PR
   head). Watch them with a background loop over
   `gh api repos/ElPuig/EMS/commits/<sha>/statuses` until the context leaves `pending`, with a
   timeout; `gh run watch` is awkward here since comment-triggered runs are listed under `main`,
   not the PR branch. The deploy-check log is uploaded as the `deploy-check-log` artifact. Posting
   the comments uses the developer's own `gh` token (both workflows only act for members of the
   Integrators team), which is covered by this routine's grant, like the push.

7. **Ask before merging, then merge and confirm the deploy** (added 2026-09-27). Once everything
   is green, stop and ask the developer for confirmation (with a notification, trigger 3), saying in
   one line which versions between the last tag and this release will never exist as a tag and which
   migration folder each was folded into (closing table row 13; developer, 2026-12-01: *"deberías
   haberme avisado"* about the skipped 53.0, 54.1 and 55.0). Never merge without it. The only exception is an explicit, advance authorization for this specific
   routine (e.g. "fusiona tú si sale verde, que me voy a dormir"); if the wording is ambiguous or
   open to interpretation, ask, and under "piloto automático" ask before the mode starts (never
   during it; without a clear authorization, don't merge and leave it for the summary). With the
   go-ahead:
   - Mark the PR ready for review if it is a draft (GraphQL `markPullRequestReadyForReview` via
     `gh api graphql`, not `gh pr ready`, which may hit the same Projects-classic error as
     `gh pr edit`).
   - Squash and merge through the API, never locally:
     `gh api -X PUT repos/ElPuig/EMS/pulls/<n>/merge -f merge_method=squash -f commit_title=<release-branch> -F commit_message=@<file>`.
     The title is exactly the branch name/version, without the `(#n)` GitHub adds by default; the
     message is the PR's current body as is, ending with its "Related with" section (no
     co-author lines). Read the resulting commit on `main` back to confirm both.
   - Merging starts the release pipeline on its own: "Release on PR merge" publishes the release
     from the PR body, which triggers "Deploy on Release" (production, self-hosted runner);
     "Cleanup issue branches on PR merge" deletes the merged issue branches. Watch the release
     workflow run and then the deploy run to completion, and report the result. A failed deploy
     is urgent: tell the developer right away with the log's error, and never try to fix anything
     in production on your own.

The routine ends once the deploy is confirmed (or the developer decides not to merge) — it does **not** send the staff newsletter email (changed 2026-09-26): the
newsletter now covers every release deployed since the previous one and is sent only when the
developer asks for it (see "Staff newsletter email" below).

**Pushing during this routine (2026-09-27, replaces the earlier "never push" rule).** The developer
granted push permission for this routine only: *"Cuando te pida de preparar la release, podrás
hacer push [...] Si fallan, lo repararás y volverás a subir los cambios. Esto se repite hasta que
tengamos las pruebas en verde [...] No tendrás permiso para hacer push en ninguna otra
circunstancia."* The loop:
- Push only the current release branch, as a plain fast-forward:
  `git -c credential.helper='!gh auth git-credential' push origin <release-branch>`. The helper
  goes on that one command only; never configure git credentials globally (`gh auth setup-git`
  once hijacked the developer's own VSCode push/pull). Needs the `gh` token's repository
  permission **Contents: Read and write**.
- Never `--force`, never push `main` or any other branch. If the push is rejected because the
  remote branch has commits the local one lacks (e.g. the developer's), stop and ask instead of
  merging or overwriting.
- Watch the run with `gh run watch <run-id> --exit-status` as a background command (it notifies on
  exit; no polling by hand). Green means every check except `changelog-clean`/`verify` (the
  "Require changelog clean" workflow, red by design until `/changelog-clean`) and `deploy-check`
  (manual).
- Read the run's real conclusion before the next step (`gh run view <run-id> --json conclusion`):
  a background command ending in something else (an `echo`, a pipe) reports that command's exit
  code, not the run's. On 2026-10-13 `/changelog-clean` was posted on a red run that way.
- Only the run of the newest pushed head counts; stop watching any earlier one as soon as a new
  push lands. Every push starts a new run of this workflow, a docs-only one included (never
  skipped, so the required check can't hang on "pending"), and older runs are not cancelled (no
  `concurrency` in the workflow) but no longer count: the PR only shows the newest head's checks.
  A push touching only `changelog/`, `docs/` or root-level `.md` files makes its run wait
  for the previous head's run and inherit it (skip the tests if it passed, run the full suite
  otherwise), so a long wait there is expected, not a hang.
- On a failure: read the failed jobs' logs, fix, verify locally (a scoped `./test.sh`, or a clean
  install on a throwaway database when the failure only shows on a clean install), commit, push
  again. A CI-only failure is often one only a clean install exposes — see the "Local DB never
  exercises post_init_hook" gotcha and view-inheritance order on clean installs.
- Stop and ask instead of pushing another attempt when the fix is a judgment call rather than a
  correction (changing a feature's behavior, relaxing a validation to make a test pass), when the
  failure is outside the code (GitHub infrastructure, an external service), or after ~3 red cycles.

**Pushing outside the release routine (developer, 2026-10-06, replacing "never pushes outside this
routine"):** *"puedes hacer push de las ramas que hayas creado tú o si te pido que resuelvas o
gestiones tú una issue"*. So the agent may push, without asking each time:
- a branch it created itself, and
- the branch of an issue the developer asked it to resolve or manage (this is what "completa la
  issue" / "cierra la issue" relies on to push the issue branch before moving its card to "Ready
  to merge").

Anything else (a colleague's branch, a branch the developer is working on by hand) needs the
developer's explicit go-ahead for that case. The limits are the same as in the routine: a plain
fast-forward with the credential helper on that one command
(`git -c credential.helper='!gh auth git-credential' push origin <branch>`), never `--force`,
never `main`, and stop and ask if the remote has commits the local branch lacks. Local commits of
finished, verified work need no permission (developer, 2026-10-04), never on `main` and never
amending or rewriting one already pushed.

**Hard limits, no exceptions:**
- **`main` and the repository itself are read-only** (developer's rule, 2026-09-27: *"Nunca jamás
  debes hacer nada que haga modificaciones en main"*). The single write allowed on `main` is the
  squash-merge of the release PR through GitHub's merge API in step 7, and only with the
  developer's authorization for that PR. Never push to `main`, never force-push anything, never
  delete or rename a branch, tag or release, never change repository, branch-protection or ruleset
  settings, never rewrite history.
- **Never touch the `__manifest__.py` version** while doing this — the release branch already
  carries the right version.

## PR changelog: persist silently, deliver only on request

The developer keeps the chat in Spanish but writes their GitHub PR description in English,
using `.github/pull_request_template.md`'s sections (`Breaking changes` / `What's new` /
`Changes` / `Fixes` / `Internal changes` / `Related with`).

**No automatic chat delivery per task (retired 2026-07-30 — an earlier version of this rule
had the agent post an English block after every finished task; the developer simplified it
away since the persisted file below makes that unnecessary).** Instead: whenever a piece of
work finishes — a gap fix, a migration, a DTON cycle, anything the developer would want in the
PR body — silently append it to `changelog/<current-branch-name>.md` (e.g.
`changelog/284-dton-....md`; create the file, with real `#` section headings matching
`.github/pull_request_template.md`, if it doesn't exist yet). No chat output for this at task
completion — just the file write. (The separate "notify when a task finishes" bridge in
`/mnt/claude-notify/`, described elsewhere in this doc, is unrelated and unaffected — that
notification still fires normally.)

**Per-item formatting when writing to the file:** the item's own descriptive title directly as
the `##` heading (no "Item 1:"/"Item 2:" prefix, despite the template file's own placeholder
text), **ending that heading line with a colon**, no em dash (—) in the title as a separator
(parentheses instead) — e.g. `## Portal IBAN renewal (bank account never trusted):`. Group
items under their matching section (`# Fixes`, `# Internal changes`, etc.); a later item under
a section already present is appended under that existing heading, not a new one. Plain
markdown throughout, no code fences — the file is meant to be copied as a whole.

**Deliver only when explicitly asked** — trigger phrases like "dame el texto/los detalles para
la PR" or similar (ask for clarification if genuinely ambiguous, don't guess). When asked: read
**every** file currently under `changelog/` (not just the current branch's own — after pulling in
a colleague's branch there may be several). This can be asked at any point, not only right before
publishing — always return whatever has accumulated so far.

**Reassemble by section, in the PR template's order — never just concatenate the files as-is.**
Each individual `changelog/<branch>.md` file already groups its own items by section internally,
but its own top-level section order reflects whatever order that branch happened to add items in
(e.g. `Fixes` before `Breaking changes`), not `.github/pull_request_template.md`'s mandated order
(`Breaking changes` → `What's new` → `Changes` → `Fixes` → `Internal changes` → `Related with`).
Simply concatenating several files' raw content therefore produces a document with the same
section header repeated out of order several times over - wrong, and the developer will reject it
(confirmed 2026-08-12: *"No has respetado el orden de secciones que aparece en la plantilla de la
PR. Ese orden debe respetarse."*). Before delivering, parse every file's own top-level `# Section:`
blocks and re-group them: emit each of the 6 template sections exactly once, in the template's own
order, with every source file's items for that section folded in underneath it (preserving each
file's own item order within the section - a plain regex split on `^# ` headers per file, keyed by
the normalized section name, is enough; a short throwaway Python script is the fastest reliable
way to do this for a large combined document, rather than hand-reordering it inline).

**Omit any section with no items — never emit an empty `# Section` heading** (developer feedback
2026-09-02). The 6 template sections are the full set of *possible* headings, not a fixed skeleton
every PR must show in full; a branch with no breaking changes and no plain "Changes" simply has no
`# Breaking changes`/`# Changes` heading at all in the delivered document. Only emit a heading when
at least one item was folded into it.

**Don't append the "🤖 Generated with [Claude Code]" footer to this delivered document**
(developer feedback 2026-09-02) — that attribution line is for an actual PR description created
via `gh pr create`, not for the changelog draft handed over as a scratchpad file for the developer
to paste into GitHub themselves. Add it only if the developer explicitly asks for it here, or when
this session itself runs `gh pr create`.

**`Related with`: generate it from the merge history, don't omit it (changed 2026-09-01 - an
earlier version of this rule had the agent omit the section entirely and leave it for the
developer to fill in by hand; the developer asked for it to be generated instead, from the same
merge history used to catch the gap below).** Every branch merged into the current one is named
`<issue_number>-<slug>` (e.g. `373-head-of-studies-hierarchy-fix`); find them with
`git log --merges --oneline $(git merge-base main HEAD)..HEAD` (not just `main..HEAD` - use the
merge-base explicitly, since the current branch may itself be ahead of a stale local `main`), read
the issue number off the front of each `Merge branch '<n>-...'` line, and emit one
`- Closes #<n>` per issue, ascending. **Cross-check the resulting issue list against
`changelog/` before delivering** - a merged branch with no matching `changelog/<n>-*.md` file is a
gap, not something to silently drop from `Related with` (found this exact gap 2026-09-01: issue
#375 had merged in but never got a changelog entry). Don't just add the bare `Closes #375` and move
on - inspect what that merge actually changed (`git show --stat <merge_commit>`, then the real diff
underneath it) and write the missing `changelog/<n>-*.md` file too, in the same style as the
others, before folding it into the delivered document - otherwise the PR body's `Related with`
would reference a fix that its own `What's new`/`Fixes`/etc. sections never mention.

**Condense at delivery time - titles concise, bullets generic, similar items across different
models merged into one.** The per-branch working files stay exactly as detailed as they already
are (developer feedback 2026-08-12: *"Si a ti te va bien que los .md temporales sean tan
detallados, puedes hacer el resumen en el momento de fusionar los .md"* - the verbose,
model/field-naming style is fine and wanted for `changelog/<branch>.md` itself, since that's the
working record of *why* a decision was made, read by nobody but this session and the developer
mid-branch). It is **only the combined document handed to the developer for the actual PR body**
that must be condensed, per the same feedback (*"los títulos han de ser claros y concisos, y el
detalle que se muestra en forma de lista, también debe ser más resumido. No es necesario que se
nombren todos los modelos o campos, se puede hacer una descripción genérica... si varios títulos
tienen similitudes o hablan del mismo concepto pero de un modelo distinto, se pueden agrupar y
explicar de forma genérica"*):
- Rewrite each `##` title to be short and immediately clear on its own, dropping specific
  model/method/field names unless the title is meaningless without one.
- Rewrite each bullet to 1-3 sentences of plain, generic description - what changed and why it
  matters to whoever reads the PR, not how it was implemented or which exact fields/classes were
  touched. Drop the developer-quote/date/iteration trail entirely (useful in the working file's own
  history, noise in a PR body).
- **Merge titles across different files that describe the same underlying concept applied to
  different models/screens** into one generic entry - the canonical example found this same day:
  ~20 separate "`<model X>` now has its first browser tour" items (one per screen) collapse into a
  single "Browser-tour coverage added across most of the application" entry naming the *categories*
  of screens covered, not each one by name. The same merging applies to any other repeated pattern
  (e.g. several distinct course-transition data-integrity fixes found during the same rehearsal
  can be one bullet, not one heading each).
- This is a genuine rewrite, not a mechanical trim - read the full detailed content first (already
  required by the "read every file" step above), then write fresh, short prose that captures what a
  PR reviewer actually needs to know from it.
- **Group a concept that repeats, one header level down (developer, 2026-11-13).** When several items of
  a section belong to the same area (twelve Erasmus+ polish branches gave eight headings in a row in
  `# Changes`), put one `## <Area>:` heading (e.g. `## Erasmus+:`) and make each item a `### ` heading
  under it, dropping the area's name from the children's titles. It applies per section (`# Changes`,
  `# Fixes`, `# Internal changes` each get their own group when the area repeats there) and to any area
  that repeats, not only Erasmus+. Precedent: v18.0.0.46.0's `## Erasmus+:` with its `###` items. Do it
  every time, without being asked; an area with a single item in a section keeps its plain `##`.

**No manual line wraps within a paragraph/bullet in the final delivered document — each one
must be a single continuous line in the file** (developer feedback 2026-09-04: *"Este texto de
PR tiene saltos de linea manuales? No debes hacer eso."*). This applies specifically to the
final reassembled/condensed PR document handed to the developer, not to the per-branch
`changelog/<branch>.md` working files themselves - those are fine hard-wrapped at a fixed
column width, since that's simply how the working file happens to be formatted while it's being
built up over the branch's lifetime.

**Deliver as a file, not pasted into chat — this developer's client renders no download
affordance either way** (`SendUserFile` produces no visible card in this VSCode-extension/Claude
Code environment, confirmed 2026-08-12 - only pasting is the actual regression to avoid). Write
the reassembled, section-ordered result to a single `.md` in the session scratchpad and tell the
developer the plain absolute path, with an explicit note to use **Ctrl+O (Open File), not Ctrl+P**
- a scratchpad path lives outside the open workspace, so Quick Open won't find it. Never copy it
into the actual project directory (an untracked file sitting in the repo is something the
developer would have to remember to delete before their next commit - confirmed unwanted,
2026-08-12). A `vscode://file/<path>` markdown link was tried the same day and did not render as
clickable in this client - don't bother with it, the plain-path-plus-Ctrl+O handoff is what
actually works here. Generating the full combined text as a chat response is also simply slow to
stream for a multi-thousand-word document - a second, independent reason to prefer the file.

**Putting the text on the open PR (2026-09-27).** Besides the scratchpad file, the text goes
on the GitHub PR itself, found without asking the developer for a URL: the open PR whose head
is the current branch (for a release branch its title is also the version),
`gh pr list --head "$(git branch --show-current)" --base main --state open --json number,title,url`.
If none or more than one comes back, ask instead of guessing. Read its current body first and
only replace it when it is the untouched template or an earlier version of this same generated
text; anything else (notes added by hand) means asking before overwriting. Write it with
`gh api -X PATCH repos/ElPuig/EMS/pulls/<n> -F body=@<file>` (**not** `gh pr edit`, which fails
on this `gh` version with a GraphQL "Projects (classic) is being deprecated" error unrelated to
permissions), then read it back and compare with the file, ignoring trailing newlines. This
needs the repository permission **Pull requests: Read and write** on the `gh` token, granted for
exactly this: editing the PR's description, never merging, closing, commenting on or reviewing
it without asking.

**Editing an issue's text (developer, 2026-11-02).** *"Tienes permiso explícito para actualizar el
texto de una issue cuando te lo pedimos (si no la has creado tú) y siempre que lo consideres
necesario (si la issue la has creado tú)."* An issue someone else created: edit its body only when
asked. An issue the agent created: edit it whenever it sees fit (e.g. to keep its plan current).
Read the current body first and keep what is there unless told to replace it; write it with
`gh api -X PATCH repos/ElPuig/EMS/issues/<n> -F body=@<file>` (not `gh issue edit`, same GraphQL
error as above), then read it back and compare. This covers the body only: closing, reopening,
labels, assignees beyond the standing ones, and comments still need asking.

**One file per branch, not one shared file** — deliberate, not just tidiness: every developer's
own Claude session does the same on their own branch, so `changelog/` ends up with multiple
independently-named files (one per contributor). A single shared file would conflict on every
merge between two branches that both touched it; separate, uniquely-named files never collide,
and simply accumulate side by side when branches are combined. **This folder must be tracked by
git** (not gitignored) so it survives a branch switch/pull-from. **Delete the entire
`changelog/` folder as the very last step before merging into `main`** (its contents are a
working draft, not permanent documentation — it is a branch artefact, not part of the module) once they've
been copied into the actual GitHub PR description.

**This deletion step is enforced and automated, not left to memory** (2026-07-30) — three
CI pieces work together:
- `.github/workflows/require-changelog-clean.yml`: a required status check on PRs targeting
  `main` that fails while `changelog/` still has any content, blocking the merge button.
- `.github/workflows/changelog-clean.yml`: comment `/changelog-clean` on the PR (same
  Integrators-team authorization as `/deploy-check`) to remove `changelog/` via an automated
  commit pushed to the PR's own branch, right before merging.
- `.github/workflows/ci-unit-testing.yml`: detects when a push only touched paths that can
  never affect runtime behaviour — `changelog/` (the cleanup commit above), `docs/` (technical
  + trilingual user manuals and their `docs/assets/` images), or a root-level `.md`
  file — and skips its own expensive install/test steps for that run, so a docs-only or
  changelog-cleanup push doesn't trigger a full ~6-minute re-run — while still actually running
  (fast) and reporting a real result, deliberately not using `[skip ci]` or a path-filtered
  trigger for this, both of which risk GitHub leaving a required check stuck "pending" forever
  instead of passing (generalized 2026-09-22 from an earlier version scoped to `changelog/`
  alone). The skip compares the whole push against the previous head and only applies once that
  previous head's own CI run has finished successfully (it waits if it's still running), since
  GitHub shows the PR's checks for the newest head only (2026-09-26, PR #517). `i18n/*.po` is deliberately excluded from this list — a malformed `.po` file can break
  the module's translation load, which only a real test run would catch.

## Staff newsletter email

A formatted HTML newsletter email to **ems@elpuig.xeill.net** summarizing, for a general staff
audience, everything deployed to production since the previous newsletter — Catalan, no
tecnicismes, condensed and friendly, not a translation of the English PR bodies. Distinct from the
PR changelog: that stays English/technical for GitHub; this email is Catalan/audience-facing, for
the developer to review and forward to staff themselves — this mechanism never broadcasts directly
to students/families/staff itself.

**On demand, covering every release since the last one (2026-09-26).** The developer sends it
roughly weekly (mid-week preferred: not Friday, when staff won't touch EMS until Monday; not
Monday, when it drowns among other scheduled mail), but deliberately on no fixed day/time and with
no scheduled job — they decide when. Send it **only when the developer asks** ("envía el
boletín", "prepara el boletín", "envía el correo de novedades" or similar); never offer it after
PR text and never send it as part of "Prepara la release" (both were earlier versions of this rule,
replaced because one email per release was too frequent for staff). When asked:
1. Read the last-covered release tag from memory (`project_newsletter_last_version`; kept in the
   sending machine's Claude memory, since sending happens from this box).
2. `git fetch origin --tags`, then list the release tags (`v18.0.*`) reachable from `origin/main`
   that are newer than that marker. A tag on `main` means the release is deployed, so the email
   never announces something staff can't use yet. **No new tags → say so and send nothing.**
3. For each of those releases, read its merged PR body on GitHub (`gh pr list --base main --state
   merged --json number,title,body,mergeCommit`), which is where the changelog survives after
   `changelog/` is deleted before merge. Write **one** email for the whole period, grouped by
   topic rather than by version.
4. Show the draft in chat and wait for the developer's OK (unless they asked to send it straight
   away), then send it (mechanism below). Once the shell output confirms `state=sent`, update the
   memory marker to the newest tag included, with the send date.

**Content: light, written for rank-and-file teachers (developer, 2026-09-28 to 2026-10-14).** Most
readers are basic users, not Heads of Studies, secretary or admin, and a long list buries the few
things they need (a first draft covering every topic was "demasiado largo", the second cut too
much; the third was approved). Structure that works:
1. A short intro with a two-part list: **"Per a tot el professorat"** (only what every teacher
   uses: check-in/fitxatges, meeting attendance, the Documentation menu) and **"Només per a cicles
   formatius"** (everything else). Outside CCFF, EMS is only used for check-in: staff absences and
   the guard duty board are CCFF-only too, since ESO/BTX still use the old system, and an ESO/BTX
   Head of Studies shouldn't get questions they can't answer.
2. Right after that list, before the first `<h2>`, a callout box presenting EMS with the "Què és
   EMS?" video on the shared Drive
   (<https://drive.google.com/file/d/1yRnv_r2r6n1Iz-MA_4B67AAHodlDH3Hw/view?usp=sharing>, as a
   button link: a Drive video can't be embedded in an email).
3. One `<h2>` per section with only **concrete features a teacher uses**, 2-3 bullets per topic and
   one manual link (the teacher-facing one, not the HOS/secretary/admin manuals).
4. **"Altres canvis rellevants"** (its own `<h2>`, after both sections, no audience split): fixes
   of things that were annoying to users (duplicate emails for one event, replies landing in the
   general mailbox, a character that couldn't be typed, two screens showing the same thing
   differently).
5. Closing: the docs index link, plus "if you want the full list of changes (in English)" linking
   each GitHub release of the period (`https://github.com/ElPuig/EMS/releases/tag/<tag>`; the repo
   is public).

Leave out small form/field changes (copy buttons, label tweaks), workflows only approvers or
managers use (Actions dropdown, undoing a decision, convalidation states, imports, schedules) and
internal changes. Everything reads as one package: never mark items as "Nou:", even when the
email covers several releases. When the developer supplies the wording for an item, use it
verbatim. Extra material with no image file (e.g. several Drive videos) goes in the body as a
card block in the house colors (a table with number, duration, title, audience and a "▶ Veure"
button per video), linking each Drive file individually (the folder isn't public, the files are
shared by link). The `[DEV]` subject prefix a dev machine adds doesn't matter: the developer
removes it when forwarding.

**Highlighting the important novelties (developer, 2026-11-13, newsletter núm. 7).** When the
developer says a novelty is "the plat fort" or "the main one", that is an instruction to *make it
stand out*, never wording: the email must not contain "plat fort" or "novetat principal". Several
important novelties each get their own card (`Novetat · 1`, `Novetat · 2`, ...) in the body, before
the lighter items of their section, with the subject naming all of them ("les baixes d'ofici i
Erasmus+"). Burgundy (`#970a2c`, eyebrow `#ffcf9e`, text `#f0d7dd`) is the house colour; **Erasmus+
cards are blue** (`#003399`, eyebrow `#ffcc00`, text `#dbe6ff`), the programme's official colour. A
rewrite after feedback is a resend with the same subject (the developer reads it in `ems@`'s inbox).

**Two-column blocks (video cards): a fixed layout, never a spacer of fixed pixels.** Mail clients drop
an empty `<td>` and ignore `border-spacing`, so cards separated by a `width:12px` empty cell touched
each other (reported twice, 2026-11-13). What worked: `<table width="100%" cellpadding="0"
cellspacing="0" border="0" style="border-collapse:separate;width:100%">` with
`<td width="49%" bgcolor="#ffffff" style="width:49%;background:#ffffff;border-radius:8px">`, a middle
`<td width="2%" style="width:2%;font-size:0;line-height:0">&nbsp;</td>` and the padding **inside** a
`<div style="padding:12px 16px">`, not on the `<td>` (padding on a cell is added to its width and
overflows the parent). The white background goes on the `<td>` so both cards are as tall as the
taller one. Stacking the cards in two `<div>`s is the safe fallback, but the developer wants two
columns. **Align the buttons by forcing the same number of text lines in both cards** (developer,
2026-11-13): when one card's description wraps to two lines and the other's takes one, end the short
one with `<br>&nbsp;` so both buttons sit at the same height.

**Recipient is always the fixed address above, never one read from the database** — same
principle as this file's "Email safety in tests": an address must be explicit and
developer-authorized, never pulled from student/family/staff records, applied here to a real send.

**This is an outgoing-email action** — covered by this file's "Development vs. production
environment declaration" one-off check (confirm `ems.environment_type` before the first send of a
session, unless already checked that session for another reason).

**Visual style to reuse** (plain HTML fragment — no `<!DOCTYPE>`/`<html>`/`<head>`, since it
becomes an `ir.mail_server`-relayed `mail.mail`'s `body_html`):
- Section headers as bold `<h2>` with a light-gray bottom border/rule
  (`border-bottom:1px solid #dadce0`), not a plain bold paragraph.
- A callout box for anything the reader must not miss: light blue background with a blue left
  accent border (`background:#eef4fb; border-left:4px solid #4a86e8`), not a plain bold sentence.
- Manual links as a descriptive title, never a raw URL: `📘 Manual: <what the reader will find>`,
  hyperlinked. **Every link must point at a doc file confirmed to exist under `docs/ca/` first**
  (`ls`/`find` it); if a feature's Close-step user doc is still pending, link nothing for that item
  rather than a guessed path. **The confirmed URL pattern** (verified live 2026-09-16, after a
  first send guessed a mkdocs-style trailing slash and got it wrong — caught by the developer, not
  by anything in this file): a repo doc file `docs/ca/<path>.md` is published at
  `https://docs.ems.elpuig.xeill.net/ca/<path>.html` — **`.html`, not a trailing slash**. The docs
  *index* is the one exception (see below) — it serves its directory's `index.html` implicitly and
  needs no filename at all.
- Closing with a link to the full docs index (`https://docs.ems.elpuig.xeill.net/ca/` — no filename,
  unlike an individual page) when the content spans more than one role's manuals.
- Friendly, informal closing ("Si trobeu res que no funcioni com esperàveu, digueu-nos-ho i ho
  mirem.") and sign-off ("Una salutació, Equip EMS - Institut Puig Castellar").
- Do **not** add the centre's logo to the body — what appears next to the sender name in a
  received copy is Gmail's own display of the `ems@elpuig.xeill.net` Google Workspace account's
  profile photo, not something embedded in the HTML; adding it again would duplicate it.

**How to actually send it — a plain SQL insert into `mail_mail` will not deliver anything**,
since delivery is triggered by the ORM's `send()` method (resolves the outgoing `ir.mail_server`
and does the real SMTP call), not by the row's mere existence. Use `odoo shell`:
```bash
sudo -u odoo /usr/bin/odoo shell -c /etc/odoo/odoo.conf -d ems --no-http < script.py
```
where `script.py` does roughly:
```python
with open('/tmp/<world-readable-copy>.html', 'r', encoding='utf-8') as f:
    body_html = f.read()
mail = env['mail.mail'].create({
    'subject': "...",
    'body_html': body_html,
    'email_from': 'EMS - Institut Puig Castellar <ems@elpuig.xeill.net>',
    'email_to': 'ems@elpuig.xeill.net',
    'auto_delete': False,  # Odoo otherwise deletes the sent mail and its HTML is lost
    'author_id': env.company.partner_id.id,  # see the OdooBot gotcha below
})
mail.send()
env.cr.commit()
```
**Gotcha confirmed 2026-11-13: on a dev machine a mail authored by OdooBot is cancelled.** `odoo
shell` runs as the superuser, so without `author_id` the mail's author is OdooBot and the #752 guard
(`models/settings/mail_guard.py`) ends it as `cancel` ("OdooBot's emails are off on this development
machine"), while `mail.send()` still returns normally: read the `state` back (`print(mail.state)`)
instead of assuming it left. Setting `author_id` to the company's partner is enough; do not turn
`ems.dev_mail_odoobot` on for this. The newsletter's real send can also be checked afterwards with
`SELECT id, state, failure_reason FROM mail_mail WHERE id = <id>`.

**Gotcha confirmed 2026-09-11:** the `odoo` system user cannot read a file under a Claude Code
session's own scratchpad directory tree (each level is `700`, owned by the session's own user) —
`odoo shell` fails with `PermissionError` trying to open it directly. Copy the HTML body to a
world-readable path under `/tmp/` first (`chmod 644`), point the script at that copy, and delete
the temporary copy again once the send confirms `state=sent` in the shell's own output.

## Guides and infographics uploaded to artifacts: a PDF download button that works (developer, 2026-12-22)

Whenever a guide, manual page or infographic is uploaded to artifacts, the page **always** carries a
button that downloads its PDF, and that download has to work for sure. *"No es la primera vez que pasa
esto, y estoy cansado de dar vueltas y vueltas cada vez que te pido algo en artifacts."* A plain
`<a href="/_blob/...">` was tried and the viewer said "Este enlace no se puede abrir aquí"; `<a download>`
and script downloads are refused by the page's frame. **How to apply:**
- Declare the capabilities `{assets: {}, downloads: true}` first (`declare_capabilities`), then upload the
  PDF (`upload_asset`) and publish the page. The button does
  `downloads.save({filename, data: await (await fetch('/_blob/<id>')).blob()})` after
  `await claude.use("downloads")`, shows a message when the viewer declines or the save fails, and keeps a
  secondary "open the PDF" link as a fallback only. If `use("downloads")` is `null`, hide the button.
- Also tell the developer the PDF's path (Ctrl+O in VSCode): his client shows no card for files sent with
  `SendUserFile`.
- The PDF is well formatted: A4, header and footer bands full-bleed, the footer flush with the bottom of
  the last page (spacer before `<footer>` found by binary search while the page count stays the same,
  as `pdfs_5510.py` of the evaluation guides does), no block split across pages, and every page's edges
  measured in pixels before saying it is done (see "Manuals, guides and videos show what EMS really does"
  for the content rule).

## Slide decks and videos about EMS: house style (2026-10-08)

Any slide deck or video about EMS for the centre's staff follows Institut Puig Castellar's house
style. The canonical source is the deck "EMS: funcionalitats per col·lectiu"
(<https://claude.ai/artifact/9E6uxBwmNzdFjjhUAqo4gL>); read its slide HTML to copy the exact
markup instead of rebuilding it from this description.

- **Format and language:** a claude.ai Slides artifact (it exports to .pptx/PDF), not a .pptx
  file. Catalan.
- **Colors:** burgundy `#970A2C` (primary: header band, icons, accent text), dark `#5C0000`,
  bright `#B31438`; orange `#EF902A` (stripes, borders, arrows; as text on a light background use
  `#A8520C`), light orange `#FFCF9E` (eyebrows and accents on burgundy), `#FDEEDC` (icon circles,
  callouts); backgrounds `#F5F5F5` and `#F1EDEE`; white cards with border `#E3DDDE` and a soft
  shadow; headings `#2F2F2F`, body `#4A4A48`, text on burgundy `#FFFFFF`/`#F0D7DD`.
- **Fonts:** Rubik (headings) and Public Sans (body), from Google Fonts.
- **Layout:** cover, closing and section dividers on a
  `linear-gradient(135deg, #5C0000 0%, #970A2C 62%, #B31438 100%)` with an orange top stripe and
  the logo in a white rounded box; content slides with a burgundy top band (orange bottom border)
  holding an uppercase eyebrow and the title. The closing slide links the manuals as pills
  (`https://docs.ems.elpuig.xeill.net/ca/<path>.html`), carries a QR to the docs index and signs
  "Equip EMS · Projecte de Qualitat i Millora Contínua".
- **Screenshots** only with fictitious data: `docs/assets/` or the `ChromeBrowser` mechanism (see
  "Screenshots must never expose real personal data" above).

**Videos:**
- No voice-over: they must be understood on mute, so the on-screen text is complete. One short
  video (2-4 minutes) per self-contained block.
- MP4, 1920x1080, H.264 video with **MP3 audio** (the developer's VSCode player plays no sound
  with AAC or Opus and rejects WebM). Only that one file: no separate AAC/iPhone copy (developer,
  2026-12-01: *"no necesito el de iPhone"*, for the colleagues too).
- Elements build in progressively. No whole-video progress bar (the player already has one; developer,
  2026-11-12): a thin orange bar fills over each slide's own time (bottom edge) and, in a live demo,
  over each step's caption (in the side panel, under the text), resetting at every change, so the
  viewer knows whether to pause to finish reading.
- Music: when the chosen track is shorter than the video, chain a second one by a different
  artist so the music reaches the end; credit every track on the final slide. The tracks share the
  video in equal parts and are mixed (the first fades out while the next fades in), never cut with a
  silence. If a track is too short for an equal part, say so and offer a longer one instead of
  leaving a silence. How the two tracks are chosen and joined (developer, 2026-12-02, approved on the
  space-reservation video: *"Está fantástico"*):
  1. **Pick the second track by tempo first.** Measure the first track's BPM (librosa `beat_track`,
     `/root/ems-slides-video/live/music_bpm.py`; the library is not kept, install it in a throwaway
     folder with `python3 -m pip install -q --target <dir> librosa soundfile`, then
     `pip install --target <dir> -U coverage` because numba clashes with the system one, and run with
     `PYTHONPATH=<dir>`). Where the composer's site lists BPM (silvermansound.com pages carry it in
     JSON-LD), filter the catalogue by BPM within ~2-3 % of the first track, CC BY 4.0/CC0, and length
     >= (video length + 22.8)/2 s. Never rely on time-stretching a big gap: tempos 30 % apart sounded
     "fatal" even stretched to a common one.
  2. **Crossfade 16 beats (4 bars), beat-aligned.** The first track's fade starts on a beat that is a
     multiple of 16 beats from its first beat, the nearest to the middle of the video; the second
     track's first beat lands on that beat (its intro plays under the end of the first); equal-power
     (cos/sin) curve. Bring every track to the same loudness first (-16 LUFS, a static gain per
     track measured with `ebur128`: two tracks of one album differed by 12.8 dB and the second came
     in far louder than the first went out, developer, 2026-11-12), then fade-in 1.5 s, fade-out
     3 s, volume 0.8. Script: `/root/ems-slides-video/live/music_crossfade.py` (writes a premix;
     assemble it with `make_live.py out <premix.mp3> ...` as a single track).
  3. **Before touching the video, send the developer a one-minute audio demo** with the crossing in
     the middle (30 s each side) and let them judge.
- Live-demo panel (side, 480 px): who acts now (card with icon and role, white with an orange left
  border), the circuit's steps with the current one highlighted, the caption, the centre's logo in a
  card of the same style as the "who" card, and the per-step progress bar as a 12 px orange stripe flush
  with the bottom edge (the mirror of the panel's top stripe). Tooling: `/root/ems-slides-video/live/`
  (`compose_steps.py`, `make_live.py`, `gen_bo_slides.py`, `record_bo_test.py`); never launch two
  `make_live.py` runs on the same output (killing a chain's parent shell leaves its child writing, and
  the file comes out corrupt: check `ffmpeg -v error -i video -f null -` reports nothing).
- When one deck yields several videos, each starts the same way (cover, the index of all blocks,
  the same index with this video's block highlighted in burgundy) and goes straight into the
  content, skipping the block's own title slide. The deck keeps its title slides for live
  presenting.
- **Music, who and what:** soft background music by a human author who can be credited on a final
  slide, never AI-generated (the point is to give independent artists visibility). Creative
  Commons, CC BY 4.0 or CC0 (avoid ND), checked on each track's own page, no AI flag. Cheerful but
  relaxed (it is a workplace), neither epic nor melancholic. **An artist used in any earlier EMS
  video is vetoed for good** (developer, 2026-12-02, repeated twice): every video gets artists
  nobody has heard in an earlier one. A new artist may be offered with several of their tracks so
  the developer picks one; an artist who already appears in a video is never offered again, and
  two tracks of one video come from different artists. The local `/root/ems-slides-video/live/music/`
  only holds used tracks: never a source, never a "provisional" fill. Artists already used: Jason
  Shaw (Audionautix), Scott Buckley, Kevin MacLeod, Lee Rosevere, HoliznaCC0, Cedrik Galke, Music
  for Creators, John Bartmann, Ketsa, Carlo Espin and Shane Ivers. Before calling a candidate a
  "repeated artist", check this list and the video's own tracks (a discarded track by the same
  author is not use).
- The rendering pipeline is not in this repo: on the developer's desktop box it lives in
  `/root/ems-slides-video/` (never keep it only under `/tmp`, which is wiped on reboot).

**Live demos in videos (developer, 2026-10-22):** informative slides alone show too little of how
EMS is used; a video about a screen includes a live demo of it, recorded in a real browser with
fictitious data. The recipe, the scripts and every gotcha are in
`/root/ems-slides-video/live/README.md` (read it before starting, it saves the trial and error of
the first one). In short: a throwaway `HttpCase` recorder (copied into `tests/`, deleted after) with
a fictitious fixture and the screen narrowed to it; viewport 960x720 at scale 1.5 captured with
`Page.captureScreenshot` from a second thread (the screencast ignores the scale, CSS `zoom` breaks
positions); a drawn cursor with hover and click dispatched in JS (real mouse events don't mix with
the capture loop); a clock warp in the page and the server for time-lapses; for live updates, three
test patches on the bus (websocket allowed, bus post-commit hooks run by `TestCursor.commit`,
`bus.bus._poll` from the start id); other people act through their own HTTP session
(`self.session = None` before `authenticate()`, which otherwise logs the recording browser out). The
demo is laid out as the app (1440 px) plus a 480 px panel with the clock and the text of each step.

**Clicks and time on screen in a live demo (developer, 2026-11-13: *"No quiero tener que hacer más
correcciones de la cuenta"*).** Both were corrected by the developer one by one in the walkout videos;
check them yourself before handing a video over:
- **Every click shows its orange ring.** The recorder's `_click()` draws the ring, waits 0.5 s (the capture
  runs at ~10 fps) and only then clicks: a click that changes the page removed the ring in the same
  instant and the video showed a cut circle. Never click in the same instant as the ring.
- **Minimum time per caption = max(6, 2 + characters/17) seconds** (the caption's title and text, tags
  excluded; reading speed ~17 characters/s plus 2 s to look at the screen). **Maximum 20 s** (longer feels
  like waiting), a time-lapse at most ~8 s, the first view of a screen ~10 s, and the **last step held at
  least 10 s** (one ended after 1 s). A step the compose step can only freeze (`_timing: {key: {hold: N}}`),
  trim (`trim`) or speed up (`rate`).
- **Run `/root/ems-slides-video/live/check_timing.py <recording> <captions.json> [--write]` before
  composing**: it computes every caption's real duration from `events.json` (rate/trim/hold included),
  lists those out of range and, with `--write`, writes the holds a too-short step needs. Deliver nothing
  with a step flagged. Then look at a contact sheet (`sheet.py`) and at the frames around three clicks.
- Editing a video's text or a screen: re-record and re-run these checks, never trust the previous
  recording's numbers.
