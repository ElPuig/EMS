# Erasmus+ economic management (issues #762, #1017, #1048)

The economy of each Erasmus+ project: its grant (awarded, amendments, final) and the transfers
SEPIE makes, what its mobilities and expenses **commit**, what has been **paid**, what is
**available**, the **organisational support** generated, warnings and an Excel export. Code:
`models/erasmus/economy.py`, views `views/erasmus/economy/views.xml`, export route in
`controllers/erasmus_export.py`, tests `tests/test_erasmus_economy.py`. The project's path and its
closure: `models/erasmus/project_path.py`, tests `tests/test_erasmus_project_path.py`. Its partners and its
three cards: `models/erasmus/project_money.py`, tests `tests/test_erasmus_project_money.py`.

**One source for every amount.** Nothing is typed twice: a mobility's commitment is its existing
`grant_amount` (phase 6), what has been paid comes from the existing grant payments
(`ems.erasmus.payment`) and invoices (`ems.erasmus.invoice` and their provisions). The new models
only hold what EMS had nowhere: the grant's amendments, SEPIE's transfers, the project's own
expenses and the organisational support rates.

```mermaid
erDiagram
    ems_erasmus_project ||--o{ ems_erasmus_project_amendment : "amendment_ids"
    ems_erasmus_project ||--o{ ems_erasmus_project_income : "income_ids (SEPIE transfers)"
    ems_erasmus_project ||--o{ ems_erasmus_expense : "expense_ids"
    ems_erasmus_project ||--o{ ems_erasmus_partner_share : "partner_share_ids"
    ems_erasmus_partner_share ||--o{ ems_erasmus_partner_payment : "payment_ids"
    ems_erasmus_project ||--o{ ems_erasmus_mobility : "mobility_ids (econ_* figures)"
    ems_erasmus_project ||--o{ ems_erasmus_group_mobility : "group_mobility_ids (grant_amount, econ_*)"
    ems_erasmus_project ||--o{ ems_erasmus_invoice : "invoice_ids"
    ems_erasmus_project ||--o{ ems_erasmus_project_document : "document_ids (category 03)"
    ems_erasmus_expense }o--o| ems_erasmus_mobility : "mobility_id (optional)"
    ems_erasmus_expense ||--o{ ems_erasmus_expense_reconciliation : "reconciliation_ids"
    ems_erasmus_support_rate }o..o{ ems_erasmus_project : "call_year + kind"
```

## Models

| Model | Purpose |
|---|---|
| `ems.erasmus.economy` (abstract) | The economic figures of a mobility, shared by the individual (`ems.erasmus.mobility`) and the group ones (`ems.erasmus.group.mobility`): `econ_state`, `econ_forecast`, `econ_committed`, `econ_paid`, `econ_pending` (stored computes) and `recovered_amount` (what the participant gave back). Each model gives its inputs in `_ems_economic_inputs()`; the arithmetic is the module function `economic_figures()`. |
| `ems.erasmus.project` (extended) | `call_year` (from the agreement number, `2026-1-ES01-...`, editable), `final_grant`, the stored totals below, `support_adjustment` + reason, the aggregated figures from before EMS (`legacy_*`), `economy_warnings`, and its documents of category *03 Finances* (the grant agreement and annexes, kept in the Documentation tab like every other document). |
| `ems.erasmus.project.amendment` | An amendment of the grant: date, amount (negative for a reduction), description, files. |
| `ems.erasmus.project.income` | A transfer SEPIE made: date, kind (prefinancing, further prefinancing, balance, other), amount (> 0; only a balance may be negative, the part given back to SEPIE), files. A *balance* sets the project's `final_payment_date` if empty (the documents' keeping period counts from it). |
| `ems.erasmus.expense` | An expense of the project outside the participants' grants (working meals, merchandising, dissemination, language preparation...): reference `DESP-<year>-<id>`, project, concept, category (*Organisational support* or *Other project expenses*), date, amount (> 0), supplier, optional mobility (of the same project, linked by the Erasmus team only), invoice or receipt files, notes; `state` to pay / paid / cancelled. Also `transferred_amount` (what was transferred, set when paid), `counted_amount` (stored: what it consumes of the budget, `_ems_value()`) and `corrected_from_id` (see *Expenses*). |
| `ems.erasmus.partner.share` | The part of the grant that belongs to a partner: entity, amount (> 0), agreement date and files; `paid_amount`, `pending_amount`, `unrequested_amount`. The entity is a name, not a contact: the Erasmus team cannot create contacts. |
| `ems.erasmus.partner.payment` | A payment to a partner (share, date, amount), `to_pay` / `paid` with the same transfer fields as an expense. It is no expense of the project. |
| `ems.erasmus.expense.correct.wizard` | *Correct*: the only way to change a paid (or cancelled) expense's figures, with a required reason posted in its chatter; sets `corrected`. |
| `ems.erasmus.expense.reconciliation` | Part of what was paid above an expense's corrected amount, settled: `kind` (`refund`, the money came back, or `adjustment`, accepted as a cost), amount, date, note (the reference or the explanation), who. Only created by its wizard, never edited. |
| `ems.erasmus.expense.reconcile.wizard` | *Reconcile the difference*, whole or in parts. |
| `ems.erasmus.project.balance.wizard` | *Record the balance*: the final grant; the balance is its difference with `received_amount`. |
| `ems.erasmus.project.reason.wizard` | The reason to cancel an expense or to reopen a closed project. |
| `ems.erasmus.support.rate` | Organisational support per participant: call year, action (KA121-VET / KA131-HED), kind of mobility (`SUPPORT_TYPES`), band of participants (`band_from`-`band_to`, empty = no limit) counted as `band_scope` says, set from the action and hidden in the list (issue #788; `same`: among the same kind of mobility, KA121-VET; `project`: among every participant of the project, KA131-HED), `min_days` (empty = any length), amount, conditions. Bands of the same year, action and kind never overlap (the error names the other rate and its band). Seeded from `data/custom/erasmus/ems.erasmus.support.rate.csv` (KA121-VET 2025 and 2026, KA131-HED 2026), frozen afterwards like every `data/custom/` record: a new year's rates are added in the app. |

## The project's path

`ems.erasmus.project` inherits the steps mixin of the call's and the mobilities' paths
(`ems.erasmus.steps.mixin`, see [erasmus.md](erasmus.md)); `_ems_project_steps()` lists its steps:

| Block | Step | Done when | Who |
|---|---|---|---|
| Subsidy | `grant` | `budget` > 0 | team |
| | `agreement` | a document of type `agreement` with a file | team |
| Payments | `invoices` | no invoice `to_review` (skipped without invoices) | team |
| | `refunds` | no expense to reconcile and no `refund_pending` of a mobility or a group participant | team |
| | `transfers` | nothing requested (`to_pay`) | Secretary |
| | `mobilities` | every mobility closed or cancelled (with none, the project's end date has passed) | each mobility's path |
| Improvement | `improvement` | every low survey has its improvement action (skipped without low ones; parallel) | team |
| Balance | `balance` | `final_payment_date` is set | SEPIE |
| Reports | `interim_report` | optional | team |
| | `final_report` | a document of type `final_report` with a file; parallel once the mobilities are closed, since SEPIE pays the balance after reading it | team |
| Closure | `close` | `closed_date` is set | team |

- The step's texts name people and documents, never amounts: the Head of Studies reads the path but
  not the economy. The amounts of the current step are in `path_rows_html`, with the economy's `groups=`.
- The team gets the current step as a task (`ems.mail_activity_erasmus_project_step`), unless EMS already
  asks for it (the review of each invoice, the Secretary's transfers: `_ems_step_activities()`). It is
  synchronised at once when a record that moves it changes (`ems.erasmus.step.source`) and hourly for what only a
  date changes (`ems.ir_cron_erasmus_project_path`). A step waiting for somebody else is listed in
  "Inici" by `pending._ems_waiting_steps()`, except `mobilities`, whose mobilities have their own rows.

### A closed project

`action_close` (every non-optional step done) sets `closed_date`/`closed_by_id` and archives the project.
From then on nothing of it changes, for anyone, EMS's own actions as superuser included, except its
organisational support (below):

- the project itself: `write()` refuses any field but `CLOSED_PROJECT_FIELDS` (the retention of its papers);
- its records: `ems.erasmus.closed.guard`, inherited by amendments, incomes, documents, expenses,
  reconciliations, payments, invoices, provisions and the participants' documents, refuses `create`, `write`
  and `unlink`, and moving a record into a closed project;
- its mobilities, groups and group participants: `ems.erasmus.project.member`, the same guard on what
  counts in the project's economy only (`MOBILITY_FIELDS`).

Why not record rules: EMS's own actions write as superuser (transfers, splits, the portal), which skips every
`ir.rule`, and Odoo has no built-in way to freeze a record's children.

**The organisational support is the exception** (issue #1048): what a project generated stays with the centre
and is spent for years. `ems.erasmus.expense._ems_guarded_projects()` leaves out the expenses of category
*Organisational support*, so they are registered, paid, undone, corrected, reconciled and cancelled on a
closed project without reopening it. Such an expense never changes category there and is never deleted
(it is cancelled). The path stays closed while one is to pay, and closing neither requires the support to
be spent nor warns about it.

A support rate changed later does not recompute a closed project. `Reopen the project` (team) asks for a
reason, posted in the history.

## The states of the money

| State | What | Where |
|---|---|---|
| Forecast | grants of the mobilities not confirmed yet | `forecast_amount` |
| Committed | grants of the confirmed ones and the other expenses | `committed_amount` |
| Requested | asked of the Secretary and not transferred | `requested_amount` (and `unrequested_amount`, the rest of what is pending) |
| Transferred | paid, with the bank's `transfer_reference` (required by the transfer wizard, also on the server) | `paid_amount` |

**An invoice is reviewed before it is paid.** It is created `to_review`, whoever enters it, with a to-do for the
Erasmus team. `action_review()` (team only) checks that it has an amount and that its shares add up, makes
it `to_pay` (*Payment requested*) and asks the Secretary: it pays nothing. `REVIEWED_FIELDS` (amount,
participants, group, project, supplier) changing on a requested invoice sends it back to `to_review`. The
transfer wizard refuses an invoice still to review. A project expense has no review: its transfer is asked
for when it is registered.

**The split of an invoice** gives the odd cents to the mobilities with the lowest id, whatever the order
they were chosen in: 100.01 € between two is 50.01 € and 50.00 €, each on its own mobility's project.

## Economic state of a mobility

The economic state never replaces the mobility's own state; it is derived from it:

| Mobility state | Phase | Group mobility state |
|---|---|---|
| *Defining the mobility* (`choosing`) | forecast | draft, enrolment, selection, waiting for validation |
| *Preparing*, *Closed* | committed | preparation, during the stay, on return, closed |
| *Cancelled* | cancelled | cancelled |

`economic_figures(planned, spent, paid, phase, requested, recovered)`:

- **planned**: the grant (`grant_amount`; for a group, the sum of its active participants' own
  grants, `ems.erasmus.group.participant.grant_amount`, students and accompanying teachers alike,
  entered on the group's *Grant and expenses* tab; each is counted **once**, in the group, never as
  a mobility of its own). Before the selection is approved a group has no participants, so no
  forecast.
- **spent**: what has been requested or invoiced out of it: the grant payments plus the provisions
  of services (individual), the collective invoices (group).
- **paid**: payments with state *paid* plus provisions whose invoice is paid (individual), paid
  collective invoices (group); minus `recovered_amount`.
- forecast: `econ_forecast` = grant, committed = only what has already gone out.
- committed: `econ_committed` = max(grant, spent): **paying never adds** a second expense, it only
  moves an amount from pending to paid; an invoice above the grant is still counted.
- cancelled: committed = what was paid and not given back (`adjusted` while above zero, then
  `cancelled`), so the rest of the grant is released.
- `econ_state`: forecast, committed, partial (something paid), paid (paid ≥ committed), cancelled,
  adjusted (cancelled with payments).

A change of grant, of payments, of the project (`project_id`) or of the state just recomputes:
nothing is duplicated, a mobility moved to another project takes its figures with it.

## Project totals (stored)

| Field | Formula |
|---|---|
| `grant_current` | `final_grant` once SEPIE recognises it; until then `budget` (grant awarded) + amendments |
| `received_amount` / `to_receive_amount` | SEPIE transfers / current grant - received |
| `forecast_amount` | Σ mobilities' `econ_forecast` |
| `other_expense_amount` | the expenses' counted amount (`_ems_value()`) + the project's invoices of no mobility (`_ems_loose_invoices()`: an invoice of a mobility is a provision, already in its grant) |
| `committed_amount` | Σ mobilities' `econ_committed` + other expenses + `legacy_committed` |
| `paid_amount` | Σ mobilities' `econ_paid` + what was transferred of the expenses and paid loose invoices + `legacy_paid` |
| `pending_amount` | committed - paid |
| `requested_amount` / `unrequested_amount` | Σ mobilities' `econ_requested` + expenses and loose invoices `to_pay` / pending - requested |
| `partner_amount` / `centre_amount` | Σ partners' shares / current grant - partners' shares |
| `partner_paid_amount` | Σ partners' payments made + `legacy_partner_paid` |
| `available_amount` | centre's part - committed (not the money received) |
| `grants_committed_amount` / `grants_paid_amount` | Σ mobilities' `econ_committed` / Σ mobilities' `econ_paid` |
| `grants_available_amount` | centre's part - what is committed besides the support - max(support expected, support spent); the support expected is `support_forecast` + `support_adjustment` + `legacy_support_generated` |
| `account_amount` | received - paid to the partners - `paid_amount` |
| `support_forecast` / `support_generated` | see below (`support_generated` includes `support_adjustment` and `legacy_support_generated`) |
| `support_expense_amount` / `support_balance` | counted amount of the expenses of category organisational support + `legacy_support_spent` / generated - spent |

### Partners, support left and the account

The issue's example, checked on the form, the list and the Excel (`EXAMPLE` in
`tests/test_erasmus_project_money.py`): grant 100,000 €, a partner with 20,000 €, 62,000 € of grants, 18,000 €
of support expected.

| | Before SEPIE's balance | Settled |
|---|---|---|
| Received / paid to the partner / grants paid | 80,000 / 15,000 / 50,000 | 100,000 / 20,000 / 62,000 |
| Support generated / spent | 12,000 / 5,000 | 18,000 / 5,000 |
| Centre's part | 80,000 | 80,000 |
| Available for grants | 80,000 - 62,000 - 18,000 = 0 | 0 |
| Support left | 12,000 - 5,000 = 7,000 | 13,000 |
| In the account | 80,000 - 15,000 - 50,000 - 5,000 = 10,000 | 13,000 |

- A partner's payment lowers the account and nothing else: it is neither committed nor paid. A project with one
  still to transfer cannot be closed (it is in `_ems_transfers()`, like any other).
- **Before EMS**: `legacy_support_spent` was already inside `legacy_committed` and `legacy_paid`, so it only
  lowers the support left (and it cannot exceed them, `_check_legacy_amounts`). `legacy_partner_paid` is apart
  from `legacy_paid`.
- `support_excess` on an expense: what it is above the support its project has left. It warns, never blocks.
- A final grant lower than the one awarded, on a project with partners: `review_partners` in the balance wizard.

They are stored so the panel can sum and group them. The organisational support depends on rates,
which no field links: `ems.erasmus.support.rate`'s create/write/unlink call
`projects.modified(['call_year'])` on the projects of the affected years, which recomputes them.

## Organisational support

`_ems_support_lines()` lists every eligible participant of the project, ordered by start date:

- individual mobilities not cancelled, with their `support_type` (stored compute, editable): a
  staff mobility is *courses and training* when its activity is a structured course, *job shadowing
  or teaching* otherwise; a student's is *long-term (ErasmusPro)* from 90 days on, *short-term*
  below. *Third country not associated* and *skills competitions, invited experts or hosted
  teachers* are only set by hand, and a later change of dates keeps them;
- group mobilities not cancelled: before the selection is approved, one line per **student place**
  (forecast only); afterwards, its active **student** participants. Leaders and accompanying
  teachers are never lines.

Each line takes the rate of the project's `call_year` and `kind` (never the current year's) for its
kind and its **position** (the band; the position kept for the Excel is the one the rate counted: among the same kind of mobility, or among the whole project when the rate's *Count the participants of* is *Whole project*; e.g. KA121-VET: 350 € up to the 100th short-term student, 200 €
from the 101st; KA131-HED: 400 € for the first 100 participants, students and staff together, 230 €
beyond), separately for the forecast (every line) and
for what is generated (only completed ones: individual *Closed*, group *on return* or *closed*). A
stay shorter than `min_days` generates nothing. A line with no rate, or with no dates when a rate
needs a minimum, has a `missing` reason, shown in the warnings and the Excel. The organisational
support is part of the grant awarded: it is never added to `grant_current`, and `support_balance` is
an internal indicator, not a certification of SEPIE.

## Expenses

- Registered by the team or the Secretary (`create`); each one is a to-do for the Secretary
  (`_ask_transfer()`, the same daily digest as payments and invoices).
- Paid with the same **transfer wizard** as grant payments and invoices (`TRANSFER_FIELDS` in
  `grant.py` maps each payable model to the wizard's field; `expense_ids` is added in
  `economy.py`), and undone with the same undo wizard, with its reason. Paying changes no total
  except *paid*: an expense counts in *committed* from the moment it is registered.
- While *to pay*, editable. Once paid or cancelled, `project_id`, `amount`, `category`, `concept`,
  `date` and `mobility_id` only change through *Correct* (team), which keeps the reason and marks it
  `corrected`; files, supplier and notes stay editable (the Secretary adds receipts).
- **Correcting a paid expense** never loses what was transferred (`transferred_amount`, set when it
  is paid and never changed by a correction). Above it: the expense keeps the transferred amount
  (still paid), EMS creates a new expense for the difference, *to pay*, with `corrected_from_id`
  pointing to the original and a to-do for the Secretary, and the original's history says so.
  Below it: the expense takes the new amount, `transferred_amount` stays, and the project counts
  what was really transferred (`counted_amount` = 0 if cancelled, max(amount, transferred)
  otherwise; committed and paid of the project use `_ems_value()`) and warns until the difference is
  reconciled.
- **Reconciling** never rewrites the payment: `transferred_amount`, `paid_date` and the reference stay.
  `to_reconcile_amount` = transferred - corrected amount - what is already reconciled. A *refund* lowers what
  the project counts (`refunded_amount`); an *adjustment* leaves it as it went out. Example: paid 220 €,
  corrected to 180 €: 180 € after a refund of 40 €, 220 € after an adjustment. A reconciled expense's transfer
  cannot be undone.
- **A disproportionate expense** (`is_disproportionate`: not paid, and more than what the project would have
  left without it) warns on its form while it is typed and on the project; it is never blocked.
- The expense lists total the `counted_amount` column (*Counted*); *Amount* has no total.
- *Cancel the expense* (team, only unpaid, with its reason in `cancel_reason`) and *Restore*. A paid expense cannot be deleted.

## Warnings (`_ems_economy_warnings()`)

Shown on the project's form, under its cards, and counted on the panel; they block nothing: committed above the centre's
part of the grant; expenses without an invoice or receipt; payments, invoices and expenses still to transfer;
expenses changed after payment; expenses paid above their corrected amount and not reconciled; a
disproportionate expense; a mobility paid above its grant (grant lowered after paying); a
cancelled mobility or group with money paid (to recover, or an eligible cost); participants with not
enough information for the organisational support.

## The projects' screen (issue #1065)

`view_erasmus_economy_panel_kanban`, with `js_class="ems_erasmus_projects"` (`erasmus_projects.{js,xml,scss}`);
what it shows is computed in `models/erasmus/project_board.py`, non-stored, from the figures above.

```mermaid
flowchart TB
  top["Organisational support to spend: ems_support_left()"] --> add[Add an expense: the short form, which asks for the project]
  cards["A card per project under way: card_money_html, card_turn_text, card_step"] -->|Carry on / Open it| form[Project form]
  lines["A line per closed project: card_money_html"] --> form
```

- **The total** is the sum of `support_balance` over `WITH_SUPPORT`: the projects under way and the closed ones that
  still have some, the same as the list's total with the opening filter. It does not depend on what is searched, so
  a search never makes it look as if there were less. The line under it says whose it is.
- **A card**: *for grants* (`grants_available_amount`, in red below zero), *support left*, *in the account*, whose
  turn it is and the current step of its path. The button is filled (*Carry on*) only when the step is the reader's.
- **A closed project** is one line, never folded (`_ems_fold_finished = False`), and has no path.
- The list, the pivot, the filters and the totals are the native ones: only the kanban changes.

| Who | Opens it from the menu | Amounts | What comes now | New project | Add an expense |
|---|---|---|---|---|---|
| Erasmus+ team, administrator | Yes | Yes | Yes | Yes | Yes |
| Secretary | Yes | Yes | Yes | No | Yes |
| Director | Yes | Yes | Yes | No | No |
| Head of Studies | No (by address only) | No | Yes | No | No |

The amounts carry `groups=ECONOMY_READERS` on the field, not only on the view, and `ems_support_left()` returns
nothing to anybody else. The opening filter reads `support_balance`, so whoever does not read the economy gets
another one with the same name, *Under way* (`active = True`): with the first one they got an access error.

**Why a kanban class and not only an arch:** a native kanban has no block above its groups that sums other records than
the ones shown. The controller adds that block and its one RPC; search, views and pager stay Odoo's.

**Cost**, 42 projects: 48 queries and 81 ms cold, 33 and 61 ms after (before: 44 and 105 ms, 33 and 89 ms), and no
query per card.

## Screens

- *Erasmus+ > Projects* (`action_erasmus_project`, an entry of its own in the bar since issue #789): one row per
  project (its state, support generated, spent and left, money in the account, warnings; the budget's figures
  in the column picker), every amount with its total. It opens with *Under way or with support left*
  (`current`): the closed projects show until their support is spent. Filters by action, final payment and
  *above the grant*, grouping by call year and action, and a pivot view to compare calls; a row opens the
  project's form. It opens as cards (see [The projects' screen](#the-projects-screen-issue-1065)).
- The project's form has the mobilities' shape: banner, blocks, the current step with its one button and
  its work open, **three cards** (*Available for grants*, *Support left* with its bar, *In the account*, each with
  where it comes from), the partners' card when it has any, the warnings, and, folded, *Movements* (its
  expenses), *Budget* (the **six figures** that add up: centre's part = committed + available, committed = paid +
  pending, forecast apart), "How is it calculated?" and the *Record* with the tabs. On a phone the cards
  stack. *Add an expense* (`action_add_support_expense`, the short form
  `view_erasmus_expense_quick_form`) is the filled one unless the current step has its own button. The form shows
  the same on a closed project, with the tag *Closed* and no step. The cards' HTML is built in Python with
  `Markup` (`_compute_money_cards`), as the path's, since each line is a sentence that depends on the project
  (with or without partners, other expenses).
  A new project only asks what it is.
- The project's **Economy** tab: the **Subsidy** block in the order the money flows
  (awarded `budget`, current, received, to receive, and `final_grant` only once the
  final payment arrives), amendments, SEPIE transfers, the partners with their payments, the organisational support and the figures from
  before EMS; the Actions dropdown's **Download the economy (Excel)**. Its *Services paid by the
  centre* and *Project expenses* tabs sit next to each other (issues #790, #791). The *Services paid
  by the centre* tab shows `all_invoice_ids` (non-stored, `_ems_invoices()`): the project's own
  invoices, its participants' (through their provisions) and its group mobilities', the same set
  the figures count (C34, 2026-11-13). A participants' invoice keeps `project_id` empty, since one
  can cover two projects; its `project_label` says *Various* then.
- *Payments > Project expenses* (`action_erasmus_expense`; its list has the *Register transfer* header button for the Secretary, who can select several), *Configuration > Organisational
  support rates* (the last call year's; `action_erasmus_support_rate` is the list, for every year).
- The mobility's *Grant* tab (issue #790): the economic state as a tag, a **Grant** block (grant,
  *Paid directly by the centre* `provision_amount`, *To transfer* `grant_net`) and a **Payments to the
  person** block (*Transferred* `grant_paid`, *Pending transfer* `grant_to_receive`, before leaving
  %); forecast, committed, paid and pending stay on the project; *Organisational support as* is
  folded away in a `<details>`. The group mobility's *Grant and expenses* tab: the same blocks for
  the group (grants, `expense_amount`, `pocket_total`, `pocket_paid_total`, `pocket_pending_total`) and
  each participant's grant (editable by the team), also on the participant's form. The participants' grants list has no total: the
  group's grant above it is the total (a withdrawn participant never counts). The SEPIE transfer's
  column is *Type*.

## Excel export

`project._ems_economy_xlsx()`, served at `/ems/erasmus/project/<id>/economy` (built on the fly,
never stored; each download is logged on the project's *Exports* tab, `ems.erasmus.export` with scope
`economy`). Sheets: *Summary* (the same stored totals as the panel), *Grants* (each mobility:
forecast, committed, paid, pending, given back), *Payments* (grant payments and invoices with their
receipts, state and transfer reference), *Expenses* (also what was transferred, refunded and is to reconcile), *Organisational support* (one row per line, with what is missing), *Grant
and income* and, with partners, *Partners* (their shares and payments). No accounting entries or invoices are generated. It names no document: the confidential ones
only leave in the project's ZIP for an audit, with its reason (see [records.md](records.md)).

## Access

| Model / field | Erasmus team | Secretary | Director | Head of Studies |
|---|---|---|---|---|
| Project economic fields (`groups=`) | rw | r | r | - |
| `ems.erasmus.project.amendment`, `.income`, `.support.rate` | rwcu | r | r | - |
| `ems.erasmus.expense` | rwcu (correct, cancel) | rwc (+ register and undo the transfer) | r | - |
| `ems.erasmus.invoice` | rwcu | rwc (issue #791: the Secretary enters services paid by the centre too, reading the mobilities to say whom for) | r | - |
| `ems.erasmus.partner.share` | rwcu | r | r | - |
| `ems.erasmus.partner.payment` | rwcu | r (+ register and undo the transfer) | r | - |
| `ems.erasmus.payment`, `.provision` | rwcu | r | r (never `bank_account`/`bank_holder`) | - |
| `ems.erasmus.expense.reconciliation` | r (created by its wizard) | r | r | - |
| `ems.erasmus.expense.correct.wizard`, `.reconcile.wizard`, `ems.erasmus.project.balance.wizard`, `.reason.wizard` | rwcu | - | - | - |
| The project's path | acts | r | r | r (no amounts) |
| Excel export | yes | yes | yes | - |

The Secretary reads each participant's name and grant in the project's warnings and in the Excel
export (she pays them) but does not open the mobilities themselves, and cannot read them: the
expense's `mobility_id` is read-only for her. Files uploaded in an expense, an amendment, a SEPIE
transfer, a project document or a diffusion action are tied to their record once saved
(`ems.attachment_link_mixin`, `models/shared/attachment.py`: it links files with no `res_id` to the
record and never deletes a removed one; `ems.attachment_mixin` builds on it and also deletes).

The administrator (`ems.group_academic_admin`) can do everything the team does. Changes to the
economic lines are checked in Python too (`_check_manager()`), and every amendment and SEPIE transfer
added, changed or deleted is posted in the project's chatter. The mobilities' and group mobilities'
`econ_*` fields and `grant_amount` (group) carry `groups=` so a teacher or a leader never reads
them; a group participant's own `grant_amount` and pocket money figures are also readable by the
group's leader and accompanying teachers (`ems.group_erasmus_group_teacher`, issue #764), its
`bank_account`/`bank_holder` only by the team, the Secretary and the administrator.

## Pocket money of group participants (issue #764)

Every active participant of a group mobility (students and accompanying teachers) receives what is
left of their own grant once the collective invoices are paid: their **pocket money**, transferred
by the Secretary as an ordinary grant payment (`ems.erasmus.payment`), with the same transfer and
undo wizards as the individual mobilities.

**Example.** 8 students (1,200 € each) and 2 teachers (1,500 € each): 12,600 €. The centre pays a
2,000 € flight and a 5,000 € hotel (collective invoices): 700 € per person. A student's pocket money
is 1,200 - 700 = 500 €, a teacher's 800 €: 5,600 € in all. The group's figures: committed 12,600 €
(the grants), spent 7,000 + 5,600 = 12,600 €, nothing counted twice.

```mermaid
erDiagram
    ems_erasmus_group_mobility ||--o{ ems_erasmus_group_participant : "participant_ids (grant_amount)"
    ems_erasmus_group_mobility ||--o{ ems_erasmus_invoice : "invoice_ids (split equally, computed)"
    ems_erasmus_group_participant ||--o{ ems_erasmus_payment : "payment_ids (group_participant_id)"
    ems_erasmus_mobility ||--o{ ems_erasmus_payment : "payment_ids (mobility_id)"
```

### What is shared with the individual mobilities

`ems.erasmus.payee` (abstract, `models/erasmus/payee.py`, loaded before the mobilities) holds the grant-payment logic both kinds of payee use:
`can_request_prefinancing` / `can_request_final`, the first payment (`prefinancing` or, at 100 %,
`single`) as the prefinancing percentage of the amount to transfer, the final one as what is left,
`_ems_left_to_pay()` and the portal's rows (`_ems_portal_grant()`). Each payee says what it transfers
(`_ems_payee_amount()`: an individual's `grant_net`, a participant's `pocket_amount`), its
percentage, when a payment may be requested and how a payment points at it (`mobility_id` or
`group_participant_id`; exactly one, checked).

### Fields

| Model | Field | Meaning |
|---|---|---|
| `ems.erasmus.group.mobility` | `prefinancing_percent` | Part of the pocket money paid before leaving (default **100**: one single payment); the rest on return. |
| | `no_direct_costs` | Edited through `travel_paid_by` (*Who pays the travel and accommodation*: the centre / each participant, non-stored with an inverse, issue #784), the same choice asked in positive. Each participant: no collective invoice can be added (blocked, with a warning on the form), each participant's pocket money is their whole grant. Cannot be set while the group has invoices. |
| `ems.erasmus.group.participant` | `invoice_share` | Their equal share of the group's collective invoices: each invoice's amount divided among the **active** participants, the cents left over on the first one (same rule as an individual invoice's shares). Computed, never typed. |
| | `pocket_amount` | `grant_amount - invoice_share` (below zero: a warning). |
| | `pocket_requested` / `pocket_paid` / `pocket_state` | What has been requested and paid, and *not requested*, *to pay*, *paid*. Read with sudo, so the leader sees them without reading the payments. |
| | `bank_account` / `bank_holder` | The IBAN (mod-97 checked) and holder the participant gives for the pocket money: a student on the portal, a teacher from *My bank account* on the group form, or the team. Empty: the contact's first bank account (a student's from the enrolment). |
| `ems.erasmus.payment` | `group_participant_id`, `group_mobility_id` | The participant paid; `partner_id`, `project_id`, `call_id` are stored computes from whichever payee it has. One first and one final payment per participant (unique index). |

### Requesting and paying

- *Request pocket money* (group form, Actions; team): one first payment per active participant
  with something to receive and none yet, from **Preparation** to **Closed**; *Request the final
  pocket money* only **on return** or **closed**, when the percentage is below 100. A participant
  with no IBAN (their own or the contact's) blocks the request, naming them.
- **One task per group for the Secretary** (not one per payment): an activity of type *Pay
  Erasmus+ pocket money* (`ems.mail_activity_erasmus_transfer`) on the group's first payment still
  to pay (the Secretary cannot open the group mobility), "pay the pocket money of <group> (N
  payments, total)", kept up to date as payments are requested, paid or undone (moved to the next
  payment to pay when its own is paid) and marked done once none is left
  (`group._ems_sync_transfer_task()`, called from `_ask_transfer()` and `_mark_paid()`).
- The Secretary pays them from *Payments > Grant payments* (filter and group by group
  mobility), several at once with one receipt, or from a payment's *Register the transfer of the
  whole group*.
- A teacher gives their account with *My bank account* (`ems.erasmus.bank.wizard`, only for their
  own participant record); a student on the group's portal page (`/my/erasmus/group/<id>/bank`).
  The portal's grant table is one template for both kinds of payee
  (`ems.portal_erasmus_grant_table`).
- **Closing** the group waits until every active participant's pocket money is requested and paid
  and no collective invoice is left to pay.

### Figures

The group's `_ems_economic_inputs()`: spent = collective invoices + pocket payments; paid = paid
invoices + paid pocket payments. A withdrawn participant who was paid is warned in the project
("record what they gave back"); the group's `recovered_amount` takes it.

### Who sees what

| | Erasmus team | Secretary | Director | Leader / accompanying teacher | Participant (portal) |
|---|---|---|---|---|---|
| Collective invoices of the group | rwcu | r | r | r (own group) | - |
| Grant, share, pocket money, state | rw (grant) | r (payments list, Excel) | r | r (own group) | own, on the portal |
| IBAN and holder | rw | r | - | - | own (writes it) |
| Payments | request | pay, undo | r | - (states only) | own rows |

`ems.erasmus.invoice` gets read access for `ems.group_erasmus_group_teacher` with a rule limited to
the groups they lead or accompany (plus an *all* rule for the team, the Secretary, the Director and
the administrator, so holding both never narrows them).

## Why not Odoo's accounting (`account.move`, `account.payment`)

EMS depends on `account` for enrolments (customer invoices to families), but the Erasmus+ economy
is its own models. Reasons:

- **What it records is not accounting.** Most of it is the SEPIE grant: the budget lines of the
  grant agreement, the prefinancing and final transfers, what each mobility commits, the
  organisational support generated per participant, what is given back. None of this has a place
  in `account.move`; it would have to be kept beside it anyway.
- **A participant's grant is not a vendor bill.** It is part of the subvention transferred to a
  student or teacher, with no invoice behind it. Recording it as a bill or a payment would need a
  journal, accounts and every participant set up as a vendor, for no use of the centre.
- **Services paid by the centre are split.** A *service paid by the centre* (`ems.erasmus.invoice`:
  a group's flight or hotel invoice) is divided among the group's active participants and lowers
  each one's pocket money (`invoice_share`, `pocket_amount`); one for some participants becomes
  provisions of their mobilities (*Paid directly by the centre* in their Grant tab). A vendor bill
  knows nothing of this. A *project expense* (`ems.erasmus.expense`) touches no grant: the two stay
  separate models because they do different things with the money (issue #791).
- **Access.** The Erasmus team are teachers. Creating and paying vendor bills needs accounting
  rights (`account.group_account_invoice`), which also let them edit and pay every invoice of the
  centre, the families' enrolment invoices included. With own models their rights stop at the
  Erasmus+ economy.

Open question (to check with the Secretary): if the centre's official accounting is kept outside
EMS, entries generated here would be a second, unofficial copy of it. The supplier invoices
(`ems.erasmus.invoice`, *Services paid by the centre*: hotels, flights) are the part closest to a native vendor bill, and could
become one if the centre ever keeps its accounting in Odoo.

## Install and upgrade

New models and stored fields only (issue #764: `ems.erasmus.payment.mobility_id` stops being required; the payment's `partner_id`/`project_id`/`call_id` become stored computes that keep their values): on an upgrade, Odoo creates the columns and computes every
stored figure for the existing projects and mobilities (`call_year` from each agreement number). The only
migration drops old translations of renamed labels (`migrations/18.0.0.59.0/pre-migrate.py`). The rates of the calls known so far are seeded once from `data/custom/` (clean install and
upgrade alike); the coordination adds the next years' in the app.
