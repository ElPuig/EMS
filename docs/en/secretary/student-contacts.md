[Català](../../ca/secretary/student-contacts.md) | [Castellano](../../es/secretary/student-contacts.md) | [English](student-contacts.md)

---

# Managing student and family contacts

This guide explains how to manage **student, family, applicant and provider contacts**: how a contact's type changes as it moves through the centre, how to link a family member to a student, and how to register bonifications and exemptions.

---

## Contents

1. [Contact types](#contact-types)
2. [The student's form](#the-students-form)
3. [Adding a family contact to a student](#adding-a-family-contact-to-a-student)
4. [Family contacts without a first name](#family-contacts-without-a-first-name)
5. [Enrolling a student in subjects](#enrolling-a-student-in-subjects)
6. [Bonifications and exemptions](#bonifications-and-exemptions)
7. [Filters applied when you open the student list](#filters-applied-when-you-open-the-student-list)
8. [Columns shown in the student list view](#columns-shown-in-the-student-list-view)
9. [Fields only admin/secretary/Head of Studies/tutors can see](#fields-only-adminsecretaryhead-of-studiestutors-can-see)

---

## Contact types

Every person or organisation in EMS is a contact with a **type**: Student, Family, Applicant, Alumni, Withdrawal or Provider. A contact's type changes automatically as it moves through its normal path — an applicant becomes a student once admitted, a student becomes alumni (if they graduated) or withdrawal (if they didn't) once they leave, and either can become a student again on re-enrolment. Adding a new contact under an existing student or provider (from the "Contacts & Addresses" tab) sets its type to Family or Provider automatically — you never need to pick it manually there.

**Student ID (IDALU).** Fill in the **Student ID** field (at the top of the form, **Identification** column) when you create a student: EMS doesn't save a new student without it. Each IDALU belongs to a single contact across the whole centre, archived contacts included — if you type one that is already in use, EMS tells you which contact has it (for example, a former student who is coming back): open that record instead of creating a new one. Once a student has a Student ID, it can be corrected but never left empty again.

A student record that already existed with no Student ID keeps working normally — editing, course transition, withdrawal, graduation — you don't need to fill one in by hand just because it's missing; EMS saves it the next time one becomes available for that student.

> **Since 18.0.0.25.0:** the Student ID is required for new students and unique across every contact.

**Record number.** The **Record number** field (**Identification** column, below the Student ID) holds the correlative number the centre gives each new student. It is a whole number, and each one belongs to a single contact across the whole centre, archived contacts included: if you type one that is already in use, EMS tells you which contact has it. Only the secretary's office, the Head of Studies and administration can change it. To fill it in for many students at once, use [Updating student data from a CSV file](student-update-csv.md). In the student list, the **Without record number** filter shows the students who don't have one yet; to find a student by their number, type it in the search bar.

**Previous DNI/NIE.** The **Previous DNI/NIE** field (**Identification** column, below the DNI/NIE) keeps the identity document the student had before the current one, typically the NIE of a student who later got a DNI. EMS fills it in by itself the first time you replace a NIE with a DNI in the **Document ID** field, however the change arrives (on the record, by approving a DNI/NIE document, from the family's contact data or from an Esfera import). Once it has a value, nothing is automatic: you can change both fields freely, and if you change both at once, EMS keeps exactly what you typed. Only the secretary's office, the Head of Studies and administration can change it; the student's tutor sees it read only. The student is also found by this number in the search bar, and a certificate made out to the previous document is accepted as theirs.

> How to mark a graduation or register a withdrawal, and everything that happens to a student's data when they do, is covered in [Marking a graduation and registering a withdrawal](graduation-withdrawal.md).

## The student's form

The top of the form gathers the student's data without switching tabs:

- **First name** and **Last name**, with the **Personal email** and the **Corporate email** below. A name typed all in capitals or all in lower case is saved with capital initials ("ASHLEY BUENO" becomes "Ashley Bueno"); one with mixed case is saved as typed.
- Three columns: **Contact** (address, phones and language), **Identification** (ID card/NIE, previous DNI/NIE, passport, Student ID, record number, medical ID, NUSS and car plate) and **Personal data** (birth date, whether they are an adult, birth country, citizenship, benefits and specific educational support needs).
- **Authorizations**: the Yes/No summary of image rights, school trips, health data, sharing with the family and leaving the centre.

![Top of a student's form: names, emails, the Contact, Identification and Personal data columns, and the authorizations summary](../../assets/secretary/fitxa-alumne-01-capcalera.png)

The **birth date** is required when registering a new student: without it EMS treats the student as a minor. A student who does not have it shows a warning at the top of the form until it is filled in, and the **Without birth date** filter of the student list shows all of them.

The tabs are below: **Schedule** (the one that opens by default), **Studies** (group, subject enrollments and academic history), **Contacts & Addresses** (family members), **Secretary** (authorizations list, bonifications and exemptions, documentation and bank accounts) and the notes: see [A Student's Public and Private Notes](../teachers/student-notes.md).

## Adding a family contact to a student

Open the student's record and, in the **Contacts & Addresses** tab, click **Add contact**:

![Contacts & Addresses tab with the Add contact button and the family members, each with its trash icon](../../assets/tutors/contactes-familia-01-pestanya.png)

- Choose the **relation** (Father, Mother, Legal guardian, Sibling…).
- Either pick an **existing** contact already in EMS, or fill in the details for a **new** one — a new contact needs at least a first or last name, one identification document (DNI/NIE or passport) and one way to reach them (phone, mobile or email).
- Save. The new relation appears immediately in the student's contact list, together with the student's own address prefilled on it (editable if the family member lives elsewhere).

![New student contact window, choosing the relation](../../assets/tutors/contactes-familia-02-afegir.png)

The same relation shows up on the family member's own record too, listing which student(s) they are related to.

> **Since 18.0.0.26.0:** any email address entered on a contact (personal or student/corporate) must be well-formed (`name@domain`) — EMS refuses to save a value that isn't, such as a phone number typed in the wrong field by mistake.

The **personal email** of a student, applicant or family member can't be an address of the centre's own domain (for example, `@elpuig.xeill.net`): that is the corporate account, which EMS creates and manages itself (shown as **Corporate email**). EMS refuses to save it and asks for a personal address instead.

If a student's main email is the same as a family member's (frequent when the centre gets a single address for the whole family), the student's form shows a yellow warning at the top. It doesn't block anything: the portal login with that email is the family's, and the student signs in with their school account. See [When the student and the family share an email](../tutors/acces-portal.md#when-the-student-and-the-family-share-an-email).

**To remove a family member**, click the trash icon on their row and confirm with **Ok**. The family member is no longer linked to the student. If they are left related to no other student and have no user (portal access), their contact is deleted too; otherwise it is kept.

## Family contacts without a first name

When only one word was entered for a family member, EMS stores it as the **Last name** and leaves the **First name** empty. That word is often the first name, but EMS can't tell: it has to be reviewed by hand.

1. Go to **Educational Community > Families**, open the search bar's dropdown and choose the **Only last name** filter. The list shows every active family member whose **First name** is empty. The list's **Name** column shows the complete name, which for these contacts is only the last name.
2. Open a contact. **First name** and **Last name** are at the top of the form.
3. Type each part in its own field and save. If the word was the first name, move it to **First name** and type the surnames in **Last name** (or leave it empty if you don't know them yet). EMS keeps each part in the field where you typed it.

Once a contact has a first name, it no longer appears in this list.

![Families list with the Only last name filter on: three contacts with a single word as their complete name](../../assets/secretary/families-01-nomes-cognoms.png)

Only the secretary's office, the Heads of Studies, the Director and administration see the filter, as they are the ones who can correct any family contact.

## Enrolling a student in subjects

A student's main group (**Studies** tab) does not by itself enroll them in any subject — that is a separate step, right below it in the same tab: add one line per subject, choosing the subject and the group it is taught in (usually the student's own main group, but a different one for a subject taken elsewhere, e.g. a reinforcement group). Once a subject is added here, the student starts appearing in that subject's attendance sheets and grading sessions. A subject already added can't be picked twice — it drops out of the selection list automatically.

The selection list only offers subjects of the student's own study (a DAM student is never offered a GA subject). When you pick a subject, the group is filled in for you with the course the study's enrollment template offers it in: a 1st-year subject added to a 2nd-year student goes to the equivalent 1st-year group (same letter, or the first group of that course), and any other subject stays in the student's main group. You can still change the group by hand afterwards; a reinforcement group you chose before picking the subject is kept.

Removing a subject line is blocked once the student already has grades recorded for it, to avoid silently losing graded work — un-enroll before any grade is entered if a mistake needs correcting.

**Only the secretary's office and administration add, remove or change enrollments** (the subject or the group). To set which sessions the student attends (splitting a subject between groups, or marking it not in person), use the custom schedule, which the tutor and the chiefs above them can do too: see [A student's custom schedule](../tutors/custom-schedule.md).

> **Note:** since version 18.0.0.33.0, Head of Studies and tutors can no longer add or remove enrollments.

**Changing a student's main group moves their subject enrollments too.** If you change the **Main Group** field itself (Studies tab), any subject enrollment that was in the old group moves automatically to the new one — a subject already enrolled through a different group (e.g. a reinforcement group) is left as-is. This is rejected, for the same reason as above, if a subject in the old group already has grades recorded. The group tutor (and the chiefs above them) can do this too for their students, but only to an equivalent group: same study, course and shift — see [Changing a student's group](../tutors/change-student-group.md).

**Changing a student's study refreshes their subject enrollments from the new study's enrollment template.** Change the **Studies** field itself (not just the Main Group) and, on save, EMS automatically picks the first group of the new study (alphabetically) as the new Main Group and regenerates the subject enrollment lines from the enrollment template configured for that study and course — the same subjects a proposal for that study/course would offer. If the new study has no group yet, nothing is auto-enrolled until one is created; add the subject lines by hand once it is. Old subject enrollments not part of the new template are removed, except any that already have grades recorded — those are kept as-is and noted in the student's message log (chatter) for you to review by hand. If the student already had a Main Group and you set **Studies** and **Main Group** together in the same save, their old subject enrollments are moved into the new group instead of being regenerated from the template — see "Changing a student's main group" just above.

**The same automatic placement also happens when placing a student for the first time** — whether that's while creating a brand-new student's record, or while filling in **Studies** for an existing student/applicant who never had a Main Group before. Set **Studies** (leaving Main Group empty) and, on save, EMS auto-picks the Main Group and generates the subject enrollments from that study's template — no extra step needed. **You can also fill in Main Group yourself in the same save** (the normal way of completing the Studies tab in order) — since there is no previous group to move enrollments away from, EMS still generates the subject enrollments from the template, using the Main Group you chose.

## Bonifications and exemptions

A student's fee **benefits** (bonifications, which discount part of the enrollment fee, and exemptions, which waive it entirely) are registered in the **Secretary** tab of the student's record:

- Add a line per benefit, choosing its **type** (large family, single-parent family, ministry scholarship, disability, other) and attaching the **supporting document**.
- The **renewal/review date** is pre-filled automatically (9 months for a scholarship, 2 years for the rest) but can be adjusted.
- A student's overall **Benefits** badge (shown on the form) reflects the highest-priority benefit registered: an exemption always outranks a bonification.

Bonifications and exemptions are the family's economic data: only the administrators, the secretary's office, the Head of Studies, guidance, coexistence and the student's tutor (with the chiefs above them) see them. Other teachers don't see this section, only the **Benefits** badge at the top of the form.

![Secretary tab with two registered benefits, their category, document and renewal date](../../assets/secretary/contactes-01-bonificacions.png)

Whether a benefit actually changes the enrollment fee depends on the state of the corresponding enrollment: a benefit registered **before** the enrollment is confirmed applies to it immediately; one registered **after confirmation** does not retroactively change an already-confirmed order — re-applying it explicitly (from the enrollment) is needed instead. See the enrollment's own manual for that re-apply action.

## Filters applied when you open the student list

The search bar opens with two filters already applied: **Students**, which hides former students, and **My students**, which restricts the list to the groups of whoever is logged in. Because secretariat and administration are not assigned to any group, **My students** does not hide anything from you — the list shows every student with it on. Remove either filter by clicking its **×**.

To find a student, type in the search bar their name, Student ID (IDALU), DNI/NIE (current or previous) or record number and press Enter.

## Columns shown in the student list view

Switching the Students screen from Kanban to List view shows, by default, most of the fields already used in the centre's official student data export (document ID/DNI-NIE, record number, birth date, whether the student is of legal age, social security number, nationality, address and postal code), plus the five authorization badges (image rights, school trips, health data, share with family, leave the centre). Any column can be hidden — click the icon at the right of the column headers and untick what you don't need; the choice is remembered for your next visit.

## Fields only admin/secretary/Head of Studies/tutors can see

Personal data (the student's address and phones, documents, birth date, medical information, specific educational support needs) is hidden from anyone who is neither admin, secretary, Head of Studies/Deputy Head of Studies/Director, nor the student's own tutor. Other teachers see, read-only, both emails, the Student ID, the record number, whether the student is an adult, the benefits badge and the authorizations summary; to call home they have the family members' phones in the **Contacts & Addresses** tab. Head of Studies/Deputy Head of Studies/Director have the same full access as secretary here, for **any** student centre-wide, not just their own tutees. A tutor can also edit the record of a student they tutor and that student's family contacts, but sees a narrower set of editable fields than secretary/admin/Head of Studies. They can also add and remove the family contacts of the students they tutor. Guidance sees and edits the specific educational support needs of any student.

---

[← Back to Secretariat index](index.md)
