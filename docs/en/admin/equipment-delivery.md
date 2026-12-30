[Català](../../ca/admin/equipment-delivery.md) | [Castellano](../../es/admin/equipment-delivery.md) | [English](equipment-delivery.md)

---

# Receiving laptops and delivery notes

Keeping the delivery note the laptops arrive with and registering them from the label of the box.

| Step | Who does it |
|------|-------------|
| 1. Upload the delivery note | The secretariat, the TAC coordination, Direction and the Heads of Studies |
| 2. Register the laptops | The TAC coordination, Direction and the Heads of Studies |

> The insurance company only accepts laptops with a delivery note that lists their serial number.

---

## 1. Upload the delivery note

**Equipment → Reception → Delivery notes → New**

1. Write its number and date, upload its **file** and choose the **Place where it is kept**. Save.
2. Click **Actions → Add the serial numbers** and paste those of the delivery note, one per line.

![A delivery note](../../assets/admin/admin-equipment-delivery.png)

Each number is **Received**: it has arrived, but it is not in the inventory yet.

---

## 2. Register the laptops

**Equipment → Reception → Register equipment**, or **Actions → Register the equipment** on the delivery note

It lists the laptops of every delivery note still to be registered. To see only those of one, search for it.

1. Take a photo of the label of each box, with every code in focus.
2. Click **Photo** and choose them. You can choose several at once.
3. EMS reads the serial number and the MAC address and creates the laptop. The photo is kept on its form.

![Register equipment](../../assets/admin/admin-equipment-register.png)

You can also type the number, use a barcode reader or the camera. With the reader, read the MAC address just after the serial number.

> Take one photo per box: if there are several in it, EMS cannot tell which one each MAC address belongs to.

The laptop is now **Registered** and appears in **Configuration → Equipment to configure** (see [Laptop inventory](equipment.md#configuring-the-laptops)).

---

## When a number does not match

| What EMS says | What to do |
|---------------|------------|
| It is in no delivery note, but **there is one almost the same** | The delivery note has a typing mistake. Check it and click **It is...**: the number of the label counts, and that of the delivery note is kept |
| **It is in no delivery note** | Click **Register it without a delivery note** and ask the supplier for a correct one |
| **The photo has several codes** | Click the one that is the serial number |
| **No serial number was found in the photo** | Take it again closer, or type the number |

What is still **Received** when you have finished the boxes is what is missing: claim it from the supplier. To correct a serial number, delete its line on the delivery note and add it again.

If the label cannot be read, click **Register** on the laptop's line: it is created without a photo or a MAC address.

---

## Adding the delivery note of laptops you already have

Create the delivery note, upload its file and add its serial numbers. Those already in the inventory are linked by themselves, without reading any label.

To see which laptops still have none, use the filter **Without a delivery note** in the equipment list.

---

## Documents for the police or the insurance company

1. In **Inventory → Equipment**, tick the laptops (for example, with the filter **Retired**) and click **Actions → Documents for a claim**. It is also in **Actions** on each laptop's form.
2. EMS says which ones have no delivery note.
3. Click **Download**.

![Documents for a claim](../../assets/admin/admin-equipment-claim.png)

The ZIP has a spreadsheet with the laptops (serial number, SACE code, model, price, dates of arrival and retirement), their delivery notes, the photos of the labels and the police reports attached. The spreadsheet has nobody's name.

---

## What is kept

Once a laptop of a delivery note is registered, the delivery note cannot be deleted nor its file removed, but it can be replaced by a better scan.

---

[← Back to index](index.md)
