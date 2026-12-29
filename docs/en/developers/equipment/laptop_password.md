# Technical Reference: the password of a lent laptop

EMS generates the password of the borrower's user on the laptop, keeps it encrypted and gives Ansible only its hash. Whoever may see it asks for it in EMS or on the portal, and each time is written down.

**Module files:** `models/equipment/equipment_password.py`, `models/equipment/ansible_wizard.py`, `controllers/portal_laptop.py`, `views/equipment/loan.xml`, `views/portal/portal_laptop.xml`.

```mermaid
erDiagram
    EMS_EQUIPMENT_LOAN ||--o{ EMS_EQUIPMENT_PASSWORD : "password_ids (one, two while it is being changed)"
    EMS_EQUIPMENT_LOAN ||--o{ EMS_EQUIPMENT_PASSWORD_VIEW : password_view_ids
    EMS_EQUIPMENT_PASSWORD_VIEW }o--|| RES_USERS : user_id
```

## How it is kept

- Encrypted with Fernet and the key EMS derives from `secret` in `odoo.conf` (`res.company._get_fernet_key()`), so a copy of the database is not enough to read it. On another server, or if `secret` changes, the passwords cannot be read: generate new ones.
- `hashed` is SHA-512 crypt, what `/etc/shadow` takes. It is what goes in the `password_hash` column of the [file for Ansible](ansible_file.md).
- Nobody has access to `ems.equipment.password`, administrators included. `_ems_passwords()` checks who asks, writes the row of `ems.equipment.password_view` and decrypts.
- It is shown in a notification, so that no assistant's table ever holds it, and on the portal with `Cache-Control: no-store`.

## Life of a password

```mermaid
stateDiagram-v2
    [*] --> pending: downloading the file for Ansible, or "Change the password"
    pending --> applied: "Mark as prepared", or "The new password is on the laptop"
    pending --> [*]: changed again
    applied --> [*]: a newer one is applied
```

- While a change is pending, both are shown: the laptop keeps the old one until Ansible runs.
- A loan in use with a pending password goes into the file with the action `password`.
- Cancelling the loan deletes them. After a return they are kept until the laptop is prepared for somebody else, because the user is still on it.
- A loan loaded as already delivered has none until somebody changes it.
- A laptop with the guest user has none: `action_new_password()` refuses it.

## Who sees it

| Who | When |
|-----|------|
| Equipment administrators and managers | Always |
| The student's tutor and the chiefs above them (`user_acts_as_tutor()`) | While the loan is assigned, prepared or delivered |
| The borrower: staff in EMS, the student on `/my/portatil` | Once delivered |
| Secretary, other teachers, the family's portal user | Never |

Only equipment administrators and managers change it and read the log.

## Tests

`tests/test_equipment_password.py`, `tests/test_equipment_password_tour.py`, and `/my/portatil` in `tests/test_portal_menu.py`.
