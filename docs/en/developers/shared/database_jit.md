# PostgreSQL's JIT is off for the EMS database

PostgreSQL can compile a query before running it (JIT). It decides by the query's *estimated* cost
(`jit_above_cost`, 100,000), which grows with the history kept. EMS runs short queries, many of them
with record rules the planner overestimates: with several courses of data they pass the threshold,
and the compilation takes several times longer than the query. EMS therefore sets `jit = off` on its
own database, and only there: never on the PostgreSQL server or on the user (issue #1097).

## How

`res.company._ems_turn_jit_off()` (`models/settings/company.py`), called from `_register_hook()`, runs
`ALTER DATABASE <the connected database> SET jit = off`.

```mermaid
flowchart TD
    A["Odoo loads the database<br/>(install, upgrade or start)"] --> B{"Has the database<br/>a jit of its own?"}
    B -- "yes, on or off" --> C[Left as it is]
    B -- no --> D["ALTER DATABASE ... SET jit = off"]
    D -- done --> E[INFO in the log]
    D -- refused --> F["WARNING with the command to run;<br/>the start goes on"]
```

It is not a migration because the setting belongs to the PostgreSQL server: neither `pg_dump` nor
`CREATE DATABASE ... TEMPLATE` carries it. Checking it on every load (one short query) covers all the
cases with the same code:

| Case | When it is set |
|---|---|
| Clean install | At the end of `odoo -i ems` |
| Upgrade or deploy | At the end of `odoo -u all` (`upgrade.sh`); the service starts afterwards, so all its connections have it |
| Restored database (`scripts/restore_backup.sh`, `devel.sh`, the deploy's rollback) | In the upgrade that follows, or at the first start |
| Test clones | When each clone loads |

PostgreSQL reads the setting when a connection opens. When it is set by a start of the service itself
(a database restored without upgrading it), the connection that loaded the database keeps JIT until it
is closed; those opened afterwards don't have it.

The database's owner may change it, and the user Odoo connects with normally owns it. Otherwise EMS
works the same, and each start logs a warning with the command an administrator has to run.

## Checking and undoing it

```
sudo -u odoo psql -d ems -c "SHOW jit"  # off
sudo -u odoo psql -d ems -c "\drds"   # the settings of each database
```

| Wanted | Command | Afterwards |
|---|---|---|
| JIT back on for good | `ALTER DATABASE ems SET jit = on;` | EMS respects it: any `jit` set on the database is the administrator's choice |
| Back to EMS's choice | `ALTER DATABASE ems RESET jit;` | EMS turns it off again at the next start |

Restart Odoo after either, so that no open connection keeps the previous value.

## Measurements

On a copy of the development database with ten courses' worth of history (155,000 roll-calls, 2.6
million lines, 170,000 check-ins, 990,000 messages), PostgreSQL 16, in milliseconds, medians with
Odoo's cache empty:

| Operation | JIT on | JIT off |
|---|---|---|
| Roll call History, teacher | 481 | 56 |
| Attendance analysis by subject and student, teacher | 1,350 | 202 |
| Attendance analysis by group and student, teacher | 1,444 | 189 |
| Academic history of a student | 301 | 64 |
| Attendance analysis by group and student, administrator | 1,440 | 1,215 |
| Attendance analysis by student, administrator | 762 | 856 |
| Attendance report of a group, whole history | 3,311 | 3,229 |
| Guard duty board | 343 | 342 |
| Course transition preview | 800 | 804 |
| Daily summary of 40 people | 574 | 582 |

The only one that gets slower adds up every line of the ten courses at once, and by a tenth of a second.
The 458 list, kanban, pivot and graph views an administrator and two teachers reach, and the scheduled
jobs, take the same either way, except the History. With the past courses archived, as the
course transition leaves them, nothing is clearly slower without JIT.

With one term of data it already shows: a teacher's History takes 59 ms with JIT and 25 without it, and
nothing measured is clearly slower. The check at each start takes 0.1 ms.

Raising `jit_above_cost` instead doesn't work: the estimated cost of the queries JIT slows down
(131,000 for a teacher's analysis, 2.6 million for the History) is higher than that of the one it
speeds up (123,000).
