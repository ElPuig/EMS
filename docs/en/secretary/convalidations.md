[Català](../../ca/secretary/convalidations.md) | [Castellano](../../es/secretary/convalidations.md) | [English](convalidations.md)

---

# Convalidations: verifying documents and registering resolutions

Check the original documents asked for while a convalidation is reviewed, register resolved convalidations in Esfera and close them in EMS, so the student receives the resolution and sees the grade.

**Required role:** Secretariat.

---

## When it is your turn

A request waits for you at two points:

- **Pending verification:** the Head of Studies or the Deputy Head of Studies asked for documents whose original you have to check.
- **Pending the secretariat:** it is resolved and has to be registered in Esfera.

A request can arrive resolved by two routes:

- **Resolved by the centre:** the Director has issued the official resolution. The resolution PDF is in the **Resolution** field of the form's **Resolution** tab.
- **Resolved by the Ministry:** the Head of Studies has recorded the Ministry's outcome. If they uploaded it, the Ministry's resolution is in the **Resolution** field too.

Either way, the request appears in the activity tray (🕒) of all secretariat staff. When someone finishes the work, the task disappears from everyone's tray.

---

## Access

Navigate to: **Academic management → Convalidations**. The list opens with the **Pending for me** filter on, which for the secretariat shows the requests in **Pending verification** and **Pending the secretariat**; remove it to see every request. You can also search a request by its **registration number** (e.g. CONV-2026-27-0001). The oldest request comes first.

To see a student's requests, open their record and click the **Convalidations** button.

---

## Verifying original documents

The student, or the family, brings the originals they were asked for to the secretariat. For each one:

1. Open the request and go to the **Documentation** tab. In the **Requested by the centre** table, the ones waiting for you have the **Manage** button, highlighted while they are pending.

   ![Documents pending verification](../../assets/secretary/convalidations-verify.png)

2. Click **Manage**. Clicking it does not verify anything: it opens a dialog to record the result.

   ![Recording a document's result](../../assets/secretary/convalidations-verify-document.png)

3. Choose the **Result**:

   | Result | Scanned document | Remarks |
   |---|---|---|
   | **Verified** | Required | Optional |
   | **Could not be verified** | Optional | Required: the reason |

4. Click **Save**.

You can record each document on a different day. Once they all have a result the request leaves your list: it goes back under review or, if the applicant still has something to attach on the portal, to **Pending documentation**. Whoever reviews the request is told what could not be verified, and decides whether to ask for it again.

- **Correcting a result:** click **Manage** again, now in white. It is possible while the request is under review, unless the document has been asked for again.
- **Who reads the remarks:** only the centre's staff. The student sees whether each document is pending, verified or **Under review by the centre**.
- **The applicant's documents:** the ones they submitted are under **Submitted with the request**. While there are originals to verify they cannot be changed, so that no scan gets mixed with them.

You can also ask for documentation yourself, from **Actions > Request documentation** (see [Asking for documentation](../head_of_studies/convalidations.md#asking-for-documentation)).

---

## Registering a resolution

1. Open the request.
2. On the **Resolution** tab, click the file name in the **Resolution** field to open the PDF in a new tab, and check on the **Subjects** tab which modules are convalidated and with which grade. The **Grade type** column tells how each one is convalidated: **With grade**, **Without grade** or **With a fixed 5** (a 5 whatever the previous studies hold) or **With the work placement pending**; register it in Esfera the same way.

   In a module **with the work placement pending**, the **Grade** column reads **PQ**. Register in Esfera the grade of each learning outcome (**RA grades** column) and, as the module's provisional grade, the one in the **Centre grade** column.

   ![The modules of a resolved request, with the grade of each one](../../assets/secretary/convalidations-secretary-subjects.png)
3. Register the resolution in Esfera.
4. Click **Registered in Esfera**, at the top of the form, and confirm.

The **Academic history** tab shows the student's history at the centre, one line per course, the same one their form shows.

![Request pending the secretariat](../../assets/secretary/convalidations-secretary.png)

The resolution is already official: neither the modules, nor the grades, nor the reasons for refusal can be changed.

When you register it:

- The request becomes **Completed** if any module is convalidated, or **Rejected** if none is.
- The student receives an email with the resolution and the PDF attached. So does the family if the student is a minor or has authorized sharing information with it.
- The student stops taking each convalidated module: their module enrollment is deleted, so they leave its attendance lists and its open grade session, even if the teacher had already graded them.
- The module's teachers and the group's tutor get a notice in their [daily summary](../teachers/daily-summary.md) listing the convalidated modules. Nothing for them to do: it is not a task.
- If the student had chosen **not to attend** a module while it was resolved and the module was refused, the classes they weren't required to attend become absences (without notifying the family), and the module's teachers and the tutor are told.
- The academic history records the module as passed, with the grade, the **CV** mark and the registration number. A module with the work placement pending stays **Pending qualification (PQ)** until the tutor, or you, enter the [placement grade](../tutors/work-placement-grade.md).

---

## Registering a request received on paper

1. Click **New**.
2. Choose the **Student**, **Study**, **Course** and **Grounds** (for prior studies, also **Studies passed**: at this centre or elsewhere), and write the applicant's comments if there are any. Unlike on the portal, a request registered here can be saved without supporting documents, to ask for them afterwards.
3. On the **Subjects** tab, add one line for each module requested (only modules the student is enrolled in are accepted) and, in **Attendance meanwhile**, say whether the student will attend it until the resolution (by default, **I will attend**). It can't be changed once the line is saved.
4. On the **Documentation** tab, upload the documents.
5. Click **Save**.

The request stays **Pending**, waiting for the Head of Studies to review it. Once saved, the student, study, course, grounds and comments can no longer be changed.

You can register a request, and process any request, at any time: the portal's request period (see [Convalidation settings](../admin/convalidation-settings.md)) only limits new requests from students and families.

---

## Cancelling a request

While a request is **Pending**, or **Pending documentation** or **Pending verification** if it has not been filed with the Ministry, you can cancel it from **Actions > Cancel request**. A dialog asks for the **Reason**, which is required: the student or the family see it on the portal and in their communications. The classes of the modules the student had chosen not to attend become absences.

---

[← Back to the Secretariat index](index.md)
