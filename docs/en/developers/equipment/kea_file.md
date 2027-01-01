# Technical Reference: the file for Kea

Kea is the centre's DHCP server. A laptop always gets the same WiFi address, the one in EMS and in the [file for Ansible](ansible_file.md), when Kea has a reservation for its MAC address. EMS does not reach Kea: it gives the technician a file with the reservations to add.

**Module files:** `models/equipment/kea_wizard.py`, `models/equipment/file_mixin.py`, `models/equipment/equipment.py`, `views/equipment/equipment.xml`.

## The file

A JSON array, each element as Kea's manual gives it ("Host Reservations in DHCPv4"). It is the content of `reservations`, inside the WiFi network's `subnet4`:

```json
[
  {
    "hw-address": "c8:95:ce:00:00:01",
    "ip-address": "192.0.2.11",
    "hostname": "EX0MAV11"
  }
]
```

| Key | Source |
|-----|--------|
| `hw-address` | `ems.equipment.mac`, in lowercase. What Kea identifies the laptop by |
| `ip-address` | `ems.equipment.lan_ip` |
| `hostname` | The serial number (or the EMS code), only to tell them apart. Optional for Kea |

Kea rejects the whole configuration when two reservations of a network have the same MAC or the same address, so a changed one replaces the old one. `kea-dhcp4 -t <file>` checks a configuration without applying it.

## Which laptops need it

`kea_key` keeps the MAC and the address of the last file, and `kea_state` compares them with the current ones:

| `kea_state` | Condition |
|-------------|-----------|
| `missing` | In no file yet |
| `changed` | Its MAC or its address is not the one in the file: the reservation has to be replaced |
| `ready` | Same MAC and address as in the file |
| empty | Retired, or its category does not need addresses |

- The assistant takes those `missing` or `changed`, or the chosen ones. Without a MAC or a WiFi address they are left out.
- A laptop created with `installed_username` was in use before EMS, so it counts as reserved with the addresses it comes with. One of them left empty matches anything when it is filled in later.
- `kea_key` and `kea_state` are only written by the server, like the rest of the flow's fields.

## Access control

Equipment administrators and managers.

## Tests

`test_kea_*` in `tests/test_equipment.py`, `test_equipment_kea_tour`.
