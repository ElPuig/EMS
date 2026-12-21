# What's new:

## Erasmus+ project: its money at a glance (issue #1048):

- Three cards right under the current step answer what the centre kept on a spreadsheet: *Available for grants*, *Support left* (with how much has been spent) and *In the account* (to compare with the bank). Each says in one line where its figure comes from. On a phone they stack.
- *Add an expense* opens a short dialog (project with the support it has left, concept, amount, date, invoice). Going over the support left warns and never blocks.
- A project has a tag, *Under way* or *Closed*, on its form and on the list.

## Erasmus+ project partners (issue #1048):

- A project can have partners: entity, the part of the grant that is theirs and the signed agreement. Every figure of the centre is calculated on the *centre's part*.
- The team asks for a payment to a partner and the Secretary transfers it with the usual wizard (reference and receipt). It only lowers the account: it is no expense. A project with one still to transfer cannot be closed.
- Recording a final grant lower than the one awarded warns to review the partners' part. The agreements and receipts go out in the project's ZIP, and the Excel has a *Partners* sheet.

# Changes:

## Erasmus+ projects list (issue #1048):

- It shows support generated, spent and left and the money in the account, with totals; the budget's figures are in the column picker. Closed projects stay on the list until their support is spent. On a phone it opens as cards.

## Erasmus+ project form (issue #1048):

- The six figures of the budget are folded under *Budget*, next to *Movements* and *How is it calculated?*. With partners, *Available* is the centre's part minus committed; without them nothing changes.
- A new project expense is *Organisational support* by default.

## Erasmus+ organisational support of a closed project (issue #1048):

- The support a closed project has left is still spent without reopening it: its support expenses are registered, paid, corrected and cancelled. Everything else of it stays read-only, and an expense of a closed project neither changes category nor is deleted.

## Erasmus+ projects from before EMS (issue #1048):

- New fields for the organisational support spent and what was paid to the partners before EMS. The support is already part of what was committed and paid then, so it is not counted twice.

# Internal changes:

## Migration (issue #1048):

- `migrations/18.0.0.58.2/pre-migrate.py` drops the old Catalan and Spanish translations of four renamed texts so the new ones load (production does not overwrite translations). Fold it into the release version's folder if that one is lower.

# Related with

- Closes #1048
