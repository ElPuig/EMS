# What's new

## Quality records: risks, nonconformities, improvements, observations and change plans (phase 3 of #495):

- New model `ems.quality.issue`, one model for the centre's four registries with a `type` (`risk`, `nc`, `om`, `obs`, `change`), under Quality > Records (list, form, facets per type, Open by default whatever the course).
- Rating computed as each registry does: risks impact 1-5 x probability 1-5 (low up to 8, medium up to 15); improvements, observations and change plans impact 0-10 x opportunity 0-10 (low below 30, medium below 70); nonconformities by impact (low below 5, medium below 8). Scales enforced by a constraint.
- Codes per registry and course: `RISC-2026-27-001`, `NC-…`, `OM-…` (improvements, observations and change plans share the 08.02 registry's counter).
- State as in the registries: New until it has actions, Analysed once it has actions and no evolution entry, then the state of its latest evolution entry. The evolution belongs to the record (`ems.quality.followup.issue_id`); its actions (the repair and corrective action of a nonconformity, the action of an improvement or risk) are its plan, have no follow-up of their own and take the record's state, so their responsible people keep the "Carry out the agreement" task until the record closes. A follow-up aimed at such an action is written on the record, server-side too.
- Origin catalogue `ems.quality.origin`, seeded in Catalan in `data/custom/quality/ems.quality.origin.csv` (12 origins, Proveïdors added), kept by quality coordination under Quality > Origins.
- Documents and links: an HTML field (where the old registries' links will be imported as they are) plus direct links to controlled documents and to minutes.
- Meetings > My proposals: any member of staff proposes an improvement or reports an observation in a short form (Department and Seminar Chiefs may also open a nonconformity), edits it while it is New and then follows its actions and evolution.
- Access: quality coordination, the committee, the Director and the administrator manage every record; the staff read their own proposals and the records whose actions they answer for, whose responsible people write the evolution. Only quality managers plan a record's actions (checked server-side). Risks reach nobody else.

## A workgroup can answer for an agreement or action:

- New field *Responsible workgroups* on agreements and actions (form, list, the minute's agreement cards and its PDF). The current members of the workgroup are responsible people: they read it, write its follow-up, get its task and follow it; whoever joins or leaves the workgroup later gains or loses the task of its open agreements.
- The management team, "Equip directiu", seeded as a workgroup in `data/custom/ems.workgroup.csv`, for the historical import and for agreements of other scopes it answers for.

# Changes

## Meetings > Agreements lists meeting agreements only:

- The actions of the quality records are reached from their record, from Quality > Actions and agreements and from their task.
