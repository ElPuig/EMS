# Technical Reference: equipment loans

A laptop lent to a student (until they finish their studies) or to a member of staff (until they leave the centre).

**Module files:** `models/equipment/{equipment_loan,loan_wizards,borrower}.py`, `views/equipment/loan.xml`, `security/rules/equipment.xml`, `data/custom/ems.authorization.template-equipment.csv`.

## Data model

```mermaid
erDiagram
    EQUIPMENT ||--o{ EQUIPMENT_LOAN : "is lent in"
    STUDENT |o--o{ EQUIPMENT_LOAN : borrows
    EMPLOYEE |o--o{ EQUIPMENT_LOAN : borrows
    EQUIPMENT_LOAN ||--o{ AUTHORIZATION : "a student accepts it"
    AUTHORIZATION_TEMPLATE ||--o{ AUTHORIZATION : "text"
```

Exactly one of `student_id`/`employee_id`, according to `borrower_type`. Two partial unique indexes (`init()`) keep one active loan (`assigned`, `prepared`, `delivered`) per laptop and per student, also when two people assign at once; `_ems_check_free()` gives the readable message before inserting. Staff may have more than one: `other_loan` only warns.

`ems.equipment.current_loan_id` (stored) is the active loan, and the laptop's state follows it. Only an `available` laptop is lent; `already_delivered` also takes one that lacks its addresses in EMS. `serial` is stored on the loan so that whoever may read the loan but not the inventory can search by it; `equipment_label` is the laptop's name for them (`compute_sudo`).

`vpn_ip` is a snapshot: the address is the laptop's, and the loan keeps the one it had.

## Circuit

```mermaid
stateDiagram-v2
    [*] --> assigned : create()
    [*] --> delivered : already_delivered (loading current loans)
    assigned --> prepared : action_prepare
    prepared --> assigned : action_undo_prepare
    prepared --> delivered : action_deliver (accepted + label read)
    delivered --> returned : action_return (label read)
    delivered --> lost : the laptop is retired as stolen or lost
    lost --> delivered : that retirement is undone
    assigned --> cancelled : action_cancel, or the borrower leaves
    prepared --> cancelled : action_cancel, or the borrower leaves
```

- `create()`/`write()` refuse everything the circuit sets unless `_ems_flow()` (a `SERVER_FLAG`) or `env.su`; whoever is lent the laptop is fixed at creation.
- On a new loan the label reader proposes the laptop: `ems_scan()` answers with the `values` to write on the form and saves nothing. `_ems_not_lendable()` says why a laptop cannot be lent, there and in `create()`.
- Delivering and returning go through `ems.equipment.handover_wizard`, whose `ems_scan()` must read the label of that very laptop.
- Returning it sends it to **Configuration** (`to_configure`) unless that box is unticked.
- A laptop with the guest user (`equipment.guest_user`) already installed is prepared as soon as it is assigned: Ansible has nothing to do.
- `origin_space_id` keeps the place it was in when delivered: it is the one proposed for its return, where the place is required.
- `ems.equipment.assign_wizard` lends to a group: each label goes to the next student without a laptop, `action_auto_assign()` gives a free one to each of them, and `taken_ids` keeps those already chosen out of the other lines.
- `group_id` follows the student while the loan is active and stays afterwards: a student who has left has no group.
- A laptop with no audience takes the borrower's; with the other one it is refused, because its VPN address belongs to another range.

## Accepting the loan

| Borrower | Where it is answered | Record |
|----------|----------------------|--------|
| Student | Portal, like any other authorization: the family of an underage student, or the adult student | `ems.authorization` with `loan_id`, form of type `equipment` |
| Staff | In EMS, on the loan; only the borrower (`is_borrower`), never for them | `staff_acceptance`, its date and `acceptance_text`, the text as it was accepted |

- Both forms are seeded archived in `data/custom/` until the centre checks their text; `action_ask_acceptance()` refuses while there is no active one.
- An accepted loan is final (`EmsAuthorization.write()`, `_ems_can_answer()`). After a refusal a new one is created.
- It lasts as long as its loan, not one course: the portal lists it whatever its `course_id`.
- The email is the centre's, not that of whoever prepares the laptops: `mail_layout_equipment`, sent and answered to the company's address (`_ems_centre_email_values()`).
- Whoever assigned the laptop hears of the answer in their daily summary (`ems.info_notice`). Staff get a task (`mail_activity_equipment_acceptance`).

## The borrower leaves, comes back or turns 18

`res.partner.write()` and `hr.employee.write()` react to `active`: loans not delivered are cancelled; a delivered one gets `borrower_left_date` and a `mail_activity_equipment_recover` task, named after them and the laptop (`_ems_task_summary()`), for whoever is chosen in Task Assignment or, with nobody chosen, the TAC coordination. Nothing is blocked: `_ems_leave_centre()` adds the pending laptop to its issues. Reactivating the person clears both.

`_ems_on_coming_of_age()` asks the student to accept it and keeps the family's as history; the loan does not change state.

## Access control

| Role | Loans | Actions |
|------|-------|---------|
| Equipment administrator, equipment manager | all | all |
| Secretariat | all, read | none |
| Tutor and every chief above them (`tutor_scope_user_ids`) | their students', read | none |
| Any member of staff | their own, read | accept it or not |

`res.partner.ems_equipment_label` (student list, form, filters) follows the same scope, computed per reader. `hr.employee.ems_equipment_label` is restricted to equipment and secretariat.

## Loading the current loans

Standard import with `static/import/equipment_loan.csv`: `borrower_key` (not stored) takes the student's IDALU or anybody's corporate email, and `already_delivered` starts the loan as delivered, still to be accepted.

## Cost

Measured with 1,146 active loans (synthetic, rolled back, cold): list for a manager 7 ms (4 queries), for a tutor 56 ms (27, most of them the first resolution of their scope; 4 ms warm); a page of students with the laptop column 27 ms against 17 ms without it; the "Without a laptop" filter 18 ms; the group assistant 6 ms, 30 ms with the laptops assigned automatically. Archiving a person costs one indexed query.

## Tests

`tests/test_equipment_loan.py`, `tests/test_equipment_loan_tour.py`, the portal answer in `tests/test_portal_actions.py`; screenshots in `tests/test_docs_screenshots_equipment.py`.
