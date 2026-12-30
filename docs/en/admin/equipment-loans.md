[Català](../../ca/admin/equipment-loans.md) | [Castellano](../../es/admin/equipment-loans.md) | [English](equipment-loans.md)

---

# Laptop loans

Lending a laptop to a student or a member of staff, asking them to accept it, handing it over and getting it back.

**Who uses it:** the TAC coordination, Direction and the Heads of Studies. The secretariat looks everything up without changing it.

| Step | Who does it |
|------|-------------|
| 1. Assign the laptop | Whoever manages the equipment |
| 2. Accept the loan | The family, the adult student or the member of staff |
| 3. Prepare the laptop | The TAC coordination |
| 4. Hand it over | Whoever manages the equipment |
| 5. Register its return | Whoever manages the equipment |

Steps 2 and 3 can be done in either order. Without both, the laptop cannot be delivered.

---

## Before you start: activating the text of the loan

**Academic management → Configuration → Authorization Forms**

1. Apply the **Archived** filter and open **Préstec d'un portàtil del centre**.
2. Check its text and change what is needed.
3. Click the ⚙ cog → **Unarchive**.
4. Do the same with the one for staff.

Until the form is active, nobody can be asked to accept a loan.

---

## Lending a laptop

**Equipment → Loans → Loans → New**

1. Choose **Student** or **Staff** and the person.
2. Say which laptop it is. You can read its label at the top, with a barcode reader, **Camera** or **Photo**, or type its serial number. You can also choose it in the **Laptop** field, which only offers those **available**.
3. Save.
4. Click **Actions → Ask to accept the loan**. Students and families get an email and answer on the portal; staff get a task and answer in EMS.

![A new loan, with the label reader](../../assets/admin/admin-equipment-loan-new.png)

![A laptop's loan](../../assets/admin/admin-equipment-loan-form.png)

- If the laptop you read is lent, retired or not registered, EMS says so and does not put it on the loan.
- A student can only have one laptop. If a member of staff already has another one, EMS warns, but allows it.
- A laptop for students cannot be lent to staff, or the other way round: change it first on its form, with its new VPN address.
- To insist with whoever has not answered, use **Actions → Ask to accept it again**.
- The answer reaches you in the daily summary.

---

## Lending laptops to a whole group

**Equipment → Loans → Lend to a group**

1. Choose the group. The students without a laptop are listed.
2. Assign the laptops in whichever way suits you:
   - Click **Assign automatically**: EMS gives one of the available ones to each student without a laptop.
   - Read the labels one by one: each laptop goes to the next student of the list.
   - Choose it by hand on the student's line. Those already chosen are not offered on the other lines.
3. Leave **Ask to accept it now** ticked if you want them to get the email straight away.
4. Click **Lend**.

At the top you can see how many students have no laptop and how many laptops are left.

![Lending laptops to a group](../../assets/admin/admin-equipment-loan-group.png)

---

## Preparing and handing over

1. Download the file for Ansible: **Equipment → Configuration → File for Ansible** (all those waiting), or tick a few in **Equipment to configure** and click **Actions → File for Ansible**.
   - Each line says which user to create, which one to remove and whether the laptop has to be installed or only changes user.
   - Those with something in the **What it lacks** column are left out of the file: complete the laptop's form (VPN, WiFi IP) or the person's corporate email. If they have none, tick **Guest user** on the laptop's form.
   - The file carries no keys and no password, only its hash. Those of the user `convidat` go without it.
   - Laptops in use whose password has been changed are in it too, with **Only change the password**.
2. When the user already exists on the laptop, click **Actions → It is configured** on the loan, or tick it in **Equipment to configure** and click the same button. EMS asks for confirmation.
3. The **Ready to deliver** filter shows those that can already be handed over.
4. Open the loan, click **Actions → Deliver** and read the laptop's label. If it is not the one of this loan, EMS tells you.
5. Say whether it goes with its charger and, if needed, in what state it is.

![File for Ansible](../../assets/admin/admin-equipment-ansible.png)

![Handing a laptop over](../../assets/admin/admin-equipment-loan-deliver.png)

---

## The laptop's password

EMS generates it when you download the file for Ansible. To see it, open the loan and click **Actions → See the password**.

![A laptop's password](../../assets/admin/admin-equipment-password.png)

**Who can see it:** whoever manages the equipment, the student's tutor and the chiefs above them, and the person who has the laptop once it has been handed over (the student, on the portal). The **Who has seen the password** tab says who looked it up and when.

To change it:

1. Click **Actions → Change the password**. Until the laptop has it, both the previous and the new one are shown.
2. Download the file for Ansible and run it. The **Password to change** filter shows the laptops waiting for it.
3. Click **Actions → It is configured**.

The loans you loaded as already delivered have no password in EMS until you change it.

---

## Registering a return

1. Open the loan and click **Actions → Register its return**.
2. Read the laptop's label.
3. Say where it is kept, whether the charger comes back and whether it is damaged. EMS proposes the place where it was before the loan.

With **Configure it again** ticked, the laptop goes to **Equipment to configure** before it is lent again; untick it to make it available straight away. The loan stays in its history.

---

## If they leave the centre without returning it

The withdrawal or graduation is not stopped. What had not been handed over is cancelled. If they have the laptop, the loan stays open, appears in the **To get back** filter and the task **Get back the laptop of...** is created, with the name and the serial number. The loan keeps the group the student was in.

To choose who gets that task, open the [task assignment](task-assignment.md) and look for **Get the laptop back**. With nobody chosen, the TAC coordination gets it.

---

## If it is stolen or lost

[Retire the laptop](equipment.md) with the reason **Stolen** or **Lost**: the loan closes by itself. With any other reason, register its return first.

---

## When a student turns 18

EMS asks them to accept the loan themselves. Meanwhile they keep the laptop. The family's answer stays in the loan.

---

## Loading the loans you already have

1. Import the laptops first (see [Laptop inventory](equipment.md)).
2. On the list of loans, click the ⚙ cog → **Import records** and download the **Template for the current loans**.
3. Fill in one row per loan: the serial number, the student's IDALU (or corporate email, also for staff), the date and `1` in `already_delivered`.
4. Upload the file, click **Test** and, if there are no errors, **Import**.
5. Tick them on the list and click **Ask to accept the loan**.

---

[← Back to the index](index.md)
