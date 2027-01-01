# Technical Reference: the file for Ansible

The centre's laptops are installed and maintained with Ansible, from a server EMS does not reach. EMS gives the technician a CSV with what each laptop needs, its user included, so Ansible runs only once for each; the script on that server writes Ansible's files from it.

**Module files:** `models/equipment/ansible_wizard.py`, `models/equipment/file_mixin.py` (the download, shared with the [file for Kea](kea_file.md)), `views/equipment/{equipment,loan}.xml`.

## Columns

| Column | Source |
|--------|--------|
| `serial`, `lan_ip`, `vpn_ip` | `ems.equipment`. `vpn_ip` has no mask |
| `username` | Part before the `@` of the borrower's corporate email (`_ems_borrower_username()`), or `convidat` (`GUEST_USER`) when the laptop has **Guest user** |
| `usercomment` | The borrower's name, without `:` or `,`, which separate fields in the system's own files; "Convidat" for the guest user |
| `olduser` | The user to remove: the one the laptop has, `usuariinstall` on a new one, empty when it is the same person |
| `action` | `new` (install), `reassign` (only change the user, without reinstalling) or `password` (in use: only change the password) |
| `destination` | `alumnes` or `professors`, from the laptop's `audience` |
| `password_hash` | SHA-512 crypt of the user's password, generated on the first download. Empty for the guest user, whose password EMS does not keep. See [Laptop password](laptop_password.md) |

No private keys and no passwords, only the hash: the VPN keys never leave the server, and the script takes them from its own file by `vpn_ip`.

## Which user a laptop has

`ems.equipment.installed_username`, empty while the laptop has not been installed.

```mermaid
sequenceDiagram
    participant L as Loan
    participant E as Laptop
    L->>E: action_prepare(): previous_username = installed_username
    L->>E: installed_username = username
    Note over L,E: action_undo_prepare() puts the previous one back
```

A loan loaded as already delivered sets it too. Returning the laptop does not change it: the user is still there until the next one is prepared.

## The assistant

`ems.equipment.ansible_wizard`: the chosen laptops or loans or, from the menu, every assigned one, those in use whose password has been changed and those waiting for the guest user (`guest_ids`, with no loan). Each line shows what the laptop lacks (serial number, WiFi or VPN address, a corporate email, a name Ubuntu accepts as a user); those lines are left out of the file. Downloading stamps `ansible_date` on the loans and `ansible_key` on the laptops ([equipment.md](equipment.md)). The laptop is marked by hand (`action_configured()`, on the laptop or on its loan), once Ansible has finished without errors.

## Access control

Equipment administrators and managers.

## Tests

`test_ansible_file*` in `tests/test_equipment_loan.py`, a step of the loan tour.
