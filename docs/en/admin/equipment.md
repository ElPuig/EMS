[Català](../../ca/admin/equipment.md) | [Castellano](../../es/admin/equipment.md) | [English](equipment.md)

---

# Laptop inventory

Which laptops the centre has, where they are and whether they are still there. Everything is in the **Equipment** menu.

**Who uses it:** the TAC coordination (may do everything), Direction and the Heads of Studies (register, edit, count and retire) and the Secretariat (read only).

---

## What a laptop goes through

| State | What it means | Where it is |
|-------|---------------|-------------|
| **Received** | It is in a delivery note and its label has not been read yet | Reception → Register equipment |
| **Registered** | It is in EMS, but has to be configured | Configuration → Equipment to configure |
| **Available** | It can be lent | Inventory → Equipment |
| **Assigned** | It is known whose it will be, but they do not have it yet | Inventory, and Configuration while it has to be prepared |
| **Lent** | The student or member of staff has it | Inventory and Loans |
| **Retired** | Stolen, lost, withdrawn... | Inventory, with the filter **Retired** |

EMS changes the state by itself as things get done.

---

## Looking up the laptops

**Equipment → Inventory → Equipment**

Search by serial number, SACE code, model or place. At first it shows those available, assigned and lent; remove the filters to see them all. The other filters tell students' laptops from teachers', and show those not checked yet, those without a delivery note and those retired.

![List of laptops](../../assets/admin/admin-equipment-list.png)

---

## Finding a laptop by its label

**Equipment → Inventory → Find by its label**

Type the serial number, use the barcode reader or the camera, or choose a photo of the label. The laptop's form opens. If it is not registered, EMS says so: register it in [Reception](equipment-delivery.md).

![Finding a laptop by its label](../../assets/admin/admin-equipment-scan.png)

> A phone's camera only works if you opened EMS through its usual address (https). The photo always works.

---

## A laptop's form

![A laptop's form](../../assets/admin/admin-equipment-form.png)

- **For**: whether it is lent to students or to teachers. Set it before writing the VPN address.
- **VPN address**: given by the TAC coordination. It cannot be repeated or fall outside the ranges of its audience.
- **User on the laptop**: the one created on it. EMS updates it when a loan is prepared. For a laptop somebody already used, write it by hand or in the import's `installed_username` column: if empty, Ansible installs it from scratch.
- **Place**: the classroom or store where it is kept.
- **Current loan**: who has it. The **Loans** tab keeps its history. To lend it, click **Actions → Lend** (see [Laptop loans](equipment-loans.md)).
- **Photo of the label**: the one it was registered from. If there is none, upload it on its tab.
- **Last seen**: the last day somebody read its label. Empty means nobody has checked yet that it is at the centre.

---

## Configuring the laptops

**Equipment → Configuration → Equipment to configure** (TAC coordination, Direction and the Heads of Studies)

![Equipment to configure](../../assets/admin/admin-equipment-configure.png)

The **To do** column says what each one needs:

| To do | What to do |
|-------|------------|
| **Write its addresses** | Open its form and fill in **For**, **VPN address** and **WiFi IP address**, or [give them to several at once](#giving-addresses-to-several-laptops). The laptop becomes **Available** |
| **Prepare it for its borrower** | It is assigned to somebody: download the [file for Ansible](equipment-loans.md#preparing-and-handing-over), run it and click **It is configured** |
| **Prepare it with the guest user** | The same, with the user `convidat` |
| **Check it: it has been returned** | Check it and click **It is configured** |
| **Change its password** | Download the file for Ansible, run it and click **It is configured** |

The **Ansible file** column says whether the laptop is already in a file (**Generated**) or not yet (**Not generated**). If its user, its password or an address changes afterwards, another file is needed. To tell them apart, use the filters **Without an Ansible file** and **With its Ansible file**.

The **Kea reservation** column says the same about the [reservation of its WiFi address](#reserving-the-addresses-in-kea).

For several at once, tick them and use **Actions**.

When you click **It is configured**, EMS asks for confirmation, warns about those with no file generated and says what each laptop becomes. Once confirmed they leave this list: they are in **Inventory → Equipment**.

![Confirming that they are configured](../../assets/admin/admin-equipment-configured.png)

**Guest user**: tick it if the laptop has to work with the user `convidat`, with no particular person. EMS does not keep its password.

To configure an available laptop again, click **Actions → Send it to be configured**, on the inventory list or on its form.

### Giving addresses to several laptops

1. Tick them on the list and click **Actions → Give addresses**.
2. Choose whether they are for students or for teachers. EMS proposes the first free VPN address of the range.
3. Write the first WiFi address.
4. Check which ones each laptop will get and click **Give them**.

![Giving addresses](../../assets/admin/admin-equipment-addresses.png)

The addresses are given one after another, skipping those already in use. Laptops that already have them keep theirs.

### Reserving the addresses in Kea

With its reservation, each laptop always gets the same WiFi address.

1. Go to **Equipment → Configuration → File for Kea**. It lists the laptops with no reservation or whose address has changed. To choose them yourself, tick them on the list and click **Actions → File for Kea**.
2. Click **Download the file**.
3. In Kea's configuration, add what the file has to the `reservations` of the WiFi network.
4. Check the configuration with `kea-dhcp4 -t` and load it again.

![File for Kea](../../assets/admin/admin-equipment-kea.png)

- If the **Kea reservation** column says **Changed: replace it in Kea**, replace the old reservation: Kea does not accept the same MAC twice.
- Those without a MAC or a WiFi address are left out of the file. To find them, use the filter **Without a MAC address**.

---

## Importing the laptops you already have

1. In the list, click the cog ⚙ → **Import records**.
2. Download the **Template for the equipment** and fill in one row per laptop. Only the serial number (`serial`) is required.
3. In the `audience` column write `student` or `staff`.
4. If they are already in use, write their user as well (`installed_username`): EMS takes their Kea reservation as done.
5. Upload the file, click **Test** and, if there are no errors, **Import**.

Imported laptops stay unchecked until somebody reads their label.

---

## Counting what there is in a place

**Equipment → Inventory → Counts**

1. Click **New** and choose the place.
2. Read the labels one by one. For each, EMS says whether it is in the right place, belongs somewhere else, is retired or is not registered.
3. If it is not registered, click **Register** on its line.
4. The **Not read yet** tab shows what is left.
5. Click **Finish the count**.

When you finish, everything read is registered in that place with today's date, and what was not read is listed as **Missing**. A lent laptop that is read is listed as **Lent** and does not change place. No laptop is retired by itself.

![Counting a classroom](../../assets/admin/admin-equipment-count.png)

---

## Retiring a laptop

1. On its form, click **Actions → Retire**. For several at once, tick them in the list and use **Actions**.
2. Choose the reason (stolen, lost, withdrawn, returned to the Generalitat...), the date and the details, such as the police report number.
3. If it was stolen or lost and you already have the police report, upload it. Otherwise add it later with **Actions → Attach the police report**: the same one serves several laptops.

If you receive another one in its place after a breakdown, choose **Replaced after a breakdown** and set the new one in **Replaced by**. For a police report or the insurance company, see [Receiving laptops and delivery notes](equipment-delivery.md).

If the laptop is lent, register its return first, unless it was stolen or lost.

Its form is kept with its whole history. Use the **Retired** filter to find it.

- **Undo the retirement**: the laptop goes back to the inventory, without a place.
- **Release its addresses**: its VPN and WiFi addresses can be given to another laptop. Do it only once its key has been revoked and its reservation removed from Kea.

---

## Parameters (TAC coordination)

- **Equipment → Parameters → VPN ranges**: the first and last address kept for students and for teachers. Each may have more than one. While there is none, any address is accepted.
- **Equipment → Parameters → Categories**: to keep track of other things besides laptops. Untick **Has a serial number** if they are identified by a code of your own (keys, for instance) and **Needs VPN and WiFi addresses** if they are not on the network: they are available straight away.

![VPN ranges](../../assets/admin/admin-equipment-vpn.png)

---

[← Back to index](index.md)
