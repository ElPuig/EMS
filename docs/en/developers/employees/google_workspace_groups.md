# Staff Google groups

Keeps the staff's membership of Google groups (issue #708), so that calendars shared with a group
reach the right people.

| Piece | File |
|---|---|
| `ems.google_group` (catalog) | `models/employees/google_group.py` |
| Membership of `hr.employee` | `models/employees/google_workspace_groups.py` |
| Google calls and the non-production guard | `models/shared/google_workspace_mixin.py` |
| `google_group_ids` on `hr.department` | `models/employees/department.py` |

## Why not an existing module

Odoo's `google_account`, `google_calendar` and `google_gmail` connect a user's own account (OAuth)
and `mail_group` is a mailing list inside Odoo; none manages Google Workspace groups, and neither
does any installed OCA module (nor did a search on 2026-12-01 find one). The pieces that do exist
are reused: the Directory API client of `google.workspace.mixin`, `queue_job`, `cr.precommit` and
`ems.in_use_guard.mixin`. Google's `groups.list(userKey)` would avoid keeping track of memberships,
but it does not work for this service account (see below).

## Who gets which groups

```mermaid
flowchart TD
    A[Account created by EMS] --> M[google_ws_groups_managed]
    D[Own department] --> W[Desired groups]
    O[Area management is transferred to] --> W
    T["Departments taught for<br/>teaching -> group -> study.managing_department_id"] --> W
    W --> P["each with the departments above it<br/>(parent_path) -> google_group_ids"]
    M --> S[_gw_sync_groups: add what is missing,<br/>remove what EMS added and is no longer desired]
    P --> S
```

- **Only accounts EMS creates are kept** while active (`google_ws_groups_managed`, set in
  `_gw_create_account()`). Accounts that existed before, or adopted by typing the corporate
  address, are never added to or moved between groups.
- A reinforcement group reaches a department through its main groups' studies
  (`ems.group.managing_department_ids`).
- With no teaching at all (course transition, schedule not loaded yet) the departments last
  taught for (`google_ws_taught_department_ids`) still count.
- `google_ws_group_ids` records what EMS added; only those are removed on a change. An archived
  catalog group is neither given nor taken away.
- `_gw_desired_groups()` is the single place the rule lives: another source of members (e.g. group
  tutors) would be added there.

## Suspension and reactivation (every account)

```mermaid
sequenceDiagram
    participant E as hr.employee
    participant Q as queue_job
    participant G as Google
    E->>Q: action_suspend_google_account() -> _gw_enqueue_groups()
    Q->>G: members.delete on every catalog group ("not a member" = nothing to do)
    Q->>E: google_ws_removed_group_ids
    E->>Q: action_reactivate_google_account() -> _gw_enqueue_groups()
    Q->>G: members.insert for each removed group
    Q->>E: managed account: then _gw_sync_groups()
```

- The service account cannot ask Google which groups an account is in (`groups.list(userKey)`
  answers 404 "Domain not found"), so every catalog group is tried. While only simulated, the ones
  EMS added are used.
- Groups not listed in the catalog are never touched, so a group that no department uses still has
  to be listed to be cleaned up.
- A removed owner leaves the group without them; the service account manages it anyway through
  its admin role.
- Accounts already suspended when #708 was deployed were not cleaned up.
- Deleting the employee record runs the removal synchronously.

## When it runs

`_gw_apply_groups()` reads the employee as they are and is queued with
`identity_key='gw_emp_groups_<id>'`. Changes of department, teaching or configuration are
collected and queued once, when the transaction is committed (`cr.precommit`), and wait
`GW_GROUP_SYNC_DELAY` (5 minutes), so a schedule import ends in one job per teacher. Nothing is queued while the catalog
is empty or the integration is disabled.

| Trigger | Where |
|---|---|
| Account created, suspended, reactivated | `google_workspace_integration.py` |
| Employee's department or "management transferred to" | `google_workspace_groups.py` (`write`) |
| Teaching added, moved or removed | `teaching.py` |
| Study's managing department | `study.py` |
| Group's study or main groups | `group.py` |
| Department's groups or parent | `department.py` |

A refusal about one group (400, 403, 404) is noted on the employee's history and does not stop the
others; it is retried on the next run or with **Sync Google groups**, offered on a suspended
account and on an active one that EMS keeps or that still has groups to go back to. Other errors
fail the job.

Teaching rows removed by the database itself (a group deleted with its teaching) trigger nothing:
the next run of that employee corrects it.

## Outside production

Every group change goes through `google.workspace.mixin._gw_group_call()` (and the only read,
`_gw_group_lookup()`), which follow `_gw_groups_mode()`:

| Mode | When | Effect |
|---|---|---|
| `live` | `ems.environment_type = production`, machine not `ems_server_role = dev`, dry-run off | Real calls |
| `simulated` | Everything else by default, and production in dry-run | Logged only |
| `test` | Not production and `ems.dev_google_groups_live = True` | Real calls, only for groups starting with `ems-test-` and accounts in `ems.dev_google_account_allowlist` |

The test mode ignores `google_ws_dry_run`, which stays on in development so no account is ever
created or suspended. A database that never declared its environment counts as non-production.
`devel.sh` deletes `ems.dev_google_groups_live` and prefixes every catalog group with
`ems-test-`.

### Testing for real on a development machine

1. Have one or two test accounts in the domain, and a service account key (preferably a
   development one with only the **Groups** privilege). A key restored from production cannot be
   read if the machine's `odoo.conf` `secret` differs: paste the key in Settings.
2. Set the system parameters `ems.dev_google_groups_live` = `True` and
   `ems.dev_google_account_allowlist` = the test accounts, comma separated.
3. Add `ems-test-...` groups to the catalog and use **Create in Google**.
4. Joining: create an employee whose suggested username is the test account (account creation is
   simulated, groups are real). Leaving: an employee whose work email is the test account, added by
   hand to a test group; suspend, check it left, reactivate, check it is back.
5. Delete `ems.dev_google_groups_live` when done.

## What Google answers

Checked against the real API on 2026-12-01 with temporary `ems-test-708-...` groups (one of them
as the member of the other, so nobody was involved), deleted afterwards. The centre's service
account already has the rights to create, read and delete groups and to manage their members.

| Call | Answer |
|---|---|
| `groups.get`, `members.insert`, `members.delete` on a group that does not exist | 403 "Not Authorized" (not 404) |
| `groups.insert` of an existing group | 409 "Entity already exists" |
| `members.insert` of a member | 409 "Member already exists" |
| `members.delete` of a non-member | 404 "Resource Not Found: memberKey" |
| `groups.list(userKey=...)` | 404 "Domain not found", member or not |
| `groups.delete` right after creating | may answer 404 for a few seconds |

The whole flow of `hr.employee` was then run against Google the same way: check, create, join,
leave on suspension, return on reactivation and leave when the department drops the group.

Not checked: the same calls with a user account as the member (only a group was used).

## Google side

The service account needs an admin role with the **Groups** privilege (read, create, manage
members), with no domain-wide delegation. Google cannot limit it to an organizational unit. A group
created by EMS has Google's default settings. Google does not add a shared calendar to a new
member's list: it emails them a link to add it (not for groups with more than 100 calendars).

## Access control

| Who | `ems.google_group` | `hr.department.google_group_ids` |
|---|---|---|
| Internal users | read | not visible |
| `hr.group_hr_user` (includes the secretariat and the Heads of Studies), `ems.group_academic_admin` | read, create, write, delete | read, write |

A group in use cannot be deleted or have its address changed (`ems.in_use_guard.mixin`). The form
buttons and **Sync Google groups** re-check the roles on the server.
