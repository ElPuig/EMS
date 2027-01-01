[Català](../../ca/admin/equipment-external.md) | [Castellano](../../es/admin/equipment-external.md) | [English](equipment-external.md)

---

# Comparing the laptops with INDIC and GLPI

Seeing what does not match between EMS, the Generalitat's list (INDIC) and what has been seen on the network (GLPI), and what to do about it.

**Who uses it:** the TAC coordination, the Director and the Heads of Studies. The secretariat can look at the warnings.

> INDIC and GLPI only inform: they never change a loan nor retire a laptop.

---

## Uploading a file

**Equipment → Inventory → INDIC and GLPI → Compare with a file**

1. Choose **INDIC** or **GLPI** and upload the file (Excel or CSV) just as the application gives it.
2. Check what each column is. The serial number is required; leave blank those that are not needed.
3. Click **Compare** and then **See the warnings**.

![Choosing the columns](../../assets/admin/admin-equipment-compare.png)

- From INDIC, always upload the whole list: what is not in the file is taken as no longer being in INDIC.
- From GLPI, include the date of the last inventory.
- Choose the **Type of equipment** column too: EMS then does not warn about desktop computers, projectors and other things it does not keep.
- EMS remembers the columns chosen for the next time.
- Only the chosen columns are kept. The names, identity documents and keys in the file are not stored anywhere.
- If a laptop has no SACE code in EMS, the one in INDIC is copied.

Upload INDIC's once a month and GLPI's, if possible, every week.

---

## Checking the warnings

**Equipment → Inventory → INDIC and GLPI → Warnings**

![Warnings](../../assets/admin/admin-equipment-warnings.png)

| Warning | What it means and what to do |
|---------|------------------------------|
| **Stolen or lost, but seen on the network** | It connected after being retired. Tell whoever follows the police report and do not release its VPN address. The TAC coordination is also told at once |
| **Retired in EMS, but not in INDIC** | Ask for the correction in INDIC |
| **Disappeared in INDIC, but seen on the network** | Somebody has used it recently. Look for it and ask for the correction in INDIC |
| **The SACE code does not match** | Check the label and correct whatever is wrong |
| **INDIC does not have it yet** | It was received from the Generalitat more than 3 months ago. Claim it |
| **Replaced, but not by which one** | On its form, fill in **Replaced by** |
| **Prepared, but never seen on the network** | It was prepared more than a week ago. Check its installation |
| **Lent, but not seen on the network for weeks** | More than 30 days. Ask whoever has it |
| **In INDIC, but not in EMS** | Look for it at the centre and, if it is there, register it |
| **Seen on the network, but not in EMS** | Register it |

Warnings go away by themselves when their cause is solved. For one that does not have to be followed (a classroom computer, for example), click **Do not warn about it**; you can also select several at once.

To get a warning back, go to **What INDIC and GLPI say**, apply the **Without warnings** filter, select it and click **Warn again**.

---

## States of INDIC

**Equipment → Parameters → States of INDIC**

The states appear here with the first file. Check that **Not at the centre any more** is on only for those that mean it (missing, retired...): that is how EMS knows that INDIC already has a retirement.

---

## Types of equipment

**Equipment → Parameters → Types in INDIC and GLPI**

The types appear with the first file too. Tick **Kept in EMS** on those you want to keep track of: EMS only warns that something is not registered when it is of one of them.

---

[← Back to index](index.md)
