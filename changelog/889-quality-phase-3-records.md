# What's new

## Quality records: risks, nonconformities, improvements, observations and change plans (phase 3 of #495):

- New model `ems.quality.issue`, one model for the centre's four registries with a `type` (`risk`, `nc`, `om`, `obs`, `change`), under Quality > Records (list, form, facets per type, Open by default whatever the course).
- Rating computed as each registry does: risks impact 1-5 x probability 1-5 (low up to 8, medium up to 15); improvements, observations and change plans impact 1-10 x opportunity 1-10 (low below 30, medium below 70); nonconformities by impact (low below 5, medium below 8). Scales enforced by a constraint.
- The type is chosen on opening the record and cannot be changed afterwards by anyone, nor its code (checked server-side): an improvement never becomes a nonconformity, a new record derives from it instead.
- The form is a single page with no tabs: at the top, the same coloured band as on its card (code, type and *Overdue*), then the description, large, two strips with the facts and rating and with the source (origin, documents and links), then analysis, actions as cards, efficacy, evolution and related records, each as tall as its content so a record fits in little more than one screen. *My proposals* follows the same layout. The cards widget (`ems_record_cards`) gains a `hide_empty` option for read-only cards.
- The plan of a record is the registries' own: one action, or a nonconformity's repair and corrective ones, enforced on the server and in the import. Impact, opportunity and probability are dropdowns on their scale (1 to 10; 1 to 5 for risks), blank until rated.
- Required fields by phase, checked on the server: process and origin to open a record from Quality; the complete rating, the date of the proposal, who answers for each action and a nonconformity's cause to add its action; the whole plan and the efficacy criteria to add evolution. The staff's proposals still ask only for the type and what was seen, and quality may close one with no action, explaining why. An imported record that lacks something can be corrected, and asks for it on its next action or entry.
- What EMS works out (code, state, total, rating...) is refused by the server when somebody writes it, on records and on agreements alike: a state only changes through an entry that says why.
- Evolution entries read oldest first, with the new one last; the state is chosen in the row; *Written by* is whoever writes the entry and cannot be changed (also on the follow-up of agreements).
- The list opens on *My processes* (the user's own, by the post they hold) and *Open*, grouped by type and process; removing the facet shows them all. State and rating are coloured labels, and an open record with an action past its deadline carries an *Overdue* label (with its filter). Each process gets its owner, a post (new field, filled from the centre's process map, migration `18.0.0.60.1` for existing installations). Records with no process yet appear under quality coordination's.
- Dashboard, under Quality > Records and the first screen on clicking Quality (the process map was; it stays in Documentation, still the first entry of the menu): open records by type and state, those to analyse, in review, high-rated and overdue, and by process. Filters for *My processes* (on by default), origin and rating; every figure opens those records as cards (new kanban view, also available in *All records*) with a *Sort by* control: entry date, type, rating, state or code. Type, state and rating are sorted by what they mean, in the list too. The list, now *All records*, gains filters by state, by rating and for records with no process.
- Codes per registry and course: `RISC-2026-27-001`, `NC-…`, `OM-…` (improvements, observations and change plans share the 08.02 registry's counter).
- A record's actions are numbered within it (`NC-2026-27-007/1`, `/2`…), never from the centre's agreements counter, which keeps no gaps (found taking the manual's screenshots: they were taking `ACORD-CEN-…` numbers).
- State as in the registries: New until it has actions, Analysed once it has actions and no evolution entry, then the state of its latest evolution entry. The evolution belongs to the record (`ems.quality.followup.issue_id`); its actions (the repair and corrective action of a nonconformity, the action of an improvement or risk) are its plan, have no follow-up of their own and take the record's state, so their responsible people keep the "Carry out the agreement" task until the record closes. A follow-up aimed at such an action is written on the record, server-side too.
- Origin catalogue `ems.quality.origin`, seeded in Catalan in `data/custom/quality/ems.quality.origin.csv` (12 origins, Proveïdors added), kept by quality coordination under Quality > Origins.
- Documents and links: an HTML field (where the old registries' links will be imported as they are) plus direct links to controlled documents and to minutes.
- Meetings > My proposals: any member of staff proposes an improvement or reports an observation in a short form (Department and Seminar Chiefs may also open a nonconformity), edits it while it is New and then follows its actions and evolution.
- Access: quality coordination, the committee, the Director and the administrator manage every record; the staff read their own proposals and the records whose actions they answer for, whose responsible people write the evolution. Only quality managers plan a record's actions (checked server-side), the Director included through a rule of its own. Only they have the Quality > Records menu: the staff reach a record from their action, their task or My proposals. A record's actions hang off no scope (not even the centre's, which the whole staff reads), so risks and their actions reach nobody else.

## A workgroup can answer for an agreement or action:

- New field *Responsible workgroups* on agreements and actions (form, list, the minute's agreement cards and its PDF). The current members of the workgroup are responsible people: they read it, write its follow-up, get its task and follow it; whoever joins or leaves the workgroup later gains or loses the task of its open agreements.
- The management team, "Equip directiu", seeded as a workgroup in `data/custom/ems.workgroup.csv`, for the historical import and for agreements of other scopes it answers for.

## Importing quality records from a template:

- Wizard *Import records*, a button in the header of Quality > Records (quality coordination only), like the grade spreadsheet: it gives out an EMS template (Records, Actions and Evolution sheets, drop-down lists of types, processes, origins, posts and states, plus the workgroups and controlled documents), checks the filled file listing every error with its sheet and row before anything is written, and then imports records with their actions and evolution.
- A post is found by its other spellings word by word: *Director/a de departament* is also *Director de departament* and *Directora de departament*.
- An evolution date before 2000 or in the future is an error. Warnings, which do not stop the import, for an entry or proposal date like that, or a closed record whose latest entry leaves it open. The evolution is ordered by date, so a mistyped year (`0204`) changed the state of 11 records in the rehearsal.
- Quiet and idempotent: open actions give their task but nobody gets a notice; a record whose reference is already in EMS is left untouched, so a file can be uploaded again.
- EMS knows no centre's own format: bringing in existing registries is a migration of each centre, which fills the template. Rehearsed on this dev database with the centre's three registries converted by a script outside the module: 253 records, 280 actions and 558 evolution entries, checked in 0.5 s and imported in 2.5 s.
- Quality coordination may now read posts and workgroups (needed to choose a responsible when it holds no teaching role).

# Changes

## Meetings > Agreements lists meeting agreements only:

- The actions of the quality records are reached from their record, from Quality > Actions and agreements and from their task.

## Dates of the follow-up entries:

- A follow-up entry of an agreement or a quality record can no longer be dated in the future, before 2000 or before an entry already there (same day allowed), and a corrected date stays between its neighbours: the latest entry sets the state. Checked on the server; what a minute writes keeps the meeting's date.

# Fixes

## Overdue agreements and actions:

- An agreement or action became overdue only if it was saved after its deadline: the mark was stored and nothing recomputed it. It is now worked out when read, and the *Overdue* filter with it. Its lists show state and *Overdue* as coloured labels, like the quality records, instead of the whole row in red.

# Internal changes

## Shared spreadsheet cell helper:

- `models/shared/spreadsheet.py`'s `cell_text()` reads a spreadsheet cell as text (a whole number without `.0`), now used by the quality import and by the three grade importers, which each had their own copy.
