[Català](../../ca/admin/alta-professor-compte-google.md) | [Castellano](../../es/admin/alta-professor-compte-google.md) | [English](alta-professor-compte-google.md)

---

# Onboarding a Teacher and Creating Their Corporate Email Account (Google Workspace)

This guide explains how to onboard a teacher or **ASP** (Administrative and Services Personnel) staff member, and how their corporate Google Workspace email account is created automatically.

**Required role:** Administrator or Human Resources

---

## Index

1. [Access](#access)
2. [Step 1 — Create the Teacher Record](#step-1--create-the-teacher-record)
3. [Step 2 — Fill in the Basic Data](#step-2--fill-in-the-basic-data)
4. [Step 3 — Fill in the Private Email](#step-3--fill-in-the-private-email)
5. [What Happens Next](#what-happens-next)
6. [Special Cases](#special-cases)

---

## Access

**Educational Community → Teachers**

---

## Step 1 — Create the Teacher Record

In the top menu, click **Teachers (1)** and then the **New (2)** button to open the onboarding form.

![Teachers menu and New button](../../assets/admin/alta-professor-01-menu-nou.png)

---

## Step 2 — Fill in the Basic Data

On the onboarding form:

1. Enter the **Teacher's Name (1)**.
2. Fill in the job details under **Department / Job Position (2)**.
3. Optionally, provide a **Suggested Google username (3)**: only the part before the domain (e.g. `jdoe`), shown next to `@elpuig.xeill.net`. If left blank, the system will generate one automatically from the name.

![Onboarding form with name, department and suggested Google username](../../assets/admin/alta-professor-02-dades-formulari.png)

> The **Work Email** field is shown greyed out (read-only): it is the corporate email that will be generated automatically (see [What Happens Next](#what-happens-next)).

---

## Step 3 — Fill in the Private Email

Fill in the **Private Email** field (1), in the right-hand column of the main screen, under **Manager** (the same field is also in the **Private Information** tab). This personal email address is where the password for the new corporate email will be sent. It must be a genuinely personal address: EMS won't accept one of the centre's own domain.

![Onboarding form with the private email field under Manager](../../assets/admin/alta-professor-03-correu-privat.png)

> **Important:** this **Private Email** field is **required** for the Google account to be created — the form will not let you save a **new** teacher/ASP record without it. On records created before this rule, it may still be missing: in that case no account is created automatically and the reason is recorded in the record's message log (chatter).

> **Other data:** it is important to **fill in as much data as possible**, such as the emergency contact, personal phone number, car license plate…

Once the data is filled in, save the record (Odoo saves automatically when navigating away, or click the save cloud icon).

---

## What Happens Next

When the record is saved, if all the required data is present (name and private email), the system automatically creates the Google Workspace account in the background. Meanwhile the record shows a notice and, once the account exists, it refreshes on its own and shows the corporate email (not if you have unsaved changes: save them and reload the page).

![Teacher record with the notice that the Google account is being created](../../assets/admin/alta-professor-04-compte-en-creacio.png)

When the account is created:

- Assigns a corporate email `@elpuig.xeill.net` (the suggested username, or one generated from the name if none was given or it is already taken).
- Generates a temporary password (which must be changed on first login).
- **Creates the teacher's EMS user automatically**, with the corporate email as login and **Sign in with Google already connected**: the teacher enters EMS with the Google button, no separate password is needed and no password email is sent. Teachers get the *Teacher* permissions; ASP staff get a basic internal user (their permissions arrive with their roles/job position).
- Sends the credentials by email to the private address provided in step 3 (the message also explains how to enter EMS).
- Saves a PDF with the credentials on the teacher's record, in the **Google account** block of the **Human Resources** tab. Only the roles that manage the account can see it.

You don't need to press anything else. If some required data was missing, complete it and save the record: the account is then created the same way. The **Create Google account** button, at the top of the record, only appears while the teacher has no corporate account and none is being created (for example, if the automatic creation failed). Pressing it starts the creation, and the result appears in the record's message log in a few moments.

---

## Special Cases

- **The account exists in Google, but the record shows no email:** this happens if the creation was interrupted after Google had already created the account. Choose **Create Google account** in the **Actions** menu: EMS recognises it as this person's account (it has their private email as recovery email and sits in the teachers' or ASP organizational unit) and links it to the record instead of creating another one. If nobody had signed in yet, it sets a new temporary password and sends the credentials; if it had already been used, its password is not changed.
- **The teacher already had a corporate email:** if the work email field already contained an `@elpuig.xeill.net` address, the system adopts it as-is and does not create a new one. If that teacher has no EMS user yet, a **Create EMS User** entry appears in the record's **Actions** menu instead of **Create Google account** — it only links/creates the EMS user, without touching the Google account.
- **The teacher has a work email from another domain:** the system does not overwrite it automatically; a notice is posted in the record's message log for manual review.
- **Manual email assignment:** the **Assign corporate email manually** checkbox, on the teacher's record, lets Human Resources enter the work email by hand, for exceptional cases. **When checked, the system does not generate any account automatically.** After typing a corporate address, the **Create EMS User** button appears to create/link the EMS user for it.
- **Correcting the name:** if the teacher's name was entered wrong, fix it on the record and save. EMS updates the name on their Google account by itself in the background (first word as the first name, the rest as surnames), so the corrected name is the one colleagues see in Gmail, Classroom and the rest of Google. Their EMS user takes the new name at once. The record's message log confirms the change. The corporate email address is **not** changed.
- **Departure (archiving the record):** archiving the employee **immediately deactivates their EMS user**, so they can no longer sign in. Their schedule is archived too, so they stop showing up on the guard duty board and in roll-calls; unarchiving the employee brings their schedule and their roll-calls back exactly as they were. The Google account is not suspended at once: EMS emails the employee (personal and corporate address) telling them the account will be suspended in 30 days, and shows the date on the record. Unarchiving the employee before that date restores the EMS user and calls off the suspension, and EMS emails them that the account will not be deactivated. If the account had already been suspended, unarchiving reactivates it and EMS emails them that it is active again. To keep the Google account while the employee stays archived, use **Cancel scheduled deactivation** in the record's **Actions** menu. To suspend it straight away without waiting, press **Suspend Google account**.
- **A post with nobody to fill it yet:** set **Staffing type** to **Vacancy pending identification** and fill in its **Vacancy code** (e.g. `X1`) instead of a personal email. It gets no Google account and no EMS user until it is identified (see [Creating and Editing Teachers](../head_of_studies/staff-management.md)).
- **The record already existed as a "Pending identification" vacancy:** if a working-schedule import or a Head of Studies created it before the person was known (see "Teachers Not Yet Hired (Pending Identification)" in [Teacher Working Schedules & Schedule Frameworks](working-schedules.md)), the record already has a schedule, subjects and attendance lists set up — set **Staffing type** to **Named teacher**, do **Step 2** and **Step 3** above (replace the placeholder name, fill in the private email) and save. The account is created automatically, and that also clears the "Pending identification" badge; nothing about the already-imported schedule needs to be redone.

- **The teacher has an EMS user but cannot sign in with Google:** if the connection between the EMS user and their Google account is lost, Google accepts the login but EMS answers *Access Denied*, and no password reset fixes it. A **Re-link Google sign-in** entry then appears in the record's **Actions** menu, next to **Suspend Google account**. Pressing it asks Google for the account identifier again and restores the connection; the teacher can log in straight away. It changes nothing else — not the Google account, the password or the corporate address — and it does not appear while the connection is working.

- **The teacher has forgotten their password:** choose **Reset Google password** in the record's **Actions** menu and confirm. The account gets a new temporary password, to be changed on first login; the new credentials are emailed to the teacher's private address and the PDF in the **Human Resources** tab is replaced by the new one. Check that the private email is the teacher's current one before resetting: that is where the password goes.

---

[← Back to Administrator index](index.md)
