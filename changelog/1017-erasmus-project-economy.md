# Breaking changes

## Paying an Erasmus+ service needs its review and a reference (issue #1017):

- The Secretary can no longer pay a newly entered invoice (service paid by the centre) straight away: the Erasmus+ team reviews it first. The ones already waiting to be paid are not affected.
- Registering a transfer asks for the bank's reference, for grants, services and project expenses.

# What's new

## Erasmus+ project path (issue #1017):

- A project's form has the shape of a mobility's (#1002): six blocks (Subsidy, Payments, Improvement, Balance, Reports, Closure), the current step with who has it and one button, its amounts, and the rest folded or in Actions. A new project only asks what it is.
- The steps cover the grant awarded, the agreement, the invoices to review, what has to come back, the Secretary's transfers, the mobilities, the improvement actions, SEPIE's balance, the interim and final reports and the closure. The team's current step is a task, and shows in "Pendent".
- "Record the balance" works out what SEPIE pays, or what the centre gives back, from the final grant.
- A closed project is archived and read-only, with its expenses, invoices, payments, grants and documents. Reopening it asks for a reason.

## Six budget figures that add up (issue #1017):

- Granted, committed, available, forecast, paid and pending are always in sight on the project, with how each one is calculated folded below, and what is pending split into requested and not requested yet.

## Reconciling an expense corrected after paying it (issue #1017):

- When an expense is corrected below what was paid, the difference is settled with a refund or an adjustment, whole or in parts. The payment is never rewritten, and the difference stays on the project's path until it is 0.

# Changes

## Reviewing an Erasmus+ invoice is not paying it (issue #1017):

- A new invoice is "To review" and the Erasmus+ team gets a task. Reviewing it requests its payment from the Secretary; if its amount, supplier, project or participants change afterwards, it has to be reviewed again.
- The odd cent of an invoice split among several people always goes to the mobility created first.

## Erasmus+ expenses (issue #1017):

- An expense above what the project has left gives a warning, without blocking it. Cancelling an expense asks for the reason.

## Erasmus+ economy in Excel (issue #1017):

- It carries the state and transfer reference of each payment, and what each expense had refunded or left to reconcile. Every download is logged on the project.

# Internal changes

## Erasmus+ closed projects guarded on the server (issue #1017):

- One mixin refuses to add, change or delete any record of a closed project, also from EMS's own actions.
- A migration (`18.0.0.57.2/pre-migrate.py`) drops the old translations of three texts that changed.

# Related with

- Closes #1017
